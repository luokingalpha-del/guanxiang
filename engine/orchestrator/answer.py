"""三段式答案的生成循环（流式 + 逐段验收 + 失败段重写）。

**这是唯一一份**：对话框流程和"选择式"流程都调它。
先前这段逻辑长在 `machine.py` 里，产品形态改成"选择+推荐"后如果照抄一份，
两边的校验行为迟早会漂移——所以把它抽出来，让两条路径共用同一套判据。
"""

from __future__ import annotations

from typing import Iterator

from engine.common.errors import EngineUnavailableError, describe
from engine.orchestrator import events as ev
from engine.orchestrator.segment_check import check_segment, parse_suggestions, summarize


class _Flag:
    """降级标记。用可变对象在生成器之间传，避免把 `nonlocal` 玩成状态机。"""

    __slots__ = ("value",)

    def __init__(self) -> None:
        self.value = False


def stream_answer(writer, ctx: dict, *, charts: dict | None = None,
                  tier=None) -> Iterator[ev.Event]:
    """边流边校验。生成器**返回值**是 `(全文, 是否降级)`，用 `yield from` 接。

    只在一个时刻校验：**段切换的时候**。逐 token 校验判断不了"这句话有没有用到锚点值"，
    等全文又违背流式的意义——段是这两种极端之间唯一可用的粒度。
    """
    charts = charts if charts is not None else (ctx.get("charts") or {})
    flag = _Flag()
    buffers: dict[str, str] = {}
    current: str | None = None

    try:
        for seg, chunk in writer.stream(ctx):
            if not chunk:
                continue
            if current is None:
                current = seg
                buffers.setdefault(seg, "")
            elif seg != current:
                yield from _close_segment(writer, current, buffers, ctx, charts, tier, flag)
                current = seg
                buffers.setdefault(seg, "")
            buffers[seg] = buffers.get(seg, "") + chunk
            yield ev.delta(seg, chunk)
    except EngineUnavailableError as exc:
        yield ev.error(**describe(exc))
        return "", True, []

    if current is not None:
        yield from _close_segment(writer, current, buffers, ctx, charts, tier, flag)

    advice = buffers.get("advice", "")
    items = parse_suggestions(advice)
    if items:
        yield ev.suggest(items)
    elif advice:
        flag.value = True             # 建议段没解析出合格条目 → 不假装有建议

    joined = "\n".join(buffers.get(seg, "") for seg in ev.SEGMENTS if buffers.get(seg))
    return joined, flag.value, items


def _is_fatal(findings: list[dict]) -> bool:
    """哪些 findings 值得把整段/整篇作废。

    事实类必须作废：值错（`value_mismatch`）、盘面没这个对象（`entity`）——那是编造。
    结论空洞、巴纳姆空话也作废：那是产品的核心承诺。

    两类**形式问题**只记 warn、不作废：
    - `path_not_found`：模型把锚点字段名写错（写 `大运.当前.干支`，白名单只认
      `大运.当前`）。它引用的数据通常是真的、值也在盘里；因为一个字段名断句
      就把整份解读降级成裸盘面，用户拿到的是"什么都没有"，比一句别扭的引用糟得多。
    - `namespace_absent`：引用了本会话没排的体系（太阳星座模式下写 `[占星.上升…]`）。
      同理——值往往是对的（处女确实是处女），只是引错了数据源；该做的是让它改写成
      `[星座.…]`，而不是把整份报告作废（docs/34）。
    - 建议排版、总览超字数、锚点像盖章（真实模型只因句末多个「。」就被判死过）。
    """
    for f in findings:
        kind = str(f.get("kind") or "")
        if kind == "anchor":
            if f.get("code") in ("path_not_found", "namespace_absent"):
                continue
            return True
        if kind == "entity" or kind.startswith("safety"):
            return True
        # `quality:relation_verdict` 是合盘专属：产品承诺"不写关系结论"，
        # 与"结论空洞"同级——不是文风问题，是把没有依据的判断说成了结论（docs/36 §4）。
        if kind in ("quality:hollow_verdict", "quality:generic_claim",
                    "quality:relation_verdict"):
            return True
    return False


def _close_segment(writer, seg: str, buffers: dict, ctx: dict, charts: dict,
                   tier, flag: _Flag) -> Iterator[ev.Event]:
    text = buffers.get(seg, "")
    findings = check_segment(seg, text, charts)
    budget = getattr(tier, "rewrites", 0)
    rewriter = getattr(writer, "rewrite", None)

    if findings and budget > 0 and callable(rewriter):
        try:
            fixed = rewriter(seg, text, findings, ctx)
        except EngineUnavailableError:
            fixed = ""
        if fixed:
            after = check_segment(seg, fixed, charts)
            buffers[seg] = fixed
            yield ev.corrected(seg, fixed, why=summarize(findings))
            if after:
                if _is_fatal(after):
                    flag.value = True
                yield ev.segment(seg, status="warn", why=summarize(after), detail=after)
            else:
                yield ev.segment(seg, status="ok")
            return
        if _is_fatal(findings):
            flag.value = True
        yield ev.segment(seg, status="warn", why=summarize(findings), detail=findings)
        return

    if findings:
        if _is_fatal(findings):
            flag.value = True
        yield ev.segment(seg, status="warn", why=summarize(findings), detail=findings)
        return

    yield ev.segment(seg, status="ok")
