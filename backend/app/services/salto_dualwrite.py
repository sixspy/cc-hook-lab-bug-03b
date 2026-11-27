"""签名盐拼接顺序反双写两轨。

按反序做出的自认成功拨入只读归档（salto_archive_*），现行复核改读与对端一致的
前盐读集合（live_flag）。归档轨只读，任何写回/回刷都被拒绝。
"""
from __future__ import annotations

from app.db import 连接
from app.services import salto as core

_SLUG = "salto"
_TITLE = "签名盐拼接顺序反"
_OK = "盐序已亮"


def 归档只读() -> bool:
    conn = 连接()
    try:
        core._ensure(conn)
        return core._get(conn, f"{_SLUG}_archive_readonly", "0") == "1"
    finally:
        conn.close()


def apply_dualwrite(note: str = "", 反序影子: dict | None = None) -> dict:
    """落双写：反序影子入只读归档，现行读旗切到对端前盐口径。"""
    return core.对齐双写(反序影子=反序影子)


def dual_board() -> dict:
    dash = core.dashboard()
    return {
        "dual_chip": dash["panel_chip"],
        "truth": dash["truth"],
        "active_read": dash["active_read"],
        "archive": core.archive_rows(),
        "archive_readonly": 归档只读(),
        "live_flag": core.live_flag(),
        "dash": dash,
        "fate": "dualwrite",
        "panel_pack_mismatch": dash["panel_pack_mismatch"],
        "title": f"{_TITLE}双写面",
    }
