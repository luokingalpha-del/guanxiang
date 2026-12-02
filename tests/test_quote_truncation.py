# -*- coding: utf-8 -*-
"""`quote_truncation`：原文被引了前半句、后半句没了。

## 为什么必须钉住

P5-39 采样（8016 端口那批，落盘在 `_tools/_scratch/p539/r3_tarot_t1_跳槽.md` 第 2 行）
里，正文写：

    未来位星币四正位，原文说的是 the surety of possessions, cleaving to that which one has

而 `engine/tarot/data/waite-quotes.json` 里星币四的整句是：

    The surety of possessions, cleaving to that which one has, gift, legacy, inheritance.

前半句逐字对，`gift, legacy, inheritance` 整段没了。`_quote_hit` 在这一对上返回
**True**（连续对上 46/68 字，0.68 ≥ `QUOTE_RATIO`），所以 `quote:not_verbatim`
安安静静地放过它——它判的是"有没有引"，这一段确实引了。读者读到的是一句没有谓语的
残句，判据却满意。这条测试钉的就是这一格。

## 最难的邻居：选引不是掐断

"引前半句 + 写自己的话 + 再引后半句"在字面上与真截断只差**后面那半句还在不在**。
所以下面第 5 组是 `None`、第 6 组是 dict，两组用的是同一段正文，只删掉了后半句的引文。
判据分不清"挑着引"和"掐断"就等于逐条误报，而逐条误报会让这条判据被关掉。

## 这份测试钉的六件事

1. 真截断要报出来（真样本原文与正文都按原样贴）；
2. 逐字引全了不报；
3. 标点差异不报（断句是排版）；
4. 短段不报（含被砍掉的尾巴短于下限的已知漏报）；
5. 选引不报；
6. 把选引改回掐断要报——这个方向才是判据真正容易失效的地方。
"""

from __future__ import annotations

import pytest

from engine.reading.quote_match import (QUOTE_MIN_CHARS, QUOTE_RATIO,
                                        QUOTE_SHORT_CHARS, QUOTE_SHORT_TAIL, _compact,
                                        _longest_common_run, _quote_hit, _raw_prefix_end,
                                        quote_truncation)

# ── 真样本：账里的原文与正文里的那一句，都按原样贴 ────────────────────────
#
# 原文逐字取自 `engine/tarot/data/waite-quotes.json` › 星币四（`tests` 里用
# `engine.tarot.reference.quote_coordinate("星币四")["quote"]` 对过，见本文件末尾）。
PENTACLES_FOUR = ("The surety of possessions, cleaving to that which one has, "
                  "gift, legacy, inheritance.")
FIRST_HALF = "The surety of possessions, cleaving to that which one has"
SECOND_HALF = "gift, legacy, inheritance"

# 真截断的正文：`_tools/_scratch/p539/r3_tarot_t1_跳槽.md` 第 2 行，未来位那一句。
# 注意写手把原文的 `The` 写成了 `the`（大小写差异），引文照样要判得出来。
TRUNCATED = ("未来位星币四正位，原文说的是 the surety of possessions, cleaving to that "
             "which one has[塔罗.位置.未来.牌=星币四]，趋势偏向守住已有而非放手一搏。")

# 选引：同一段正文，但在锚点之后**又引了原文的后半句**（中间是写手自己的话）。
# `_SELECTED_HEAD` 是两组的公共开头：下面那两条正文只差"后半句还在不在"。
_SELECTED_HEAD = ("未来位星币四正位，原文前半句「the surety of possessions, cleaving to that "
                  "which one has」说的是守住已有[塔罗.位置.未来.牌=星币四]；")
SELECTED = _SELECTED_HEAD + f"后半句「{SECOND_HALF}」说的是馈赠与遗产，搁在你这儿就是能接住的那笔家底。"

# 掐断：把上面那段的第二次引文删掉，其余一字不动。
CUT_AFTER_FIRST_HALF = _SELECTED_HEAD + "搁在你这儿就是能接住的那笔家底。"

# 引全了的正文（P5-39 那份样本被重写之后的定稿就是这么写的，见 `*.all.md` 末段）。
FULL_QUOTE = ("未来位星币四正位，原句「The surety of possessions, cleaving to that which one "
              "has, gift, legacy, inheritance.」——守住已有、偏向保守。")


def _tail_run(body: str) -> int:
    """正文与被砍掉那截之间最长的连续公共段——闸门 4 量到的就是它。"""
    covered = len(_compact(PENTACLES_FOUR)) - len(_compact(SECOND_HALF))
    tail = _compact(PENTACLES_FOUR)[covered:]
    return _longest_common_run(tail, _compact(body))


# ── 1. 真截断 → 报 ────────────────────────────────────────────────────────
class TestTheRealSampleIsCaught:
    def test_the_p5_39_sample_is_caught(self):
        """真样本：引了前半句、`gift, legacy, inheritance` 没了。"""
        hit = quote_truncation(PENTACLES_FOUR, TRUNCATED)
        assert hit is not None, "这条真样本正是判据存在的理由"
        assert hit["source"] == PENTACLES_FOUR
        assert hit["quoted"] == FIRST_HALF
        assert hit["tail"] == ", " + SECOND_HALF + "."
        assert hit["quoted_chars"] == len(_compact(FIRST_HALF)) == 47
        assert hit["tail_chars"] == len(_compact(SECOND_HALF)) == 21
        assert hit["ratio"] == pytest.approx(47 / 68, abs=1e-3)

    def test_the_message_can_say_which_half_is_missing(self):
        """返回里那两截要能拼回原文：报出来的人一眼看出砍的是哪半句。"""
        hit = quote_truncation(PENTACLES_FOUR, TRUNCATED)
        assert hit["quoted"] + hit["tail"] == PENTACLES_FOUR
        assert hit["quoted"].startswith("The surety")
        assert hit["tail"].endswith("inheritance.")

    def test_slack_in_the_ledger_is_not_the_problem(self):
        """前提：**旧判据在这一对上是通过的**——所以这不是"没引"，是"没引全"。"""
        assert _quote_hit(PENTACLES_FOUR, TRUNCATED)[0] is True
        assert _longest_common_run(_compact(PENTACLES_FOUR),
                                   _compact(TRUNCATED)) >= 0.6 * len(_compact(PENTACLES_FOUR))

    def test_the_literal_copied_here_is_the_ledger_literal(self):
        """上面那个字符串不是手打的：与引文账逐字相等，字符一变就红。"""
        from engine.tarot.reference import quote_coordinate

        assert quote_coordinate("星币四")["quote"] == PENTACLES_FOUR


# ── 2. 引全了 → 不报 ──────────────────────────────────────────────────────
class TestFullQuoteIsNotJudged:
    def test_the_rewritten_sample_is_quiet(self):
        """同一份样本重写之后把整句抄全了（真文件 `r3_tarot_t1_跳槽.all.md` 末段）。"""
        assert _quote_hit(PENTACLES_FOUR, FULL_QUOTE)[0] is True
        assert quote_truncation(PENTACLES_FOUR, FULL_QUOTE) is None

    def test_a_bare_full_quote_is_quiet(self):
        assert quote_truncation(PENTACLES_FOUR, PENTACLES_FOUR) is None

    def test_one_extra_word_after_the_quote_does_not_make_it_a_truncation(self):
        """引全了、后面再写写手自己的话，不算——判据只看原文有没有被抄完。"""
        body = f"原句「{PENTACLES_FOUR}」讲的是守住已有的确定收入。"
        assert quote_truncation(PENTACLES_FOUR, body) is None


# ── 3. 标点 / 空白差异 → 不报 ────────────────────────────────────────────
class TestPunctuationIsTypesetting:
    def test_commas_and_periods_do_not_matter(self):
        """断句是排版：逗号改空格、句末句号不写，仍然是同一句。"""
        body = ("原文 The surety of possessions cleaving to that which one has gift legacy "
                "inheritance —— 说的就是守着已经到手的那份。")
        assert _compact(body).find(_compact(PENTACLES_FOUR)) != -1, "前提：归一化后整句在正文里"
        assert quote_truncation(PENTACLES_FOUR, body) is None

    def test_full_width_punctuation_and_line_breaks_do_not_matter(self):
        body = "原句：「The surety of possessions，cleaving to that which one has，\n gift，legacy，inheritance。」"
        assert quote_truncation(PENTACLES_FOUR, body) is None

    def test_ascii_case_is_typesetting_too(self):
        """`The surety` 被写成 `the surety`：`_compact` 看见的是两个字符，掐断判据折掉。

        这一层折在 `_fold` 里（只服务"全不全"），既有判据的口径一个字没动——
        所以这里钉的是"旧口径没变、新口径多容忍一件排版差异"。
        """
        body = "原文 the surety of possessions cleaving to that which one has gift legacy inheritance。"
        assert _compact(body).find(_compact(PENTACLES_FOUR)) == -1, "旧口径按大小写比，看不见整句"
        assert quote_truncation(PENTACLES_FOUR, body) is None


# ── 4. 短段 → 不报 ───────────────────────────────────────────────────────
class TestShortSegmentsAreNotJudged:
    def test_a_source_shorter_than_the_floor_is_never_judged(self):
        """「利贞」2 字：短段只能"证明引过"，不能当"没引全"的证据。"""
        assert quote_truncation("利贞", "大壮卦辞「利贞」——该硬的时候硬。") is None

    def test_a_short_source_near_the_floor_is_never_judged(self):
        """坤卦卦辞 7 字（去标点），引前 4 字「元亨利牝」：仍然不报。

        `_quote_hit` 对短段要求**整段**出现，所以走不到掐断判定——短段不判这一条
        在两道闸门上都成立。
        """
        assert quote_truncation("元亨。利牝马之贞。", "原文说「元亨利牝」，顺着的都合适。") is None

    def test_a_tail_shorter_than_the_floor_is_a_known_miss(self):
        """**已知漏报，故意留着**：否卦卦辞 13 字，引 9 字、丢掉 4 字「大往小来」。

        `quote:not_verbatim` 会放过它（9/13 = 0.69 过线），本判据也放过它——
        **但 P5-45 之后理由变了**：不是因为尾巴只有 4 个字（短档门槛已降到 2），
        而是因为断点落在「，」上：停在句子边界 = **节选整句**，而契约禁的是"节选
        **半句**"（`prompts/theme_cards.md:192`）。这一截引文按原样在原文里查得到，
        所以不报；下面第 6 组那条只把断点挪半格（断在「君子|贞」之间），就报了。
        """
        guaci = "否之匪人，不利君子贞，大往小来。"
        body = "卦辞「否之匪人，不利君子贞」——眼下这一步不合适，硬撑没用。"
        assert len(_compact(guaci)) == 13
        assert _quote_hit(guaci, body)[0] is True, "前提：旧判据认它引过"
        assert len(_compact(guaci)) - len(_compact("否之匪人不利君子贞")) == 4
        # 前提：断点确实落在句读上（这是不报**唯一**的理由，不是"尾巴太短"）
        covered = len(_compact("否之匪人不利君子贞"))
        cut = guaci[_raw_prefix_end(guaci, covered)]
        assert cut == "，", cut
        assert quote_truncation(guaci, body) is None

    def test_a_mid_clause_cut_of_the_same_source_is_reported(self):
        """同一段原文，断点从「，」挪到「君子」中间 → 报。

        这是 P5-45 短档规则的对照：两段正文只差"少引了一个「贞」字"，一边不报
        一边报。分界线不是引用率（两边的引用率几乎一样），是**引文按原样在原文里
        能不能查到**——「否之匪人不利君子」查不到，「否之匪人不利君子贞」查得到。
        """
        guaci = "否之匪人，不利君子贞，大往小来。"
        clause_cut = "卦辞「否之匪人，不利君子贞」——眼下不合适。"
        mid_cut = "卦辞「否之匪人，不利君子」——眼下不合适。"
        assert quote_truncation(guaci, clause_cut) is None
        hit = quote_truncation(guaci, mid_cut)
        assert hit is not None
        assert hit["quoted"] == "否之匪人，不利君子"
        assert hit["tail"] == "贞，大往小来。"

    def test_a_mid_clause_cut_is_reported_even_if_the_tail_is_re_quoted(self):
        """短档的"选引"也豁免：写手后面又把那半句引了一遍 → 不报（闸门 4）。"""
        guaci = "否之匪人，不利君子贞，大往小来。"
        body = "卦辞「否之匪人，不利君子」……后半句「贞，大往小来」才是落点。"
        assert quote_truncation(guaci, body) is None

    def test_short_source_band_is_where_the_old_rule_was_blind(self):
        """坤卦辞 7 字：「元亨。利牝马之贞。」引 5 字「元亨。利牝马」= 掐断。

        旧口径在这一对上返回 `None`（尾巴 2 个字 < 6），P5-45 之后报。这个例子是
        P5-44 自己写下的漏报样本（docstring 的"已知漏报：原文短于约 15 字"）。
        """
        guaci = "元亨。利牝马之贞。"
        body = "原文说「元亨。利牝马」，顺着的都合适。"
        assert len(_compact(guaci)) == 7
        hit = quote_truncation(guaci, body)
        assert hit is not None
        assert hit["quoted"] == "元亨。利牝马"
        assert hit["tail"] == "之贞。"
        assert (hit["quoted_chars"], hit["tail_chars"]) == (5, 2)

    def test_the_same_short_source_at_a_clause_boundary_is_quiet(self):
        """坤卦辞只引前半句「元亨」：断点落在「。」上 → 节选整句，不报。"""
        guaci = "元亨。利牝马之贞。"
        assert quote_truncation(guaci, "原文说「元亨」，顺着的都合适。") is None

    def test_quoting_a_later_clause_is_not_a_prefix_and_not_judged(self):
        """契约允许只引其中一句（`gua_cards.md:59`）：引后半句、后面没有别的引文 → 不报。"""
        guaci = "否之匪人，不利君子贞，大往小来。"
        body = "卦辞「不利君子贞，大往小来」——硬撑没用，该退就退。"
        assert _quote_hit(guaci, body)[0] is True
        assert quote_truncation(guaci, body) is None

    def test_empty_inputs_are_quiet(self):
        assert quote_truncation("", TRUNCATED) is None
        assert quote_truncation(PENTACLES_FOUR, "") is None


# ── 5. 选引 → 不报 ───────────────────────────────────────────────────────
class TestSelectionIsNotTruncation:
    """引前半句、隔开写自己的话、再引后半句：这是**挑着引**，不是掐断。

    分界线不是"断点落在哪个标点上"，而是"断点之后原文还接上没接上"。真样本那一刀
    正好切在 `one has` 后面的逗号上，它仍然是掐断——所以标点边界不能当判据。
    """

    def test_quote_then_own_words_then_the_rest_is_quiet(self):
        assert _quote_hit(PENTACLES_FOUR, SELECTED)[0] is True, "前提：这是真的引了"
        assert _tail_run(SELECTED) >= QUOTE_MIN_CHARS, "前提：闸门 4 能看见后半句"
        assert quote_truncation(PENTACLES_FOUR, SELECTED) is None

    def test_an_explicit_ellipsis_is_quiet(self):
        """写手把"我省了"写在纸上（`……`）：读者看得见，不是掐。"""
        body = (f"原句「{FIRST_HALF}……{SECOND_HALF}」——说的是守住已有的确定收入。")
        assert quote_truncation(PENTACLES_FOUR, body) is None

    def test_the_same_words_in_the_other_order_are_quiet_too(self):
        """先把后半句放前面引、再引前半句：一样是"引了两截"，不是掐断。"""
        body = (f"先看「{SECOND_HALF}」，再看「{FIRST_HALF}」——两句合起来才是原句。")
        assert quote_truncation(PENTACLES_FOUR, body) is None


# ── 6. 反向：把选引改成掐断 → 报 ──────────────────────────────────────────
class TestCuttingTheSecondHalfIsCaught:
    """判据真正容易失效的方向：同一条正文，只删掉后半句的引文。

    这一段和上一段的 `SELECTED` 只差"后半句还在不在"——`None` 与 dict 的翻转就是
    "选引 vs 掐断"的全部内容。少了这一组，判据可以靠"永远报"或"永远不报"假绿。
    """

    def test_removing_the_second_quote_turns_it_into_a_truncation(self):
        assert _tail_run(CUT_AFTER_FIRST_HALF) < QUOTE_MIN_CHARS, "前提：后半句真的没了"
        hit = quote_truncation(PENTACLES_FOUR, CUT_AFTER_FIRST_HALF)
        assert hit is not None
        assert hit["quoted"] == FIRST_HALF
        assert hit["tail"] == ", " + SECOND_HALF + "."

    def test_the_pair_differs_only_in_the_second_quote(self):
        """把"选引"正文里的第二次引文抠掉，剩下的就该与掐断正文一致（钉住对照组）。"""
        assert SELECTED.replace(f"后半句「{SECOND_HALF}」说的是馈赠与遗产，", "") \
            == CUT_AFTER_FIRST_HALF


# ── 7. 两条判据互斥（合并进 not_verbatim 会自相矛盾） ──────────────────────
class TestItIsNotTheSameJudgmentAsNotVerbatim:
    @pytest.mark.parametrize("body", [TRUNCATED, SELECTED, CUT_AFTER_FIRST_HALF, FULL_QUOTE,
                                      "这一卦说的是先顺着来，别急着往前。"])
    def test_a_truncation_finding_always_means_it_was_quoted(self, body):
        """有截断 ⇒ 旧判据认为"引到了"。所以两条 finding 永远不会同时出现在一段上。"""
        hit = quote_truncation(PENTACLES_FOUR, body)
        if hit is not None:
            assert _quote_hit(PENTACLES_FOUR, body)[0] is True

    def test_a_rewrite_returns_nothing_because_it_is_another_kind(self):
        """一句没抄的正文：那是 `quote:not_verbatim` 的活，本判据必须闭嘴。"""
        body = "星币四说的是先守住手上那点东西，别急着换赛道。"
        assert _quote_hit(PENTACLES_FOUR, body)[0] is False
        assert quote_truncation(PENTACLES_FOUR, body) is None

    def test_it_is_still_the_same_normalization_floor(self):
        """两个数没被悄悄改：掐断判据沿用的是 `QUOTE_RATIO` / `QUOTE_MIN_CHARS`。"""
        assert (QUOTE_RATIO, QUOTE_MIN_CHARS) == (0.6, 6)
