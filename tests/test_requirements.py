"""依赖清单与代码 import 必须对得上。

这不是形式主义：`engine/bazi/engine.py` 直接 `from lunar_python import Solar`，
而 requirements.txt 曾经漏掉它——干净环境装完依赖，八字引擎第一句就崩，
而且只有在"换机器/上 CI"的时候才会暴露。
"""

from __future__ import annotations

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
REQ = ROOT / "requirements.txt"

# PyPI 分发名 → 实际 import 名（只有不一致的才需要写在这里）
IMPORT_NAME = {"pyswisseph": "swisseph", "uvicorn[standard]": "uvicorn"}


def _declared() -> dict[str, str]:
    out: dict[str, str] = {}
    for line in REQ.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name = re.split(r"[<>=!]", line)[0].strip()
        out[name] = line
    return out


def _runtime_imports() -> set[str]:
    """扫 engine/ 与 api/ 的 import，只留第三方包（跳过标准库与自家模块）。"""
    stdlib = {
        "abc", "argparse", "collections", "dataclasses", "datetime", "enum", "functools",
        "hashlib", "json", "math", "os", "pathlib", "random", "re", "string", "sys",
        "time", "typing", "unicodedata", "itertools", "textwrap", "warnings", "copy",
        "statistics", "traceback", "uuid", "decimal", "shutil", "tempfile", "contextlib",
        "logging", "sqlite3", "threading", "urllib", "http", "email", "base64", "binascii",
        # zoneinfo 是标准库；它读 IANA 数据时要靠 tzdata 包（Windows 无系统 tzdata），
        # 所以这里只把 zoneinfo 当标准库、把 tzdata 当第三方依赖声明。
        "zoneinfo",
    }
    found: set[str] = set()
    for path in list((ROOT / "engine").rglob("*.py")) + list((ROOT / "api").rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        for match in re.finditer(r"^\s*(?:from|import)\s+([A-Za-z_][\w]*)", text, re.M):
            name = match.group(1)
            if name in stdlib or name in {"engine", "api", "tests"} or name.startswith("_"):
                continue
            found.add(name)
    return found


class TestRequirements:
    def test_file_exists(self):
        assert REQ.is_file()

    def test_every_third_party_import_is_declared(self):
        declared = _declared()
        importable = {IMPORT_NAME.get(name, name): name for name in declared}
        missing = sorted(name for name in _runtime_imports() if name not in importable)
        assert not missing, f"这些 import 没有在 requirements.txt 里声明：{missing}"

    def test_lunar_python_is_pinned(self):
        """农历库必须钉版本：节气/干支边界一旦变，全盘结果都会变。"""
        declared = _declared()
        assert "lunar_python" in declared
        assert "==" in declared["lunar_python"]
