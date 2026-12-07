# -*- coding: utf-8 -*-
"""方向 = 一套必答问题（方案 R）。

为什么不用「topic 过滤器」：
六个方向如果只是从同一批规则里捞不同子集，捞不到的都被最大的「性格」池子补上，
于是同一句「伤官格：先想换个做法」在六个方向里反复出现——这是用户实测到的"同一个味"。

改法：方向先定"该问什么"，卡片再去回答那个问题。同一张「伤官格」在事业里回答
"位置从哪来"，在学业里回答"怎么吸收"，措辞自然不同。

三条硬规则（写在这里是为了让判据与提示词同源）：
1. 一张卡 = 一个方向问题；对不上就不出这张卡（判据 `focus:no_question`）。
2. 性格规则只作证据，不作卡片；唯一例外是整体方向的 O1。
3. 材料不足就少出卡（学业/成长允许只出 2 张），不拿性格凑。

写法要求：每条问题都要能落到具体字段上（`fields`）；写不出字段的问题等于新套话。
`anti` 是这条问题最容易滑向的空话，给写手看，也给评审看。
`keys` 是判据用的匹配词（P5-128）：写手可以改写措辞，所以不能拿问题原句去比——
实测拿整句比时，只有逐字抄问题标题的卡才算"答对了"，于是判据反而在奖励模板标题。
`keys` 取这条问题的显性名词与盘面词，不含评价性词；判据只看"标题里有没有本方向的
问题词"，不判好坏。
"""

from __future__ import annotations

import re

DIRECTIONS: dict[str, list[dict[str, str]]] = {
    "overall": [
        {"id": "O1", "question": "这张盘的主轴是什么（一句话）",
         "fields": "命宫主星 + 日主 + 格局",
         "keys": ("主轴", "底色", "坐命", "守命", "命宫", "格局"),
         "anti": "你是一个很有想法的人"},
        {"id": "O2", "question": "最强的资源和最紧的约束各是什么",
         "fields": "喜用/忌 + 三方四正",
         "keys": ("资源", "约束", "喜用", "身弱", "官杀"),
         "anti": "你有优势也有短板"},
        {"id": "O3", "question": "什么阶段顺、什么阶段卡",
         "fields": "大运 + 流年",
         "keys": ("阶段", "大运", "流年", "顺逆"),
         "anti": "近几年会有变化"},
        {"id": "O4", "question": "两套盘是否互证（一致或分歧各一句）",
         "fields": "八字与紫微各自的结论",
         "keys": ("互证", "两套盘", "分歧", "一致"),
         "anti": "只讲一套盘"},
        {"id": "O5", "question": "最该防的一件事",
         "fields": "忌神 + 煞星落宫",
         "keys": ("最该防", "要防", "煞星", "忌神", "风险"),
         "anti": "注意健康"},
    ],
    "career": [
        {"id": "C1", "question": "位置从哪来：考试、人情、作品还是资历",
         "fields": "官禄宫主星 + 正官/七杀 + 格局",
         "keys": ("位置", "从哪来", "考试", "人情", "作品", "资历"),
         "anti": "你适合稳定平台"},
        {"id": "C2", "question": "谁评价你、按什么评价",
         "fields": "官禄宫 + 正官 + 大运",
         "keys": ("打分", "评价", "谁在", "领导", "正官", "考核"),
         "anti": "领导会看到你的努力"},
        {"id": "C3", "question": "能调动什么资源（人、钱、信息）",
         "fields": "财帛宫 + 迁移宫 + 财星",
         "keys": ("资源", "调动", "人脉"),
         "anti": "你人脉不错"},
        {"id": "C4", "question": "什么情况下会顶牛或卡住",
         "fields": "伤官见官 / 七杀无制 / 官禄空宫",
         "keys": ("顶牛", "卡住", "撞", "伤官见官", "七杀", "空宫"),
         "anti": "要注意人际关系"},
        {"id": "C5", "question": "下一步最该补的是什么",
         "fields": "大运 + 官禄宫 + 忌神",
         "keys": ("下一步", "补什么", "补底气", "缺"),
         "anti": "提升专业能力"},
        {"id": "C6", "question": "适合什么组织形态（大机构/小团队/自己干）",
         "fields": "官禄宫 + 迁移宫 + 命宫",
         "keys": ("大机构", "小团队", "自己干", "组织形态"),
         "anti": "你适合自由职业"},
    ],
    "love": [
        {"id": "L1", "question": "怎么靠近：先观察还是先行动",
         "fields": "夫妻宫主星 + 日支",
         "keys": ("靠近", "观察", "主动"),
         "anti": "你比较慢热"},
        {"id": "L2", "question": "怎么确认：要公开还是要默契",
         "fields": "太阳/太阴 + 化禄 + 夫妻宫",
         "keys": ("确认", "公开", "默契", "化禄"),
         "anti": "你需要安全感"},
        {"id": "L3", "question": "冲突从哪来：说法、距离还是期待",
         "fields": "巨门 / 七杀 / 刑冲",
         "keys": ("冲突", "说法", "距离", "压力", "巨门", "刑冲"),
         "anti": "你们要多沟通"},
        {"id": "L4", "question": "长期靠什么维系",
         "fields": "夫妻宫 + 财官 + 日支",
         "keys": ("维系", "长期", "财官"),
         "anti": "感情需要经营"},
        {"id": "L5", "question": "什么阶段容易出问题",
         "fields": "流年 + 大运 + 夫妻宫",
         "keys": ("阶段", "流年", "大运", "出问题"),
         "anti": "某年会分手"},
        {"id": "L6", "question": "关系里最容易被误读的是什么",
         "fields": "夫妻宫 + 巨门/太阳 + 日支",
         "keys": ("误读", "误会", "被误解", "巨门"),
         "anti": "你会遇到一个温柔的人"},
    ],
    "money": [
        {"id": "M1", "question": "钱从哪进：固定入口还是单次爆发",
         "fields": "正财/偏财 + 财帛宫",
         "keys": ("钱从哪进", "入口", "正财", "偏财"),
         "anti": "你有财运"},
        {"id": "M2", "question": "怎么留住：现金、资产还是人情",
         "fields": "田宅宫 + 禄存 + 太阴",
         "keys": ("留住", "留存", "攒", "现金", "资产", "田宅", "禄存", "太阴"),
         "anti": "要学会理财"},
        {"id": "M3", "question": "什么情况下漏",
         "fields": "化忌 + 劫空 + 偏财过旺",
         "keys": ("漏", "破财", "化忌", "劫空"),
         "anti": "注意破财"},
        {"id": "M4", "question": "该不该投、该不该借",
         "fields": "财帛宫 + 福德宫 + 忌神",
         "keys": ("该不该投", "该不该借", "本金", "承重", "福德宫"),
         "anti": "谨慎投资"},
        {"id": "M5", "question": "收入结构该往哪调",
         "fields": "正财 vs 偏财 + 事业宫",
         "keys": ("收入结构", "副业", "事业宫"),
         "anti": "多找副业"},
        {"id": "M6", "question": "大额支出/决策要通过哪些条件",
         "fields": "财帛宫 + 福德宫 + 忌神",
         "keys": ("大额", "支出", "决策", "买房"),
         "anti": "明年适合买房"},
    ],
    "academic": [
        {"id": "A1", "question": "怎么吸收：先框架还是先细节",
         "fields": "印星 + 文昌 + 命宫",
         "keys": ("吸收", "框架", "细节", "印星"),
         "anti": "你学习能力强"},
        {"id": "A2", "question": "怎么输出：说、写还是做",
         "fields": "食伤 + 文曲",
         "keys": ("输出", "说出来", "写一遍", "食伤", "文曲"),
         "anti": "多练习就好"},
        {"id": "A3", "question": "卡在哪：看不懂、记不住还是不想开始",
         "fields": "印被克 / 文昌落陷 / 忌神",
         "keys": ("卡在哪", "卡在", "看不懂", "记不住", "记性", "不想开始", "坐不住", "落陷"),
         "anti": "你不够努力"},
        {"id": "A4", "question": "适合什么学习形式（课堂/自学/交换）",
         "fields": "迁移宫 + 第九宫 + 文昌",
         "keys": ("学习形式", "课堂", "自学", "交换", "同伴", "班上"),
         "anti": "报个班就好了"},
        {"id": "A5", "question": "遇到考试/评估这类任务时，最稳的准备方式",
         "fields": "印星 + 文昌 + 流年（只讲方式，不判成败）",
         "keys": ("真题", "模拟", "评估", "考前", "准备"),
         "anti": "一定能考上"},
    ],
    "study": [
        {"id": "S1", "question": "靠什么长出新东西",
         "fields": "食伤 + 迁移 + 驿马",
         "keys": ("长本事", "本事", "长出新东西", "做完", "做出", "食伤", "驿马"),
         "anti": "多读书"},
        {"id": "S2", "question": "什么环境能长",
         "fields": "迁移宫 + 第九宫",
         "keys": ("环境", "换地方", "迁移宫", "第九宫", "圈子", "参照物"),
         "anti": "换个环境就好了"},
        {"id": "S3", "question": "什么会让人停住",
         "fields": "地空 / 陀罗 / 自刑",
         "keys": ("停住", "迟迟", "不开工", "地空", "陀罗"),
         "anti": "你太懒了"},
        {"id": "S4", "question": "什么时候适合换场",
         "fields": "大运 + 流年 + 迁移",
         "keys": ("换场", "换工作", "跳槽", "大运", "流年", "搬迁"),
         "anti": "明年适合辞职"},
        {"id": "S5", "question": "最该放掉什么",
         "fields": "福德宫 + 耗泄",
         "keys": ("放掉", "放下", "舍", "耗泄", "福德宫"),
         "anti": "学会放下"},
    ],
}


def questions_for(focus: str | None) -> list[dict[str, str]]:
    """本方向的必答问题；未知方向返回空列表（宁可不问，也不瞎问）。"""
    return DIRECTIONS.get((focus or "").strip(), [])


def brief_for(focus: str | None) -> str:
    """给写手的提示词块：每个方向 5–6 条问题，一张卡回答一个。"""
    items = questions_for(focus)
    if not items:
        return ""
    lines = ["【本方向必答（一张卡回答一个，标题要能看出答的是哪条）】"]
    for item in items:
        lines.append(f"- {item['id']} {item['question']}（依据字段：{item['fields']}）")
    lines.append("【不许这么答】" + "；".join(item["anti"] for item in items[:3]))
    return "\n".join(lines)


# 判断"这张卡答的是哪一条"时忽略的词：它们几乎出现在每个问题里，拿来做匹配会全中。
_STOP = {"什么", "怎么", "哪些", "是否", "一个", "这张", "一条", "时候", "情况"}
# 没有写 `keys` 的旧问题走兜底切词：把问句里的疑问词切开，剩下的才是可比的实词。
_SPLIT = re.compile(r"什么|怎么|哪些|是否|还是")


def _tokens(question: str) -> set[str]:
    parts = [part.strip() for part in question.replace("（", "：").replace("）", "：")
             .replace("/", "：").replace("、", "：").replace("，", "：").split("：")]
    tokens: set[str] = set()
    for part in parts:
        for piece in part.split():
            if len(piece) < 2 or piece in _STOP:
                continue
            tokens.add(piece)
            for sub in _SPLIT.split(piece):
                sub = sub.strip()
                if len(sub) >= 2 and sub not in _STOP:
                    tokens.add(sub)
    return tokens


def match_question(title: str, focus: str | None) -> str | None:
    """这张卡的标题回答的是哪一条问题？对不上返回 None。

    匹配规则刻意宽松：标题里出现该问题任一 `keys` 就算对上；同时踩到多条时，
    **命中词更多、更长的那条优先**（避免「夫妻宫…化禄」被判成 L1 而不是 L2）。
    它要抓的是"这张卡根本没在答本方向的问题"（比如事业方向冒出一张纯性格卡），
    而不是替写手判措辞好坏——所以比的是问题里的显性词，不是问题原句。
    """
    text = (title or "").strip()
    if not text:
        return None
    best_id: str | None = None
    best_score = (0, 0)
    for item in questions_for(focus):
        keys = item.get("keys") or _tokens(item["question"])
        hits = [key for key in keys if key in text]
        if not hits:
            continue
        # 命中越多、命中词越长越具体：一个标题同时踩到两条问题时，取更具体的那条，
        # 不是先到先得（P5-128 实测：按顺序比会把「夫妻宫太阳化禄」判成 L1 而不是 L2）。
        score = (len(hits), max(len(key) for key in hits))
        if score > best_score:
            best_id, best_score = item["id"], score
    return best_id


def question_for(title: str, focus: str | None) -> dict[str, str] | None:
    """标题对应的那条问题（id + 原问题）；对不上返回 None。

    与 `match_question` 同一套匹配，只多返回问题原文——卡片事件与落库都要带它，
    读者/审计才能复算"这张卡答的是哪一条"，而不是只有一句布尔。
    """
    qid = match_question(title, focus)
    if not qid:
        return None
    for item in questions_for(focus):
        if item["id"] == qid:
            return item
    return None


def cross_repeat(by_focus: dict[str, list[str]]) -> list[tuple[str, str, list[str]]]:
    """跨方向重复检测：**同一个主语**出现在 ≥2 个方向。

    主语 = 标题冒号前那一段（"乙酉大运：…" 的主语是「乙酉大运」）。为什么按主语
    而不是整条标题：实测同一张盘里 overall 与 study 各有一张「乙酉大运」，
    断语不同但读者看到的是"同一个东西又讲了一遍"——按整句比会漏掉它（P5-128）。

    返回 [(主语, 该主语第一次出现的断语, 出现在哪些方向)]。只做统计，不改内容。
    """
    tails: dict[str, str] = {}          # 主语 → 第一次出现的断语
    by_head: dict[str, list[str]] = {}  # 主语 → 出现在哪些方向
    for focus, titles in by_focus.items():
        for title in titles:
            head, _, tail = (title or "").partition("：")
            head = head.strip()
            if not head:
                continue
            by_head.setdefault(head, []).append(focus)
            if tail.strip():
                tails.setdefault(head, tail.strip())
    return [(head, tails.get(head, ""), focuses)
            for head, focuses in by_head.items() if len(set(focuses)) >= 2]
