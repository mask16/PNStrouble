# -*- coding: utf-8 -*-
"""공개 주의/면책 문구. 관리자 문구관리에서 한 곳만 수정한다."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from db import BASE_DIR, ensure_dirs

DISCLAIMER_PATH = BASE_DIR / "data" / "disclaimer.json"

DEFAULT_DISCLAIMER = {
    "ko": {
        "title": "주의",
        "lead": "숙련 서비스 담당자용 점검 절차입니다.",
        "body": (
            "본 절차는 제품 내부 점검/분해를 포함하며, 감전 및 부상 위험이 있습니다. "
            "반드시 전원을 차단하고 잔류 전압이 방전된 것을 확인한 뒤 진행하십시오. "
            "당사의 전문 교육을 받은 서비스 담당자 외의 분해·조작으로 발생한 고장, 손상 및 사고에 대해서는 "
            "제품 보증이 적용되지 않으며 당사는 책임을 지지 않습니다. "
            "어려운 경우 가까운 A/S 센터로 문의해 주십시오."
        ),
        "ok": "확인",
    },
    "en": {
        "title": "Caution",
        "lead": "For trained service personnel only.",
        "body": (
            "This procedure involves opening the equipment and carries a risk of electric shock and injury. "
            "Disconnect power and confirm residual voltage is discharged before proceeding. "
            "Damage, failure or accidents resulting from disassembly or operation by anyone other than "
            "service personnel trained by us are not covered by warranty, and the company assumes no liability. "
            "If in doubt, contact your nearest A/S center."
        ),
        "ok": "OK",
    },
}

_FIELDS = ("title", "lead", "body", "ok")


def _clean_lang(src: dict | None, fallback: dict) -> dict:
    src = src if isinstance(src, dict) else {}
    out = {}
    for key in _FIELDS:
        val = str(src.get(key) if src.get(key) is not None else fallback.get(key) or "").strip()
        out[key] = val or fallback.get(key) or ""
    return out


def normalize(data: dict | None) -> dict:
    raw = data if isinstance(data, dict) else {}
    return {
        "ko": _clean_lang(raw.get("ko"), DEFAULT_DISCLAIMER["ko"]),
        "en": _clean_lang(raw.get("en"), DEFAULT_DISCLAIMER["en"]),
    }


def load_disclaimer() -> dict:
    ensure_dirs()
    if DISCLAIMER_PATH.exists():
        try:
            loaded = json.loads(DISCLAIMER_PATH.read_text(encoding="utf-8"))
            return normalize(loaded)
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            pass
    data = deepcopy(DEFAULT_DISCLAIMER)
    save_disclaimer(data)
    return data


def save_disclaimer(data: dict) -> dict:
    ensure_dirs()
    cleaned = normalize(data)
    DISCLAIMER_PATH.write_text(json.dumps(cleaned, ensure_ascii=False, indent=2), encoding="utf-8")
    return cleaned
