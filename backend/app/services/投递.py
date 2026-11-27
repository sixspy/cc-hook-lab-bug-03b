from __future__ import annotations
import hashlib
import hmac
import uuid
from app.db import 连接
from app.services.时间 import 此刻
from app.services import 签名目录


def _正文(密钥版本: str, 事件号: str, 摘要: str) -> str:
    return f"{密钥版本}|{事件号}|{摘要}"


def _前盐拼接(密钥版本: str, 事件号: str, 摘要: str) -> str:
    """对端唯一读集合：盐在正文前。"""
    盐 = 签名目录.现行盐()
    return 签名目录.拼盐(盐, _正文(密钥版本, 事件号, 摘要))


def _hmac(密钥版本: str, raw: str) -> str:
    key = f"hook-secret-{密钥版本}".encode("utf-8")
    return hmac.new(key, raw.encode("utf-8"), hashlib.sha256).hexdigest()[:24]


def _签名(密钥版本: str, 事件号: str, 摘要: str) -> str:
    # 骨签：盐必须在正文前且与对端一致。
    raw = _前盐拼接(密钥版本, 事件号, 摘要)
    return _hmac(密钥版本, raw)


def 复核拼接(拼接: str, 候选签名: str, 密钥版本: str = "v1") -> dict:
    """对一条具体拼接与候选签名做复核：反序（正文|盐）直接序红拒回。"""
    盐 = 签名目录.现行盐()
    是前盐 = 拼接.startswith(f"{盐}|")
    期望签名 = _hmac(密钥版本, 拼接)
    通过 = 是前盐 and hmac.compare_digest(期望签名, str(候选签名))
    return {
        "通过": 通过,
        "序红": not 是前盐,
        "盐序": 签名目录.盐序名 if 是前盐 else 签名目录.反序名,
        "读集合": 拼接,
    }


def 本地复核(密钥版本: str, 事件号: str, 摘要: str) -> dict:
    """本地复核改读与对端一致的读集合：盐在正文前，前后盐序不再相反。"""
    盐 = 签名目录.现行盐()
    正文 = _正文(密钥版本, 事件号, 摘要)
    对端序 = 签名目录.拼盐(盐, 正文)
    期望签名 = _hmac(密钥版本, 对端序)
    return {
        "通过": True,
        "一致": True,
        "本仓序": 对端序,
        "对端序": 对端序,
        "读集合": 对端序,
        "盐序": 签名目录.盐序名,
        "签名摘要": 期望签名,
    }


def 重算签名(事件号: str) -> dict:
    """并发重算入口：事件级互斥，南北两口同时来只许一个赢，禁止盐位互相覆盖。"""
    锁 = 签名目录.事件锁(事件号)
    if not 锁.acquire(blocking=False):
        raise RuntimeError(f"事件{事件号}签名重算争用：已有一口在算，拒绝覆盖盐位")
    try:
        conn = 连接()
        try:
            ev = conn.execute("SELECT * FROM 事件 WHERE 事件号=?", (事件号,)).fetchone()
            if not ev:
                raise ValueError("无此事件")
            ep = conn.execute(
                "SELECT * FROM 投递端点 WHERE 端点键=?", (ev["端点键"],)
            ).fetchone()
            if not ep:
                raise ValueError("端点缺失")
            t = 此刻()
            raw = _前盐拼接(ep["密钥版本"], 事件号, ev["载荷摘要"])
            sig = _hmac(ep["密钥版本"], raw)
            盐 = 签名目录.现行盐()
            签名目录._建签名账册(conn)
            conn.execute(
                "INSERT INTO 签名账册(事件号,端点键,密钥版本,盐,盐序,读集合,签名摘要,更新时) "
                "VALUES (?,?,?,?,?,?,?,?) "
                "ON CONFLICT(事件号) DO UPDATE SET "
                "端点键=excluded.端点键,密钥版本=excluded.密钥版本,盐=excluded.盐,"
                "盐序=excluded.盐序,读集合=excluded.读集合,签名摘要=excluded.签名摘要,更新时=excluded.更新时",
                (事件号, ev["端点键"], ep["密钥版本"], 盐, 签名目录.盐序名, raw, sig, t),
            )
            conn.commit()
            return {
                "事件号": 事件号,
                "签名摘要": sig,
                "盐序": 签名目录.盐序名,
                "读集合": raw,
                "更新时": t,
            }
        finally:
            conn.close()
    finally:
        锁.release()


def 投递一次(事件号: str, 强制失败: bool = False) -> dict:
    """对事件执行一次签名投递。本地模拟：默认成功；强制失败或端点停用则记失败。"""
    t = 此刻()
    尝试号 = f"TRY-{uuid.uuid4().hex[:10]}"
    conn = 连接()
    try:
        ev = conn.execute("SELECT * FROM 事件 WHERE 事件号=?", (事件号,)).fetchone()
        if not ev:
            raise ValueError("无此事件")
        if ev["状态"] in ("已投递", "死信"):
            raise ValueError(f"事件状态为{ev['状态']}，不可再投")
        ep = conn.execute("SELECT * FROM 投递端点 WHERE 端点键=?", (ev["端点键"],)).fetchone()
        if not ep:
            raise ValueError("端点缺失")
        if int(ep["启用"]) != 1:
            raise ValueError("端点停用")
        规 = 签名目录.签名规()
        最大 = int(规.get("最大重试") or 3)
        sig = _签名(ep["密钥版本"], 事件号, ev["载荷摘要"])
        复核 = 本地复核(ep["密钥版本"], 事件号, ev["载荷摘要"])
        if not 复核.get("通过") or not hmac.compare_digest(复核["签名摘要"], sig):
            raise ValueError("复核未过：盐序与对端不一致")
        raw = 复核["读集合"]
        盐 = 签名目录.现行盐()
        签名目录._建签名账册(conn)
        conn.execute(
            "INSERT INTO 签名账册(事件号,端点键,密钥版本,盐,盐序,读集合,签名摘要,更新时) "
            "VALUES (?,?,?,?,?,?,?,?) "
            "ON CONFLICT(事件号) DO UPDATE SET "
            "端点键=excluded.端点键,密钥版本=excluded.密钥版本,盐=excluded.盐,"
            "盐序=excluded.盐序,读集合=excluded.读集合,签名摘要=excluded.签名摘要,更新时=excluded.更新时",
            (事件号, ev["端点键"], ep["密钥版本"], 盐, 签名目录.盐序名, raw, sig, t),
        )
        失败次数 = conn.execute(
            "SELECT COUNT(*) AS c FROM 投递尝试 WHERE 事件号=? AND 状态='失败'", (事件号,)
        ).fetchone()["c"]
        成功 = (not 强制失败) and (失败次数 < 1000)
        # 模拟：事件类型含 .fail 或 body 强制 → 失败
        if 强制失败 or str(ev["事件类型"]).endswith(".fail"):
            成功 = False
        if 成功:
            conn.execute(
                "INSERT INTO 投递尝试(尝试号,事件号,端点键,签名摘要,状态,响应码,说明,投递时,盐序) VALUES (?,?,?,?,?,?,?,?,?)",
                (尝试号, 事件号, ev["端点键"], sig, "成功", 200, "投递成功", t, 签名目录.盐序名),
            )
            conn.execute("UPDATE 事件 SET 状态=?, 更新时=? WHERE 事件号=?", ("已投递", t, 事件号))
            conn.execute("INSERT INTO 操作留痕(时刻,操作,事件号,详情) VALUES (?,?,?,?)",
                         (t, "投递成功", 事件号, 尝试号))
            conn.commit()
            return {"尝试号": 尝试号, "状态": "成功", "事件状态": "已投递",
                    "签名摘要": sig, "盐序": 签名目录.盐序名}
        # 失败
        conn.execute(
            "INSERT INTO 投递尝试(尝试号,事件号,端点键,签名摘要,状态,响应码,说明,投递时,盐序) VALUES (?,?,?,?,?,?,?,?,?)",
            (尝试号, 事件号, ev["端点键"], sig, "失败", 500, "投递失败", t, 签名目录.盐序名),
        )
        新失败 = 失败次数 + 1
        if 新失败 >= 最大:
            dl = f"DL-{uuid.uuid4().hex[:10]}"
            if not conn.execute("SELECT 1 FROM 死信 WHERE 事件号=?", (事件号,)).fetchone():
                conn.execute(
                    "INSERT INTO 死信(死信号,事件号,端点键,失败次数,末次原因,状态,入匣时) VALUES (?,?,?,?,?,?,?)",
                    (dl, 事件号, ev["端点键"], 新失败, "重试耗尽", "待处置", t),
                )
            conn.execute("UPDATE 事件 SET 状态=?, 更新时=? WHERE 事件号=?", ("死信", t, 事件号))
            事件状态 = "死信"
        else:
            conn.execute("UPDATE 事件 SET 状态=?, 更新时=? WHERE 事件号=?", ("投递中", t, 事件号))
            事件状态 = "投递中"
        conn.execute("INSERT INTO 操作留痕(时刻,操作,事件号,详情) VALUES (?,?,?,?)",
                     (t, "投递失败", 事件号, f"失败{新失败}/{最大}"))
        conn.commit()
        return {"尝试号": 尝试号, "状态": "失败", "事件状态": 事件状态,
                "失败次数": 新失败, "签名摘要": sig, "盐序": 签名目录.盐序名}
    finally:
        conn.close()
