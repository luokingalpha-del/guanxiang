"""`resolve_path` 的缺失哨兵（MISSING）不能当假值用——P5-42 的回归测试。

背景：`resolve_path` 取不到时返回的是 `MISSING`（`object()` 单例），**不是 `None`**，
也不是 `[]`。`object()` 在布尔语境里恒为真，所以 `resolve_path(...) or []` 是**空操作**：
哨兵会一路传下去。塔罗 `位置.<牌位>.牌` 那条分支以前就这么写，于是"塔罗锚点配了一张
非塔罗盘"（跨体系误用）不是报"这条锚点核对不到"，而是
`TypeError: 'object' object is not iterable` —— 判据崩成了代码 bug。

三条纪律在这里被钉住：

1. **解析不到 = 一条错误结果，不是异常**（`check_anchors` 走既有的 `path_not_found`）；
2. **错误说明带上下文**：哪个体系、哪个锚点、期望的字段；
3. **不误伤**：正常的塔罗链路一条错都不该多出来，"字段名写错"也不许被讲成"缺数据"。
"""

from __future__ import annotations

import pytest

from engine.reading import verify as V
from engine.tarot.engine import build_tarot_draw

# 一张八字盘：有 day_master_strength / shensha，没有 draw，也没有 palaces。
BAZI = {
    "pillars": {
        "year": {"ganzhi": "庚午", "nayin": "路旁土"},
        "month": {"ganzhi": "丁亥", "nayin": "屋上土"},
        "day": {"ganzhi": "乙酉", "gan": "乙", "nayin": "泉中水"},
        "time": {"ganzhi": "丙子", "nayin": "涧下水"},
    },
    "day_master_strength": {"verdict": "身弱", "score": -4.1},
    "shensha": {"list": [{"name": "桃花", "positions": ["年支午"]}],
                "absent": ["文昌贵人"]},
}


def _tarot(spread: str = "three", seed: int = 20260720) -> dict:
    return build_tarot_draw({"spread": spread, "question": "要不要换工作",
                             "seed": seed, "time_factor": "afternoon"})


class TestSentinelContract:
    """契约本身：MISSING 是真值单例，`or []` / `if not` / `== None` 对它全部失效。"""

    def test_missing_is_truthy_singleton(self):
        miss = V.resolve_path({}, ["draw", "cards"])
        assert miss is V.MISSING
        assert bool(miss) is True, "MISSING 若为假值，本文件其它判断的语义就全变了"
        assert (miss or []) is V.MISSING, "`or []` 是空操作——这正是 P5-42 的病根"
        assert miss is not None
        assert miss != []

    def test_none_value_is_not_missing(self):
        """字段存在但值为 None/空，是"空值"不是"不存在"（`_value_matches` 依赖这条）。"""
        chart = {"draw": {"cards": None}}
        assert V.resolve_path(chart, ["draw", "cards"]) is None
        assert V.resolve_path(chart, ["draw", "nope"]) is V.MISSING

    def test_resolve_alias_returns_missing_instead_of_raising(self):
        """最直接的回归点：塔罗位置分支遇到"盘里没有 draw.cards"必须返回哨兵。"""
        path, value = V._resolve_alias("位置.过去.牌", BAZI, "塔罗")
        assert value is V.MISSING
        assert path == ["draw", "cards"], "要带回「试过的盘面路径」，错误说明才说得出缺哪一块"


class TestCrossSystemAnchorIsAnErrorNotACrash:
    """① 跨体系误用：塔罗锚点用在八字盘/紫微盘/空盘上。"""

    @pytest.mark.parametrize("chart", [BAZI, {}, {"palaces": []},
                                      pytest.param("ziwei", id="紫微盘")])
    def test_tarot_position_anchor_reports_error(self, chart):
        if chart == "ziwei":
            chart = {"core": {"soul_branch": "子"}, "palaces": []}
        errors = V.check_anchors("[塔罗.位置.过去.牌=愚者]", chart)
        assert errors, "解析不到必须报错，不能静默通过"
        assert errors[0]["reason"] == "path_not_found"
        assert errors[0]["anchor"] == "[塔罗.位置.过去.牌=愚者]", "锚点原文要带回来"

    def test_error_says_which_system_and_which_block(self):
        detail = V.check_anchors("[塔罗.位置.过去.牌=愚者]", BAZI)[0]["detail"]
        assert "塔罗" in detail, "要说清是哪个体系"
        assert "draw.cards" in detail, "要说清盘里缺的是哪块数据"
        assert "位置.过去.牌" in detail, "要说清是哪条锚点/期望的字段"

    def test_error_shape_matches_other_path_not_found(self):
        """形状与同一条通道上的其它错误一致（anchor / reason / detail / suggest）。"""
        mine = V.check_anchors("[塔罗.位置.过去.牌=愚者]", BAZI)[0]
        other = V.check_anchors("[八字.日主.寿元=八十]", BAZI)[0]
        assert set(mine) == set(other) == {"anchor", "reason", "detail", "suggest"}
        assert mine["reason"] == other["reason"] == "path_not_found"

    def test_evidence_panel_also_survives(self):
        """`anchor_evidence` 走同一个解析器：面板也不能崩（用户点开"可核对"那条路径）。"""
        rows = V.anchor_evidence("[塔罗.位置.过去.牌=愚者]", {"tarot": BAZI})
        assert len(rows) == 1
        assert rows[0]["ok"] is False
        assert rows[0]["reason"] == "path_not_found"


class TestNormalChainUnchanged:
    """② 正常链路：塔罗盘上的正确锚点一条错都不多出来。"""

    def test_valid_position_anchors_pass(self):
        chart = _tarot()
        cards = chart["draw"]["cards"]
        text = "，".join(f"[塔罗.位置.{c['position']}.牌={c['card']}]" for c in cards)
        assert V.check_anchors(text, chart) == []

    def test_wrong_value_is_still_value_mismatch(self):
        chart = _tarot()
        wrong = "愚者" if chart["draw"]["cards"][0]["card"] != "愚者" else "世界"
        errors = V.check_anchors(f"[塔罗.位置.过去.牌={wrong}]", chart)
        assert [e["reason"] for e in errors] == ["value_mismatch"]

    def test_unknown_position_is_still_path_not_found(self):
        chart = _tarot()
        errors = V.check_anchors("[塔罗.位置.不存在的位置.牌=正义]", chart)
        assert [e["reason"] for e in errors] == ["path_not_found"]

    def test_bazi_chain_unaffected(self):
        assert V.check_anchors("[八字.日主.强弱=身弱]", BAZI) == []
        assert V.check_anchors("[八字.日主.评分=-4.1]", BAZI) == []


class TestWordingStaysHonest:
    """"缺数据"与"字段名写错"必须分开说，否则重写循环会照着改错方向。"""

    def test_typo_on_the_right_chart_is_not_reported_as_missing_block(self):
        """兜底直译 JSON 路径的分支：解析不到就是字段名不对，不许说成缺数据。"""
        detail = V.check_anchors("[八字.日主.寿元=八十]", BAZI)[0]["detail"]
        assert detail.startswith("字段 日主.寿元 不存在"), detail
        assert "这块数据" not in detail, detail

    def test_miss_inside_an_existing_block_is_not_reported_as_missing_block(self):
        """`shensha.list` 在盘里，缺的是里面那颗星——不是缺数据块。"""
        detail = V.check_anchors("[八字.神煞.天乙贵人=年支午]", BAZI)[0]["detail"]
        assert detail.startswith("字段 神煞.天乙贵人 不存在"), detail
        assert "这块数据" not in detail, detail
