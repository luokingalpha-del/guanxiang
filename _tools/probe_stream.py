"""看清流式响应里正文到底在哪个字段（排查"0 字"用）。

背景：真实调用返回 200、65 个分片，但正文 0 字。要么正文走了 `reasoning_content`，
要么预算被思考吃光（`finish_reason=length`）。这个脚本把每类字段的出现次数、
首尾片段、最后一条 finish_reason 全打出来，不猜。
"""

import json
import os
import urllib.request

BASE = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
KEY = os.environ.get("DEEPSEEK_API_KEY", "")
MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")

PROMPT = "用一句话说明：为什么天会下雨。"


def stream(max_tokens: int) -> None:
    body = json.dumps({
        "model": MODEL,
        "messages": [{"role": "user", "content": PROMPT}],
        "max_tokens": max_tokens,
        "temperature": 0.3,
        "stream": True,
    }).encode()
    req = urllib.request.Request(
        f"{BASE}/chat/completions",
        data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"},
    )
    resp = urllib.request.urlopen(req, timeout=180)
    keys: dict[str, int] = {}
    content: list[str] = []
    reasoning: list[str] = []
    finish = None
    first_shape = None
    for line in resp:
        line = line.strip()
        if not line.startswith(b"data:"):
            continue
        payload = line[5:].strip()
        if payload == b"[DONE]":
            break
        try:
            event = json.loads(payload)
        except json.JSONDecodeError:
            continue
        if first_shape is None:
            first_shape = event
        for ch in event.get("choices") or []:
            delta = ch.get("delta") or {}
            for key in delta:
                keys[key] = keys.get(key, 0) + 1
            if delta.get("content"):
                content.append(delta["content"])
            if delta.get("reasoning_content"):
                reasoning.append(delta["reasoning_content"])
            if ch.get("finish_reason"):
                finish = ch["finish_reason"]
    print(f"--- max_tokens={max_tokens} ---")
    print("delta 字段出现次数:", keys)
    print("finish_reason:", finish)
    print(f"正文 {sum(len(c) for c in content)} 字:", "".join(content)[:160])
    print(f"思考 {sum(len(c) for c in reasoning)} 字:", "".join(reasoning)[:160])
    if first_shape:
        print("首个分片结构:", json.dumps(first_shape, ensure_ascii=False)[:300])


for budget in (256, 1200):
    stream(budget)
