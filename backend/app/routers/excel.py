from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse

from ..database import fetch_all, fetch_one, serialize_contact
from ..excel_service import get_workspace_excel_path, sync_workspace_excel
from ..security import get_current_user, get_current_user_or_query_token

router = APIRouter(prefix="/api/excel", tags=["Master Excel"])


@router.get("/status")
def excel_status(current_user: dict = Depends(get_current_user)):
    ws_id = current_user["workspace_id"]
    ws = fetch_one(
        "SELECT id, name, excel_filename, excel_last_synced_at FROM workspaces WHERE id = ?",
        (ws_id,),
    )
    if not ws:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found.")

    path = get_workspace_excel_path(ws_id)
    rows = fetch_all(
        "SELECT * FROM contacts WHERE workspace_id = ? ORDER BY scan_date DESC, id DESC",
        (ws_id,),
    )
    preview = [serialize_contact(r) for r in rows[:25]]

    return {
        "filename": ws["excel_filename"],
        "exists": path.exists(),
        "size_bytes": path.stat().st_size if path.exists() else 0,
        "total_contacts": len(rows),
        "last_synced_at": ws.get("excel_last_synced_at"),
        "sheets": ["Contacts", "Summary", "Companies"],
        "preview": preview,
    }


@router.post("/rebuild")
def rebuild_excel(current_user: dict = Depends(get_current_user)):
    info = sync_workspace_excel(current_user["workspace_id"])
    return {"message": "Master Excel workbook rebuilt successfully.", **info}


@router.get("/download")
def download_excel(current_user: dict = Depends(get_current_user_or_query_token)):
    ws_id = current_user["workspace_id"]
    path = get_workspace_excel_path(ws_id)
    if not path.exists():
        sync_workspace_excel(ws_id)
        path = get_workspace_excel_path(ws_id)

    ws = fetch_one("SELECT excel_filename FROM workspaces WHERE id = ?", (ws_id,))
    filename = ws["excel_filename"] if ws else "smartcard_master.xlsx"
    return FileResponse(
        path=path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=filename,
    )
