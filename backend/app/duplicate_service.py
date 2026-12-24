"""Smart duplicate contact detection within a workspace."""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any, Optional

from .database import fetch_all


def normalize_phone_digits(phone: str) -> str:
    digits = re.sub(r"\D", "", phone or "")
    # Compare last 10 digits for Indian/international format tolerance
    return digits[-10:] if len(digits) >= 10 else digits


def find_duplicates(
    workspace_id: int,
    person_name: str = "",
    company_name: str = "",
    mobile_number: str = "",
    email: str = "",
    exclude_contact_id: Optional[int] = None,
) -> list[dict[str, Any]]:
    """
    Find likely duplicate contacts in the same workspace.
    Checks:
      1. Exact normalized email match
      2. Last-10-digits mobile / alternate phone match
      3. High fuzzy similarity on (person_name + company_name)
    """
    norm_email = (email or "").strip().lower()
    norm_phone = normalize_phone_digits(mobile_number)
    norm_name = (person_name or "").strip().lower()
    norm_company = (company_name or "").strip().lower()

    if not any([norm_email, norm_phone, norm_name]):
        return []

    rows = fetch_all(
        """
        SELECT id, person_name, designation, company_name, mobile_number,
               alternate_phone, email, scan_date
        FROM contacts
        WHERE workspace_id = ?
        """,
        (workspace_id,),
    )

    matches: list[dict[str, Any]] = []
    for row in rows:
        if exclude_contact_id is not None and row["id"] == exclude_contact_id:
            continue

        reasons: list[str] = []
        score = 0.0

        row_email = (row.get("email") or "").strip().lower()
        row_phone1 = normalize_phone_digits(row.get("mobile_number") or "")
        row_phone2 = normalize_phone_digits(row.get("alternate_phone") or "")
        row_name = (row.get("person_name") or "").strip().lower()
        row_company = (row.get("company_name") or "").strip().lower()

        if norm_email and row_email and norm_email == row_email:
            reasons.append("Same email")
            score += 0.6

        if norm_phone and len(norm_phone) >= 8 and norm_phone in (row_phone1, row_phone2):
            reasons.append("Same mobile number")
            score += 0.6

        if norm_name and row_name:
            name_sim = SequenceMatcher(None, norm_name, row_name).ratio()
            comp_sim = SequenceMatcher(None, norm_company, row_company).ratio() if (norm_company and row_company) else 0.0
            if name_sim >= 0.88 and comp_sim >= 0.75:
                reasons.append("Matching name & company")
                score += 0.55
            elif name_sim >= 0.92 and not norm_company:
                reasons.append("Very similar name")
                score += 0.4

        if reasons:
            matches.append({
                "id": row["id"],
                "person_name": row.get("person_name") or "",
                "designation": row.get("designation") or "",
                "company_name": row.get("company_name") or "",
                "mobile_number": row.get("mobile_number") or "",
                "email": row.get("email") or "",
                "scan_date": row.get("scan_date") or "",
                "reasons": reasons,
                "confidence": min(1.0, round(score, 2)),
            })

    matches.sort(key=lambda m: m["confidence"], reverse=True)
    return matches[:5]
