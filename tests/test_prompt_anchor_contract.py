"""提示词里列出的锚点别名，必须在真盘上解析得到。

这条测试是为了挡住一类**只在真实链路里暴露**的故障：
提示词表格写着「你可以这样引用」，模型照着写，校验器却说"字段不存在"，
然后这段被判编造、被重写、整篇被降级——用户看到的是"排盘失败"。

别名表（`verify.py` 的 *_ALIASES）与提示词表格是同一个契约的两半，
必须由测试锁在一起，否则下一次改字段还会漂。
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from engine.astro.engine import build_astro_chart
from engine.bazi.engine import build_bazi_chart
from engine.reading.verify import check_anchors
from engine.ziwei.engine import build_ziwei_chart

PROMPTS = Path(__file__).resolve().parents[1] / "engine" / "reading" / "prompts"

PAYLOAD = {
    "calendar_type": "solar",
    "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
    "gender": "male",
    "time_precision": "L0",
    "birthplace": {"name": "北京", "latitude": 39.9, "longitude": 116.41,
                   "tz_offset_minutes": 480},
}

ALIAS_RE = re.compile(r"`((?:八字|紫微|星盘|占星|塔罗)\.[^`]+)`")
PREFIX_KIND = {"八字": "bazi", "紫微": "ziwei", "星盘": "astro", "占星": "astro",
               "塔罗": "tarot"}


def _documented_anchors() -> list[tuple[str, str]]:
    """从提示词表格里抓出所有 `体系.字段` 形式的别名。"""
    found: list[tuple[str, str]] = []
    for path in sorted(PROMPTS.glob("*.md")):
        for match in ALIAS_RE.finditer(path.read_text(encoding="utf-8")):
            alias = match.group(1).strip()
            if "/" in alias:                      # 表格里 `八字.甲 / 八字.乙` 的写法
                for part in alias.split("/"):
                    part = part.strip()
                    if "." in part and len(part.split(".")) > 1:
                        found.append((path.name, part))
                continue
            found.append((path.name, alias))
    return found


@pytest.fixture(scope="module")
def charts():
    from engine.tarot.engine import build_tarot_draw
    from engine.ziwei.liunian import build_ziwei_liunian

    ziwei = build_ziwei_chart(dict(PAYLOAD))
    # 紫微的流年锚点只在盘里附了流年层时可用；提示词里也写明是条件性的。
    # 契约测试必须把"数据齐全"这一支测到，否则永远只会看到 path_not_found。
    ziwei["liunian"] = build_ziwei_liunian(ziwei)
    return {
        "bazi": build_bazi_chart(dict(PAYLOAD)),
        "ziwei": ziwei,
        "astro": build_astro_chart(dict(PAYLOAD)),
        "tarot": build_tarot_draw({**PAYLOAD, "spread": "three", "seed": 20261124,
                                   "question": "要不要换工作"}),
    }


def _anchors_for_test(charts: dict) -> list[tuple[str, str]]:
    """把表格里的占位写法换成真实对象——占位写法同样要能解析。

    `塔罗.位置.<位置名>.牌` 这类模板若直接跳过，塔罗的锚点就永远没有覆盖，
    真实故障正是从这条缝里漏过去的（每张牌都锚不上，塔罗每次都降级）。
    """
    out: list[tuple[str, str]] = []
    positions = [c["position"] for c in charts["tarot"]["draw"]["cards"]]
    analysis = charts["tarot"].get("analysis") or {}
    palace_names = [p["name"] for p in charts["ziwei"]["palaces"]]
    # 宫名 → 该宫的星名（用于展开 `宫.<宫名>.亮度.<星名>`：
    # <星名> 只能取该宫真实存在的星，否则测的是"不存在的星"）
    stars_of = {
        p["name"]: [s["name"] for s in (p.get("major_stars") or []) + (p.get("minor_stars") or [])]
        for p in charts["ziwei"]["palaces"]
    }
    planet_names = [p["name"] for p in charts["astro"].get("planets") or []]
    for source, alias in _documented_anchors():
        if "<星A>" in alias or "<星B>" in alias:
            continue                     # 行星两两组合，由动态解析覆盖
        if "<位置名>" in alias:
            for pos in positions:
                out.append((source, alias.replace("<位置名>", pos)))
            continue
        if "<神煞名>" in alias:
            # 只展开该盘真实命中的神煞：未命中的名字在 `shensha.absent` 里，
            # 它们本就该被拒——拿它们做"别名能解析"的样本等于自相矛盾
            # （未命中神煞必须被判编造，见 tests/test_lexicon.py）。
            for item in (charts["bazi"].get("shensha") or {}).get("list") or []:
                out.append((source, alias.replace("<神煞名>", item["name"])))
            continue
        if "<宫名>" in alias and "<星名>" in alias:
            for name in palace_names:
                for star in stars_of.get(name) or []:
                    out.append((source, alias.replace("<宫名>", name).replace("<星名>", star)))
            continue
        if "<宫名>" in alias:
            # 十二宫逐个展开：只测命宫会漏掉"宫名拼错/某宫缺失"这类故障
            for name in palace_names:
                out.append((source, alias.replace("<宫名>", name)))
            continue
        if "<星名>" in alias:
            for name in planet_names:
                out.append((source, alias.replace("<星名>", name)))
            continue
        if "<1-12>" in alias:
            # 十二宫序号逐个展开（此前只当占位符跳过，等于没测）
            for n in range(1, 13):
                out.append((source, alias.replace("<1-12>", str(n))))
            continue
        if "<元素>" in alias:
            for elem in analysis.get("element_count") or {}:
                out.append((source, alias.replace("<元素>", elem)))
            continue
        if "<花色>" in alias:
            for suit in analysis.get("suit_count") or {}:
                out.append((source, alias.replace("<花色>", suit)))
            continue
        if "<n>" in alias:
            # `大运.list.<n>` 的 n 从 1 起算（人话的第几步），所以探针取 1、2 两步。
            # 取 0 会正好落进"0 基数组"的旧读法里，也就测不出这次的坐标修复。
            for n in (1, 2):
                out.append((source, alias.replace("<n>", str(n))))
            continue
        out.append((source, alias))
    return out


class TestPromptAnchorContract:
    def test_prompt_tables_are_found(self):
        anchors = _documented_anchors()
        assert len(anchors) >= 30, f"只抓到 {len(anchors)} 个锚点，正则或表格结构变了"

    def test_every_documented_alias_resolves(self, charts):
        broken: list[str] = []
        for source, alias in _anchors_for_test(charts):
            prefix, _, rest = alias.partition(".")
            kind = PREFIX_KIND.get(prefix)
            chart = charts.get(kind or "")
            if chart is None:
                continue
            errors = check_anchors(f"[{alias}=__probe__]", chart)
            reasons = {e.get("reason") for e in errors}
            if "path_not_found" in reasons:
                broken.append(f"{source}: {alias}")
        assert not broken, "提示词承诺了但校验器不认的别名：\n" + "\n".join(broken)

    def test_no_prompt_alias_is_globally_structured(self, charts):
        """整块结构化字段（dict）不能当锚点值——提示词里也不该出现这种写法。"""
        bad: list[str] = []
        for source, alias in _anchors_for_test(charts):
            prefix, _, _ = alias.partition(".")
            chart = charts.get(PREFIX_KIND.get(prefix) or "")
            if chart is None:
                continue
            errors = check_anchors(f"[{alias}=__probe__]", chart)
            if any(e.get("reason") == "value_shape_unsupported" for e in errors):
                bad.append(f"{source}: {alias}")
        assert not bad, "提示词让人锚定整块结构化字段（无法核对）：\n" + "\n".join(bad)
