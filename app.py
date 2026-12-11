# -*- coding: utf-8 -*-
"""용접기 트러블슈팅 대응 시스템."""

from __future__ import annotations

import gzip
import json
import os
import sqlite3
from functools import wraps
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from flask import (
    Flask,
    Response,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    send_from_directory,
    session,
    url_for,
)
from werkzeug.security import check_password_hash

from app_data import build_app_data
from disclaimer import load_disclaimer, save_disclaimer
from page_settings import load_page_settings, save_page_settings
from usage import log_event, menu_stats, overview as usage_overview, popular, search_logs, visit_logs
from backup_job import (
    backup_status,
    ensure_daily_backup,
    restore_backup,
    run_backup,
    safe_backup_path,
    save_settings,
    save_uploaded_backup,
    delete_backup,
)
from boot import boot
from db import (
    BASE_DIR,
    DB_PATH,
    get_conn,
    next_row_id,
    now_str,
    row_dict,
    rows_list,
    write_audit,
)
from excel_io import export_template_bytes, import_category_workbook, import_trouble_workbook
from workbooks import KINDS, file_info, list_workbooks, preview_workbook, save_upload, stored_path

app = Flask(__name__, static_folder="static", template_folder="templates")
app.secret_key = os.environ.get("PNS_TROUBLE_SECRET", "pns-trouble-secret-change-in-production")
app.config["MAX_CONTENT_LENGTH"] = 32 * 1024 * 1024
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.jinja_env.auto_reload = True

boot()


def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    row = get_conn().execute(
        "SELECT id, username, display_name, role, active FROM users WHERE id=? AND active=1", (uid,)
    ).fetchone()
    return row_dict(row)


def is_admin() -> bool:
    user = current_user()
    return bool(user and user["role"] == "admin")


@app.context_processor
def inject_globals():
    return {"current_user": current_user(), "is_admin": is_admin()}


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not is_admin():
            if request.path.startswith("/api/"):
                return jsonify({"ok": False, "error": "관리자 권한이 필요합니다."}), 403
            return redirect(url_for("login", next=request.path))
        return fn(*args, **kwargs)

    return wrapper


@app.before_request
def _daily():
    if request.endpoint not in ("static",):
        try:
            ensure_daily_backup()
        except OSError:
            pass


@app.get("/")
def index():
    return send_file(BASE_DIR / "templates" / "app.html")


@app.get("/static/img/<path:name>")
def img(name):
    return send_from_directory(BASE_DIR / "static" / "img", name)


@app.route("/login", methods=["GET", "POST"])
def login():
    error = ""
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        row = get_conn().execute("SELECT * FROM users WHERE username=? AND active=1", (username,)).fetchone()
        if row and check_password_hash(row["password_hash"], password):
            session["user_id"] = row["id"]
            nxt = request.args.get("next") or (url_for("admin_records") if row["role"] == "admin" else url_for("index"))
            return redirect(nxt)
        error = "아이디 또는 비밀번호가 올바르지 않습니다."
    return render_template("login.html", error=error)


@app.get("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.get("/admin")
@admin_required
def admin_home():
    return redirect(url_for("admin_records"))


@app.get("/admin/records")
@admin_required
def admin_records():
    return render_template("admin_records.html")


@app.get("/admin/groups")
@admin_required
def admin_groups():
    return render_template("admin_groups.html")


@app.get("/admin/upload")
@admin_required
def admin_upload():
    return render_template("admin_upload.html")


@app.get("/admin/backup")
@admin_required
def admin_backup():
    return render_template("admin_backup.html")


@app.get("/admin/audit")
@admin_required
def admin_audit():
    return render_template("admin_audit.html")


@app.get("/admin/disclaimer")
@admin_required
def admin_disclaimer():
    return render_template("admin_disclaimer.html")


@app.get("/admin/usage")
@app.get("/admin/usage/<kind>")
@admin_required
def admin_usage(kind: str = "overview"):
    if kind not in ("overview", "visits", "menus", "searches", "popular"):
        kind = "overview"
    return render_template("admin_usage.html", kind=kind)


@app.get("/api/disclaimer")
def api_disclaimer():
    return jsonify({"ok": True, **load_disclaimer()})


@app.put("/api/admin/disclaimer")
@admin_required
def api_disclaimer_save():
    data = request.get_json(silent=True) or {}
    saved = save_disclaimer(data)
    write_audit("disclaimer", "notice", "update", current_user()["username"], None, saved)
    return jsonify({"ok": True, **saved})


@app.get("/api/page-settings")
def api_page_settings():
    return jsonify({"ok": True, **load_page_settings()})


@app.post("/api/usage")
def api_usage_log():
    data = request.get_json(silent=True) or {}
    forwarded = (request.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
    ip = forwarded or (request.remote_addr or "")
    return jsonify(
        log_event(
            str(data.get("event_type") or ""),
            menu_id=str(data.get("menu_id") or ""),
            query=str(data.get("query") or ""),
            session_id=str(data.get("session_id") or ""),
            ip=ip,
            lang=str(data.get("lang") or ""),
        )
    )


@app.get("/api/admin/usage/<kind>")
@admin_required
def api_admin_usage(kind: str):
    try:
        days = int(request.args.get("days") or 30)
    except (TypeError, ValueError):
        days = 30
    if kind == "overview":
        return jsonify(usage_overview())
    if kind == "visits":
        return jsonify(visit_logs())
    if kind == "menus":
        return jsonify(menu_stats(days))
    if kind == "searches":
        return jsonify(search_logs())
    if kind == "popular":
        return jsonify(popular(days))
    return jsonify({"ok": False, "error": "알 수 없는 구분입니다."}), 404


@app.put("/api/admin/page-settings")
@admin_required
def api_page_settings_save():
    data = request.get_json(silent=True) or {}
    saved = save_page_settings(bool(data.get("history_visible")))
    write_audit("page_settings", "home", "update", current_user()["username"], None, saved)
    return jsonify({"ok": True, **saved})


_app_data_cache: dict[str, Any] = {"stamp": None, "data": None}


def _db_stamp() -> float:
    stamp = 0.0
    for p in (DB_PATH, Path(str(DB_PATH) + "-wal"), Path(str(DB_PATH) + "-shm")):
        try:
            stamp = max(stamp, p.stat().st_mtime)
        except OSError:
            pass
    return stamp


def get_app_data_cached() -> dict:
    stamp = _db_stamp()
    cached = _app_data_cache["data"]
    if cached is not None and _app_data_cache["stamp"] == stamp:
        return cached
    data = build_app_data()
    _app_data_cache["stamp"] = stamp
    _app_data_cache["data"] = data
    return data


def invalidate_app_data_cache() -> None:
    _app_data_cache["stamp"] = None
    _app_data_cache["data"] = None


@app.get("/api/app-data")
def api_app_data():
    data = dict(get_app_data_cached())
    visible = bool(load_page_settings().get("history_visible"))
    data["historyVisible"] = visible
    if not visible:
        data["history"] = []
    return jsonify({"ok": True, "data": data})


@app.after_request
def after_request(resp: Response):
    if request.method in ("POST", "PUT", "DELETE", "PATCH") and (request.path or "").startswith("/api/admin"):
        invalidate_app_data_cache()
    if resp.direct_passthrough:
        return resp
    if "gzip" in (resp.headers.get("Content-Encoding") or ""):
        return resp
    if "gzip" not in (request.headers.get("Accept-Encoding") or ""):
        return resp
    if resp.mimetype not in ("application/json", "text/html", "application/javascript", "text/css"):
        return resp
    data = resp.get_data()
    if not data or len(data) < 1500:
        return resp
    compressed = gzip.compress(data, 5)
    if len(compressed) >= len(data):
        return resp
    resp.set_data(compressed)
    resp.headers["Content-Encoding"] = "gzip"
    resp.headers["Content-Length"] = str(len(compressed))
    vary = resp.headers.get("Vary")
    resp.headers["Vary"] = "Accept-Encoding" if not vary else f"{vary}, Accept-Encoding"
    return resp


@app.get("/api/meta")
def api_meta():
    return jsonify(
        {
            "ok": True,
            "groups": rows_list(get_conn().execute("SELECT * FROM model_groups ORDER BY sort_order").fetchall()),
            "tabs": rows_list(get_conn().execute("SELECT * FROM web_tabs ORDER BY sort_order").fetchall()),
            "user": current_user(),
            "categories": [
                "기종별 트러블",
                "공통 기기이상",
                "용접결함",
                "과거 AS 이력(현장기록)",
                "점검절차",
            ],
        }
    )


@app.get("/api/admin/records")
@admin_required
def api_admin_records():
    q = (request.args.get("q") or "").strip()
    sql = "SELECT * FROM trouble_records WHERE is_deleted=0"
    params: list[Any] = []
    if q:
        like = f"%{q}%"
        sql += " AND (row_id LIKE ? OR symptom_ko LIKE ? OR target_models LIKE ? OR web_tab_id LIKE ?)"
        params.extend([like, like, like, like])
    sql += " ORDER BY row_id DESC LIMIT 800"
    return jsonify({"ok": True, "items": rows_list(get_conn().execute(sql, params).fetchall())})


def _payload(data) -> dict:
    return {
        "web_tab_id": (data.get("web_tab_id") or "").strip(),
        "target_models": (data.get("target_models") or "").strip(),
        "category_type": (data.get("category_type") or "").strip(),
        "symptom_ko": (data.get("symptom_ko") or "").strip(),
        "cause_ko": (data.get("cause_ko") or "").strip(),
        "action_ko": (data.get("action_ko") or "").strip(),
        "group_id": (data.get("group_id") or "").strip(),
        "official_tech_class": (data.get("official_tech_class") or "").strip(),
        "power_type": (data.get("power_type") or "").strip(),
        "symptom_en": (data.get("symptom_en") or "").strip(),
        "cause_en": (data.get("cause_en") or "").strip(),
        "action_en": (data.get("action_en") or "").strip(),
        "is_new": 1 if str(data.get("is_new") or "") in ("1", "true", "True", "on") else 0,
    }


@app.post("/api/admin/records")
@admin_required
def api_admin_create():
    data = request.get_json(silent=True) or request.form
    p = _payload(data)
    if not p["symptom_ko"] or not p["category_type"] or not p["web_tab_id"]:
        return jsonify({"ok": False, "error": "증상, 분류, 웹탭ID는 필수입니다."}), 400
    conn = get_conn()
    if not p["group_id"]:
        tab = conn.execute("SELECT group_id FROM web_tabs WHERE web_tab_id=?", (p["web_tab_id"],)).fetchone()
        p["group_id"] = tab["group_id"] if tab else ""
    row_id = next_row_id(conn)
    ts = now_str()
    actor = current_user()["username"]
    conn.execute(
        """INSERT INTO trouble_records (
            row_id, web_tab_id, target_models, category_type, symptom_ko, cause_ko, action_ko,
            group_id, official_tech_class, power_type, symptom_en, cause_en, action_en,
            is_new, is_deleted, created_at, updated_at, created_by, updated_by
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,?,?,?,?)""",
        (
            row_id, p["web_tab_id"], p["target_models"], p["category_type"], p["symptom_ko"], p["cause_ko"], p["action_ko"],
            p["group_id"], p["official_tech_class"], p["power_type"], p["symptom_en"], p["cause_en"], p["action_en"],
            p["is_new"], ts, ts, actor, actor,
        ),
    )
    conn.commit()
    write_audit("trouble_records", row_id, "create", actor, None, {"row_id": row_id, **p})
    return jsonify({"ok": True, "row_id": row_id})


@app.put("/api/admin/records/<row_id>")
@admin_required
def api_admin_update(row_id: str):
    conn = get_conn()
    existing = conn.execute("SELECT * FROM trouble_records WHERE row_id=?", (row_id,)).fetchone()
    if not existing:
        return jsonify({"ok": False, "error": "레코드를 찾을 수 없습니다."}), 404
    p = _payload(request.get_json(silent=True) or {})
    actor = current_user()["username"]
    before = {k: existing[k] for k in existing.keys()}
    conn.execute(
        """UPDATE trouble_records SET
            web_tab_id=?, target_models=?, category_type=?, symptom_ko=?, cause_ko=?, action_ko=?,
            group_id=?, official_tech_class=?, power_type=?, symptom_en=?, cause_en=?, action_en=?,
            is_new=?, updated_at=?, updated_by=?
        WHERE row_id=?""",
        (
            p["web_tab_id"], p["target_models"], p["category_type"], p["symptom_ko"], p["cause_ko"], p["action_ko"],
            p["group_id"], p["official_tech_class"], p["power_type"], p["symptom_en"], p["cause_en"], p["action_en"],
            p["is_new"], now_str(), actor, row_id,
        ),
    )
    conn.commit()
    write_audit("trouble_records", row_id, "update", actor, before, p)
    return jsonify({"ok": True})


@app.delete("/api/admin/records/<row_id>")
@admin_required
def api_admin_delete(row_id: str):
    conn = get_conn()
    existing = conn.execute("SELECT * FROM trouble_records WHERE row_id=?", (row_id,)).fetchone()
    if not existing:
        return jsonify({"ok": False, "error": "레코드를 찾을 수 없습니다."}), 404
    actor = current_user()["username"]
    before = {k: existing[k] for k in existing.keys()}
    conn.execute(
        "UPDATE trouble_records SET is_deleted=1, updated_at=?, updated_by=? WHERE row_id=?",
        (now_str(), actor, row_id),
    )
    conn.commit()
    write_audit("trouble_records", row_id, "delete", actor, before, None)
    return jsonify({"ok": True})


@app.get("/api/admin/groups")
@admin_required
def api_groups():
    return jsonify(
        {
            "ok": True,
            "groups": rows_list(get_conn().execute("SELECT * FROM model_groups ORDER BY sort_order").fetchall()),
            "tabs": rows_list(get_conn().execute("SELECT * FROM web_tabs ORDER BY sort_order").fetchall()),
        }
    )


@app.post("/api/admin/groups")
@admin_required
def api_create_group():
    data = request.get_json(silent=True) or {}
    group_id = (data.get("group_id") or "").strip()
    name_ko = (data.get("name_ko") or "").strip()
    if not group_id or not name_ko:
        return jsonify({"ok": False, "error": "group_id와 한글명이 필요합니다."}), 400
    conn = get_conn()
    mx = conn.execute("SELECT IFNULL(MAX(sort_order),0) FROM model_groups").fetchone()[0]
    try:
        conn.execute(
            "INSERT INTO model_groups (group_id, name_ko, name_en, sort_order, active) VALUES (?,?,?,?,1)",
            (group_id, name_ko, data.get("name_en") or name_ko, int(data.get("sort_order") or mx + 1)),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        return jsonify({"ok": False, "error": "이미 존재하는 그룹 ID입니다."}), 400
    write_audit("model_groups", group_id, "create", current_user()["username"], None, data)
    return jsonify({"ok": True})


@app.put("/api/admin/groups/<group_id>")
@admin_required
def api_update_group(group_id: str):
    data = request.get_json(silent=True) or {}
    conn = get_conn()
    before = row_dict(conn.execute("SELECT * FROM model_groups WHERE group_id=?", (group_id,)).fetchone())
    if not before:
        return jsonify({"ok": False, "error": "그룹이 없습니다."}), 404
    conn.execute(
        "UPDATE model_groups SET name_ko=?, name_en=?, sort_order=?, active=? WHERE group_id=?",
        (
            data.get("name_ko", before["name_ko"]),
            data.get("name_en", before["name_en"]),
            int(data.get("sort_order", before["sort_order"])),
            int(data.get("active", before["active"])),
            group_id,
        ),
    )
    conn.commit()
    write_audit("model_groups", group_id, "update", current_user()["username"], before, data)
    return jsonify({"ok": True})


@app.delete("/api/admin/groups/<group_id>")
@admin_required
def api_delete_group(group_id: str):
    conn = get_conn()
    before = row_dict(conn.execute("SELECT * FROM model_groups WHERE group_id=?", (group_id,)).fetchone())
    if not before:
        return jsonify({"ok": False, "error": "그룹이 없습니다."}), 404
    tabs = rows_list(conn.execute("SELECT * FROM web_tabs WHERE group_id=?", (group_id,)).fetchall())
    conn.execute("DELETE FROM web_tabs WHERE group_id=?", (group_id,))
    conn.execute("DELETE FROM model_groups WHERE group_id=?", (group_id,))
    conn.commit()
    actor = current_user()["username"]
    for tab in tabs:
        write_audit("web_tabs", tab["web_tab_id"], "delete", actor, tab, None)
    write_audit("model_groups", group_id, "delete", actor, before, None)
    return jsonify({"ok": True})


@app.post("/api/admin/tabs")
@admin_required
def api_create_tab():
    data = request.get_json(silent=True) or {}
    web_tab_id = (data.get("web_tab_id") or "").strip()
    group_id = (data.get("group_id") or "").strip()
    name_ko = (data.get("name_ko") or "").strip()
    if not web_tab_id or not group_id or not name_ko:
        return jsonify({"ok": False, "error": "탭 ID, 그룹, 이름이 필요합니다."}), 400
    conn = get_conn()
    mx = conn.execute("SELECT IFNULL(MAX(sort_order),0) FROM web_tabs WHERE group_id=?", (group_id,)).fetchone()[0]
    try:
        conn.execute(
            "INSERT INTO web_tabs (web_tab_id, group_id, name_ko, name_en, sort_order, active) VALUES (?,?,?,?,?,1)",
            (web_tab_id, group_id, name_ko, data.get("name_en") or name_ko, int(data.get("sort_order") or mx + 1)),
        )
        conn.commit()
    except sqlite3.IntegrityError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    write_audit("web_tabs", web_tab_id, "create", current_user()["username"], None, data)
    return jsonify({"ok": True})


@app.put("/api/admin/tabs/<web_tab_id>")
@admin_required
def api_update_tab(web_tab_id: str):
    data = request.get_json(silent=True) or {}
    conn = get_conn()
    before = row_dict(conn.execute("SELECT * FROM web_tabs WHERE web_tab_id=?", (web_tab_id,)).fetchone())
    if not before:
        return jsonify({"ok": False, "error": "탭이 없습니다."}), 404
    conn.execute(
        "UPDATE web_tabs SET group_id=?, name_ko=?, name_en=?, sort_order=?, active=? WHERE web_tab_id=?",
        (
            data.get("group_id", before["group_id"]),
            data.get("name_ko", before["name_ko"]),
            data.get("name_en", before["name_en"]),
            int(data.get("sort_order", before["sort_order"])),
            int(data.get("active", before["active"])),
            web_tab_id,
        ),
    )
    conn.commit()
    write_audit("web_tabs", web_tab_id, "update", current_user()["username"], before, data)
    return jsonify({"ok": True})


@app.delete("/api/admin/tabs/<web_tab_id>")
@admin_required
def api_delete_tab(web_tab_id: str):
    conn = get_conn()
    before = row_dict(conn.execute("SELECT * FROM web_tabs WHERE web_tab_id=?", (web_tab_id,)).fetchone())
    if not before:
        return jsonify({"ok": False, "error": "탭이 없습니다."}), 404
    conn.execute("DELETE FROM web_tabs WHERE web_tab_id=?", (web_tab_id,))
    conn.commit()
    write_audit("web_tabs", web_tab_id, "delete", current_user()["username"], before, None)
    return jsonify({"ok": True})


@app.get("/api/admin/workbooks")
@admin_required
def api_workbooks():
    return jsonify({"ok": True, "items": list_workbooks()})


@app.get("/api/admin/workbooks/<kind>/preview")
@admin_required
def api_workbook_preview(kind: str):
    if kind not in KINDS:
        return jsonify({"ok": False, "error": "알 수 없는 파일 종류입니다."}), 404
    data = preview_workbook(
        kind,
        sheet=request.args.get("sheet"),
        offset=int(request.args.get("offset") or 0),
        limit=int(request.args.get("limit") or 80),
    )
    status = 200 if data.get("ok") else 404
    return jsonify(data), status


@app.get("/api/admin/workbooks/<kind>/download")
@admin_required
def api_workbook_download(kind: str):
    if kind not in KINDS:
        return jsonify({"ok": False, "error": "알 수 없는 파일 종류입니다."}), 404
    path = stored_path(kind)
    if not path.exists():
        return jsonify({"ok": False, "error": "업로드된 파일이 없습니다."}), 404
    info = file_info(kind)
    name = (info or {}).get("download_name") or path.name
    ascii_name = "trouble_db.xlsx" if kind == "trouble_db" else "category.xlsx"
    return send_file(
        path,
        as_attachment=True,
        download_name=name,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        max_age=0,
    )


def _save_and_import(kind: str, file_storage, actor: str) -> dict:
    if not file_storage or not file_storage.filename:
        return {"ok": False, "error": "엑셀 파일을 선택하세요."}
    if not file_storage.filename.lower().endswith((".xlsx", ".xlsm")):
        return {"ok": False, "error": "xlsx 파일만 업로드할 수 있습니다."}
    tmp = NamedTemporaryFile(delete=False, suffix=".xlsx")
    file_storage.save(tmp.name)
    tmp.close()
    try:
        info = save_upload(kind, tmp.name, file_storage.filename, actor)
        if kind == "category":
            meta = BASE_DIR / "data" / "html_meta.json"
            imported = import_category_workbook(stored_path(kind), meta if meta.exists() else None)
        else:
            imported = import_trouble_workbook(stored_path(kind), actor=actor)
        return {"ok": True, "file": info, "import": imported}
    finally:
        try:
            os.unlink(tmp.name)
        except OSError:
            pass


@app.post("/api/admin/workbooks/<kind>/upload")
@admin_required
def api_workbook_upload(kind: str):
    if kind not in KINDS:
        return jsonify({"ok": False, "error": "알 수 없는 파일 종류입니다."}), 404
    result = _save_and_import(kind, request.files.get("file"), current_user()["username"])
    status = 200 if result.get("ok") else 400
    return jsonify(result), status


@app.post("/api/admin/upload")
@admin_required
def api_upload():
    result = _save_and_import("trouble_db", request.files.get("file"), current_user()["username"])
    status = 200 if result.get("ok") else 400
    return jsonify(result), status


@app.get("/api/admin/template.xlsx")
@admin_required
def api_template():
    return Response(
        export_template_bytes(),
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=troubleshooting_DB_template.xlsx"},
    )


@app.get("/api/admin/audit")
@admin_required
def api_audit():
    q = (request.args.get("q") or "").strip()
    sql = "SELECT * FROM audit_logs"
    params: list[Any] = []
    if q:
        sql += " WHERE record_pk LIKE ? OR actor LIKE ? OR table_name LIKE ?"
        like = f"%{q}%"
        params.extend([like, like, like])
    sql += " ORDER BY audit_id DESC LIMIT 300"
    items = []
    for r in get_conn().execute(sql, params).fetchall():
        item = {k: r[k] for k in r.keys()}
        for key in ("before_json", "after_json"):
            if item.get(key):
                try:
                    item[key] = json.loads(item[key])
                except json.JSONDecodeError:
                    pass
        items.append(item)
    return jsonify({"ok": True, "items": items})


@app.delete("/api/admin/audit/<int:audit_id>")
@admin_required
def api_audit_delete(audit_id: int):
    conn = get_conn()
    row = conn.execute("SELECT audit_id FROM audit_logs WHERE audit_id=?", (audit_id,)).fetchone()
    if not row:
        return jsonify({"ok": False, "error": "이력을 찾을 수 없습니다."}), 404
    conn.execute("DELETE FROM audit_logs WHERE audit_id=?", (audit_id,))
    conn.commit()
    return jsonify({"ok": True})


@app.delete("/api/admin/audit")
@admin_required
def api_audit_clear():
    conn = get_conn()
    cur = conn.execute("DELETE FROM audit_logs")
    conn.commit()
    return jsonify({"ok": True, "deleted": cur.rowcount})


@app.get("/api/admin/backups")
@admin_required
def api_backups():
    return jsonify(backup_status())


@app.post("/api/admin/backup")
@admin_required
def api_backup_now():
    return jsonify(run_backup(note=f"manual:{current_user()['username']}"))


@app.post("/api/admin/backups/settings")
@admin_required
def api_backup_settings():
    data = request.get_json(silent=True) or {}
    auto = data.get("auto_daily")
    if auto is None:
        return jsonify({"ok": False, "error": "auto_daily 값이 필요합니다."}), 400
    try:
        hour = int(data.get("hour", 2))
        minute = int(data.get("minute", 0))
        keep_days = int(data.get("keep_days", 30))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "시각과 보관 기간은 숫자여야 합니다."}), 400
    settings = save_settings(bool(auto), hour, minute, keep_days)
    if settings["auto_daily"]:
        ensure_daily_backup()
    return jsonify({"ok": True, **backup_status()})


@app.get("/api/admin/backups/<path:name>/download")
@admin_required
def api_backup_download(name: str):
    path = safe_backup_path(name)
    if not path:
        return jsonify({"ok": False, "error": "백업 파일을 찾을 수 없습니다."}), 404
    return send_file(path, as_attachment=True, download_name=path.name)


@app.post("/api/admin/backups/<path:name>/restore")
@admin_required
def api_backup_restore(name: str):
    path = safe_backup_path(name)
    if not path:
        return jsonify({"ok": False, "error": "백업 파일을 찾을 수 없습니다."}), 404
    actor = current_user()["username"]
    out = restore_backup(path, actor)
    if out.get("ok"):
        write_audit("source_files", "db", "restore", actor, None, {"file_name": path.name})
    return jsonify(out)


@app.delete("/api/admin/backups/<path:name>")
@admin_required
def api_backup_delete(name: str):
    out = delete_backup(name)
    if out.get("ok"):
        write_audit("source_files", "db", "delete", current_user()["username"], {"file_name": name}, None)
    return jsonify(out)


@app.post("/api/admin/backups/upload")
@admin_required
def api_backup_upload():
    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify({"ok": False, "error": "DB 파일을 선택하세요."}), 400
    restore = str(request.form.get("restore") or "") in ("1", "true", "on")
    actor = current_user()["username"]
    tmp = NamedTemporaryFile(delete=False, suffix=".db")
    try:
        f.save(tmp.name)
        tmp.close()
        out = save_uploaded_backup(Path(tmp.name), f.filename, restore, actor)
    finally:
        try:
            os.unlink(tmp.name)
        except OSError:
            pass
    if out.get("ok") and out.get("restored"):
        write_audit("source_files", "db", "restore", actor, None, {"original_name": f.filename})
    return jsonify(out)


if __name__ == "__main__":
    print("용접기 트러블슈팅 대응 시스템")
    print("로컬: http://127.0.0.1:5005")
    print("외부: http://43.201.229.107:5005")
    app.run(host="0.0.0.0", port=5005, debug=False)
