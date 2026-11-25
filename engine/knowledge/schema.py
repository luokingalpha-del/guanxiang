"""知识库条目的数据形状。

这一层的定位：**引擎算完盘之后，把"这颗星落在这一宫、按通行说法意味着什么"查成结构化条目**，
让模型做接线，而不是凭记忆回忆。所以它和 `engine/reading/prompts/*.md` 不是一回事——
提示词是写给模型的规矩，这里是喂给模型的数据。

一条规则必须同时具备四样东西，缺一样就不许进表（`tests/test_knowledge.py` 会逐条查）：

1. `when`：**结构化条件**，由代码对 chart_json 求值。不许写成自然语言让模型自己判断——
   那样"命中"就变成模型的口头功夫，也就无法复核。
2. `claim`：一句结构判断。写倾向与代价，不写吉凶宿命（"你会破财"这类一律不合格）。
3. `counter`：这条断语的**反例/失效条件**。没有反例的命理句子都是巴纳姆，
   而巴纳姆正是本项目明令禁止的东西。反例必须写成"什么情况下这条不成立"。
4. `citation`：依据。**这是最容易造假的一栏**，所以它自带 `verified` 字段，
   且 `level` 只有三档（见下），任何一档都不允许在报告里被说成"典籍原文"。

关于依据分档（不要美化）：

- `口诀`：可以用来推表的短句（如天乙贵人「甲戊庚牛羊」）。表是由它推出来的，可复现。
- `通行说法`：命理界的通行解释，**我知道有这本书这么说，但没有核过影印原文**。
- `本工具推演`：我们自己的结构推理（例如"命宫空宫借对宫"），古籍未必这么讲。

`verified=False` 是诚实标注，不是缺陷：把没核过的写成核过的，才是缺陷。
"""

from __future__ import annotations

from dataclasses import dataclass, field

# 依据强度：只有这三档，新增档位要先想清楚它和现有三档的区别
LEVEL_MNEMONIC = "口诀"
LEVEL_COMMON = "通行说法"
LEVEL_DERIVED = "本工具推演"
LEVELS = (LEVEL_MNEMONIC, LEVEL_COMMON, LEVEL_DERIVED)

# 断语强度：主证＝可以支撑一段结论；旁证＝只能做补充（提示词里已按这条写死）
STRENGTH_MAIN = "主证"
STRENGTH_CORROBORATE = "旁证"
STRENGTHS = (STRENGTH_MAIN, STRENGTH_CORROBORATE)


@dataclass(frozen=True)
class Citation:
    """依据。`text` 是能复现的那句话；`book` 是可归的书名，不带卷次（带卷次就要核过）。"""

    level: str
    text: str
    book: str = ""
    verified: bool = False

    def to_dict(self) -> dict:
        return {
            "level": self.level,
            "text": self.text,
            "book": self.book,
            "verified": self.verified,
        }


@dataclass(frozen=True)
class Rule:
    """一条知识条目。`when` 是谓词列表，全部满足才算命中。"""

    id: str
    system: str                      # ziwei / bazi
    when: tuple[tuple, ...]
    claim: str
    counter: str
    citation: Citation
    strength: str = STRENGTH_CORROBORATE
    topic: str = ""                  # 性格/事业/财务/关系/健康/表达……用于分段
    tags: tuple[str, ...] = field(default=())

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "claim": self.claim,
            "strength": self.strength,
            "topic": self.topic,
            "evidence": self.citation.to_dict(),
            "counter": self.counter,
            "when": [list(pred) for pred in self.when],
        }