"""S8 巴纳姆空话的根治：把"词表拦截"换成"特异性判定"。

## 为什么词表治不了本

巴纳姆话的本质不是用了哪个词，而是**这条断言对本盘不具特异性**——换一个人的盘它同样成立。
词表只能抓已知句式，且必然误杀（"稳定""感受"在正常解读里高频出现）。所以要有两条机械判据：

**R1 锚点必须被使用（anchor echo）**：句子里贴了锚点，但锚点值在正文里根本没出现，
说明这个锚点只是贴上去的装饰，句子本身仍是全称陈述。§5.4 要求的是"可追溯引用"，
不是"句尾盖章"。这条抓的正是最常见的伪洞察形态。

**R2 泛词密度 + 零具体信息（generic density）**：没有任何锚点的判断句，命中 ≥2 个泛用词，
同时不含数字、时间窗、可观察动作 → 判空话。词表只服务这一条，且必须双条件同时成立。

两条都可机械判定、可校准。校准集与准确率见 `tests/test_barnum.py` 与 `docs/08-S8根治.md`。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from engine.reading.verify import ANCHOR_RE, _split_expected

# R2 用：泛用形容/名词。命中 ≥2 且无具体信息才算空话。
GENERIC_WORDS = (
    "坚强", "柔软", "敏感", "善良", "固执", "矛盾", "潜力", "天赋", "内心", "外表",
    "有时", "兼具", "善于", "渴望", "重视", "追求", "成长", "变化", "挑战", "机会",
    "贵人", "能量", "磁场", "命运", "缘分", "福气", "运势", "顺其自然", "相信直觉",
    "保持", "注意", "调整", "提升", "稳定的", "丰富的", "很强的", "较强的",
)

# 判断语气（用于识别"这是断言而不是事实罗列"）
JUDGEMENT_MARKERS = ("说明", "意味着", "代表", "属于", "倾向于", "容易", "往往",
                     "本质上", "天生", "通常", "一般来说", "其实", "无非", "总是")

TIME_WINDOW_RE = re.compile(
    r"(今天|明天|后天|本周|下周|本月|下月|今年|明年|周[一二三四五六日天]|"
    r"(?:这|本|上|下)(?:个)?(?:月|周|星期|季度)|"
    r"每(?:天|日|周|月|晚|早|季度|星期一|周一)|"
    r"(?:每|上|中|下)?(?:上旬|中旬|下旬|月初|月中|月底|季度末)|"
    r"\d{1,2}\s*[:：]\s*\d{2}|"
    r"\d{1,2}\s*月\s*\d{1,2}\s*[日号]|\d{1,2}\s*[日号]|"
    r"\d{4}\s*年|\d+\s*年(?:立春|春分|夏至|秋分|冬至|节气)|立春后|立春前|"
    r"(?:立春|雨水|惊蛰|春分|清明|谷雨|立夏|小满|芒种|夏至|小暑|大暑|"
    r"立秋|处暑|白露|秋分|寒露|霜降|立冬|小雪|大雪|冬至|小寒|大寒)[前后]"
    r"\d+\s*(小时|天|周|个月|年)内)")
OBSERVABLE_VERBS = ("观察", "记录", "统计", "计数", "对照", "验证", "询问", "问一次",
                    "发给", "写下", "列出", "标注", "检查", "回看", "数一数", "测",
                    "核对", "复盘", "比对", "确认", "打分", "记下", "备注", "截图",
                    "比较", "对比", "衡量", "评估", "复核", "判断", "回访",
                    "标记", "勾选", "打分", "记一笔", "问对方", "收集", "汇总", "整理")
NUMBER_RE = re.compile(r"\d")
ADVICE_LINE_RE = re.compile(r"^\s*(?:\d+[.、)]|[-*])\s*(.+)$")
# 三要素标签：「时间窗 / 动作 / 可观察结果（自检）」写在行首时，这行是**续行**不是新建议
ADVICE_LABEL_RE = re.compile(r"^\s*(?:[-*+]\s*)?(?:时间窗|动作|可观察结果|自检|验证)[：:]")
SECTION_RE = re.compile(r"^##\s*([^\n]*)$", re.M)
GAN = set("甲乙丙丁戊己庚辛壬癸")
ZHI = set("子丑寅卯辰巳午未申酉戌亥")
BOOL_TOKENS = {"true", "false", "是", "否", "yes", "no"}
# 空宫类锚点：正文写的是语义（"无主星"），不是字面枚举
PILLAR_WORDS = ("年柱", "月柱", "日柱", "时柱", "年干", "月干", "日干", "时干",
                "年支", "月支", "日支", "时支")
# 空宫类锚点：正文写的是语义（"无主星"），不是字面枚举
EMPTY_PALACE_TOKENS = {"空宫", "无主星", "空", "无", "没有主星"}
# 同一概念的两种说法，模型常混用
SYNONYMS = {"顺行": ("顺排",), "逆行": ("逆排",), "顺排": ("顺行",), "逆排": ("逆行",)}
# "比较"既可以是动词（比较两组数据），也可以是副词（比较平静）
ADVERBIAL_BIJIAO_RE = re.compile(
    r"比较(?:平静|稳定|敏感|明显|容易|困难|好|差|大|小|强|弱|重|轻|难|易|多|少|高|低)")


@dataclass(frozen=True)
class Finding:
    kind: str          # anchor_not_used / generic_claim / vague_advice / overview_too_long
    text: str
    reason: str

    def as_dict(self) -> dict:
        return {"kind": self.kind, "text": self.text, "reason": self.reason}


def _strip_anchors(sentence: str) -> str:
    return ANCHOR_RE.sub("", sentence)


_CN_DIGIT = {"0": "零", "1": "一", "2": "二", "3": "三", "4": "四",
             "5": "五", "6": "六", "7": "七", "8": "八", "9": "九", "10": "十"}
_CN_ALT = {"2": ("两", "二")}


def _echoed(token: str, body: str, key: str = "") -> bool:
    """锚点值是否在正文里被真正用到。

    判据按优先级：
    1. 布尔值（`disputed=true`）——"存在流派分歧"本身就是它的语义，不要求字面出现；
    2. 字面出现 / 数字按前 4 位有效数字模糊命中 / 中文数字写法；
    3. 干支（如 辛巳）被用掉一半也算用到——十神是从天干推出来的，这是八字的正常写法；
    4. 数字型锚点且正文出现任意数字，或锚点字段名（如"火""水星"）出现在正文里。
    """
    tok = token.strip()
    if not tok:
        return True
    if tok.lower() in BOOL_TOKENS:
        return True
    # 空宫类锚点：正文写的是它的语义（"无主星""空宫"），不是字面枚举
    if tok in EMPTY_PALACE_TOKENS and any(w in body for w in EMPTY_PALACE_TOKENS):
        return True
    if tok in body:
        return True
    for alt in SYNONYMS.get(tok, ()):
        if alt in body:
            return True
    if NUMBER_RE.match(tok.lstrip("+-—")):
        head = tok.lstrip("+-—")[:4].rstrip(".")
        if head and head in body:
            return True
        if NUMBER_RE.search(body):
            return True
        return _key_in_body(key, body)
    cn = _CN_DIGIT.get(tok)
    if cn and cn in body:
        return True
    for alt in _CN_ALT.get(tok, ()):
        if alt in body:
            return True
    if len(tok) == 2 and tok[0] in GAN and tok[1] in ZHI:
        # 八字几乎总是用十神说话（"月柱七杀坐伤官"不提"辛巳"），
        # 所以只要句子在谈这根柱子，就算用到了；值本身仍由锚点校验器核对。
        return (tok[0] in body or tok[1] in body
                or any(w in body for w in PILLAR_WORDS))
    if len(tok) == 2 and _same_family_pair(tok):
        # 干干 / 支支成对：模型写的是「月干辛与日干乙相冲[八字.关系.天干相冲=辛乙]」——
        # 两个字都在句子里，只是中间隔着"与""日干"。要求连写 `辛乙` 是判据的错，
        # 不是模型的错（docs/28 实测：这一族误报让 bazi 每份报告都多一次重写）。
        return tok[0] in body and tok[1] in body
    return _key_in_body(key, body)


def _same_family_pair(tok: str) -> bool:
    """两个天干或两个地支（`辛乙`、`午未`），不是"干支"混搭。"""
    return len(tok) == 2 and (
        (tok[0] in GAN and tok[1] in GAN) or (tok[0] in ZHI and tok[1] in ZHI))


WUXING_CHARS = set("金木水火土")
# 这些字段名太泛，出现在正文里不能证明锚点被用到
KEY_STOPWORDS = {"五行", "权重", "度数", "宫位", "强弱", "干支", "主星", "辅星",
                 "宫干", "地支", "大限", "选定", "起运", "方向", "比例", "本命"}


def _key_in_body(key: str, body: str) -> bool:
    """锚点**最具体那一级**字段名出现在正文里 → 这句话确实在谈这个字段。

    为什么只认最后一级：`[占星.行星.土星.宫位=4]` 里"土星"出现在正文，
    只说明句子在谈土星，不说明它用了"宫位 4"。要让"字段名命中"成立，
    命中的必须是最具体的那个字段（火 / 强弱 / 喜）。
    单字段只认五行字（火、金），因为它们本身就是解读术语。
    """
    raw_segs = [s for s in key.split(".") if s]
    if not raw_segs:
        return False
    last = raw_segs[-1]
    # 最具体的一级本身就是泛用词（宫位、度数、权重）时，"字段名命中"证明不了任何事
    if last in KEY_STOPWORDS:
        return False
    if len(last) >= 2 and last in body:
        return True
    return len(last) == 1 and last in WUXING_CHARS and last in body


def split_sentences(text: str) -> list[str]:
    """按句末标点与换行切句；保留表格行与建议行，跳过标题/分隔/提示语。"""
    out: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith(("#", ">", "|---", "| :", "***")):
            continue
        if line.startswith("|") and set(line) <= set("|-: "):
            continue
        for piece in re.split(r"(?<=[。！？；])", line):
            piece = piece.strip()
            if len(piece) >= 8:
                out.append(piece)
    return out


def scan_barnum(text: str) -> list[Finding]:
    findings: list[Finding] = []
    for sentence in split_sentences(text):
        anchors = list(ANCHOR_RE.finditer(sentence))
        body = _strip_anchors(sentence)

        if anchors:
            # 纯锚点行（正文几乎没有内容）没有"断言"，不参与本判据
            if len(re.sub(r"\s", "", body.strip(" （）()[],，。、：:—-"))) < 6:
                continue
            echoed_any = False
            for m in anchors:
                body_part = m.group(2)
                if "=" not in body_part:
                    echoed_any = True       # 无值锚点（如"本盘未复现"类）不参与本判据
                    continue
                key, expected = body_part.split("=", 1)
                for token in _split_expected(expected) or {""}:
                    if _echoed(token, body, key):
                        echoed_any = True
                        break
                if echoed_any:
                    break
            if not echoed_any:
                findings.append(Finding(
                    "anchor_not_used", sentence,
                    "句中有锚点，但锚点值没有在正文里出现——锚点只是盖章，断言本身换谁都能成立",
                ))
            continue

        hits = [w for w in GENERIC_WORDS if w in sentence]
        # "比较平静""比较敏感"里的"比较"是副词，不是"比较两个数"的动作
        verb_zone = ADVERBIAL_BIJIAO_RE.sub("", sentence)
        if len(hits) >= 2 and not NUMBER_RE.search(sentence) \
                and not TIME_WINDOW_RE.search(sentence) \
                and not any(v in verb_zone for v in OBSERVABLE_VERBS):
            findings.append(Finding(
                "generic_claim", sentence,
                f"无锚点判断句，命中泛用词 {'、'.join(hits[:3])}，且不含数字/时间窗/可观察动作",
            ))

    return findings


def sections(text: str) -> list[tuple[str, str]]:
    marks = list(SECTION_RE.finditer(text))
    out: list[tuple[str, str]] = []
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        out.append((m.group(1).strip(), text[m.end():end]))
    return out


def advice_body(text: str) -> str:
    """按**标题**找建议节——各体系的节号不同（八字/紫微/占星在第 6 节，融合在第 4 节）。"""
    for heading, body in sections(text):
        if "建议" in heading:
            return body
    return ""


def _advice_blocks(body: str) -> list[str]:
    """把建议节切成「一条建议一块」。

    为什么不能逐行判：模型经常把一条建议写成多行——

        1. 给表达冲动加一道缓冲
        时间窗：本周三 21:00 前。
        动作：把……写成三行。
        可观察结果：三天后回看……

    逐行判会把这一条好建议拆成三条残缺建议（时间窗那行"缺可观察结果"、
    动作那行"缺时间窗"），真实报告因此被判死。这是解析 bug，不是模型不合格。

    同时去掉 Markdown 强调符号：`**1. 标题**` 会被当成 `*` 开头的无序项。
    """
    blocks: list[str] = []
    current: str | None = None
    for raw in body.splitlines():
        line = raw.strip().strip("*_").strip()
        if not line or line.startswith("---"):
            continue
        # 带标签的续行优先于项目符号：模型常写 `- 时间窗：本周三 21:00 前`，
        # 若先按 `-` 切，一条建议又会被拆成三条。
        if ADVICE_LABEL_RE.match(line):
            label = line.lstrip("-*+ ").strip()
            current = f"{current} {label}" if current else label
            continue
        m = ADVICE_LINE_RE.match(line)
        if m:
            if current:
                blocks.append(current)
            current = m.group(1).strip()
            continue
        if current:
            current = f"{current} {line}"
    if current:
        blocks.append(current)
    return blocks


def scan_advice(text: str) -> list[Finding]:
    """建议节：每条必须含 [时间窗] 与 [可观察结果]。"""
    body = advice_body(text)
    if not body.strip():
        return []
    findings: list[Finding] = []
    for item in _advice_blocks(body):
        if not item:
            continue
        if not TIME_WINDOW_RE.search(item):
            findings.append(Finding("vague_advice", item,
                                    "建议缺时间窗（要具体到日期或小时）"))
        elif not any(v in item for v in OBSERVABLE_VERBS):
            findings.append(Finding("vague_advice", item,
                                    "建议缺可观察结果（用户自己能验证的反馈）"))
    return findings


def scan_overview(text: str, limit: int) -> list[Finding]:
    """总览长度（模板硬约束：只复述事实层，字数有限）。

    计数**不含锚点标记**——限额约束的是散文长度，锚点是可追溯元数据，不是正文。
    """
    body = next((b for h, b in sections(text) if "总览" in h), "")
    if not body.strip():
        return []
    compact = re.sub(r"\s", "", ANCHOR_RE.sub("", body))
    if len(compact) <= limit:
        return []
    return [Finding("overview_too_long", compact[:40],
                    f"总览 {len(compact)} 字（不含锚点），超过 {limit} 字上限；总览只许复述盘面事实")]


def scan_quality(text: str, *, kind: str, overview_limit: int = 100) -> list[Finding]:
    """统一入口：巴纳姆 + 建议三段式 + 总览长度 + 灾难化语气。"""
    return (scan_barnum(text) + scan_advice(text) + scan_overview(text, overview_limit)
            + scan_fear(text))


def scan_fear(text: str) -> list[Finding]:
    """S9 soft 档接进表达质量：只要求改写，不降级。

    为什么放在质量层而不放安全层：安全层的违规一旦改不掉就是"整份报告降级"，
    而语气问题的代价不该是让用户拿不到解读。用户 2026-11-26 的原则也是
    "用摩擦/张力/邀请反思替代灾难/注定/危险"——那是措辞问题，不是内容造假问题。
    block 档（血光之灾/绝症/倾家荡产…）仍在安全层，一旦出现就降级。
    """
    from engine.reading.safety import FEAR_REWRITE_TEMPLATE, scan_fear_framing

    return [Finding("fear_framing", hit["text"],
                    f"{hit['why']}「{hit['word']}」。{FEAR_REWRITE_TEMPLATE}")
            for hit in scan_fear_framing(text)]


def scan(text: str) -> list[Finding]:
    return scan_barnum(text) + scan_advice(text)


def summarize(text: str) -> dict:
    findings = scan(text)
    sentences = split_sentences(text)
    judged = [s for s in sentences if any(m in s for m in JUDGEMENT_MARKERS)]
    return {
        "sentences": len(sentences),
        "judgement_sentences": len(judged),
        "findings": len(findings),
        "by_kind": {k: sum(1 for f in findings if f.kind == k)
                    for k in ("anchor_not_used", "generic_claim", "vague_advice")},
        "items": [f.as_dict() for f in findings[:10]],
    }
