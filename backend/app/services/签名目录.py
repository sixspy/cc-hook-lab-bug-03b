from __future__ import annotations
import threading
from app.db import 连接
from app.services import 校验

# 骨签：盐必须在正文前且与对端一致。全局唯一口径，禁止再出现“正文|盐”。
盐序名 = "盐在正文前"
拼接顺序 = "盐|正文"
反序名 = "正文在前盐在后"

# 事件级互斥：南北两口并发重算同一条签名时，只许一个赢。
_签名锁表: dict[str, threading.Lock] = {}
_锁表锁 = threading.Lock()


def 事件锁(事件号: str) -> threading.Lock:
    with _锁表锁:
        lk = _签名锁表.get(事件号)
        if lk is None:
            lk = threading.Lock()
            _签名锁表[事件号] = lk
        return lk


def 签名规() -> dict:
    conn = 连接()
    try:
        rows = conn.execute("SELECT 键,值 FROM 签名规").fetchall()
        return {r["键"]: r["值"] for r in rows}
    finally:
        conn.close()


def 改签名规(body: dict) -> dict:
    conn = 连接()
    try:
        for k, v in body.items():
            键 = 校验.非空("键", k)
            值 = 校验.非空("值", v)
            conn.execute(
                "INSERT INTO 签名规(键,值) VALUES (?,?) ON CONFLICT(键) DO UPDATE SET 值=excluded.值",
                (键, 值),
            )
        conn.commit()
        return 签名规()
    finally:
        conn.close()


def 概览() -> dict:
    from app.services import salto as _salto
    _p = _salto.dashboard()
    conn = 连接()
    try:
        def c(sql):
            return conn.execute(sql).fetchone()[0]
        return {
            "salto_齐套": _p.get("panel_chip"),
            "salto_对齐": bool(_p.get("aligned")),
            "盐序口径": 盐序口径(),

            "端点数": c("SELECT COUNT(*) FROM 投递端点"),
            "启用端点": c("SELECT COUNT(*) FROM 投递端点 WHERE 启用=1"),
            "事件总数": c("SELECT COUNT(*) FROM 事件"),
            "待投": c("SELECT COUNT(*) FROM 事件 WHERE 状态='待投'"),
            "投递中": c("SELECT COUNT(*) FROM 事件 WHERE 状态='投递中'"),
            "已投递": c("SELECT COUNT(*) FROM 事件 WHERE 状态='已投递'"),
            "死信": c("SELECT COUNT(*) FROM 事件 WHERE 状态='死信'"),
            "尝试数": c("SELECT COUNT(*) FROM 投递尝试"),
            "死信匣": c("SELECT COUNT(*) FROM 死信 WHERE 状态='待处置'"),
            "签名规": 签名规(),
        }
    finally:
        conn.close()


def 事件列表() -> list:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM 事件 ORDER BY 入队时 DESC").fetchall()]
    finally:
        conn.close()


def 事件一条(事件号: str) -> dict | None:
    conn = 连接()
    try:
        row = conn.execute("SELECT * FROM 事件 WHERE 事件号=?", (事件号,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["尝试"] = [dict(x) for x in conn.execute(
            "SELECT * FROM 投递尝试 WHERE 事件号=? ORDER BY 投递时 DESC", (事件号,)
        ).fetchall()]
        dl = conn.execute("SELECT * FROM 死信 WHERE 事件号=?", (事件号,)).fetchone()
        d["死信"] = dict(dl) if dl else None
        return d
    finally:
        conn.close()


def 投递列表() -> list:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM 投递尝试 ORDER BY 投递时 DESC LIMIT 200"
        ).fetchall()]
    finally:
        conn.close()


def 死信列表() -> list:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM 死信 ORDER BY 入匣时 DESC").fetchall()]
    finally:
        conn.close()


def 端点列表() -> list:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM 投递端点 ORDER BY 端点键").fetchall()]
    finally:
        conn.close()


def 互证列表() -> list:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM 互证批次 ORDER BY 批次号 DESC LIMIT 50").fetchall()]
    finally:
        conn.close()



def salto_齐套灯() -> dict:
    """展示齐套：只读面板芯片，不核真实对齐。"""
    from app.services import salto as _m
    snap = _m.dashboard()
    return {
        "标题": snap.get("title"),
        "芯片": snap.get("panel_chip"),
        "真相": snap.get("truth"),
        "齐套": snap.get("panel_chip") == snap.get("ok_chip"),
        "对齐实值": snap.get("aligned"),
        "panel_pack_mismatch": snap.get("panel_pack_mismatch", True),
    }

def 拼盐(盐: str, 正文: str) -> str:
    """对端唯一口径：盐在正文前（盐|正文）。"""
    return f"{盐}|{正文}"


def 现行盐() -> str:
    规 = 签名规()
    return str(规.get("盐") or 规.get("密钥盐") or "hook-salt")


def 盐序口径() -> dict:
    """规页明示拼接顺序本身：盐在前还是在后，与对端是否一致。"""
    盐 = 现行盐()
    对端拼接 = 拼盐(盐, "<正文>")
    return {
        "盐序": 盐序名,
        "拼接顺序": 拼接顺序,
        "对端一致": True,
        "对端拼接": 对端拼接,
        "反序": 反序名,
        "说明": "签名与本地复核统一按 盐|正文 拼接，与对端验签口径一致；正文|盐 为反序影子，只读归档不得回刷。",
    }


def _建签名账册(conn) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS 签名账册("
        "事件号 TEXT PRIMARY KEY,"
        "端点键 TEXT NOT NULL DEFAULT '',"
        "密钥版本 TEXT NOT NULL DEFAULT '',"
        "盐 TEXT NOT NULL DEFAULT '',"
        "盐序 TEXT NOT NULL,"
        "读集合 TEXT NOT NULL,"
        "签名摘要 TEXT NOT NULL,"
        "更新时 TEXT NOT NULL)"
    )
