"""整卷快照的 sha256 清单：让"快照被改了"这件事在 review 里看得见。

为什么需要它：`engine/knowledge/data/canon/.gitattributes` 给 `snapshots/**` 标了
`-diff linguist-vendored`——好处是 100 万字节的古籍正文不污染每次 diff，
坏处是**快照的改动在 `git diff` 里只显示 "Bin …"，一个字都看不见**。
而快照是引文的最终依据：它被改一个标点，条目里"引文能在快照里 `in` 到"这条断言
就可能先红后绿（改引文的人和改快照的人不是同一个人时尤其危险）。

清单是那份"看不见的 diff"的替代品：
- `--check`（默认行为，CI/测试用）只比对，不写文件，不一致就非零退出；
- `--write` 才是重新生成。**重新生成必须是一个明确的动作**，不许顺手跑一下就过。

口径：按**字节**算（快照是逐字照录的正文，不做任何行尾/编码归一），
路径用相对仓库根的 POSIX 形式并排序，文件用 LF 换行——同一个快照在任何机器上都得到同一行。
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CANON_DIR = ROOT / "engine" / "knowledge" / "data" / "canon"
SNAPSHOT_DIR = CANON_DIR / "snapshots"
MANIFEST = CANON_DIR / "snapshots.sha256"


def snapshot_files() -> list[Path]:
    """所有快照文件（不含清单自己、不含 .gitattributes 这类元数据）。"""
    if not SNAPSHOT_DIR.is_dir():
        return []
    return sorted((p for p in SNAPSHOT_DIR.rglob("*") if p.is_file()),
                  key=lambda p: str(p.relative_to(ROOT)).replace("\\", "/"))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def render() -> str:
    lines = [f"{digest(path)}  {str(path.relative_to(ROOT)).replace(chr(92), '/')}"
             for path in snapshot_files()]
    return "\n".join(lines) + "\n"


def parse(text: str) -> dict[str, str]:
    """清单 → {路径: sha256}。格式不对的行直接抛错，不跳过。"""
    out: dict[str, str] = {}
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        parts = line.split(None, 1)
        if len(parts) != 2 or len(parts[0]) != 64:
            raise ValueError(f"快照清单第 {number} 行格式不对：{raw!r}")
        out[parts[1].strip()] = parts[0]
    return out


def check(expected: dict[str, str] | None = None) -> list[str]:
    """返回问题列表；空列表＝清单与磁盘一致。"""
    if expected is None:
        if not MANIFEST.is_file():
            return [f"快照清单不存在：{MANIFEST.relative_to(ROOT)}（跑 --write 生成）"]
        expected = parse(MANIFEST.read_text(encoding="utf-8"))

    problems: list[str] = []
    on_disk = {str(path.relative_to(ROOT)).replace("\\", "/"): path
               for path in snapshot_files()}

    for rel, want in sorted(expected.items()):
        path = on_disk.get(rel)
        if path is None:
            problems.append(f"清单里的快照文件不存在：{rel}")
            continue
        got = digest(path)
        if got != want:
            problems.append(f"快照内容变了：{rel}（清单 {want[:12]}… / 实际 {got[:12]}…）")

    for rel in sorted(set(on_disk) - set(expected)):
        problems.append(f"磁盘上有清单没收录的快照：{rel}（改了文件却没重算清单？）")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="整卷快照 sha256 清单（默认只校验）")
    parser.add_argument("--write", action="store_true", help="重新生成清单")
    args = parser.parse_args(argv)

    if args.write:
        text = render()
        MANIFEST.write_text(text, encoding="utf-8", newline="\n")
        count = len(text.strip().splitlines())
        print(f"已写入 {MANIFEST.relative_to(ROOT)}（{count} 个快照）")
        return 0

    problems = check()
    for line in problems:
        print(f"  - {line}")
    if problems:
        return 1
    print(f"快照与清单一致（{len(snapshot_files())} 个文件）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
