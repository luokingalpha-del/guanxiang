"""流式分段解析：把模型吐出的 token 流切成 `结论 / 依据 / 建议` 三段。

为什么要在流里解析而不是等全文：三段要**各自校验、各自提交**（docs/10 §6.1），
错一段只替换那一段，用户已经看到的其他段落不受影响。

解析难点只有一个，但很容易写错：**标记可能被 token 边界切开**。
`<<<结论>>>` 可能分三次到达（`<<<结` / `论>>` / `>`），
所以必须"留住尾部若干字符"直到确定它不是标记前缀。这里用一个简单的保尾窗口解决，
并有专门的测试（`test_marker_split_across_chunks`）。
"""

from __future__ import annotations

MARKERS: dict[str, str] = {
    "<<<结论>>>": "verdict",
    "<<<依据>>>": "reason",
    "<<<建议>>>": "advice",
}
ORDER = ("verdict", "reason", "advice")
_TAIL = max(len(m) for m in MARKERS) - 1     # 需要留住的尾部长度


class SegmentParser:
    """喂 chunk，吐 (seg, text)。`flush()` 收尾。"""

    def __init__(self) -> None:
        self._buf = ""
        self._current: str | None = None
        self._pending_strip = False      # 标记后紧跟的换行不该进正文
        self.seen: list[str] = []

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

    def _drain(self, final: bool) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        while True:
            found = [(self._buf.find(raw), raw) for raw in MARKERS if raw in self._buf]
            if not found:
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
            pos, raw = min(found)
            self._push(out, self._buf[:pos])
            self._buf = self._buf[pos + len(raw):]
            self._current = MARKERS[raw]
            self._pending_strip = True
            if self._current not in self.seen:
                self.seen.append(self._current)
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
