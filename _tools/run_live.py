"""把本机凭据注入环境后跑 `live_smoke.py`（**本身不含任何密钥**）。

    python _tools/run_live.py --runs 2 --model DeepSeek-V4.1-Flash-1017

为什么要有这层包装：`live_smoke.py` 只认环境变量，而本机的 key 在
`~/.dsh/.credentials.yaml`。包装层负责"把 key 放进进程"，跑测脚本本身保持
"不读文件、不打印密钥"——那条纪律不能因为这次方便就破掉。
"""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from _tools.live_config import load, masked  # noqa: E402

if not load():
    print("没有可用的 DEEPSEEK_API_KEY（也不在本机凭据文件里），未执行")
    raise SystemExit(2)

print("[env]", masked())
target = str(ROOT / "_tools" / "live_smoke.py")
sys.argv = [target, *sys.argv[1:]]
runpy.run_path(target, run_name="__main__")
