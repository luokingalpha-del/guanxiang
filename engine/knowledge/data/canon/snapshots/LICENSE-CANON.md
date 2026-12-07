# 原典快照目录的许可声明（与本仓库其余部分**不同**，请先读这一页）

这个目录（`engine/knowledge/data/canon/snapshots/`）装的是**整卷古籍原文快照**，
按 `docs/62` 决策 2 逐字照录入仓。它**不适用**本仓库根目录的 `LICENSE`（AGPL-3.0）。

## 1. 两层权利，分清

| 层 | 对象 | 状态 |
|---|---|---|
| 文本本身 | 古籍原文（如《三命通會》《紫微斗數全書》《周易》《The Pictorial Key to the Tarot》） | **公有领域**（作者逝世远超保护期） |
| 数字化页面 | 上述文本在中文维基文库等站点的**录入成果**（标点、分段、异体字处理、校对） | 站点声明 **CC BY-SA 3.0** |

所以这里的文件不是"我们的代码"，而是"别人的数字化成果"；
它与本仓库其余部分按 **不同许可的汇编** 处理：AGPL-3.0 不覆盖本目录，
本目录也不因为放在这个仓库里而变成 AGPL-3.0。

### 1.1 Project Gutenberg 的英文电子本（`tetrabiblos/`）

`tetrabiblos/` 的四卷不是维基文库来的，所以**不适用上面那行 CC BY-SA**：

| 层 | 对象 | 状态 |
|---|---|---|
| 文本本身 | Ptolemy《Tetrabiblos》，J. M. Ashmand 1822 年英译 | **公有领域**（1822 年出版，作者与译者逝世均远超保护期） |
| 数字化电子本 | Project Gutenberg eBook #70850（Distributed Proofreaders / PGDP 校对） | PG 对其电子本不主张新的著作权；其条款约束的是 "Project Gutenberg" 商标与未加署名的再分发 |

本仓按**公有领域**使用这四卷，并保留出处：书名、电子本编号 #70850、取件地址
（`https://www.gutenberg.org/ebooks/70850`）都写在 `canon/tetrabiblos.json` 的元数据里。
**不要**把这一段改写成 CC BY-SA——那是中文维基文库那一类页面的许可，
套到这里既不准（PG 不是 CC 授权方），也会让"这一卷到底能不能商用"这个问题被答错。

取件时只保留 `*** START OF … ***` 与 `*** END OF … ***` 之间的正文，再按
`BOOK THE FIRST`…`BOOK THE FOURTH` 四个大标题切卷；PG 的书头、书尾、许可证全文
与目录页都不入仓（卷内保留原书的章标题与脚注，因为它们是正文的一部分）。
原文件是 UTF-8 with BOM + CRLF，落盘时去 BOM、换行统一为 LF（与 `ziwei-quanshu/`、
`waite-pictorial-key/` 一致），文字本身一个字符都没动。

实际取件走的是镜像
`https://www.mirrorservice.org/sites/gutenberg.org/7/0/8/5/70850/70850-0.txt`
（2026-12-03 取件当日 `www.gutenberg.org` 主站在 503 维护）；镜像给的就是 PG 那份
`70850-0.txt`，未做任何改写。重取时以索引里的 `source_url`（`ebooks/70850` 页面）为准，
主站恢复后从该页取 txt；主站不可用时再走上面的镜像路径。


## 2. 每个快照都要带的东西

- 书名、卷次（文件名即卷次）；
- 来源页面 URL 与 **revision id**（在对应索引 `<slug>.json` 的 `entries[*]` 里）；
- `retrieved_at`（**该版本自己的时间**，UTC）与 `fetched_at`（**我们取件的时刻**，UTC）。

  > 2026-12-01 起这两个字段分工。此前本行写的是「`retrieved_at`（抓取时刻）」，
  > 而 `docs/63 §2-3` 与实际写索引的两批人都按「版本时间戳」在用同一个字段——
  > 同一个名字在同一个目录里出现两种语义，是会被"顺手统一"成任意一种的那种坑。
  > 现在的口径：`retrieved_at` = 维基的 revid 时间戳 / 影印件取 Internet Archive 的
  > `publicdate`；`fetched_at` = 抓取器落盘那一下。**影印件没有 revid**，
  > 所以它的 `revision` 是「扫描批次 + 页码」而不是数字（`verify_canon_index.py` 分档校验）。

**一处例外**：`waite-pictorial-key/` 的五份快照是**塔罗**侧的，坐标不在 `canon/<slug>.json`
而在 `engine/tarot/data/waite-quotes.json`。原因是 PKT 在维基文库是「校对页」（Page 命名空间）
逐页录入的，主页面只是一个 `<pages>` 转引壳——它的 revision 在校对页被改时**不变**，
拿它当引文坐标等于没坐标。所以那一份快照的每一页各自有 revid，逐页登记在该文件的 `pages` 里，
快照自身也用 `<!--source-page: "页名" revid=N -->` 注释把页界与版本写在正文之外。

没有这三样的文本不许放进本目录：无出处的快照与编造无法区分。

**一处口径差异**：`tetrabiblos/` 的 `revision` 是整数 `70850`——那是 PG 的**电子本编号**，
不是页面 revid。PG 没有"某页的第几版"这种东西，而 `verify_canon_index.py` 对
`collation=電子本` 要求正整数 revision；把编号填进去，url 与 revision 两处出现同一个
70850，读者一眼能看出它指的不是维基 revid。它的 `retrieved_at` 是本次入库声明的日期
（不是 PG 的发布日）；真实抓取时刻另记在 `fetched_at`。

## 3. 署名与出处

文本数字化成果来自中文维基文库（<https://zh.wikisource.org/>），
按 CC BY-SA 3.0 使用：署名 + 相同方式共享 + 保留链接。
每个索引文件的 `source_url` 是该书的文库主页，`entries[*].url` 是该卷/段的页面。

塔罗侧（`waite-pictorial-key/`）的数字化成果来自**英文**维基文库
（<https://en.wikisource.org/>，源文件 `Index:The Pictorial Key to the Tarot.pdf`），
站点声明同样为 CC BY-SA；原著《The Pictorial Key to the Tarot》本身是公有领域。
引文逐字取自校对页的 wikitext，**斜体标记 `''…''` 一并保留**，不做任何排版归一。

英文占星侧（`tetrabiblos/`）的电子本来自 **Project Gutenberg #70850**（PGDP 校对），
不是维基文库、**也不是 CC BY-SA**（见 §1.1）；底本 Ashmand 1822 英译属公有领域，
本仓按公有领域使用并保留电子本编号与取件地址作为出处。

## 4. 本仓库对这些快照的承诺

1. **逐字照录，不改标点、不合并段落、不补字**（`engine/knowledge/canon.py` 的
   `verify_entry()` 会用 sha256 + 子串两头核对）；
2. 快照**不进给模型的 ruleset**：整卷只用于离线复核，条目里仍只放 ≤300 字的短引文
   （把整卷喂给模型等于把书当提示词，与"事实层只给字段"的架构冲突）；
3. 只收公有领域著作。**在版权保护期内的整理本、今人译注、讲义一律不收**
   （例如陆斌兆、王亭之的紫微著作属版权内作品）。

## 5. 未闭合的法律问题（不要在这里下结论）

`docs/62 §9-B` 第 4 条已写明：**"整卷快照入仓"是本方案唯一的法律灰区**，
因为它等于在发行别人数字化过的文本。本文件只是把既成事实与出处写清，
**不构成法律意见**；正式对外发行前建议由懂版权的人复核一次。

如果复核结论是"这样不行"，正确的回退是按 `docs/62 §6-1` 的备选做：
只保留 ≤300 字引文与 URL/revision，删掉整卷快照——那时 `verify_entry()` 的
"能在快照里 `in` 到"这条会退化成"只能联网重取"，这一点必须同时改测试，不许只删文件。
