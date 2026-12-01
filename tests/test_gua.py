"""梅花易数：取卦/互卦/变卦/体用/起卦记录的确定性测试。

这些用例的意义不是"跑通"，而是**钉住规则**：取余、动爻、互卦取爻的方法、
体用方向，每一条错了都不会报错，只会静默算出另一张盘。
"""

from __future__ import annotations

import json

import pytest

from engine.gua import constants as C
from engine.gua import meihua, record
from engine.gua.meihua import Hexagram


class TestTables:
    def test_eight_trigrams_have_distinct_bits(self):
        bits = [tuple(row["bits"]) for row in C.TRIGRAMS.values()]
        assert len(set(bits)) == 8
        assert set(C.TRIGRAM_BY_BITS) == set(bits)

    def test_xiantian_numbers_cover_one_to_eight(self):
        numbers = sorted(row["number"] for row in C.TRIGRAMS.values())
        assert numbers == list(range(1, 9))
        # 先天数：乾1 兑2 离3 震4 巽5 坎6 艮7 坤8
        assert C.TRIGRAM_BY_NUMBER[3] == "离"
        assert C.TRIGRAMS["离"]["bits"] == (1, 0, 1)
        assert C.TRIGRAMS["艮"]["bits"] == (0, 0, 1)

    def test_elements_follow_the_standard_assignments(self):
        assert {name: row["element"] for name, row in C.TRIGRAMS.items()} == {
            "乾": "金", "兑": "金", "离": "火", "震": "木",
            "巽": "木", "坎": "水", "艮": "土", "坤": "土",
        }

    def test_sixty_four_hexagrams_are_a_bijection_over_pairs(self):
        """八经卦两两组合正好 64 种，六十四卦必须一一对应——多一个少一个都说明表错了。"""
        pairs = {(row[2], row[3]) for row in C.HEXAGRAM_TABLE}
        assert len(C.HEXAGRAM_TABLE) == 64
        assert len(pairs) == 64 == 8 * 8
        assert sorted(row[0] for row in C.HEXAGRAM_TABLE) == list(range(1, 65))
        assert len({row[1] for row in C.HEXAGRAM_TABLE}) == 64

    @pytest.mark.parametrize("name,upper,lower", [
        ("乾", "乾", "乾"), ("坤", "坤", "坤"), ("屯", "坎", "震"), ("蒙", "艮", "坎"),
        ("履", "乾", "兑"), ("小畜", "巽", "乾"), ("泰", "坤", "乾"), ("否", "乾", "坤"),
        ("噬嗑", "离", "震"), ("既济", "坎", "离"), ("未济", "离", "坎"), ("中孚", "巽", "兑"),
    ])
    def test_named_hexagrams(self, name, upper, lower):
        entry = C.hexagram_by_pair(upper, lower)
        assert entry["name"] == name

    def test_generates_and_overcomes(self):
        assert C.generates("木", "火") and C.generates("水", "木")
        assert C.overcomes("水", "火") and C.overcomes("金", "木")
        assert not C.generates("火", "木")


class TestCast:
    def test_time_hexagram_hand_example(self):
        """甲子年正月初一子时：3 → 离，4 → 震，动爻 4 → 火雷噬嗑。"""
        hexagram, moving = meihua.time_hexagram(year_branch_seq=1, lunar_month=1,
                                                lunar_day=1, hour_branch_seq=1)
        assert hexagram.full == "火雷噬嗑"
        assert hexagram.number == 21
        assert moving == 4

    def test_time_hexagram_uses_later_numbers(self):
        hexagram, moving = meihua.time_hexagram(year_branch_seq=7, lunar_month=10,
                                                lunar_day=22, hour_branch_seq=9)
        assert hexagram.full == "山地剥"
        assert moving == 6

    def test_number_hexagram_remainder_rules(self):
        hexagram, moving = meihua.number_hexagram(8, 8)
        assert hexagram.full == "地地坤"          # 8 的余数是 0 → 取满数 8
        assert moving == 4                        # (8+8) % 6 = 4

        hexagram, moving = meihua.number_hexagram(9, 7)
        assert hexagram.full == "天山遁"          # 9%8=1 乾上，7%8=7 艮下
        assert moving == 4                        # (9+7) % 6 = 4
        # 16 % 6 = 4，与上面算出的一致——取余规则本身要能被手算复核

    def test_number_hexagram_negative_input_is_absolute(self):
        assert meihua.number_hexagram(-9, 7)[0].full == meihua.number_hexagram(9, 7)[0].full

    def test_number_hexagram_third_number_feeds_moving_line(self):
        hexagram, moving = meihua.number_hexagram(8, 8, 1)
        assert hexagram.full == "地地坤" and moving == 5   # (8+8+1) % 6 = 5

    def test_throws_hexagram_matches_hand_example(self):
        """7 8 9 6 7 8（自下而上）：本卦既济，动爻三、四，变卦随，互卦未济。"""
        hexagram, moving = meihua.throws_hexagram([7, 8, 9, 6, 7, 8])
        cast = meihua.build_cast(hexagram, moving)
        assert cast.hexagram.full == "水火既济"
        assert cast.moving == [3, 4]
        assert cast.moving_labels == ["九三", "六四"]
        assert cast.changed is not None and cast.changed.full == "泽雷随"
        assert cast.mutual is not None and cast.mutual.full == "火水未济"

    def test_static_hexagram_has_no_changed_and_flags_uncertainty(self):
        hexagram, moving = meihua.throws_hexagram([7, 8, 7, 8, 7, 8])
        cast = meihua.build_cast(hexagram, moving)
        assert cast.moving == []
        assert cast.changed is None
        assert cast.body_use["uncertain"] is True
        assert "六爻皆静" in cast.body_use["reason"]

    def test_mutual_hexagram_takes_lines_2_to_5(self):
        hexagram = meihua.hexagram_from_lines((0, 0, 0, 0, 0, 1))   # 山地剥
        assert meihua.mutual_hexagram(hexagram).full == "地地坤"

    def test_body_use_direction(self):
        """动爻在下卦 → 上卦为体；动爻在上卦 → 下卦为体。动者为用、静者为体。"""
        hexagram = meihua.hexagram_from_lines((1, 0, 0, 1, 0, 1))   # 火雷噬嗑
        lower_moving = meihua.body_use(hexagram, [2])
        assert lower_moving["body"]["name"] == "离"
        assert lower_moving["use"]["name"] == "震"
        assert lower_moving["uncertain"] is False

        upper_moving = meihua.body_use(hexagram, [4])
        assert upper_moving["body"]["name"] == "震"
        assert upper_moving["use"]["name"] == "离"

    def test_body_use_is_uncertain_when_both_halves_move(self):
        hexagram = meihua.hexagram_from_lines((1, 0, 1, 0, 1, 0))
        result = meihua.body_use(hexagram, [1, 6])
        assert result["uncertain"] is True
        assert "不专" in result["reason"]

    @pytest.mark.parametrize("body,use,kind", [
        ("金", "土", "用生体"), ("土", "金", "体生用"),
        ("水", "火", "体克用"), ("火", "水", "用克体"),
        ("木", "木", "比和"),
    ])
    def test_relation_kinds(self, body, use, kind):
        assert meihua.relation_between(body, use)["kind"] == kind

    def test_relation_leaning_never_judges(self):
        """倾向语只能是"顺势/需谨慎/适合等待/适合沟通/宜先观察"这一档，不许出现吉凶判决。"""
        allowed = {"顺势", "需谨慎", "适合等待", "适合沟通", "宜先观察"}
        for row in meihua.RELATION_TONE.values():
            assert row["leaning"] in allowed


class TestTexts:
    def test_all_sixty_four_hexagrams_have_text(self):
        from engine.gua import texts
        data = __import__("json").loads(
            __import__("pathlib").Path(texts.DATA_PATH).read_text(encoding="utf-8"))
        assert len(data["hexagrams"]) == 64
        assert sorted(item["number"] for item in data["hexagrams"]) == list(range(1, 65))
        assert all(item["guaci"] for item in data["hexagrams"])

    def test_known_guaci(self):
        from engine.gua import texts
        assert texts.entry("乾")["guaci"].startswith("元亨")
        assert "利牝马之贞" in texts.entry("坤")["guaci"]
        assert texts.line_texts("乾", [1])[0]["text"].startswith("初九：潜龙勿用")

    def test_moving_lines_only(self):
        from engine.gua import texts
        picked = texts.line_texts("既济", [3, 4])
        assert [item["position"] for item in picked] == [3, 4]

    def test_static_cast_has_no_line_texts(self):
        from engine.gua import texts
        assert texts.for_cast("坤", [])["yaoci"] == []

    def test_disputed_text_is_flagged_not_hidden(self):
        from engine.gua import texts
        assert texts.disputed("坎")
        result = texts.for_cast("坎", [])
        assert result["status"] == "disputed" and result["disputed"]

    def test_yong_jiu_is_not_attached_to_a_single_line(self):
        """乾的用九是第七项，不属于任何单个动爻，不该出现在六爻返回里。"""
        from engine.gua import texts
        picked = texts.line_texts("乾", [1, 2, 3, 4, 5, 6])
        assert len(picked) == 6
        assert all("用九" not in item["text"] for item in picked)

    def test_record_carries_texts_and_flags_dispute(self):
        # 30 % 8 = 6 → 坎；上下皆坎是「坎为水」，属于已知字句存疑的那几卦之一
        built = record.build(record.GuaRequest(method="数字卦", when="2026-11-30 15:22",
                                               place="北京", numbers=[30, 30])).to_dict()
        assert built["cast"]["primary_text"].endswith("坎")
        assert built["texts"]["available"] is True
        assert built["texts"]["status"] == "disputed"
        # 断句是**原文版本**问题，不是这次起卦的输入问题：它归 textual。
        # 两者混在 uncertain 里会让下游把"原文版本存疑"读成"这张卦不可信"。
        assert any("断句" in item for item in built["textual"])
        assert not any("断句" in item for item in built["uncertain"])


class TestRecord:
    def test_time_cast_is_reproducible(self):
        """同一份起卦记录重算两次必须逐字节相同——事实层的底线。"""
        payload = dict(method="时间卦", when="2026-11-30 15:22", place="北京")
        first = json.dumps(record.build(record.GuaRequest(**payload)).to_dict(),
                           ensure_ascii=False, sort_keys=True)
        second = json.dumps(record.build(record.GuaRequest(**payload)).to_dict(),
                            ensure_ascii=False, sort_keys=True)
        assert first == second

    def test_time_cast_applies_true_solar_time(self):
        built = record.build(record.GuaRequest(method="时间卦", when="2026-11-30 15:22",
                                               place="北京")).to_dict()
        assert built["true_solar"]["applied"] is True
        # 北京 116.41°E 比 120°E 慢约 14.4 分钟，均时差 +10 分左右 → 合计约 −4 分
        assert -6 <= built["true_solar"]["total_correction_minutes"] <= -2
        assert built["lunar"]["hour_from"] == "真太阳时"
        assert built["lunar"]["hour_branch"] == "申"

    def test_time_cast_flags_missing_place(self):
        built = record.build(record.GuaRequest(method="时间卦", when="2026-11-30 15:22",
                                               place="查不到的地方名")).to_dict()
        assert built["true_solar"]["applied"] is False
        assert any("真太阳时" in item for item in built["uncertain"])

    def test_solar_term_boundary_is_flagged(self):
        """2024 立春在 2 月 4 日 16:27（北京时间）——16:30 起卦必须标"不确定"。"""
        built = record.build(record.GuaRequest(method="时间卦", when="2024-02-04 16:30",
                                               place="北京")).to_dict()
        names = [item for item in built["uncertain"] if "立春" in item]
        assert names, built["uncertain"]
        assert built["lunar"]["solar_term"]["name"] == "立春"

    def test_far_from_solar_term_is_not_flagged(self):
        built = record.build(record.GuaRequest(method="时间卦", when="2026-11-30 15:22",
                                               place="北京")).to_dict()
        assert not any("交节" in item for item in built["uncertain"])

    def test_dst_window_is_detected(self):
        """1990-05-20 15:00 北京处于夏令时，标准偏移是 +09:00 而不是 +08:00。"""
        built = record.build(record.GuaRequest(method="摇卦", when="1990-05-20 15:00",
                                               place="北京",
                                               throws=[7, 8, 9, 6, 7, 8])).to_dict()
        assert built["when"]["dst"] is True
        assert built["when"]["tz_offset_minutes"] == 540

    def test_missing_when_is_rejected(self):
        with pytest.raises(ValueError, match="缺起卦时间"):
            record.build(record.GuaRequest(method="时间卦", place="北京"))

    def test_unknown_method_is_rejected(self):
        with pytest.raises(ValueError, match="不支持的起卦方式"):
            record.build(record.GuaRequest(method="六爻", when="2026-11-30 15:22"))

    def test_number_cast_requires_two_or_three_numbers(self):
        with pytest.raises(ValueError, match="数字卦需要"):
            record.build(record.GuaRequest(method="数字卦", when="2026-11-30 15:22",
                                           numbers=[3]))

    def test_throw_cast_requires_six_values(self):
        with pytest.raises(ValueError, match="摇卦需要 6 次结果"):
            record.build(record.GuaRequest(method="摇卦", when="2026-11-30 15:22",
                                           throws=[7, 8, 9, 6, 7]))

    def test_throw_cast_rejects_invalid_values(self):
        with pytest.raises(ValueError, match="只能是 6/7/8/9"):
            record.build(record.GuaRequest(method="摇卦", when="2026-11-30 15:22",
                                           throws=[7, 8, 9, 6, 7, 5]))

    def test_declaration_separates_method_from_reading_system(self):
        """摇卦是六爻的起卦法、梅花是解读体系：声明卡必须把两件事分开写。"""
        built = record.build(record.GuaRequest(method="摇卦", when="2026-11-30 15:22",
                                               place="北京",
                                               throws=[7, 8, 9, 6, 7, 8])).to_dict()
        declaration = built["declaration"]
        assert declaration["system"] == "梅花易数"
        assert "六爻式六次记录" in declaration["method_source"]
        assert "不谈六亲" in declaration["reading"]
        assert "来源不同" in declaration["note"]

    def test_raw_input_is_kept(self):
        built = record.build(record.GuaRequest(method="数字卦", when="2026-11-30 15:22",
                                               place="北京", numbers=[8, 8, 1])).to_dict()
        assert built["raw"]["numbers"] == [8, 8, 1]

    def test_fact_layer_carries_no_interpretation(self):
        """事实层不许出现解读词：这里出现"你会""建议""因为"就说明层混了。"""
        built = record.build(record.GuaRequest(method="时间卦", when="2026-11-30 15:22",
                                               place="北京")).to_dict()
        text = json.dumps(built, ensure_ascii=False)
        for word in ("你会", "建议你", "注定", "大凶", "灾"):
            assert word not in text
