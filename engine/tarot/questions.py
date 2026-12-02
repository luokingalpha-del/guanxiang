"""塔罗问题卡：把"先写一个问题"变成"挑一个问题"。

产品立场是**选择 + 推荐，不做问答**。可塔罗这个品类的天然入口是"我有一件事想问"，
如果只给一个空白输入框，入口就等于问答——用户站在那儿不知道写什么，
写得太抽象（"我最近怎么样"）又会让解读失焦。

所以给一组**具体到能读**的问题卡：点一张就走，也可以补一句。

## 为什么放在引擎里而不是前端

三件事必须由程序定，不能让前端或模型各说一套：

1. **牌阵跟着问题走**。「更深一层」到底抽几张，取决于这张卡问的是什么：
   要不要辞职是利弊权衡（马蹄七张），纠缠不清是多因素（凯尔特十张），
   时间线是趋势（三张）。让模型或前端决定，就会出现同一张卡两次抽到不同牌阵。
2. **问题措辞是解读的输入**。改写问题等于改写结果，所以文本必须是一份受控的词表，
   可被测试核对，而不是散落在 TSX 里的字面量。
3. **前后端只能有一份**。前端通过 `GET /api/tarot/questions` 取，
   不在 TSX 里复制一份（复制就会慢慢走形，像此前的编号那样）。

## 档位与牌阵的映射（唯一规则）

| `tier`（前端三档） | 牌阵 |
|---|---|
| `quick` 单张 · 直给 | `single` |
| `standard` 三张 · 过去现在未来 | `three` |
| `deep` 更深一层 | 按这张卡自己的 `deep_spread` |

`deep_spread` 只允许是四个"重牌阵"之一（diamond/moon/horseshoe/celtic）：
`single`/`three` 是档位本身，不该再作为"更深一层"的答案。
"""

from __future__ import annotations

from dataclasses import dataclass

from engine.tarot.vendor import tarot_draw as draw

# 「更深一层」允许落到哪些牌阵：档位本身就是 single/three，不能再选它们
DEEP_SPREADS = ("diamond", "moon", "horseshoe", "celtic")

# tier → 牌阵（deep 走卡片自带）
TIER_SPREAD = {"quick": "single", "standard": "three"}

# 与 `engine/orchestrator/oneshot.py::FOCUS_LABEL` 同一套 key（前端的
# `FOCUS_OPTIONS` 是这份表的镜像）。`academic` 是**学业**（升学/考试/求学/
# 专业选择），`study` 是**成长**（学习成长，偏个人成长）——两个方向，别合并。
FOCUS_LABEL = {"overall": "整体", "career": "事业", "love": "感情",
               "money": "财运", "academic": "学业", "study": "成长"}


@dataclass(frozen=True)
class QuestionCard:
    id: str
    text: str
    focus: str
    deep_spread: str
    hint: str = ""     # 一句话说明这张卡在读什么，帮用户判断该点哪张


CARDS: tuple[QuestionCard, ...] = (
    # ── 事业 ──────────────────────────────────────────────
    QuestionCard("career_switch", "现在这份工作该不该换", "career", "horseshoe",
                 "七位看过去到结果，含外部条件"),
    QuestionCard("career_offer", "摆在面前这个机会值不值得接", "career", "horseshoe",
                 "同类，但重点在「值不值得」而非「要不要」"),
    QuestionCard("career_stuck", "卡在瓶颈里，先动哪一步", "career", "diamond",
                 "五位拆开核心/根源/阻力/潜力/建议"),

    # ── 感情 ──────────────────────────────────────────────
    QuestionCard("love_continue", "这段关系要不要继续", "love", "horseshoe",
                 "权衡型：把近期与外部影响都摊开"),
    QuestionCard("love_other", "对方到底怎么想", "love", "diamond",
                 "五位拆开对方态度背后的核心与阻力"),
    QuestionCard("love_tangle", "反复争吵的症结在哪", "love", "celtic",
                 "十位，适合多因素纠缠的关系"),

    # ── 财运 ──────────────────────────────────────────────
    QuestionCard("money_invest", "这笔钱该不该投出去", "money", "horseshoe",
                 "把钱与风险一起看，注意这仍不是投资建议"),
    QuestionCard("money_leak", "钱总留不住，问题出在哪", "money", "diamond",
                 "五位定位根源与阻力，不预测收益"),
    QuestionCard("money_direction", "接下来该往哪个方向使劲", "money", "moon",
                 "四阶段：起意、推动、显形、收束"),

    # ── 学业 ──────────────────────────────────────────────
    # 塔罗**参与**学业方向，不是"跳过"。理由：入口的「看哪个方向」是所有入口
    # 共用的一份 `FOCUS_OPTIONS`，而 `TarotEntry` 按 `focus` 过滤问题卡
    # （web/components/Entries.tsx:451）。少给一个方向，用户点「学业」会得到
    # 空白卡片区——界面会一直停在"正在取问题卡…"，而且**不报错**。
    # 所以"每个 focus 3 张"的断言不删、按新方向补齐（见 `_assert_consistent`）。
    #
    # 与「成长」三张的分工：这里只问"学业处境"（升学岔路、专业、择校），
    # 「成长」保持原来的"转方向/学不进去/考试前景"，不搬卡、不改 id。
    QuestionCard("academic_further", "读研还是先工作，怎么选", "academic", "horseshoe",
                 "七位权衡：把时间成本与经济压力一起摊开"),
    QuestionCard("academic_major", "该选哪个专业方向", "academic", "diamond",
                 "五位拆开兴趣、能力与出路，不预测录取"),
    QuestionCard("academic_school", "两所学校，选哪一个", "academic", "diamond",
                 "五位比较：把现实条件与心里的偏好分开摆"),

    # ── 成长 ──────────────────────────────────────────────
    QuestionCard("study_pivot", "现在转方向还来得及吗", "study", "horseshoe",
                 "七位权衡利弊，含外部影响位"),
    QuestionCard("study_block", "学不进去，卡在哪", "study", "diamond",
                 "拆核心与阻力，常见是目标不清而非意志力"),
    QuestionCard("study_exam", "这次考试/申请的前景", "study", "horseshoe",
                 "含外部影响位：竞争与时机也是变量"),

    # ── 整体 ──────────────────────────────────────────────
    QuestionCard("whole_tired", "最近怎么这么累，累在哪", "overall", "diamond",
                 "五位定位消耗源，适合说不清哪里不对的时候"),
    QuestionCard("whole_month", "接下来一个月的大方向", "overall", "moon",
                 "一个月正好是一个月相周期"),
    QuestionCard("whole_knot", "事情缠成一团，从哪解", "overall", "celtic",
                 "十位，因素多、互相牵制时用"),
)


def all_cards() -> list[dict]:
    """给接口用：不暴露 deep_spread 的中文解释，但给它，前端可显示"这一张会抽几张"。"""
    return [{"id": c.id, "text": c.text, "focus": c.focus,
             "deep_spread": c.deep_spread, "hint": c.hint}
            for c in CARDS]


def get_card(card_id: str | None) -> QuestionCard | None:
    if not card_id:
        return None
    for card in CARDS:
        if card.id == card_id:
            return card
    return None


def spread_for(tier: str, card: QuestionCard | None) -> str:
    """档位 + 卡片 → 牌阵。这是**唯一**一处决定抽几张牌的地方。

    没给卡（用户自由输入）、或档位不是 deep 时，用档位对应的牌阵；
    deep 又没给卡（自由输入 + 更深一层）时兜底 `diamond`：
    五位是"想拆开看清楚"的最小可用牌阵，十位对自由问题常常过重。
    """
    if tier in TIER_SPREAD:
        return TIER_SPREAD[tier]
    if card is not None:
        return card.deep_spread
    return "diamond"


def _assert_consistent() -> None:
    # 卡数不写死字面量：加了第 6 个方向（academic）之后，硬编码的 15 会变成
    # "每加一个方向就得改一处数字、忘了就红"的陷阱。真正的约束是下面那条
    # "每个 focus 3 张"——两条一起看才钉得住（tests/test_tarot_questions.py 同源）。
    assert len(CARDS) == 3 * len(FOCUS_LABEL), len(CARDS)
    assert len({c.id for c in CARDS}) == len(CARDS), "问题卡 id 重复"
    assert len({c.text for c in CARDS}) == len(CARDS), "问题卡文案重复"
    for card in CARDS:
        assert card.focus in FOCUS_LABEL, f"{card.id} 的 focus 非法：{card.focus}"
        assert card.deep_spread in DEEP_SPREADS, f"{card.id} 的 deep_spread 非法：{card.deep_spread}"
        assert card.deep_spread in draw.SPREADS, card.deep_spread
        assert card.text.strip() and card.hint.strip(), card.id
        assert len(card.text) <= 40, f"{card.id} 文案太长，前端会折行：{len(card.text)}"
    for focus in FOCUS_LABEL:
        n = sum(1 for c in CARDS if c.focus == focus)
        assert n == 3, f"{focus} 应有 3 张卡，实际 {n}"


_assert_consistent()
