"""紫微「宫干飞星四化」与「大限四化」图层的测试。

为什么单独一套：这一层是**可选图层**，最容易出的错不是"算错宫"，而是两种走样——
①它偷偷改动了三合派主盘（对齐测试之外没人看得见的污染）；
②它默认就打开，于是拿 iztro 金样本对照的人发现默认 payload 多了键。
所以除了算得对，还要断言"关的时候一个键都不多""开的只是追加一层"。

手算样本（三个宫）的输入取自 1990-05-20 14:30 男命这张盘，
宫名 / 宫干 / 星曜落宫都来自盘面（那部分由 `test_ziwei_alignment.py` 用金样本锁着），
本文件手算的是**新加的那一步**：宫干 → `constants.SIHUA` → 该星在哪一宫。
"""

from __future__ import annotations

import json

import pytest

from engine.common.errors import EngineUnavailableError
from engine.ziwei import constants as K
from engine.ziwei.engine import build_ziwei_chart
from engine.ziwei.flying import HUA_ORDER, RULESET, decadal_sihua, palace_sihua
from engine.ziwei.liunian import current_daxian, nominal_age_of, star_index

PAYLOAD = {
    "calendar_type": "solar",
    "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
    "gender": "male",
    "time_precision": "L0",
}


@pytest.fixture(scope="module")
def chart() -> dict:
    """默认盘（不开图层）。图层函数读的是盘面字段，与开关无关。"""
    return build_ziwei_chart(dict(PAYLOAD))


@pytest.fixture(scope="module")
def chart_on() -> dict:
    return build_ziwei_chart({**PAYLOAD, "options": {"flying_sihua": True}})


def _dump(obj) -> str:
    """逐字节比较用：键序固定，保证"相同"不是"集合相等"。"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True)


def _palace(entry: dict, name: str) -> dict:
    return next(p for p in entry["palaces"] if p["name"] == name)


def _short(entry: dict) -> dict:
    """把某一宫的飞化压成 {化: (星, 落宫名)}，方便与手算表逐条对账。"""
    return {h: (v["star"], v["palace_name"]) for h, v in entry["sihua"].items()}


# ---------------------------------------------------------------- 表的完整性

class TestTable:
    def test_ten_stems_four_hua_complete(self):
        """10 个天干 × 4 化，一个都不能少；四颗星还必须互不相同。

        这不是复述代码：`constants.SIHUA` 是年干四化的唯一出处，
        飞星图层直接复用它。表有洞 → 生年四化与宫干飞化会同时错。
        """
        assert set(K.SIHUA) == set(K.STEMS), "四化表的天干与 STEMS 不一致"
        assert len(K.SIHUA) == 10
        for stem, stars in K.SIHUA.items():
            assert len(stars) == 4, f"{stem} 干四化不足 4 颗"
            assert len(set(stars)) == 4, f"{stem} 干四化出现重复星：{stars}"

    def test_every_hua_star_exists_on_chart(self, chart):
        """四化表里每一颗星都能在盘面找到，否则宫干飞化会出现落空。"""
        index = star_index(chart)
        missing = [f"{stem}{hua}:{star}"
                   for stem, stars in K.SIHUA.items()
                   for hua, star in zip(HUA_ORDER, stars)
                   if star not in index]
        assert missing == [], f"这些四化星在盘上不存在：{missing}"

    def test_layer_reports_no_missing_star(self, chart):
        assert palace_sihua(chart)["missing_stars"] == []


# ---------------------------------------------------------------- 手算三例

class TestHandComputed:
    """三个手算例：宫干 → SIHUA → 找该星所在宫。

    盘面事实（来自 1990-05-20 14:30 男命，庚午年）：
      卯 仆役(己)：廉贞 破军 文昌
      午 财帛(壬)：天同 太阴 地劫
      未 子女(癸)：武曲 贪狼 左辅 右弼 天钺 陀罗
      申 夫妻(甲)：太阳 巨门 禄存 天马 火星
      戌 命宫(丙)：天机 天梁 铃星
      亥 父母(丁)：紫微 七杀 文曲
    """

    def test_case1_ming_gong_bing(self, chart):
        """命宫（戌，丙）：丙 = (天同, 天机, 文昌, 廉贞)。

        - 禄 天同 → 在午宫 → 财帛
        - 权 天机 → 在戌宫 → **命宫（本宫，自化权）**
        - 科 文昌 → 在卯宫 → 仆役
        - 忌 廉贞 → 在卯宫 → 仆役
        """
        entry = _palace(palace_sihua(chart), "命宫")
        assert entry["heavenly_stem"] == "丙"
        assert _short(entry) == {
            "禄": ("天同", "财帛"),
            "权": ("天机", "命宫"),
            "科": ("文昌", "仆役"),
            "忌": ("廉贞", "仆役"),
        }
        assert entry["sihua"]["权"]["self_hua"] is True, "天机落回命宫，应标自化"
        assert entry["sihua"]["禄"]["self_hua"] is False

    def test_case2_fuqi_gong_jia(self, chart):
        """夫妻（申，甲）：甲 = (廉贞, 破军, 武曲, 太阳)。

        - 禄 廉贞 → 卯 → 仆役
        - 权 破军 → 卯 → 仆役（禄权同落一宫，是真实盘面而非笔误）
        - 科 武曲 → 未 → 子女
        - 忌 太阳 → 申 → **夫妻（本宫，自化忌）**
        """
        entry = _palace(palace_sihua(chart), "夫妻")
        assert entry["heavenly_stem"] == "甲"
        assert _short(entry) == {
            "禄": ("廉贞", "仆役"),
            "权": ("破军", "仆役"),
            "科": ("武曲", "子女"),
            "忌": ("太阳", "夫妻"),
        }
        assert entry["sihua"]["忌"]["self_hua"] is True

    def test_case3_caibo_gong_ren(self, chart):
        """财帛（午，壬）：壬 = (天梁, 紫微, 左辅, 武曲)。

        - 禄 天梁 → 戌 → 命宫
        - 权 紫微 → 亥 → 父母
        - 科 左辅 → 未 → 子女
        - 忌 武曲 → 未 → 子女（科忌同落子宫）
        """
        entry = _palace(palace_sihua(chart), "财帛")
        assert entry["heavenly_stem"] == "壬"
        assert _short(entry) == {
            "禄": ("天梁", "命宫"),
            "权": ("紫微", "父母"),
            "科": ("左辅", "子女"),
            "忌": ("武曲", "子女"),
        }

    def test_case4_daxian_37_tianzhai_gong_ji(self, chart):
        """大限虚岁 37：盘面 decadal 区间 [35, 44] 落在丑宫田宅，宫干己。

        己 = (武曲, 贪狼, 天梁, 文曲)：
        - 禄 武曲 → 未 → 子女
        - 权 贪狼 → 未 → 子女
        - 科 天梁 → 戌 → 命宫
        - 忌 文曲 → 亥 → 父母
        """
        result = decadal_sihua(chart, limit=37)
        assert result["limit"]["range"] == [35, 44]
        assert result["palace"]["name"] == "田宅"
        assert result["palace"]["heavenly_stem"] == "己"
        assert {h: (v["star"], v["palace_name"]) for h, v in result["sihua"].items()} == {
            "禄": ("武曲", "子女"),
            "权": ("贪狼", "子女"),
            "科": ("天梁", "命宫"),
            "忌": ("文曲", "父母"),
        }


# ---------------------------------------------------------------- 默认关

class TestDefaultOff:
    def test_no_flying_key_by_default(self, chart):
        assert "flying" not in chart, "图层默认必须关；出现 flying 键就是口径污染"

    def test_ruleset_untouched_by_default(self, chart):
        assert not [k for k in chart["ruleset"] if k.startswith("flying_")]

    def test_false_toggle_is_same_as_absent(self):
        off = build_ziwei_chart(dict(PAYLOAD))
        explicit_off = build_ziwei_chart({**PAYLOAD, "options": {"flying_sihua": False}})
        assert _dump(off) == _dump(explicit_off), "显式 false 与不传必须逐字节相同"

    def test_truthy_non_bool_does_not_enable(self):
        """开关只认布尔真值：字符串 "false"/"0" 在 bool() 下也是真，读错方向就是混派。"""
        for bad in ("false", "0", 1, "true"):
            chart = build_ziwei_chart({**PAYLOAD, "options": {"flying_sihua": bad}})
            assert "flying" not in chart, f"options.flying_sihua={bad!r} 不该开启图层"

    def test_mutagen_scope_states_the_layer(self, chart):
        """口径键必须把"默认只有生年四化、飞化是可选图层"说出来。

        原来那句是"仅生年四化"：飞化落地后它就成了假话。
        """
        scope = chart["ruleset"]["mutagen_scope"]
        assert "生年四化" in scope and "可选图层" in scope and "默认关" in scope


# ---------------------------------------------------------------- 开启后

class TestLayerOn:
    def test_twelve_palaces_all_have_four_hua(self, chart_on):
        entry = chart_on["flying"]["palace_sihua"]
        assert len(entry["palaces"]) == 12
        assert {p["name"] for p in entry["palaces"]} == set(K.PALACE_NAMES)
        for p in entry["palaces"]:
            assert list(p["sihua"]) == list(HUA_ORDER), f"{p['name']} 四化不全"
            for hua, item in p["sihua"].items():
                assert item["star"], f"{p['name']}{hua} 没有星名"
                assert item["palace_name"] in K.PALACE_NAMES, \
                    f"{p['name']}{hua}{item['star']} 落宫不合法：{item['palace_name']}"
                assert isinstance(item["palace_index"], int) and 0 <= item["palace_index"] < 12

    def test_palace_stem_matches_chart(self, chart, chart_on):
        """飞化用的是宫干，宫干本身必须与主盘一致（不许自己起一套五虎遁）。"""
        by_name = {p["name"]: p for p in chart["palaces"]}
        for p in chart_on["flying"]["palace_sihua"]["palaces"]:
            assert p["heavenly_stem"] == by_name[p["name"]]["heavenly_stem"]
            assert p["branch"] == by_name[p["name"]]["branch"]

    def test_star_position_matches_chart(self, chart, chart_on):
        """每条四化的落宫，必须等于该星在主盘的真实所在宫。"""
        index = star_index(chart)
        for p in chart_on["flying"]["palace_sihua"]["palaces"]:
            for hua, item in p["sihua"].items():
                where = index[item["star"]]
                assert item["palace_name"] == where["palace_name"]
                assert item["branch"] == where["branch"]

    def test_self_hua_flag_is_geometric(self, chart_on):
        """自化＝所化之星落回起化的本宫；判定只允许依赖落宫位置。"""
        for p in chart_on["flying"]["palace_sihua"]["palaces"]:
            for item in p["sihua"].values():
                assert item["self_hua"] == (item["palace_index"] == p["palace_index"])

    def test_only_appends_top_level_key(self, chart, chart_on):
        assert set(chart_on) - set(chart) == {"flying"}

    def test_layer_adds_ruleset_keys_and_nothing_else(self, chart, chart_on):
        added = {k: v for k, v in chart_on["ruleset"].items() if k not in chart["ruleset"]}
        assert set(added) == set(RULESET)
        assert all(isinstance(v, str) and v.strip() for v in added.values())
        kept = {k: v for k, v in chart_on["ruleset"].items() if k in chart["ruleset"]}
        assert _dump(kept) == _dump(chart["ruleset"]), "图层不许改动任何既有口径键"

    def test_layer_does_not_touch_the_rest_of_the_payload(self, chart, chart_on):
        """把图层剥掉之后，开启的 payload 必须与默认盘逐字节相同。"""
        stripped = {k: v for k, v in chart_on.items() if k != "flying"}
        stripped["ruleset"] = {k: v for k, v in chart_on["ruleset"].items()
                               if k not in RULESET}
        assert _dump(stripped) == _dump(chart)


# ---------------------------------------------------------------- 生年四化不受影响

class TestBirthSihuaUnaffected:
    def test_sihua_bytes_identical(self, chart, chart_on):
        assert _dump(chart_on["sihua"]) == _dump(chart["sihua"])

    def test_star_mutagen_marks_identical(self, chart, chart_on):
        """宫里的 `mutagen` 标记（生年四化）也不许被飞化改写。"""
        def marks(c):
            return [(p["name"], s["name"], s["mutagen"])
                    for p in c["palaces"]
                    for s in p["major_stars"] + p["minor_stars"]]
        assert _dump(marks(chart_on)) == _dump(marks(chart))

    def test_birth_sihua_is_not_the_layer(self, chart_on):
        """生年四化与宫干飞化是两套读法：同一颗星在两层里的化可以不同。

        这条不是"必须不同"的断言，而是守住一件事——飞化没有把结果写回 `sihua`。
        """
        stem = chart_on["calendar"]["year_ganzhi"][0]
        expected = dict(zip(HUA_ORDER, K.SIHUA[stem]))
        assert chart_on["sihua"] == expected


# ---------------------------------------------------------------- 大限四化

class TestDecadal:
    def test_current_daxian_matches_chart_fields(self, chart, chart_on):
        """默认（不传 limit）取今日虚岁所属大限，宫干必须与盘面大限字段一致。"""
        result = chart_on["flying"]["decadal_sihua"]
        daxian = current_daxian(chart)
        assert daxian is not None, "当前虚岁应落在某个大限区间内"
        assert result["limit"]["range"] == daxian["range"]
        assert result["palace"]["name"] == daxian["palace_name"]
        assert result["palace"]["branch"] == daxian["branch"]
        assert result["palace"]["heavenly_stem"] == daxian["heavenly_stem"]
        # 盘面同一宫位的宫干（dayun.list 与 palaces 两处字段都必须对得上）
        by_range = {tuple(d["range"]): d for d in chart["dayun"]["list"]}
        assert by_range[tuple(daxian["range"])]["heavenly_stem"] == result["palace"]["heavenly_stem"]

    def test_nominal_age_limit_equals_current_when_same_age(self, chart):
        age = nominal_age_of(chart)
        by_age = decadal_sihua(chart, limit=age)
        by_current = decadal_sihua(chart)
        assert _dump(by_age["palace"]) == _dump(by_current["palace"])
        assert _dump(by_age["sihua"]) == _dump(by_current["sihua"])

    def test_range_limit_selects_that_decadal(self, chart):
        result = decadal_sihua(chart, limit=[5, 14])
        assert result["limit"]["mode"] == "range"
        assert result["palace"]["name"] == "命宫"
        assert result["palace"]["heavenly_stem"] == "丙"

    def test_unknown_range_warns_instead_of_raising(self, chart):
        """找不到区间是"本盘不排"，不是算不出来：返回 null + warning，不抛错。"""
        result = decadal_sihua(chart, limit=[1, 3])
        assert result["palace"] is None and result["sihua"] == {}
        assert result["warnings"], "落空必须带 warning，不能静默给空对象"

    def test_before_start_age_warns(self, chart):
        """起运前的虚岁属童限（engine.OUT_OF_SCOPE 已声明不排）。"""
        result = decadal_sihua(chart, limit=1)
        assert result["palace"] is None
        assert any("大限" in w for w in result["warnings"])

    def test_bad_limit_type_is_rejected(self, chart):
        with pytest.raises(TypeError):
            decadal_sihua(chart, limit="37")

    def test_decadal_sihua_table_uses_same_table(self, chart):
        """大限宫干 → 星名必须与 `constants.SIHUA` 逐条相同（不另立第二张表）。"""
        for lo, hi in ((5, 14), (15, 24), (25, 34), (35, 44)):
            result = decadal_sihua(chart, limit=[lo, hi])
            stem = result["palace"]["heavenly_stem"]
            got = [result["sihua"][h]["star"] for h in HUA_ORDER]
            assert got == list(K.SIHUA[stem])


# ---------------------------------------------------------------- 确定性

class TestDeterminism:
    def test_two_runs_identical(self):
        a = build_ziwei_chart({**PAYLOAD, "options": {"flying_sihua": True}})
        b = build_ziwei_chart({**PAYLOAD, "options": {"flying_sihua": True}})
        assert _dump(a["flying"]) == _dump(b["flying"])

    def test_pure_function_is_idempotent(self, chart):
        assert _dump(palace_sihua(chart)) == _dump(palace_sihua(chart))
        assert _dump(decadal_sihua(chart, limit=37)) == _dump(decadal_sihua(chart, limit=37))

    def test_does_not_mutate_input(self, chart):
        """图层不许就地写回盘面：同一个 chart 被两个上层复用时，写回会串味。"""
        before = _dump(chart)
        palace_sihua(chart)
        decadal_sihua(chart, limit=37)
        assert _dump(chart) == before


class TestMissingChart:
    """没盘就明确报错：返回十二宫全空的"结果"会被下游当成事实写进报告。"""

    @pytest.mark.parametrize("fn", (palace_sihua, decadal_sihua))
    def test_missing_chart_raises(self, fn):
        with pytest.raises(EngineUnavailableError):
            fn({})
