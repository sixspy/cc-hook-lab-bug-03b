"""争用失败测：南北两口同时重算同一条签名，盐位互相覆盖，算红。

缺陷形态：并发重算没有事件级互斥，两条线程各写各的盐位，
静默成功并把反序当成通过。
骨签：盐必须在正文前且与对端一致；同一条签名并发重算只许一个赢。
"""
import os
import tempfile
import threading
from pathlib import Path

_tmp = tempfile.mkdtemp()
os.environ["数据目录"] = _tmp
os.environ["夹具目录"] = str(Path(__file__).resolve().parents[2] / "fixtures")

from app import seed
from app.services import 入队, 投递, 签名目录, 夹具


def setup_module():
    seed.初始化库()


def _建事件():
    return 入队.建事件(
        {"事件类型": "invoice.paid", "端点键": "ep-partner", "载荷摘要": "race-salt"}
    )["事件号"]


def test_并发双请求重算同一条签名只许一个赢():
    assert hasattr(投递, "重算签名"), "投递.重算签名 缺失：无并发重算入口"
    eid = _建事件()
    样 = 夹具.读取("反序盐样本")
    前盐向量 = 样["盐序"]["前盐"]["签名摘要"]

    屏障 = threading.Barrier(2)
    结果 = []
    错误 = []

    def 一口():
        try:
            屏障.wait()
            结果.append(投递.重算签名(eid))
        except Exception as e:  # 抢锁失败者应被明确拒绝，而不是静默覆盖
            错误.append(type(e).__name__ + ":" + str(e))

    t1 = threading.Thread(target=一口)
    t2 = threading.Thread(target=一口)
    t1.start(); t2.start()
    t1.join(10); t2.join(10)

    # 一个赢、一个被拒：不允许两条静默成功互相覆盖盐位
    assert len(结果) == 1, f"并发重算赢家数={len(结果)}（应为1），被拒={错误}"
    assert len(错误) == 1, f"被拒数={len(错误)}（应为1），成功={结果}"
    赢 = 结果[0]
    assert 赢.get("事件号") == eid
    # 产出的签名必须是前盐向量口径，绝不允许后盐
    assert 赢.get("签名摘要") == 前盐向量 or 赢.get("盐序") == "盐在正文前"
    assert 赢.get("盐序") == "盐在正文前", "重算结果未声明盐在正文前"


def test_重算产出与对端前盐向量一致():
    eid = _建事件()
    rep = 投递.重算签名(eid)
    期望 = 投递._签名("v1", eid, "race-salt")
    assert rep["签名摘要"] == 期望
    复核 = 投递.本地复核("v1", eid, "race-salt")
    assert 复核["通过"] is True
    assert 复核["一致"] is True
    assert 复核["读集合"].startswith(签名目录.现行盐() + "|"), "读集合不是盐在正文前"


def test_重算不产生重复签名行():
    eid = _建事件()
    投递.重算签名(eid)
    投递.重算签名(eid)
    from app.db import 连接
    c = 连接()
    try:
        n = c.execute(
            "SELECT COUNT(*) AS c FROM 签名账册 WHERE 事件号=?", (eid,)
        ).fetchone()["c"]
    finally:
        c.close()
    assert n == 1, f"同一事件签名账册出现{n}行，重算未做事件级互斥/覆盖"


def test_投递主路径签名也是前盐口径():
    eid = _建事件()
    r = 投递.投递一次(eid)
    assert r["状态"] == "成功"
    行 = 签名目录.事件一条(eid)
    尝试 = 行["尝试"][0]
    assert 尝试.get("盐序") == "盐在正文前", "投递流水未写明盐在前还是在后"
    assert 尝试["签名摘要"] == 投递._签名("v1", eid, "race-salt")
