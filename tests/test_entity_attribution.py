"""亮度归属、缺口声明"没有命中"——两条都是真跑测抓到的误报（docs/28）。

1. `天马、火星陷`：正则跨过了一颗星。天马本盘不评亮度、火星有 `陷`，
   按"离亮度词最近的那颗星"归属才对。按匹配起点判会把一句正确的话判成编造。
2. `本盘算过但没有命中的有天乙贵人、禄神`：这是最规范的缺口声明，
   却因为 `DISCLAIMER_CUES` 缺"没有命中"被判成"说了盘上没有的神煞"，随后删句。
"""

from __future__ import annotations

import pytest

from engine.reading.verify import check_entities


class TestBrightnessAttribution:
    @pytest.fixture(scope="class")
    @staticmethod
    def palace_with_two(ziwei_chart):
        """找一座同时有「不评亮度的辅星」和「有亮度的煞星」的宫。"""
        for palace in ziwei_chart["palaces"]:
            minor = {s["name"]: s.get("brightness") or "" for s in palace.get("minor_stars") or []}
            graded = [n for n, b in minor.items() if b]
            blank = [n for n, b in minor.items() if not b]
            if graded and blank:
                return palace["name"], graded[0], minor[graded[0]], blank[0]
        pytest.skip("测试盘里没有同时满足条件的宫")

    def test_claim_about_the_graded_star_is_clean(self, ziwei_chart, palace_with_two):
        palace, graded, value, _blank = palace_with_two
        text = f"- {palace}宫{graded}{value}[紫微.宫.{palace}.亮度.{graded}={value}]。"
        types = [e.get("type") for e in check_entities(text, ziwei_chart, "ziwei")]
        assert "brightness" not in types

    def test_claim_about_the_ungraded_star_is_still_caught(self, ziwei_chart, palace_with_two):
        palace, _graded, _value, blank = palace_with_two
        text = f"- {palace}宫{blank}庙。"
        types = [e.get("type") for e in check_entities(text, ziwei_chart, "ziwei")]
        assert "brightness" in types


class TestAbsenceDisclaimer:
    def test_absence_sentence_naming_stars_is_not_a_claim(self, bazi_chart):
        absent = (bazi_chart.get("shensha") or {}).get("absent") or []
        assert len(absent) >= 2
        names = "、".join(absent[:3])
        text = (f"- 另外，本盘算过但**没有命中**的有{names}"
                f"[八字.神煞.absent={','.join(absent[:3])}]，所以报告里不会出现这类说法。")
        assert check_entities(text, bazi_chart, "bazi") == []
