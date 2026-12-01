# 原典层（L0）的目录契约

这一层回答一个问题：**"这条知识凭什么这么说"能不能落到某书某卷某段，并且别人能重取？**
`docs/62 §1` 的三层来源体系里，只有这一层能产生 `paragraph` 定位与 `verified` 档。

## 1. 目录布局

```
engine/knowledge/data/canon/
  <slug>.json                 每书一份索引（见 §2）
  terms.json                  术语 ↔ 原典对照表（见 §3，P4-7 起）
  snapshots/<slug>/<卷>.txt    整卷原文快照，逐字照录（决策 2）
  snapshots/LICENSE-CANON.md   快照目录的单独许可声明（必读）
```

书名 ↔ `slug` 的映射**必须登记**在 `engine/knowledge/canon.py` 的 `SLUG_BY_BOOK`。
不登记就报错，不猜：`紫微斗數` 与 `紫微斗數全書` 疑似同祖本，
文件名要是能靠"看起来像"合并，判定就永远做不完。

## 2. 索引形状

```json
{
  "book": "紫微斗數全書",
  "slug": "ziwei-quanshu",
  "edition": "维基文库电子本，未与影印本对校",
  "collation": "電子本",
  "lineage": "紫微斗數全書系",
  "source_url": "https://zh.wikisource.org/wiki/紫微斗數全書",
  "retrieved_at": "2026-01-01T00:00:00Z",
  "entries": {
    "卷一·太極星": {
      "juan": "卷一",
      "url": "https://zh.wikisource.org/wiki/紫微斗數全書/卷一",
      "revision": 123456,
      "quote": "……（≤300 字的短引文）",
      "sha256": "……"
    }
  }
}
```

**`entries` 的键就是条目里 `Source.paragraph` 的取值**——键即定位。
条目里写了个索引里没有的键，`canon.verify_entry()` 会当场报"索引里没有条目键"。

`collation` 只取三值：`影印本` / `電子本` / `未校勘`（`schema.COLLATIONS`）。
`lineage` 是文本谱系，用于挡住"同祖本换书名凑 corroborated"。

## 3. 三条现成的校验（`engine/knowledge/canon.py`）

| 函数 | 管什么 |
|---|---|
| `verify_entry(book, key, quote)` | 键在索引里 + `sha256` 对得上 + 引文能在对应卷快照里 `in` 到；返回问题列表，空＝可核 |
| `find_in_snapshot(book, juan, needle)` | 在快照里按子串找并带上下文，抓引文时用来确认没跨句拼接 |
| `quote_sha256(quote)` | 引文摘要（口径：去掉全部空白后算，折行不算改字） |

## 4. 加一本新书的最小步骤

1. 在 `SLUG_BY_BOOK` 里登记书名 → slug；
2. 抓整卷正文存 `snapshots/<slug>/<卷>.txt`（逐字，不改标点），记下页面 URL 与 revision id；
3. 写 `<slug>.json`：`book`/`slug`/`edition`/`collation`/`lineage`/`source_url`/
   `retrieved_at` + `entries`（每条的 `quote` 从快照里**原文截取**，不许改写）；
4. 跑 `tests/test_canon.py` 与 `tests/test_knowledge_canon_link.py`——
   后者会把知识库里所有挂了该书的条目逐条回查。
5. 跑 `_tools/knowledge_metrics.py`，看 K1/K4 有没有动。

## 5. 不许做的事

- **不用 LLM 生成或补写引文**（`docs/62 §10-4`，整套方案的前提）；
- **不把无许可仓库的文本放进这里**（`liangxiangrun-bazi` 无 LICENSE、
  `ziwei-doushu` 上游 IP 存疑——只读对照，一个字都不进仓）；
- **不把整卷快照塞进给模型的 ruleset**：快照只用于离线复核；
- 条目里的引文仍 ≤300 字（`sources.canonical()` 会当场拦超长）。
