# -*- coding: utf-8 -*-
"""프로토타입 DATA JSON 형태로 DB를 조립한다."""

from __future__ import annotations

import json
from pathlib import Path

from db import BASE_DIR, blank_unknown, get_conn, rows_list

COMMON_TAB = "공통(전기종)"


def _loc(ko: str | None, en: str | None) -> tuple[str, str, bool]:
    ko = ko or ""
    en = (en or "").strip()
    return ko, en, bool(en)


def build_app_data() -> dict:
    conn = get_conn()
    groups = rows_list(conn.execute("SELECT * FROM model_groups WHERE active=1 ORDER BY sort_order, name_ko").fetchall())
    tabs = rows_list(conn.execute("SELECT * FROM web_tabs WHERE active=1 ORDER BY sort_order, name_ko").fetchall())
    records = rows_list(
        conn.execute(
            "SELECT * FROM trouble_records WHERE is_deleted=0 ORDER BY web_tab_id, symptom_ko, row_id"
        ).fetchall()
    )
    daily_rows = rows_list(conn.execute("SELECT * FROM daily_checks ORDER BY sort_order, id").fetchall())

    group_out = []
    for g in groups:
        member_ids = [t["web_tab_id"] for t in tabs if t["group_id"] == g["group_id"]]
        group_out.append(
            {
                "id": g["group_id"],
                "name": g["name_ko"],
                "name_en": g["name_en"] or g["name_ko"],
                "memberIds": member_ids,
            }
        )

    by_tab: dict[str, list] = {}
    machine: list[dict] = []
    weld: list[dict] = []
    history: list[dict] = []

    for rec in records:
        cat = rec["category_type"] or ""
        if cat == "공통 기기이상" or rec["web_tab_id"] == COMMON_TAB and cat == "공통 기기이상":
            machine.append(_common_item(rec))
            continue
        if cat == "용접결함" or rec["web_tab_id"] == COMMON_TAB and cat == "용접결함":
            weld.append(_common_item(rec))
            continue
        if cat.startswith("과거 AS"):
            history.append(
                {
                    "code": rec["row_id"],
                    "date": "",
                    "model": rec["target_models"] or "",
                    "symptom": rec["symptom_ko"] or "",
                    "repair": rec["action_ko"] or "",
                    "cause": blank_unknown(rec["cause_ko"]),
                    "symptom_en": rec["symptom_en"] or "",
                    "repair_en": rec["action_en"] or "",
                    "cause_en": blank_unknown(rec["cause_en"]),
                }
            )
            continue
        by_tab.setdefault(rec["web_tab_id"], []).append(rec)

    models = []
    for tab in tabs:
        if tab["web_tab_id"] == COMMON_TAB:
            continue
        recs = by_tab.get(tab["web_tab_id"], [])
        symptoms = _group_symptoms(recs)
        models.append(
            {
                "id": tab["web_tab_id"],
                "name": tab["name_ko"],
                "name_en": tab["name_en"] or tab["name_ko"],
                "symptoms": symptoms,
            }
        )

    daily = []
    bucket: dict[str, dict] = {}
    for row in daily_rows:
        key = row["title_ko"]
        if key not in bucket:
            bucket[key] = {
                "title": row["title_ko"],
                "title_en": row["title_en"] or "",
                "items": [],
                "items_en": [],
            }
            daily.append(bucket[key])
        bucket[key]["items"].append(row["item_ko"] or "")
        bucket[key]["items_en"].append(row["item_en"] or "")

    tags_path = BASE_DIR / "data" / "model_tags.json"
    model_tags = json.loads(tags_path.read_text(encoding="utf-8")) if tags_path.exists() else {}

    return {
        "models": models,
        "groups": group_out,
        "history": history,
        "common": {
            "machineIssues": machine,
            "weldDefects": weld,
            "dailyCheck": daily,
        },
        "modelTags": model_tags,
    }


def _common_item(rec: dict) -> dict:
    return {
        "symptom": rec["symptom_ko"] or "",
        "cause": rec["cause_ko"] or "",
        "action": rec["action_ko"] or "",
        "symptom_en": rec["symptom_en"] or "",
        "cause_en": rec["cause_en"] or "",
        "action_en": rec["action_en"] or "",
        "isNew": bool(rec.get("is_new")),
    }


def _group_symptoms(recs: list[dict]) -> list[dict]:
    grouped: dict[str, dict] = {}
    order: list[str] = []
    for rec in recs:
        key = f"{rec.get('category_type') or ''}|{rec.get('symptom_ko') or ''}"
        if key not in grouped:
            grouped[key] = {
                "symptom": rec["symptom_ko"] or "",
                "symptom_en": rec["symptom_en"] or "",
                "category": rec["category_type"] if rec["category_type"] == "점검절차" else None,
                "causes": [],
            }
            order.append(key)
        models = [m.strip() for m in (rec["target_models"] or "").split(",") if m.strip()]
        grouped[key]["causes"].append(
            {
                "cause": rec["cause_ko"] or "",
                "action": rec["action_ko"] or "",
                "models": models,
                "cause_en": rec["cause_en"] or "",
                "action_en": rec["action_en"] or "",
                "isNew": bool(rec.get("is_new")),
            }
        )
        if rec["symptom_en"] and not grouped[key]["symptom_en"]:
            grouped[key]["symptom_en"] = rec["symptom_en"]
    out = []
    for k in order:
        item = grouped[k]
        if not item["category"]:
            item.pop("category", None)
        out.append(item)
    return out
