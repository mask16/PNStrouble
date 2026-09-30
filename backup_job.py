# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import shutil
import sqlite3
import threading
from datetime import datetime, timedelta
from pathlib import Path

from db import BACKUP_DIR, DB_PATH, close_conn, ensure_dirs, get_conn, now_str

_LOCK = threading.Lock()
SETTINGS_PATH = BACKUP_DIR / "settings.json"
DAILY_DIR = BACKUP_DIR / "daily"
MANUAL_DIR = BACKUP_DIR / "manual"
SQLITE_MAGIC = b"SQLite format 3\x00"


def _settings() -> dict:
    ensure_dirs()
    data = {"auto_daily": True, "hour": 2, "minute": 0, "keep_days": 30}
    if SETTINGS_PATH.exists():
        try:
            loaded = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data["auto_daily"] = bool(loaded.get("auto_daily", True))
                data["hour"] = max(0, min(23, int(loaded.get("hour", 2))))
                data["minute"] = max(0, min(59, int(loaded.get("minute", 0))))
                data["keep_days"] = max(1, min(3650, int(loaded.get("keep_days", 30))))
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            pass
    return data


def save_settings(auto_daily: bool, hour: int = 2, minute: int = 0, keep_days: int = 30) -> dict:
    ensure_dirs()
    data = {
        "auto_daily": bool(auto_daily),
        "hour": max(0, min(23, int(hour))),
        "minute": max(0, min(59, int(minute))),
        "keep_days": max(1, min(3650, int(keep_days))),
    }
    SETTINGS_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def _is_sqlite(path: Path) -> bool:
    try:
        with path.open("rb") as f:
            return f.read(16) == SQLITE_MAGIC
    except OSError:
        return False


def _rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(BACKUP_DIR.resolve()).as_posix()
    except ValueError:
        return path.name


def _log(path: Path | None, note: str, result: str = "성공", error: str = "", kind: str = "") -> None:
    conn = get_conn()
    conn.execute(
        "INSERT INTO backup_logs (file_path, created_at, note) VALUES (?,?,?)",
        (
            _rel(path) if path else "",
            now_str(),
            json.dumps({"note": note, "result": result, "error": error, "kind": kind}, ensure_ascii=False),
        ),
    )
    conn.commit()


def _parse_note(raw: str | None) -> dict:
    text = raw or ""
    try:
        data = json.loads(text)
        if isinstance(data, dict) and "result" in data:
            return {
                "note": data.get("note") or "",
                "result": data.get("result") or "성공",
                "error": data.get("error") or "",
                "kind": data.get("kind") or "",
            }
    except json.JSONDecodeError:
        pass
    kind = "자동" if ("daily" in text or "auto" in text) else "업로드" if "upload" in text else "수동"
    if text.startswith("fail"):
        return {"note": text, "result": "실패", "error": text.split(":", 2)[-1], "kind": kind}
    return {"note": text, "result": "성공", "error": "", "kind": kind}


def _kind_from_path(name: str) -> str:
    n = name.replace("\\", "/")
    if "/daily/" in f"/{n}" or "_auto" in n or "pns_as_daily" in n:
        return "일일자동"
    if "upload" in n:
        return "업로드"
    return "수동"


def _copy_db(dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    src = get_conn()
    dst = sqlite3.connect(str(dest))
    try:
        src.backup(dst)
        dst.commit()
    finally:
        dst.close()


def _prune(keep_days: int) -> None:
    cutoff = datetime.now() - timedelta(days=max(1, keep_days))
    for path in BACKUP_DIR.rglob("*.db"):
        try:
            if datetime.fromtimestamp(path.stat().st_mtime) < cutoff:
                path.unlink()
        except OSError:
            pass


def next_run_at(now: datetime | None = None) -> str:
    s = _settings()
    now = now or datetime.now()
    due = now.replace(hour=s["hour"], minute=s["minute"], second=0, microsecond=0)
    today = now.strftime("%Y%m%d")
    today_done = (DAILY_DIR / f"pns_as_daily_{today}.db").exists() or any(
        BACKUP_DIR.glob(f"*_{today}_auto.db")
    )
    if today_done or now >= due:
        due = due + timedelta(days=1)
    return due.strftime("%Y-%m-%d %H:%M")


def run_backup(note: str = "manual") -> dict:
    ensure_dirs()
    if not DB_PATH.exists():
        _log(None, note, "실패", "DB 파일이 없습니다.", "자동" if note.startswith("daily") else "수동")
        return {"ok": False, "error": "DB 파일이 없습니다."}
    stamp = datetime.now()
    day = stamp.strftime("%Y%m%d")
    time = stamp.strftime("%H%M%S")
    auto = note.startswith("daily")
    kind = "자동" if auto else "수동"
    try:
        with _LOCK:
            if auto:
                dest = DAILY_DIR / f"pns_as_daily_{day}.db"
                if dest.exists():
                    return {"ok": True, "path": _rel(dest), "file_name": _rel(dest), "skipped": True, "created_at": now_str()}
            else:
                dest = MANUAL_DIR / f"pns_as_manual_{day}_{time}.db"
            _copy_db(dest)
            _log(dest, note, "성공", "", kind)
        _prune(_settings()["keep_days"])
        return {"ok": True, "path": _rel(dest), "file_name": _rel(dest), "created_at": now_str(), "skipped": False}
    except Exception as exc:
        _log(None, note, "실패", str(exc), kind)
        return {"ok": False, "error": str(exc)}


def ensure_daily_backup() -> None:
    s = _settings()
    if not s["auto_daily"]:
        return
    now = datetime.now()
    due = now.replace(hour=s["hour"], minute=s["minute"], second=0, microsecond=0)
    dest = DAILY_DIR / f"pns_as_daily_{now.strftime('%Y%m%d')}.db"
    if dest.exists():
        return
    if now >= due:
        run_backup("daily-auto")


def save_uploaded_backup(src: Path, original_name: str, restore: bool, actor: str) -> dict:
    ensure_dirs()
    if not _is_sqlite(src):
        return {"ok": False, "error": "SQLite DB 파일이 아닙니다."}
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = MANUAL_DIR / f"pns_as_upload_{stamp}.db"
    with _LOCK:
        shutil.copy2(src, dest)
        _log(dest, f"upload:{actor}:{original_name}", "성공", "", "업로드")
    result = {"ok": True, "file_name": _rel(dest), "restored": False}
    if restore:
        restored = restore_backup(dest, actor)
        if not restored.get("ok"):
            return restored
        result["restored"] = True
    return result


def restore_backup(src: Path, actor: str) -> dict:
    if not src.exists():
        return {"ok": False, "error": "백업 파일이 없습니다."}
    if not _is_sqlite(src):
        return {"ok": False, "error": "SQLite DB 파일이 아닙니다."}
    with _LOCK:
        close_conn()
        tmp = DB_PATH.with_suffix(".db.restore")
        shutil.copy2(src, tmp)
        for extra in (Path(str(DB_PATH) + "-wal"), Path(str(DB_PATH) + "-shm")):
            if extra.exists():
                try:
                    extra.unlink()
                except OSError:
                    pass
        shutil.move(str(tmp), str(DB_PATH))
        get_conn()
        _log(src, f"restore:{actor}", "성공", "", "복원")
    return {"ok": True, "file_name": _rel(src)}


def safe_backup_path(name: str) -> Path | None:
    raw = (name or "").replace("\\", "/").strip("/")
    if not raw.endswith(".db") or ".." in raw.split("/"):
        return None
    path = (BACKUP_DIR / raw).resolve()
    root = BACKUP_DIR.resolve()
    if path.exists() and (path == root or root in path.parents):
        return path
    base = Path(raw).name
    matches = [p for p in BACKUP_DIR.rglob(base) if p.is_file()]
    return matches[0] if len(matches) == 1 else None


def delete_backup(name: str) -> dict:
    path = safe_backup_path(name)
    if not path:
        return {"ok": False, "error": "백업 파일을 찾을 수 없습니다."}
    rel = _rel(path)
    with _LOCK:
        try:
            path.unlink()
        except OSError as exc:
            return {"ok": False, "error": str(exc)}
        conn = get_conn()
        conn.execute("DELETE FROM backup_logs WHERE file_path=? OR file_path LIKE ?", (rel, f"%{path.name}"))
        conn.commit()
    return {"ok": True, "file_name": rel}


def list_backups(limit: int = 80) -> list[dict]:
    ensure_dirs()
    logs = {}
    for r in get_conn().execute("SELECT * FROM backup_logs ORDER BY created_at DESC").fetchall():
        key = Path(str(r["file_path"] or "")).name
        if key:
            logs.setdefault(key, r)
    items = []
    files = sorted((p for p in BACKUP_DIR.rglob("*.db")), key=lambda p: p.stat().st_mtime, reverse=True)
    for path in files:
        log = logs.get(path.name)
        rel = _rel(path)
        kind = _kind_from_path(rel)
        parsed = _parse_note(log["note"] if log else "")
        items.append(
            {
                "file_name": rel,
                "file_path": str(path),
                "created_at": log["created_at"] if log else datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                "note": parsed["note"] or kind,
                "kind": kind,
                "size_bytes": path.stat().st_size,
            }
        )
        if len(items) >= limit:
            break
    return items


def list_history(limit: int = 30) -> list[dict]:
    rows = get_conn().execute("SELECT * FROM backup_logs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    items = []
    for r in rows:
        parsed = _parse_note(r["note"])
        rel = str(r["file_path"] or "")
        size = 0
        if rel:
            p = BACKUP_DIR / rel
            if p.exists():
                size = p.stat().st_size
        kind = parsed["kind"] or _kind_from_path(rel)
        if kind == "일일자동":
            kind = "자동"
        items.append(
            {
                "created_at": r["created_at"],
                "kind": kind or "수동",
                "result": parsed["result"],
                "file_name": rel or "",
                "size_bytes": size,
                "error": parsed["error"] or "",
            }
        )
    return items


def backup_status() -> dict:
    s = _settings()
    items = list_backups()
    today = datetime.now().strftime("%Y%m%d")
    today_auto = next((i for i in items if i["kind"] == "일일자동" and today in i["file_name"]), None)
    last_ok = next((h for h in list_history(50) if h["result"] == "성공" and h["file_name"]), None)
    db_size = DB_PATH.stat().st_size if DB_PATH.exists() else 0
    return {
        "ok": True,
        "auto_daily": s["auto_daily"],
        "hour": s["hour"],
        "minute": s["minute"],
        "keep_days": s["keep_days"],
        "run_time": f"{s['hour']:02d}:{s['minute']:02d}",
        "next_run": next_run_at() if s["auto_daily"] else "-",
        "today_auto_done": bool(today_auto),
        "today_auto": today_auto,
        "last_success": last_ok["created_at"] if last_ok else (items[0]["created_at"] if items else "-"),
        "last_file": last_ok["file_name"] if last_ok else (items[0]["file_name"] if items else "-"),
        "last_backup": items[0] if items else None,
        "count": len(items),
        "total_bytes": sum(i["size_bytes"] for i in items),
        "db_size": db_size,
        "backup_dir": str(BACKUP_DIR).replace("\\", "/"),
        "items": items,
        "history": list_history(),
    }
