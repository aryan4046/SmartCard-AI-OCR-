from __future__ import annotations

import json
from collections import Counter
from datetime import date, timedelta

from fastapi import APIRouter, Depends

from ..database import fetch_all, fetch_one, serialize_contact
from ..security import get_current_user

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/stats")
def get_dashboard_stats(current_user: dict = Depends(get_current_user)):
    ws_id = current_user["workspace_id"]
    rows = fetch_all(
        "SELECT * FROM contacts WHERE workspace_id = ? ORDER BY scan_date DESC, id DESC",
        (ws_id,),
    )
    ws = fetch_one(
        "SELECT name, excel_filename, excel_last_synced_at FROM workspaces WHERE id = ?",
        (ws_id,),
    )

    today = date.today()
    month_prefix = today.isoformat()[:7]

    total_contacts = len(rows)
    scanned_today = sum(1 for r in rows if (r.get("scan_date") or "").startswith(today.isoformat()))
    scanned_this_month = sum(1 for r in rows if (r.get("scan_date") or "").startswith(month_prefix))
    with_gstin = sum(1 for r in rows if (r.get("gstin") or "").strip())
    with_email = sum(1 for r in rows if (r.get("email") or "").strip())
    verified_count = sum(1 for r in rows if r.get("is_verified"))

    company_counter: Counter[str] = Counter()
    industry_counter: Counter[str] = Counter()
    language_counter: Counter[str] = Counter()
    daily_counts: Counter[str] = Counter()

    for r in rows:
        comp = (r.get("company_name") or "").strip()
        if comp:
            company_counter[comp] += 1
        ind = (r.get("industry") or "").strip() or "Unspecified"
        industry_counter[ind] += 1
        sd = (r.get("scan_date") or "")[:10]
        if sd:
            daily_counts[sd] += 1
        try:
            langs = json.loads(r.get("detected_languages") or "[]")
            for l in langs:
                if str(l).strip():
                    language_counter[str(l).strip()] += 1
        except Exception:
            pass

    # Last 14 days trend
    trend = []
    for days_ago in range(13, -1, -1):
        d = (today - timedelta(days=days_ago)).isoformat()
        trend.append({"date": d, "label": d[5:], "scans": daily_counts.get(d, 0)})

    recent = [serialize_contact(r) for r in rows[:6]]

    return {
        "kpis": {
            "total_contacts": total_contacts,
            "unique_companies": len(company_counter),
            "scanned_today": scanned_today,
            "scanned_this_month": scanned_this_month,
            "with_gstin": with_gstin,
            "with_email": with_email,
            "verified_count": verified_count,
        },
        "scan_trend": trend,
        "top_companies": [{"name": k, "count": v} for k, v in company_counter.most_common(6)],
        "industries": [{"name": k, "count": v} for k, v in industry_counter.most_common(8)],
        "languages": [{"name": k, "count": v} for k, v in language_counter.most_common(6)],
        "recent_contacts": recent,
        "excel": {
            "filename": ws["excel_filename"] if ws else "",
            "last_synced_at": ws["excel_last_synced_at"] if ws else None,
        },
    }
