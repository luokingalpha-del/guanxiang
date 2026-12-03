# -*- coding: utf-8 -*-
"""`LLMWriter` 三条路径的「跑通」回归：`stream()` / `rewrite()` / `answer()`。

## 为什么要这一组

P5-61 真跑：塔罗首份 `engine_error`，连着重试两次全崩（`_tools/_scratch/p561/server.err.log`
留下的是同一条栈：`llm_writer.py` 的 `rewrite()` 里 `UnboundLocalError: meta`）。
根因不在模型，而在 `rewrite()` 里 `meta: dict = {}` 写在
`build_messages(ctx, ..., metrics=meta)` **之后**——Python 因此把 `meta` 判成局部变量，
任何一次重写都在这一行抛 `UnboundLocalError`。e0842ee 已修（`meta` 提到调用之前）。

3693 条测试全绿也没拦住它，原因很具体：**没有一条测试调用过 `rewrite()`**。
既有测试要么只测 `build_messages` / `build_payload` 这类纯函数（不碰写手），
要么塞一个自己实现 `rewrite` 的假写手（`answer._close_segment` 的用例）——
真实现从头到尾没被执行过。这个 bug 只在「真 provider + 真 `LLMWriter` + 真走到重写」
三件事同时成立时出现，所以这里三条路径各补一条「能跑通」。

## 断言为什么不止于「没抛异常」

`meta` 是**出参**，两处往里写：`build_payload(metrics=meta)` 写 `judgment_cards`，
provider 写 `finish_reason`。所以 `last_meta` 同时有两个键 ⇔ 传出去的是同一个 dict。
这能抓住两类错，而不只是崩溃那一种：

1. `meta` 建在调用之后 → 直接 `UnboundLocalError`（本次 P0）；
2. 「修」成两个 dict：一个交给 `build_messages`、一个留给 `last_meta` → 不崩，
   但 metrics 静默丢失（比崩更难查）。第 2 类只有键值断言能抓。

重写那组还刻意让首轮的 `finish_reason` 是 `length`、重写是 `stop`：
如果 `rewrite()` 忘了重置 `last_meta`（沿用上一次的 dict），断言会读到 `length` 而红——
这样「`{}` 遗留」和「沿用上一轮」两种残留都能被发现。
"""

from __future__ import annotations

import pytest
from tests.fakes import FakeProvider

from engine.orchestrator.llm_writer import LLMWriter

# 塔罗首轮的 ctx 形状（P5-61 崩的就是这条路）：`kind` 决定判据卡顺序，
# `charts.tarot` 过 `TAROT_KEYS` 白名单裁一遍之后才发给模型。
# `knowledge` 故意放一条：这样 `build_payload(metrics=...)` 的
# `judgment_cards.total` 是 1 而不是 0，「出参真的被填过」才可断言。
def _ctx() -> dict:
    return {
        "kind": "tarot",
        "mode": "tarot",
        "user_text": "这个项目该不该接？",
        "today": "2026-12-03",
        "intent": {"action": "advice"},
        "secondary": [],
        "slots": {},
        "charts": {
            "tarot": {
                "draw": {"spread": "three", "cards": ["宝剑九", "愚者", "星币三"]},
                "positions": ["现在", "阻碍", "走向"],
                "analysis": {"reversed": 0, "major_ratio": 0.67},
                "texts": [],
                "knowledge": [{
                    "id": "tr.1",
                    "claim": "宝剑九讲的是夜里自己造出来的压力",
                    "evidence": {"text": "原典第 1 句", "book": "PKT"},
                    "origin": {"verdict": "弱支持", "grade": "原典部分支持"},
                }],
            }
        },
    }


FIRST = (
    "<<<结论>>>\n"
    "这单可以接，但要先把范围写死[塔罗.抽牌.现在=宝剑九]。\n\n"
    "<<<依据>>>\n"
    "宝剑九落在「现在」位：压力多半来自反复推演[塔罗.位置.现在=现在]。\n\n"
    "<<<建议>>>\n"
    "1. [本周内] 把交付边界写成三条（自检：数得出三条）\n"
)

REWRITTEN = "这单能不能接，取决于验收标准：谁签收、几天内交、改几次算完。"


class TestStreamRuns:
    """首轮：假 provider 吐带三段标记的文本，写手要真的切成三段。"""

    def test_stream_yields_verdict_reason_advice(self):
        writer = LLMWriter(FakeProvider([FIRST]))
        buckets: dict[str, str] = {}
        for seg, text in writer.stream(_ctx()):
            buckets[seg] = buckets.get(seg, "") + text
        # 键序即段落顺序；`SegmentParser` 允许标记被 chunk 切开（这里 chunk_size=7）
        assert list(buckets) == ["verdict", "reason", "advice"]
        assert "这单可以接" in buckets["verdict"]
        # 标记本身必须被吃掉，不能漏进正文
        assert "<<<" not in "".join(buckets.values())

    def test_stream_meta_is_filled_by_payload_and_provider(self):
        """`stream()` 把同一个 dict 交给 `build_messages` 与 provider，两处都得写进去。"""
        writer = LLMWriter(FakeProvider([FIRST]))
        assert list(writer.stream(_ctx())), "前提：首轮要真的产出内容"
        meta = writer.last_meta
        assert meta["finish_reason"] == "stop"
        assert meta["judgment_cards"]["total"] == 1


class TestRewriteRuns:
    """`rewrite()`：P5-61 崩掉的那条路——先跑首轮，只重写没通过自检的那一段。"""

    @pytest.fixture()
    def writer(self):
        # 首轮 finish_reason=length（被截断，因而需要重写），重写那次 stop：
        # 两个值不同，才能区分「这次的 meta」与「上一轮遗留的 meta」。
        writer = LLMWriter(FakeProvider([FIRST, REWRITTEN],
                                        finish_reasons=["length", "stop"]))
        # 真链路里 rewrite() 永远发生在 stream() 之后（`last_mode` 已被首轮改过）
        assert list(writer.stream(_ctx()))
        assert writer.last_meta["finish_reason"] == "length"
        return writer

    def test_rewrite_returns_the_new_text_instead_of_raising(self, writer):
        got = writer.rewrite("reason", "旧依据：压力来自反复推演。",
                             [{"reason": "这一段没有挂锚点"}], _ctx())
        assert got == REWRITTEN

    def test_rewrite_records_this_calls_metrics_in_last_meta(self, writer):
        before = writer.last_meta
        writer.rewrite("reason", "旧依据", [{"reason": "缺锚点"}], _ctx())
        meta = writer.last_meta
        assert meta is not before, "rewrite() 沿用了上一轮的 last_meta，没有换成本次的"
        assert meta["finish_reason"] == "stop", "provider 没收到 meta（或收到的不是这一份）"
        assert meta["judgment_cards"]["total"] == 1, "build_messages 的 metrics 出参没落到 last_meta"

    def test_rewrite_sends_the_previous_text_and_the_finding(self, writer):
        writer.rewrite("advice", "旧建议", [{"reason": "没有时间窗"}], _ctx())
        messages = writer.provider.calls[-1]["messages"]
        assert messages[-2] == ("assistant", "旧建议"), "重写要读上一版全文，不是只看 findings"
        assert "没有时间窗" in messages[-1][1]
        # 重写至少保留 2600 token 的地板（quick 档 2000 不够读完上一版再写）
        assert writer.provider.calls[-1]["max_tokens"] >= 2600


class TestAnswerRuns:
    """追问（`answer()`）：整段返回，不分三段——与 `stream()` 是两条路。"""

    def test_answer_returns_one_block(self):
        writer = LLMWriter(FakeProvider(["  今年 7 月中到 9 月中火土最旺。 "]))
        got = writer.answer({**_ctx(), "user_text": "今年哪几个月最要紧"})
        assert got == "今年 7 月中到 9 月中火土最旺。"

    def test_answer_meta_is_filled(self):
        writer = LLMWriter(FakeProvider(["今年火旺，先把长期的事启动起来。"]))
        writer.answer({**_ctx(), "user_text": "今年哪几个月最要紧"})
        meta = writer.last_meta
        assert meta["finish_reason"] == "stop"
        assert meta["judgment_cards"]["total"] == 1
