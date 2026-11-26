"""读取本机的网关凭据并注入环境变量（**只注入，不打印**）。

为什么要这个文件：项目的 provider 只认 `DEEPSEEK_API_KEY` / `DEEPSEEK_BASE_URL` /
`DEEPSEEK_MODEL` 三个环境变量，而本机真正的 key 由 DSH 存在
`~/.dsh/.credentials.yaml` 里（用户级配置，不在仓库、也不在 `.env`）。
用它只需要把三个变量填进当前进程，任何时候都不许把值写进日志、文档或测试输出。

用法（脚本里）：

    from _tools.live_config import load
    load()                      # 之后 DeepSeekProvider() 就是可用状态
"""
from __future__ import annotations

import os
import re
from pathlib import Path

CRED = Path.home() / ".dsh" / ".credentials.yaml"

# 网关（OpenAI 兼容）与模型 id。默认值取 DSH 里正在用的那一组，
# 换网关只改这三行，别的都不用动。
DEFAULT_BASE_URL = "https://aiping.cn/api/v1"
DEFAULT_MODEL = "DeepSeek-V4.1-Flash-1017"


def load(*, base_url: str = DEFAULT_BASE_URL, model: str = DEFAULT_MODEL) -> bool:
    """把 key 与网关参数写进 os.environ；返回是否成功。绝不打印 key。"""
    if os.environ.get("DEEPSEEK_API_KEY"):
        return True                      # 已经配好（CI 或用户自己 export 过）
    if not CRED.exists():
        return False
    text = CRED.read_text(encoding="utf-8")
    match = re.search(r"AIPING_API_KEY:\s*(\S+)", text)
    if not match:
        return False
    os.environ["DEEPSEEK_API_KEY"] = match.group(1).strip()
    os.environ.setdefault("DEEPSEEK_BASE_URL", base_url)
    os.environ.setdefault("DEEPSEEK_MODEL", model)
    return True


def masked() -> str:
    """给人看的自检行：只有长度和前缀，够判断"有没有配"，不够还原。"""
    key = os.environ.get("DEEPSEEK_API_KEY", "")
    if not key:
        return "未配置 DEEPSEEK_API_KEY"
    return (f"key len={len(key)} 前缀={key[:3]}…  "
            f"base_url={os.environ.get('DEEPSEEK_BASE_URL', '(默认)')}  "
            f"model={os.environ.get('DEEPSEEK_MODEL', '(默认)')}")
