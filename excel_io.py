# -*- coding: utf-8 -*-
"""트러블슈팅_DB.xlsx / 기종_카테고리_정리_전체.xlsx 임포트."""

from __future__ import annotations

import json
import re
from io import BytesIO
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook

from db import get_conn, next_row_id, now_str, sync_sequence_from_row_ids, write_audit

GROUP_SLUGS = [
    ("gmaw_std", ("GMAW", "범용", "Hi/H")),
    ("gmaw_scr", ("SCR", "LIBERO", "HD-AUTO")),
    ("gmaw_robot", ("로봇", "협동")),
    ("saw_digital", ("디지털인버터", "디지털인버터")),
    ("saw_analog", ("아날로그",)),
    ("tig", ("TIG",)),
    ("super_xm", ("SUPER", "XM")),
    ("hg", ("HG", "포터블")),
    ("egw", ("EGW", "캐리지")),
    ("special", ("특수", "가우징", "레이저")),
    ("peri", ("주변", "통신", "레거시")),
]


def _s(v) -> str:
    return "" if v is None else str(v).strip()


def slug_group(name: str, used: set[str]) -> str:
    for gid, keys in GROUP_SLUGS:
        if all(k.lower() in name.lower() for k in keys[:1]) and any(k.lower() in name.lower() for k in keys):
            if gid not in used:
                return gid
    base = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:24] or "group"
    slug = base
    n = 2
    while slug in used:
        slug = f"{base}{n}"
        n += 1
    return slug


def load_html_meta(path: Path) -> dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"groups": [], "models": []}


def import_category_workbook(path: Path, meta_path: Path | None = None) -> dict:
    wb = load_workbook(path, data_only=True)
    ws = wb.active
    meta = load_html_meta(meta_path) if meta_path else {"groups": [], "models": []}
    en_group = {g["name"]: g for g in meta.get("groups", [])}
    en_model = {m["id"]: m for m in meta.get("models", [])}
    html_groups_by_members = {tuple(g.get("memberIds") or []): g for g in meta.get("groups", [])}

    conn = get_conn()
    conn.execute("DELETE FROM web_tabs")
    conn.execute("DELETE FROM model_groups")

    cur_group_name = ""
    cur_group_id = ""
    used = set()
    group_order = 0
    tab_order = 0
    groups_n = tabs_n = 0
    pending_group = None

    for r in ws.iter_rows(min_row=5, values_only=True):
        a, b, c = _s(r[0] if r else None), _s(r[1] if r and len(r) > 1 else None), _s(r[2] if r and len(r) > 2 else None)
        if a:
            cur_group_name = a
            html_g = en_group.get(a)
            if html_g:
                cur_group_id = html_g["id"]
            else:
                cur_group_id = slug_group(a, used)
            used.add(cur_group_id)
            group_order += 1
            name_en = (html_g or {}).get("name_en") or a
            conn.execute(
                "INSERT OR REPLACE INTO model_groups (group_id, name_ko, name_en, sort_order, active) VALUES (?,?,?,?,1)",
                (cur_group_id, cur_group_name, name_en, group_order),
            )
            groups_n += 1
            pending_group = cur_group_id
        if b:
            tab_order += 1
            name_en = (en_model.get(b) or {}).get("name_en") or c or b
            gid = cur_group_id or pending_group or "peri"
            conn.execute(
                "INSERT OR REPLACE INTO web_tabs (web_tab_id, group_id, name_ko, name_en, sort_order, active) VALUES (?,?,?,?,?,1)",
                (b, gid, c or b, name_en, tab_order),
            )
            tabs_n += 1

    # fallback: if category file empty, use html meta
    if tabs_n == 0 and meta.get("models"):
        for i, g in enumerate(meta.get("groups") or [], 1):
            conn.execute(
                "INSERT OR REPLACE INTO model_groups (group_id, name_ko, name_en, sort_order, active) VALUES (?,?,?,?,1)",
                (g["id"], g["name"], g.get("name_en") or g["name"], i),
            )
        member_group = {}
        for g in meta.get("groups") or []:
            for mid in g.get("memberIds") or []:
                member_group[mid] = g["id"]
        for i, m in enumerate(meta.get("models") or [], 1):
            conn.execute(
                "INSERT OR REPLACE INTO web_tabs (web_tab_id, group_id, name_ko, name_en, sort_order, active) VALUES (?,?,?,?,?,1)",
                (m["id"], member_group.get(m["id"], "peri"), m["name"], m.get("name_en") or m["name"], i),
            )
            tabs_n += 1
        groups_n = len(meta.get("groups") or [])

    _ = html_groups_by_members
    conn.commit()
    return {"groups": groups_n, "tabs": tabs_n}


def import_trouble_workbook(path: Path, actor: str = "import") -> dict:
    wb = load_workbook(path, data_only=True)
    conn = get_conn()
    ts = now_str()
    created = updated = skipped = daily_n = 0
    errors: list[str] = []

    if "트러블DB" in wb.sheetnames:
        ws = wb["트러블DB"]
        for i, raw in enumerate(ws.iter_rows(min_row=2, values_only=True), 2):
            if not raw or all(c is None or str(c).strip() == "" for c in raw):
                continue
            target_models = _s(raw[0] if len(raw) > 0 else None)
            category = _s(raw[1] if len(raw) > 1 else None)
            symptom_ko = _s(raw[2] if len(raw) > 2 else None)
            cause_ko = _s(raw[3] if len(raw) > 3 else None)
            action_ko = _s(raw[4] if len(raw) > 4 else None)
            group_name = _s(raw[5] if len(raw) > 5 else None)
            tech = _s(raw[6] if len(raw) > 6 else None)
            power = _s(raw[7] if len(raw) > 7 else None)
            row_id = _s(raw[8] if len(raw) > 8 else None)
            web_tab_id = _s(raw[9] if len(raw) > 9 else None)
            symptom_en = _s(raw[10] if len(raw) > 10 else None)
            cause_en = _s(raw[11] if len(raw) > 11 else None)
            action_en = _s(raw[12] if len(raw) > 12 else None)

            if not symptom_ko or not category:
                skipped += 1
                continue
            if not web_tab_id:
                skipped += 1
                errors.append(f"{i}행: 웹탭ID 없음")
                continue
            if not row_id:
                row_id = next_row_id(conn)

            group_id = ""
            tab = conn.execute("SELECT group_id FROM web_tabs WHERE web_tab_id=?", (web_tab_id,)).fetchone()
            if tab:
                group_id = tab["group_id"]
            elif group_name:
                g = conn.execute("SELECT group_id FROM model_groups WHERE name_ko=?", (group_name,)).fetchone()
                group_id = g["group_id"] if g else ""

            payload = {
                "row_id": row_id,
                "web_tab_id": web_tab_id,
                "target_models": target_models,
                "category_type": category,
                "symptom_ko": symptom_ko,
                "cause_ko": cause_ko,
                "action_ko": action_ko,
                "group_id": group_id,
                "official_tech_class": tech,
                "power_type": power,
                "symptom_en": symptom_en,
                "cause_en": cause_en,
                "action_en": action_en,
            }
            existing = conn.execute("SELECT * FROM trouble_records WHERE row_id=?", (row_id,)).fetchone()
            if existing:
                before = {k: existing[k] for k in existing.keys()}
                conn.execute(
                    """UPDATE trouble_records SET
                        web_tab_id=?, target_models=?, category_type=?, symptom_ko=?, cause_ko=?, action_ko=?,
                        group_id=?, official_tech_class=?, power_type=?, symptom_en=?, cause_en=?, action_en=?,
                        is_deleted=0, updated_at=?, updated_by=?
                    WHERE row_id=?""",
                    (
                        web_tab_id, target_models, category, symptom_ko, cause_ko, action_ko,
                        group_id, tech, power, symptom_en, cause_en, action_en, ts, actor, row_id,
                    ),
                )
                write_audit("trouble_records", row_id, "update", actor, before, payload)
                updated += 1
            else:
                conn.execute(
                    """INSERT INTO trouble_records (
                        row_id, web_tab_id, target_models, category_type, symptom_ko, cause_ko, action_ko,
                        group_id, official_tech_class, power_type, symptom_en, cause_en, action_en,
                        is_new, is_deleted, created_at, updated_at, created_by, updated_by
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,0,0,?,?,?,?)""",
                    (
                        row_id, web_tab_id, target_models, category, symptom_ko, cause_ko, action_ko,
                        group_id, tech, power, symptom_en, cause_en, action_en, ts, ts, actor, actor,
                    ),
                )
                write_audit("trouble_records", row_id, "create", actor, None, payload)
                created += 1

    if "일상점검" in wb.sheetnames:
        conn.execute("DELETE FROM daily_checks")
        ws = wb["일상점검"]
        for i, raw in enumerate(ws.iter_rows(min_row=2, values_only=True), 2):
            if not raw or not _s(raw[0] if len(raw) > 0 else None):
                continue
            conn.execute(
                "INSERT INTO daily_checks (title_ko, item_ko, title_en, item_en, sort_order) VALUES (?,?,?,?,?)",
                (_s(raw[0]), _s(raw[1] if len(raw) > 1 else None), _s(raw[2] if len(raw) > 2 else None), _s(raw[3] if len(raw) > 3 else None), i),
            )
            daily_n += 1

    conn.commit()
    sync_sequence_from_row_ids()
    return {"created": created, "updated": updated, "skipped": skipped, "daily": daily_n, "errors": errors[:40]}


def export_template_bytes() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "트러블DB"
    ws.append(
        [
            "기종", "분류", "증상", "원인", "조치",
            "그룹(웹탭 기준, 참고용)", "공식 기술분류(회사 마스터)", "공식 전원타입(회사 마스터)",
            "행ID", "웹탭ID", "Symptom (EN)", "Cause (EN)", "Action (EN)",
        ]
    )
    bio = BytesIO()
    wb.save(bio)
    return bio.getvalue()
