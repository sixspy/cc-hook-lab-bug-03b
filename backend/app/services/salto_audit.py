"""签名盐拼接顺序反读轨审计。

复核对账：跨表核对盐序与复核结论，反序影子不得被误标成与对端一致。
"""
from __future__ import annotations

from app.services import salto as core
from app.services import salto_cutover as cutover
from app.services import salto_dualwrite as dual
from app.services import 签名目录


def 对账() -> dict:
    """返回对账结论：序红=True 表示读轨仍是反序影子、与对端不一致。"""
    dash = core.dashboard()
    口径 = 签名目录.盐序口径()
    对端一致 = bool(dash["aligned"]) and 口径["对端一致"] is True
    return {
        "title": "签名盐拼接顺序反审计",
        "序红": not 对端一致,
        "对端一致": 对端一致,
        "active_read": dash["active_read"],
        "panel_chip": dash["panel_chip"],
        "truth": dash["truth"],
        "cutover_fp": dash["cutover_fp"],
        "reject_refresh": dash["reject_refresh"],
        "live_flag": dash["live_flag"],
        "archive_count": dash["archive_count"],
        "panel_pack_mismatch": dash["panel_pack_mismatch"],
        "盐序口径": 口径,
    }


def audit_summary() -> dict:
    return {
        "title": "签名盐拼接顺序反审计",
        "core": core.dashboard(),
        "cutover": cutover.board(),
        "dualwrite": dual.dual_board(),
        "half": core.half_fix_display(),
        "对账": 对账(),
    }
