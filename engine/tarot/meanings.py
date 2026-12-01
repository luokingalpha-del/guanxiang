"""78 张牌的牌义底表：正位 / 逆位关键词 + 逐张出处层。

为什么要有这张表：`engine/tarot` 只负责**抽**，牌义此前完全交给模型自由发挥。
塔罗 78 张牌各有传统指向，让模型凭记忆现编，等于把"确定性"里最容易被质疑的一环交出去。
有了这张表，Prompt 才能立一条硬规矩：**牌义只能来自 meanings 字段**。

三条自我约束：
1. **自己写的**：不抄任何有版权的塔罗手册译文；关键词取韦特体系里最共识的那几个、用中性白话。
2. **骨架不去重**：牌名 / 元素 / 牌组 / 序号全部从 `tarot_draw` 派生，本文件只补"含义"，
   避免两处各写一份名字然后慢慢走形（`assert` 与测试都会挡住）。
3. **关键词宁窄不宽**：宁可少给一个，也不给一个能套到任何牌上的词（"变化"这种词等于没给）。

正逆位不是"好牌/坏牌"：逆位在 v1 口径里表示**同一主题的内化、阻滞或过头**，
所以逆位关键词写成"同一件事的另一种状态"，不是反义词。

## 已逐张对照过公版原著

对照底本是 A. E. Waite《The Pictorial Key to the Tarot》（公版；维基文库电子本页首自述
"1910/1922"，本仓按 **1911 英文初版**引用，坐标见 `data/waite-1911.json`），78 张全部比对完毕。
校对结果与取舍记在 `engine/tarot/reference.py`：与原著口径**明显不同并有意选择现代读法**的牌
（教皇 / 星星 / 宝剑皇后 / 宝剑Ace）逐条写了理由，不是漏校。
那次校对真正改掉的东西，是我自己写错了 17 张逆位——它们当时写成了正位的反义
（"走出哀伤""化解冲突"），违反本文件上面那条口径；现已全部改成"同一主题的阻滞/内化"。

PKT 的三部分工（从页面上读到的结构，不是按印象）：Part I「The Veil and its Symbols」讲图像，
Part II「The Doctrine Behind the Veil」（§2 逐个大牌讲内在象征），
Part III「The Outer Method of the Oracles」才是逐牌占卜义（§2 小牌 56 张、§3 大牌 22 张，
后者编号 1–21 加排在 21 之后的 Zero）。所以 `source` 的判据以 **Part III** 为主，
大牌的象征义（Part II）只在必要时作为补充，不当占卜义用。

## 逐张标了出处层：`source`（对照过 ≠ 采自原典）

上一段说的是"校过"，这里说的是"哪来的"。同一张牌上这是两件事：78 张都逐条对过原书，
但**不是 78 张都采自原书**。`source` 只有两个值，是分层标签，不是出处状态机
（四档契约不动，见 docs/62 §6-4）：

| `source` | 声明了什么 | 没声明什么 |
|---|---|---|
| `"waite-1911"` | 这张牌**正位关键词**的语义能在 PKT 该牌的条目里指到（占卜义段、Waite 自己下的判断句，如 "it is a card of valour"） | 不声明逆位来自原书——PKT 的 Reversed 多为"另有一种说法"，本盘的逆位口径是现代读法（见 `reference.py`） |
| `"self-authored"` | **本盘自撰**：有意取现代读法，或原书这一牌的条目里指不到我们的关键词 | 不声明"没校过"——这些牌同样逐条对过，只是结论不同 |

判据（可复核，别凭印象改）：
1. `reference.py` 的 `DIVERGENT`（四张有意现代读法）**一律** `self-authored`；
2. 三个正位关键词里**至少两个**能在 PKT 该牌条目里指到对应表述：允许「protection→边界」
   这类同义改写；Waite 自己从画面下的结论算依据（"It is a card of valour"、"the combatant
   is on the top"、"one would say that these were his treasures"），**纯画面描述不算**
   （"A hoodwinked female figure balances two swords"说的是画了什么，不是它意味着什么）；
3. 指不到就写 `self-authored`，并在一句话里说明差在哪（`SELF_AUTHORED_WHY`）。
   **不许为了让统计好看全标 `waite-1911`**：标了就等于声明"这张牌的解释能在原书里指到"。

边界本来就模糊，所以两头的临界案例都在交付报告里点名了（不是"判完就算"）。
当前账面：`waite-1911` 54 张 / `self-authored` 24 张（`coverage()["by_source"]` 可查）。

> 2026-12-01：`宝剑九` 从 `waite-1911` 改成 `self-authored`（54/24）。
> 原因不是"换个标"，是原来标错了：PKT 该牌条目讲的是事情坏了（Death/failure/despair），
> 我们写的是当事人睡不着（失眠/内耗），后者来自画面，不是 Waite 的判断。
> 同一张牌同时在 `reference.DIVERGENT` 里（它是反证，引文照留）。
"""

from __future__ import annotations

import json
from pathlib import Path

from engine.tarot.taxonomy import card_number, court_rank
from engine.tarot.vendor import tarot_draw as draw

SOURCE_WAITE = "waite-1911"
SOURCE_SELF = "self-authored"
SOURCES = frozenset({SOURCE_WAITE, SOURCE_SELF})

# 每个值到底声明了什么：展示层照着说，别自己发挥（"自撰"不是"没依据"，"原典"不含逆位）。
SOURCE_SCOPE = {
    SOURCE_WAITE: "正位关键词的语义可在 Waite《The Pictorial Key to the Tarot》对应条目指到；"
                  "逆位关键词按本盘口径自定，不来自原书",
    SOURCE_SELF: "本盘自撰：有意取现代读法，或原书该牌条目里指不到我们的关键词；理由见 SELF_AUTHORED_WHY",
}

# ---------------------------------------------------------------- 大阿卡纳
# 值：(正位, 逆位, source)。牌名只写在这里一份（骨架从 tarot_draw 派生，见约束 2）。

_MAJORS: dict[str, tuple[tuple[str, ...], tuple[str, ...], str]] = {
    "愚者": (("起点", "冒险", "不被定义"), ("莽撞", "逃避责任", "时机未到"), SOURCE_SELF),
    "魔术师": (("资源齐备", "主动创造", "开局"), ("空谈", "工具不足", "操控"), SOURCE_WAITE),
    "女祭司": (("直觉", "静观", "未说出口"), ("忽视直觉", "隐瞒", "自我怀疑"), SOURCE_WAITE),
    "女皇": (("丰盛", "孕育", "被照顾"), ("过度依赖", "停滞", "创造力堵塞"), SOURCE_WAITE),
    "皇帝": (("秩序", "边界", "责任"), ("僵化", "控制", "缺乏弹性"), SOURCE_WAITE),
    "教皇": (("规则", "传统", "求教"), ("教条", "反叛", "形式主义"), SOURCE_SELF),
    "恋人": (("选择", "结合", "价值观一致"), ("摇摆", "诱惑", "关系不对等"), SOURCE_SELF),
    "战车": (("意志推进", "掌控方向", "出发"), ("失控", "内耗", "方向不明"), SOURCE_WAITE),
    "力量": (("温柔的坚定", "驯服冲动", "耐性"), ("失控", "自我怀疑", "硬碰硬"), SOURCE_WAITE),
    "隐士": (("独处", "内省", "找答案"), ("孤立", "逃避人群", "钻牛角尖"), SOURCE_SELF),
    "命运之轮": (("转折", "周期", "时机到来"), ("卡在原地", "反复", "时机未到"), SOURCE_WAITE),
    "正义": (("公平", "因果", "权衡"), ("失衡", "偏颇", "推诿"), SOURCE_WAITE),
    "倒吊人": (("暂停", "换视角", "甘愿等待"), ("无谓牺牲", "拖延", "拒绝换角度"), SOURCE_WAITE),
    "死神": (("结束与更替", "断舍离", "翻篇"), ("抗拒结束", "拖延", "反复"), SOURCE_WAITE),
    "节制": (("调和", "节奏", "中道"), ("失衡", "过度", "急躁"), SOURCE_WAITE),
    "恶魔": (("执念", "束缚", "交换代价"), ("松了没断", "代价已付却难收", "依赖转隐性"), SOURCE_SELF),
    "高塔": (("崩塌", "突变", "拆掉重建"), ("延迟的崩", "硬撑", "勉强修补"), SOURCE_WAITE),
    "星星": (("希望", "疗愈", "长期愿景"), ("不敢再期待", "信心被压住", "空想替代行动"), SOURCE_SELF),
    "月亮": (("不明", "情绪迷雾", "恐惧投射"), ("迷雾时散时聚", "半信半疑", "自我欺骗被看穿一半"), SOURCE_WAITE),
    "太阳": (("清晰", "成功", "坦诚"), ("短暂阴暗", "过度乐观", "炫耀"), SOURCE_WAITE),
    "审判": (("召唤", "复盘", "做决定"), ("逃避审视", "犹豫", "不肯翻篇"), SOURCE_WAITE),
    "世界": (("完成", "闭环", "到达"), ("差一步", "收尾不了", "新循环未启"), SOURCE_WAITE),
}

# ---------------------------------------------------------------- 小阿卡纳
# 按 (花色, 点数) 组织：花色定"领域"，点数定"阶段"，关键词是本牌的具体取舍。
# 值：(正位, 逆位, source)。

_MINORS: dict[tuple[str, str], tuple[tuple[str, ...], tuple[str, ...], str]] = {
    # 权杖 = 火：行动、意志、推进
    ("权杖", "Ace"): (("火种", "行动契机", "灵感"), ("提不起劲", "方向未定", "拖延"), SOURCE_WAITE),
    ("权杖", "二"): (("规划", "两条路", "远见"), ("计划落空", "不敢决定", "视野受限"), SOURCE_SELF),
    ("权杖", "三"): (("起步扩张", "等待回报", "初成"), ("延误", "准备不足", "目光太近"), SOURCE_WAITE),
    ("权杖", "四"): (("阶段完成", "庆祝", "安定"), ("庆祝延后", "根基不稳", "不协调"), SOURCE_WAITE),
    ("权杖", "五"): (("竞争", "各执一词", "磨合"), ("冲突转冷战", "回避正面对话", "暗流仍在"), SOURCE_WAITE),
    ("权杖", "六"): (("被认可", "阶段性胜利", "士气"), ("名不副实", "认可延迟", "骄傲"), SOURCE_WAITE),
    ("权杖", "七"): (("守住阵地", "承压", "立场"), ("力不从心", "放弃防守", "疲于应付"), SOURCE_WAITE),
    ("权杖", "八"): (("快速推进", "消息", "势头"), ("阻滞", "误传", "节奏混乱"), SOURCE_WAITE),
    ("权杖", "九"): (("疲惫但未倒", "最后防线", "韧性"), ("透支", "疑心", "硬撑"), SOURCE_WAITE),
    ("权杖", "十"): (("超负荷", "责任过重", "收尾"), ("压到不肯再扛", "该分的没分", "硬撑到底"), SOURCE_WAITE),
    ("权杖", "侍从"): (("好奇", "新消息", "试探"), ("三分钟热度", "空谈", "幼稚冲动"), SOURCE_SELF),
    ("权杖", "骑士"): (("冲刺", "冒险", "直奔目标"), ("冲动", "半途而废", "方向感差"), SOURCE_SELF),
    ("权杖", "皇后"): (("自信", "感染力", "主导"), ("控制欲", "嫉妒", "精力分散"), SOURCE_SELF),
    ("权杖", "国王"): (("领导力", "远见", "决断"), ("独断", "好大喜功", "空有架子"), SOURCE_SELF),
    # 圣杯 = 水：情感、关系、直觉
    ("圣杯", "Ace"): (("情感萌发", "新的关系", "心被打开"), ("情感封闭", "压抑", "错过示好"), SOURCE_WAITE),
    ("圣杯", "二"): (("互相看见", "结盟", "对等"), ("失衡", "猜疑", "疏远"), SOURCE_WAITE),
    ("圣杯", "三"): (("友谊", "庆祝", "圈子支持"), ("圈子是非", "被排挤", "社交消耗"), SOURCE_SELF),
    ("圣杯", "四"): (("厌倦", "视而不见", "停在原地"), ("勉强接受", "心动却不敢动", "倦怠反复"), SOURCE_WAITE),
    ("圣杯", "五"): (("失落", "遗憾", "只盯失去"), ("哀伤不肯说出口", "反复回看", "拒绝被安慰"), SOURCE_WAITE),
    ("圣杯", "六"): (("怀念", "旧人旧事", "单纯的善意"), ("困在过去", "美化回忆", "拒绝长大"), SOURCE_WAITE),
    ("圣杯", "七"): (("选择太多", "幻想", "眼高手低"), ("选项还在却选不下", "被迫务实", "清醒得难受"), SOURCE_WAITE),
    ("圣杯", "八"): (("离开", "主动放手", "寻找意义"), ("舍不得走", "徘徊", "反复纠缠"), SOURCE_WAITE),
    ("圣杯", "九"): (("满足", "愿望达成", "自我犒赏"), ("表面满意", "贪多", "不满足"), SOURCE_WAITE),
    ("圣杯", "十"): (("圆满", "家庭和睦", "长久"), ("表面和谐", "家庭裂痕", "期待落空"), SOURCE_WAITE),
    ("圣杯", "侍从"): (("心动的信号", "敏感", "直觉提示"), ("情绪化", "幻想", "表达不成熟"), SOURCE_SELF),
    ("圣杯", "骑士"): (("表达心意", "浪漫邀约", "追随内心"), ("空口承诺", "情绪起伏", "逃避现实"), SOURCE_WAITE),
    ("圣杯", "皇后"): (("共情", "温柔有边界", "被信赖"), ("过度付出", "情绪勒索", "界限模糊"), SOURCE_WAITE),
    ("圣杯", "国王"): (("情绪稳定", "可依靠", "有分寸"), ("冷处理", "操控情绪", "表面平静"), SOURCE_WAITE),
    # 宝剑 = 风：思维、言语、冲突、真相
    ("宝剑", "Ace"): (("看清真相", "一句话点破", "决断"), ("混乱", "说不清", "误判"), SOURCE_SELF),
    ("宝剑", "二"): (("僵持", "回避选择", "蒙眼权衡"), ("信息不全就得选", "僵局勉强被推破", "眼睛还蒙着"), SOURCE_SELF),
    ("宝剑", "三"): (("刺痛", "分离", "伤人的话"), ("痛感变钝但没过去", "不肯再提", "自责转麻木"), SOURCE_WAITE),
    ("宝剑", "四"): (("休整", "暂停", "恢复"), ("无法休息", "焦虑", "过早重返"), SOURCE_WAITE),
    ("宝剑", "五"): (("争执", "赢了也输", "僵局"), ("冷战", "胜负心未消", "不甘心收手"), SOURCE_SELF),
    ("宝剑", "六"): (("过渡", "离开是非", "前往平静"), ("旧问题回潮", "走不干净", "反复"), SOURCE_SELF),
    ("宝剑", "七"): (("隐瞒", "绕道", "独自行动"), ("藏不住", "说法前后不一", "被迫改口"), SOURCE_SELF),
    ("宝剑", "八"): (("自我设限", "动不了", "想太多"), ("绳松了仍不敢走", "换不动视角", "部分解套"), SOURCE_WAITE),
    # P5-4 曾标 SOURCE_WAITE，2026-12-01 改判 SOURCE_SELF：PKT 该牌条目是
    # 「Death, failure, miscarriage, delay, deception, disappointment, despair」，
    # 讲事情坏了；本盘的「失眠/过度担忧/内耗」讲当事人睡不着，来自画面（夜里坐起、九剑横墙），
    # 不是 Waite 的判断。所以它既是 self-authored，也是 reference.DIVERGENT。
    ("宝剑", "九"): (("失眠", "过度担忧", "内耗"), ("焦虑转成钝痛", "想说却说不出", "反刍变浅未停"), SOURCE_SELF),
    ("宝剑", "十"): (("到底了", "结束", "无法再坏"), ("到底了还在往下", "恢复很慢", "旧事反复"), SOURCE_WAITE),
    ("宝剑", "侍从"): (("观察", "提问", "收集信息"), ("闲话", "多疑", "信息不全"), SOURCE_WAITE),
    ("宝剑", "骑士"): (("直言", "快速沟通", "争辩"), ("口不择言", "攻击性", "鲁莽"), SOURCE_SELF),
    ("宝剑", "皇后"): (("理性", "边界清晰", "一针见血"), ("刻薄", "冷漠", "挑剔"), SOURCE_SELF),
    ("宝剑", "国王"): (("规则", "判断力", "权威"), ("教条", "强词夺理", "滥用规则"), SOURCE_WAITE),
    # 星币 = 土：现实、资源、身体、长期
    ("星币", "Ace"): (("实际机会", "一笔资源", "落地"), ("机会流失", "投入不足", "贪便宜"), SOURCE_SELF),
    ("星币", "二"): (("平衡", "兼顾", "灵活调度"), ("顾此失彼", "混乱", "失衡"), SOURCE_SELF),
    ("星币", "三"): (("协作", "打磨手艺", "专业被看见"), ("配合不良", "敷衍", "质量打折"), SOURCE_WAITE),
    ("星币", "四"): (("守住资源", "安全感", "保守"), ("抓得更用力", "囤积到焦虑", "该花的不敢花"), SOURCE_WAITE),
    ("星币", "五"): (("匮乏", "被排除在外", "硬撑"), ("有人递手不敢接", "援助带着条件", "仍不肯开口"), SOURCE_WAITE),
    ("星币", "六"): (("给予与接受", "公平分配", "资助"), ("施舍式关系", "计较", "不平衡"), SOURCE_WAITE),
    ("星币", "七"): (("长期投入", "等收成", "评估"), ("回报不佳", "白忙", "该止损"), SOURCE_WAITE),
    ("星币", "八"): (("精进", "重复练习", "扎实"), ("机械重复", "敷衍了事", "缺少方向"), SOURCE_WAITE),
    ("星币", "九"): (("自足", "独立", "有品质的生活"), ("依赖", "虚荣消费", "孤立"), SOURCE_WAITE),
    ("星币", "十"): (("稳固", "长期资产", "传承"), ("家累", "财务纠纷", "结构松动"), SOURCE_WAITE),
    ("星币", "侍从"): (("学习", "务实起步", "小钱"), ("眼高手低", "拖延", "不肯下苦功"), SOURCE_WAITE),
    ("星币", "骑士"): (("稳定推进", "按部就班", "可靠"), ("停滞", "固执", "只求不出错"), SOURCE_WAITE),
    ("星币", "皇后"): (("照顾", "务实经营", "滋养"), ("操劳过度", "现实压垮", "忽视自己"), SOURCE_SELF),
    ("星币", "国王"): (("掌控资源", "结果导向", "稳健"), ("贪婪", "物质至上", "僵化"), SOURCE_WAITE),
}

# 为什么这 23 张标 self-authored：一句一条，指着 PKT 的原话说差在哪。
# 四张与 `reference.DIVERGENT` 重合（那里有更长的取舍理由），这里只留一句摘要——
# 不写这一行就等于"我们悄悄把自撰说成原典"，测试会挡住。
SELF_AUTHORED_WHY: dict[str, str] = {
    "愚者": "PKT 正位首义是「愚行、狂乱、挥霍、神志不清」；本盘「起点/不被定义」原书没有，"
            "只有「冒险」能对到 Part II 的 \"spirit in search of experience\"。",
    "教皇": "见 reference.DIVERGENT：PKT 首义「婚姻、结盟、束缚、奴役」，本盘取现代「规则/传统/求教」。",
    "恋人": "PKT 正位是「吸引、爱、美、克服试炼」，没有「选择」；「选择」是现代读法"
            "（reference.py 未收录，与本批同一种现代重读）。",
    "隐士": "PKT 明确否掉两面：\"not ... a wise man in search of truth and justice\"、"
            "\"understood quite incorrectly when it is connected with the idea of occult isolation\"；"
            "本盘「独处/找答案」正是被它否掉的那一类。",
    "恶魔": "PKT 是「破坏、暴力、强烈、宿命、物质生活的锁链」；「束缚」对得上 chains，"
            "「执念/交换代价」（契约说）原书没有。",
    "星星": "见 reference.DIVERGENT：PKT 两说并存（损失被弃 / 希望与光明前景），本盘取后者。",
    "权杖二": "PKT 明说这张牌的两套读法 \"there is no marriage possible\"（财富权势 vs 病痛忧伤）；"
              "本盘「规划/两条路/远见」只有「远见」勉强对到 \"a lord overlooking his dominion\"。",
    "权杖侍从": "PKT 是「信使、邮差、深肤色年轻男子、家事消息」这类人身与事务描述；"
                "本盘「好奇/试探」是心理化读法。",
    "权杖骑士": "PKT 是「启程、离开、迁居、性情急促」；本盘「冲刺/直奔目标」勉强同向，「冒险」原书没有。",
    "权杖皇后": "PKT 是「深肤色女子、乡土、贞洁、爱钱或经商有成」；只有 \"more magnetic\" 对得上「感染力」。",
    "权杖国王": "PKT 是「深肤色男子、诚实尽责、可能有一笔意外遗产」；「领导力/远见/决断」原书一个都没有。",
    "圣杯三": "PKT 正位是「事情圆满收束、丰盛、欢庆、胜利、慰藉、疗愈」；本盘「友谊/圈子支持」来自画面"
              "（三女举杯互祝），原书词表里没有 friendship。",
    "圣杯侍从": "PKT 是「好学的少年、提供服务的人、消息」；本盘「心动的信号/直觉提示」是现代情感化读法。",
    "宝剑Ace": "见 reference.DIVERGENT：PKT 以「力量、征服、过度」为主，本盘取「看清真相、一句话点破」。",
    "宝剑二": "PKT 正位是「顺从与它暗示的均衡、勇气、友谊、休战状态」；本盘只有「僵持」对得上 equipoise，"
              "「回避选择/蒙眼权衡」是现代读法。",
    "宝剑五": "PKT 正位词表是「贬损、毁坏、撤销、恶名、不名誉、失」；「争执/僵局」原书没有，"
              "只有「赢了也输」对得上 infamy/dishonour。",
    "宝剑六": "PKT 正位只有「水路、路程、路线、使者、变通之法」；本盘「离开是非/前往平静」是从画面"
              "（渡船驶向对岸）读出来的。",
    "宝剑七": "PKT 自己说这张牌 \"significations are widely at variance\"，列的是「谋略、企图、愿望、"
              "自信；也可能失败」；本盘「隐瞒/绕道/独自行动」全部来自画面（窃走五剑、留下两把）。",
    "宝剑骑士": "PKT 是「技巧、勇敢、防御、敌意、愤怒、战争、毁灭」；本盘「直言/快速沟通」是现代沟通化读法，"
                "只有「争辩」对得上 enmity/war。",
    "宝剑九": "见 reference.DIVERGENT：PKT 是「Death, failure, miscarriage, delay, deception, "
              "disappointment, despair」（事情坏了）；本盘「失眠/过度担忧/内耗」（当事人睡不着）"
              "来自画面（夜里坐起、九剑横墙），原句一个与睡不着相关的词都没有。",
    "宝剑皇后": "见 reference.DIVERGENT：PKT 是「寡居、女性的悲伤、不育、哀悼」，"
                "本盘取现代「理性、边界清晰、一针见血」。",
    "星币Ace": "PKT 词表是「圆满的满足、至福、狂喜；黄金」；本盘「实际机会/落地」是现代务实读法，"
               "只有「一笔资源」对得上 gold。",
    "星币二": "PKT 给的是「欢快、娱乐」与「书面消息、阻碍、纷扰」两套互不相干的读法；"
              "本盘「平衡/兼顾/灵活调度」是从画面（两枚星币由无尽之绳相连）读出来的。",
    "星币皇后": "PKT 词表是「富足、慷慨、宏伟、安全、自由」；本盘「照顾/滋养」是现代母性化读法。",
}


def _build() -> dict[str, dict]:
    table: dict[str, dict] = {}
    for name, (up, rev, source) in _MAJORS.items():
        assert name in draw.MAJORS, f"大阿卡纳牌名与抽牌表不一致：{name}"
        assert source in SOURCES, f"{name} 的 source 不在两个值里：{source}"
        table[name] = {"upright": up, "reversed": rev, "source": source,
                       "arcana": "大阿卡纳", "suit": None,
                       "number": card_number(name),   # 0–21，愚者=0
                       "element": draw.ELEMENTS[name]}
    for (suit, rank), (up, rev, source) in _MINORS.items():
        name = f"{suit}{rank}"
        assert name in draw.MINORS, f"小阿卡纳牌名与抽牌表不一致：{name}"
        assert source in SOURCES, f"{name} 的 source 不在两个值里：{source}"
        item = {"upright": up, "reversed": rev, "source": source,
                "arcana": "小阿卡纳", "suit": suit,
                "element": draw.ELEMENTS[name]}
        number = card_number(name)
        if number is None:
            # 宫廷牌没有数序：给 11–14 只会被读成「11 号牌」
            item["court"] = court_rank(name)
        else:
            item["number"] = number
        table[name] = item
    missing = [c for c in draw.CARDS if c not in table]
    assert not missing, f"这些牌还没有牌义：{missing}"
    return table


MEANINGS: dict[str, dict] = _build()

_SELF_CARDS = {card for card, item in MEANINGS.items() if item["source"] == SOURCE_SELF}
assert set(SELF_AUTHORED_WHY) == _SELF_CARDS, (
    "self-authored 的牌与自撰理由必须一一对应，多/少："
    f"{sorted(set(SELF_AUTHORED_WHY) ^ _SELF_CARDS)}"
)


def source_of(card: str) -> str:
    """这张牌的出处层：`"waite-1911"` 或 `"self-authored"`。

    缺牌抛 `KeyError`，不返回空串——空串会被上层当成"有出处但没写"，
    正好是这一批要消灭的那种含糊。
    """
    item = MEANINGS.get(card)
    if item is None:
        raise KeyError(f"牌名不在牌义底表里，给不出出处层：{card}")
    return item["source"]


def claims_canon(card: str) -> bool:
    """能不能说"这张牌的牌义来自原典"。展示层与报告文案用这一句判断，别自己发明说法。"""
    return source_of(card) == SOURCE_WAITE


def why_self_authored(card: str) -> str:
    """自撰牌的理由；`waite-1911` 的牌返回空串（它没有"为什么自撰"可答）。"""
    return SELF_AUTHORED_WHY.get(card, "")


_COORDS_PATH = Path(__file__).with_name("data") / "waite-1911.json"
_coords: dict | None = None


def coordinates() -> dict:
    """`data/waite-1911.json` 的惰性加载（页面坐标 + 牌 → 页面映射）。

    坐标留在数据文件里、标签留在本文件里，是刻意的分工：坐标是"维基文库现在是什么样"
    （重抓会变，由 `_tools/fetch_waite_revisions.py` 产出），标签是"我们采不采它"的判断。
    两者放一起才会互相带偏。
    """
    global _coords
    if _coords is None:
        with _COORDS_PATH.open(encoding="utf-8") as fh:
            _coords = json.load(fh)
    return _coords


def page_of(card: str) -> dict:
    """这张牌在 PKT 里的页面坐标（页名 / 章节 / 页内条目）。缺牌抛错。"""
    entry = (coordinates().get("card_pages") or {}).get(card)
    if entry is None:
        raise KeyError(f"牌名没有页面坐标：{card}")
    return entry


def describe(card: str, orientation: str) -> dict:
    """给模型看的单张牌义：只给关键词，不给整段解释（解释留给解读层）。"""
    item = MEANINGS.get(card)
    if item is None:
        return {"card": card, "orientation": orientation, "keywords": [],
                "note": "牌义表缺失：不得自行编造牌义"}
    key = "reversed" if orientation == "逆位" else "upright"
    out = {
        "card": card,
        "orientation": orientation,
        "arcana": item["arcana"],
        "suit": item["suit"],
        "element": item["element"],
        "keywords": list(item[key]),
        # 出处层随牌义一起走：上层要能说"这张来自 Waite 1911 / 这张是我们写的"。
        # 缺牌时不给这一键——没有牌义就没有出处，留空串会被读成"有出处但没填"。
        "source": item["source"],
    }
    # 宫廷牌没有数序，就干脆不给 number 键：留 null 会被写成「第 null 号」
    if "number" in item:
        out["number"] = item["number"]
    if "court" in item:
        out["court"] = item["court"]
    return out


def coverage() -> dict:
    """自检用：78 张是否齐、有没有重复或空关键词、出处层怎么分。"""
    cards = list(draw.CARDS)
    empty = [c for c in cards if not (MEANINGS[c]["upright"] and MEANINGS[c]["reversed"])]
    by_source = {s: 0 for s in sorted(SOURCES)}
    for item in MEANINGS.values():
        by_source[item["source"]] += 1
    return {"total": len(cards), "described": len(MEANINGS), "empty": empty,
            "by_source": by_source,
            "self_authored": sorted(_SELF_CARDS)}
