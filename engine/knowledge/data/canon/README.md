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

`<卷>` 是**"能从索引的 `juan` 字段推出来的那一段"的名字**，不一定是"卷"：
多数书按卷（`卷一`…`卷九`），《滴天髓》按篇（`衰旺論`、`從化論－真`……），
因为它在维基文库是按 42 篇分页的（`滴天髓/01`…`滴天髓/42`），没有卷。
抓取与索引生成见 `_tools/fetch_ditian_canon.py` 与 `_tools/build_ditian_index.py`。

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

## 3. 术语对照表形状（`terms.json`，P4-7 起）

```json
{
  "terms": {
    "七杀": {
      "book": "三命通會",
      "juan": "卷五",
      "quote": "……（≤300 字，逐字摘自该卷快照）",
      "url": "https://zh.wikisource.org/wiki/三命通會/卷五",
      "revision": 2706483,
      "sha256": "……",
      "note": "（可选）引文与术语名有距离时才写"
    }
  }
}
```

规则只有四条，但每条都能被测试当场抓：

1. **键必须是 `engine/reading/lexicon.GLOSSARY` 里的词条**，一字不差。
   挂一个表外词，K5 的分子会跑到分母外面——分数看起来涨了，对照表却没有多一条。
2. `book` 必须是 `SLUG_BY_BOOK` 里登记过的书名；`juan` 必须与 `snapshots/<slug>/<卷>.txt` 同名。
3. `quote` 必须能在**该卷快照**里 `in` 到（去空白口径），`sha256` 必须与 `quote_sha256(quote)` 一致。
   故意不给 `locator`/`key` 这类字段：术语的落点是"哪一卷的哪一句"，不是索引里某个条目键——
   索引键属于知识条目的定位体系，两套混用会让"这一句被谁引用"失去唯一答案。
4. `url` / `revision` **不由人手写**：`_tools/build_terms_index.py` 从同书同卷的索引条目里取，
   拿不到该卷的可信 revision 就中止。手写 revision 等于把"可重取"变成"看起来可重取"。

`note` 是这条对照表的**免责句**：只在引文与术语名有距离时出现（同物异写如「七煞／七杀」、
讲作用而非定义、逐字截取没句读）。有 note 的条目与缺席的条目都有测试点名钉住，
免得哪天被"清理注释"顺手删掉，术语表就变回"每一条都是原典定义"的乐观版本。

## 4. 三条现成的校验（`engine/knowledge/canon.py`）

| 函数 | 管什么 |
|---|---|
| `verify_entry(book, key, quote)` | 键在索引里 + `sha256` 对得上 + 引文能在对应卷快照里 `in` 到；返回问题列表，空＝可核 |
| `find_in_snapshot(book, juan, needle)` | 在快照里按子串找并带上下文，抓引文时用来确认没跨句拼接 |
| `quote_sha256(quote)` | 引文摘要（口径：去掉全部空白后算，折行不算改字） |

## 5. 加一本新书的最小步骤

1. 在 `SLUG_BY_BOOK` 里登记书名 → slug；
2. 抓整卷正文存 `snapshots/<slug>/<卷>.txt`（逐字，不改标点），记下页面 URL 与 revision id；
3. 写 `<slug>.json`：`book`/`slug`/`edition`/`collation`/`lineage`/`source_url`/
   `retrieved_at` + `entries`（每条的 `quote` 从快照里**原文截取**，不许改写）；
4. 跑 `tests/test_canon.py` 与 `tests/test_knowledge_canon_link.py`——
   后者会把知识库里所有挂了该书的条目逐条回查。
5. 跑 `_tools/knowledge_metrics.py`，看 K1/K4 有没有动。

## 6. 不许做的事

- **不用 LLM 生成或补写引文**（`docs/62 §10-4`，整套方案的前提）；
- **不把"许可未明或非公有领域"的库的文本放进这里**——只读对照，一个字都不进仓。
  当前名单与**实测**理由（P4-6 取数核过，见 `docs/64 §1`）：
  - `liangxiangrun-bazi`：`LICENSE.md` **存在**，但 GitHub API 报 `spdx_id = Other / NOASSERTION`
    （不是 MIT/Apache/GPL/BSD 任何标准串），文中另有"商业"字样；作者是近现代讲授者，
    整理的是讲稿而非公有领域原典。**旧写法「无 LICENSE」不准确，已按实测更正**——
    但这不改变结论：许可未明 → 不能作为来源入仓。
  - `ziwei-doushu`：上游 IP 存疑（同一本书可能换名再版），谱系无法判定。
  判据不是"有没有许可文件"，而是"许可是否足以支撑我们把文本收进仓库并对外发布"。
- **不把整卷快照塞进给模型的 ruleset**：快照只用于离线复核；
- 条目里的引文仍 ≤300 字（`sources.canonical()` 会当场拦超长）。
