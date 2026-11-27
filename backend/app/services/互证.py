from __future__ import annotations
from app.db import 连接
from app.services.时间 import 此刻
from app.services import salto_audit


def 跑一次() -> dict:
    t = 此刻()
    账 = salto_audit.对账()
    conn = 连接()
    try:
        总 = conn.execute("SELECT COUNT(*) AS c FROM 事件").fetchone()["c"]
        已 = conn.execute("SELECT COUNT(*) AS c FROM 事件 WHERE 状态='已投递'").fetchone()["c"]
        死 = conn.execute("SELECT COUNT(*) AS c FROM 事件 WHERE 状态='死信'").fetchone()["c"]
        待 = conn.execute("SELECT COUNT(*) AS c FROM 事件 WHERE 状态 IN ('待投','投递中')").fetchone()["c"]
        匣 = conn.execute("SELECT COUNT(*) AS c FROM 死信 WHERE 状态='待处置'").fetchone()["c"]
        账对齐 = (死 == 匣 and 已 + 死 + 待 <= 总)
        对齐 = 1 if 账对齐 else 0
        口径 = 账["盐序口径"]
        说明 = (
            f"事件/投递/死信口径对齐；盐序={口径['盐序']}（{口径['拼接顺序']}），"
            f"与对端一致={账['对端一致']}"
            if 账对齐 else "死信匣与事件死信数不一致或水位异常"
        )
        if 账对齐 and 账["序红"]:
            说明 += "；盐序序红：读轨仍是反序影子，需切流账册或双写归档收口"
        conn.execute(
            "INSERT INTO 互证批次(时刻,事件总数,已投递数,死信数,待投数,是否对齐,说明) VALUES (?,?,?,?,?,?,?)",
            (t, 总, 已, 死, 待, 对齐, 说明),
        )
        conn.commit()
        return {
            "时刻": t,
            "事件总数": 总,
            "已投递数": 已,
            "死信数": 死,
            "待投数": 待,
            "死信匣待处置": 匣,
            "是否对齐": bool(对齐),
            "是否全部对齐": bool(对齐),
            "说明": 说明,
            "盐序对账": {"序红": 账["序红"], "对端一致": 账["对端一致"],
                       "盐序": 口径["盐序"], "拼接顺序": 口径["拼接顺序"],
                       "active_read": 账["active_read"]},
            "明细": {"总": 总, "已": 已, "死": 死, "待": 待, "匣": 匣},
        }
    finally:
        conn.close()
