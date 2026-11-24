"""生成的锚点白名单必须**逐条真的能解析**。

这是把"提示词里教模型写什么"和"校验器认什么"锁在一起的最后一环：
白名单是从 `verify.py` 的别名表生成的，所以只要生成逻辑不撒谎，
模型照着抄就不会再被判"字段不存在"。

真实故障（本轮实测）：分段写手反复写 `八字.流年.关系类型`、`塔罗.位置.现在.牌`——
提示词说"逐字照抄白名单"却没给白名单，模型只能猜，猜错就整段重写。
"""

from __future__ import annotations

import re

import pytest

from engine.astro.engine import build_astro_chart
from engine.bazi.engine import build_bazi_chart
from engine.reading.prompt_builder import anchor_alias_lines
from engine.reading.verify import check_anchors
from engine.ziwei.engine import build_ziwei_chart

PAYLOAD = {
    "calendar_type": "solar",
    "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
    "gender": "male", "time_precision": "L0",
    "birthplace": {"name": "北京", "latitude": 39.9, "longitude": 116.41,
                   "tz_offset_minutes": 480},
}

ALIAS_LINE_RE = re.compile(r"(八字|紫微|占星|塔罗)\.([^\s　]+)")


@pytest.fixture(scope="module")
def charts():
    from engine.tarot.engine import build_tarot_draw
    from engine.ziwei.liunian import build_ziwei_liunian

    ziwei = build_ziwei_chart(dict(PAYLOAD))
    ziwei["liunian"] = build_ziwei_liunian(ziwei)   # 流年别名只在附了流年层时可用
    return {
        "八字": build_bazi_chart(dict(PAYLOAD)),
        "紫微": ziwei,
        "占星": build_astro_chart(dict(PAYLOAD)),
        "塔罗": build_tarot_draw({**PAYLOAD, "spread": "three", "seed": 7,
                                  "question": "要不要换工作"}),
    }


def _listed(text: str) -> list[tuple[str, str]]:
    return [(m.group(1), m.group(0)) for m in ALIAS_LINE_RE.finditer(text)]


class TestGeneratedWhitelist:
    def test_all_four_systems_are_listed(self):
        prefixes = {prefix for prefix, _ in _listed(anchor_alias_lines())}
        assert prefixes == {"八字", "紫微", "占星", "塔罗"}

    def test_no_structured_field_is_taught(self):
        listed = {alias for _, alias in _listed(anchor_alias_lines())}
        for structured in ("八字.五行.权重", "塔罗.元素.分布", "塔罗.花色.分布"):
            assert structured not in listed, f"教了无法核对的结构化字段：{structured}"

    def test_every_listed_alias_resolves_on_a_real_chart(self, charts):
        """占位模板换成真实对象后必须能解析；占位符本身不算。"""
        tarot = charts["塔罗"]
        positions = [c["position"] for c in tarot["draw"]["cards"]]
        analysis = tarot.get("analysis") or {}
        broken: list[str] = []

        for prefix, alias in _listed(anchor_alias_lines()):
            if "<序号>" in alias or "<星A>" in alias or "<星B>" in alias:
                continue                          # 序号型由动态解析覆盖，抽不出来
            candidates: list[str] = [alias]
            if "<宫名>" in alias:
                candidates = [alias.replace("<宫名>", p["name"])
                              for p in charts["紫微"]["palaces"]]
            elif "<星名>" in alias:
                candidates = [alias.replace("<星名>", pl["name"])
                              for pl in charts["占星"]["planets"]]
            elif "<位置名>" in alias:
                candidates = [alias.replace("<位置名>", pos) for pos in positions]
            elif "<元素>" in alias:
                candidates = [alias.replace("<元素>", e)
                              for e in analysis.get("element_count") or {}]
            elif "<花色>" in alias:
                candidates = [alias.replace("<花色>", s)
                              for s in analysis.get("suit_count") or {}]
            elif "<柱>" in alias:
                candidates = [alias.replace("<柱>", p) for p in ("年柱", "月柱", "日柱", "时柱")]
            elif "<序号>" in alias:
                candidates = []

            for candidate in candidates:
                body = candidate.split(".", 1)[1]
                rewritten = f"[{prefix}.{body}=__probe__]"
                errors = check_anchors(rewritten, charts[prefix])
                if any(e.get("reason") == "path_not_found" for e in errors):
                    broken.append(candidate)

        assert not broken, "白名单里有提示词承诺、校验器不认的别名：\n" + "\n".join(broken)
