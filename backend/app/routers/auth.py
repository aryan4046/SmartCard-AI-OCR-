from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from ..database import execute, execute_returning_id, fetch_one, utc_now_iso
from ..excel_service import sync_workspace_excel
from ..schemas import ChangePasswordRequest, LoginRequest, RegisterRequest, UpdateWorkspaceRequest
from ..security import create_access_token, get_current_user, hash_password, slugify_workspace, verify_password

router = APIRouter(prefix="/api/auth", tags=["Auth"])


def _user_payload(user: dict) -> dict:
    return {
        "id": user["id"],
        "workspace_id": user["workspace_id"],
        "full_name": user["full_name"],
        "email": user["email"],
        "role": user["role"],
        "workspace_name": user.get("workspace_name") or "",
        "workspace_slug": user.get("workspace_slug") or "",
        "excel_filename": user.get("excel_filename") or "",
        "excel_last_synced_at": user.get("excel_last_synced_at"),
        "created_at": user.get("created_at") or "",
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest):
    email = body.email.strip().lower()
    existing = fetch_one("SELECT id FROM users WHERE email = ?", (email,))
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    now = utc_now_iso()
    ws_name = (body.workspace_name or "").strip() or f"{body.full_name.strip().split()[0]}'s Workspace"
    slug = slugify_workspace(ws_name)
    excel_filename = f"smartcard_master_{slug}.xlsx"

    workspace_id = execute_returning_id(
        """
        INSERT INTO workspaces (name, slug, excel_filename, excel_last_synced_at, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (ws_name, slug, excel_filename, None, now),
    )

    user_id = execute_returning_id(
        """
        INSERT INTO users (workspace_id, full_name, email, password_hash, role, created_at)
        VALUES (?, ?, ?, ?, 'owner', ?)
        """,
        (workspace_id, body.full_name.strip(), email, hash_password(body.password), now),
    )

    # Create initial empty master Excel workbook for the workspace
    try:
        sync_workspace_excel(workspace_id)
    except Exception:
        pass

    user = fetch_one(
        """
        SELECT u.id, u.workspace_id, u.full_name, u.email, u.role, u.created_at,
               w.name AS workspace_name, w.slug AS workspace_slug,
               w.excel_filename, w.excel_last_synced_at
        FROM users u
        JOIN workspaces w ON w.id = u.workspace_id
        WHERE u.id = ?
        """,
        (user_id,),
    )

    token = create_access_token(user_id=user_id, workspace_id=workspace_id, email=email)
    return {"access_token": token, "token_type": "bearer", "user": _user_payload(user)}


@router.post("/login")
def login(body: LoginRequest):
    email = body.email.strip().lower()
    user = fetch_one(
        """
        SELECT u.id, u.workspace_id, u.full_name, u.email, u.password_hash, u.role, u.created_at,
               w.name AS workspace_name, w.slug AS workspace_slug,
               w.excel_filename, w.excel_last_synced_at
        FROM users u
        JOIN workspaces w ON w.id = u.workspace_id
        WHERE u.email = ?
        """,
        (email,),
    )
    if not user or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    token = create_access_token(user_id=user["id"], workspace_id=user["workspace_id"], email=user["email"])
    return {"access_token": token, "token_type": "bearer", "user": _user_payload(user)}


@router.get("/me")
def me(current_user: dict = Depends(get_current_user)):
    return _user_payload(current_user)


@router.put("/workspace")
def update_workspace(body: UpdateWorkspaceRequest, current_user: dict = Depends(get_current_user)):
    execute("UPDATE workspaces SET name = ? WHERE id = ?", (body.workspace_name.strip(), current_user["workspace_id"]))
    if body.full_name:
        execute("UPDATE users SET full_name = ? WHERE id = ?", (body.full_name.strip(), current_user["id"]))

    # Keep workbook banner in sync with workspace rename
    try:
        sync_workspace_excel(current_user["workspace_id"])
    except Exception:
        pass

    updated = fetch_one(
        """
        SELECT u.id, u.workspace_id, u.full_name, u.email, u.role, u.created_at,
               w.name AS workspace_name, w.slug AS workspace_slug,
               w.excel_filename, w.excel_last_synced_at
        FROM users u
        JOIN workspaces w ON w.id = u.workspace_id
        WHERE u.id = ?
        """,
        (current_user["id"],),
    )
    return _user_payload(updated)


@router.post("/change-password")
def change_password(body: ChangePasswordRequest, current_user: dict = Depends(get_current_user)):
    row = fetch_one("SELECT password_hash FROM users WHERE id = ?", (current_user["id"],))
    if not row or not verify_password(body.current_password, row["password_hash"]):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect.")
    execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(body.new_password), current_user["id"]))
    return {"message": "Password updated successfully."}
