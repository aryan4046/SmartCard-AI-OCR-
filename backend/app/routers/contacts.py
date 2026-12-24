from __future__ import annotations

import json
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..database import execute, execute_returning_id, fetch_all, fetch_one, serialize_contact, utc_now_iso
from ..duplicate_service import find_duplicates
from ..excel_service import sync_workspace_excel
from ..schemas import BulkDeleteRequest, ContactCreate, ContactUpdate, DuplicateCheckRequest
from ..security import get_current_user

router = APIRouter(prefix="/api/contacts", tags=["Contacts"])


@router.get("")
def list_contacts(
    search: str = Query(default=""),
    company: str = Query(default=""),
    industry: str = Query(default=""),
    language: str = Query(default=""),
    has_gstin: Optional[bool] = Query(default=None),
    sort: str = Query(default="newest"),
    current_user: dict = Depends(get_current_user),
):
    ws_id = current_user["workspace_id"]
    clauses = ["workspace_id = ?"]
    params: list = [ws_id]

    if search.strip():
        like = f"%{search.strip().lower()}%"
        clauses.append(
            "("
            "LOWER(person_name) LIKE ? OR "
            "LOWER(designation) LIKE ? OR "
            "LOWER(company_name) LIKE ? OR "
            "LOWER(mobile_number) LIKE ? OR "
            "LOWER(email) LIKE ? OR "
            "LOWER(gstin) LIKE ? OR "
            "LOWER(industry) LIKE ? OR "
            "LOWER(complete_address) LIKE ?"
            ")"
        )
        params.extend([like] * 8)

    if company.strip():
        clauses.append("LOWER(company_name) = ?")
        params.append(company.strip().lower())

    if industry.strip():
        clauses.append("LOWER(industry) = ?")
        params.append(industry.strip().lower())

    if language.strip():
        clauses.append("LOWER(detected_languages) LIKE ?")
        params.append(f"%{language.strip().lower()}%")

    if has_gstin is True:
        clauses.append("TRIM(gstin) != ''")
    elif has_gstin is False:
        clauses.append("TRIM(gstin) = ''")

    order_map = {
        "newest": "scan_date DESC, id DESC",
        "oldest": "scan_date ASC, id ASC",
        "name_asc": "LOWER(person_name) ASC, id DESC",
        "name_desc": "LOWER(person_name) DESC, id DESC",
        "company_asc": "LOWER(company_name) ASC, LOWER(person_name) ASC",
    }
    order_by = order_map.get(sort, "scan_date DESC, id DESC")

    rows = fetch_all(
        f"SELECT * FROM contacts WHERE {' AND '.join(clauses)} ORDER BY {order_by}",
        tuple(params),
    )

    contacts = [serialize_contact(r) for r in rows]

    # Gather filter facets for the workspace
    all_rows = fetch_all(
        "SELECT company_name, industry, detected_languages FROM contacts WHERE workspace_id = ?",
        (ws_id,),
    )
    companies = sorted({(r.get("company_name") or "").strip() for r in all_rows if (r.get("company_name") or "").strip()})
    industries = sorted({(r.get("industry") or "").strip() for r in all_rows if (r.get("industry") or "").strip()})
    lang_set: set[str] = set()
    for r in all_rows:
        try:
            ls = json.loads(r.get("detected_languages") or "[]")
            for l in ls:
                if str(l).strip():
                    lang_set.add(str(l).strip())
        except Exception:
            pass

    return {
        "contacts": contacts,
        "total": len(contacts),
        "facets": {
            "companies": companies,
            "industries": industries,
            "languages": sorted(lang_set),
        },
    }


@router.get("/companies")
def list_companies(current_user: dict = Depends(get_current_user)):
    """Group all contacts in the workspace by company name."""
    ws_id = current_user["workspace_id"]
    rows = fetch_all(
        "SELECT * FROM contacts WHERE workspace_id = ? ORDER BY LOWER(company_name) ASC, id DESC",
        (ws_id,),
    )

    grouped: dict[str, dict] = {}
    for row in rows:
        c = serialize_contact(row)
        key = c["company_name"].strip() or "Independent / Unassigned"
        if key not in grouped:
            grouped[key] = {
                "company_name": key,
                "industry": c["industry"],
                "gstin": c["gstin"],
                "website": c["website"],
                "address": c["complete_address"],
                "contact_count": 0,
                "contacts": [],
            }
        g = grouped[key]
        g["contact_count"] += 1
        if not g["industry"] and c["industry"]:
            g["industry"] = c["industry"]
        if not g["gstin"] and c["gstin"]:
            g["gstin"] = c["gstin"]
        if not g["website"] and c["website"]:
            g["website"] = c["website"]
        if not g["address"] and c["complete_address"]:
            g["address"] = c["complete_address"]
        g["contacts"].append(c)

    companies = sorted(grouped.values(), key=lambda x: (-x["contact_count"], x["company_name"].lower()))
    return {"companies": companies, "total_companies": len(companies)}


@router.post("/check-duplicates")
def check_duplicates(body: DuplicateCheckRequest, current_user: dict = Depends(get_current_user)):
    matches = find_duplicates(
        workspace_id=current_user["workspace_id"],
        person_name=body.person_name,
        company_name=body.company_name,
        mobile_number=body.mobile_number,
        email=body.email,
        exclude_contact_id=body.exclude_contact_id,
    )
    return {"duplicates": matches, "has_duplicates": len(matches) > 0}


@router.get("/{contact_id}")
def get_contact(contact_id: int, current_user: dict = Depends(get_current_user)):
    row = fetch_one(
        "SELECT * FROM contacts WHERE id = ? AND workspace_id = ?",
        (contact_id, current_user["workspace_id"]),
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contact not found.")
    return serialize_contact(row)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_contact(body: ContactCreate, current_user: dict = Depends(get_current_user)):
    ws_id = current_user["workspace_id"]
    now = utc_now_iso()
    scan_date = (body.scan_date or "").strip() or date.today().isoformat()

    if not any([body.person_name.strip(), body.company_name.strip(), body.mobile_number.strip(), body.email.strip()]):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide at least a name, company, mobile number, or email.",
        )

    contact_id = execute_returning_id(
        """
        INSERT INTO contacts (
            workspace_id, created_by_user_id, person_name, designation, company_name,
            mobile_number, alternate_phone, email, website, complete_address,
            industry, gstin, social_links, notes, front_image_path, back_image_path,
            raw_ocr_front, raw_ocr_back, detected_languages, extraction_engine,
            is_verified, scan_date, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            ws_id,
            current_user["id"],
            body.person_name.strip(),
            body.designation.strip(),
            body.company_name.strip(),
            body.mobile_number.strip(),
            body.alternate_phone.strip(),
            body.email.strip().lower(),
            body.website.strip(),
            body.complete_address.strip(),
            body.industry.strip(),
            body.gstin.strip().upper(),
            json.dumps(body.social_links or {}),
            body.notes.strip(),
            body.front_image_path,
            body.back_image_path,
            body.raw_ocr_front,
            body.raw_ocr_back,
            json.dumps(body.detected_languages or []),
            body.extraction_engine or "manual",
            1 if body.is_verified else 0,
            scan_date,
            now,
            now,
        ),
    )

    # Automatically sync master Excel workbook after saving contact
    excel_sync = sync_workspace_excel(ws_id)

    row = fetch_one("SELECT * FROM contacts WHERE id = ?", (contact_id,))
    return {
        "contact": serialize_contact(row),
        "excel_sync": excel_sync,
    }


@router.put("/{contact_id}")
def update_contact(contact_id: int, body: ContactUpdate, current_user: dict = Depends(get_current_user)):
    ws_id = current_user["workspace_id"]
    existing = fetch_one("SELECT * FROM contacts WHERE id = ? AND workspace_id = ?", (contact_id, ws_id))
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contact not found.")

    updates: dict = {"updated_at": utc_now_iso()}
    for field in (
        "person_name", "designation", "company_name", "mobile_number", "alternate_phone",
        "website", "complete_address", "industry", "notes", "scan_date",
    ):
        val = getattr(body, field)
        if val is not None:
            updates[field] = val.strip()

    if body.email is not None:
        updates["email"] = body.email.strip().lower()
    if body.gstin is not None:
        updates["gstin"] = body.gstin.strip().upper()
    if body.social_links is not None:
        updates["social_links"] = json.dumps(body.social_links)
    if body.is_verified is not None:
        updates["is_verified"] = 1 if body.is_verified else 0

    set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
    execute(
        f"UPDATE contacts SET {set_clause} WHERE id = ? AND workspace_id = ?",
        (*updates.values(), contact_id, ws_id),
    )

    # Auto-sync master Excel workbook
    excel_sync = sync_workspace_excel(ws_id)
    row = fetch_one("SELECT * FROM contacts WHERE id = ?", (contact_id,))
    return {
        "contact": serialize_contact(row),
        "excel_sync": excel_sync,
    }


@router.delete("/{contact_id}")
def delete_contact(contact_id: int, current_user: dict = Depends(get_current_user)):
    ws_id = current_user["workspace_id"]
    deleted = execute("DELETE FROM contacts WHERE id = ? AND workspace_id = ?", (contact_id, ws_id))
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contact not found.")
    excel_sync = sync_workspace_excel(ws_id)
    return {"deleted_id": contact_id, "excel_sync": excel_sync}


@router.post("/bulk-delete")
def bulk_delete_contacts(body: BulkDeleteRequest, current_user: dict = Depends(get_current_user)):
    ws_id = current_user["workspace_id"]
    placeholders = ",".join("?" for _ in body.ids)
    deleted = execute(
        f"DELETE FROM contacts WHERE workspace_id = ? AND id IN ({placeholders})",
        (ws_id, *body.ids),
    )
    excel_sync = sync_workspace_excel(ws_id)
    return {"deleted_count": deleted, "excel_sync": excel_sync}
