"""L1 对照脚本：只算结构与计数，不打印任何 L1 文本。

这份脚本的存在理由只有一个：`docs/64` 里每个数字都要能被别人重算一遍。
它读的是 **gitignored** 的 `_tools/_scratch/l1/`（取数步骤见 docs/64 §1），
**不读也不写**任何仓库内的数据文件；打印内容限于四类：

1. L1 的条数（按 `topic` / `scope` / 证据档分桶）；
2. 分类键名与"每个命名空间有几个不同键"（键＝结构，不是句子）；
3. 我们的谓词清单、`when` 元数直方图、topic 分布（我们自己写的，随便打）；
4. 两侧键集合的交集与差集。

刻意不打印：`rule_text` / `normalized_statement` / `conditions` / `exceptions` /
`procedure` / `theme` 的任何取值，以及任何书名、页码、字幕时间码原值。
`theme` 字段是**段落标题**（"某书某章某节"式短句），属对方文本，故只计个数不计内容。

跑法（仓库根）：
    .\\_tools\\python311\\python.exe _tools\\l1_compare.py

拿不到 scratch 数据时它只报缺口，不编数字。
"""

from __future__ import annotations

import collections
import csv
import os
import pathlib
import sys

SCRATCH = pathlib.Path("_tools/_scratch/l1/watchkd__liangxiangrun-bazi")
RULES_CSV = SCRATCH / "data/rules.csv"
BARE = "<无命名空间>"

# 我们自己的口径：出现在 docs/64 里的对照基准（全部来自本仓库，非 L1）
OUR_SHENSHA = ("天乙贵人", "羊刃", "驿马", "华盖", "孤辰", "魁罡", "桃花", "天德贵人")
OUR_RELATIONS = ("六冲",)
# match.py 已实现、但我们的规则表里一条都没用到的关系类型（`holds()` 的 mapping 键）
MATCH_RELATION_KEYS = ("六合", "三合", "三会", "六冲", "六害", "刑", "五合", "天干相冲")


def _fail(msg: str) -> int:
    print(f"[跳过] {msg}")
    print("       取数步骤见 docs/64 §1；数据只许落在 _tools/_scratch/l1/（gitignored）。")
    return 2


def _load_rules() -> list[dict]:
    with RULES_CSV.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def _tags(row: dict) -> list[str]:
    return [s.strip() for s in (row.get("trigger_tags") or "").split("|") if s.strip()]


def _namespaces(rows: list[dict]) -> dict[str, set[str]]:
    out: dict[str, set[str]] = collections.defaultdict(set)
    bare: set[str] = set()
    for row in rows:
        for tag in _tags(row):
            if ":" in tag:
                key, value = tag.split(":", 1)
                out[key].add(value)
            else:
                bare.add(tag)
    out[BARE] = bare
    return out


def report_l1() -> int:
    rows = _load_rules()
    raw = RULES_CSV.read_bytes()
    print("== L1 取数（只读，路径 gitignored） ==")
    print(f"  rules.csv: {len(raw)} B / {raw.count(chr(10).encode())} 行 / {len(rows)} 条记录")
    for field in ("topic", "scope", "evidence_grade", "verification_status", "attribution_type"):
        counter = collections.Counter(r.get(field) or "<空>" for r in rows)
        print(f"  {field}: {len(counter)} 种")
        for value, n in counter.most_common():
            print(f"      {value} = {n}")
    print(f"  theme（段落标题，只计个数）: {len({r.get('theme') for r in rows})} 个不同标题")

    namespaces = _namespaces(rows)
    print("\n== L1 分类键（命名空间 → 不同键数 / 覆盖条数） ==")
    for key in sorted(namespaces, key=lambda k: -len(namespaces[k])):
        values = namespaces[key]
        if key == BARE:
            hits = sum(1 for r in rows if any(":" not in t for t in _tags(r)))
        else:
            hits = sum(1 for r in rows if any(t.split(":", 1)[0] == key for t in _tags(r)))
        print(f"  {key}: {len(values)} 键 / {hits} 条")

    shishen = {v for v in namespaces.get("十神", set()) if len(v) == 2}
    tagged = [r for r in rows if any(t.startswith("十神:") for t in _tags(r))]
    bound = [r for r in tagged
             if any(t.split(":", 1)[0] in {"宫位", "位置", "日", "时", "月", "支"} for t in _tags(r))]
    print(f"\n  十神记录: {len(tagged)} 条，其中带位置/柱位键的 {len(bound)} 条"
          f"（{100 * len(bound) // max(len(tagged), 1)}%）")
    print(f"  性别分叉: {sum(1 for r in rows if (r.get('scope') or '') in ('男命', '女命'))} 条")

    shensha = namespaces.get("神煞", set())
    print(f"\n  神煞键 {len(shensha)} 个；与我们 8 颗的交集: "
          f"{sorted(set(OUR_SHENSHA) & shensha) or '（空）'}")
    relations = set()
    for key in ("关系", "刑冲", "合会"):
        relations |= namespaces.get(key, set())
    print(f"  关系/刑冲/合会键 {len(relations)} 个；我们只用了 {OUR_RELATIONS}")

    # 对方文本字段的存在性检查：只报"这些列有内容"，不取值
    prose = [c for c in ("rule_text", "normalized_statement", "conditions", "exceptions", "procedure")
             if rows and rows[0].get(c) is not None]
    print(f"  未读取（刻意）的文本列: {prose}")
    return 0


def report_ours() -> int:
    sys.path.insert(0, os.getcwd())
    from engine.knowledge.rules_bazi import RULES as BAZI
    from engine.knowledge.rules_ziwei import RULES as ZIWEI

    print("\n== 我们的条目（本仓库） ==")
    for name, rules in (("bazi", BAZI), ("ziwei", ZIWEI)):
        print(f"  {name}: {len(rules)} 条；topic {dict(collections.Counter(r.topic for r in rules))}")
        print(f"      when 元数 {dict(collections.Counter(len(r.when) for r in rules))}；"
              f"谓词种类 {dict(collections.Counter(t[0] for r in rules for t in r.when))}")
        print(f"      出处档位 {dict(collections.Counter(r.citation.status for r in rules))}")
    used = {t for rules in (BAZI, ZIWEI) for r in rules for t in r.when}
    unused = [k for k in MATCH_RELATION_KEYS if ("关系", k) not in used]
    print(f"  match.py 支持但我们没用的关系谓词: {unused}")
    return 0


def main() -> int:
    if not RULES_CSV.exists():
        return _fail(f"没有找到 {RULES_CSV}")
    code = report_l1()
    if code:
        return code
    return report_ours()


if __name__ == "__main__":
    raise SystemExit(main())
