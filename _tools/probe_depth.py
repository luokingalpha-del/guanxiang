"""深度版首轮解读的实测探针：跑一次真实 /api/reading，量出四层是否真的被写出来。

不用测试替身，因为要回答的问题是"真实模型会不会照做"，不是"代码路径通不通"。
量六件事：依据字数、四层标签命中、锚点数、建议条数、各段验收状态、是否被截断。

SSE 帧格式是 `event: <type>\ndata: <json>\n\n`（`engine/orchestrator/events.py:65`），
所以事件类型在 `event:` 行，payload 在 `data:` 行。
"""

from __future__ import annotations

import json
import re
import sys
import pathlib
import urllib.request

BODY = {
    "mode": "chart",
    "focus": "overall",
    "tier": "standard",
    "slots": {"birth_date": "1990-05-20", "hour": 14, "minute": 30,
              "time_precision": "L0", "gender": "male", "birthplace": "北京"},
}


def _layer_present(name: str, text: str) -> bool:
    """层标题可能写成 `**机制**`、`**机制：为什么**`、`机制：`、`### 机制`。"""
    for run in re.findall(r"\*\*([^*]{1,24})\*\*", text):
        if name in run:
            return True
    return bool(re.search(rf"^\s*#{{0,4}}\s*(?:[一二三四五]、|\d+[.、)）])?\s*{name}"
                         rf"(?:[与和、/]{{1}}.{{0,8}})?\s*[：:]", text, re.M))


def main() -> int:
    req = urllib.request.Request(
        "http://127.0.0.1:8000/api/reading",
        data=json.dumps(BODY).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "text/event-stream"},
    )
    buffers: dict[str, str] = {}
    statuses: list[tuple] = []
    others: list[str] = []
    current = ""
    with urllib.request.urlopen(req, timeout=900) as resp:
        for raw in resp:
            line = raw.decode("utf-8").rstrip("\n")
            if line.startswith("event: "):
                current = line[7:]
                continue
            if not line.startswith("data:"):
                continue
            try:
                data = json.loads(line[5:].strip())
            except json.JSONDecodeError:
                continue
            if current == "delta":
                seg = data.get("seg", "")
                buffers[seg] = buffers.get(seg, "") + (data.get("text") or "")
            elif current == "corrected":
                seg = data.get("seg") or data.get("segment") or ""
                if seg and data.get("text"):
                    buffers[seg] = data["text"]     # 重写是整段替换，不是追加
            elif current == "segment":
                statuses.append((data.get("seg"), data.get("status"),
                                 (data.get("why") or "")[:70]))
            elif current in ("reply", "note", "error", "done", "suggest", "corrected"):
                others.append(f"{current}: {json.dumps(data, ensure_ascii=False)[:150]}")

    reason = buffers.get("reason", "")
    pathlib.Path("_tools/last_reason.md").write_text(reason, encoding="utf-8")
    layers = [name for name in ("结构", "机制", "时间", "互证")
              if _layer_present(name, reason)]
    anchors = re.findall(r"\[(?:八字|紫微|星盘|占星|星座|塔罗|合盘)\.", reason)
    advice = buffers.get("advice", "")
    count = len(re.findall(r"^\s*\d+[.、]", advice, re.M))
    print(f"依据字数：{len(reason)}")
    print(f"四层命中：{layers or '无'}（{len(layers)}/4）")
    print(f"锚点数：{len(anchors)}")
    print(f"结论：{buffers.get('verdict', '').strip()[:90]}")
    print(f"建议条数：{count}")
    print("段状态：", statuses)
    for item in others[:6]:
        print("事件：", item)
    return 0


if __name__ == "__main__":
    sys.exit(main())
