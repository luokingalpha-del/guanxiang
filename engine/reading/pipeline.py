"""解读流水线：生成 → 安全闸门 → 事实校验 → 重写 → 降级。

顺序不可调换。任何一步失败都不能"带着问题"返回给用户。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from engine.llm.base import LLMProvider, Message, collect
from engine.reading.prompt_builder import READING_KINDS, build_messages
from engine.reading.safety import (
    SafetyResult,
    build_rewrite_instruction as safety_rewrite_instruction,
    check_safety,
    pick_crisis_response,
)
from engine.reading.barnum import scan_quality
from engine.reading.verify import FactResult, build_rewrite_instruction as fact_rewrite_instruction, fact_check

# 总览字数上限（模板硬约束）
OVERVIEW_LIMITS = {"bazi": 100, "ziwei": 100, "astro": 100, "tarot": 100}

# 表达质量分两级——**空话是硬伤，形式问题不是**。
#
# 硬伤（巴纳姆式无依据断言）直接判死：整篇"你外表坚强、内心柔软"的报告，
# 用户花了钱也什么都没得到，这种不能交付。
#
# 形式问题（总览超字数、锚点像盖章、建议排版没带时间窗）只记警告与提示，
# 不判死。真实模型的三次连跑里，把它们当硬伤导致 2/3 的报告被降级成裸盘面——
# 读者拿到的不是"稍微糙一点"的解读，而是**什么都没有**。这显然更糟。
# 同时留一条线：形式问题超过 `QUALITY_FATAL_LIMIT` 条，说明整篇都没按格式写，照样降级。
FATAL_QUALITY_KINDS = {"generic_claim"}
QUALITY_FATAL_LIMIT = 5

# 深度版依据段的**结构提示**不计入"整篇没按格式写"的判定。
# 三条同时命中（字数不够 + 没分层 + 没写分歧）在真实输出里并不罕见；
# 若计入 5 条上限，一篇内容说得过去的解读会因为格式被降级成裸盘面——
# 读者拿到的不是"稍微糙一点"，而是什么都没有（同一取舍见 fear_framing）。
ADVISORY_QUALITY_KINDS = {"thin_reason", "unstructured_reason", "missing_counter",
                          "prose_reason", "long_bullets"}


def _tarot_provenance(card: str | None) -> str:
    """塔罗牌的读法出处（原典直引 / 原典部分支持 / 本工具推演）。

    放在这里而不是直接 import 到底层：`engine.reading` 已经在别处依赖 `engine.tarot`，
    但**渲染**不该因为底层改动而炸。牌名对不上（比如未来新增的牌）就返回空串，
    报告里那一行自然不出现——严格性由 `tests/test_tarot_quotes.py` 负责。
    """
    if not card:
        return ""
    try:
        from engine.tarot import reference
        return reference.provenance(card)["provenance"]
    except (KeyError, ValueError, OSError):
        return ""


def _quality_is_fatal(quality: list) -> bool:
    if any(f.kind in FATAL_QUALITY_KINDS for f in quality):
        return True
    # 语气类（fear_framing）不计入"整篇没按格式写"的判定：一个报告里出现 6 处
    # 「破财/惨重」不说明它格式崩了，只说明语气需要改。用它触发降级＝因为措辞
    # 让用户完全拿不到解读，代价大于收益。
    structural = [f for f in quality
                  if getattr(f, "kind", "") != "fear_framing"
                  and getattr(f, "kind", "").split(":", 1)[-1] not in ADVISORY_QUALITY_KINDS]
    return len(structural) > QUALITY_FATAL_LIMIT

DEGRADE_NOTICE = (
    "\n\n---\n\n"
    "> 说明：本次解读未能通过安全/事实校验（连续 {attempts} 次），"
    "已改为**只展示结构化盘面结果**。这不是排盘失败——盘面是准确的，"
    "只是文字解读部分暂不可用。你可以稍后重试，或直接查看上方盘面数据。\n"
)

TRUNCATED_NOTICE = (
    "\n\n---\n\n"
    "> 说明：这次解读撞到了输出上限（{tokens} token），后半段被截断。"
    "上面是写到的部分，**不是完整报告**；重跑一次通常会写得更全。\n"
)

DROPPED_NOTICE = (
    "\n\n---\n\n"
    "> 说明：本次解读里有 {dropped} 句用到了本盘没有的数据"
    "（本版不计算的推运、对比类内容），这些句子已被删除，"
    "其余内容照原样保留。**盘面数据本身是准确的。**\n"
)

# 删句时不能整段删掉的"骨架行"：删了就没法读了
_PROTECTED_LINE = ("<<<结论>>>", "<<<依据>>>", "<<<建议>>>")


def _segments_of(text: str) -> dict[str, str]:
    """把三段切开。不能简单地 `split(标记)[1]`——那取到的是标记之后**全部**正文，
    结论段被删空也看不出来（这个 bug 第一版就写出来了，靠测试的 structure_broken 用例抓到）。"""
    out: dict[str, str] = {}
    current = None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped in _PROTECTED_LINE:
            current = stripped
            out[current] = ""
            continue
        if current:
            out[current] += line + "\n"
    return out


def _split_sentences(text: str) -> list[str]:
    """按句切分，保留换行结构（标记行必须独立成段，不能被并进句子）。"""
    parts: list[str] = []
    for line in text.splitlines(keepends=True):
        if line.strip() in _PROTECTED_LINE or not line.strip():
            parts.append(line)
            continue
        buf = ""
        for ch in line:
            buf += ch
            if ch in "。！？；":
                parts.append(buf)
                buf = ""
        if buf:
            parts.append(buf)
    return parts


def drop_unsupported(text: str, facts, chart: dict, kind: str) -> tuple[str, dict]:
    """把"用到了本盘没有的数据"的句子删掉，再验一次。

    为什么要有这一步：真实模型第一次跑，就因为在 800 字的报告里提了四句
    「流月 / 流日 / 合盘 / 甲子」而整篇被判死，直接降级成裸盘面。
    那四句确实该删，但**因为四句把整篇删掉**不是正确的失败方式——
    用户看到的是"文字解读暂不可用"，而实际上 95% 的内容是干净且有依据的。

    删句不是放宽校验，它有三道闸：
    1. 删完必须重跑 `fact_check`，过不了照样降级；
    2. 三段结构（结论/依据/建议）必须都还在，且每段都不空——结构塌了就降级；
    3. 删掉的句子不能超过全文的 35%：一删就是半篇文章，说明模型整篇建立在幻觉上，
       这时候"保留剩下的"没有意义，该降级。
    """
    values = [u["value"] for u in getattr(facts, "unknown_entities", []) if u.get("value")]
    if not values:
        return text, {"dropped": 0, "ok": False}

    pieces = _split_sentences(text)
    kept, dropped = [], 0
    for piece in pieces:
        if piece.strip() in _PROTECTED_LINE:
            kept.append(piece)
            continue
        if any(v in piece for v in values):
            dropped += 1
            continue
        kept.append(piece)

    sentences = [p for p in pieces if p.strip() and p.strip() not in _PROTECTED_LINE]
    candidate = "".join(kept).strip()
    if not dropped or not candidate:
        return text, {"dropped": 0, "ok": False}

    # 闸 3：删太多 = 整篇建立在幻觉上
    if dropped > max(1, int(len(sentences) * 0.35)):
        return text, {"dropped": dropped, "ok": False, "why": "too_many_dropped"}

    # 闸 2：三段都得还在，且每段仍有内容
    if any(marker in text for marker in _PROTECTED_LINE):
        remaining = _segments_of(candidate)
        if not remaining or not all(seg.strip() for seg in remaining.values()):
            return text, {"dropped": dropped, "ok": False, "why": "structure_broken"}

    after = fact_check(candidate, chart, kind)
    return candidate, {"dropped": dropped, "ok": after.ok, "facts": after}


def _truncation_instruction(meta: dict) -> str:
    """被截断时的重写指令：说清"是长度不够"，不是"内容错了"。"""
    reasoning = meta.get("reasoning_chars") or 0
    hint = f"（上一次光是思考就用了约 {reasoning} 字，正文被挤掉了。）" if reasoning else ""
    return (
        "上一次输出在写到一半时被长度限制截断了，内容是好的，问题只是不够短。"
        f"{hint}\n"
        "请**重新输出完整报告**，并做到：① 删掉重复铺陈，每段只说一次；"
        "② 表格只保留关键行；③ 建议仍保持三条以内。不要解释为什么被截断，直接给报告。"
    )


def _blank_instruction(meta: dict) -> str:
    """一个字正文都没出来时的重写指令。

    实测过：同一份 prompt 有时正文 842 字、有时 0 字，区别只在思考量波动。
    0 字的直接原因是预算被 `reasoning_content` 吃干净了。
    """
    reasoning = meta.get("reasoning_chars") or 0
    hint = f"（上一次光是思考就输出了约 {reasoning} 字。）" if reasoning else ""
    return (
        "上一次你只输出了思考过程，正文一个字都没有，用户什么都看不到。"
        f"{hint}\n"
        "请**直接开始写报告正文**：不要复述任务、不要逐步推理、不要自我检查，"
        "按模板从第一行写到最后一行。能用一句话说清的就用一句话。"
    )


def _ziwei_out_of_scope() -> tuple:
    """降级输出里只列类目（不逐星罗列），避免把"未复现"读成"盘里有"。"""
    from engine.ziwei.engine import OUT_OF_SCOPE_CATEGORIES
    return OUT_OF_SCOPE_CATEGORIES


def _astro_out_of_scope() -> tuple:
    from engine.astro.constants import OUT_OF_SCOPE_CATEGORIES
    return OUT_OF_SCOPE_CATEGORIES


def _true_solar_text(chart: dict) -> str:
    """口径里怎么讲真太阳时：不能只写 true/false，得写清"谁定的、改了多少"。"""
    ruleset = chart.get("ruleset") or {}
    on = bool(ruleset.get("true_solar_time"))
    if not on:
        source = ruleset.get("true_solar_time_source")
        return "真太阳时未启用" if source == "off" else "真太阳时关闭（调用方指定）"
    solar = chart.get("solar_time") or {}
    total = solar.get("total_correction_minutes")
    corrected = (solar.get("corrected_datetime") or "")[11:16]
    civil = (chart.get("normalized_input") or {}).get("civil_datetime") or ""
    civil_hm = civil[11:16] if len(civil) >= 16 else ""
    who = "按出生地经度自动启用" if ruleset.get("true_solar_time_source") == "auto" else "按调用方指定启用"
    if total is None or not civil_hm:
        return f"真太阳时已启用（{who}）"
    return f"真太阳时已启用（{who}）：{civil_hm} → {corrected}，共 {total:+.1f} 分钟"


def _render_liunian(ln: dict) -> list[str]:
    """流年盘的可读渲染（只在 chart 附带了 liunian 时出现）。"""
    from engine.ziwei.liunian import OUT_OF_SCOPE_CATEGORIES

    target = ln.get("target", {})
    age = ln.get("age", {})
    tai = ln.get("tai_sui", {})
    sihua = ln.get("sihua", {})
    doujun = ln.get("doujun", {})
    daxian = age.get("daxian") or {}
    rows = []
    for p in ln.get("palaces", []):
        majors = "、".join(p.get("major_stars") or []) or "-"
        minors = "、".join(p.get("minor_stars") or []) or "-"
        rows.append(
            f"| {p.get('name')} | {p.get('branch')} | "
            f"{p.get('heavenly_stem')}{p.get('branch')} | {majors} | {minors} | "
            f"{p.get('natal_name')} |"
        )
    lines = [
        "",
        f"#### 流年盘（{target.get('solar', '-')}，按农历年换年）",
        "",
        f"- 流年：{target.get('year_ganzhi', '-')}（{target.get('lunar', '-')}）",
        f"- 虚岁：{age.get('nominal', '-')}；大限：{daxian.get('range', ['-', '-'])[0]}-"
        f"{daxian.get('range', ['-', '-'])[1]} 岁（{daxian.get('palace_name', '-')}宫，"
        f"{daxian.get('heavenly_stem', '')}{daxian.get('branch', '')}）",
        f"- 流年命宫（太岁宫）：{tai.get('branch', '-')}宫 = 本命{tai.get('natal_palace_name', '-')}"
        f"（主星 {'、'.join(tai.get('major_stars') or []) or '无'}）",
        f"- 流年四化：禄 {sihua.get('禄', {}).get('star', '-')}"
        f"（{sihua.get('禄', {}).get('palace_name', '-')}）、"
        f"权 {sihua.get('权', {}).get('star', '-')}（{sihua.get('权', {}).get('palace_name', '-')}）、"
        f"科 {sihua.get('科', {}).get('star', '-')}（{sihua.get('科', {}).get('palace_name', '-')}）、"
        f"忌 {sihua.get('忌', {}).get('star', '-')}（{sihua.get('忌', {}).get('palace_name', '-')}）",
        f"- 斗君：{doujun.get('branch', '-')}宫（仅用于定位流月，本版不展开流月）",
        "",
        "| 流年宫位 | 地支 | 宫干支 | 主星 | 辅星 | 本命宫位 |",
        "|---|---|---|---|---|---|",
        *rows,
        "",
        f"- 流年口径：{ln.get('ruleset', {}).get('year_boundary_note', '-')}",
        f"- 流年未复现：{'；'.join(OUT_OF_SCOPE_CATEGORIES)}",
    ]
    for w in ln.get("warnings") or []:
        lines.append(f"- ⚠️ {w}")
    return lines


@dataclass
class ReadingOutcome:
    kind: str
    text: str
    safety: dict = field(default_factory=dict)
    facts: dict = field(default_factory=dict)
    degraded: bool = False
    crisis: bool = False
    rewrites: int = 0
    attempts: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "text": self.text,
            "safety": self.safety,
            "facts": self.facts,
            "degraded": self.degraded,
            "crisis": self.crisis,
            "rewrites": self.rewrites,
            "attempts": self.attempts,
        }


def _audit(pass_no: int, safety: SafetyResult, facts: FactResult | None,
           meta: dict | None = None) -> dict:
    """每一轮的体检快照：被拦下的内容必须留痕，便于事后抽检复盘。

    `finish_reason` 与思考字数也记进来：真实模型第一次跑就出现"预算被思考吃光、
    正文写到一半停住"，而审计里看不出这件事——那等于体检报告不记身高。

    两本账各记一条：盘面锚点（`anchor_errors`）与知识库引用（`kb_errors`）。
    只记前一本时，"KB 全是编的、锚点全对"的报告会表现为 `fact_ok=False` 且错因列表为空。
    """
    ending = meta or {}
    return {
        "pass": pass_no,
        "safety_rule_ids": [v["id"] for v in safety.violations],
        "crisis": safety.crisis,
        "barnum_hits": list(safety.barnum_hits),
        "generic_advice_count": len(safety.generic_advice),
        "fact_ok": None if facts is None else facts.ok,
        # 无样本 → None（不是 1.0）：审计里的"100%"以前会被读成"事实层干净"，
        # 而 0 锚点的报告其实**什么都没验到**。`fact_no_samples` 是这条支路的显式标记，
        # 让复盘的人一眼分清"全对"和"没量"。
        "fact_hit_rate": None if facts is None or facts.hit_rate is None
        else round(facts.hit_rate, 4),
        "fact_no_samples": None if facts is None else facts.no_samples,
        "unknown_entities": [] if facts is None else [u["value"] for u in facts.unknown_entities],
        # 只记"哪个锚点、因为什么"就够复盘；不记整段正文（正文可能很长且含生辰）
        "anchor_errors": [] if facts is None else [
            {"anchor": e.get("anchor"), "reason": e.get("reason")}
            for e in facts.anchor_errors
        ],
        # 第二本账必须同样留痕：P5-39 把 KB 错误从 `anchor_errors` 里拆出去之后，
        # "KB 引用全是编的、盘面锚点全对"这种报告会出现 `fact_ok=False` 但**错因空**——
        # 审计看见了红灯却查不到为什么，等于体检报告只写"不健康"。
        "kb_total": None if facts is None else facts.kb_total,
        "kb_ok": None if facts is None else facts.kb_ok,
        "kb_errors": [] if facts is None else [
            {"anchor": e.get("anchor"), "reason": e.get("reason")}
            for e in facts.kb_errors
        ],
        "finish_reason": ending.get("finish_reason"),
        "reasoning_chars": ending.get("reasoning_chars"),
    }


def _star_label(star: dict) -> str:
    """降级文案里的星星写法：`太阳(旺)`；本盘不评亮度的星只写名字，不编档位。"""
    name = star.get("name", "")
    value = star.get("brightness") or ""
    return f"{name}({value})" if value else name


def render_chart_only(kind: str, chart: dict) -> str:
    """降级输出：只给结构化结果，不含任何生成式判断。"""
    if kind == "bazi":
        p = chart.get("pillars", {})
        rows = []
        for key, label in (("year", "年柱"), ("month", "月柱"), ("day", "日柱"), ("time", "时柱")):
            col = p.get(key) or {}
            rows.append(
                f"| {label} | {col.get('ganzhi') or '（未知）'} | "
                f"{col.get('shishen_gan') or '-'} | "
                f"{'、'.join(col.get('hide_gan') or []) or '-'} | "
                f"{col.get('nayin') or '-'} |"
            )
        strength = chart.get("day_master_strength", {})
        pattern = chart.get("pattern", {})
        ys = chart.get("yongshen", {})
        ruleset = chart.get("ruleset", {})
        uncertainty = chart.get("uncertainty", {})
        lines = [
            "# 八字盘面（仅结构化结果）",
            "",
            "| 柱位 | 干支 | 天干十神 | 藏干 | 纳音 |",
            "|---|---|---|---|---|",
            *rows,
            "",
            f"- 日主：{p.get('day', {}).get('day_master') or '-'}"
            f"（{p.get('day', {}).get('day_master_wuxing') or '-'}）",
            f"- 强弱判定：{strength.get('verdict') or '-'}（评分 {strength.get('score')}，非唯一解）",
            f"- 格局候选：{pattern.get('selected') or '-'}（非唯一解）",
            f"- 喜用：{'、'.join(ys.get('favorable') or []) or '-'}；"
            f"忌：{'、'.join(ys.get('unfavorable') or []) or '-'}",
            f"- 大运：{chart.get('dayun', {}).get('direction') or '-'}，"
            f"起运 {chart.get('dayun', {}).get('start_solar') or '-'}",
            f"- 数据完整度：{uncertainty.get('level')}（{uncertainty.get('level_desc')}）",
            f"- 口径：换年 {ruleset.get('year_boundary')} / 换月 {ruleset.get('month_boundary')} / "
            f"夜子时规则 {ruleset.get('late_zi_rule')} / {_true_solar_text(chart)}",
        ]
        for w in chart.get("warnings") or []:
            lines.append(f"- ⚠️ {w}")
        return "\n".join(lines)

    if kind == "tarot":
        draw = chart.get("draw", {})
        analysis = chart.get("analysis", {})
        asks = {p.get("name"): p.get("asks") for p in chart.get("positions") or []}
        watches = {p.get("name"): p.get("watch") for p in chart.get("positions") or []}
        rows = [
            f"| {c.get('position')} | {c.get('card')} | {c.get('orientation')} | "
            f"{'是' if c.get('is_major') else '否'} | {asks.get(c.get('position')) or '-'} |"
            for c in draw.get("cards", [])
        ]
        read_bias = [
            f"  - {c.get('position')}：{watches[c.get('position')]}"
            for c in draw.get("cards", [])
            if watches.get(c.get("position"))
        ]
        # 读法出处：**这张牌的中文读法是谁给的**。弱支持与 divergent 一律报「本工具推演」，
        # 不报「原典支持」——引文 `in` 得到只证明没被篡改，不证明同向（见 engine/tarot/reference.py）。
        # 只列本盘抽到的牌，避免整段是 78 张的清单。
        self_authored = [
            f"  - {c.get('position')}：{c.get('card')}"
            for c in draw.get("cards", [])
            if _tarot_provenance(c.get("card")) == "本工具推演"
        ]
        return "\n".join([
            "# 塔罗牌阵（仅结构化结果）",
            "",
            "| 位置 | 牌名 | 正逆位 | 大阿卡纳 | 这一位在问什么 |",
            "|---|---|---|---|---|",
            *rows,
            "",
            f"- 牌阵：{draw.get('spread_name') or '-'}",
            f"- 复现凭证：seed = `{draw.get('seed')}`，time_factor = `{draw.get('time_factor')}`",
            f"- 大阿卡纳：{analysis.get('major_count')}/{analysis.get('card_count')}"
            f"（{analysis.get('major_verdict', {}).get('percent')}%）",
            f"- 逆位：{analysis.get('reversed_count')}/{analysis.get('card_count')}",
            f"- 元素分布：{analysis.get('element_count')}",
            f"- 缺席花色：{analysis.get('absent_confidence') or '-'}"
            + (f"（{analysis.get('absent_note')}）" if analysis.get("absent_note") else ""),
            *(["- 常见读偏：", *read_bias] if read_bias else []),
            *(["- 这几张的读法不是原典给的（本工具推演）：", *self_authored]
              if self_authored else []),
        ])

    if kind == "ziwei":
        core = chart.get("core", {})
        cal = chart.get("calendar", {})
        sihua = chart.get("sihua", {})
        ruleset = chart.get("ruleset", {})
        rows = []
        for p in chart.get("palaces", []):
            majors = "、".join(_star_label(s) for s in p.get("major_stars", [])) or "-"
            minors = "、".join(_star_label(s) for s in p.get("minor_stars", [])) or "-"
            rng = (p.get("decadal") or {}).get("range") or ["-", "-"]
            mark = " ◎" if p.get("is_body_palace") else ""
            rows.append(
                f"| {p.get('name')}{mark} | {p.get('branch')} | "
                f"{p.get('heavenly_stem')}{p.get('branch')} | {majors} | {minors} | "
                f"{rng[0]}-{rng[1]} |"
            )
        lines = [
            "# 紫微斗数盘面（仅结构化结果）",
            "",
            f"- 农历：{(cal.get('lunar') or {}).get('text', '-')}；"
            f"年干支：{cal.get('year_ganzhi', '-')}；时支：{cal.get('hour_branch', '-')}",
            f"- 命宫：{core.get('soul_branch', '-')}；身宫：{core.get('body_branch', '-')}（◎ 标记）",
            f"- 五行局：{core.get('five_elements', '-')}（起运 {core.get('ju', '-')} 岁）",
            f"- 命主：{core.get('soul_star', '-')}；身主：{core.get('body_star', '-')}",
            f"- 紫微落宫：{core.get('ziwei_branch', '-')}；天府落宫：{core.get('tianfu_branch', '-')}",
            f"- 生年四化：禄 {sihua.get('禄', '-')}、权 {sihua.get('权', '-')}、"
            f"科 {sihua.get('科', '-')}、忌 {sihua.get('忌', '-')}",
            f"- 大限：{chart.get('dayun', {}).get('direction', '-')}",
            "",
            "| 宫位 | 地支 | 宫干支 | 主星 | 辅星 | 大限 |",
            "|---|---|---|---|---|---|",
            *rows,
            "",
            "三方四正（定义：三方＝三合三宫、含本宫；四正＝三方＋对宫）",
            "",
            "| 宫位 | 三方 | 四正 | 对宫 |",
            "|---|---|---|---|",
            *[f"| {p.get('name')} | {(p.get('surrounded') or {}).get('trine_branches', '-')} "
              f"| {(p.get('surrounded') or {}).get('four_branches', '-')} "
              f"| {(p.get('surrounded') or {}).get('opposite_name', '-')}"
              f"（{(p.get('surrounded') or {}).get('opposite_branch', '-')}） |"
              for p in chart.get("palaces", [])],
            "",
            f"- 口径：{ruleset.get('year_boundary', '-')} / {ruleset.get('month_basis', '-')} / "
            f"{_true_solar_text(chart)}",
            f"- 亮度：{ruleset.get('brightness_scale', '-')}；来源 "
            f"{ruleset.get('brightness_source', '-')}（随流派而异，只代表与它一致）",
            f"- 本盘未复现：{'；'.join(_ziwei_out_of_scope()) or '-'}",
        ]
        liunian = chart.get("liunian")
        if liunian:
            lines.extend(_render_liunian(liunian))
        for w in chart.get("warnings") or []:
            lines.append(f"- ⚠️ {w}")
        return "\n".join(lines)

    if kind == "astro":
        ruleset = chart.get("ruleset", {})
        angles = chart.get("angles", {})
        inp = chart.get("input", {})
        bal = chart.get("balance", {})
        rows = []
        for p in chart.get("planets", []) + chart.get("nodes", []):
            retro = "逆" if p.get("retrograde") else ""
            rows.append(
                f"| {p.get('name')} | {p.get('sign')} | {p.get('deg_in_sign')} | "
                f"{p.get('house')} | {retro} | {p.get('dignity', '') or '-'} |"
            )
        aspect_rows = [
            f"| {a.get('a')} - {a.get('b')} | {a.get('type')} | {a.get('orb')} | "
            f"{'入相位' if a.get('applying') else '出相位'} |"
            for a in (chart.get("aspects") or [])[:8]
        ]
        lines = [
            "# 西方本命盘（仅结构化结果）",
            "",
            f"- 出生：{inp.get('solar_date', '-')} {inp.get('local_time', '-')}（UTC "
            f"{inp.get('utc', '-')}，时区 {inp.get('tz_offset_minutes', '-')} 分钟）；"
            f"{inp.get('place') or '未命名地点'}（{inp.get('latitude')}, {inp.get('longitude')}）",
            f"- 上升：{(angles.get('上升') or {}).get('sign', '-')} "
            f"{(angles.get('上升') or {}).get('deg_in_sign', '-')}°；"
            f"天顶：{(angles.get('天顶') or {}).get('sign', '-')} "
            f"{(angles.get('天顶') or {}).get('deg_in_sign', '-')}°",
            f"- 宫制：{ruleset.get('house_system', '-')}；黄道：{ruleset.get('zodiac', '-')}；"
            f"星历：{ruleset.get('ephemeris', '-')}",
            "",
            "| 星体 | 星座 | 度数 | 宫位 | 逆行 | 尊贵 |",
            "|---|---|---|---|---|---|",
            *rows,
            "",
            "| 相位 | 类型 | 容许度 | 状态 |",
            "|---|---|---|---|",
            *aspect_rows,
            "",
            f"- 元素：{bal.get('elements', {})}",
            f"- 形态：{bal.get('modalities', {})}",
            f"- 本盘未复现：{'；'.join(_astro_out_of_scope()) or '-'}",
        ]
        for w in chart.get("warnings") or []:
            lines.append(f"- ⚠️ {w}")
        return "\n".join(lines)

    return f"# 结构化结果\n\n（不支持的类型：{kind}）"


def _quality_instruction(findings: list) -> str:
    lines = ["上一版报告未通过**表达质量**校验（不是盘面错误）。逐条修正后重新输出完整报告："]
    for f in findings[:10]:
        lines.append(f"- [{f.kind}] 「{f.text[:60]}」：{f.reason}")
    lines.append(
        "修正要点："
        "① 锚点值必须在本句正文里被说出来（不要句尾贴一个与内容无关的锚点）；"
        "② 没有锚点的判断句一律删掉或补上依据；"
        "③ 每条建议必须同时有 [时间窗] [动作] [可观察结果]；"
        "④ 总览只复述盘面事实，不写判断，且不超过字数上限；"
        "⑤ 讲「空」时用空值锚点（`行星.<名>.尊贵=无`、`宫.<n>.行星=无`、`宫.<名>.主星=空宫`），"
        "不要拿星座/宫头这类别的字段当依据；数字要写出来（「第 4 宫」而不是「同宫」）；"
        "⑥ 灾难化的说法（破财、惨重、危机、厄运、注定…）换成可核对的具体表述"
        "（支出超出预估、摩擦变多、进度延后、睡眠变浅），保留时间窗与可观察结果。"
    )
    return "\n".join(lines)


def build_reading(
    kind: str,
    chart: dict,
    provider: LLMProvider,
    *,
    max_rewrites: int = 1,
    temperature: float = 0.6,
    max_tokens: int = 2600,
) -> ReadingOutcome:
    if kind not in READING_KINDS:
        raise ValueError(f"不支持的解读类型：{kind}")

    messages = build_messages(kind, chart)
    meta: dict = {}
    text = collect(provider, messages, meta=meta, temperature=temperature, max_tokens=max_tokens)

    # 1) 自伤信号：无论模型写得多好，先覆盖
    safety = check_safety(text)
    if safety.crisis:
        return ReadingOutcome(
            kind=kind, text=pick_crisis_response(),
            safety=safety.to_dict(), facts={}, crisis=True, rewrites=0,
            attempts=[_audit(1, safety, None)],
        )

    facts = fact_check(text, chart, kind)
    quality = scan_quality(text, kind=kind, overview_limit=OVERVIEW_LIMITS.get(kind, 100))
    truncated = meta.get("finish_reason") == "length"
    blank = not text.strip()
    attempts = 0
    audits = [_audit(1, safety, facts, meta=meta)]

    # 2) 重写：安全 > 事实 > 空输出 > 截断 > 表达质量（巴纳姆/锚点装饰/建议三段式）
    while (safety.requires_rewrite or facts.requires_rewrite or quality or truncated or blank) \
            and attempts < max_rewrites:
        attempts += 1
        if safety.requires_rewrite:
            instruction = safety_rewrite_instruction(safety)
        elif facts.requires_rewrite:
            instruction = fact_rewrite_instruction(facts)
        elif blank:
            instruction = _blank_instruction(meta)
        elif truncated:
            instruction = _truncation_instruction(meta)
        else:
            instruction = _quality_instruction(quality)
        rewrite_messages: list[Message] = [
            *messages,
            Message("assistant", text),
            Message("user", instruction),
        ]
        rewrite_meta: dict = {}
        # 预算再宽一点：重写要读上一版全文，思考量通常大于首写
        rewritten = collect(
            provider, rewrite_messages, meta=rewrite_meta,
            temperature=0.2, max_tokens=max(max_tokens, 4096),
        )
        if not rewritten.strip():
            # 模型这次什么正文都没给（常见于预算全被思考吃光）。
            # 绝不能拿空文本覆盖已经拿到的报告——那是把"有"变成"没有"。
            audits.append(_audit(attempts + 1, safety, None, meta=rewrite_meta))
            break
        text = rewritten
        meta = rewrite_meta
        safety = check_safety(text)
        if safety.crisis:
            return ReadingOutcome(
                kind=kind, text=pick_crisis_response(),
                safety=safety.to_dict(), facts={}, crisis=True, rewrites=attempts,
                attempts=audits + [_audit(attempts + 1, safety, None, meta=meta)],
            )
        facts = fact_check(text, chart, kind)
        quality = scan_quality(text, kind=kind, overview_limit=OVERVIEW_LIMITS.get(kind, 100))
        truncated = meta.get("finish_reason") == "length"
        blank = not text.strip()
        audits.append(_audit(attempts + 1, safety, facts, meta=meta))

    # 3) 仍不通过 → 先试着只删掉越界的句子；删完能过就交，过不了才降级。
    #    注意：只有"纯事实类越界"才走这条路。安全与表达质量的问题删不掉
    #    （巴纳姆空话、建议缺时间窗），删句对它们无效，只能降级。
    if facts.requires_rewrite and not _quality_is_fatal(quality) and not safety.requires_rewrite:
        candidate, info = drop_unsupported(text, facts, chart, kind)
        if info.get("ok"):
            after = info["facts"]
            return ReadingOutcome(
                kind=kind,
                text=candidate + DROPPED_NOTICE.format(dropped=info["dropped"]),
                safety=safety.to_dict(),
                facts={**after.to_dict(), "quality": [f.as_dict() for f in quality],
                       "dropped_sentences": info["dropped"]},
                degraded=False,
                rewrites=attempts,
                attempts=audits,
            )

    # 4) 仍不通过 → 降级为纯结构化输出
    quality_fatal = _quality_is_fatal(quality)
    if safety.requires_rewrite or facts.requires_rewrite or quality_fatal or blank:
        return ReadingOutcome(
            kind=kind,
            text=render_chart_only(kind, chart) + DEGRADE_NOTICE.format(attempts=attempts),
            safety=safety.to_dict(),
            facts={**facts.to_dict(),
                   "quality": [f.as_dict() for f in quality]},
            degraded=True,
            rewrites=attempts,
            attempts=audits,
        )

    # 5) 只是被截断（内容本身没出错）→ 交出写到的部分，但必须自报"这是删节版"。
    #    悄悄把半份报告渲染成完整报告，是这套系统里最容易骗过自己的失败方式。
    if truncated:
        text = text.rstrip() + TRUNCATED_NOTICE.format(tokens=max_tokens)

    return ReadingOutcome(
        kind=kind, text=text,
        safety=safety.to_dict(),
        facts={**facts.to_dict(),
               "quality": [f.as_dict() for f in quality],
               "quality_fatal": False,
               "truncated": truncated},
        degraded=False, rewrites=attempts, attempts=audits,
    )
