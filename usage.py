# -*- coding: utf-8 -*-
"""홈 접속·메뉴·검색 이용 로그."""

from __future__ import annotations

from datetime import datetime, timedelta

from db import get_conn, now_str, rows_list

MENU_LABELS = {
    "search": "증상 검색",
    "wizard": "단계별 진단",
    "common": "공통 점검포인트",
    "duty": "사용률 확인",
    "machine": "공통 기기이상",
    "weld": "용접결함",
    "daily": "일상 점검",
    "history": "과거 AS 이력",
}
ALLOWED_EVENTS = {"visit", "menu", "search"}
ALLOWED_MENUS = set(MENU_LABELS)


def menu_label(menu_id: str) -> str:
    return MENU_LABELS.get(menu_id or "", menu_id or "-")


def _client_ip(req) -> str:
    forwarded = (req.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
    return forwarded or (req.remote_addr or "")


def log_event(event_type: str, menu_id: str = "", query: str = "", session_id: str = "", ip: str = "", lang: str = "") -> dict:
    event_type = (event_type or "").strip().lower()
    if event_type not in ALLOWED_EVENTS:
        return {"ok": False, "error": "알 수 없는 이벤트입니다."}
    menu_id = (menu_id or "").strip()[:40]
    if menu_id and menu_id not in ALLOWED_MENUS:
        menu_id = ""
    query = " ".join((query or "").strip().split())[:80]
    session_id = (session_id or "").strip()[:64]
    ip = (ip or "").strip()[:64]
    lang = "en" if (lang or "").lower().startswith("en") else "ko"
    if event_type == "search" and not query:
        return {"ok": True, "skipped": True}
    conn = get_conn()
    since = (datetime.now() - timedelta(seconds=20)).strftime("%Y-%m-%d %H:%M:%S")
    if session_id:
        dup = conn.execute(
            """SELECT id FROM usage_logs
               WHERE session_id=? AND event_type=? AND menu_id=? AND query=? AND created_at>=?
               LIMIT 1""",
            (session_id, event_type, menu_id, query, since),
        ).fetchone()
        if dup:
            return {"ok": True, "skipped": True}
    conn.execute(
        """INSERT INTO usage_logs (created_at, event_type, menu_id, query, session_id, ip, lang)
           VALUES (?,?,?,?,?,?,?)""",
        (now_str(), event_type, menu_id, query, session_id, ip, lang),
    )
    conn.commit()
    cutoff = (datetime.now() - timedelta(days=180)).strftime("%Y-%m-%d %H:%M:%S")
    conn.execute("DELETE FROM usage_logs WHERE created_at < ?", (cutoff,))
    conn.commit()
    return {"ok": True}


def _count(sql: str, params: tuple = ()) -> int:
    row = get_conn().execute(sql, params).fetchone()
    return int(row[0] if row else 0)


def overview() -> dict:
    today = datetime.now().strftime("%Y-%m-%d")
    conn = get_conn()
    visits_today = _count("SELECT COUNT(*) FROM usage_logs WHERE event_type='visit' AND created_at>=?", (today,))
    sessions_today = _count(
        "SELECT COUNT(DISTINCT session_id) FROM usage_logs WHERE created_at>=? AND session_id<>''", (today,)
    )
    searches_today = _count("SELECT COUNT(*) FROM usage_logs WHERE event_type='search' AND created_at>=?", (today,))
    top_menu = conn.execute(
        """SELECT menu_id, COUNT(*) AS n FROM usage_logs
           WHERE event_type='menu' AND created_at>=? AND menu_id<>''
           GROUP BY menu_id ORDER BY n DESC LIMIT 1""",
        (today,),
    ).fetchone()
    recent = rows_list(
        conn.execute(
            """SELECT created_at, event_type, menu_id, query, session_id, ip, lang
               FROM usage_logs ORDER BY id DESC LIMIT 30"""
        ).fetchall()
    )
    for item in recent:
        item["menu_label"] = menu_label(item.get("menu_id") or "")
    return {
        "ok": True,
        "visits_today": visits_today,
        "sessions_today": sessions_today,
        "searches_today": searches_today,
        "top_menu": menu_label(top_menu["menu_id"]) if top_menu else "-",
        "top_menu_count": int(top_menu["n"]) if top_menu else 0,
        "recent": recent,
    }


def visit_logs(limit: int = 200) -> dict:
    items = rows_list(
        get_conn().execute(
            """SELECT created_at, event_type, menu_id, query, session_id, ip, lang
               FROM usage_logs WHERE event_type IN ('visit','menu')
               ORDER BY id DESC LIMIT ?""",
            (limit,),
        ).fetchall()
    )
    for item in items:
        item["menu_label"] = menu_label(item.get("menu_id") or "")
    return {"ok": True, "items": items}


def menu_stats(days: int = 30) -> dict:
    since = (datetime.now() - timedelta(days=max(1, days))).strftime("%Y-%m-%d")
    rows = rows_list(
        get_conn().execute(
            """SELECT menu_id, COUNT(*) AS n FROM usage_logs
               WHERE event_type='menu' AND created_at>=? AND menu_id<>''
               GROUP BY menu_id ORDER BY n DESC""",
            (since,),
        ).fetchall()
    )
    items = [{"menu_id": r["menu_id"], "menu_label": menu_label(r["menu_id"]), "count": r["n"]} for r in rows]
    return {"ok": True, "days": days, "items": items}


def search_logs(limit: int = 200) -> dict:
    items = rows_list(
        get_conn().execute(
            """SELECT created_at, query, menu_id, session_id, ip, lang
               FROM usage_logs WHERE event_type='search' AND query<>''
               ORDER BY id DESC LIMIT ?""",
            (limit,),
        ).fetchall()
    )
    return {"ok": True, "items": items}


def popular(days: int = 30) -> dict:
    since = (datetime.now() - timedelta(days=max(1, days))).strftime("%Y-%m-%d")
    menus = rows_list(
        get_conn().execute(
            """SELECT menu_id, COUNT(*) AS n FROM usage_logs
               WHERE event_type='menu' AND created_at>=? AND menu_id<>''
               GROUP BY menu_id ORDER BY n DESC LIMIT 12""",
            (since,),
        ).fetchall()
    )
    queries = rows_list(
        get_conn().execute(
            """SELECT query, COUNT(*) AS n FROM usage_logs
               WHERE event_type='search' AND created_at>=? AND query<>''
               GROUP BY query ORDER BY n DESC LIMIT 20""",
            (since,),
        ).fetchall()
    )
    return {
        "ok": True,
        "days": days,
        "menus": [{"menu_id": r["menu_id"], "menu_label": menu_label(r["menu_id"]), "count": r["n"]} for r in menus],
        "queries": queries,
    }
