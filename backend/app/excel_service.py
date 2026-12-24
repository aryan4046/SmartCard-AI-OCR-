"""
Master Excel Workbook Synchronization Service (OpenPyXL).
Maintains one styled, auto-updated master .xlsx workbook per workspace containing:
  1. "Contacts" — All scanned visiting card contacts with clean formatting, auto-filter, frozen header
  2. "Summary"  — Live workspace KPIs and industry distribution
  3. "Companies" — Company-wise contact directory summary
Automatically rebuilt after every contact create, update, or delete.
"""

from __future__ import annotations

import json
import threading
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .config import EXCEL_DIR
from .database import execute, fetch_all, fetch_one, utc_now_iso

_excel_lock = threading.Lock()

# Brand palette
_PRIMARY = "1E3A8A"     # Deep Indigo-Blue
_PRIMARY_LIGHT = "DBEAFE"
_HEADER_TEXT = "FFFFFF"
_ZEBRA = "F8FAFC"
_BORDER_COLOR = "E2E8F0"
_TEXT_DARK = "0F172A"
_TEXT_MUTED = "475569"
_ACCENT = "059669"      # Emerald

_THIN = Side(border_style="thin", color=_BORDER_COLOR)
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)

_CONTACT_COLUMNS = [
    ("ID", 7),
    ("Person Name", 24),
    ("Designation", 22),
    ("Company Name", 26),
    ("Mobile Number", 18),
    ("Alternate Phone", 18),
    ("Email", 28),
    ("Website", 26),
    ("Complete Address", 40),
    ("Industry", 22),
    ("GSTIN", 20),
    ("LinkedIn", 28),
    ("Instagram", 24),
    ("Facebook", 24),
    ("Twitter / X", 22),
    ("WhatsApp", 20),
    ("YouTube", 22),
    ("Languages", 18),
    ("Verified", 10),
    ("Scan Date", 14),
    ("Notes", 28),
]


def get_workspace_excel_path(workspace_id: int) -> Path:
    ws = fetch_one("SELECT excel_filename FROM workspaces WHERE id = ?", (workspace_id,))
    if ws and ws.get("excel_filename"):
        return EXCEL_DIR / ws["excel_filename"]
    return EXCEL_DIR / f"smartcard_master_ws_{workspace_id}.xlsx"


def sync_workspace_excel(workspace_id: int) -> dict[str, Any]:
    """Rebuild the master Excel workbook for the given workspace and record sync timestamp."""
    with _excel_lock:
        ws = fetch_one("SELECT id, name, excel_filename FROM workspaces WHERE id = ?", (workspace_id,))
        if not ws:
            raise ValueError(f"Workspace {workspace_id} not found")

        contacts = fetch_all(
            """
            SELECT * FROM contacts
            WHERE workspace_id = ?
            ORDER BY scan_date DESC, id DESC
            """,
            (workspace_id,),
        )

        wb = Workbook()

        # ---------- Sheet 1: Contacts ----------
        ws_contacts = wb.active
        ws_contacts.title = "Contacts"
        ws_contacts.views.sheetView[0].showGridLines = True

        # Banner row
        ws_contacts.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(_CONTACT_COLUMNS))
        banner = ws_contacts.cell(row=1, column=1, value=f"SmartCard AI — Master Contact Workbook ({ws['name']})")
        banner.font = Font(name="Calibri", size=14, bold=True, color=_HEADER_TEXT)
        banner.fill = PatternFill("solid", fgColor=_PRIMARY)
        banner.alignment = Alignment(horizontal="left", vertical="center", indent=1)
        ws_contacts.row_dimensions[1].height = 30

        # Sub-banner metadata
        synced_at_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        ws_contacts.merge_cells(start_row=2, start_column=1, end_row=2, end_column=len(_CONTACT_COLUMNS))
        sub = ws_contacts.cell(
            row=2,
            column=1,
            value=f"Total Contacts: {len(contacts)}   |   Last Auto-Synced: {synced_at_str}",
        )
        sub.font = Font(name="Calibri", size=10, italic=True, color=_PRIMARY)
        sub.fill = PatternFill("solid", fgColor=_PRIMARY_LIGHT)
        sub.alignment = Alignment(horizontal="left", vertical="center", indent=1)
        ws_contacts.row_dimensions[2].height = 20

        # Header row (Row 3)
        header_fill = PatternFill("solid", fgColor="0F172A")
        header_font = Font(name="Calibri", size=10, bold=True, color=_HEADER_TEXT)
        for col_idx, (title, width) in enumerate(_CONTACT_COLUMNS, start=1):
            cell = ws_contacts.cell(row=3, column=col_idx, value=title)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = _BORDER
            ws_contacts.column_dimensions[get_column_letter(col_idx)].width = width
        ws_contacts.row_dimensions[3].height = 24

        # Data rows
        zebra_fill = PatternFill("solid", fgColor=_ZEBRA)
        white_fill = PatternFill("solid", fgColor="FFFFFF")
        data_font = Font(name="Calibri", size=10, color=_TEXT_DARK)
        link_font = Font(name="Calibri", size=10, color="1D4ED8", underline="single")

        companies_map: dict[str, list[dict[str, Any]]] = defaultdict(list)
        industry_counts: Counter[str] = Counter()

        for i, c in enumerate(contacts):
            row_num = 4 + i
            fill = zebra_fill if i % 2 == 1 else white_fill

            social_raw = c.get("social_links") or "{}"
            try:
                social = json.loads(social_raw) if isinstance(social_raw, str) else social_raw
            except json.JSONDecodeError:
                social = {}
            if not isinstance(social, dict):
                social = {}

            langs_raw = c.get("detected_languages") or "[]"
            try:
                langs = json.loads(langs_raw) if isinstance(langs_raw, str) else langs_raw
            except json.JSONDecodeError:
                langs = []
            lang_str = ", ".join(str(l) for l in langs) if isinstance(langs, list) else ""

            comp_name = (c.get("company_name") or "").strip() or "Independent / Unassigned"
            companies_map[comp_name].append(c)
            ind_name = (c.get("industry") or "").strip() or "Unspecified"
            industry_counts[ind_name] += 1

            values = [
                c.get("id"),
                c.get("person_name") or "",
                c.get("designation") or "",
                c.get("company_name") or "",
                c.get("mobile_number") or "",
                c.get("alternate_phone") or "",
                c.get("email") or "",
                c.get("website") or "",
                c.get("complete_address") or "",
                c.get("industry") or "",
                c.get("gstin") or "",
                social.get("linkedin") or "",
                social.get("instagram") or "",
                social.get("facebook") or "",
                social.get("twitter") or "",
                social.get("whatsapp") or "",
                social.get("youtube") or "",
                lang_str,
                "Yes" if c.get("is_verified") else "No",
                c.get("scan_date") or "",
                c.get("notes") or "",
            ]

            for col_idx, val in enumerate(values, start=1):
                cell = ws_contacts.cell(row=row_num, column=col_idx, value=val)
                cell.fill = fill
                cell.border = _BORDER
                cell.font = data_font
                cell.alignment = Alignment(
                    horizontal="center" if col_idx in (1, 19, 20) else "left",
                    vertical="center",
                    wrap_text=col_idx in (9, 21),
                )
                # Make email & URLs clickable
                if col_idx == 7 and val and "@" in str(val):
                    cell.hyperlink = f"mailto:{val}"
                    cell.font = link_font
                elif col_idx in (8, 12, 13, 14, 15, 16, 17) and val and str(val).startswith(("http://", "https://")):
                    cell.hyperlink = str(val)
                    cell.font = link_font
            ws_contacts.row_dimensions[row_num].height = 20

        ws_contacts.freeze_panes = "A4"
        last_row = max(3, 3 + len(contacts))
        ws_contacts.auto_filter.ref = f"A3:{get_column_letter(len(_CONTACT_COLUMNS))}{last_row}"

        # ---------- Sheet 2: Summary ----------
        ws_summary = wb.create_sheet(title="Summary")
        ws_summary.column_dimensions["A"].width = 30
        ws_summary.column_dimensions["B"].width = 18

        ws_summary.merge_cells("A1:B1")
        s_title = ws_summary["A1"]
        s_title.value = "Workspace Summary"
        s_title.font = Font(name="Calibri", size=14, bold=True, color=_HEADER_TEXT)
        s_title.fill = PatternFill("solid", fgColor=_PRIMARY)
        s_title.alignment = Alignment(horizontal="left", vertical="center", indent=1)
        ws_summary.row_dimensions[1].height = 28

        kpis = [
            ("Workspace Name", ws["name"]),
            ("Total Contacts", len(contacts)),
            ("Unique Companies", len(companies_map)),
            ("Contacts with Email", sum(1 for c in contacts if (c.get("email") or "").strip())),
            ("Contacts with GSTIN", sum(1 for c in contacts if (c.get("gstin") or "").strip())),
            ("Contacts with Website", sum(1 for c in contacts if (c.get("website") or "").strip())),
            ("Last Synced (UTC)", synced_at_str),
        ]

        for r_idx, (label, val) in enumerate(kpis, start=3):
            lc = ws_summary.cell(row=r_idx, column=1, value=label)
            vc = ws_summary.cell(row=r_idx, column=2, value=val)
            lc.font = Font(name="Calibri", size=10, bold=True, color=_TEXT_MUTED)
            vc.font = Font(name="Calibri", size=11, bold=True, color=_PRIMARY)
            lc.fill = PatternFill("solid", fgColor=_ZEBRA)
            vc.fill = PatternFill("solid", fgColor="FFFFFF")
            lc.border = _BORDER
            vc.border = _BORDER
            ws_summary.row_dimensions[r_idx].height = 20

        ind_start = len(kpis) + 5
        ws_summary.cell(row=ind_start, column=1, value="Industry Breakdown").font = Font(name="Calibri", size=11, bold=True, color=_HEADER_TEXT)
        ws_summary.cell(row=ind_start, column=2, value="Contacts").font = Font(name="Calibri", size=11, bold=True, color=_HEADER_TEXT)
        for col in (1, 2):
            hc = ws_summary.cell(row=ind_start, column=col)
            hc.fill = PatternFill("solid", fgColor=_ACCENT)
            hc.border = _BORDER
        for offset, (ind, cnt) in enumerate(industry_counts.most_common(), start=1):
            r = ind_start + offset
            ws_summary.cell(row=r, column=1, value=ind).border = _BORDER
            ws_summary.cell(row=r, column=2, value=cnt).border = _BORDER

        # ---------- Sheet 3: Companies ----------
        ws_comp = wb.create_sheet(title="Companies")
        comp_headers = [("Company Name", 30), ("Contact Count", 15), ("Industry", 24), ("GSTIN", 20), ("Website", 28), ("Primary Contact", 24)]
        for col_idx, (title, width) in enumerate(comp_headers, start=1):
            hc = ws_comp.cell(row=1, column=col_idx, value=title)
            hc.font = Font(name="Calibri", size=10, bold=True, color=_HEADER_TEXT)
            hc.fill = PatternFill("solid", fgColor=_PRIMARY)
            hc.border = _BORDER
            ws_comp.column_dimensions[get_column_letter(col_idx)].width = width
        ws_comp.row_dimensions[1].height = 24

        sorted_companies = sorted(companies_map.items(), key=lambda kv: (-len(kv[1]), kv[0].lower()))
        for idx, (comp_name, members) in enumerate(sorted_companies, start=2):
            first = members[0]
            row_vals = [
                comp_name,
                len(members),
                first.get("industry") or "",
                next((m.get("gstin") for m in members if (m.get("gstin") or "").strip()), ""),
                next((m.get("website") for m in members if (m.get("website") or "").strip()), ""),
                first.get("person_name") or "",
            ]
            for col_idx, val in enumerate(row_vals, start=1):
                cell = ws_comp.cell(row=idx, column=col_idx, value=val)
                cell.border = _BORDER
                cell.fill = zebra_fill if idx % 2 == 1 else white_fill
                cell.font = data_font

        ws_comp.freeze_panes = "A2"

        EXCEL_DIR.mkdir(parents=True, exist_ok=True)
        out_path = EXCEL_DIR / ws["excel_filename"]
        wb.save(out_path)

        now_iso = utc_now_iso()
        execute(
            "UPDATE workspaces SET excel_last_synced_at = ? WHERE id = ?",
            (now_iso, workspace_id),
        )

        return {
            "filename": ws["excel_filename"],
            "path": str(out_path),
            "contact_count": len(contacts),
            "company_count": len(companies_map),
            "size_bytes": out_path.stat().st_size if out_path.exists() else 0,
            "last_synced_at": now_iso,
        }
