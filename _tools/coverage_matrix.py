# -*- coding: utf-8 -*-
"""覆盖矩阵：板块 × 主题，看每个格子最高能到哪一档证据。

用法：
    .\\_tools\\python311\\python.exe _tools\\coverage_matrix.py

产物：
    docs/71-覆盖矩阵.md          —— 给人看的表（可直接排期）
    _tools/_scratch/coverage_matrix.json —— 同一份数据的机器可读版

口径（写进产物开头，别只写在代码里）：
- 一个格子的档位 = 该板块在该主题下**实际可用的断语条目**里最高的那一档；
- 四档：`无` < `通行说法` < `有落点` < `多源互证`；
- 另记第五种状态 `推演`：条目存在、但我们自己推的，原典里没有这句话。
  它不在这条阶梯上——比"通行说法"更弱（通行说法至少是别人也这么讲）。
"""
from __future__ import annotations

import collections
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import engine.knowledge as K  # noqa: E402

ORDER = ("多源互证", "有落点", "推演", "通行说法", "无")
RANK = {name: index for index, name in enumerate(ORDER)}   # 0 最强

# 知识库的 topic → 矩阵的列。`性格` 单列成「底色」：47/82 条都在这一格，
# 塞不进「事业/感情/财务/学业/健康」任何一列，硬塞就是失真。
TOPIC_TO_COLUMN = {
    "性格": "底色",
    "事业": "事业",
    "关系": "感情",
    "财务": "财务",
    "表达": "表达",
    # P5-88：紫微补了疾厄宫 14 条（topic=健康）。此前这一项没映射，
    # 14 条会被矩阵**静默丢掉**——表里看着是"无"，其实有内容。
    "健康": "健康",
    # 学业批：紫微补了 3 条（topic=学业，科举语境的今译）。同健康那一项，
    # 不映射就会被静默丢掉，表里继续显示「无」；映射后这一格是「有落点」，
    # 但那 3 条**全部判弱支持**——有落点说的是"指得到原文"，不是"原文在讲学业"。
    "学业": "学业",
}
COLUMNS = ("底色", "事业", "感情", "财务", "学业", "健康", "表达")
BOARDS = ("八字", "紫微", "星盘", "星座", "塔罗", "卦")


def tier_of(rule) -> str:
    """一条知识库规则能到哪一档。判据只读字段，不读措辞。"""
    citation = rule.citation
    sources = list(getattr(citation, "sources", ()) or ())
    landed = [s for s in sources
              if getattr(s, "independent", False)
              and (s.paragraph or "").strip()
              and (s.quote or "").strip()]
    if landed:
        books = {s.book for s in landed}
        if citation.status in (K.STATUS_CORROBORATED, K.STATUS_VERIFIED) and len(books) >= 2:
            return "多源互证"
        return "有落点"
    if getattr(citation, "level", "") == "本工具推演":
        return "推演"
    return "通行说法"


def knowledge_cells() -> dict[tuple[str, str], list[dict]]:
    cells: dict[tuple[str, str], list[dict]] = collections.defaultdict(list)
    for kind, board in (("bazi", "八字"), ("ziwei", "紫微"), ("zodiac", "星座"),
                        ("astro", "星盘")):
        for rule in K.rules_for(kind):
            column = TOPIC_TO_COLUMN.get(rule.topic)
            if not column:
                continue
            cells[(board, column)].append({
                "id": rule.id,
                "tier": tier_of(rule),
                "topic": rule.topic,
            })
    return cells


def tarot_tiers() -> dict[str, int]:
    """塔罗三档的实测数（`reference.provenance_counts()`）——**读数据，不写死**。

    为什么：P5-70 之前矩阵里写的是「31/78 推演」，那是手抄的；塔罗一改判，
    这句话就会变成假话，而它是排期依据的一部分。数字必须跟着数据走。
    """
    from engine.tarot import reference as R

    return dict(R.provenance_counts())


def tarot_cells() -> dict[tuple[str, str], list[dict]]:
    """塔罗：主题由问题卡决定；牌义来源逐张记（韦特原文 / 本工具推演）。"""
    from engine.tarot.questions import CARDS

    counts = tarot_tiers()
    note = (f"问题卡；78 张牌义按档位：直引 {counts.get('原典直引', 0)} / "
            f"部分支持 {counts.get('原典部分支持', 0)} / 推演 {counts.get('本工具推演', 0)}")

    focus_column = {"career": "事业", "love": "感情", "money": "财务",
                    "academic": "学业", "study": "表达", "overall": "底色"}
    cells: dict[tuple[str, str], list[dict]] = collections.defaultdict(list)
    for card in CARDS:
        column = focus_column.get(getattr(card, "focus", ""))
        if not column:
            continue
        cells[("塔罗", column)].append({
            "id": getattr(card, "id", ""),
            "tier": "有落点",          # 牌义原文：78 张都有韦特逐字引文
            "note": note,
        })
    return cells


def summarize(cells, board: str, column: str) -> tuple[str, int, list[str]]:
    rows = cells.get((board, column)) or []
    if not rows:
        return "无", 0, []
    best = min(rows, key=lambda row: RANK[row["tier"]])["tier"]
    return best, len(rows), [row["id"] for row in rows[:3]]


def render() -> tuple[list[str], dict]:
    """算一遍矩阵，返回（markdown 行，机器可读载荷）。写盘只在 `main()` 里做，
    这样测试可以重算并逐字节比对 `docs/71`，不用起子进程、不用改文件。"""
    cells = knowledge_cells()
    cells.update(tarot_cells())

    lines: list[str] = []
    add = lines.append
    add("# 71 · 覆盖矩阵（板块 × 主题）")
    add("")
    add("> 生成器：`_tools/coverage_matrix.py`（重跑即重算，不手改这张表）。")
    add("> 口径：一个格子的档位 = 该板块在该主题下**实际可用的断语条目**里最高的那一档；")
    add("> 四档 `无 < 通行说法 < 有落点 < 多源互证`，另记第五种状态 `推演`（我们自己推的，")
    add("> 原典里没有这句话——比通行说法更弱，因为它连『别人也这么讲』都没有）。")
    add("")
    add("## 1. 矩阵")
    add("")
    header = "| 板块 | " + " | ".join(COLUMNS) + " |"
    add(header)
    add("|" + "---|" * (len(COLUMNS) + 1))
    for board in BOARDS:
        if board == "卦":
            add("| 卦 | " + " | ".join(["不分主题"] * len(COLUMNS)) + " |")
            continue
        row = []
        for column in COLUMNS:
            tier, count, _ = summarize(cells, board, column)
            row.append(tier if tier == "无" else f"{tier} ·{count}")
        add("| " + board + " | " + " | ".join(row) + " |")
    add("")
    add("`*` 格内数字是**该格条目总数**，不是该档的条数；档位取的是这一格能到的最高档。")
    add("")
    add("`卦` 一行的「不分主题」不是空：64 卦的卦辞与爻辞都在（逐字原文），但**不按主题路由**——")
    add("一卦对任何问题都可用。把它硬填进七列，等于假装我们查过「健康这一格」。")
    add("")
    add("## 2. 每格抽样（前 3 条 id，按条目表顺序）")
    add("")
    add("| 板块 | 主题 | 档位 | 条数 | 抽样 |")
    add("|---|---|---|---|---|")
    for board in BOARDS:
        if board in ("星盘", "卦"):
            continue
        for column in COLUMNS:
            tier, count, sample = summarize(cells, board, column)
            if count == 0:
                continue
            add(f"| {board} | {column} | {tier} | {count} | " + "、".join(sample) + " |")
    add("")
    add("## 3. 水位读数")
    add("")
    total = len(BOARDS) * len(COLUMNS)
    na = len(COLUMNS)                       # 卦那一行：不分主题，不计入分母
    empty = 0
    landed = 0
    weak = 0
    for board in BOARDS:
        for column in COLUMNS:
            if board == "卦":
                continue
            tier, _, _ = summarize(cells, board, column)
            if tier == "无":
                empty += 1
            elif tier in ("有落点", "多源互证"):
                landed += 1
            else:
                weak += 1
    valid = total - na
    add(f"- 有效格 **{valid}**（42 格里去掉卦那 7 格「不分主题」）："
        f"有落点/多源互证 **{landed}**、通行说法或推演 **{weak}**、空 **{empty}**。")
    add(f"- 也就是说，**{landed}/{valid}** 的格子在「断语有出处」这一层立得住；其余要么是我们的话，要么没有。")
    tiers = tarot_tiers()
    tarot_pushed = tiers.get("本工具推演", 0)
    # 星盘条数不写死：P5-81 是 12 条、P5-83 补到 18，以后还会变——从条目表现算。
    astro_count = sum(len(rows) for (board, _), rows in cells.items() if board == "星盘")
    add("- 打折项：塔罗那 6 格按**牌义原文**记「有落点」，但 "
        f"{tarot_pushed}/78 张牌义本身是本工具推演")
    add("  （`docs/70` §7 第 2 项）；按「判断有没有出处」算，那 6 格要再降一档。")
    add("")
    add("## 4. 排期建议（按「空格最多、档位最低」）")
    add("")
    # 健康这一格的条数**现算**：健康批（八字 4 条）之后，"其余五个板块仍空"就不再是
    # 实话了。手写数字在这张表上已经错过一次（见 §3 塔罗那段的注释），所以这里读 cells。
    health = {board: summarize(cells, board, "健康") for board in BOARDS if board != "卦"}
    health_empty = [board for board, (_tier, count, _sample) in health.items() if not count]
    add(f"1. **健康**：紫微 P5-88 起有 {health['紫微'][1]} 条（疾厄宫十四主星）；"
        f"八字健康批有 {health['八字'][1]} 条（《滴天髓》〈疾病論〉，读的是五行权重与忌神，"
        "**只写倾向、不作医学判断**）。"
        f"其余{'、'.join(health_empty)}仍空。")
    add("   星座/星盘没有疾厄类底本；塔罗与卦不按主题路由。**别为了填格去凑通行说法**。")
    add("2. **学业**：塔罗 3 张问题卡；紫微 3 条（文昌在命、文曲在命、昌逢煞），")
    add("   **全部是科举语境的今译、同向性全判弱支持**——「有落点」只说明指得到原文，")
    add("   不说明原文在讲现代学业；要升档得先有「读书/考试」本身的底本。")
    add("   八字/星座仍空：这两块连「科举」都没有可落的原文，补出来只能是通行说法或推演。")
    add(f"3. **星盘**：P5-81/83 起有 {astro_count} 条（全部挂 Tetrabiblos 键、同向性全判弱支持），矩阵里 5 格翻成")
    add("   「有落点」；学业/健康仍是空。**它缺的不是底本而是「逐宫判读」那一层**——Lilly 仍只有")
    add("   81/889 页转录 + OCR，所以短期别再指望这格变「多源互证」。")
    add("4. **星座的财务/学业/健康**：三格空，而且这个板块**没有底本**。")
    add("   只能用「通行说法」补，且必须明示无底本——不建议当成「补覆盖」来做。")
    add("5. **表达**：八字 2、紫微 2、塔罗 3，**都已经是有落点**。这一列不是空档，别重复补。")
    add("6. 真正的短板不在空格，在**已填格的质量**："
        f"塔罗还有 {tarot_pushed}/78 张牌义是本工具推演（§7 第 2 项，P5-71/72/77 判过三轮）；")
    add("   紫微财帛/夫妻已由 3/5 条补到 17/19 条（P5-70），P5-76 起 27/28 条挂的是该宫自己的原文，")
    add("   只剩 `zw.qisha.caibo` 还是换宫位（卷二财帛段没有七杀条）——要修它得有别的底本。")
    add("")
    add("## 5. 这张表不能回答什么")
    add("")
    add("- 它只说「有没有一条能落的原文」，不说「这条原文能不能支撑这个主题的判断」")
    add("  ——后者要看 `origin.verdict`（同向性）与 `grade`（档位），见 `docs/67`。")
    add("- 塔罗那几格的「有落点」是**牌义原文**，不是「这张牌对你这个问题的判断」；")
    add(f"  {tarot_pushed}/78 张的牌义本身还是本工具推演（`docs/70` §7 第 2 项）。")
    add("- 卦不分主题，七列同值（「不分主题」）是结构决定的，不是覆盖好。")

    payload = {f"{board}|{column}": summarize(cells, board, column)
               for board in BOARDS for column in COLUMNS}
    return lines, payload


def main() -> int:
    lines, payload = render()
    doc = os.path.join("docs", "71-覆盖矩阵.md")
    with io.open(doc, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")

    os.makedirs(os.path.join("_tools", "_scratch"), exist_ok=True)
    with io.open(os.path.join("_tools", "_scratch", "coverage_matrix.json"),
                 "w", encoding="utf-8", newline="") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1)

    print("WROTE", doc)
    for board in BOARDS:
        row = []
        for column in COLUMNS:
            tier, count = payload[f"{board}|{column}"][:2]
            row.append(f"{column}={tier}({count})")
        print(board, " ".join(row))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
