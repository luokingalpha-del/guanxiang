"""起后端，并把 `.env` 里的配置读进环境（不打印任何值）。

为什么需要这个脚本：`api/deps.py` 只在进程环境里有 `DEEPSEEK_API_KEY` 时才用真模型写手，
否则静默退回 ReplayWriter。密钥不能写进任何被跟踪的文件，也不该出现在命令行历史里，
所以约定是：**你把密钥写进 `.env`（已在 .gitignore 里），本脚本把它读进环境再起服务。**

不引入 `python-dotenv`：这只是一次 `KEY=VALUE` 的读文件，标准库足够，
少一个依赖就少一条供应链与许可证审查。

用法：
    .\\_tools\\python311\\python.exe _tools\\run_server.py [--port 8000]

安全约定：
- 只打印"加载了哪些键名 + 值长度"，绝不打印值本身；
- `.env` 不存在就照常起服务（会退回 replay），并明确告知这一点；
- 不把 `.env` 内容写进日志、不落盘任何副本。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / ".env"
SENSITIVE = ("KEY", "TOKEN", "SECRET", "PASSWORD")


def load_env(path: Path = ENV_FILE) -> list[tuple[str, bool, int]]:
    """把 .env 读进 os.environ。返回 [(键名, 是否新建, 值长度)]，不含值。"""
    if not path.exists():
        return []
    loaded: list[tuple[str, bool, int]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if not key:
            continue
        created = key not in os.environ
        if created:
            os.environ[key] = value
        loaded.append((key, created, len(value)))
    return loaded


def describe(loaded: list[tuple[str, bool, int]]) -> None:
    if not loaded:
        print(f"[env] 没有找到 {ENV_FILE.name}，按现有环境启动", flush=True)
        return
    print(f"[env] 读到 {ENV_FILE.name}，共 {len(loaded)} 项：", flush=True)
    for key, created, size in loaded:
        mark = "已设置" if created else "已存在（不覆盖）"
        hidden = any(word in key.upper() for word in SENSITIVE)
        shown = f"长度 {size}" if hidden else "非敏感"
        print(f"[env]   {key:28s} {mark}  {shown}", flush=True)


def main(argv: list[str]) -> int:
    port = "8000"
    if "--port" in argv:
        port = argv[argv.index("--port") + 1]
    describe(load_env())

    has_key = bool(os.environ.get("DEEPSEEK_API_KEY"))
    disabled = os.environ.get("LLM_DISABLED") == "1"
    mode = "replay" if (disabled or not has_key) else "llm"
    print(f"[env] writer 模式：{mode}"
          + ("（没有密钥或 LLM_DISABLED=1，前端会显式标注回放）" if mode == "replay" else ""),
          flush=True)
    if mode == "llm":
        model = os.environ.get("DEEPSEEK_MODEL") or "deepseek-flash"
        base = os.environ.get("DEEPSEEK_BASE_URL") or "https://api.deepseek.com"
        print(f"[env] model={model}  base={base}", flush=True)

    import uvicorn

    uvicorn.run("api.main:app", host="127.0.0.1", port=int(port), log_level="info")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
