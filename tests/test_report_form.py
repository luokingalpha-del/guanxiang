# -*- coding: utf-8 -*-
"""报告形态检查（P5-24）：口径落成代码，金样板与反证都在这。

## 为什么每条规则都要有反证

`lint_body()` 的价值全在"它真的会报"上。一条永远返回空列表的检查器看起来最乖，
而且不会有任何测试失败——所以每条规则都必须配一个**只坏这一条**的样例，
证明它是这条规则报的，不是别的规则顺手报的。

## 金样板为什么长这样

照用户给的参考形态写：每节一句读法交代 + 分点 + 术语加粗紧跟解释 + 并列对照。
它是**形态**样板，不是内容样板——里面的干支值真假不重要，重要的是排布方式。
"""
from __future__ import annotations

import pytest

from engine.reading.form import lint_body
from engine.reading.prompt_builder import load_system_prompt

GOLDEN = """## 0. 总览

日主乙木，生于巳月；月令火旺，日主偏弱。

## 1. 四柱盘面

| 柱位 | 干支 | 十神 | 藏干 |
|---|---|---|---|
| 年 | 丙子 | 正官 | 癸 |
| 月 | 癸巳 | 偏印 | 丙庚戊 |

## 2. 日主与格局

这一节回答"这个盘靠什么立住"，所以先看月令再看扶抑。

- 日主乙木生在巳月，月令当令的是火不是木，所以取扶抑看帮扶与耗泄[八字.月令.地支=巳]
- 帮扶合计 1.05、耗泄 -5.15，两相比较偏弱[八字.日主.强弱=偏弱]
- 格局候选取**正官**：就是月令里有官星透出、且不被冲克的取法[八字.格局.选定=正官]

## 3. 喜用与忌

这一节给的是"往哪个方向使力"，不是"哪个方向一定好"。

- 喜水木：**印比**指的是生扶日主的那一边，所以先取生扶[八字.喜用.喜=水木]
- 忌火土：耗泄一边已经过重，再添就是雪上加霜[八字.喜用.忌=火土]

## 4. 十神配置与生活维度

同一颗星在事业与在关系里表现不同，所以分开写。

- 事业：正官透出，靠职责与身份定位，模糊地带会反复确认边界[八字.时柱.天干十神=偏印]
- 关系：日支坐七杀，互动里更容易先感到压力[八字.日柱.天干十神=七杀]

## 5. 大运与流年

- 当前这步运走的是**乙酉**：就是与日柱同干、地支为酉的那步运[八字.大运.当前.干支=乙酉]
- 与上一步相比：上一步偏静，这一步偏动，差别在地支从合转冲

## 6. 四柱关系与神煞

神煞只作补充，主结论由上面几节的十神与格局支撑。

- 日支与年支六合，成对关系落在两柱上[八字.关系.六合=巳申]
- 桃花落在年支，只是色彩，不是结论[八字.神煞.桃花=年支子]

## 7. 三条具体建议

1. 本周三 20:00 前，把想说的抱怨改写成一句具体请求发出去，然后记录对方 24 小时内是否回复。
2. 本月第 2 周，把一件拖延的事拆成三步写下来，每步不超过 30 分钟。

## 8. 待补充信息与不可用结论

无。

## 9. 口径与依据

四条规则来自本仓知识库，分歧已标注。
"""


def _codes(text: str) -> list[str]:
    return sorted({problem["code"] for problem in lint_body(text)})


class TestGolden:
    def test_golden_sample_is_clean(self):
        assert lint_body(GOLDEN) == [], [p["detail"] for p in lint_body(GOLDEN)]

    def test_every_problem_is_advisory(self):
        # 一坨没有分节的字：只该报"节太少"，但报出来的每条都必须是 advisory
        wall = "日主乙木，生于巳月。月令火旺。日主偏弱。所以要取生扶。喜水木，忌火土。"
        problems = lint_body(wall)
        assert problems, "构造失败：一坨字应当报问题"
        assert all(p["severity"] == "advisory" for p in problems)
        assert all(p["kind"] == "form" and p["detail"] for p in problems)


class TestFalsification:
    def test_wall_of_text_has_no_sections(self):
        wall = "日主乙木，生于巳月。月令火旺。日主偏弱。所以要取生扶。喜水木，忌火土。"
        assert "too_few_sections" in _codes(wall)

    def test_section_without_bullets(self):
        text = GOLDEN.replace(
            "- 当前这步运走的是**乙酉**：就是与日柱同干、地支为酉的那步运[八字.大运.当前.干支=乙酉]\n"
            "- 与上一步相比：上一步偏静，这一步偏动，差别在地支从合转冲",
            "这一步运不错，下一步也不错，总体还行，可以继续努力。")
        assert "section_without_bullets" in _codes(text)

    def test_bullet_that_packs_three_things(self):
        long_bullet = "- " + "这件事要分三层来看，第一层是时间，第二层是动作，第三层是可观察结果，" * 3
        assert "bullet_too_long" in _codes(GOLDEN + "\n## 10. 补充\n\n" + long_bullet)

    def test_bold_without_explanation(self):
        text = GOLDEN.replace(
            "- 喜水木：**印比**指的是生扶日主的那一边，所以先取生扶[八字.喜用.喜=水木]",
            "- 喜水木：**印比**要先取[八字.喜用.喜=水木]")
        # 这一行的下文没有解释词；跨行窗口会让下一行的「就是」替它打掩护，
        # 所以检查器只读同一行（见 form.py 里那段注释）
        assert "bold_without_explanation" in _codes(text)

    def test_too_many_bold(self):
        text = GOLDEN.replace("## 9. 口径与依据",
                              "- **甲**就是甲，**乙**就是乙，**丙**就是丙，**丁**就是丁\n"
                              "- **戊**就是戊，**己**就是己，**庚**就是庚，**辛**就是辛\n"
                              "## 9. 口径与依据")
        assert "too_many_bold" in _codes(text)

    def test_emoji_in_body(self):
        text = GOLDEN.replace("日主乙木，生于巳月；月令火旺，日主偏弱。",
                              "日主乙木，生于巳月🔆；月令火旺，日主偏弱。")
        assert "emoji_in_body" in _codes(text)

    def test_emoji_on_heading_is_allowed(self):
        text = GOLDEN.replace("## 3. 喜用与忌", "## 💧 3. 喜用与忌")
        assert "emoji_in_body" not in _codes(text)


class TestPromptCarriesTheRules:
    """形态纪律必须真的在提示词里，而且是**每个体系都加载**的那一份。"""

    @pytest.mark.parametrize("kind", ["bazi", "ziwei", "astro", "tarot", "fusion"])
    def test_every_system_prompt_gets_the_form_section(self, kind):
        # `load_system_prompt` 收的是**文件名**，不是体系名：它自己负责拼上共用语气规则
        prompt = load_system_prompt(f"{kind}_system.md")
        assert "形态：让读者能扫读" in prompt, f"{kind} 的提示词里没有形态纪律"
        for phrase in ("分点", "加粗", "白话解释", "emoji"):
            assert phrase in prompt, (kind, phrase)

    def test_the_rules_name_the_checker(self):
        """提示词里点名检查器，模型才知道这些不是建议。"""
        assert "engine/reading/form.py" in load_system_prompt("bazi_system.md")


class TestMetaOpeners:
    """元话语限量（P5-26）：开头交代一次读法够用，十节十句导语就是十句套话。"""

    def test_two_openers_are_tolerated(self):
        assert "too_many_meta_openers" not in _codes(
            "这一节先看月令。\n接下来看大运。")

    def test_three_openers_are_flagged(self):
        assert "too_many_meta_openers" in _codes(
            "这一节先看月令。\n接下来看大运。\n总的来说要平衡。")

    def test_the_golden_sample_opens_each_section_with_a_judgement(self):
        """金样板里有两处导语（都在阈值内）；这条测试是提醒：再往里加导语就会红。"""
        assert "too_many_meta_openers" not in _codes(GOLDEN)
