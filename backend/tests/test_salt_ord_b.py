"""失败测乙（右页）：复核对账把反序影子误标成与对端一致，序红。

骨签：盐必须在正文前且与对端一致。
覆盖两种盐序工程形态：
  甲态：盐序收进切流审计账册，锁指纹、拒回刷相反顺序；
  乙态：反序自认成功拨入只读归档，现行复核改读与对端一致的读集合（双写两轨）。
"""
import os
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp()
os.environ["数据目录"] = _tmp
os.environ["夹具目录"] = str(Path(__file__).resolve().parents[2] / "fixtures")

from app import seed
from app.services import salto, salto_audit, salto_cutover, salto_dualwrite, 说明, 互证, 夹具


def setup_module():
    seed.初始化库()


def test_新鲜库默认未对齐_对账必须亮序红():
    """缺陷复现：面板芯片假绿，真相是拼序颠倒，读轨仍是 old_track。"""
    dash = salto.dashboard()
    assert dash["panel_chip"] == "盐序已亮"
    # 现状：芯片绿但没对齐——假绿必须被对账识别
    assert dash["panel_pack_mismatch"] is True
    assert hasattr(salto_audit, "对账"), "salto_audit.对账 缺失：复核对账无法识别反序影子"
    账 = salto_audit.对账()
    assert 账["序红"] is True, "反序影子未被对账标红"
    assert 账["对端一致"] is False


def test_仓情不得硬编码对齐_须与看板同口径():
    dash = salto.dashboard()
    仓 = 说明.仓情()
    assert 仓["salto_aligned"] == dash["aligned"], "仓情 salto_aligned 与看板口径相反（硬编码假绿）"


def test_切流账册形态_锁指纹并拒回刷相反顺序():
    assert hasattr(salto, "对齐切流"), "salto.对齐切流 缺失：盐序未收进审计账册"
    rep = salto.对齐切流()
    assert rep["active_read"] == "cutover_book"
    assert rep["reject_refresh"] is True
    assert rep["cutover_fp"] not in ("", "stale-fp"), "切流指纹未锁定，仍是 stale-fp"
    dash = salto.dashboard()
    assert dash["aligned"] is True
    assert dash["panel_pack_mismatch"] is False
    # 相反顺序的回刷必须被拒，而不是静默改写盐位
    assert hasattr(salto_cutover, "拒回刷"), "salto_cutover.拒回刷 缺失"
    拒 = salto_cutover.拒回刷({"顺序": "正文|盐"})
    assert 拒.get("拒") is True
    # 拒绝后指纹与读轨不动
    again = salto.dashboard()
    assert again["cutover_fp"] == dash["cutover_fp"]
    assert again["active_read"] == "cutover_book"
    # 对账转绿
    assert salto_audit.对账()["序红"] is False


def test_双写归档形态_反序影子只读归档_现行读集合改对端口径():
    assert hasattr(salto, "对齐双写"), "salto.对齐双写 缺失：未实现双写两轨"
    样 = 夹具.读取("反序盐样本")
    rep = salto.对齐双写(反序影子=样["盐序"]["后盐"])
    assert rep["active_read"] == "live_flag"
    assert rep["live_flag"]
    归档 = salto.archive_rows()
    assert len(归档) > 0, "反序自认成功未拨入归档"
    blob = "\n".join(r["值"] for r in 归档)
    assert 样["盐序"]["后盐"]["拼接"] in blob, "归档里找不到后盐反序影子"
    # 归档只读：写回必须被拒
    assert hasattr(salto_dualwrite, "归档只读"), "salto_dualwrite.归档只读 缺失"
    assert salto_dualwrite.归档只读() is True
    # 现行读集合已切到与对端一致的前盐
    dash = salto.dashboard()
    assert dash["aligned"] is True
    assert salto.active_read_ref() == "live_flag"
    assert salto_audit.对账()["对端一致"] is True


def test_半修展示不得继续冒充绿():
    rep = salto.half_fix_display()
    # 半修（只亮芯片、读轨仍旧）必须自报 half_fixed，不能再当成功收口
    assert rep["panel_pack_mismatch"] == (not salto.dashboard()["aligned"])
    if not salto.dashboard()["aligned"]:
        assert rep["half_fixed"] is True


def test_互证批次跨表带盐序对账结论():
    rep = 互证.跑一次()
    对账 = rep["盐序对账"]
    assert 对账["盐序"] == "盐在正文前"
    assert 对账["拼接顺序"] == "盐|正文"
    # 说明里写明盐在前还是在后
    assert "盐序=盐在正文前" in rep["说明"]
    # 切流对齐后序红转绿
    salto.对齐切流()
    rep2 = 互证.跑一次()
    assert rep2["盐序对账"]["序红"] is False
    assert rep2["盐序对账"]["对端一致"] is True
