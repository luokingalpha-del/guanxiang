"""段级校验：一段话刚生成完就判它合不合格。

与报告时代的三道闸门是同一套判据，只是粒度从"整篇"变成"这一段"：

| 段 | 判什么 | 用到的现成组件 |
|---|---|---|
| verdict | 锚点值有没有真的被用到；是否巴纳姆空话 | `barnum.scan_barnum` |
| reason | 锚点对不对（值错、字段不存在、提到盘外对象） | `verify.check_anchors` / `check_entities` |
| advice | 时间窗 + 动作 + 可验证结果，三者缺一 | 本文件的 `parse_suggestions` |

**多体系锚点要路由到各自的盘**：`[八字.…]` 只能对八字盘校验，拿紫微盘去核对
会把正确锚点判成 `path_not_found`。这是报告时代踩过的坑，这里按前缀分流。
"""

from __future__ import annotations

import re

from engine.reading import form as report_form
from engine.reading.barnum import TIME_WINDOW_RE, scan_barnum, split_sentences
from engine.reading.verify import (
    ANCHOR_RE,
    KIND_BY_PREFIX,
    check_anchors,
    check_entities,
    missing_namespaces,
    strip_anchors,
)

# 前缀→模块名与"有哪些前缀"都**只从 verify 取**：此前这里各写一份，
# 两边都漏了「卦」，于是卦的锚点匹配得到却路由不到盘（等于不校验）。
PREFIX_TO_KIND = KIND_BY_PREFIX
# 只抓前缀，不管值——用来判断"这段在讲哪个体系"；前缀清单从同一处派生，
# 免得以后再出现"verify 认、这里不认"。
ANCHOR_PREFIX_RE = re.compile(
    r"\[(" + "|".join(KIND_BY_PREFIX) + r")\.")

SUGGESTION_RE = re.compile(
    r"^\s*(?:\d+[.、)）]|[-*])?\s*"
    r"[\[【](?P<when>[^\]】]{2,40})[\]】]\s*"
    r"(?P<do>.{4,200}?)"
    # 句末的 `。`／`；` 不是格式错误，但会让 `\s*$` 直接匹配失败——
    # 真实模型就因为多写了一个句号，被判定"建议不合格式"，整份解读降级。
    r"(?:[（(]\s*自检\s*[:：]\s*(?P<verify>[^）)]{2,120})[）)])?[。．.；;]?\s*$"
)

# 第三要素（可验证结果）的两种合法写法。
#
# 以前只认字面 `（自检：…）`。真跑测里模型写「[2026-11-27 至 2026-12-11] 每天睡前用
# 3 分钟记下当天答应别人的事…，两周后看比例是否超过 1:1。」——三要素齐全，
# 只因少一个括号就被判不合格，整页打上"降级"（docs/28 §4.6，用户 2026-11-26 定：放宽解析器）。
#
# 放宽的边界：从句末小句里认"可核对的那半句"，必须**同时**满足两条——
# 有观察动作（看/记录/截图…）**且**有能核对的标尺（数字、比例、超过/低于、是否）。
# 只有动作（"看看效果"）或只有标尺（"两周内"）都不算，避免把空话放进来。
OBSERVE_VERBS = ("回看", "复查", "复盘", "检查", "核对", "对照", "记录", "记下",
                 "记账", "统计", "数一数", "截图", "留存", "打分", "计时", "标记",
                 "标出", "测一下", "看")
CHECKABLE_RE = re.compile(
    r"(\d|比例|次数|天数|几件|几笔|几次|几成|超过|少于|低于|高于|达到|不到|"
    r"不少于|不多于|是否|对比|差距|[≥≤><])")
CLAUSE_SPLIT = re.compile(r"[，,；;。．.！!？?、]")
# 建议条目后面可以跟一行「依据：…」（≤24 字），用来说明"这条建议来自上面哪条结构"。
# 它是**可选**的：没有这一行不影响三要素判定，只影响卡片上少一行解释。
ADVICE_WHY_RE = re.compile(r"^\s*(?:依据|为什么|↳|└|└─)[：:]?\s*(?P<why>.{4,40})[。．.]?\s*$")


def _verify_from_prose(text: str) -> str:
    """从建议句里抽出"可核对的那半句"；抽不出就返回空串（宁缺勿滥）。"""
    clauses = [c.strip() for c in CLAUSE_SPLIT.split(text or "") if c.strip()]
    for clause in reversed(clauses[-2:]):        # 可验证结果通常压在句末
        if len(clause) < 5:
            continue
        if any(verb in clause for verb in OBSERVE_VERBS) and CHECKABLE_RE.search(clause):
            return clause
    return ""


def parse_suggestions(text: str) -> list[dict]:
    """把建议段解析成 [{when, do, verify, source}]；不合格式的行直接丢弃（不猜）。"""
    items: list[dict] = []
    lines = (text or "").split("\n")
    for index, line in enumerate(lines):
        m = SUGGESTION_RE.match(line.strip())
        if not m:
            continue
        verify = (m.group("verify") or "").strip()
        source = "marker"
        if not verify:
            verify = _verify_from_prose(m.group("do"))
            source = "prose"
        if not verify:
            continue                      # 三要素缺"可验证"就不算合格建议
        # 「依据」行只认紧跟其后的那一行；中间隔了空行也认，隔了别的内容就不认——
        # 宁可不显示，也不把上一段的句子安到这条建议头上。
        why = ""
        for follow in lines[index + 1: index + 3]:
            stripped = follow.strip()
            if not stripped:
                continue
            hit = ADVICE_WHY_RE.match(stripped)
            if hit:
                why = hit.group("why").strip()
            break
        items.append({"when": m.group("when").strip(),
                      "do": m.group("do").strip(),
                      "verify": verify,
                      "why": why,
                      # 记下这条是"显式标注"还是"从句子里认出来的"：
                      # 后者占比一高，就说明该把格式在提示词里再讲清楚。
                      "source": source})
    return items


def _anchors_of(text: str, charts: dict) -> list[dict]:
    """把每个锚点路由到它所属体系的盘上校验。

    两条路径：
    1. 该体系的盘在场 → 正常校验（值错/字段错都报）；
    2. 该体系的盘**不在场** → 报 `namespace_absent`，不再静默 `continue`。

    第 2 条是修的洞：太阳星座模式下模型写 `[占星.上升.星座=处女]` 时，
    旧代码因为"没有星盘可比"直接放过，于是这条引用一路进报告——
    值可能对，但它指的数据源在本会话里不存在（docs/34）。
    """
    errors: list[dict] = []
    for match in ANCHOR_RE.finditer(text or ""):
        kind = PREFIX_TO_KIND.get(match.group(1))
        chart = (charts or {}).get(kind) if kind else None
        if chart is None:
            continue                       # 由 missing_namespaces 单独报（带改写建议）
        from engine.reading.verify import anchor_view

        errors.extend(check_anchors(match.group(0), anchor_view(kind, chart)))
    return errors


def _entities_of(text: str, charts: dict) -> list[dict]:
    """只拿**这段文字真正在讲的体系**的盘去核对。

    之前是把文本挨个喂给每张盘：八字段落里写"2026 丙午"，
    拿去紫微盘比，紫微盘没有丙午这个宫位干支，于是报"盘面没有这个对象"——
    模型写对了字，却因为跨体系比对被判编造。哪个体系在场由锚点前缀决定。
    """
    mentioned = {PREFIX_TO_KIND[p] for p in re.findall(ANCHOR_PREFIX_RE, text or "")}
    targets = {k: c for k, c in (charts or {}).items() if k in mentioned} or dict(charts or {})
    errors: list[dict] = []
    for kind, chart in targets.items():
        if kind == "tarot":
            continue
        if kind == "synastry":
            # 合盘没有"一个人的盘面"，单盘的 allowed_ganzhi/星曜表都不能直接套：
            # 只拿一张盘去核对，会把另一方正确的干支判成编造。走合盘专用的两盘合并词表。
            from engine.reading.synastry_view import check_entities as check_synastry

            try:
                errors.extend(check_synastry(text, chart))
            except Exception:               # noqa: BLE001
                continue
            continue
        try:
            errors.extend(check_entities(text, chart, kind))
        except Exception:                   # noqa: BLE001 — 实体校验不该阻断生成
            continue
    return errors


# 「结论有没有具体内容」不能只靠数字与时间窗判。
# 真跑测里这句被判成空洞：「身弱伤官格，靠水木托底；眼下乙酉大运，宜先稳住节奏再谈扩张。」
# 它没有阿拉伯数字、没有日期、也没挂锚点，但每个名词都是本盘才成立的（伤官格/乙酉大运）——
# 换一张盘就不成立，这就是"具体"。所以把**盘面专名**也算作具体性证据（docs/28 §4.6）。
SHI_SHEN_TERMS = ("比肩", "劫财", "食神", "伤官", "偏财", "正财",
                  "七杀", "正官", "偏印", "正印")
ASTRO_TERMS = ("太阳", "月亮", "水星", "金星", "火星", "木星", "土星",
               "天王星", "海王星", "冥王星", "上升", "天顶")
PALACE_TERMS = ("命宫", "身宫", "兄弟", "夫妻", "子女", "财帛", "疾厄",
                "迁移", "仆役", "官禄", "田宅", "福德", "父母")
# 塔罗与星座原来不在表里，后果不是"少判一次"，而是**把好输出判成坏输出**：
# 实测 t3/t6 两份塔罗满篇「圣杯九」「隐士」「逆位」却被判 `hollow_verdict`，
# 并因此 `degraded=true`（2/6 误判降级）。牌名与星座名同样是"换一张盘/换一副牌就不成立"的专名，
# 标准与十神、宫名完全一致，没有理由只在八字紫微上认。
TAROT_TERMS = ("大阿卡纳", "小阿卡纳", "正位", "逆位", "权杖", "圣杯", "宝剑", "星币",
               "愚者", "魔术师", "女祭司", "皇后", "皇帝", "教皇", "恋人", "战车",
               "力量", "隐士", "命运之轮", "正义", "倒吊人", "死神", "节制", "恶魔",
               "塔", "星星", "月亮", "太阳", "审判", "世界",
               "权杖一", "权杖二", "权杖三", "权杖四", "权杖五", "权杖六", "权杖七",
               "权杖八", "权杖九", "权杖十", "权杖侍从", "权杖骑士", "权杖王后", "权杖国王",
               "圣杯一", "圣杯二", "圣杯三", "圣杯四", "圣杯五", "圣杯六", "圣杯七",
               "圣杯八", "圣杯九", "圣杯十", "圣杯侍从", "圣杯骑士", "圣杯王后", "圣杯国王",
               "宝剑一", "宝剑二", "宝剑三", "宝剑四", "宝剑五", "宝剑六", "宝剑七",
               "宝剑八", "宝剑九", "宝剑十", "宝剑侍从", "宝剑骑士", "宝剑王后", "宝剑国王",
               "星币一", "星币二", "星币三", "星币四", "星币五", "星币六", "星币七",
               "星币八", "星币九", "星币十", "星币侍从", "星币骑士", "星币王后", "星币国王")
ZODIAC_TERMS = ("白羊", "金牛", "双子", "巨蟹", "狮子", "处女",
                "天秤", "天蝎", "射手", "摩羯", "水瓶", "双鱼")
GANZHI_RE_SEG = re.compile(r"[甲乙丙丁戊己庚辛壬癸][子丑寅卯辰巳午未申酉戌亥]")


def _has_substance(text: str, charts: dict | None = None) -> bool:
    """有没有"具体内容"：数字、时间窗、锚点，或**盘面专名**（干支/十神/星曜/宫名）。

    这是针对**结论段**的判据。"你是一个有潜力的人"之所以是失败输出，
    不是因为命中了几个泛词，而是因为它不含任何可核对的东西——
    把整句换成一个具体时间窗/数字/盘面名词，它就立刻有了信息量。
    """
    if re.search(r"\d", text) or TIME_WINDOW_RE.search(text) or ANCHOR_RE.search(text):
        return True
    if GANZHI_RE_SEG.search(text):
        return True
    terms = (SHI_SHEN_TERMS + ASTRO_TERMS + PALACE_TERMS
             + TAROT_TERMS + ZODIAC_TERMS + tuple(_ziwei_star_terms()))
    return any(term in text for term in terms)


def _ziwei_star_terms() -> list[str]:
    """紫微星曜名（主星 + 辅星），供"结论是否具体"判定用。"""
    from engine.ziwei.constants import MAJOR_STARS, MINOR_STARS

    return list(MAJOR_STARS) + list(MINOR_STARS)


# ── 引文有没有真的引出来（`quote:not_verbatim`）──────────────────────────────
# 与卡片路径**同一条判据、同一个 kind、同一套比对**（`engine/reading/quote_match.py`）。
#
# 为什么三段式也必须有：四个入口里塔罗与星座走 `stream_answer`，而 `answer.py` 里
# 只有卡片路径那一处 `check_card(...)`。P5-37 把塔罗韦特原文与星座 36 条读法送进
# 材料之后，**没有任何机械判据能看它们有没有被用上**——验不了等于没做。
#
# 这条判据要回答的不是"补齐了没有"，而是：**我们把原文交出去了，写手有没有真的
# 交给读者。** 所以它只在"确实发出去过的原文"上跑（`_quote_sources_for_segment`）。

# 只在这两段上判。**建议段不计**：在建议里出现原文片段是正常的（"原文说『…』，
# 所以你今天先做这一件"），在那里报就是误报；而结论段讲"这盘是什么"、依据段讲
# "我凭什么这么说"，原话该不该出现，答案唯一。
QUOTE_SEGMENTS = ("verdict", "reason")
_SEGMENT_LABEL = {"verdict": "结论", "reason": "依据"}
# 「你」判据的覆盖段：结论 / 依据 / 建议。
# 提示词的共用口径是"正文一律说明书写法"，只判结论等于把同一句话赶到另一段——
# 实测（`docs/78a` 发现 3）星座 career 那轮就是把免责声明挪进依据段躲过的。
SUBJECT_YOU_SEGMENTS = {"verdict": "结论", "reason": "依据", "advice": "建议"}


def _quote_sources_for_segment(charts: dict) -> dict[str, list[tuple[str, str]]]:
    """本会话**确实送到写手手里**的原文：体系 kind → [(段标签, 原文)]。

    四张来源表全部复用卡片路径那份，不在这里重写一遍：
    - 卦：`texts.available` 为真时的卦辞 + 各条爻辞（爻名先剥掉，见 `cards._yao_quotes`）；
    - 八字 / 紫微：`knowledge` 里能裁成判据卡、**且申报了原典落点**（`is_canonical`）
      的那几条 `evidence.text`，与 `judgment_cards.cards_from` 每体系上限同源——
      查第 7 条等于要求模型引用它没见过的原文；
    - 星座：**不参与**。36 条的 `evidence.text` 是我们自己的通行说法
      （`rules_zodiac` 全部 `is_canonical=False`，没有底本），要求写手逐字引它，
      测的就不是"原文有没有交给读者"，而是"会不会复读我们的话"；
    - 塔罗：`cards._tarot_quotes`，它自带"写手到底有没有拿到"那道闸门。
    """
    from engine.orchestrator.cards import _quote_sources, _tarot_quotes

    sources = dict(_quote_sources(charts or {}))
    tarot = _tarot_quotes((charts or {}).get("tarot"))
    if tarot:
        sources["tarot"] = tarot
    return sources


def _quote_findings(seg: str, text: str, charts: dict,
                    *, siblings: dict[str, str] | None = None) -> list[dict]:
    """结论/依据段里，本会话给过的原文有没有一句被逐字引到（一个体系最多报一条）。

    聚合口径与卡片路径共用 `quote_match.quote_audit()`：该体系所有 ≥
    `QUOTE_MIN_CHARS` 的原文段都没被逐字引到才报；全段都短于下限 → 判不了、不报；
    引到一段就够（契约是"要引就整句照抄"，不是"每段都出现"）。
    建议段与整篇形态检查（`form`）不在 `QUOTE_SEGMENTS` 里，一律不判。

    同一段正文还跑第二条判据 `quote:truncated`（P5-45，"引了前半句、掐了尾巴"），
    它的聚合口径按**原文段**逐条报（`quote_match.quote_truncations`）。两条互斥：
    截断的前提是"引到了"，而 `not_verbatim` 只在"没引到"时报。

    **依据段若是合规弃权，`not_verbatim` 不报**（P5-48，与卡片路径同一条边界）。
    契约（P5-46）允许"不引但说明理由"，所以在那一格上再说"要引就整句照抄"就是
    在要求写手做契约刚刚允许他不做的事。判定不在这里：`quote_match.slot_abstained()`
    就是 `quote_slot()` 的是非题，与 `_slot_findings` 同源。

    只在 `SLOT_SEGMENT`（依据段）上豁免，结论段**不因自己**的一句弃权语免责：
    槽只长在依据段上（P5-46 定案，见 `SLOT_SEGMENT` 的注释），写在结论段里的
    弃权语既不能替依据段交代，也不改变"结论段没抄原话"这个事实。

    **结论段读兄弟段（P5-52）**：一份解读里依据段若对某个体系写了合规弃权，
    结论段就不再为同一个体系报 `not_verbatim`——契约允许这一份不引，结论段
    跟着免责是"整份"这件事，不是"这一段"。兄弟段由调用方给（`answer._close_segment`
    传整份 `buffers`）；单独调用不带 `siblings` 时行为与 P5-48 完全一致。
    注意这里**只读兄弟段自己的弃权状态**，不看结论段自己写没写弃权语：
    `slot_abstained()` 判的是"这一段交代了没有"，替别段算命就是把豁免放宽。

    不合规的照旧报（空槽 / 弃权没理由 / 只贴锚点），而且此时两条判据会同时报——
    一条说"你没引"，一条说"你弃权不合规"，是两个不同的事实，不是重复。
    """
    if seg not in QUOTE_SEGMENTS or not text.strip():
        return []
    from engine.orchestrator.cards import QUOTE_KIND, QUOTE_TRUNCATED_KIND
    from engine.reading.quote_match import quote_audit, quote_truncations, slot_abstained
    from engine.reading.verify import PREFIX_BY_KIND

    findings: list[dict] = []
    # 这一段是不是「依据」槽（`SLOT_SEGMENT`）——下面用到时它与 `_slot_findings`
    # 读同一个常量，改一处两处一起动。
    is_slot_segment = seg == SLOT_SEGMENT
    # 兄弟段的依据正文：结论段的豁免读它（P5-52）。只有结论段读，理由见 docstring。
    sibling_slot = str((siblings or {}).get(SLOT_SEGMENT) or "")
    exempt_by_sibling = seg == "verdict" and bool(sibling_slot.strip())
    for kind, segments in _quote_sources_for_segment(charts).items():
        audit = quote_audit(segments, text)
        # 豁免有且只有两个来源：本段自己是槽且合规弃权，或（结论段）兄弟依据段
        # 对该体系合规弃权。两处都问 `slot_abstained()`，没有第二套判法。
        excused = ((is_slot_segment and slot_abstained(text, segments))
                   or (exempt_by_sibling and slot_abstained(sibling_slot, segments)))
        if audit["judged"] and not audit["quoted"] and not excused:
            given = "、".join(audit["labels"])
            findings.append({
                "kind": QUOTE_KIND,
                "code": "not_verbatim",
                "system": kind,
                "segments": audit["labels"],
                "quote_head": audit["head"],
                "overlap": audit["best_run"],
                "reason": (f"{_SEGMENT_LABEL.get(seg, seg)}段里一句原话都没照抄："
                           f"本会话给过{PREFIX_BY_KIND.get(kind, kind)}的原文（{given}），"
                           f"最接近的是「{audit['best_label']}」，"
                           f"开头「{audit['head']}…」，只连续对得上 {audit['best_run']} 个字。"
                           "要求是「要引就整句照抄」——材料送到写手，"
                           "不等于读者读到了原文"),
                "detail": audit["best_quote"],
                # advisory，逐层都 advisory：
                # - 不 fatal：`answer._is_fatal` 只认事实类与空洞类，这条不在里面；
                # - **不重写**：`answer.ADVISORY_KINDS` 里有它（P5-38 定案）。代价是实测来的：
                #   不豁免时会触发整段重写——塔罗样本把 100+ 词的英文 PKT 原句塞进了中文
                #   结论段，星座样本重写两次仍报（只对上 5 个字）。用改文章去满足一个风格
                #   度量，代价由读者承担；
                # - 与卡片路径同一个出口（`cards.STYLE_KINDS`，只进 metrics）。
                "severity": "advisory",
            })
        for hit in quote_truncations(segments, text):
            findings.append({
                "kind": QUOTE_TRUNCATED_KIND,
                "code": "truncated",
                "system": kind,
                "segment": hit["label"],
                "quoted": hit["quoted"],
                "tail": hit["tail"],
                "quoted_chars": hit["quoted_chars"],
                "tail_chars": hit["tail_chars"],
                "ratio": hit["ratio"],
                "reason": (f"{_SEGMENT_LABEL.get(seg, seg)}段把"
                           f"{PREFIX_BY_KIND.get(kind, kind)}的「{hit['label']}」掐掉了尾巴："
                           f"引到「{hit['quoted']}」为止，砍掉「{hit['tail']}」"
                           f"（{hit['quoted_chars']}/{hit['quoted_chars'] + hit['tail_chars']}"
                           f" 字，{hit['ratio']:.0%}）。这半句按原样在原文里查不到——"
                           "要么整句照抄，要么用「……」标明省了哪半句"),
                "detail": hit["source"],
                # advisory，与卡片路径同一套理由：
                # - 不 fatal：读者没读到完整的原话，但这一段仍有内容、锚点照旧可核；
                # - **不重写**（`answer.ADVISORY_KINDS`）：引用类度量触发重写的代价是
                #   P5-38 实测出来的——重写会把英文原句塞进中文正文。修法是"把同一句抄完"，
                #   而整段重写不知道要抄哪一句；
                # - 出口与 `not_verbatim` 相反：这条进 `quality`（读者核不到）而不是
                #   `style`（见 `cards.STYLE_KINDS` 的注释）。
                "severity": "advisory",
                "segment_label": _SEGMENT_LABEL.get(seg, seg),
            })
    return findings


# ── 正文里逐字原文占了多少字（`quote:overweight`，P5-49）──────────────────────
#
# 判**多了没有**，不是"有没有"：前两条（`not_verbatim` / `truncated`）与「槽」
# （`slot_missing`）都在这 24 份样本上安静，因为它们问的都是"引没引"。
# P5-47 暴露的是反面：塔罗依据段把韦特 PKT 的整句英文原样贴进来（实测一段 3 句、
# 每句 60–200 字符），中文解读被切成"中文一句＋英文一段"。
#
# **判哪几段**：与引文判据同一个集合 `QUOTE_SEGMENTS`（`verdict` 与 `reason`），
# 建议段不判（建议里的引用是正常的，理由见那个常数的注释）。
#
# 依据段**照判**，这一条是本批最容易搞错的地方，所以把数据写在这里：
# `_tools/_scratch/p549_measure.py` 拿 P5-47 的 24 份样本逐段量占比，
# **英文墙 7 处全部落在 reason 段，verdict 段 12 份一律 0%**（`p549_measure.txt`）。
# 豁免 reason 段 = 这条判据在这批样本上一份都报不出来，等于没做。
# 豁免的是**卡片路径那一行「依据：」**（`Card.basis`，`cards._reader_prose` 不算它）
# ——那里的引文是 P5-46 刚强制的、合规的；而 reason 段是整段散文，读者要读的就是它。
#
# 出口：advisory + `answer.ADVISORY_KINDS`（不重写）。理由与另外三条引用类判据
# 一字不差（P5-38 血账）：引用类度量一旦触发重写，重写会把英文原句塞进中文正文。
# 三段式没有卡片路径那套 `quality`/`style` 两桶——advisory 一律进 `ev.segment` 的
# 黄条（`detail`），所以这里不需要（也不能）再声明一次出口桶。
def _overweight_findings(seg: str, text: str, charts: dict) -> list[dict]:
    """这一段正文里，逐字原文占的字数超了上限没有（`quote:overweight`）。

    与 `_quote_findings` 同一份原文来源（`_quote_sources_for_segment`），
    但**按体系逐条报**而不是一个体系只报一条：占比是相加的物理量，
    哪几个体系一起把正文填满，报告就要说出是哪几句（`per_label`）。

    边界与那两条一致：本会话没给过原文就一条都不报；原文全短于
    `QUOTE_SHARE_WINDOW` 时 `judged=False`，闭嘴（"宁可不判"）。
    **不改写正文、不截断原文**：只报占比与占了字的段标签。
    """
    if seg not in QUOTE_SEGMENTS or not text.strip():
        return []
    from engine.orchestrator.cards import QUOTE_OVERWEIGHT_KIND
    from engine.reading.quote_match import QUOTE_SHARE_LIMIT, quote_share
    from engine.reading.verify import PREFIX_BY_KIND

    findings: list[dict] = []
    for kind, segments in _quote_sources_for_segment(charts).items():
        data = quote_share(segments, text)
        if not data["judged"] or data["share"] <= QUOTE_SHARE_LIMIT:
            continue
        worst = sorted(data["per_label"].items(), key=lambda item: -item[1])
        findings.append({
            "kind": QUOTE_OVERWEIGHT_KIND,
            "code": "overweight",
            "system": kind,
            "share": data["share"],
            "quoted_chars": data["chars"],
            "body_chars": data["body_chars"],
            "segments": data["labels"],
            "reason": (f"{_SEGMENT_LABEL.get(seg, seg)}段正文 "
                       f"{data['chars']}/{data['body_chars']} 字是"
                       f"{PREFIX_BY_KIND.get(kind, kind)}原文的逐字照搬"
                       f"（{data['share']:.0%}，上限 {QUOTE_SHARE_LIMIT:.0%}）："
                       f"堆进来的是「{'、'.join(label for label, _n in worst)}」。"
                       "引一句来核对是契约要求的，把整段原文当正文贴进来是另一回事"
                       "——读者拿到的是要自己读原文才能读懂的解读"),
            "detail": "、".join(f"{label} {count} 字" for label, count in worst),
            # advisory + `answer.ADVISORY_KINDS`：**不重写**。P5-38 的血账：
            # 引用类度量触发重写，重写会把英文原句塞进中文正文——修"英文墙"的动作
            # 把墙加高了，这是实测过的。
            "severity": "advisory",
            "segment_label": _SEGMENT_LABEL.get(seg, seg),
        })
    return findings


# 只在这**一段**上判「槽」：依据段就是卡片路径的「依据：」行在三段式里的对应物
# （它讲"我凭什么这么说"）。结论段不判，两条理由：
# 1. 卡片路径的槽也只在依据行上——两条路径必须是同一个落点，否则"契约改了有没有效"
#    在两侧量到的不是同一件事；
# 2. 结论段已经有 `quote:not_verbatim` 一条（`_quote_findings` 对 verdict 与 reason
#    各判一条），再加一条会在同一段上刷两句几乎一样的话，
#    而 `tests/test_quote_segment.py` 钉着"一段只有一条引文 finding"这个粒度。
SLOT_SEGMENT = "reason"


def _slot_findings(seg: str, text: str, charts: dict) -> list[dict]:
    """依据段有没有交代原典：抄一句，还是写一句弃权语＋理由（P5-46）。

    与卡片路径同一条判据、同一个 kind、同一份比对（`quote_match.quote_slot`）——
    两侧各写一遍的话，"什么算弃权语""理由算不算给了"会立刻分叉，
    而分叉之后两边都"看起来对"（本模块 `_quote_findings` 已经为同一个理由写过一次）。

    与 `_quote_findings` 的两处**故意不同**：

    1. **原文来源取全部体系的并集**，不按体系逐条判：依据段只有一段，它引到哪个体系
       的原话都算交代了这一格；按体系报会把"引了塔罗、没引卦"算成躲。
    2. **一段只报一条**，理由同卡片侧（一行只有一处修法）。

    边界与 `quote:not_verbatim` 完全一致：本会话没给过原文（`_quote_sources_for_segment`
    为空）就一条都不报——"能引就必引"的前半句没有定义时，后半句无从谈起。
    """
    if seg != SLOT_SEGMENT or not text.strip():
        return []
    from engine.orchestrator.cards import QUOTE_SLOT_KIND
    from engine.reading.quote_match import SLOT_ABSTAIN_NO_REASON, SLOT_ABSTAINED, SLOT_QUOTED
    from engine.reading.quote_match import quote_slot

    sources = _quote_sources_for_segment(charts)
    segments = [pair for pairs in sources.values() for pair in pairs]
    if not segments:
        return []
    state = quote_slot(text, segments)
    if state["state"] in (SLOT_QUOTED, SLOT_ABSTAINED):
        return []

    given = "、".join(label for pairs in sources.values() for label, _q in pairs)
    if state["state"] == SLOT_ABSTAIN_NO_REASON:
        reason = (f"依据段写了弃权语「{state['abstain']}」，但没给理由："
                  "弃权语不带理由会变成新的套话——补一句为什么没有可引的原文"
                  "（哪张盘、缺哪一条、原文表里没有落点）")
    else:
        reason = (f"依据段既没有原文、也没有弃权语：本会话给过原文（{given}），"
                  + (f"最接近的是开头「{state['head']}…」，"
                     if state["head"] else "")
                  + "但这一段里既没抄一句，也没说明为什么不能引。"
                  "契约是必填二选一——能引就必引（逐字、整句），"
                  "不能引就写弃权语＋理由")
    return [{
        "kind": QUOTE_SLOT_KIND,
        "code": state["code"],
        "slot": state["state"],
        "reason": reason,
        "detail": given,
        # advisory，与 `not_verbatim` 同一档：不进 `_is_fatal`，**不触发重写**
        # （`answer.ADVISORY_KINDS`）。P5-38 的血账：引用类度量一旦触发重写，
        # 重写会把 100+ 词的英文 PKT 原句塞进中文正文。
        "severity": "advisory",
        "segment_label": _SEGMENT_LABEL.get(seg, seg),
    }]


# ── 依据引的原文值不值钱（`quote:padding`，P5-50）────────────────────────────
#
# 与卡片路径**同一条判据、同一个 kind、同一份实现**（`quote_match.quote_padding`）。
# 只判**依据段**：凑数说的是"这一格的交代值不值钱"，而三段式里只有依据段是槽
# （`SLOT_SEGMENT`，P5-46 定案）。结论段、建议段不判——它们不是「依据」。
#
# 跨卡复用（`reused`）**不在这里**：三段式只有一段依据，结构上不可能"两张卡引同一句"。
# 那一条挂在 `cards.check_cards` 的整篇一半上（`cards._padding_reuse_problems`）。


def _padding_findings(seg: str, text: str, charts: dict) -> list[dict]:
    """这一段的「依据」引的原文是不是凑数的：太短 / 只有吉凶断语（P5-50）。

    三条边界，前两条与 `_slot_findings` 完全一致：

    1. **只在依据段上判**（`SLOT_SEGMENT`）；结论段不是槽，那里引一句短的原文
       可能正是结论本身（"卦辞说『元亨』"），判它就是判文风。
    2. **本会话没给过原文就一条都不报**（`_quote_sources_for_segment` 为空）——
       "能引就必引"的前半句没有定义时，无从谈"引得够不够"。
    3. **只判确实引了的槽**：判据本体（`quote_match.quote_padding` 闸门 1）的边界，
       一个字没引到的归 `_quote_findings` 的 `not_verbatim` 与 `_slot_findings`
       的 `slot_missing`，本函数不重复报——同一段既说"你没引"又说"你引得短"，
       其中一句必然是假话。

    原文段取**全部体系的并集**（与 `_slot_findings` 同一条口径）：依据段只有一段，
    它引的是卦还是塔罗的原文都算这一格交代了，按体系分组只会把一段话判三遍。

    出口：advisory，**不重写**（`answer.ADVISORY_KINDS` 里有它）。P5-38 的血账：
    引用类度量一旦触发重写，重写会把英文原句塞进中文正文——而"换一句更有内容的
    原文来引"这件事，整段重写恰恰做不到（它不知道该引哪一句）。
    """
    if seg != SLOT_SEGMENT or not text.strip():
        return []
    from engine.orchestrator.cards import QUOTE_PADDING_KIND, _padding_reason
    from engine.reading.quote_match import quote_padding

    sources = _quote_sources_for_segment(charts)
    segments = [pair for pairs in sources.values() for pair in pairs]
    if not segments:
        return []
    hit = quote_padding(text, segments)
    if hit is None:
        return []
    return [{
        "kind": QUOTE_PADDING_KIND,
        "code": hit["code"],
        "segment": hit["label"],
        "quoted": hit["source"],
        "quoted_chars": hit["chars"],
        "reason": _padding_reason(hit, "依据段"),
        "detail": hit["source"],
        # advisory，逐层都 advisory：
        # - 不 fatal：`answer._is_fatal` 只认事实类与空洞类，这条不在里面；
        # - **不重写**（`answer.ADVISORY_KINDS`）：理由见上面那段（P5-38 血账）；
        # - 出口与卡片路径同桶（`cards.STYLE_KINDS`）：不点亮「· 待核」——
        #   引文是逐字的，读者核得到，问题不是"核不到"而是"核到了也没用"。
        "severity": "advisory",
        "segment_label": _SEGMENT_LABEL.get(seg, seg),
    }]


# ── 塔罗逐张牌的依据槽（`quote:card_slot_missing`，P5-52）───────────────────────
#
# `quote:slot_missing` 是**整段**依据的槽：一段里引了任意一张牌的原文就整段通过。
# 实测漏判（P5-47 A 臂 t4）：三张牌里两张引了 PKT、第三张「权杖侍从」244 字原文在手，
# 只按牌面读、一句弃权语都没有，而 `slot_missing=0`——它被同段其它牌的引用盖住了。
# 契约不需要改：`prompt_builder.TAROT_QUOTE_RULES` 早写着"这一张不引必须在「依据」
# 里写出来（弃权语＋理由）"，缺的只是机器判据（P5-46「能引就必引 / 不能引要说明」同源）。
#
# ## 段落与牌怎么对应：不新增契约，靠**句子点名了谁**
#
# 塔罗没有卡片路径那种「依据：」行，依据段是一段散文。对应关系不靠猜：
# - 每条牌的句子必带牌名（以及 `[塔罗.位置.<位>.牌=<名>]` 锚点，锚点里也含牌名）；
# - 引文常跟在下一句（"这张牌的引文讲的是「…」"），那一句**不点名任何牌**，并入上一张；
# - 一旦遇到点了别的牌名的句子就停——t4 里星币骑士的引文句出现在权杖侍从的锚点**之后**，
#   只有按"句子点名了谁"才分得开（按锚点切区间会把它算到权杖侍从头上）。
# 切句复用 `barnum.split_sentences()`，不在这里另写一套分句正则。
#
# ## 什么时候报（两条边界，宁可不判也不误报）
#
# 1. **整段已经没交代**（`quote_slot` 给 `DODGED` / `ABSTAIN_NO_REASON` / `EMPTY`）时
#    本函数闭嘴：`_slot_findings` 已经为这一段报了一条"整段既没引也没弃权"，
#    再按三张牌各报一条是同一件事刷三遍（P5-46 对卡片侧的取舍同此：一处修法一条）。
#    本函数只在**整段通过、某一张没通过**时开口——那正是漏判的那一格。
# 2. **整段合规弃权**不自动豁免每一张：契约允许的是"这一张不引要说出来"，一句只
#    点了某一张牌的弃权语，不能替其它牌交代（否则 P5-46 那个"一张牌盖住全段"的漏
#    判会在逐张这一层重新出现）。不点名任何牌的弃权句才按**整段的交代**算
#    （`unanchored`）——契约给的例子就是"这三张牌都是…，PKT 没有对应原句"这种写法。
#    这一档刻意选漏判方向：把紧挨着某张牌的一句话算成只替那张牌免责，会让其它牌
#    永远通过；但"只替一张牌免责"的弃权语已经不算宽——它自己说出了范围。
#
# 出口：`style`（`cards.STYLE_KINDS`）＋ advisory ＋ **绝不触发重写**
# （`answer.ADVISORY_KINDS`）。P5-38 的血账：引用类度量触发重写，重写会把英文原句
# 塞进中文正文；而且这一条的修法是"为这一张补一句"，整段重写不知道补哪一张。


def _tarot_card_slots(chart: dict) -> list[dict]:
    """这一手塔罗**每一张有原文的牌**：`{label, name, position, quote}`。

    原文与"写手到底拿到没有"那道闸门**不在这里**：直接复用 `cards._tarot_quotes`
    （它读 `llm_writer.FIELDS["tarot"]`，P5-39 起才有 `texts`）。本函数只多给两样：
    牌名（在依据段里认领句子）与牌位（报告里说清是哪一张）。
    `texts.cards[]` 与抽牌结果**按位同序**（`tarot_reference.texts_for` 保证），
    所以牌位按下标取，不按牌名反查——同一张牌在不同牌阵里可能出现在两个位置。
    """
    from engine.orchestrator.cards import _tarot_quotes

    allowed = list(_tarot_quotes(chart))
    if not allowed:
        return []
    # 生产路径的 chart 带 `draw`；离线重放（P5-47 的 SSE 日志）只有展示形状 `cards`。
    drawn = list((chart.get("draw") or {}).get("cards")
                 or chart.get("cards") or [])
    slots: list[dict] = []
    for index, block in enumerate((chart.get("texts") or {}).get("cards") or []):
        if not isinstance(block, dict):
            continue
        quote = str(block.get("quote") or "").strip()
        if not quote:
            continue
        orientation = str(block.get("orientation") or "正位")
        name = str(block.get("card") or "")
        label = f"{orientation}·{name or '牌'}"
        if (label, quote) not in allowed:
            continue
        position = ""
        if index < len(drawn) and isinstance(drawn[index], dict):
            position = str(drawn[index].get("position") or "")
        slots.append({"label": label, "name": name, "position": position,
                      "quote": quote})
    return slots


def _tarot_card_unit(sentences: list[str], name: str, names: set[str]) -> str:
    """这张牌在依据段里的「自己那几块」：点名它的句子 ＋ 紧跟的续句。

    `names` 是本手牌的全部牌名——续句一旦点了别的牌名就停，理由见上面那段注释
    （t4 星币骑士的引文句排在权杖侍从的锚点之后）。
    """
    if not name:
        return ""
    own = [index for index, sentence in enumerate(sentences) if name in sentence]
    if not own:
        return ""
    picked: set[int] = set()
    for index in own:
        picked.add(index)
        cursor = index + 1
        while cursor < len(sentences):
            sentence = sentences[cursor]
            if any(other and other in sentence for other in names):
                break
            picked.add(cursor)
            cursor += 1
    return "".join(sentences[index] for index in sorted(picked))


def _tarot_card_findings(seg: str, text: str, charts: dict) -> list[dict]:
    """塔罗依据段里，**某一张牌**既没引原文、也没写弃权语（`quote:card_slot_missing`）。

    只在依据段上判（`SLOT_SEGMENT`）；只在“整段通过了、某一张没通过”时开口
    （边界 1，见上面那段注释）；本会话没给过这家塔罗原文就一条都不报。
    """
    if seg != SLOT_SEGMENT or not text.strip():
        return []
    chart = (charts or {}).get("tarot")
    if not isinstance(chart, dict):
        return []
    slots = _tarot_card_slots(chart)
    if not slots:
        return []
    from engine.orchestrator.cards import QUOTE_CARD_SLOT_KIND
    from engine.reading.quote_match import (SLOT_ABSTAINED, SLOT_ABSTAIN_NO_REASON,
                                            SLOT_QUOTED, _quote_hit, quote_slot,
                                            slot_abstained)

    all_segments = [(slot["label"], slot["quote"]) for slot in slots]
    segment_state = quote_slot(text, all_segments)
    # 边界 1：整段本身没交代 → `_slot_findings` 已经报过，逐牌不再重复。
    # 边界 2 不在这里：整段合规弃权**不**自动豁免每一张（一句点了某一张的弃权语
    # 不能替其它牌交代），免责仍要逐张看它自己的句子或那句不点名任何牌的话。
    if segment_state["state"] not in (SLOT_QUOTED, SLOT_ABSTAINED):
        return []

    sentences = split_sentences(text)
    if not sentences:
        return []
    names = {slot["name"] for slot in slots if slot["name"]}
    unanchored = "".join(sentence for sentence in sentences
                         if not any(name in sentence for name in names))
    findings: list[dict] = []
    for slot in slots:
        label, quote = slot["label"], slot["quote"]
        quoted, run = _quote_hit(quote, text)
        if quoted:
            continue
        unit = _tarot_card_unit(sentences, slot["name"], names)
        state = quote_slot(unit, [(label, quote)])
        if state["state"] == SLOT_ABSTAINED:
            continue
        # 不点名任何牌的弃权句算整段的交代（边界 2 的后半；故意的漏判方向）。
        if unanchored and slot_abstained(unanchored, [(label, quote)]):
            continue
        head = (quote[:40] + "…") if len(quote) > 40 else quote
        detail = f"{label}（{slot['position'] or '牌位未知'}）原文：{head}"
        if state["state"] == SLOT_ABSTAIN_NO_REASON:
            code = state["code"]
            reason = (f"塔罗「{label}」这一张写了弃权语「{state['abstain']}」，但没给理由："
                      "一张牌一格的弃权语不带理由，就会变成每张牌都抄一遍的套话——"
                      "补一句这一张为什么不能引（档位、原文表里缺哪一段、逆位读法不出自原典）")
        elif not unit:
            code = "card_not_mentioned"
            reason = (f"依据段没有提到塔罗「{label}」这一张：本会话给过它 {len(quote)} 字"
                      "PKT 原文，而这一段既没有逐字引到、也没有为这一张写弃权语。"
                      "三张牌漏一张，读者会以为那一张不必交代")
        else:
            code = "no_quote_no_abstain"
            reason = (f"塔罗「{label}」这一张没有引到足够的原文、也没有写弃权语："
                      f"本会话给过它 {len(quote)} 字 PKT 原文，"
                      f"这一段里与它最接近的连续对齐只有 {run} 字（门槛是「整句照抄」）。"
                      "同一段依据里别的牌引到了，不能替这一张交代——"
                      "能引就把这一句抄完，不能引就写明这一张为什么不引")
        findings.append({
            "kind": QUOTE_CARD_SLOT_KIND,
            "code": code,
            "system": "tarot",
            "card": label,
            "position": slot["position"],
            "slot": state["state"],
            "reason": reason,
            "detail": detail,
            # advisory，逐层都 advisory（与 `quote:slot_missing` 同档）：
            # - 不 fatal：`answer._is_fatal` 只认事实类与空洞类；
            # - **不重写**（`answer.ADVISORY_KINDS`）：P5-38 血账，引用类度量触发重写
            #   会把英文原句塞进中文正文；
            # - 出口与 `quote:slot_missing` 同桶（`cards.STYLE_KINDS`，不点亮「· 待核」）。
            "severity": "advisory",
            "segment_label": _SEGMENT_LABEL.get(seg, seg),
        })
    return findings


# 深度版依据段的结构项。**只做提示，不判死**：
# 用户要的是"更深"，但这些是格式判断——把它判死等于"因为少写一个小标题，
# 整篇解读消失"，与 `_quality_is_fatal` 里 fear_framing 的取舍同一个道理。
# 真正会判死的仍然是锚点错、盘外对象、巴纳姆空话那几条。
_REASON_LAYERS = ("结构", "机制", "时间", "互证")
# 层标题的写法在实测里至少有五种：`**结构**`、`**结构：这盘是什么**`、`**三、互证与反证**`、
# `结构：`、`### 结构`。判"有没有分层"要认这些写法，否则一条规则会逼着模型改文风——
# 而它真正该做的只是把四层写全。
_BOLD_RE = re.compile(r"\*\*([^*]{1,24})\*\*")
# 行首写法有两种：`结构：甲木日主身弱…`（冒号后直接接正文）与 `结构`（整行只有标题）
_LINE_HEAD_RE = re.compile(r"^\s*#{0,4}\s*(?:[一二三四五]、|[0-9]+[.、)）])?\s*"
                           r"(结构|机制|时间|互证)(?:[与和、/].{0,8})?"
                           r"(?:\s*[：:]|\s*$)", re.MULTILINE)


def _reason_layers(text: str) -> list[str]:
    """认出依据段里真正写了哪几层。"""
    found: list[str] = []
    for run in _BOLD_RE.findall(text or ""):
        for layer in _REASON_LAYERS:
            if layer in run and layer not in found:
                found.append(layer)
    for match in _LINE_HEAD_RE.finditer(text or ""):
        layer = match.group(1)
        if layer not in found:
            found.append(layer)
    return found
# 注意：「互证」不能算——它是层名，写"三盘互证一致"恰恰是在抹平分歧
_BULLET_RE = re.compile(r"^\s*(?:[-·•]|\d+[.、)])\s+(.+)$", re.MULTILINE)
_COUNTER_WORDS = ("分歧", "不一致", "不一致处", "反证", "失效", "不成立", "另一派", "另一种取法",
                  "口径不同", "两种读法", "未算", "缺席", "存疑", "差别在于")
THIN_REASON_CHARS = 260          # 400–700 是目标，260 是"明显没按四层写"的下限


def _reason_structure_hints(text: str) -> list[dict]:
    """深度版依据段的三项结构提示（提示级，不判死）。"""
    out: list[dict] = []
    body = text or ""
    if len(body) < THIN_REASON_CHARS:
        out.append({
            "kind": "quality:thin_reason",
            "reason": (f"依据段只有 {len(body)} 字，深度版要求 400–700 字四层推演"
                       "（结构/机制/时间/互证与反证）"),
            "detail": body[:60],
        })
    hit = _reason_layers(body)
    if len(hit) < 3:
        out.append({
            "kind": "quality:unstructured_reason",
            "reason": ("依据段没有按**结构/机制/时间/互证与反证**四层写"
                       f"（只认出 {len(hit)} 层：{'、'.join(hit) or '无'}）"),
            "detail": body[:60],
        })
    bullets = _BULLET_RE.findall(body)
    if len(bullets) < 4:
        out.append({
            "kind": "quality:prose_reason",
            "reason": (f"依据段只认出 {len(bullets)} 个分点：深度版要求每层 2–4 条、"
                       "每条以「- 」开头，一整段读起来是字墙，扫不到重点"),
            "detail": body[:60],
        })
    if bullets:
        lengths = [len(item.strip()) for item in bullets]
        if sum(lengths) / len(lengths) > 100:
            out.append({
                "kind": "quality:long_bullets",
                "reason": (f"分点平均 {round(sum(lengths) / len(lengths))} 字："
                           "分点是为了能扫，不是把段落切成大块"),
                "detail": f"最长 {max(lengths)} 字",
            })
    if not any(word in body for word in _COUNTER_WORDS):
        out.append({
            "kind": "quality:missing_counter",
            "reason": "依据段没有写明分歧、失效条件或哪套盘缺席——三盘不可能处处一致，抹平就是假装确定",
            "detail": body[-60:],
        })
    return out


# ── 读者可见文本里的内部语言（P5-54）──────────────────────────────────────
# 判什么：读者眼前的那份文字里，有没有出现**我们内部**的判定语言与 id。
# 为什么必须有这一条：P5-53 的 6 份真样本里有 3 份把内部话写给了读者——
#   c1 卡 4 依据行：「判据卡里的禄神一条 verdict 为「无对应」…」
#   z1 建议段：「依据：zd.shizi.temper 的 counter」
#   z1 依据段：「本仓未收西方占星底本，只有通行读法、无底本可校」
# 这三句都不是"说得对不对"的问题，是**读者根本不该看见这一层**：
# 他不知道 verdict/counter 是什么，也没法拿 zd.shizi.temper 去核任何东西。
#
# 归一化只有一份：`verify.strip_anchors`——它同时摘掉盘面锚点 `[八字.…=…]` 与
# 引用外壳 `[citation:…]`，和 `check_entities` / `barnum` 用的是同一份口径。
# **引用外壳里的 id 是契约要求的机器语法**（`[citation:zd.shizi.work]`），
# 先摘壳再判，判的才是"读者真的看到的散文"；另写一套正文比对正则不是本判据的活。
# 另一类机器语法是卡片的 `判据：` 行（契约要求写 id），由 `JUDGMENT_LINE_RE` 另摘。
INTERNAL_FIELD_WORDS = ("verdict", "counter", "evidence", "knowledge", "anchors")
INTERNAL_FIELD_RE = re.compile(
    r"(?<![A-Za-z])(" + "|".join(INTERNAL_FIELD_WORDS) + r")(?![A-Za-z])",
    re.IGNORECASE)
# 字段名只在**中文句子里**才算内部语言。塔罗的 PKT 原句是整段英文，
# `evidence` / `counter` 这类词出现在纯英文片段里是**原文**，不是我们的字段名
# ——判它等于把引文判成违规（P5-38 反复踩过"引用 vs 正文"这条线）。
# 代价写清：一句完全用英文写的内部话会漏判；这种输出本身就不是这份产品的中文正文。
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
FIELD_CONTEXT_CHARS = 8
# 知识条目 id：`zd.` / `bz.` / `zw.` / `KB.`。前缀前不许再粘字母数字/点，
# 否则 `abc.zd.foo` 这类英文串会被误判成 id。
INTERNAL_ID_RE = re.compile(
    r"(?<![A-Za-z0-9_.])(?:zd|bz|zw)\.[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)*"
    r"|(?<![A-Za-z0-9_.])KB\.[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)*")
# 实现说明：只收这一批**确定是内部话**的词，不做"像不像 AI 腔"的泛化判断
# （那会把正常书面语一起打进来，变成满屏误报）。「本仓」比「本仓库」窄：
# 读者文本里不会出现；「底本」指我们有没有原典落点这件事，同样不是给读者看的。
INTERNAL_IMPL_WORDS = ("本仓", "底本", "判据卡", "判据条目", "知识条目", "知识库条目",
                       "命中条目", "未命中", "没命中")
INTERNAL_LANGUAGE_KIND = "quality:internal_language"
INTERNAL_LANGUAGE_CODE = "internal_language"
# 卡片契约要求每张卡另起一行写机器语法 `判据：bz.x、bz.y`（theme_cards.md:183-188）。
# `_parse_card` 把它读进 `Card.judgments`，界面展示的是解析后的**原文/出处**
# （web/components/ThemeCards.tsx:246-261），不是这一行的 id。所以它和
# `[citation:…]` 一样是机器语法：扫描读者可见文本前先摘掉。
# 不摘的后果是**每张挂了判据的卡**都会因为契约规定的这一行被判成内部语言
# ——判据从"偶尔泄漏"变成"每份必报"，正是本条最该避免的噪声。
JUDGMENT_LINE_RE = re.compile(r"^[ \t]*判据[ \t]*[：:].*$", re.MULTILINE)


def internal_language_hits(text: str) -> list[tuple[str, str]]:
    """[(命中的词或 id, 它所在的那一小段原文)]，按首次出现排序、同一个词只报一次。

    返回的是"命中了什么"：调用方要靠它告诉读者/维护者该改哪一处。
    不返回整段正文——诊断信息里贴一长段只会让人再读一遍文章。
    """
    # 归一化只有一份：先摘机器语法（`判据：` 行、锚点、`[citation:…]` 外壳），
    # 再判读者真正看到的散文。摘壳的口径复用 `verify.strip_anchors`，不另写一套。
    body = strip_anchors(JUDGMENT_LINE_RE.sub(" ", text or ""))
    if not body.strip():
        return []
    found: list[tuple[int, str]] = []
    for match in INTERNAL_FIELD_RE.finditer(body):
        start, end = match.span()
        window = body[max(0, start - FIELD_CONTEXT_CHARS):end + FIELD_CONTEXT_CHARS]
        if not _CJK_RE.search(window):
            continue                      # 纯英文片段：那是原文引文，不是字段名
        found.append((start, match.group(0)))
    for match in INTERNAL_ID_RE.finditer(body):
        found.append((match.start(), match.group(0)))
    for word in INTERNAL_IMPL_WORDS:
        start = body.find(word)
        if start >= 0:
            found.append((start, word))
    found.sort(key=lambda pair: pair[0])

    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for start, term in found:
        key = term.lower()
        if key in seen:
            continue
        seen.add(key)
        # 只截命中词前后各 30 字：理由里要能一眼看到它，又不至于把整篇再贴一遍。
        left = max(0, start - 30)
        right = min(len(body), start + len(term) + 30)
        out.append((term, body[left:right].replace("\n", " ").strip()))
    return out


def internal_language_findings(text: str) -> list[dict]:
    """读者可见文本里的内部语言 → findings（每条 finding 指出一个命中词/id）。

    这是**判据本体**：给一段文本，指出里面每一个（去重后的）命中词。
    逐卡/逐段的自检直接调它（`cards.check_card`、`check_segment`、单测）。

    产线出口不是它，而是 `internal_language_doc_findings`（P5-55）：一份解读
    只报一条整篇级 finding，否则 3 张卡就是 3 条同样的「· 待核」、三段式
    三个段就是三条同样的黄条——读者看到的是"这台机器一直在说自己的话"。

    出口：`quality:internal_language`、advisory、**绝不触发重写**。
    - 为什么是 quality 而不是 style：读者真会看见不该看的东西，后果与
      "核不到/看不懂"同类（见 `cards.is_trust_finding` 的分桶口径），
      卡片路径该点亮「· 待核」；
    - 为什么 advisory：P5-38 的血账——让"改文章"去修这类句子，实测是把正文
      越改越糟（1600 字压成 900 字、四层结构掉成两层）。它要的是被看见。
    """
    findings: list[dict] = []
    for term, snippet in internal_language_hits(text):
        findings.append({
            "kind": INTERNAL_LANGUAGE_KIND,
            "code": INTERNAL_LANGUAGE_CODE,
            "term": term,
            "reason": (f"读者会看到内部语言「{term}」：这是给我们看的字段名/条目 id/"
                       "实现说明，不是给读者的话。改成读者能懂的解释；"
                       "条目 id 只能放进 [citation:<id>] 外壳里。"),
            "detail": snippet,
            "severity": "advisory",
        })
    return findings


def internal_language_doc_findings(text: str) -> list[dict]:
    """整份解读 → **至多一条** doc 级内部语言 finding（P5-55）。

    与 `internal_language_findings` 的关系是"同一个判据、两种出口"：
    - 判据本体仍只有一份，也就是上面那个函数与 `internal_language_hits`；
      这里不另写正则，只把去重后的命中词收进同一条 finding。
    - 为什么整篇一条：内部语言是**高频**的（P5-53 六份真样本里 3 份命中）。
      逐卡报的话，3 卡图每份 3 条「· 待核」、2 卡卦也有 2 条；逐段报的话，
      同一句「本仓未收底本」在结论段和依据段各报一次。读者分不清这是一处
      还是三处，最后把整个标记当噪音。整篇一条 + `detail` 列全，报的是
      "这份里有 2 处内部话，分别是 X 和 Y"，可改、可数。

    `detail` 必须列全去重后的命中词（不是只报第一个）：维护者要照着它改。
    `terms` 给机器读；`term` 保留"首次出现的那一个"，与逐词出口同形。

    出口：`quality:internal_language`、advisory、**绝不触发重写**（理由同上）。
    """
    hits = internal_language_hits(text)
    if not hits:
        return []
    terms = [term for term, _snippet in hits]
    return [{
        "kind": INTERNAL_LANGUAGE_KIND,
        "code": INTERNAL_LANGUAGE_CODE,
        "term": terms[0],
        "terms": terms,
        "reason": (f"读者可见文本里出现 {len(terms)} 处内部语言：{'、'.join(terms)}。"
                   "这些是给我们看的字段名/条目 id/实现说明，不是给读者的话；"
                   "改成读者能懂的解释，条目 id 只能放进 [citation:<id>] 外壳里"),
        "detail": (f"命中 {len(terms)} 处：{'、'.join(terms)}；"
                   f"首处原文：{hits[0][1]}"),
        "severity": "advisory",
        "card": "",
    }]


def check_segment(seg: str, text: str, charts: dict | None = None,
                  *, advice_required: bool = True, deep: bool = False,
                  siblings: dict[str, str] | None = None,
                  shape: str = report_form.DEFAULT_SHAPE) -> list[dict]:
    """返回 findings：[{kind, reason, detail}]；空列表 = 通过。

    `deep=True` 时对依据段多查三项结构（四层齐全、字数、是否写了分歧/失效），
    全部是提示级，不进 `_quality_is_fatal` 的结构计数（见 answer.py）。

    `siblings` 是**同一份解读的其余段**（`{seg: 正文}`，`answer._close_segment`
    传整份 `buffers`）：结论段的引文豁免要读依据段，见 `_quote_findings` 的 P5-52。
    不给（逐段单测、离线单段重放）时只看本段，与 P5-48 的口径一致。

    `shape` 只对 `seg == SEG_FORM` 有意义：它声明**这份整篇文本来自哪个入口**
    （`report` / `cards` / `three_part`），见 `engine/reading/form.py` 的
    `SECTIONED_SHAPES`。三段式没有 `## ` 节，不能拿报告/卡片的节结构判据量它；
    默认 `"report"` 保持既有调用方（报告与单测）的行为不变。
    """
    # 整篇级形态检查：判的是「整篇能不能扫读」，所以不按段跑
    # （理由见 `engine/reading/form.py` 的模块说明）。
    if seg == report_form.SEGMENT_NAME:
        return report_form.findings(text, shape=shape)

    text = text or ""
    charts = charts or {}
    findings: list[dict] = []

    # 「盘面句」（P5-98）：依据段要有一句能让读者看出"这是哪一派"的推理——
    # 四套入口的写法不同（盘面/星象/牌面），但都必须出现其中之一。
    # 缺了只提醒、不判死：卡片路径有 `盘面` 字段单独承载，这里管的是三段式与深度版。
    if seg == "reason" and charts and text.strip():
        if not any(marker in text for marker in ("盘面：", "星象：", "牌面：")):
            findings.append({
                "kind": "quality:no_plate_line",
                "reason": "依据里没有一句盘面推理：读者看不出结论从盘面哪来"
                          "（要写「盘面：术语（白话）→ 所以…」；星座用「星象：」、塔罗用「牌面：」）",
                "detail": text[:60],
            })

    # 套话（P5-95）：只数短语、不改写。三条以上说明这一段是靠形容词撑起来的
    # （用户实测：「套话太多，看不出专业性」）。它进 ADV 集合，只标黄条不触发重写——
    # 重写接口是"整段重写"，实测会把有内容的段落压薄，方向是反的。
    from engine.reading import boilerplate

    measured = boilerplate.measure(text)
    if measured["over_threshold"]:
        findings.append({
            "kind": "style:boilerplate",
            "reason": (f"这段有 {measured['boilerplate_hits']} 处套话"
                       "（换个人也成立、读者无法核对）："
                       + "、".join(measured["boilerplate_phrases"][:6])),
            "detail": "、".join(measured["boilerplate_phrases"]),
        })

    # 说明书写法（P5-108 / `docs/78` H2）：三段正文都不许对读者说话。
    # 范围到依据与建议（`docs/78a` 建议 3）：三处口径统一之后，"只判结论"只会让
    # 模型把同一句「你」挪到别的段，判据结果取决于排版，不取决于文风。
    if seg in SUBJECT_YOU_SEGMENTS and text and "你" in text:
        findings.append({
            "kind": "style:subject_you",
            "reason": (f"{SUBJECT_YOU_SEGMENTS[seg]}里出现了「你」：正文一律说明书式，"
                       "主语是盘面、行为或条件，不直接对读者说话"),
            "detail": text[:60],
        })

    if seg == "verdict" and text.strip() and not _has_substance(text, charts):
        findings.append({
            "kind": "quality:hollow_verdict",
            "reason": "结论没有具体内容：至少要带一个时间窗、数字、锚点或盘面专名，否则等于没说",
            "detail": text[:80],
        })

    anchor_errors = _anchors_of(text, charts)
    for err in anchor_errors:
        findings.append({
            "kind": "anchor",
            # code 保留机器可判的原因：`path_not_found`（字段名写错）与
            # `value_mismatch`（值错）严重性不同，前者不该判死整段。
            "code": err.get("reason"),
            "reason": f"锚点校验失败：{err.get('reason')}",
            "detail": err.get("detail") or err.get("anchor") or "",
        })
    # 引用了本会话没排的体系：不算"值错"，但必须让模型改写（附可用体系）
    for err in missing_namespaces(text, charts):
        findings.append({
            "kind": "anchor",
            "code": "namespace_absent",
            "reason": f"锚点引用了本会话没有的体系：{err['anchor']}",
            "detail": err["detail"],
        })
    entity_errors = _entities_of(text, charts)
    for err in entity_errors:
        findings.append({
            "kind": "entity",
            "reason": f"盘面没有这个对象：{err.get('value')}",
            "detail": str(err.get("detail") or ""),
        })

    # 合盘专属：关系结论（匹配度/正缘/克夫/婚期…）一句都不许写。
    # 这不是"文风"问题：视图里根本没有这些行，写了就是凭空生出一句没有依据的判断。
    if "synastry" in (charts or {}):
        from engine.reading.synastry_view import scan_relation_verdicts

        for hit in scan_relation_verdicts(text):
            findings.append({
                "kind": "quality:relation_verdict",
                "reason": f"合盘不写关系结论：「{hit['word']}」在视图里没有对应行，"
                          "改成具体的两盘关系（哪两支、哪条相位、哪个元素）",
                "detail": hit["snippet"],
            })

    for finding in scan_barnum(text):
        findings.append({"kind": f"quality:{finding.kind}", "reason": finding.reason,
                         "detail": finding.text[:80]})

    # 读者眼前有没有内部语言（P5-54）：三段都要扫（结论/依据/建议都可能漏出来），
    # 与卡片路径（`cards._internal_language_problems`）共用这同一份判据。
    findings.extend(internal_language_findings(text))

    # 原文有没有真的被引出来：只在结论 / 依据两段上判（建议段不算，
    # 理由见 `QUOTE_SEGMENTS`）。advisory，不影响 `_is_fatal`。
    # `siblings` 一起传下去：结论段的豁免要读依据段（P5-52）。
    findings.extend(_quote_findings(seg, text, charts, siblings=siblings))
    # 正文里逐字原文占的字数超了没有（P5-49）：同样只在结论/依据两段上判，
    # advisory、不重写（理由见 `_overweight_findings` 上面的那段）。
    findings.extend(_overweight_findings(seg, text, charts))
    # 「依据」这一格填了没有（P5-46）：抄一句原文，或弃权语＋理由。
    # 只在依据段上判（理由见 `SLOT_SEGMENT`），advisory、不重写。
    findings.extend(_slot_findings(seg, text, charts))
    # 塔罗把同一问下沉到**一张牌一格**（P5-52）：整段引了别的牌不代表这一张交代了。
    # 只在"整段通过、某一张没通过"时开口（边界见 `_tarot_card_findings`），advisory。
    findings.extend(_tarot_card_findings(seg, text, charts))
    # 依据里引的原文值不值钱（P5-50）：太短 / 只有吉凶断语。同样是依据段上的判据，
    # advisory、不重写；排在 `_slot_findings` 之后——"槽填了没有"是更基本的一问。
    findings.extend(_padding_findings(seg, text, charts))

    if seg == "reason" and deep and text.strip():
        findings.extend(_reason_structure_hints(text))

    if seg == "advice" and advice_required:
        if not parse_suggestions(text):
            findings.append({
                "kind": "quality:vague_advice",
                "reason": "建议必须写成「[时间窗] 动作（自检：可验证结果）」的形式",
                "detail": (text or "")[:80],
            })
    return findings


def summarize(findings: list[dict]) -> str:
    if not findings:
        return ""
    return "；".join(f["reason"] for f in findings[:3])
