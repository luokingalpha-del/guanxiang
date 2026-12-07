"""从快照里**切**出 55 条 PKT 引文，写进 `engine/tarot/data/waite-quotes.json` 的 `cards`。

## 为什么是「切」不是「抄」

这一批的硬约束是**原文一个字都不许改**。手打 55 段英文，拼写、标点、`''` 斜体标记、
连字符（`abun&shy;dance` 里的软连字符、`how-ever`、`for-/tune`）全会出错，
而且错法很隐蔽——引文看着对，`in` 快照时才发现差一个字符。
所以这里只写**起止标记**（都是页面上真有的字符串），引文由脚本从快照里 `slice` 出来：

    quote = page_text[page_text.index(start) : page_text.index(end, i) + len(end)]

切出来的东西必然与快照逐字相同（`verify_waite_quotes.py` 再从另一头核一次）。
标记写错时脚本直接退出并指名哪张牌，不会悄悄切出一段跑偏的引文。

## 每张牌除了引文，还要写三样

- `zh_keywords`：从 `engine/tarot/meanings.py` 取（不在这里另编一套）；
- `zh_reading_for_quote`：这段英文到底支持我们哪一层读法，**包括支持不了的那部分**；
- `english_support`：`strong` / `partial` / `weak` 三档，判据写在下面 `SUPPORT_LEVELS`。
  这一个是**对抗性字段**：`weak` 的意思是「英文原句其实并不支持我们那句中文读法」，
  它就是交付报告里「反方」那一节的数据来源。宁可标 8 条 weak，也不要把 55 条都说成完美。

## 用法

    .\\_tools\\python311\\python.exe _tools\\author_waite_quotes.py --dry-run   # 只报长度与档位
    .\\_tools\\python311\\python.exe _tools\\author_waite_quotes.py --write     # 写入索引
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.knowledge import canon                                    # noqa: E402
from engine.tarot.meanings import MEANINGS, SOURCE_SELF               # noqa: E402
from engine.tarot.reference import DIVERGENT                          # noqa: E402

BOOK = "The Pictorial Key to the Tarot"
INDEX = ROOT / "engine" / "tarot" / "data" / "waite-quotes.json"
QUOTE_LIMIT = 300

SUPPORT_LEVELS = {
    "strong": "英文原句直接说了我们那条关键词的意思（同义或近义，能在原句里指到词）",
    "partial": "英文原句支持其中一层，另一层来自画面或现代读法（`zh_reading_for_quote` 里点名）",
    "weak": "英文原句其实说的是另一回事：我们的中文读法在这段里指不到，只是同一张牌",
}

# 定位器里不要的尾词：段首前若干词只用来"让人肉眼找到这一段"，末尾挂个 and/the 很难看。
TAIL_STOPWORDS = {"a", "an", "and", "as", "at", "but", "by", "for", "from", "in",
                  "is", "it", "of", "on", "or", "that", "the", "to", "with"}

# ---------------------------------------------------------------- 引文规格
# card → dict(start=起标记, end=止标记, support=档位, zh=对应哪一层,
#             [, alignment="divergent"][, note=说明][, page=覆盖页号])
#
# 起止标记都在**该牌自己的校对页**上（大牌条目跨页时，止标记必须落在同一页内）。
# `page` 只在一处需要覆盖：命运之轮的判决句被页界切成 for-/tune。
SPEC: dict[str, dict] = {
    # ---- 大阿卡纳（16 张 aligned）----
    "魔术师": dict(
        start="Skill, diplomacy, address, subtlety", end="self-confidence, will",
        support="partial",
        zh="支持「主动创造」：skill / address / self-confidence / will 都是「做出来」的能力词；"
           "「资源齐备」来自画面（四器摆在桌上），原句一个字没提资源。"),
    "女祭司": dict(
        start="Secrets, mystery, the future as yet unrevealed",
        end="silence, tenacity; mystery, wisdom, science.",
        support="partial",
        zh="支持「静观」「未说出口」：secrets / mystery / silence / tenacity；"
           "「直觉」不在词表里，原句给的是 wisdom、science —— 那是知识，不是直觉。"),
    "女皇": dict(
        start="Fruitfulness, action, initiative", end="difficulty, doubt, ignorance.",
        support="partial",
        zh="支持「丰盛」「孕育」：Fruitfulness 就是这两个字；"
           "「被照顾」不在原文，同一段还给了 difficulty / doubt / ignorance 这一层。"),
    "皇帝": dict(
        start="Stability, power, protection, realization", end="authority and will.",
        support="partial",
        zh="支持「秩序」「边界」：authority / will，以及 protection"
           "（meanings.py 明说 protection→边界 算同义改写）；「责任」原句没有。"),
    "战车": dict(
        start="Succour, providence", end="presumption, vengeance, trouble.",
        support="weak",
        zh="只有 triumph 勉强抵到「意志推进」；原句的主体是战争、僭越、复仇、麻烦，"
           "「掌控方向」「出发」在词表里指不到（那是画面与 Part II 的事）。"),
    "力量": dict(
        start="Power, energy, action, courage, magnanimity", end="complete success and honours.",
        support="partial",
        zh="支持「温柔的坚定」里的那份坚定（courage）；「驯服冲动」原句没有（狮子在画上），"
           "「耐性」也没有——原句给的是 power / energy 这种强度词，方向恰好相反。"),
    "命运之轮": dict(
        start="success, elevation, luck, felicity", end="success, elevation, luck, felicity",
        page=298, support="weak",
        zh="只截到后半句：success / elevation / luck 能抵「时机到来」，"
           "而最该引的那个词 Destiny 连着 for- 被页界切走了（见 note），"
           "「周期」在词表里指不到。",
        note="10. Wheel of Fortune 的判决句跨页：297 页尾是 Destiny, for-，"
             "298 页首是 tune, success, …。引文只能取 298 页内连续的那一段，"
             "所以本条的 page 指向 298，而不是条目开始的 297。"),
    "正义": dict(
        start="Equity, rightness, probity, executive", end="deserving side in law.",
        support="partial",
        zh="支持「公平」：Equity / rightness / probity；「因果」是这一档的现代引申，"
           "原句只说到「法律上该赢的一方赢」，没有轮回意义上的因果。"),
    "倒吊人": dict(
        start="Wisdom, circumspection, discernment", end="divination, prophecy.",
        support="weak",
        zh="原句给的是智慧、谨慎、辨别、试炼、牺牲、直觉、预言；"
           "「暂停」「换视角」在这些词里一个都指不到——它们来自倒吊的画面，"
           "唯一勉强相接的是 sacrifice（「甘愿等待」）。"),
    "死神": dict(
        start="End, mortality, destruction, corruption", end="failure of marriage projects.",
        support="partial",
        zh="支持「结束」：End / mortality / destruction；「更替」「断舍离」是引申，"
           "原句后半还停在很具体的人身损失上（恩主去世、婚事失败）。"),
    "节制": dict(
        start="Economy, moderation, frugality", end="management, accommodation.",
        support="strong",
        zh="「调和」「中道」都在这几个词里：moderation（中道）、accommodation（调和）、"
           "management（调度）。"),
    "高塔": dict(
        start="Misery, distress, indigence", end="unforeseen catastrophe.",
        support="strong",
        zh="「崩塌」「突变」对得上 ruin 与 unforeseen catastrophe；"
           "「拆掉重建」原句没有——Waite 只写到灾难，没写重建。"),
    "月亮": dict(
        start="Hidden enemies, danger, calumny", end="occult forces, error.",
        support="strong",
        zh="「不明」「情绪迷雾」「恐惧投射」都能指到：darkness / terror / deception / error。"),
    "太阳": dict(
        start="Material happiness, fortunate marriage", end="contentment.",
        support="weak",
        zh="「成功」勉强（fortunate / happiness 是境遇词，不是成就词）；"
           "「清晰」「坦诚」在原句里指不到——那是太阳画面的读法。"),
    "审判": dict(
        start="Change of position, renewal, outcome", end="total loss though lawsuit.",
        support="partial",
        zh="支持「复盘」的只有 renewal（更新）；「召唤」「做决定」在词表里指不到，"
           "原句另一半说的是一场官司的输赢。"),
    "世界": dict(
        start="Assured success, recompense, voyage", end="change of place.",
        support="partial",
        zh="「到达」勉强对到 Assured success 与 change of place；"
           "「完成」「闭环」是花环画面 + 教义层的读法，原句没说完成。"),

    # ---- 权杖（9 张 aligned）----
    "权杖Ace": dict(
        start="Creation, invention, enterprise", end="principle, beginning, source",
        support="strong",
        zh="「火种」「行动契机」就是 principle / beginning / source / creation 这几个词。"),
    "权杖三": dict(
        start="He symbolizes established strength", end="trade, commerce, discovery",
        support="partial",
        zh="「起步扩张」对得上 enterprise / discovery / his ships；"
           "「等待回报」是画面（船还在海上）的读法，原句只说船载着他的货。"),
    "权杖四": dict(
        start="They are for once almost on the surface", end="the perfected work of these.",
        support="strong",
        zh="「阶段完成」「庆祝」「安定」全在：harvest-home / repose / concord / the perfected work。"),
    "权杖五": dict(
        start="Imitation, as, for example, sham fight", end="connects with the battle of life.",
        support="partial",
        zh="「竞争」对得上 competition / struggle；「各执一词」「磨合」在原句里没有，"
           "原句把这张牌读成模仿出来的战争，还顺带说是 gold、gain、opulence。"),
    "权杖六": dict(
        start="The card has been so designed", end="the crown of hope, and so forth.",
        support="strong",
        zh="「被认可」「阶段性胜利」「士气」：victor triumphing / expectation crowned / the crown of hope。"),
    "权杖七": dict(
        start="It is a card of valour", end="barter, competition.",
        support="strong",
        zh="「守住阵地」「承压」「立场」：six are attacking one, who has the vantage position。"),
    "权杖八": dict(
        start="Activity in undertakings", end="also the arrows of love.",
        support="strong",
        zh="「快速推进」「消息」「势头」：swiftness / great haste / express messenger / on the move。"),
    "权杖九": dict(
        start="The card signifies strength in opposition", end="meet an onslaught boldly",
        support="strong",
        zh="「最后防线」「韧性」：strength in opposition + meet an onslaught boldly；"
           "「疲惫」是画面（缠头的兵）的读法。"),
    "权杖十": dict(
        start="The chief meaning is oppression simply", end="the oppression of these things.",
        support="strong",
        zh="「超负荷」「责任过重」：the chief meaning is oppression；"
           "「收尾」原句没有——这张牌的出口不在 Waite 的词表里。"),

    # ---- 圣杯（12 张 aligned）----
    "圣杯Ace": dict(
        start="House of the true heart", end="fertility",
        support="partial",
        zh="支持「情感萌发」的只有 joy / felicity 这一层；"
           "「新的关系」是画面（云中伸出的手递杯）的读法，原句讲的是真心的居所。",
        note="原句里 abundance 带一个软连字符（U+00AD，页面写作 abun&shy;dance），照录不改；"
             "改成普通的 abundance 就会 in 不到——这是本项目「逐字」的边界样本。"),
    "圣杯二": dict(
        start="Love, passion, friendship", end="the interrelation of the sexes",
        support="strong",
        zh="「互相看见」「结盟」「对等」：union / concord / affinity / friendship / "
           "the interrelation of the sexes。"),
    "圣杯四": dict(
        start="Weariness, disgust, aversion", end="blended pleasure.",
        support="strong",
        zh="「厌倦」「视而不见」：Weariness / disgust / aversion，以及他看不见杯中安慰"
           "（sees no consolation therein）。"),
    "圣杯五": dict(
        start="It is a card of loss", end="bitterness or frustration.",
        support="strong",
        zh="「失落」「遗憾」「只盯失去」：loss + 三只被取走、还剩两只 + not corresponding to expectations。"),
    "圣杯六": dict(
        start="A card of the past and of memories", end="things that have vanished.",
        support="strong",
        zh="「怀念」「旧人旧事」：the past / memories / looking back / childhood；"
           "「单纯的善意」原句没有。"),
    "圣杯七": dict(
        start="Fairy favours, images of reflection", end="substantial is suggested.",
        support="strong",
        zh="「幻想」「眼高手低」：imagination / things seen in the glass / nothing permanent or substantial；"
           "「选择太多」是画面（七只杯）的读法。"),
    "圣杯八": dict(
        start="In practice, it is usually found", end="either for good or evil.",
        support="partial",
        zh="原句的落点是「事情的衰退」或「被看重的事其实无关紧要」，与「离开」「主动放手」并不同向；"
           "能抵到的只是终于走开的那层意味，「寻找意义」在原句里指不到。"),
    "圣杯九": dict(
        start="Concord, contentment, physical", end="consultation is made.",
        support="strong",
        zh="「满足」「愿望达成」：contentment / satisfaction；"
           "「自我犒赏」是画面（抱臂而坐的人）的读法。"),
    "圣杯十": dict(
        start="Contentment, repose of the entire heart", end="human love and friendship",
        support="partial",
        zh="「圆满」对得上 the perfection of that state；"
           "「家庭和睦」「长久」是画面（一家四口）的读法，原句只说到人心的安顿与人的爱与友谊。"),
    "圣杯骑士": dict(
        start="Arrival, approach", end="invitation, incitement.",
        support="strong",
        zh="「表达心意」「浪漫邀约」：advances / proposition / invitation / incitement。"),
    "圣杯皇后": dict(
        start="Good, fair woman", end="a good mother.",
        support="partial",
        zh="支持「共情」：loving intelligence / the gift of vision；"
           "「温柔有边界」里的边界原句完全没有——原文的完美形象是好配偶、好母亲。"),
    "圣杯国王": dict(
        start="Fair man, man of business", end="disposed to oblige the Querent",
        support="partial",
        zh="支持「可依靠」：responsible / disposed to oblige；"
           "「情绪稳定」「有分寸」不在原句，原句把他的职业（business、law、divinity）写在前面。"),

    # ---- 宝剑（7 张 aligned）----
    "宝剑国王": dict(
        start="Whatsoever arises out of the idea of judgment", end="offices of the crown, and so forth.",
        support="strong",
        zh="「规则」「判断力」「权威」：judgment / power / command / authority / law 一路排下来。"),
    "宝剑侍从": dict(
        start="Authority, overseeing, secret service", end="qualities thereto belonging.",
        support="strong",
        zh="「观察」「收集信息」：vigilance / spying / examination / overseeing；"
           "「提问」原句没有，是这一档的现代读法。"),
    "宝剑十": dict(
        start="Whatsoever is intimated by the design", end="not especially a card of violent death.",
        support="strong",
        zh="「到底了」正是 whatsoever is intimated by the design（十剑插背）；"
           "pain / desolation 对「结束」。原句还专门否掉暴力死亡，这一点我们的读法没有踩。"),
    "宝剑九": dict(
        start="Death, failure, miscarriage", end="despair.",
        support="weak",
        zh="原句是 death / failure / despair 这一串，和我们那句「失眠」「过度担忧」不是一回事："
           "后者来自画面（夜里坐起、九剑横墙），原句一个与睡不着相关的词都没有。"),
    "宝剑八": dict(
        start="Bad news, violent chagrin", end="also sickness.",
        support="partial",
        zh="「动不了」对得上 power in trammels（有力量却被缚住）；"
           "「自我设限」「想太多」原句没有——原文把她读成被外力困住的强者，不是自己绑自己。"),
    "宝剑四": dict(
        start="Vigilance, retreat, solitude", end="tomb and coffin.",
        support="strong",
        zh="「休整」「暂停」：retreat / solitude / hermit's repose；"
           "「恢复」原句没给——它给的是 tomb and coffin，方向比恢复更冷。"),
    "宝剑三": dict(
        start="Removal, absence, delay", end="call for specific enumeration.",
        support="partial",
        zh="「分离」对得上 division / rupture / removal；"
           "「刺痛」「伤人的话」在原句里没有（心被三剑穿过是画面），"
           "原句反而说这些意思太直白、不必一一列。"),

    # ---- 星币（11 张 aligned）----
    "星币国王": dict(
        start="Valour, realizing intelligence", end="success in these paths.",
        support="weak",
        zh="原句是 valour / realizing intelligence / business aptitude / 数学才能，"
           "还说在这几条路上会有成；「掌控资源」「结果导向」「稳健」一个都指不到。"),
    "星币骑士": dict(
        start="Utility, serviceableness", end="normal and external plane.",
        support="partial",
        zh="支持「可靠」：responsibility / rectitude；"
           "「稳定推进」「按部就班」只有 normal and external plane（平庸且外在的层面）勉强沾到，"
           "而那句话其实带贬义。"),
    "星币侍从": dict(
        start="Application, study, scholarship", end="rule, management.",
        support="strong",
        zh="「学习」：application / study / scholarship / reflection；"
           "「务实起步」「小钱」原句没有（原句的第二套读法是消息与管理）。"),
    "星币十": dict(
        start="Gain, riches", end="the abode of a family.",
        support="strong",
        zh="「稳固」「传承」：gain / riches + family matters / archives / extraction / "
           "the abode of a family。"),
    "星币九": dict(
        start="Prudence, safety, success", end="certitude, discernment.",
        support="weak",
        zh="原句是 prudence / safety / success / certitude / discernment（谨慎、安全、笃定）；"
           "「自足」「独立」「有品质的生活」全是从画面（独自站在葡萄园里的女子）读出来的，词表里没有。"),
    "星币八": dict(
        start="Work, employment, commission", end="in the preparatory stage.",
        support="strong",
        zh="「精进」「扎实」：work / craftsmanship / skill in craft，以及还在准备阶段。"),
    "星币七": dict(
        start="These are exceedingly contradictory", end="innocence, ingenuity, purgation.",
        support="weak",
        zh="Waite 自己说这张牌极其矛盾，给的是 money / business / barter，另有两套互斥读法；"
           "「长期投入」「等收成」「评估」全是画面（农人倚锄看藤）的读法，原句一处不沾。"),
    "星币六": dict(
        start="Presents, gifts, gratification", end="present prosperity, etc.",
        support="partial",
        zh="「给予与接受」「资助」对得上 presents / gifts / gratification；"
           "「公平分配」是画面（天平）的读法，原句没有公平这个词。"),
    "星币五": dict(
        start="The card foretells material trouble", end="destitution—or otherwise.",
        support="partial",
        zh="「匮乏」对得上 material trouble / destitution；"
           "「被排除在外」只有 in the form illustrated（照画上那个样子）暗示，"
           "「硬撑」不在原句。"),
    "星币四": dict(
        start="The surety of possessions", end="legacy, inheritance.",
        support="strong",
        zh="「守住资源」「保守」：the surety of possessions / cleaving to that which one has；"
           "「安全感」是这一档的心理化说法，原句说的是财产上的确定。",
        note="这一页的逆位标记印成了 Reversed 后面跟分号（不是冒号，原文写作两个撇号包住 Reversed;），"
             "所以止标记必须收在 legacy, inheritance.，否则会把逆位词表切进正位引文。"),
    "星币三": dict(
        start="Métier, trade, skilled labour", end="renown, glory.",
        support="strong",
        zh="「打磨手艺」：skilled labour / métier；「专业被看见」：renown / glory；"
           "「协作」是画面（三人共事）的读法，原句没有。"),

    # ---- 4 张 divergent：引文照引，但 alignment 标反向 ----
    "教皇": dict(
        start="Marriage, alliance, captivity, servitude", end="mercy and goodness",
        support="weak", alignment="divergent",
        zh="这条引文不支持我们的读法，它是**反证**：原文首义是婚姻、结盟、束缚、奴役；"
           "只有 the man to whom the Querent has recourse（可以投靠的人）勉强抵到「求教」。",
        note="原文说的是另一回事：本盘取现代「规则/传统/求教」，与 PKT 首义不同向"
             "（见 reference.DIVERGENT）。"),
    "星星": dict(
        start="Loss, theft, privation, abandonment", end="hope and bright prospects",
        support="weak", alignment="divergent",
        zh="原文自身两说：先说损失、被窃、被弃，希望的读法只是 another reading；"
           "我们取后者，等于替 Waite 挑了他自己排在后面的那一说。",
        note="原文说的是另一回事：PKT 两说并存，本盘取「希望与光明前景」那一说"
             "（见 reference.DIVERGENT）。"),
    "宝剑皇后": dict(
        start="Widowhood, female sadness", end="privation, separation.",
        support="weak", alignment="divergent",
        zh="整条都在讲人身处境（寡居、女性的悲伤与窘迫、不育、哀悼），"
           "与「理性」「边界清晰」「一针见血」没有一处相接。引它是为了把反向写明白。",
        note="原文说的是另一回事：PKT 是维多利亚式的人身指向，本盘取现代「理性/边界」"
             "（见 reference.DIVERGENT）。"),
    "宝剑Ace": dict(
        start="Triumph, the excessive degree", end="sphere of fortune-telling.",
        support="weak", alignment="divergent",
        zh="原文以力量、征服、过度为主，还特意说在爱里与在恨里一样；"
           "「看清真相」「一句话点破」不在其中，只有王冠的高层含义留了一点理智的余地。",
        note="原文说的是另一回事：PKT 以力量与征服为主，本盘取「看清真相」"
             "（见 reference.DIVERGENT）。"),
}


def page_text(page: str, index: dict) -> str:
    """某一校对页在快照里的原文（按分隔符切出来，不改一字）。"""
    meta = index["pages"][page]
    text = canon.read_snapshot(BOOK, meta["snapshot"])
    if not text:
        raise SystemExit(f"快照没入仓：{meta['snapshot']}（先跑 fetch_waite_quotes.py）")
    marker = f'<!--source-page: "{page}" revid={meta["revision"]} -->'
    start = text.find(marker)
    if start < 0:
        raise SystemExit(f"{meta['snapshot']} 里找不到 {page} 的分隔符")
    body_start = start + len(marker)
    nxt = text.find("<!--source-page:", body_start)
    return text[body_start:nxt if nxt > 0 else len(text)]


def locator_of(segment: str, limit: int = 10) -> str:
    """段首前若干词：跳过开头的模板/标签 token，取到第一个带标记的词为止。

    这样切出来的字面在快照里一定**连续可找**（校验工具会再拿它去 `in` 一次）。
    """
    words: list[str] = []
    for word in " ".join(segment.split()).split(" "):
        if any(ch in word for ch in "{}<>'\"|"):
            if words:          # 已经取到干净词了，遇到标记就收工
                break
            continue           # 段首的 noinclude / pagequality / 书眉之类，跳过
        words.append(word)
        if len(words) >= limit:
            break
    while words and words[-1].strip(".,;:").lower() in TAIL_STOPWORDS:
        words.pop()
    return " ".join(words).rstrip(",;")


def segment_of(body: str, label: str, section: str) -> str:
    """这一页上该牌条目的正文（牌义段落），用来取"段首前若干词"做定位器。

    小牌：牌义段以 `''Divinatory Meanings:''` 起（牌名行在页首，不在段内）；
    大牌：条目以 `N. {{sc|Name}}.—` 起，牌名还套在模板里，直接用牌名去 `find` 会落进
    `}}` 里，切出来是 markup —— 所以按正则跳到破折号之后。
    """
    if section.startswith("Part III §2"):
        for mark in ("''Divinatory Meanings:''", "Divinatory Meanings:"):
            i = body.find(mark)
            if i >= 0:
                return body[i + len(mark):]
        return body
    name = label.split(". ", 1)[-1] if ". " in label else label
    match = re.search(r"\{\{sc\|(?:Zero\. )?" + re.escape(name) + r"\}\}[.\s]*[—\-]", body)
    return body[match.end():] if match else body


def build_entry(card: str, spec: dict, index: dict) -> dict:
    entry_page = index["card_pages"][card]
    page = (f"Page:The Pictorial Key to the Tarot.pdf/{spec['page']}"
            if spec.get("page") else entry_page["page"])
    meta = index["pages"][page]
    body = page_text(page, index)

    left = body.find(spec["start"])
    if left < 0:
        raise SystemExit(f"{card}：起标记在 {page} 上找不到 —— {spec['start']!r}")
    right = left if spec["end"] == spec["start"] else \
        body.find(spec["end"], left + len(spec["start"]))
    if right < 0:
        raise SystemExit(f"{card}：止标记在 {page} 上找不到 —— {spec['end']!r}")
    quote = body[left:right + len(spec["end"])]
    if len(quote) > QUOTE_LIMIT:
        raise SystemExit(f"{card}：切出来的引文 {len(quote)} 字，超过 {QUOTE_LIMIT}")

    # 段落定位：页名 + 小节 + 该段英文开头那几个词（人肉眼找得到）。
    # 定位器取**条目开始页**的段落开头，不是引文所在页——两者只在命运之轮上不同
    # （判决句跨页），那一张的 note 里写明了。
    entry_body = page_text(entry_page["page"], index)
    segment = segment_of(entry_body, entry_page["entry_label"], entry_page["section"])
    section = entry_page["section"]
    short = (section.replace("Part III §2 THE LESSER ARCANA / ", "§2 ")
             .replace("Part III §3 THE GREATER ARCANA AND THEIR "
                      "DIVINATORY MEANINGS / ", "§3 "))
    return {
        "card": card,
        "page_role": "divinatory-meanings",
        "section": section,
        "snapshot": meta["snapshot"],
        "page": page,
        "paragraph": f"{page} · {short} · 「{locator_of(segment)}」",
        "url": meta["url"],
        "revision": meta["revision"],
        "retrieved_at": meta["timestamp"],
        "quote": quote,
        "quote_sha256": canon.quote_sha256(quote),
        "alignment": spec.get("alignment", "aligned"),
        "english_support": spec["support"],
        "zh_keywords": list(MEANINGS[card]["upright"]),
        "zh_reading_for_quote": spec["zh"],
        **({"note": spec["note"]} if spec.get("note") else {}),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="从快照里切出 PKT 逐条引文")
    parser.add_argument("--write", action="store_true", help="写进 waite-quotes.json")
    parser.add_argument("--dry-run", action="store_true", help="只报告，不写")
    args = parser.parse_args(argv)

    index = json.loads(INDEX.read_text(encoding="utf-8"))
    cards = {card: build_entry(card, spec, index) for card, spec in SPEC.items()}

    # 该有引文的牌与不该有引文的牌，在这里再对一次（reference.coverage() 是唯一判据）
    should = {c for c in MEANINGS
              if MEANINGS[c]["source"] != SOURCE_SELF or c in DIVERGENT}
    if set(cards) != should:
        raise SystemExit(f"引文覆盖与 reference.coverage() 不一致："
                         f"多 {sorted(set(cards) - should)}，少 {sorted(should - set(cards))}")
    for card, entry in cards.items():
        if entry["alignment"] == "divergent" and card not in DIVERGENT:
            raise SystemExit(f"{card} 标了 divergent，但 reference.DIVERGENT 里没有它")
        if entry["alignment"] == "aligned" and card in DIVERGENT:
            raise SystemExit(f"{card} 在 reference.DIVERGENT 里，不许标 aligned")
        if entry["english_support"] not in SUPPORT_LEVELS:
            raise SystemExit(f"{card} 的 english_support 不在三档之内：{entry['english_support']}")

    by_support: dict[str, list[str]] = {}
    for card, entry in cards.items():
        by_support.setdefault(entry["english_support"], []).append(card)
    lengths = sorted(len(entry["quote"]) for entry in cards.values())
    print(f"切出 {len(cards)} 条引文；长度 min={lengths[0]} max={lengths[-1]} "
          f"平均={sum(lengths) / len(lengths):.1f}")
    for level in ("strong", "partial", "weak"):
        print(f"  {level:<8} {len(by_support.get(level, [])):>2} 张："
              f"{'、'.join(sorted(by_support.get(level, [])))}")
    for entry in sorted(cards.values(), key=lambda e: -len(e["quote"]))[:3]:
        print(f"  最长 {len(entry['quote']):>3} 字：{entry['card']} — {entry['quote'][:60]}…")

    if args.dry_run or not args.write:
        return 0

    # P5-76/P5-77 之后，数据里多了两样本脚本**不产出**的字段：`support_span` 与
    # `support_kind`（"这一段引文撑得起哪句话"的判定，见 `docs/72`）。
    # 直接整份重建会把它们连同手工改过的 `english_support` 一起抹掉——所以先合并：
    #   · 引文没变 → 判定原样保留（磁盘那份是判过的，比 SPEC 新）；
    #   · 引文变了 → 判定作废并点名，必须重新按 `docs/72` 判一遍。
    disk_cards: dict = {}
    if INDEX.exists():
        try:
            disk_cards = json.loads(INDEX.read_text(encoding="utf-8")).get("cards") or {}
        except ValueError:
            disk_cards = {}
    kept: list[str] = []
    stale: list[str] = []
    for card, entry in cards.items():
        old = disk_cards.get(card) or {}
        if old.get("quote") and old.get("quote") == entry.get("quote"):
            for key in ("english_support", "support_span", "support_kind"):
                if key in old:
                    entry[key] = old[key]
            kept.append(card)
        else:
            stale.append(card)
    if kept:
        print(f"保留已判档位/支撑片段：{len(kept)} 张（引文未变）")
    if stale:
        print("引文变了、档位需要重判（旧判定已丢弃）：" + "、".join(stale))

    index["cards"] = dict(sorted(cards.items(), key=lambda kv: kv[1]["page"]))
    # 缩进跟磁盘一致（1 空格）：写成 2 会让整份文件重排，diff 里看不出真正改了哪一条。
    INDEX.write_text(json.dumps(index, ensure_ascii=False, indent=1) + "\n",
                     encoding="utf-8", newline="\n")
    print(f"写入 {INDEX.relative_to(ROOT)}：cards {len(index['cards'])} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
