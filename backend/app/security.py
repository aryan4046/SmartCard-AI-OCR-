"""Authentication, password hashing (PBKDF2-SHA256), and JWT helpers."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from fastapi import Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import JWT_ALGORITHM, JWT_EXPIRE_HOURS, JWT_SECRET
from .database import fetch_one

_PBKDF2_ITERATIONS = 120_000
bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), _PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, iters_str, salt, expected_hex = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), int(iters_str))
        return hmac.compare_digest(dk.hex(), expected_hex)
    except Exception:
        return False


def slugify_workspace(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "workspace"
    suffix = secrets.token_hex(3)
    return f"{base[:36]}-{suffix}"


def create_access_token(user_id: int, workspace_id: int, email: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "wid": workspace_id,
        "email": email,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=JWT_EXPIRE_HOURS)).timestamp()),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired. Please log in again.")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication token.")


def get_or_create_default_user() -> dict[str, Any]:
    """Ensure a default local workspace & user exist for direct (no-login) access."""
    from .database import execute_returning_id, utc_now_iso
    from .excel_service import sync_workspace_excel

    user = fetch_one(
        """
        SELECT u.id, u.workspace_id, u.full_name, u.email, u.role, u.created_at,
               w.name AS workspace_name, w.slug AS workspace_slug,
               w.excel_filename, w.excel_last_synced_at
        FROM users u
        JOIN workspaces w ON w.id = u.workspace_id
        ORDER BY u.id ASC
        LIMIT 1
        """
    )
    if user:
        return user

    now = utc_now_iso()
    ws_name = "SmartCard AI Workspace"
    slug = "smartcard-default"
    excel_filename = "smartcard_master_default.xlsx"

    existing_ws = fetch_one("SELECT id FROM workspaces WHERE slug = ?", (slug,))
    if existing_ws:
        workspace_id = existing_ws["id"]
    else:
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
        (workspace_id, "SmartCard User", "local@smartcard.ai", hash_password(secrets.token_hex(16)), now),
    )

    try:
        sync_workspace_excel(workspace_id)
    except Exception:
        pass

    created = fetch_one(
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
    return created  # type: ignore[return-value]


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict[str, Any]:
    if credentials is None or not credentials.credentials:
        return get_or_create_default_user()
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])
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
        if user:
            return user
    except HTTPException:
        pass
    return get_or_create_default_user()


def get_current_user_or_query_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    token: str | None = Query(default=None),
) -> dict[str, Any]:
    """Allow image / Excel downloads directly without requiring login."""
    raw = credentials.credentials if credentials and credentials.credentials else token
    if not raw:
        return get_or_create_default_user()
    try:
        payload = decode_access_token(raw)
        user_id = int(payload["sub"])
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
        if user:
            return user
    except HTTPException:
        pass
    return get_or_create_default_user()
