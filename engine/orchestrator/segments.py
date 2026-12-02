"""流式分段解析：把模型吐出的 token 流切成 `结论 / 依据 / 建议` 三段。

为什么要在流里解析而不是等全文：三段要**各自校验、各自提交**（docs/10 §6.1），
错一段只替换那一段，用户已经看到的其他段落不受影响。

解析难点只有一个，但很容易写错：**标记可能被 token 边界切开**。
`<<<结论>>>` 可能分三次到达（`<<<结` / `论>>` / `>`），
所以必须"留住尾部若干字符"直到确定它不是标记前缀。这里用一个简单的保尾窗口解决，
并有专门的测试（`test_marker_split_across_chunks`）。

**尖括号数**（P5-40）：契约是三个（`<<<建议>>>`），但实测模型会少写一个。
真实样本 `_tools/_scratch/baseline/z3_双子.json` 的原始输出是 `<<建议>>>`（左 2 右 3），
旧解析器认不出它 → 整段建议被并进**上一段**（`segments[reason]` 末尾就是这三条建议），
而 `degraded=false`：读者看到结构崩了，系统认为一切正常。

所以这里把尖括号数放宽到 2–4 个——但**放宽不是目的，让偏差可见才是**：
每认出一个不规范标记就在 `SegmentParser.deviations` 记一条，
由 `answer.stream_answer` 报成 `form:marker_two_angle`（advisory，不作废整篇：
那份解读是可读的，作废它是过度惩罚）。
"""

from __future__ import annotations

import re

# 标记名 → 段名。标记本身（尖括号 + 名字 + 尖括号）由 `MARKER_RE` 按下面的
# 尖括号数区间认出来：**规范是 3，认得的是 2–4**（认出来才能报出来）。
SEG_MARKS: dict[str, str] = {"结论": "verdict", "依据": "reason", "建议": "advice"}
ORDER = ("verdict", "reason", "advice")

ANGLE_OK = 3                                 # 契约里写的写法
_ANGLE_MIN, _ANGLE_MAX = 2, 4                # 认得的写法（含不该出现的 2 与 4）
MARKER_RE = re.compile(
    r"(?P<open><{%d,%d})(?P<name>%s)(?P<close>>{%d,%d})"
    % (_ANGLE_MIN, _ANGLE_MAX, "|".join(SEG_MARKS), _ANGLE_MIN, _ANGLE_MAX))

# 需要留住的尾部长度：一个**还没收全**的标记，最长是 `<<<<建议>>>>` 收了一半的样子。
# 标记内部不接受空白，所以这个数是硬上界——不靠"大概够长"。
# 为什么是整条标记的长度而不是"长度 - 1"：右尖括号可能还要再来一个
# （`<<<建议>>` 之后再来一个 `>` 才是契约写法），所以标记压在缓冲区末尾时
# **整条都得留住**，见 `_drain` 里那条 `hit.end() == len(self._buf)`。
_TAIL = _ANGLE_MAX * 2 + max(len(name) for name in SEG_MARKS)

# 标记的尖括号数不对时报的判据名。名字沿用"两尖括号"（实测唯一的形状），
# 判据本身覆盖 2–4 个与左右不等的情况——理由里会写出实际的个数。
MARKER_KIND = "form:marker_two_angle"


def marker_deviation(name: str, marker: str, opened: int, closed: int) -> dict:
    """一条「标记的尖括号数不对」的 finding。

    两段式路径（`结论/依据/建议`）与卡片路径（`洞察/主题/边界/计划`）的标记集合不同，
    判据同一条：**契约要求三个尖括号，写少了不等于没写，但必须让偏差可见**。
    所以这条 finding 的措辞由本函数统一出，两条路径各把自己的标记名喂进来。

    advisory 的理由：这份解读本身是可读的（解析器已经按对应段收下了），
    作废它是过度惩罚；但它说明模型没服从输出契约，这类信息过去完全不可见
    （z3 样本里整段建议被并进上一段，`degraded=false`）。
    """
    return {
        "kind": MARKER_KIND,
        "reason": (f"标记 `{marker}` 的尖括号不是三个（规范是「{name}」两侧各 "
                   f"{ANGLE_OK} 个，这里左 {opened} 个、右 {closed} 个）："
                   f"已按「{name}」段解析，但分节与契约不符——"
                   "读者看到的结构不是我们约定的那个"),
        "detail": marker,
        "severity": "advisory",
    }


class SegmentParser:
    """喂 chunk，吐 (seg, text)。`flush()` 收尾。"""

    def __init__(self) -> None:
        self._buf = ""
        self._current: str | None = None
        self._pending_strip = False      # 标记后紧跟的换行不该进正文
        self.seen: list[str] = []
        # 尖括号数不对的标记：每条一条 finding 形状的 dict（见 `marker_deviation`）。
        # 解析器不报错、也不改正文——它只负责**记下来**，报不报由验收层决定。
        self.deviations: list[dict] = []

    # ---------------------------------------------------------------- 内部

    def _push(self, out: list[tuple[str, str]], text: str) -> None:
        if not text:
            return
        if self._pending_strip:
            self._pending_strip = False
            text = text.lstrip("\n")
            if not text:
                return
        # 第一个标记出现之前的内容也归给结论段：模型偶尔会跳过标记，
        # 与其丢掉，不如挂到最近合理的段落上（并保留原文，不改写）
        out.append((self._current or "verdict", text))

    def _take(self, hit: re.Match) -> None:
        """认下一个标记：切到该段，并记下尖括号数的偏差。"""
        self._buf = self._buf[hit.end():]
        self._current = SEG_MARKS[hit.group("name")]
        self._pending_strip = True
        if self._current not in self.seen:
            self.seen.append(self._current)
        opened, closed = len(hit.group("open")), len(hit.group("close"))
        if (opened, closed) != (ANGLE_OK, ANGLE_OK):
            self.deviations.append(
                marker_deviation(hit.group("name"), hit.group(0), opened, closed))

    def _drain(self, final: bool) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        while True:
            hit = MARKER_RE.search(self._buf)
            # 第二种情况是尖括号数放宽之后新出现的：右尖括号是个区间（2–4 个），
            # 所以 `<<<结论>>` 在缓冲区末尾**不能立刻消费**——下一个 chunk 可能
            # 正好是第三个 `>`。提前切会把多余的 `>` 漏进正文（实测 chunk=1 时
            # 每个标记后面都会残留一串 `>`，还凭空多报一条偏差）。
            # 代价是压在流末尾的标记要等下一个 chunk；`flush()` 兜底。
            if hit is None or (not final and hit.end() == len(self._buf)):
                if final:
                    self._push(out, self._buf)
                    self._buf = ""
                else:
                    keep = _TAIL if len(self._buf) > _TAIL else len(self._buf)
                    cut = len(self._buf) - keep
                    if cut > 0:
                        self._push(out, self._buf[:cut])
                        self._buf = self._buf[cut:]
                break
            self._push(out, self._buf[:hit.start()])
            self._take(hit)
        return out

    # ---------------------------------------------------------------- 对外

    def feed(self, chunk: str) -> list[tuple[str, str]]:
        if not chunk:
            return []
        self._buf += chunk.replace("\r\n", "\n").replace("\r", "\n")
        return self._drain(final=False)

    def flush(self) -> list[tuple[str, str]]:
        return self._drain(final=True)


def parse_segments(text: str) -> dict[str, str]:
    """非流式版本：整段文本 → {seg: text}。测试与离线校验用。"""
    parser = SegmentParser()
    buckets: dict[str, str] = {}
    for seg, chunk in [*parser.feed(text), *parser.flush()]:
        buckets[seg] = buckets.get(seg, "") + chunk
    return buckets
