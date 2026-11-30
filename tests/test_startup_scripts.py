"""启动脚本必须能被本机的 PowerShell 5.1 解析。

2026-11-26 拉起服务时踩到的真事：`scripts/dev-api.ps1` 是 **UTF-8 无 BOM**，
而 Windows PowerShell 5.1 读无 BOM 的 .ps1 会按系统 ANSI（这里是 cp936/gb2312）解码——
一句中文注释被解成另一串字节，把下一条 `if` 吞掉，于是报
`L21:1 Unexpected token '}'`。也就是说：**照 README 敲的那条命令根本起不来**，
而此前一直是用裸 uvicorn 命令起的，所以这个坑藏了很久。

修法不是换 PowerShell 7（用户机器上是哪个就得支持哪个），而是给脚本补 BOM：
带 BOM 时 5.1 会正确按 UTF-8 解码。这条测试保证以后新增脚本不会再漏。
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
PS1 = sorted(SCRIPTS.glob("*.ps1"))
BOM = b"\xef\xbb\xbf"


def test_there_are_startup_scripts():
    assert PS1, "scripts/ 下应当有启动脚本"


@pytest.mark.parametrize("path", PS1, ids=[p.name for p in PS1])
def test_script_parses_under_utf8(path: Path):
    """先确认内容本身是合法 UTF-8（并集里最常见的是"用 GBK 存的"）。"""
    raw = path.read_bytes()
    text = raw[len(BOM):] if raw.startswith(BOM) else raw
    text.decode("utf-8")            # 不是合法 UTF-8 会在这里抛错


@pytest.mark.parametrize("path", PS1, ids=[p.name for p in PS1])
def test_non_ascii_script_has_bom(path: Path):
    """含中文的 .ps1 必须有 UTF-8 BOM，否则 PowerShell 5.1 按 ANSI 读、解析失败。"""
    raw = path.read_bytes()
    text = raw.decode("utf-8", errors="replace")
    has_bom = raw.startswith(BOM)
    has_non_ascii = any(ord(ch) > 127 for ch in text)
    if has_non_ascii and not has_bom:
        pytest.fail(f"{path.name} 含中文却没有 UTF-8 BOM：PowerShell 5.1 会按 ANSI 解码并解析失败")


@pytest.mark.parametrize("path", PS1, ids=[p.name for p in PS1])
def test_script_does_not_hardcode_secrets(path: Path):
    """启动脚本只能读环境变量，不许把密钥写进去。"""
    text = path.read_text(encoding="utf-8-sig")
    assert not re.search(r"DEEPSEEK_API_KEY\s*=\s*['\"]", text), \
        f"{path.name} 给 DEEPSEEK_API_KEY 赋了字面值；密钥只许从环境读"
    for marker in ("sk-", "QC-"):
        assert marker not in text, f"{path.name} 里出现了疑似密钥前缀 {marker}"
