"""融合报告流水线：确定性事实层 + 模型交叉洞察 + 校验 + 降级。

设计要点：
- **事实层永远由程序生成**。模型输出里的 §1 会被程序回填覆盖，所以无论模型怎么编，
  盘面事实不会错。这是"计算与解读分离"在融合层的落地方式。
- 校验分四组：安全（S1–S7）、锚点归属、结构与白名单、实体越界。
  任何一组不过则重写一次；仍不过则降级为「只输出事实层」。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime

from engine.fusion.checks import (
    TOTAL_OVERVIEW_LIMIT,
    check_fusion_anchors,
    check_fusion_entities,
    check_fusion_structure,
    count_anchors,
)
from engine.fusion.contracts import ChartBundle, facts_markdown
from engine.llm.base import LLMProvider, Message, collect
from engine.reading.barnum import scan_quality
from engine.reading.prompt_builder import load_system_prompt
from engine.reading.safety import check_safety, detect_crisis, pick_crisis_response
from engine.reading.verify import ratio_or_none

FUSION_PROMPT = "fusion_system.md"

# 融合报告的输出预算。为什么单列一个常量而不是沿用 provider 默认的 2048：
# 实测（DeepSeek-V4.1-Flash-1017，docs/27）2048 必然在交叉洞察表里被截断，
# §4 统一建议 / §5 待补充 / §6 口径 三节永远写不到——然后再被判"结构缺节"降级。
# 同一份 prompt 提到 4096 后能写完整（实测 3000–3600 tokens 收尾）。
FUSION_MAX_TOKENS = 4096

FUSION_DEGRADE_NOTICE = (
    "\n\n---\n\n"
    "> 说明：本次融合解读未能交付（连续 {attempts} 次）：{reason}。"
    "已改为**只展示事实层**（四盘结构 + 口径差异表 + 议题可用性表）。"
    "这不是排盘失败——事实层由程序生成，是准确的；只是交叉洞察部分暂不可用。"
    "你可以稍后重试，或直接查看上方盘面数据与口径差异。\n"
)


@dataclass
class FusionOutcome:
    text: str
    facts: str
    degraded: bool = False
    crisis: bool = False
    attempts: list[dict] = field(default_factory=list)
    checks: dict = field(default_factory=dict)


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _systems_line(bundle: ChartBundle) -> str:
    from engine.fusion.contracts import SYSTEM_LABEL

    present = bundle.present()
    levels = []
    for system in present:
        chart = bundle.chart(system)
        level = ((chart.get("uncertainty") or {}).get("level") or "L0")
        levels.append(f"{SYSTEM_LABEL[system]} {level}")
    return "排出的体系：" + "、".join(SYSTEM_LABEL[s] for s in present) + \
           "（数据完整度：" + "、".join(levels) + "）"


def build_fusion_messages(bundle: ChartBundle, facts: str) -> list[Message]:
    system = load_system_prompt(FUSION_PROMPT)
    question = (bundle.question or "").strip() or "（未指定具体议题，按四组可比议题通看）"
    user = "\n".join([
        f"## 融合素材（唯一数据源，排出时间 {_now()}）",
        "",
        _systems_line(bundle),
        "",
        facts,
        "",
        "## 用户议题",
        question,
        "",
        "请严格按模板输出融合报告。第 1 节盘面事实由程序回填，你只需保留标题与占位说明；"
        "交叉洞察只能使用 4 组白名单议题，并逐行标明三态。",
    ])
    return [Message("system", system), Message("user", user)]


_TABLE_ROW = re.compile(r"^\|\s*议题\s*\|", re.M)


def assemble_report(model_text: str, facts: str) -> str:
    """用程序生成的事实层覆盖模型输出里的第 1 节。"""
    head = re.search(r"^##\s*1\s*[.．、]", model_text, re.M)
    if head:
        rest = model_text[head.end():]
        nxt = re.search(r"^##\s*\d+\s*[.．、]", rest, re.M)
        end = head.end() + (nxt.start() if nxt else len(rest))
        return model_text[:head.start()] + facts + "\n" + model_text[end:]

    sec0 = re.search(r"^##\s*0\s*[.．、]", model_text, re.M)
    if sec0:
        rest = model_text[sec0.end():]
        nxt = re.search(r"^##\s*\d+\s*[.．、]", rest, re.M)
        if nxt:
            cut = sec0.end() + nxt.start()
            return model_text[:cut] + facts + "\n" + model_text[cut:]

    return model_text.rstrip() + "\n\n" + facts


def _rewrite_instruction(problems: dict) -> str:
    parts = ["上一版报告未通过校验，请按下列问题逐条修正后重新输出完整报告："]
    if problems.get("safety"):
        parts.append("1) 触碰安全红线，必须删除或改写：")
        for v in problems["safety"][:8]:
            parts.append(f"   - {v.get('rule')}：{v.get('matched') or v.get('detail')}")
    if problems.get("anchors"):
        parts.append("2) 锚点不成立（值错、字段不存在、或引用了没排的盘）：")
        for e in problems["anchors"][:8]:
            parts.append(f"   - {e['anchor']}：{e.get('detail')}")
    if problems.get("structure"):
        parts.append("3) 结构或白名单不合规：")
        for e in problems["structure"][:8]:
            parts.append(f"   - {e['detail']}")
    if problems.get("entities"):
        parts.append("4) 引用了本盘没有的对象：")
        for e in problems["entities"][:8]:
            parts.append(f"   - {e['detail']}")
    if problems.get("quality"):
        parts.append("5) 表达质量未通过（不是盘面错误）：")
        for f in problems["quality"][:8]:
            parts.append(f"   - [{f.kind}]「{f.text[:50]}」{f.reason}")
        parts.append("   锚点值必须在本句正文出现；无锚点断言删除或补依据；"
                     "建议须含时间窗与可观察结果；总览只复述事实且不超字数。")
    parts.append("不要辩解，直接输出修正后的完整报告。")
    return "\n".join(parts)


def _check(text: str, bundle: ChartBundle, model_text: str) -> dict:
    safety = check_safety(text)
    return {
        "safety": safety.violations,
        "anchors": check_fusion_anchors(text, bundle),
        "structure": check_fusion_structure(text, bundle),
        # 实体检查只针对模型自己写的内容：事实层由程序生成，不自我审查也不会说谎
        "entities": check_fusion_entities(model_text, bundle),
        # 表达质量（巴纳姆/锚点装饰/建议三段式/总览长度）同样只判模型写的部分
        "quality": scan_quality(model_text, kind="fusion",
                                overview_limit=TOTAL_OVERVIEW_LIMIT),
    }


def _ok(problems: dict) -> bool:
    return all(not problems[k] for k in ("safety", "anchors", "structure", "entities", "quality"))


def build_fusion_report(
    bundle: ChartBundle,
    provider: LLMProvider,
    *,
    max_attempts: int = 2,
    max_tokens: int = FUSION_MAX_TOKENS,
) -> FusionOutcome:
    bundle.prepare()
    bundle.validate()

    if bundle.question and detect_crisis(bundle.question):
        return FusionOutcome(
            text=pick_crisis_response(),
            facts="",
            crisis=True,
            checks={"crisis": True},
        )

    facts = facts_markdown(bundle)
    messages = build_fusion_messages(bundle, facts)
    attempts: list[dict] = []
    truncated = False

    for n in range(1, max_attempts + 1):
        # 必须走 `collect` 而不是 `"".join(provider.stream(...))`：
        # 只有它会把 finish_reason 交回来，而"被 token 上限截断"和
        # "模型自己没写完"在文本上一模一样，靠猜是猜不出来的。
        # 实测（DeepSeek-V4.1-Flash，本节 §7）：旧代码用 provider 默认 2048，
        # 融合报告必然在交叉洞察表格中途被切断，然后被判成"结构缺节"→ 降级成纯事实层。
        meta: dict = {}
        raw = collect(provider, messages, meta=meta, max_tokens=max_tokens)
        text = assemble_report(raw, facts)
        model_only = assemble_report(raw, "")
        problems = _check(text, bundle, model_only)
        truncated = meta.get("finish_reason") == "length"
        attempts.append({
            "attempt": n,
            "safety": len(problems["safety"]),
            "anchor_errors": len(problems["anchors"]),
            "structure_errors": len(problems["structure"]),
            "entity_errors": len(problems["entities"]),
            "quality_findings": len(problems["quality"]),
            "anchor_total": count_anchors(text),
            "fixed_by_facts": True,
            "finish_reason": meta.get("finish_reason") or "",
            "max_tokens": max_tokens,
        })
        # 判定顺序刻意如此：**先看校验结果，再看 finish_reason**。
        # 截断不是独立的失败，而是"校验为什么失败"的一种解释：
        # 结构缺节 + 被截断 → 大概率是预算不够，重写时要点明并要求压缩；
        # 内容与结构全过、只是最后多吐了一个 token 就撞上限 → 照收，
        # 因为 §0–§6 齐、锚点全中、表格完整这些保证都已经验过了。
        # 反过来（"只要截断就重写"）实测有代价：r5 那份 §0–§6 全齐的报告被丢掉，
        # 用户拿到的是纯事实层——比交付一份完整的报告更糟。
        if _ok(problems):
            # 分母是**这份报告实际写了多少条盘面锚点**，分子是其中核得过的。
            # 旧代码在这里**硬写** `"hit_rate": 1.0`：于是"整份融合报告一条锚点都没有"
            # 与"锚点全中"在报告层面给出同一个 100%，而这个数正是下游判断
            # "事实层是否可信"的依据（0 条锚点 = 什么都没核过，却显示完美）。
            # 新契约：无锚点 → `hit_rate: None` + `no_samples: True`（见 verify.ratio_or_none）。
            anchor_total = count_anchors(text)
            anchor_ok = anchor_total - len(problems["anchors"])
            return FusionOutcome(
                text=text,
                facts=facts,
                attempts=attempts,
                checks={
                    "anchor_total": anchor_total,
                    "anchor_ok": anchor_ok,
                    "hit_rate": ratio_or_none(anchor_ok, anchor_total),
                    "no_samples": anchor_total == 0,
                    "insight_rows": len(re.findall(_TABLE_ROW, text)),
                    "finish_reason": meta.get("finish_reason") or "",
                },
            )
        instruction = _rewrite_instruction(problems)
        if truncated:
            # 截断必须单独说：模型不知道"我写到一半断了"，只告诉它"缺 §4/§5/§6"，
            # 它下一版会接着补内容而不管篇幅，于是再次截断——实测两版都断在同一张表里。
            instruction += (
                f"\n\n6) 上一版因输出长度上限（max_tokens={max_tokens}）被截断，"
                "读到的是半截表格。请务必压缩篇幅后重写：交叉洞察表**最多 4 行**，"
                "每格不超过 40 字；单模块解读每段不超过 3 句；先保证 §0–§6 全部写完。"
            )
        messages = list(messages) + [
            Message("assistant", raw),
            Message("user", instruction),
        ]

    # 两次都没过：如果最后一次是"写完但被截断"，也要在降级说明里如实写清原因，
    # 否则用户看到的永远是"未能通过校验"，而真正的原因是长度预算。
    reason = "输出被长度上限截断" if truncated else "未通过安全/锚点/白名单/实体校验"
    degraded = facts + FUSION_DEGRADE_NOTICE.format(attempts=max_attempts, reason=reason)
    return FusionOutcome(
        text=degraded,
        facts=facts,
        degraded=True,
        attempts=attempts,
        checks={"degraded": True},
    )
