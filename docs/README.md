# 观象 · 文档索引

本目录是项目文档的唯一入口：顶层保留 8 份现行文件 + 本索引，87 份历史编号文档归档在 [`archive/`](archive/)，展示素材在 [`assets/`](assets/)。现行口径以本索引第 1 节、[`docs/70`](70-整体方案与交接.md) 与代码为准。

## 1. 现行方案与进度台账

| 文件 | 用途 |
|---|---|
| [`docs/70-整体方案与交接.md`](70-整体方案与交接.md) | 新窗口从这里开始：三层分工、当前水位、多线规则、工程约定 |
| [`docs/65-P5排期-四板块权威底层.md`](65-P5排期-四板块权威底层.md) | P5 进度权威；文末已补 Stage 2A–5B 收口 |
| [`docs/66-影印本核对记录.md`](66-影印本核对记录.md) | 影印本抽校的唯一依据；10 条抽样已完成 2 条（#1 用户复核，#2 工具自校、用户未复核） |
| [`docs/67-同向性判定规程.md`](67-同向性判定规程.md) | 同向性四值判定与登记表 |
| [`docs/79-样本评分表.csv`](79-样本评分表.csv) · [`docs/79-样本评分说明.md`](79-样本评分说明.md) | 50 条样本人工评分表与评分方法 |
| [`docs/README.md`](README.md) | 本索引 |

## 2. 代码自动生成表（勿手改 / 勿移动）

| 文件 | 生成器 | 硬耦合测试 |
|---|---|---|
| [`docs/57-技法口径总表.md`](57-技法口径总表.md) | `_tools/export_ruleset_docs.py` | `tests/test_ruleset_cards.py` |
| [`docs/71-覆盖矩阵.md`](71-覆盖矩阵.md) | `_tools/coverage_matrix.py` | `tests/test_coverage_matrix.py` |

这两份是代码生成的事实表，与 pytest 硬耦合：手改或移动会让测试红。改口径请改代码，再重跑生成器。

## 3. 展示素材

> 当前展示素材包含 1 张主视觉头图（JPG，1344×756）+ 1 张 6 格视觉墙（2× WebP，2400×1450）+ 9 张 2× 界面截图（WebP，合成演示数据，不含真实用户信息）。图片说明见 [项目 README](../README.md)。

- [`hero-banner.jpg`](assets/hero-banner.jpg)
- [`showcase-wall.webp`](assets/showcase-wall.webp)
- [`ui-home.webp`](assets/ui-home.webp)
- [`ui-reading.webp`](assets/ui-reading.webp)
- [`ui-report.webp`](assets/ui-report.webp)
- [`ui-ziwei.webp`](assets/ui-ziwei.webp)
- [`ui-tarot.webp`](assets/ui-tarot.webp)
- [`ui-gua.webp`](assets/ui-gua.webp)
- [`ui-transits.webp`](assets/ui-transits.webp)
- [`ui-capability.webp`](assets/ui-capability.webp)
- [`ui-knowledge.webp`](assets/ui-knowledge.webp)

## 4. 历史归档

[`archive/`](archive/) 保存 87 份历史编号文档（保留原文件名）。按编号区间概括：

- `01–19`：需求方案、技术选型、MVP 方案、紫微/星盘/塔罗早期设计、参考项目审查与知识库出处链起点。
- `20–49`：紫微杂曜/八字关系与神煞、盘面可视化、流年、真实 key 端到端、时区与夏令时、可追溯/反馈/合盘、输入与选县、深度版、实时四柱、返回分点、三盘一瞥、主题卡、校准与一致性、浏览器实测、紫微盘面重做。
- `50–64`：八卦板块 P0/P1/P3、前端起卦、入口两层改造、阅读体验、双轨方案、能力矩阵、口径清理、知识库与逐条依据；现行 `57` 留在顶层，不归档。
- `68–80`：排期、四链路对账、塔罗档位判据、输出质量、方向解析、四模块审查、样本评分；现行 `70/71/79` 留在顶层，不归档。
- `81–94`：界面改造、四入口、纸本/夜本、报告与文档页、首页二次打磨、切页与动效试点交付。

> 编号 `40`、`73`、`77` 本来就不存在；实际移入数量为 87 份。历史文档只作底账，现行口径以本索引第 1 节和代码为准。
