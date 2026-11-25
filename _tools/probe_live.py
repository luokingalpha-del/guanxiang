"""裸探针：直接打 /chat/completions，把原始响应结构打出来。

为什么需要它：`check_llm.py` 的第二关只看 HTTP 是否 200，
收到 0 个分片、内容为空也照样判 ✅——那等于没验证。
这里把 status、finish_reason、usage、content 与 reasoning_content 都打出来，
让"通了"这件事有结构证据。

密钥从环境变量读，脚本不打印、不落盘。
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
KEY = os.environ.get("DEEPSEEK_API_KEY", "")
MODELS = [m for m in sys.argv[1:]] or [os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")]


def call(model: str, *, stream: bool, prompt: str = "只回复两个字：收到") -> dict:
    body = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 64,
        "temperature": 0.2,
        "stream": stream,
    }).encode()
    req = urllib.request.Request(
        f"{BASE}/chat/completions",
        data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"},
    )
    started = time.time()
    try:
        resp = urllib.request.urlopen(req, timeout=120)
    except urllib.error.HTTPError as exc:
        return {"ok": False, "status": exc.code, "detail": exc.read().decode("utf-8", "replace")[:400]}

    if not stream:
        raw = resp.read().decode("utf-8", "replace")
        took = time.time() - started
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return {"ok": False, "status": resp.status, "detail": raw[:400]}
        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        return {
            "ok": bool(msg.get("content")),
            "status": resp.status,
            "seconds": round(took, 2),
            "finish_reason": choice.get("finish_reason"),
            "content": (msg.get("content") or "")[:120],
            "reasoning": (msg.get("reasoning_content") or "")[:60],
            "usage": data.get("usage"),
        }

    chunks, texts, finish = 0, [], None
    for line in resp:
        line = line.strip()
        if not line or not line.startswith(b"data:"):
            continue
        payload = line[5:].strip()
        if payload == b"[DONE]":
            break
        try:
            event = json.loads(payload)
        except json.JSONDecodeError:
            continue
        chunks += 1
        for ch in event.get("choices") or []:
            delta = ch.get("delta") or {}
            if delta.get("content"):
                texts.append(delta["content"])
            if ch.get("finish_reason"):
                finish = ch["finish_reason"]
    took = time.time() - started
    joined = "".join(texts)
    return {"ok": bool(joined), "status": resp.status, "seconds": round(took, 2),
            "chunks": chunks, "finish_reason": finish, "content": joined[:120]}


for model in MODELS:
    print(f"================ {model} ================")
    plain = call(model, stream=False)
    print("非流式:", json.dumps(plain, ensure_ascii=False))
    streamed = call(model, stream=True)
    print("流式  :", json.dumps(streamed, ensure_ascii=False))
