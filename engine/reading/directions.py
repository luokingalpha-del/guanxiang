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
"""

from __future__ import annotations

DIRECTIONS: dict[str, list[dict[str, str]]] = {
    "overall": [
        {"id": "O1", "question": "这张盘的主轴是什么（一句话）",
         "fields": "命宫主星 + 日主 + 格局", "anti": "你是一个很有想法的人"},
        {"id": "O2", "question": "最强的资源和最紧的约束各是什么",
         "fields": "喜用/忌 + 三方四正", "anti": "你有优势也有短板"},
        {"id": "O3", "question": "什么阶段顺、什么阶段卡",
         "fields": "大运 + 流年", "anti": "近几年会有变化"},
        {"id": "O4", "question": "两套盘是否互证（一致或分歧各一句）",
         "fields": "八字与紫微各自的结论", "anti": "只讲一套盘"},
        {"id": "O5", "question": "最该防的一件事",
         "fields": "忌神 + 煞星落宫", "anti": "注意健康"},
    ],
    "career": [
        {"id": "C1", "question": "位置从哪来：考试、人情、作品还是资历",
         "fields": "官禄宫主星 + 正官/七杀 + 格局", "anti": "你适合稳定平台"},
        {"id": "C2", "question": "谁评价你、按什么评价",
         "fields": "官禄宫 + 正官 + 大运", "anti": "领导会看到你的努力"},
        {"id": "C3", "question": "能调动什么资源（人、钱、信息）",
         "fields": "财帛宫 + 迁移宫 + 财星", "anti": "你人脉不错"},
        {"id": "C4", "question": "什么情况下会顶牛或卡住",
         "fields": "伤官见官 / 七杀无制 / 官禄空宫", "anti": "要注意人际关系"},
        {"id": "C5", "question": "下一步最该补的是什么",
         "fields": "大运 + 官禄宫 + 忌神", "anti": "提升专业能力"},
        {"id": "C6", "question": "适合什么组织形态（大机构/小团队/自己干）",
         "fields": "官禄宫 + 迁移宫 + 命宫", "anti": "你适合自由职业"},
    ],
    "love": [
        {"id": "L1", "question": "怎么靠近：先观察还是先行动",
         "fields": "夫妻宫主星 + 日支", "anti": "你比较慢热"},
        {"id": "L2", "question": "怎么确认：要公开还是要默契",
         "fields": "太阳/太阴 + 化禄 + 夫妻宫", "anti": "你需要安全感"},
        {"id": "L3", "question": "冲突从哪来：说法、距离还是期待",
         "fields": "巨门 / 七杀 / 刑冲", "anti": "你们要多沟通"},
        {"id": "L4", "question": "长期靠什么维系",
         "fields": "夫妻宫 + 财官 + 日支", "anti": "感情需要经营"},
        {"id": "L5", "question": "什么阶段容易出问题",
         "fields": "流年 + 大运 + 夫妻宫", "anti": "某年会分手"},
        {"id": "L6", "question": "关系里最容易被误读的是什么",
         "fields": "夫妻宫 + 巨门/太阳 + 日支", "anti": "你会遇到一个温柔的人"},
    ],
    "money": [
        {"id": "M1", "question": "钱从哪进：固定入口还是单次爆发",
         "fields": "正财/偏财 + 财帛宫", "anti": "你有财运"},
        {"id": "M2", "question": "怎么留住：现金、资产还是人情",
         "fields": "田宅宫 + 禄存 + 太阴", "anti": "要学会理财"},
        {"id": "M3", "question": "什么情况下漏",
         "fields": "化忌 + 劫空 + 偏财过旺", "anti": "注意破财"},
        {"id": "M4", "question": "该不该投、该不该借",
         "fields": "财帛宫 + 福德宫 + 忌神", "anti": "谨慎投资"},
        {"id": "M5", "question": "收入结构该往哪调",
         "fields": "正财 vs 偏财 + 事业宫", "anti": "多找副业"},
        {"id": "M6", "question": "大额支出/决策要通过哪些条件",
         "fields": "财帛宫 + 福德宫 + 忌神", "anti": "明年适合买房"},
    ],
    "academic": [
        {"id": "A1", "question": "怎么吸收：先框架还是先细节",
         "fields": "印星 + 文昌 + 命宫", "anti": "你学习能力强"},
        {"id": "A2", "question": "怎么输出：说、写还是做",
         "fields": "食伤 + 文曲", "anti": "多练习就好"},
        {"id": "A3", "question": "卡在哪：看不懂、记不住还是不想开始",
         "fields": "印被克 / 文昌落陷 / 忌神", "anti": "你不够努力"},
        {"id": "A4", "question": "适合什么学习形式（课堂/自学/交换）",
         "fields": "迁移宫 + 第九宫 + 文昌", "anti": "报个班就好了"},
        {"id": "A5", "question": "遇到考试/评估这类任务时，最稳的准备方式",
         "fields": "印星 + 文昌 + 流年（只讲方式，不判成败）", "anti": "一定能考上"},
    ],
    "study": [
        {"id": "S1", "question": "靠什么长出新东西",
         "fields": "食伤 + 迁移 + 驿马", "anti": "多读书"},
        {"id": "S2", "question": "什么环境能长",
         "fields": "迁移宫 + 第九宫", "anti": "换个环境就好了"},
        {"id": "S3", "question": "什么会让人停住",
         "fields": "地空 / 陀罗 / 自刑", "anti": "你太懒了"},
        {"id": "S4", "question": "什么时候适合换场",
         "fields": "大运 + 流年 + 迁移", "anti": "明年适合辞职"},
        {"id": "S5", "question": "最该放掉什么",
         "fields": "福德宫 + 耗泄", "anti": "学会放下"},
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


def _tokens(question: str) -> set[str]:
    parts = [part.strip() for part in question.replace("（", "：").replace("）", "：")
             .replace("/", "：").replace("、", "：").replace("，", "：").split("：")]
    tokens: set[str] = set()
    for part in parts:
        for piece in part.split():
            if len(piece) >= 2 and piece not in _STOP:
                tokens.add(piece)
    return tokens


def match_question(title: str, focus: str | None) -> str | None:
    """这张卡的标题回答的是哪一条问题？对不上返回 None。

    匹配规则刻意宽松：标题里出现该问题任一关键词就算对上。它要抓的是
    "这张卡根本没在答本方向的问题"（比如事业方向冒出一张纯性格卡），
    而不是替写手判措辞好坏。
    """
    text = (title or "").strip()
    if not text:
        return None
    for item in questions_for(focus):
        keys = item.get("keys") or _tokens(item["question"])
        if any(key in text for key in keys):
            return item["id"]
    return None


def cross_repeat(by_focus: dict[str, list[str]]) -> list[tuple[str, str, list[str]]]:
    """跨方向重复检测：同一个标题（或同一句断语）出现在 ≥2 个方向。

    返回 [(标题, 断语, 出现在哪些方向)]。只做统计，不改内容——
    它是"六个方向一个味"的回归探针。
    """
    seen: dict[str, list[str]] = {}
    for focus, titles in by_focus.items():
        for title in titles:
            head, _, tail = (title or "").partition("：")
            key = (head.strip(), tail.strip())
            if not key[0]:
                continue
            seen.setdefault(f"{key[0]}｜{key[1]}", []).append(focus)
    return [(key.split("｜")[0], key.split("｜")[1], focuses)
            for key, focuses in seen.items() if len(set(focuses)) >= 2]
