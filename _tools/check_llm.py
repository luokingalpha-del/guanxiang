"""模型通道自检：不用跑整个应用，一条命令确认 base_url / model / key 是否配套。

用法：

    $env:DEEPSEEK_API_KEY='…'          # 你自己的密钥，脚本不打印、不落盘
    $env:DEEPSEEK_BASE_URL='https://api.deepseek.com'
    $env:DEEPSEEK_MODEL='deepseek-flash'
    .\\_tools\\python311\\python.exe _tools\\check_llm.py

为什么要这个脚本：通道配错时应用只会报"生成失败"，而真正的原因通常是
**模型名不在该网关的支持列表里**（各家的 id 不通用）。这里直接把它查出来。

## 判据（踩过一次假绿，写死在这里）

`✅ 收到 0 个分片，内容：''` 曾经被当成通过——因为只判断"没抛异常"。
零分片、空正文都是失败：说明连上了但什么都没拿到（模型名不对、额度耗尽、
或者思考把 `max_tokens` 全吃掉了）。所以这里要求**正文非空**。
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine.common.errors import EngineUnavailableError      # noqa: E402
from engine.llm.base import DeepSeekProvider, Message        # noqa: E402

MIN_CONTENT_CHARS = 1


def list_models(base_url: str, key: str) -> list[str] | None:
    req = urllib.request.Request(f"{base_url.rstrip('/')}/models",
                                 headers={"Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            payload = json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            print(f"  ❌ 密钥被拒：HTTP {exc.code}")
        else:
            print(f"  列模型被拒：HTTP {exc.code}（有的网关不开放列表，跳过）")
        return None
    except Exception as exc:                                 # noqa: BLE001
        print(f"  列模型失败：{type(exc).__name__}")
        return None
    items = payload.get("data") if isinstance(payload, dict) else None
    return [str(item.get("id")) for item in items or [] if isinstance(item, dict)]


def main() -> int:
    key = os.environ.get("DEEPSEEK_API_KEY", "")
    base = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    model = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")

    print(f"通道 : {base}")
    print(f"模型 : {model}")
    print(f"密钥 : {'已设置（长度 ' + str(len(key)) + '）' if key else '未设置'}")
    if not key:
        print("\n未设置 DEEPSEEK_API_KEY，无法自检。")
        return 2

    print("\n[1/2] 拉支持列表（判断模型名是否可用）")
    models = list_models(base, key)
    if models is None:
        print("  跳过模型名核对")
    elif model in models:
        print(f"  ✅ {model} 在支持列表中（共 {len(models)} 个）")
    else:
        near = [m for m in models if m.lower().startswith("deepseek")][:8]
        print(f"  ❌ {model} 不在支持列表（共 {len(models)} 个）")
        if near:
            print(f"  可用的 deepseek 系：{', '.join(near)}")
        return 1

    print("\n[2/2] 发一次真实请求（8 tokens，验证密钥与流式）")
    provider = DeepSeekProvider(api_key=key, base_url=base, model=model)
    try:
        chunks = list(provider.stream([Message("user", "只回复两个字：收到")], max_tokens=8))
    except EngineUnavailableError as exc:
        print(f"  ❌ {str(exc)[:200]}")
        print(f"  尝试过的通道：{provider.channels_tried}")
        return 1
    text = "".join(chunks)
    thinking_note = f"（思考 {provider.last_thinking_chars} 字，不计入正文）" \
        if provider.last_thinking_chars else ""

    if not chunks:
        print(f"  ❌ 一个分片都没收到（连接成功但没有数据）。思考={provider.thinking}，"
              f"试试调大 max_tokens 或换模型名")
        return 1
    if len(text.strip()) < MIN_CONTENT_CHARS:
        print(f"  ❌ 收到 {len(chunks)} 个分片但正文为空{thinking_note}——"
              "通常是 max_tokens 被思考吃光，或模型名指向了一个只会思考的端点")
        return 1
    print(f"  ✅ 收到 {len(chunks)} 个分片，正文 {len(text.strip())} 字{thinking_note}："
          f"{text.strip()[:40]!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
