"""金样本校验清单（`_tools/iztro-oracle/golden.sha256`）的守门测试。

为什么需要这一层：对齐测试只能证明"引擎 == 当前仓库里那份 JSON"。
如果 JSON 本身被悄悄改过（手改一个字段让断言变绿、或者从别的版本拷了一份），
对齐测试照样全绿，而金样本已经不代表 iztro 2.6.5 了。
所以这里独立地锁三件事：

1. 清单里列出的文件**都存在**（金样本被误删/漏提交 → 红）；
2. 每个文件的 sha256 **与清单一致**（金样本被悄悄改 → 红）；
3. 清单**覆盖了测试真正读取的文件**——覆盖关系从每个读取金样本的测试模块自己
   声明的 `GOLDEN_FILES` 常量取（`test_ziwei_alignment.py`、`test_ziwei_shishen12.py`），
   不在这里硬编码第二份路径：新增金样本时只改被测模块，这里自动把清单逼齐。

清单格式与 `sha256sum` 兼容：每行 `<64 位小写 hex><两个空格><仓库根相对路径>`。
在仓库根目录执行 `sha256sum -c _tools/iztro-oracle/golden.sha256` 可等价复核。
重新生成清单的命令见 `_tools/iztro-oracle/README.md`。
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

# 覆盖关系取自读取金样本的测试模块本身：新增金样本时只要改那边的 GOLDEN_FILES，
# 这里会自动要求清单同步，不需要在第三个地方再写一遍路径。
from test_ziwei_alignment import GOLDEN_FILES as ALIGNMENT_GOLDEN_FILES
from test_ziwei_shishen12 import GOLDEN_FILES as SHISHEN12_GOLDEN_FILES

# 「测试读到的全部金样本」= 各模块声明之并集。加一个模块就多一条来源，
# 不是在这里加一个新常量——清单覆盖率这件事仍然只有一个真源。
GOLDEN_FILES: tuple[Path, ...] = ALIGNMENT_GOLDEN_FILES + SHISHEN12_GOLDEN_FILES

REPO_ROOT = Path(__file__).resolve().parents[1]
MANIFEST = REPO_ROOT / "_tools" / "iztro-oracle" / "golden.sha256"
ORACLE_DIR = REPO_ROOT / "_tools" / "iztro-oracle"


def _read_manifest() -> list[tuple[str, str]]:
    """解析清单，返回 [(sha256, 仓库根相对路径), ...]，保持文件里的顺序。"""
    assert MANIFEST.is_file(), (
        f"金样本校验清单不存在：{MANIFEST}。"
        "生成方式见 _tools/iztro-oracle/README.md（sha256 清单是证据可复现的一部分，不能缺）"
    )
    entries: list[tuple[str, str]] = []
    for lineno, raw in enumerate(MANIFEST.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        parts = line.split()
        assert len(parts) == 2, f"{MANIFEST}:{lineno} 格式应为 `<sha256>  <路径>`，实际是 {raw!r}"
        digest, rel = parts
        assert len(digest) == 64 and all(c in "0123456789abcdef" for c in digest), (
            f"{MANIFEST}:{lineno} sha256 不是 64 位小写 hex：{digest!r}"
        )
        entries.append((digest, rel))
    return entries


MANIFEST_ENTRIES = _read_manifest()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _id(entry: tuple[str, str]) -> str:
    return entry[1]


def test_manifest_is_not_empty():
    """空清单会让后面每条断言都"因为没东西可查"而通过——先钉死它非空。"""
    assert len(MANIFEST_ENTRIES) >= len(GOLDEN_FILES), (
        f"清单只有 {len(MANIFEST_ENTRIES)} 条，少于测试读到的 {len(GOLDEN_FILES)} 个金样本"
    )


def test_no_duplicate_entries():
    """同一路径登记两次会让"改了没发现"变成可能（后一条掩盖前一条）。"""
    paths = [rel for _, rel in MANIFEST_ENTRIES]
    dupes = sorted({p for p in paths if paths.count(p) > 1})
    assert dupes == [], f"清单里有重复条目：{dupes}"


@pytest.mark.parametrize("entry", MANIFEST_ENTRIES, ids=_id)
def test_listed_file_exists(entry):
    """① 清单列出的文件必须都在。缺文件是"证据丢了"，不是"跳过"。"""
    digest, rel = entry
    path = REPO_ROOT / rel
    assert path.is_file(), (
        f"清单登记了 {rel}（sha256={digest[:12]}…），但工作区里没有这个文件。"
        "要么补回金样本，要么确认作废后重新生成清单；不要留着悬空条目"
    )


@pytest.mark.parametrize("entry", MANIFEST_ENTRIES, ids=_id)
def test_listed_hash_matches(entry):
    """② 每个文件的 sha256 必须与清单一致——金样本被悄悄改动就会在这里红。"""
    digest, rel = entry
    path = REPO_ROOT / rel
    assert path.is_file(), f"无法校验 {rel}：文件不存在（先修 test_listed_file_exists 那条）"
    actual = _sha256(path)
    assert actual == digest, (
        f"{rel} 的 sha256 与清单不一致：\n"
        f"  清单：{digest}\n"
        f"  实际：{actual}\n"
        "金样本要么被改过，要么是重新生成后忘了更新清单。"
        "确认为合法重生成后，按 _tools/iztro-oracle/README.md 重算清单并提交"
    )


def test_manifest_covers_golden_files_declared_by_tests():
    """③ 清单必须覆盖**测试模块从 `GOLDEN_FILES` 声明的全部金样本**。

    路径来自各测试模块自己的常量（单一真源，本文件只是把几份并起来）。
    覆盖不上就意味着某个测试读的金样本没人校验哈希——被改了也没人发现。
    """
    listed = {rel for _, rel in MANIFEST_ENTRIES}
    needed = {p.resolve().relative_to(REPO_ROOT).as_posix() for p in GOLDEN_FILES}
    missing = sorted(needed - listed)
    assert missing == [], (
        f"清单没有覆盖测试要读的金样本：{missing}。"
        "补进 _tools/iztro-oracle/golden.sha256 后重跑"
    )


def test_oracle_dir_json_are_all_listed():
    """oracle 目录下的 *.json 产物都要登记（防止新增金样本却漏进清单）。

    只查该目录的顶层；node_modules/ 等子目录不在此列。
    `package.json` / `package-lock.json` 是 npm 清单而非金样本，按名字排除。
    """
    listed = {rel for _, rel in MANIFEST_ENTRIES}
    present = sorted(
        p.resolve().relative_to(REPO_ROOT).as_posix()
        for p in ORACLE_DIR.glob("*.json")
        if p.is_file() and not p.name.startswith("package")
    )
    unlisted = [p for p in present if p not in listed]
    assert unlisted == [], (
        f"这些金样本在 _tools/iztro-oracle/ 里存在但没登记进清单：{unlisted}。"
        "要么按 README 重算清单，要么确认它不该入库后删除"
    )
