"""探一下接口接受不接受"少想/不想"的参数。

背景：真实调用里，模型在 11k 字的报告 prompt 上会把 6000 token 全用在
`reasoning_content`，正文 0 字。加预算只是往后推，真正的解法是让它别想那么多。

未知项（必须实测，不能猜）：DeepSeek 的 OpenAI 兼容接口对下面哪种写法有反应。
每种写法都用**同一个短问题**试，比较思考字数——短问题上思考只有一两百字，
一关就应该掉到 0。

密钥从环境变量读，脚本不打印、不落盘。
"""

import json
import os
import urllib.error
import urllib.request

BASE = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
KEY = os.environ.get("DEEPSEEK_API_KEY", "")
MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-flash")

PROMPT = "用一句话说明：为什么天会下雨。"
VARIANTS: list[tuple[str, dict]] = [
    ("baseline", {}),
    ("reasoning_effort=low", {"reasoning_effort": "low"}),
    ("reasoning_effort=minimal", {"reasoning_effort": "minimal"}),
    ("thinking=disabled", {"thinking": {"type": "disabled"}}),
    ("chat_template_kwargs.thinking=false", {"chat_template_kwargs": {"thinking": False}}),
]


def run(name: str, extra: dict) -> None:
    payload = {
        "model": MODEL,
        "messages": [{"role": "user", "content": PROMPT}],
        "max_tokens": 200,
        "stream": True,
        **extra,
    }
    req = urllib.request.Request(
        f"{BASE}/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {KEY}",
                 "Accept": "text/event-stream"},
    )
    content, reasoning, finish = [], [], None
    try:
        resp = urllib.request.urlopen(req, timeout=120)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:200]
        print(f"{name:34s} HTTP {exc.code}  {body}")
        return
    for raw in resp:
        line = raw.decode("utf-8", "replace").strip()
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            break
        try:
            event = json.loads(data)
        except json.JSONDecodeError:
            continue
        for ch in event.get("choices") or []:
            delta = ch.get("delta") or {}
            if delta.get("content"):
                content.append(delta["content"])
            if delta.get("reasoning_content"):
                reasoning.append(delta["reasoning_content"])
            if ch.get("finish_reason"):
                finish = ch["finish_reason"]
    print(f"{name:34s} 思考 {sum(len(r) for r in reasoning):4d} 字 | "
          f"正文 {sum(len(c) for c in content):3d} 字 | finish={finish}")


for name, extra in VARIANTS:
    run(name, extra)
