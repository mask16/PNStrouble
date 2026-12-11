# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "troubleshooting.db"
BACKUP_DIR = BASE_DIR / "data" / "backups"
UPLOAD_DIR = BASE_DIR / "data" / "uploads"
SOURCE_DIR = BASE_DIR / "data" / "source"

_LOCAL = threading.local()
KST_FMT = "%Y-%m-%d %H:%M:%S"


def now_str() -> str:
    return datetime.now().strftime(KST_FMT)


def ensure_dirs() -> None:
    for p in (BASE_DIR / "data", BACKUP_DIR, BACKUP_DIR / "daily", BACKUP_DIR / "manual", UPLOAD_DIR, SOURCE_DIR):
        p.mkdir(parents=True, exist_ok=True)


def get_conn() -> sqlite3.Connection:
    conn = getattr(_LOCAL, "conn", None)
    if conn is None:
        ensure_dirs()
        conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA busy_timeout = 5000")
        _LOCAL.conn = conn
    return conn


def close_conn() -> None:
    conn = getattr(_LOCAL, "conn", None)
    if conn is None:
        return
    try:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        conn.close()
    except sqlite3.Error:
        pass
    _LOCAL.conn = None


def row_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return None if row is None else {k: row[k] for k in row.keys()}


def rows_list(rows) -> list[dict[str, Any]]:
    return [{k: r[k] for k in r.keys()} for r in rows]


def init_schema() -> None:
    conn = get_conn()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL,
            display_name TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'viewer',
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS model_groups (
            group_id TEXT PRIMARY KEY,
            name_ko TEXT NOT NULL,
            name_en TEXT NOT NULL DEFAULT '',
            sort_order INTEGER NOT NULL DEFAULT 0,
            active INTEGER NOT NULL DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS web_tabs (
            web_tab_id TEXT PRIMARY KEY,
            group_id TEXT NOT NULL,
            name_ko TEXT NOT NULL,
            name_en TEXT NOT NULL DEFAULT '',
            sort_order INTEGER NOT NULL DEFAULT 0,
            active INTEGER NOT NULL DEFAULT 1,
            FOREIGN KEY (group_id) REFERENCES model_groups(group_id)
        );

        CREATE TABLE IF NOT EXISTS id_sequence (
            name TEXT PRIMARY KEY,
            last_value INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS trouble_records (
            row_id TEXT PRIMARY KEY,
            web_tab_id TEXT NOT NULL DEFAULT '',
            target_models TEXT NOT NULL DEFAULT '',
            category_type TEXT NOT NULL,
            symptom_ko TEXT NOT NULL DEFAULT '',
            cause_ko TEXT,
            action_ko TEXT,
            group_id TEXT NOT NULL DEFAULT '',
            official_tech_class TEXT,
            power_type TEXT,
            symptom_en TEXT,
            cause_en TEXT,
            action_en TEXT,
            is_new INTEGER NOT NULL DEFAULT 0,
            is_deleted INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            created_by TEXT,
            updated_by TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_tr_tab ON trouble_records(web_tab_id);
        CREATE INDEX IF NOT EXISTS idx_tr_cat ON trouble_records(category_type);
        CREATE INDEX IF NOT EXISTS idx_tr_sym ON trouble_records(symptom_ko);
        CREATE INDEX IF NOT EXISTS idx_tr_del ON trouble_records(is_deleted);

        CREATE TABLE IF NOT EXISTS daily_checks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title_ko TEXT NOT NULL,
            title_en TEXT,
            item_ko TEXT NOT NULL,
            item_en TEXT,
            sort_order INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS i18n_dictionary (
            dict_key TEXT PRIMARY KEY,
            ko TEXT NOT NULL,
            en TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS audit_logs (
            audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
            table_name TEXT NOT NULL,
            record_pk TEXT NOT NULL,
            action TEXT NOT NULL,
            actor TEXT NOT NULL,
            before_json TEXT,
            after_json TEXT,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS backup_logs (
            backup_id INTEGER PRIMARY KEY AUTOINCREMENT,
            file_path TEXT NOT NULL,
            created_at TEXT NOT NULL,
            note TEXT
        );

        CREATE TABLE IF NOT EXISTS source_files (
            kind TEXT PRIMARY KEY,
            original_name TEXT NOT NULL,
            stored_path TEXT NOT NULL,
            size_bytes INTEGER NOT NULL DEFAULT 0,
            uploaded_at TEXT NOT NULL,
            uploaded_by TEXT
        );

        CREATE TABLE IF NOT EXISTS usage_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            event_type TEXT NOT NULL,
            menu_id TEXT NOT NULL DEFAULT '',
            query TEXT NOT NULL DEFAULT '',
            session_id TEXT NOT NULL DEFAULT '',
            ip TEXT NOT NULL DEFAULT '',
            lang TEXT NOT NULL DEFAULT ''
        );
        CREATE INDEX IF NOT EXISTS idx_usage_at ON usage_logs(created_at);
        CREATE INDEX IF NOT EXISTS idx_usage_type ON usage_logs(event_type);
        CREATE INDEX IF NOT EXISTS idx_usage_menu ON usage_logs(menu_id);
        """
    )
    conn.execute(
        "INSERT OR IGNORE INTO id_sequence (name, last_value) VALUES ('trouble_row', 0)"
    )
    conn.commit()


def next_row_id(conn: sqlite3.Connection | None = None) -> str:
    conn = conn or get_conn()
    conn.execute("UPDATE id_sequence SET last_value = last_value + 1 WHERE name = 'trouble_row'")
    value = conn.execute("SELECT last_value FROM id_sequence WHERE name = 'trouble_row'").fetchone()[0]
    return f"TRB-{int(value):05d}"


def sync_sequence_from_row_ids() -> None:
    conn = get_conn()
    rows = conn.execute("SELECT row_id FROM trouble_records").fetchall()
    max_n = 0
    for r in rows:
        rid = r["row_id"] or ""
        if rid.startswith("TRB-"):
            try:
                max_n = max(max_n, int(rid.split("-", 1)[1]))
            except ValueError:
                pass
    conn.execute("UPDATE id_sequence SET last_value = ? WHERE name = 'trouble_row'", (max_n,))
    conn.commit()


def write_audit(table_name: str, record_pk: str, action: str, actor: str, before=None, after=None) -> None:
    get_conn().execute(
        """INSERT INTO audit_logs (table_name, record_pk, action, actor, before_json, after_json, created_at)
           VALUES (?,?,?,?,?,?,?)""",
        (
            table_name,
            record_pk,
            action,
            actor or "system",
            json.dumps(before, ensure_ascii=False) if before is not None else None,
            json.dumps(after, ensure_ascii=False) if after is not None else None,
            now_str(),
        ),
    )
    get_conn().commit()


def blank_unknown(text: str | None) -> str:
    raw = "" if text is None else str(text).strip()
    return "" if raw in {"원인미상", "미기재", "미상", "n/a", "N/A", "unknown", "Unknown", "-"} else raw
