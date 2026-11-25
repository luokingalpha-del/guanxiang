"""用**真实解读 prompt** 打一次原始流式，看模型到底回了什么。

这一步是为了分清两种可能：是模型的正文没出来（预算被思考吃光 / 被安全策略挡住），
还是我们的客户端把它丢了。用同一份 prompt、同一个预算（2600），把每个分片的
finish_reason、正文长度、思考长度都记下来。
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, r"D:\DeepSeek\紫薇斗数")

from engine.bazi.engine import build_bazi_chart
from engine.reading.prompt_builder import build_messages

BASE = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
KEY = os.environ.get("DEEPSEEK_API_KEY", "")
MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")

chart = build_bazi_chart({
    "calendar_type": "solar",
    "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
    "gender": "male", "time_precision": "L0",
    "birthplace": {"name": "北京", "latitude": 39.90, "longitude": 116.41, "tz_offset_minutes": 480},
})
messages = build_messages("bazi", chart)
prompt_chars = sum(len(m.content) for m in messages)
print(f"prompt: {len(messages)} 条消息，共 {prompt_chars} 字")

body = json.dumps({
    "model": MODEL,
    "messages": [m.to_dict() for m in messages],
    "temperature": 0.6,
    "max_tokens": 2600,
    "stream": True,
}).encode()
req = urllib.request.Request(
    f"{BASE}/chat/completions", data=body,
    headers={"Content-Type": "application/json", "Authorization": f"Bearer {KEY}",
             "Accept": "text/event-stream"},
)
started = time.time()
try:
    resp = urllib.request.urlopen(req, timeout=300)
except urllib.error.HTTPError as exc:
    print("HTTP", exc.code, exc.read().decode("utf-8", "replace")[:600])
    raise SystemExit(1)

content, reasoning, finish, chunks, first = [], [], None, 0, None
for raw in resp:
    line = raw.decode("utf-8", "replace").strip()
    if not line.startswith("data:"):
        continue
    payload = line[5:].strip()
    if payload == "[DONE]":
        break
    try:
        event = json.loads(payload)
    except json.JSONDecodeError:
        continue
    chunks += 1
    if first is None:
        first = event
    for ch in event.get("choices") or []:
        delta = ch.get("delta") or {}
        if delta.get("content"):
            content.append(delta["content"])
        if delta.get("reasoning_content"):
            reasoning.append(delta["reasoning_content"])
        if ch.get("finish_reason"):
            finish = ch["finish_reason"]

body_text = "".join(content)
print(f"耗时 {time.time()-started:.1f}s | 分片 {chunks} | finish_reason={finish}")
print(f"正文 {len(body_text)} 字 | 思考 {sum(len(r) for r in reasoning)} 字")
print("---- 正文前 600 字 ----")
print(body_text[:600])
print("---- 思考前 300 字 ----")
print("".join(reasoning)[:300])
print("---- 首个分片 ----")
print(json.dumps(first, ensure_ascii=False)[:400] if first else "无")
