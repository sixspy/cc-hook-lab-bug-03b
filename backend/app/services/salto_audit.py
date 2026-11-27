"""签名盐拼接顺序反读轨审计。"""
from __future__ import annotations

from app.services import salto as core
from app.services import salto_cutover as cutover
from app.services import salto_dualwrite as dual


def audit_summary() -> dict:
    return {
        "title": "签名盐拼接顺序反审计",
        "core": core.dashboard(),
        "cutover": cutover.board(),
        "dualwrite": dual.dual_board(),
        "half": core.half_fix_display(),
    }
