"""
Dual-engine Database Layer for SmartCard AI.
- Supports PostgreSQL when DATABASE_URL starts with postgresql:// (uses psycopg2).
- Automatically runs with SQLite locally for zero-configuration setup.
Both engines share the exact same schema, indexes, and helper interface.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Generator, Optional

from .config import DATABASE_URL, DATA_DIR

_local = threading.local()
_IS_POSTGRES = DATABASE_URL.startswith(("postgresql://", "postgres://"))


def _resolve_sqlite_path() -> str:
    url = DATABASE_URL
    if url.startswith("sqlite:///"):
        raw = url[len("sqlite:///"):]
        p = Path(raw)
        if not p.is_absolute():
            p = (DATA_DIR.parent / p).resolve()
        p.parent.mkdir(parents=True, exist_ok=True)
        return str(p)
    return str(DATA_DIR / "smartcard.db")


def get_db_backend() -> str:
    return "postgresql" if _IS_POSTGRES else "sqlite"


def _connect():
    if _IS_POSTGRES:
        import psycopg2
        import psycopg2.extras

        conn = psycopg2.connect(DATABASE_URL)
        conn.autocommit = False
        return conn
    else:
        path = _resolve_sqlite_path()
        conn = sqlite3.connect(path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn


@contextmanager
def get_conn() -> Generator[Any, None, None]:
    conn = getattr(_local, "conn", None)
    if conn is None or (_IS_POSTGRES and getattr(conn, "closed", 0) != 0):
        conn = _connect()
        _local.conn = conn
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def _adapt_query(sql: str) -> str:
    if _IS_POSTGRES:
        return sql.replace("?", "%s")
    return sql


def _row_to_dict(row: Any, cursor: Any) -> dict[str, Any]:
    if row is None:
        return {}
    if isinstance(row, sqlite3.Row):
        return dict(row)
    cols = [desc[0] for desc in cursor.description]
    return dict(zip(cols, row))


def fetch_one(sql: str, params: tuple[Any, ...] = ()) -> Optional[dict[str, Any]]:
    q = _adapt_query(sql)
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(q, params)
        row = cur.fetchone()
        if row is None:
            return None
        return _row_to_dict(row, cur)


def fetch_all(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    q = _adapt_query(sql)
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(q, params)
        rows = cur.fetchall()
        return [_row_to_dict(r, cur) for r in rows]


def execute(sql: str, params: tuple[Any, ...] = ()) -> int:
    q = _adapt_query(sql)
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(q, params)
        return cur.rowcount


def execute_returning_id(sql: str, params: tuple[Any, ...] = ()) -> int:
    q = _adapt_query(sql)
    with get_conn() as conn:
        cur = conn.cursor()
        if _IS_POSTGRES:
            if "RETURNING" not in q.upper():
                q = q.rstrip(";") + " RETURNING id"
            cur.execute(q, params)
            row = cur.fetchone()
            return int(row[0])
        else:
            cur.execute(q, params)
            return int(cur.lastrowid)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db() -> None:
    """Create all tables and indexes if they do not already exist."""
    pk = "SERIAL PRIMARY KEY" if _IS_POSTGRES else "INTEGER PRIMARY KEY AUTOINCREMENT"

    statements = [
        f"""
        CREATE TABLE IF NOT EXISTS workspaces (
            id {pk},
            name TEXT NOT NULL,
            slug TEXT NOT NULL UNIQUE,
            excel_filename TEXT NOT NULL,
            excel_last_synced_at TEXT,
            created_at TEXT NOT NULL
        );
        """,
        f"""
        CREATE TABLE IF NOT EXISTS users (
            id {pk},
            workspace_id INTEGER NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
            full_name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'owner',
            created_at TEXT NOT NULL
        );
        """,
        f"""
        CREATE TABLE IF NOT EXISTS contacts (
            id {pk},
            workspace_id INTEGER NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
            created_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            person_name TEXT NOT NULL DEFAULT '',
            designation TEXT NOT NULL DEFAULT '',
            company_name TEXT NOT NULL DEFAULT '',
            mobile_number TEXT NOT NULL DEFAULT '',
            alternate_phone TEXT NOT NULL DEFAULT '',
            email TEXT NOT NULL DEFAULT '',
            website TEXT NOT NULL DEFAULT '',
            complete_address TEXT NOT NULL DEFAULT '',
            industry TEXT NOT NULL DEFAULT '',
            gstin TEXT NOT NULL DEFAULT '',
            social_links TEXT NOT NULL DEFAULT '{{}}',
            notes TEXT NOT NULL DEFAULT '',
            front_image_path TEXT,
            back_image_path TEXT,
            raw_ocr_front TEXT NOT NULL DEFAULT '',
            raw_ocr_back TEXT NOT NULL DEFAULT '',
            detected_languages TEXT NOT NULL DEFAULT '[]',
            extraction_engine TEXT NOT NULL DEFAULT 'manual',
            is_verified INTEGER NOT NULL DEFAULT 1,
            scan_date TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """,
        "CREATE INDEX IF NOT EXISTS idx_contacts_workspace ON contacts(workspace_id);",
        "CREATE INDEX IF NOT EXISTS idx_contacts_company ON contacts(workspace_id, company_name);",
        "CREATE INDEX IF NOT EXISTS idx_contacts_email ON contacts(workspace_id, email);",
        "CREATE INDEX IF NOT EXISTS idx_contacts_mobile ON contacts(workspace_id, mobile_number);",
        "CREATE INDEX IF NOT EXISTS idx_contacts_industry ON contacts(workspace_id, industry);",
        "CREATE INDEX IF NOT EXISTS idx_users_workspace ON users(workspace_id);",
    ]

    with get_conn() as conn:
        cur = conn.cursor()
        for stmt in statements:
            cur.execute(stmt)


def serialize_contact(row: dict[str, Any]) -> dict[str, Any]:
    """Convert raw DB contact row into API-friendly dict."""
    if not row:
        return {}
    social = row.get("social_links") or "{}"
    if isinstance(social, str):
        try:
            social = json.loads(social)
        except json.JSONDecodeError:
            social = {}
    langs = row.get("detected_languages") or "[]"
    if isinstance(langs, str):
        try:
            langs = json.loads(langs)
        except json.JSONDecodeError:
            langs = []

    return {
        "id": row["id"],
        "workspace_id": row["workspace_id"],
        "created_by_user_id": row.get("created_by_user_id"),
        "person_name": row.get("person_name") or "",
        "designation": row.get("designation") or "",
        "company_name": row.get("company_name") or "",
        "mobile_number": row.get("mobile_number") or "",
        "alternate_phone": row.get("alternate_phone") or "",
        "email": row.get("email") or "",
        "website": row.get("website") or "",
        "complete_address": row.get("complete_address") or "",
        "industry": row.get("industry") or "",
        "gstin": row.get("gstin") or "",
        "social_links": social if isinstance(social, dict) else {},
        "notes": row.get("notes") or "",
        "front_image_url": f"/api/scan/images/{row['front_image_path']}" if row.get("front_image_path") else None,
        "back_image_url": f"/api/scan/images/{row['back_image_path']}" if row.get("back_image_path") else None,
        "front_image_path": row.get("front_image_path"),
        "back_image_path": row.get("back_image_path"),
        "raw_ocr_front": row.get("raw_ocr_front") or "",
        "raw_ocr_back": row.get("raw_ocr_back") or "",
        "detected_languages": langs if isinstance(langs, list) else [],
        "extraction_engine": row.get("extraction_engine") or "manual",
        "is_verified": bool(row.get("is_verified", 1)),
        "scan_date": row.get("scan_date") or "",
        "created_at": row.get("created_at") or "",
        "updated_at": row.get("updated_at") or "",
    }
