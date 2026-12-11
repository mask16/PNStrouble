# -*- coding: utf-8 -*-
"""홈 메뉴 표시 설정. DB는 유지하고 공개 화면만 켜고 끈다."""

from __future__ import annotations

import json

from db import BASE_DIR, ensure_dirs

SETTINGS_PATH = BASE_DIR / "data" / "page_settings.json"

DEFAULT_SETTINGS = {
    "history_visible": False,
}


def load_page_settings() -> dict:
    ensure_dirs()
    data = dict(DEFAULT_SETTINGS)
    if SETTINGS_PATH.exists():
        try:
            loaded = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data["history_visible"] = bool(loaded.get("history_visible", False))
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            pass
    return data


def save_page_settings(history_visible: bool) -> dict:
    ensure_dirs()
    data = {"history_visible": bool(history_visible)}
    SETTINGS_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data
