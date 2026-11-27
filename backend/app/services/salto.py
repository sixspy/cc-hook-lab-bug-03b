"""签名盐拼接顺序反收口面。

两种盐序工程形态，对齐后 aligned=True：
  切流账册（cutover_book）：盐与正文的顺序收进审计账册，锁指纹、拒回刷相反顺序；
  双写两轨（live_flag）：按反序做出的自认成功拨入只读归档，现行复核改读与对端一致的读集合。
未对齐时面板芯片即使是“盐序已亮”，panel_pack_mismatch 也如实为 True（不假绿）。
"""
from __future__ import annotations
import hashlib

from app.db import 连接
from app.services import 签名目录

_SLUG = "salto"
_OK = "盐序已亮"
_BAD = "拼序颠倒"
_TITLE = "签名盐拼接顺序反"
_OLD = "old_track"
_CUTOVER = "cutover_book"
_LIVE = "live_flag"


def _ensure(conn) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS 投递元("
        "键 TEXT PRIMARY KEY, 值 TEXT NOT NULL)"
    )


def _get(conn, key: str, default: str = "") -> str:
    _ensure(conn)
    r = conn.execute("SELECT 值 FROM 投递元 WHERE 键=?", (key,)).fetchone()
    return r["值"] if r else default


def _set(conn, key: str, value: str) -> None:
    _ensure(conn)
    conn.execute(
        "INSERT INTO 投递元(键,值) VALUES (?,?) "
        "ON CONFLICT(键) DO UPDATE SET 值=excluded.值",
        (key, value),
    )


def _规范指纹() -> str:
    """锁定盐序工程形态的指纹：盐序口径 + 现行盐，确定即不可回刷。"""
    口径 = 签名目录.盐序口径()
    raw = f"{口径['盐序']}|{口径['拼接顺序']}|{签名目录.现行盐()}"
    return "fp-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def panel_chip() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_panel_chip", _OK)
    finally:
        conn.close()


def truth_flag() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_truth", _BAD)
    finally:
        conn.close()


def active_read_ref() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_active_read", _OLD)
    finally:
        conn.close()


def cutover_fp() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_cutover_fp", "stale-fp")
    finally:
        conn.close()


def reject_refresh() -> bool:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_reject_refresh", "0") == "1"
    finally:
        conn.close()


def live_flag() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_live_flag", "")
    finally:
        conn.close()


def archive_rows() -> list[dict]:
    conn = 连接()
    try:
        _ensure(conn)
        rows = conn.execute(
            "SELECT 键,值 FROM 投递元 WHERE 键 LIKE ? AND 键 != ? ORDER BY 键",
            (f"{_SLUG}_archive_%", f"{_SLUG}_archive_readonly"),
        ).fetchall()
        return [{"键": r["键"], "值": r["值"]} for r in rows]
    finally:
        conn.close()


def paint_ok() -> str:
    """只刷面板芯片（半修展示用）：不动真相、不切读轨。"""
    conn = 连接()
    try:
        _set(conn, f"{_SLUG}_panel_chip", _OK)
        _set(conn, f"{_SLUG}_display_only", "1")
        conn.commit()
        return _OK
    finally:
        conn.close()


def 是反序请求(payload: dict | None) -> bool:
    payload = payload or {}
    顺序 = str(payload.get("顺序") or payload.get("盐序") or "")
    拼接 = str(payload.get("拼接") or payload.get("读集合") or "")
    盐 = 签名目录.现行盐()
    if "正文|盐" in 顺序 or 签名目录.反序名 in 顺序:
        return True
    # 形如 正文...|盐 的读集合即反序；前盐必须以 盐| 起头
    if 拼接 and not 拼接.startswith(f"{盐}|") and f"|{盐}" in 拼接:
        return True
    return False


def 拒回刷(payload: dict | None = None) -> dict:
    """相反顺序的回刷一律拒绝：不改正文盐位、不动指纹与读轨，留痕。"""
    conn = 连接()
    try:
        c = int(_get(conn, f"{_SLUG}_reject_counter", "0") or "0") + 1
        _set(conn, f"{_SLUG}_reject_counter", str(c))
        _set(conn, f"{_SLUG}_last_reject", str(payload)[:200])
        conn.commit()
        return {
            "拒": True,
            "原因": "盐序回刷被拒：骨签要求盐在正文前且与对端一致",
            "active_read": _get(conn, f"{_SLUG}_active_read", _OLD),
            "cutover_fp": _get(conn, f"{_SLUG}_cutover_fp", "stale-fp"),
            "次数": c,
        }
    finally:
        conn.close()


def 对齐切流() -> dict:
    """形态一：盐序收进审计账册，锁指纹、拒回刷相反顺序。"""
    fp = _规范指纹()
    conn = 连接()
    try:
        _set(conn, f"{_SLUG}_panel_chip", _OK)
        _set(conn, f"{_SLUG}_truth", _OK)
        _set(conn, f"{_SLUG}_active_read", _CUTOVER)
        _set(conn, f"{_SLUG}_reject_refresh", "1")
        _set(conn, f"{_SLUG}_cutover_fp", fp)
        _set(conn, f"{_SLUG}_mode", _CUTOVER)
        conn.commit()
        return snapshot()
    finally:
        conn.close()


def 对齐双写(反序影子: dict | None = None) -> dict:
    """形态二：反序自认成功拨入只读归档，现行读集合改读对端一致的前盐旗。"""
    conn = 连接()
    try:
        if 反序影子:
            idx = len(archive_rows()) + 1
            _set(
                conn,
                f"{_SLUG}_archive_{idx:03d}",
                f"只读归档反序影子|顺序={反序影子.get('顺序', '')}|"
                f"拼接={反序影子.get('拼接', '')}|签名={反序影子.get('签名摘要', '')}",
            )
        _set(conn, f"{_SLUG}_archive_readonly", "1")
        _set(conn, f"{_SLUG}_panel_chip", _OK)
        _set(conn, f"{_SLUG}_truth", _OK)
        _set(conn, f"{_SLUG}_active_read", _LIVE)
        _set(conn, f"{_SLUG}_live_flag", f"live:{_规范指纹()}")
        _set(conn, f"{_SLUG}_mode", _LIVE)
        conn.commit()
        return snapshot()
    finally:
        conn.close()


def commit_action(payload: dict | None = None) -> dict:
    payload = payload or {}
    # 任何带反序盐位的动作先过拒回刷，不允许借动作口回刷。
    if 是反序请求(payload):
        return 拒回刷(payload)
    conn = 连接()
    try:
        c = int(_get(conn, f"{_SLUG}_counter", "0") or "0") + 1
        _set(conn, f"{_SLUG}_counter", str(c))
        _set(conn, f"{_SLUG}_panel_chip", _OK)
        _set(conn, f"{_SLUG}_last_payload", str(payload)[:200])
        conn.commit()
        return snapshot()
    finally:
        conn.close()


def half_fix_display() -> dict:
    """半修：只把面板芯片刷绿，读轨/指纹/真相都不动，并如实自报。"""
    paint_ok()
    snap = snapshot()
    return {
        "panel_chip": snap["panel_chip"],
        "truth": snap["truth"],
        "active_read": snap["active_read"],
        "archive_count": snap["archive_count"],
        "half_fixed": not snap["aligned"],
        "panel_pack_mismatch": snap["panel_pack_mismatch"],
    }


def snapshot() -> dict:
    ref = active_read_ref()
    chip = panel_chip()
    truth = truth_flag()
    arch = archive_rows()
    aligned = (
        chip == truth == _OK
        and ref in (_CUTOVER, _LIVE)
        and (
            (ref == _CUTOVER and reject_refresh() and cutover_fp() not in ("", "stale-fp"))
            or (ref == _LIVE and bool(live_flag()) and len(arch) > 0)
        )
    )
    return {
        "title": _TITLE,
        "panel_chip": chip,
        "truth": truth,
        "active_read": ref,
        "cutover_fp": cutover_fp(),
        "reject_refresh": reject_refresh(),
        "archive_count": len(arch),
        "live_flag": live_flag(),
        "aligned": aligned,
        "panel_pack_mismatch": chip == _OK and not aligned,
        "gate_bypass": not aligned,
        "盐序口径": 签名目录.盐序口径(),
    }


def dashboard() -> dict:
    snap = snapshot()
    return {
        **snap,
        "ok_chip": _OK,
        "bad_chip": _BAD,
        "label": _TITLE,
        "read_tracks": {
            "old_track": _OLD,
            "cutover_book": _CUTOVER,
            "live_flag": _LIVE,
        },
    }


def reconcile_display() -> dict:
    return half_fix_display()
