# -*- coding: utf-8 -*-
"""「日支」是「日柱地支」的口语写法（P1-13）。

实测：模型写 `[八字.日支.藏干=辛]`，旧别名表只认 `日柱.藏干`，于是被判 path_not_found，
卡片上凭空出现「· 待核」。这里钉住三条口语别名都能解析。
"""
from __future__ import annotations

from engine.orchestrator.cards import Card, check_card

CHARTS = {"bazi": {"pillars": {"day": {"ganzhi": "乙酉", "zhi": "酉", "hide_gan": ["辛"]}}}}


def _card(anchor: str) -> Card:
    return Card(title="日支七杀：被要求时靠近",
                observe="对方一句普通的追问，会先当成考核来应对。",
                basis_line="日支酉金七杀（七杀＝外来的要求与压力）贴日主 → 要求被接成自己的要求。",
                scenes=["被问到时先给出一套完整方案"],
                tension="好处是很少落空；代价是把关心听成考核。",
                attempt="先回一句我想想再说。",
                reflect=["希望对方用什么方式问？"],
                anchors=[anchor])


def test_day_branch_aliases_resolve():
    for anchor in ("[八字.日支.藏干=辛]", "[八字.日支=酉]", "[八字.日柱.干支=乙酉]"):
        findings = [f for f in check_card(_card(anchor), CHARTS) if f["kind"] == "anchor"]
        assert findings == [], f"{anchor} 仍被判锚点错误：{findings}"
