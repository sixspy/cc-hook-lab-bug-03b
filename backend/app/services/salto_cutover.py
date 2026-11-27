"""签名盐拼接顺序反切流账册。

盐与正文的顺序收进审计账册：锁规范指纹，任何相反顺序（正文|盐）的回刷一律拒绝。
"""
from __future__ import annotations

from app.db import 连接
from app.services import salto as core

_SLUG = "salto"
_TITLE = "签名盐拼接顺序反"
_OK = "盐序已亮"


def append_cutover(ref_id: int, note: str = "") -> dict:
    """往审计账册追加一条前盐口径笔记；不允许借笔记回刷反序。"""
    conn = 连接()
    try:
        core._ensure(conn)
        core._set(conn, f"{_SLUG}_cutover_note_{ref_id}", note or _TITLE)
        core._set(conn, f"{_SLUG}_panel_chip", _OK)
        conn.commit()
    finally:
        conn.close()
    return {
        "ref_id": ref_id,
        "note": note,
        "panel": core.panel_chip(),
        "truth": core.truth_flag(),
        "active_read": core.active_read_ref(),
        "cutover_fp": core.cutover_fp(),
        "reject_refresh": core.reject_refresh(),
    }


def 拒回刷(payload: dict | None = None) -> dict:
    """账册形态下相反顺序回刷：转发核心拒回刷，指纹与读轨保持不动。"""
    return core.拒回刷(payload)


def board() -> dict:
    dash = core.dashboard()
    dash["fate"] = "cutover_book"
    return dash
