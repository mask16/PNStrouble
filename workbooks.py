# -*- coding: utf-8 -*-
"""관리자 엑셀 원본 저장·미리보기·다운로드."""

from __future__ import annotations

import shutil
from pathlib import Path

from openpyxl import load_workbook

from db import BASE_DIR, SOURCE_DIR, UPLOAD_DIR, get_conn, now_str, row_dict, write_audit

KINDS = {
    "trouble_db": {
        "label": "트러블슈팅_DB",
        "download_name": "트러블슈팅_DB.xlsx",
        "stored": "trouble_db.xlsx",
        "patterns": ("*트러블슈팅_DB*.xlsx", "*DB*.xlsx"),
    },
    "category": {
        "label": "기종_카테고리_정리_전체",
        "download_name": "기종_카테고리_정리_전체.xlsx",
        "stored": "category.xlsx",
        "patterns": ("*카테고리*.xlsx",),
    },
}

DESKTOP_SRC = Path(r"c:\Users\AdministratorB\Desktop\trouble")


def stored_path(kind: str) -> Path:
    return UPLOAD_DIR / KINDS[kind]["stored"]


def file_info(kind: str) -> dict | None:
    if kind not in KINDS:
        return None
    row = row_dict(get_conn().execute("SELECT * FROM source_files WHERE kind=?", (kind,)).fetchone())
    path = stored_path(kind)
    exists = path.exists()
    info = {
        "kind": kind,
        "label": KINDS[kind]["label"],
        "download_name": KINDS[kind]["download_name"],
        "exists": exists,
        "original_name": (row or {}).get("original_name") or (path.name if exists else ""),
        "size_bytes": path.stat().st_size if exists else (row or {}).get("size_bytes") or 0,
        "uploaded_at": (row or {}).get("uploaded_at") or "",
        "uploaded_by": (row or {}).get("uploaded_by") or "",
    }
    return info


def list_workbooks() -> list[dict]:
    return [file_info(k) for k in KINDS]


def _register(kind: str, original_name: str, actor: str) -> None:
    path = stored_path(kind)
    get_conn().execute(
        """INSERT INTO source_files (kind, original_name, stored_path, size_bytes, uploaded_at, uploaded_by)
           VALUES (?,?,?,?,?,?)
           ON CONFLICT(kind) DO UPDATE SET
             original_name=excluded.original_name,
             stored_path=excluded.stored_path,
             size_bytes=excluded.size_bytes,
             uploaded_at=excluded.uploaded_at,
             uploaded_by=excluded.uploaded_by
        """,
        (kind, original_name, str(path), path.stat().st_size if path.exists() else 0, now_str(), actor),
    )
    get_conn().commit()
    write_audit("source_files", kind, "update", actor, None, {"original_name": original_name})


def save_upload(kind: str, src: Path | str, original_name: str, actor: str) -> dict:
    if kind not in KINDS:
        raise ValueError("알 수 없는 파일 종류입니다.")
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    dest = stored_path(kind)
    shutil.copy2(src, dest)
    _register(kind, original_name, actor)
    return file_info(kind)


def _find_seed(kind: str) -> Path | None:
    for folder in (SOURCE_DIR, DESKTOP_SRC):
        if not folder.exists():
            continue
        for pat in KINDS[kind]["patterns"]:
            hits = [p for p in folder.glob(pat) if p.is_file()]
            if hits:
                return hits[0]
    return None


def seed_workbooks_if_missing() -> None:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    for kind in KINDS:
        dest = stored_path(kind)
        if dest.exists():
            if not get_conn().execute("SELECT 1 FROM source_files WHERE kind=?", (kind,)).fetchone():
                _register(kind, dest.name, "seed")
            continue
        src = _find_seed(kind)
        if src:
            shutil.copy2(src, dest)
            _register(kind, src.name, "seed")


def preview_workbook(kind: str, sheet: str | None = None, offset: int = 0, limit: int = 80) -> dict:
    path = stored_path(kind)
    if not path.exists():
        return {"ok": False, "error": "업로드된 파일이 없습니다."}
    offset = max(0, int(offset or 0))
    limit = max(1, min(int(limit or 80), 200))
    wb = load_workbook(path, read_only=True, data_only=True)
    sheets = list(wb.sheetnames)
    if sheet in sheets:
        name = sheet
    elif kind == "trouble_db" and "트러블DB" in sheets:
        name = "트러블DB"
    else:
        name = sheets[0] if sheets else None
    if not name:
        wb.close()
        return {"ok": True, "sheets": [], "sheet": "", "total": 0, "offset": 0, "rows": []}
    ws = wb[name]
    rows: list[list[str]] = []
    total = 0
    for i, raw in enumerate(ws.iter_rows(values_only=True)):
        total += 1
        if i < offset:
            continue
        if len(rows) >= limit:
            continue
        cells = []
        for c in list(raw[:18] if raw else []):
            if c is None:
                cells.append("")
            else:
                cells.append(str(c))
        rows.append(cells)
    wb.close()
    return {
        "ok": True,
        "kind": kind,
        "label": KINDS[kind]["label"],
        "sheets": sheets,
        "sheet": name,
        "total": total,
        "offset": offset,
        "limit": limit,
        "rows": rows,
        "file": file_info(kind),
    }
