"""能力矩阵：我们到底会什么、各自的证据与状态。

为什么要有这个文件（docs/56 §2）：

"包罗万象"是目前最危险的一句产品话。它和项目自己定过的反模式正面对撞——
"全领域覆盖导致重点消失"。命理技法几十种，用户一辈子用不到一半，而**每多一格，
就多一份口径责任、一个 oracle、一批边界样本、一次前端说明**。

所以这个文件不给"我们什么都会"的背书，它给的是**公开的账本**：每一格写明状态、
口径出处、证据来源、以及"为什么不做"。它同时是前端「能力地图」的数据源，
和报告页脚"本次用到哪几格"的依据。

四条铁律（`problems()` 会逐条算，`tests/test_capability.py` 钉住）：

1. `implemented` 必须有口径出处 + 至少一个证据（oracle 或测试）；
2. `out_of_scope` 必须写清为什么不做，**不许用「暂不支持」「后续支持」「TODO」当理由**；
3. `computable`（规则确定但没有可对核的真值）必须写明缺什么、才可能升级；
4. 一个格子说 `implemented` 而测试文件不存在 → 视为谎报，直接报错。

状态含义（与 docs/56 §2 一致）：

- `implemented`：有口径卡 + 有 oracle 或真值案例 + 有回归测试。可以作主证。
- `computable`：规则确定，但**没有可对核的来源**（命理大多没有外部真值），
  只走「通行说法」档，不作主证，报告里要带"未核校"。
- `out_of_scope`：明确不做，且说清理由。
- `deprecated`：做过但口径有问题，已下线；保留在账本里以便追溯。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

IMPLEMENTED = "implemented"
COMPUTABLE = "computable"
OUT_OF_SCOPE = "out_of_scope"
DEPRECATED = "deprecated"
STATES = (IMPLEMENTED, COMPUTABLE, OUT_OF_SCOPE, DEPRECATED)

# 空话禁入：这些理由等于没写（"暂不支持"是最常见的自我欺骗）
VAGUE_REASONS = ("暂不支持", "后续支持", "TODO", "以后再说", "待定", "看情况")

REPO_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Capability:
    """一格能力。缺什么就留空——留空会被 `problems()` 抓，不补默认值。"""

    id: str                      # `体系.技法`，如 bazi.tiaohou
    system: str                  # bazi / ziwei / astro / tarot / gua / synastry / knowledge / cross
    name: str
    state: str
    spec: str = ""               # 口径出处：ruleset 键名、常量名或 docs 段落
    oracle: tuple[str, ...] = ()  # 外部真值/第二来源
    tests: tuple[str, ...] = ()   # 回归测试文件（相对仓库根）
    reason: str = ""             # out_of_scope / computable / deprecated 必填
    note: str = ""               # 已知缺口、派别、边界，写给行家看
    surfaces: tuple[str, ...] = ("chart", "report")

    def to_dict(self) -> dict:
        return {"id": self.id, "system": self.system, "name": self.name,
                "state": self.state, "spec": self.spec,
                "oracle": list(self.oracle), "tests": list(self.tests),
                "reason": self.reason, "note": self.note,
                "surfaces": list(self.surfaces)}


# ─────────────────────────── 八字（子平法） ───────────────────────────
# 口径：立春换年、节气换月、真太阳时自动开、夜子时取当日（见 bazi.ruleset）
BAZI = (
    Capability("bazi.pillars", "bazi", "四柱 · 节气 · 真太阳时", IMPLEMENTED,
               spec="ruleset.year_boundary / month_boundary / late_zi_rule / true_solar_time",
               oracle=("日柱儒略日 60 甲子独立复算（engine/bazi self_check）",
                       "lunar_python（MIT）农历/节气/干支"),
               tests=("tests/test_bazi_baseline.py", "tests/test_bazi_boundary.py",
                      "tests/test_true_solar_time.py", "tests/test_calendar.py"),
               note="立春与正月初一之间会与紫微的换年口径分歧，这是设计而非 bug"),
    Capability("bazi.ten_gods", "bazi", "十神 · 藏干 · 纳音", IMPLEMENTED,
               spec="ruleset.calendar_lib",
               oracle=("lunar_python（MIT）",),
               tests=("tests/test_bazi_golden.py", "tests/test_bazi_baseline.py"),
               note="十神/藏干由库给，我们没有自己的《渊海子平》校勘"),
    Capability("bazi.dayun", "bazi", "大运（起运/顺逆/8 步）", IMPLEMENTED,
               spec="ruleset.year_boundary（阳男阴女顺行）",
               oracle=("lunar_python 大运 + test_bazi_golden 快照",),
               tests=("tests/test_dayun_list_index.py", "tests/test_bazi_golden.py")),
    Capability("bazi.liunian", "bazi", "流年（干支与十神）", IMPLEMENTED,
               spec="ruleset.year_boundary",
               oracle=("test_bazi_golden.liunian_2026 快照",),
               tests=("tests/test_liunian_wiring.py", "tests/test_bazi_golden.py")),
    Capability("bazi.shensha", "bazi", "神煞 19 颗（口诀档）", IMPLEMENTED,
               spec="ruleset.shensha_source / shensha_note / shensha_out_of_scope",
               oracle=("通行口诀（表由口诀推出，可复现）",),
               tests=("tests/test_anchor_value_in_text.py", "tests/test_bazi_boundary.py"),
               note="阴干羊刃各派取法不一，本盘只对阳干出羊刃；吉凶判词不做"),
    Capability("bazi.relations", "bazi", "刑冲合会（核心集）", IMPLEMENTED,
               spec="ruleset.relations_source / relations_out_of_scope",
               oracle=("四柱 4 选 2 穷举，无近似",),
               tests=("tests/test_bazi_relations.py",),
               note="天干五合/相冲、地支六合/三合/三会/六冲/六害/相刑；半合与合化不在范围内"),
    Capability("bazi.strength", "bazi", "日主强弱（扶抑法 v1）", COMPUTABLE,
               spec="engine/bazi/strength.py 顶部（自带 disputed=True）",
               tests=("tests/test_bazi_golden.py", "tests/test_bazi_boundary.py"),
               reason="简化扶抑法 v1，命理无外部真值；权重系数（藏干 1/0.5/0.25、月支 ×1.5）"
                      "是我们选定的口径，不是唯一解",
               note="升级路径：与《渊海子平》原文互校 + 至少两种不同流派算法的分歧登记"),
    Capability("bazi.yongshen", "bazi", "喜用神", COMPUTABLE,
               spec="engine/bazi/strength.py",
               tests=("tests/test_bazi_golden.py",),
               reason="由扶抑法推出，同为 disputed；调候用神缺席时它只能算一半",
               note="调候补上之后，喜用要重做一次排序（见 bazi.tiaohou）"),
    Capability("bazi.pattern", "bazi", "格局（伤官格等候选）", COMPUTABLE,
               spec="engine/bazi/strength.py",
               tests=("tests/test_bazi_golden.py",),
               reason="只出候选名，不做正格/外格的成格与破格判定",
               note="行家会追问「成格没有」「破格在哪」——这是 bazi.geju 的事"),
    Capability("bazi.tiaohou", "bazi", "调候用神", OUT_OF_SCOPE,
               reason="需要《穷通宝鉴》原文逐条校勘后才能上表；本轮无影印本，"
                      "不想用通行说法的转述冒充考据",
               note="P1 首项：有资料后按「月令 × 日干」建表，一格一条口径卡",
               surfaces=("report",)),
    Capability("bazi.geju", "bazi", "格局成破（正格/外格）", OUT_OF_SCOPE,
               reason="需要《子平真诠》口径原文；且成破判定依赖月令透干等我这轮无法核实的前提",
               note="P1 第二项", surfaces=("report",)),
    Capability("bazi.relations_extended", "bazi", "半合 · 拱合 · 暗合 · 合化成立", OUT_OF_SCOPE,
               reason="规则本身可写，但「合化化不化」各派分歧大，没有权威判据；"
                      "半合与拱合在现行报告里也不影响结论",
               note="纯规则项，成本最低；P1 可以先做半合，合化需分歧登记后再上"),
    Capability("bazi.liuyue", "bazi", "流月 · 小运 · 流日", OUT_OF_SCOPE,
               reason="没有排到这一层的需求；加了会诱导「预测具体某月」，与不预测未来的边界冲突"),
    Capability("bazi.shensha_verdict", "bazi", "神煞吉凶判词", OUT_OF_SCOPE,
               reason="吉凶判词是宿命断言，与本产品「只写倾向与代价」的红线直接冲突",
               note="这不是缺，是拒绝"),
)


# ─────────────────────────── 紫微斗数（三合派） ───────────────────────────
ZIWEI = (
    Capability("ziwei.palaces", "ziwei", "命身宫 · 五行局 · 十二宫", IMPLEMENTED,
               spec="ruleset.five_elements_basis / palace_sequence / month_basis / leap_month_rule",
               oracle=("iztro 2.6.5 金样本（MIT，仅测试期 oracle）",),
               tests=("tests/test_ziwei_alignment.py", "tests/test_ziwei_rules.py"),
               note="换年用农历正月初一（与八字的立春口径不同，ruleset 已声明）"),
    Capability("ziwei.stars", "ziwei", "十四主星 + 14 辅星安星", IMPLEMENTED,
               spec="ruleset.adjective_stars_source / alignment_target",
               oracle=("iztro 2.6.5 金样本",),
               tests=("tests/test_ziwei_alignment.py", "tests/test_ziwei_rules.py")),
    Capability("ziwei.sihua_birth", "ziwei", "生年四化", IMPLEMENTED,
               spec="ruleset.mutagen_scope",
               oracle=("iztro 金样本",),
               tests=("tests/test_ziwei_alignment.py",),
               note="只做生年四化；宫干飞化见 ziwei.sihua_palace_stem"),
    Capability("ziwei.dayun", "ziwei", "大限", IMPLEMENTED,
               spec="ruleset.decadal_rule",
               oracle=("iztro 金样本",),
               tests=("tests/test_ziwei_alignment.py", "tests/test_ziwei_flow.py")),
    Capability("ziwei.liunian", "ziwei", "流年（含流曜）", IMPLEMENTED,
               spec="ruleset.decadal_rule + engine/ziwei/liunian.py",
               oracle=("iztro 流年金样本",),
               tests=("tests/test_ziwei_liunian.py", "tests/test_ziwei_flow.py")),
    Capability("ziwei.minor_stars", "ziwei", "38 杂曜 + 长生/博士/将前/岁前十二神", IMPLEMENTED,
               spec="ruleset.adjective_stars_scope / changsheng_12_rule / boshi_12_rule /"
                    " jiangqian_12_rule / suiqian_12_rule / year12_source",
               oracle=("BaziQA 116 例 × 12 宫 = 1392/1392；岁前十二神 288 宫全对",
                       "_tools/crosscheck_baziqa_ziwei.py、_tools/crosscheck_shishen12.py"),
               tests=("tests/test_ziwei_extras.py", "tests/test_ziwei_year12.py",
                      "tests/test_ziwei_surrounded.py"),
               note="中州派独有的龙德/截空/劫杀/大耗不排（走 iztro default 口径）"),
    Capability("ziwei.brightness", "ziwei", "星曜亮度（七档）", IMPLEMENTED,
               spec="ruleset.brightness_scale / brightness_source / brightness_note",
               oracle=("iztro 2.6.5 lib/data/stars.js",),
               tests=("tests/test_ziwei_brightness.py",),
               note="亮度取值随流派而异，本盘只代表与 iztro 一致；8 颗辅星与擎羊陀罗部分宫位无值，不评"),
    Capability("ziwei.sihua_palace_stem", "ziwei", "宫干飞星四化", OUT_OF_SCOPE,
               reason="飞星派与三合派混排会让同一张盘出现两套口径，必须先做图层隔离与"
                      "ruleset 派别字段，这轮没做",
               note="P1 第三项：以图层形式加，默认关，开启时 ruleset 多一段「派别：飞星」"),
    Capability("ziwei.dayun_sihua", "ziwei", "大限四化", OUT_OF_SCOPE,
               reason="依赖宫干飞化（ziwei.sihua_palace_stem）先落地",
               note="P1 之后"),
    Capability("ziwei.liu_periods", "ziwei", "流月 · 流日 · 流时", OUT_OF_SCOPE,
               reason="与八字流月同理：排到日时会诱导「预测某一天」，越过不预测未来的边界"),
)


# ─────────────────────────── 西方占星 ───────────────────────────
ASTRO = (
    Capability("astro.planets", "astro", "落座 · 落宫（Placidus/整宫/等宫）", IMPLEMENTED,
               spec="ruleset.zodiac / house_system / house_system_fallback / time_basis",
               oracle=("swisseph（moshier 星历）",),
               tests=("tests/test_astro_engine.py",),
               note="回归黄道，无 ayanamsa；极圈内 Placidus 无解时退回整宫制并写进 ruleset"),
    Capability("astro.aspects", "astro", "主要五相位（0/60/90/120/180）", IMPLEMENTED,
               spec="ruleset.aspects / orbs",
               oracle=("swisseph 角度差 + 自定容许度",),
               tests=("tests/test_astro_engine.py", "tests/test_astro_retrograde_anchor.py"),
               note="容许度是本工具选定值，不是唯一标准"),
    Capability("astro.nodes", "astro", "真交点（True Node）", IMPLEMENTED,
               spec="ruleset.nodes",
               oracle=("swisseph",),
               tests=("tests/test_astro_engine.py",)),
    Capability("astro.transits", "astro", "行运（transit）", OUT_OF_SCOPE,
               reason="行运需要「现在时刻」的第二张盘与相位时间轴，产品形态（选择+推荐）"
                      "还没有承接它的界面；硬塞进本命卡会变成越界预测",
               note="P1 第四项：最小集=外行星过宫/相位，只给「今年」这一层",
               surfaces=("report",)),
    Capability("astro.progressions", "astro", "次限 · 三限 · 太阳弧", OUT_OF_SCOPE,
               reason="推运盘各派起算方式不同（尤其是太阳弧的 naibod 与 daily）且没有统一真值",
               note="等行运落地、且有明确的读者需求后再评估"),
    Capability("astro.aspects_minor", "astro", "次要相位（30/45/135/150）", OUT_OF_SCOPE,
               reason="次要相位会显著增加相位数量，而我们的卡片上限是 5 张，"
                      "增加噪声会挤掉主相位",
               note="可作为「专业档」开关，不是默认口径"),
    Capability("astro.asteroids", "astro", "凯龙星与小行星", OUT_OF_SCOPE,
               reason="swisseph 能给位置，但小行星的解读体系分歧大、且中文语料质量不可控",
               note="constants.OUT_OF_SCOPE 已声明"),
    Capability("astro.classical", "astro", "尊贵 · 阿拉伯点 · 宫主星飞星", OUT_OF_SCOPE,
               reason="古典占星技法需要完整的尊贵表与界/面体系，且与「不预测」的产品定位冲突更强"),
    Capability("astro.sidereal", "astro", "恒星黄道 · 印度占星", OUT_OF_SCOPE,
               reason="需要 ayanamsa 选择（Lahiri/Raman/KP 各不同），选哪个都没有更强理由"),
)


# ─────────────────────────── 塔罗 ───────────────────────────
TAROT = (
    Capability("tarot.meanings", "tarot", "78 张牌义（正/逆位关键词）", IMPLEMENTED,
               spec="engine/tarot/meanings.py 顶部三条自约束",
               oracle=("（无外部真值：关键词为自写中性白话，不抄任何版权译文）",),
               tests=("tests/test_tarot_meanings.py", "tests/test_tarot_doctrine.py"),
               note="牌义属「本工具推演」档，不是韦特手册译文；提示词已限定只能用这张表"),
    Capability("tarot.spreads", "tarot", "6 个牌阵 + 位置语义", IMPLEMENTED,
               spec="engine/tarot/spreads.py POSITIONS",
               oracle=("牌阵结构可数（single/three/diamond/moon/horseshoe/celtic）",),
               tests=("tests/test_tarot_positions.py", "tests/test_tarot_numbering.py")),
    Capability("tarot.questions", "tarot", "问题卡（把问题收窄成可回答的形态）", IMPLEMENTED,
               spec="engine/tarot/questions.py",
               oracle=("问句模板可枚举",),
               tests=("tests/test_tarot_questions.py",)),
    Capability("tarot.decks", "tarot", "马赛 / 透特牌系", OUT_OF_SCOPE,
               reason="两套体系的牌义与牌序都不同，混用会让同一张牌出现两种解释",
               note="若要支持，必须整副牌系独立一套 meanings，不能共用"),
)


# ─────────────────────────── 梅花易数 ───────────────────────────
GUA = (
    Capability("gua.meihua", "gua", "梅花易数起卦（时间/数字/摇卦）", IMPLEMENTED,
               spec="engine/gua/meihua.py（上卦年月日、下卦加时、动爻取六余）",
               oracle=("手算案例（tests/test_gua.py 里的固定盘）",),
               tests=("tests/test_gua.py",),
               note="摇卦是六爻的取数方式，记录里已把 method_source 与 reading 分开声明"),
    Capability("gua.body_use", "gua", "体用生克 · 互卦 · 变卦", IMPLEMENTED,
               spec="engine/gua/meihua.py body_use / relation_between",
               oracle=("手算案例",),
               tests=("tests/test_gua.py",),
               note="只出「体用关系」与倾向，不出吉凶断语"),
    Capability("gua.texts", "gua", "64 卦卦辞 + 爻辞原文", IMPLEMENTED,
               spec="engine/gua/data/yijing.json + engine/gua/texts.py",
               oracle=("维基文库公版文本（单一来源）",),
               tests=("tests/test_gua.py::TestTexts",),
               note="**单一来源、无第二版本互校**；讼/剥/坎三卦断句存疑，已进 uncertain"),
    Capability("gua.liuyao", "gua", "六爻纳甲（六亲/世应/六神）", OUT_OF_SCOPE,
               reason="纳甲要安世应、定六亲、排六神，是一整套独立体系；与梅花共用「卦」"
                      "会让同一个卦名出现两套读法",
               note="P2 候选：独立入口，不复用梅花的卡契约"),
    Capability("gua.qimen", "gua", "奇门遁甲", OUT_OF_SCOPE,
               reason="奇门是另一套排盘（九宫/八门/九星/八神），与本产品现有四个体系"
                      "没有共用引擎，成本远超一轮迭代"),
)


# ─────────────────────────── 合盘 / 知识库 ───────────────────────────
CROSS = (
    Capability("synastry.contacts", "synastry", "合盘（落宫/相位/元素）", IMPLEMENTED,
               spec="engine/synastry/engine.py",
               oracle=("两人盘各自可复现，交集可穷举",),
               tests=("tests/test_synastry.py", "tests/test_synastry_api.py")),
    Capability("synastry.composite", "synastry", "组合盘 / 时空中点盘", OUT_OF_SCOPE,
               reason="组合盘的中点算法有几套变体（Davison 与 composite 不是一回事），"
                      "在合盘本身的读者需求还没验证前不铺开",
               note="先看 synastry.contacts 的使用数据"),
    Capability("synastry.bazi_hepan", "synastry", "八字合婚 / 紫微合参", OUT_OF_SCOPE,
               reason="跨体系合参没有可对核的判据，且容易滑向「合不合」的宿命断言",
               note="若要做，只能出「两个人各自的结构差异」，不出匹配度分数"),
    Capability("knowledge.rules", "knowledge", "知识条目（条件可求值）", COMPUTABLE,
               spec="engine/knowledge/schema.py 四条进表要求",
               tests=("tests/test_knowledge.py",),
               reason="49 条全部 verified=False：**一条原文都没核过**（docs/22）",
               note="状态机 draft→cited→corroborated→verified 见 docs/56 §3，升级需要原文互校"),
    Capability("cross.fusion", "cross", "跨体系融合（三盘互证）", IMPLEMENTED,
               spec="engine/fusion/contracts.py",
               oracle=("同一天同一时刻三张盘可各自复现",),
               tests=("tests/test_fusion.py",),
               note="融合只做「同一件事在不同体系里的说法是否同向」，不出加总分数"),
)


CAPABILITIES: tuple[Capability, ...] = (BAZI + ZIWEI + ASTRO + TAROT + GUA + CROSS)


# ─────────────────────────── 查询与自检 ───────────────────────────
def by_system() -> dict[str, tuple[Capability, ...]]:
    """按体系分组。前端「能力地图」按这个顺序渲染。"""
    order: dict[str, list[Capability]] = {}
    for item in CAPABILITIES:
        order.setdefault(item.system, []).append(item)
    return {system: tuple(items) for system, items in order.items()}


def counts() -> dict[str, dict[str, int]]:
    """每个体系 × 状态 的格数。用于页面上那句「已实现 N 格 / 不做 M 格」。"""
    table: dict[str, dict[str, int]] = {}
    for item in CAPABILITIES:
        row = table.setdefault(item.system, {state: 0 for state in STATES})
        row[item.state] = row.get(item.state, 0) + 1
    return table


def implemented_ids(system: str | None = None) -> tuple[str, ...]:
    """某一体系（或全部）里已实现的技法 ID，报告页脚「本次用到哪几格」用它。"""
    return tuple(item.id for item in CAPABILITIES
                 if item.state == IMPLEMENTED and (system is None or item.system == system))


def find(capability_id: str) -> Capability | None:
    for item in CAPABILITIES:
        if item.id == capability_id:
            return item
    return None


def problems(root: Path | None = None) -> list[str]:
    """账本自检：返回违规清单，空列表=合法。测试与发布前检查共用。"""
    base = root or REPO_ROOT
    issues: list[str] = []
    seen: set[str] = set()
    for item in CAPABILITIES:
        prefix = item.id.split(".")[0]
        if prefix != item.system:
            issues.append(f"{item.id}: ID 前缀与 system（{item.system}）不一致")
        if item.id in seen:
            issues.append(f"{item.id}: ID 重复")
        seen.add(item.id)
        if item.state not in STATES:
            issues.append(f"{item.id}: 未知状态 {item.state}")
            continue
        if item.state == IMPLEMENTED:
            if not item.spec.strip():
                issues.append(f"{item.id}: implemented 但没有口径出处（spec）")
            if not item.oracle and not item.tests:
                issues.append(f"{item.id}: implemented 但既没有 oracle 也没有测试")
        else:
            if not item.reason.strip():
                issues.append(f"{item.id}: {item.state} 必须写 reason")
            elif any(word in item.reason for word in VAGUE_REASONS):
                issues.append(f"{item.id}: reason 是空话「{item.reason}」——写清到底缺什么")
        for path in item.tests:
            # 允许写 `tests/test_gua.py::TestTexts` 这种节点选择器：
            # 只对核对"文件存在"，选择器留给人和 pytest 用。
            file_part = path.split("::", 1)[0]
            if not (base / file_part).exists():
                issues.append(f"{item.id}: 测试文件不存在 {file_part}（谎报）")
    return issues


def summary() -> str:
    """一行摘要，给日志和报告页脚用。"""
    table = counts()
    parts = []
    for system, row in table.items():
        done = row.get(IMPLEMENTED, 0)
        total = sum(row.values())
        parts.append(f"{system} {done}/{total}")
    return "能力矩阵：" + " · ".join(parts)


if __name__ == "__main__":
    print(summary())
    for system, items in by_system().items():
        print(f"\n== {system}")
        for item in items:
            mark = {"implemented": "✅", "computable": "≈", "out_of_scope": "—",
                    "deprecated": "✗"}[item.state]
            print(f" {mark} {item.id:<30} {item.name}")
    issues = problems()
    print("\n自检：", "通过" if not issues else f"{len(issues)} 条问题")
    for issue in issues:
        print("  -", issue)
