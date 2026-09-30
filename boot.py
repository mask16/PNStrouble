# -*- coding: utf-8 -*-
from __future__ import annotations

from pathlib import Path

from werkzeug.security import generate_password_hash

from db import BASE_DIR, SOURCE_DIR, get_conn, init_schema, now_str
from excel_io import import_category_workbook, import_trouble_workbook
from workbooks import seed_workbooks_if_missing


def ensure_admin() -> None:
    conn = get_conn()
    if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        ts = now_str()
        conn.execute(
            """INSERT INTO users (username, password_hash, display_name, role, active, created_at, updated_at)
               VALUES (?,?,?,?,1,?,?)""",
            ("admin", generate_password_hash("admin"), "시스템 관리자", "admin", ts, ts),
        )
        conn.execute(
            """INSERT INTO users (username, password_hash, display_name, role, active, created_at, updated_at)
               VALUES (?,?,?,?,1,?,?)""",
            ("viewer", generate_password_hash("viewer"), "조회 사용자", "viewer", ts, ts),
        )
        conn.commit()


def find_source(pattern: str) -> Path | None:
    hits = list(SOURCE_DIR.glob(pattern))
    return hits[0] if hits else None


def import_sources_if_empty() -> None:
    conn = get_conn()
    if conn.execute("SELECT COUNT(*) FROM model_groups").fetchone()[0] == 0:
        cat = find_source("*카테고리*.xlsx")
        meta = BASE_DIR / "data" / "html_meta.json"
        if cat:
            import_category_workbook(cat, meta if meta.exists() else None)
    if conn.execute("SELECT COUNT(*) FROM trouble_records").fetchone()[0] == 0:
        dbx = find_source("*DB*.xlsx")
        if dbx:
            import_trouble_workbook(dbx, actor="seed")


def boot() -> None:
    init_schema()
    ensure_admin()
    seed_workbooks_if_missing()
    import_sources_if_empty()
