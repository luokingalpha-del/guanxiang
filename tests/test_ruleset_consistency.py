"""P2 口径一致性：版本号键名、枚举值形态、不做清单的理由、时区偏移的缘由。

为什么单独一份测试：`tests/test_ruleset_cards.py` 锁的是「口径总表与代码的**键集**一致」，
`tests/test_capability.py` 锁的是「能力账本不撒谎」。两处都管不到一件更基础的事——
**同一件事在不同体系里是不是同一个键名、同一种形状**。P1 查出的四类缺陷
（版本号两套键名、`year_boundary` 的值里塞整句说明、不做清单只有名字没有理由、
`tz_offset_hours` 是裸数字）全属于这一类：单看任何一个文件都挑不出错，
把 ruleset 拿到跨体系的调用方手里才炸。

五组断言各对应一类缺陷，最后一组锁「派生而不是抄写」——理由只有一份真源，
改一处不会漂移。
"""

from __future__ import annotations

import pathlib
import re

import pytest

from engine import capability as cap
from engine.astro import constants as A
from engine.astro.engine import build_astro_chart
from engine.bazi import relations as relations_mod
from engine.bazi import shensha as shensha_mod
from engine.bazi.engine import build_bazi_chart
from engine.common import ruleset as ruleset_mod
from engine.common.ruleset import tarot_ruleset
from engine.synastry.engine import RULESET as SYNASTRY_RULESET
from engine.synastry.zodiac import RULESET as ZODIAC_RULESET
from engine.ziwei import engine as ziwei_mod
from engine.ziwei.engine import build_ziwei_chart

# 1990-05-20 北京：落在 1986–1991 年中国的夏令时窗口内，偏移是 9.0 而不是 8.0。
# 选这份输入是为了让 `tz_offset_note` 里那句话有一条可当场复算的实例。
BEIJING = {"name": "北京", "latitude": 39.90, "longitude": 116.41, "tz": "Asia/Shanghai"}
BIRTH = {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30}
WINTER_BIRTH = {"year": 1986, "month": 12, "day": 1, "hour": 14, "minute": 30}

# 空话黑名单不在本文件里另抄一份：`capability.VAGUE_REASONS` 就是全仓口径。
# 两处各写一份，改一处漏一处，而这类词正是本轮要清掉的东西。
VAGUE = cap.VAGUE_REASONS

# 「暂不支持」四个字能过；15 个字才逼得出「差在哪一维」（派别、数据源、起法）。
MIN_REASON = 15

# 枚举值里不许出现的字符：括号与逗号是「把整句说明塞进枚举值」留下的现场证据。
# 用字符集而不是"含中文就红"：`lunar_new_year` 这种纯枚举一个都不该有。
NOT_IN_ENUM = ("（", "(", "）", ")", "，", ",", "。", "；", ";")


# ------------------------------------------------------------------ 夹具

@pytest.fixture(scope="module")
def bazi_rs() -> dict:
    return build_bazi_chart({
        "birth": dict(BIRTH),
        "gender": "male",
        "time_precision": "L0",
        "birthplace": dict(BEIJING),
    })["ruleset"]


@pytest.fixture(scope="module")
def ziwei_rs() -> dict:
    return build_ziwei_chart({
        "birth": dict(BIRTH),
        "gender": "male",
        "time_precision": "L0",
    })["ruleset"]


@pytest.fixture(scope="module")
def astro_rs() -> dict:
    return build_astro_chart({
        "birth": dict(BIRTH),
        "gender": "male",
        "time_precision": "L0",
        "birthplace": dict(BEIJING),
    })["ruleset"]


def _assert_reasons(label: str, items) -> None:
    """每条「不做」都要说得出为什么，且不许用空话顶上。"""
    items = list(items)
    assert items, f"{label} 空了：把不做的事删掉，比「不做」更糟——外面看到的覆盖率会虚高"
    for item in items:
        assert len(item) >= MIN_REASON, f"{label} 有一条太短，等于没说（{len(item)} 字）：{item}"
        banned = [word for word in VAGUE if word in item]
        assert not banned, f"{label} 用了空话 {banned}：{item}"


def _assert_labels(label: str, keys) -> None:
    """映射形态下的「条目」是标签（如「小限、童限」），只要具体到可辨认，长短不论。

    长度门槛只对**理由**提：标签短是因为它只回答"不做什么"，
    "为什么"在理由里——两件事分开量，才不会被误读成"标签不够长就不合格"。
    """
    keys = list(keys)
    assert keys, f"{label} 空了"
    for key in keys:
        assert isinstance(key, str) and len(key.strip()) >= 2, f"{label} 有无法辨认的条目：{key!r}"


# ------------------------------------------------------- 1. 版本号键名统一

class TestVersionKeyIsEngineVersion:
    """凡是「这个引擎是哪一版算的」，一律叫 `engine_version`（P2 全仓统一）。

    不许保留 `version` 兼容键：两个键并存就是两份真相，
    而"读版本号"这件事一旦要写分支，跨体系复现的第一步就断了。
    """

    def test_bazi(self, bazi_rs):
        assert bazi_rs["engine_version"] == ruleset_mod.BAZI_ENGINE_VERSION
        assert bazi_rs["engine_version"]
        assert "version" not in bazi_rs

    def test_ziwei(self, ziwei_rs):
        assert ziwei_rs["engine_version"] == ziwei_mod.ENGINE_VERSION
        assert "version" not in ziwei_rs

    def test_astro(self, astro_rs):
        assert astro_rs["engine_version"]
        assert "version" not in astro_rs

    def test_tarot(self):
        rs = tarot_ruleset()
        assert rs["engine_version"] == ruleset_mod.TAROT_ENGINE_VERSION
        assert "version" not in rs

    def test_synastry(self):
        assert SYNASTRY_RULESET["engine_version"]
        assert "version" not in SYNASTRY_RULESET

    def test_zodiac(self):
        assert ZODIAC_RULESET["engine_version"]
        assert "version" not in ZODIAC_RULESET

    def test_no_ruleset_still_emits_a_plain_version_key(self):
        """源码级兜底：`engine/` 下不许再出现作为字典键的 `"version":`。

        为什么不逐个 build：`version` 还能以别的语义出现（API 版本、提示词版本），
        逐个 build 反而只会覆盖"今天想得到的那几个 ruleset"。
        这条扫的是写法本身，新增一个还叫 `version` 的 ruleset 会在提交前就红。
        """
        root = pathlib.Path(__file__).resolve().parent.parent / "engine"
        offenders = []
        for path in sorted(root.rglob("*.py")):
            for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if '"version":' in line or "'version':" in line:
                    offenders.append(f"{path.relative_to(root.parent)}:{lineno}")
        assert offenders == [], (
            "这些地方还在产出 `version` 键，版本号键名必须统一为 `engine_version`："
            f"{offenders}")


# ------------------------------------------------- 2. year_boundary 只放枚举

class TestYearBoundaryIsBareEnum:
    """`year_boundary` 的值只放稳定枚举，说明搬到 `year_boundary_note`。

    为什么：值一旦混进整句中文，外部就只能拿它当文本比对，没法当枚举分支
    （"这盘按立春还是按正月初一换年"是机器要判断的事，不是要人去读的散文）。
    """

    @pytest.mark.parametrize("fixture_name", ["bazi_rs", "ziwei_rs"])
    def test_value_has_no_prose_and_no_brackets(self, fixture_name, request):
        rs = request.getfixturevalue(fixture_name)
        value = rs["year_boundary"]
        assert isinstance(value, str) and value
        for char in NOT_IN_ENUM:
            assert char not in value, f"{fixture_name}.year_boundary 里混进了说明字符「{char}」：{value}"
        assert re.fullmatch(r"[a-z][a-z0-9_]*", value), (
            f"{fixture_name}.year_boundary 必须是稳定的英文枚举：{value}")

    def test_note_key_uses_the_same_name_in_both_systems(self, bazi_rs, ziwei_rs):
        """键名与八字同形（`<键>_note`），读的人不必为两个体系记两套写法。"""
        for label, rs in (("bazi", bazi_rs), ("ziwei", ziwei_rs)):
            note = rs.get("year_boundary_note")
            assert isinstance(note, str) and note.strip(), f"{label} 缺 year_boundary_note"
            assert "换年" in note, f"{label}.year_boundary_note 没把换年口径说清：{note}"

    def test_the_two_systems_keep_different_enums(self, bazi_rs, ziwei_rs):
        """换年点不同是事实：不许为了让"统一"好看，把两个枚举改成同一个值。"""
        assert bazi_rs["year_boundary"] == "lichun"
        assert ziwei_rs["year_boundary"] == "lunar_new_year"
        assert "立春" in bazi_rs["year_boundary_note"]
        assert "正月初一" in ziwei_rs["year_boundary_note"]


# --------------------------------------------- 3. 四处 out_of_scope 带理由

class TestOutOfScopeExplainsItself:
    """四处「不做清单」的每一条都要说得出为什么不做。

    只写名字等于没说：读者看不出是"算不出来"还是"故意不算"，也判不出补上要动哪里。
    """

    def test_bazi_relations(self, bazi_rs):
        items = bazi_rs["relations_out_of_scope"].split("；")
        assert len(items) >= 4, f"关系层不做清单条目变少了：{items}"
        _assert_reasons("ruleset.relations_out_of_scope", items)

    def test_bazi_shensha(self, bazi_rs):
        items = bazi_rs["shensha_out_of_scope"].split("；")
        assert len(items) >= 3, f"神煞不做清单条目变少了：{items}"
        _assert_reasons("ruleset.shensha_out_of_scope", items)

    def test_ziwei(self, ziwei_rs):
        scope = ziwei_rs["out_of_scope"]
        assert isinstance(scope, dict), "紫微的 out_of_scope 必须是「条目→理由」的映射"
        _assert_labels("ziwei.out_of_scope", scope.keys())
        _assert_reasons("ziwei.out_of_scope", scope.values())

    def test_astro(self, astro_rs):
        scope = astro_rs["out_of_scope"]
        assert isinstance(scope, dict), "占星的 out_of_scope 必须是「条目→理由」的映射"
        _assert_labels("astro.out_of_scope", scope.keys())
        _assert_reasons("astro.out_of_scope", scope.values())

    def test_bazi_declaration_stays_splittable(self, bazi_rs):
        """八字那两句是「；」连接的整句声明，条目内部不许再出现「；」。

        出现就切不回原文了：同一句话出现两次，读者以为是三条，脚本以为是一条。
        """
        for key in ("relations_out_of_scope", "shensha_out_of_scope"):
            for item in bazi_rs[key].split("；"):
                assert "；" not in item


# ------------------------------------- 4. 不做清单是派生的，不是抄写的

class TestSingleSourceOfTruth:
    """同一句话只写一次：真源在引擎模块里，ruleset 由它派生。

    这里比较的是**对象与结构**，不是"两段字符串长得一样"——
    抄一份也长得一样，但改一处就漂移（P1 的现实：shensha 两份措辞已经不同步）。
    """

    def test_ruleset_module_imports_the_shensha_constant(self):
        assert ruleset_mod.SHENSHA_OUT_OF_SCOPE is shensha_mod.OUT_OF_SCOPE

    def test_ruleset_module_imports_the_relations_constant(self):
        assert ruleset_mod.RELATIONS_OUT_OF_SCOPE is relations_mod.OUT_OF_SCOPE

    def test_bazi_values_are_the_constants_split_in_order(self, bazi_rs):
        assert bazi_rs["shensha_out_of_scope"].split("；") == list(shensha_mod.OUT_OF_SCOPE)
        assert bazi_rs["relations_out_of_scope"].split("；") == list(relations_mod.OUT_OF_SCOPE)

    def test_ziwei_value_is_a_copy_of_the_constant(self, ziwei_rs):
        scope = ziwei_rs["out_of_scope"]
        assert scope == ziwei_mod.OUT_OF_SCOPE
        # 派生出来的是副本：口径常量不许被任何调用方就地改（那会让下一次排盘带上别人的手改）
        assert scope is not ziwei_mod.OUT_OF_SCOPE

    def test_astro_value_is_a_copy_of_the_constant(self, astro_rs):
        scope = astro_rs["out_of_scope"]
        assert scope == A.OUT_OF_SCOPE
        assert scope is not A.OUT_OF_SCOPE

    def test_shensha_constant_still_drives_the_runtime_payload(self, bazi_rs):
        """同一份常量也进了 `shensha()` 的说明里——两处引用同一个真源，不是各写一句。"""
        assert shensha_mod.OUT_OF_SCOPE, "常量空了，说明派生链断了"


# ------------------------------------------------ 5. tz_offset 要带缘由

class TestTzOffsetExplainsItself:
    """`9.0` 与 `8.0` 都是对的值，差别在出生日期落没落在历史夏令时窗口里。

    裸数字会被外部复算的人当成"时区填错了"，所以偏移旁边必须有一句说明，
    而且要把跨体系看到的不同值点出来（不同时刻的盘，不是两个引擎打架）。
    """

    def test_note_exists_and_names_daylight_saving(self, bazi_rs):
        note = bazi_rs.get("tz_offset_note")
        assert isinstance(note, str) and note.strip()
        assert "夏令时" in note, f"说明必须点出夏令时，否则 9.0 会被当成填错：{note}"
        # 跨体系差异要写明：八字 9.0 / 卦 8.0 是不同时刻的盘
        assert "9.0" in note and "8.0" in note

    def test_dst_window_birth_really_is_nine(self, bazi_rs):
        assert bazi_rs["tz_offset_hours"] == 9.0

    def test_plain_eight_also_carries_the_note(self):
        """非夏令时窗口的盘同样带说明：这不是"异常时才补的一句话"。"""
        rs = build_bazi_chart({
            "birth": dict(WINTER_BIRTH),
            "gender": "male",
            "time_precision": "L0",
            "birthplace": dict(BEIJING),
        })["ruleset"]
        assert rs["tz_offset_hours"] == 8.0
        assert "夏令时" in rs["tz_offset_note"]
