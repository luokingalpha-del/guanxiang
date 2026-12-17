# 第三方依赖与许可证清单

> 依赖闸门记录：新增依赖必须先在此登记「名字 + 许可证 + 理由」，经确认后方可安装。
> 许可证文本以**已安装包的实际元数据**（`*.dist-info/METADATA` 的 `License-Expression`）为准。

## 运行时依赖（确定性计算层 + 解读层）

| 依赖 | 版本 | 许可证 | 用途 | 备注 |
|---|---|---|---|---|
| `lunar_python` | 1.4.9 | MIT | 农历/节气/干支/十神/藏干/纳音/大运 | 纯 Python，无编译步骤 |
| `pyswisseph` | 2.10.3.2 | **AGPL-3.0** | 西方本命盘的星体位置与宫位 | **仅 `engine/astro/backend.py` 可 import**；无 cp312 wheel，故运行时固定 Python 3.11 |
| `fastapi` | 0.165.0 | MIT | HTTP/SSE 服务层（`api/`） | 依赖闸门已批准；仅 `api/` 可 import，引擎层不得依赖它 |
| `uvicorn` | 0.54.0 | BSD-3-Clause | ASGI 服务器 | `uvicorn[standard]` 附带 `uvloop`(MIT)/`httptools`(MIT)/`watchfiles`(MIT) |

> **`pyswisseph` 的版本约束是硬事实**：PyPI 上最新版仍是 2.10.3.2（2023-06-04），
> 全部制品只有 cp36–cp311，没有 cp312/cp313/abi3。因此本项目运行时固定为 **Python 3.11**，
> 生产镜像用 `python:3.11-slim`。详见 `docs/archive/05-西方本命盘.md` §1。
>
> 星历说明：未安装 `.se1` 星历文件时，swisseph 会静默退回内置 **Moshier** 解析星历。
> `ruleset.ephemeris` 与 `warnings` 会如实上报实际使用的是哪一种，不允许含糊。

> 解读层的 HTTP 调用**故意用标准库 `urllib`**，不引入 `requests`/`httpx`：
> 依赖越少，AGPL 传染面与供应链风险越小。见 `engine/llm/base.py`。
> 例外：`httpx` 仅作为 **测试依赖**（FastAPI `TestClient` 需要），不进运行时镜像。

## 前端依赖（`web/`，均 MIT）

| 依赖 | 版本 | 许可证 | 用途 |
|---|---|---|---|
| `next` | 15.5.29 | MIT | App Router 对话页 |
| `react` / `react-dom` | 19.1.1 | MIT | UI |
| `tailwindcss` | 3.4.17 | MIT | 样式（无运行时依赖） |
| `typescript` | 5.7.2 | Apache-2.0 | 类型检查 |

> `next` 原锁定 15.5.4，`npm install` 报出 **CVE-2025-66478**，已升至官方 `dist-tags.backport`（15.5.29）。
> **未核实**：本机 registry 为 npmmirror，`npm audit` 返回 `[NOT_IMPLEMENTED]`，无法比对安全公告。
> 闭环方式：换官方 registry 跑 `npm audit`，或查 nextjs.org 的 CVE 页面。

> **不引入 `react-iztro`（MIT）**：它会在浏览器里自己重算紫微盘，与"单一真源"冲突。
> 只借鉴其设计语言（4×4 宫格/中宫/四化配色），组件自绘，见 `docs/archive/10-技术方案-问答版.md` §11.1。

## 测试依赖

| 依赖 | 版本 | 许可证 | 用途 |
|---|---|---|---|
| `pytest` | 9.2.0 | MIT | 基准用例与回归测试 |
| `httpx` | 0.28.1 | BSD-3-Clause | FastAPI `TestClient` 的传输层（仅测试） |
| `pluggy` | 1.7.0 | MIT | pytest 传递依赖 |
| `iniconfig` | 2.3.1 | MIT | pytest 传递依赖 |
| `packaging` | 26.3 | Apache-2.0 OR BSD-2-Clause | pytest 传递依赖 |
| `pygments` | 2.21.0 | BSD-2-Clause | pytest 传递依赖 |
| `colorama` | 0.4.6 | BSD（发行包元数据未声明，以源码仓库为准） | pytest 传递依赖（Windows 终端着色） |

## 工具链（本地开发环境，不入版本库）

| 组件 | 版本 | 许可证 | 说明 |
|---|---|---|---|
| CPython embeddable | **3.11.9** | PSF-2.0 | 免安装运行时，置于 `_tools/python311/`，可整目录删除（3.12 目录已弃用，仅为 pyswisseph 无 cp312 wheel 而降到 3.11） |
| `pip` / `setuptools` / `wheel` | 26.3 / 84.2.1 / 0.48.0 | MIT | 包安装工具链 |

## 直接复用的上游代码

| 项目 | 许可证 | 复用形式 | 校验方式 |
|---|---|---|---|
| `daman-ovo-0404/tarot-skill` → `scripts/draw.py` | MIT | **逐字节原样复制**到 `engine/tarot/vendor/tarot_draw.py` | `tests/test_tarot.py::test_vendored_draw_py_is_byte_identical_to_upstream` 用 sha256 锁定（`b2fb21ab…a8ae38d`） |
| `daman-ovo-0404/tarot-skill` → `references/card-relations.md` | MIT | **仅方法论借鉴**：A3 元素相性（火风互助/水土互助/火水相克/风土僵化/火土需落地/水风情绪化）写入 `engine/tarot/analysis.py:ELEMENT_AFFINITY`，措辞与理由为本项目自写 | `tests/test_tarot_elements.py::TestElementAffinityTable` 锁六组覆盖与 code；来源与限度写入 `ruleset.element_affinity` |

> MIT 要求保留版权声明。上游 `SKILL.md` 与版权信息随代码保存于 `engine/tarot/vendor/UPSTREAM_SKILL.md`。

## 明确不采纳（评估过、有记录）

| 项目 | 许可证 | 为什么不采纳 |
|---|---|---|
| `look-fate/tarot-lab` | MIT（仓库自署） | 牌义 `TarotDB/cards.json` 每张的 `detail` 直链 `labyrinthos.co`，`description` 是该站文案的译文 —— 上传者的 MIT 无法覆盖这部分内容；README 自述"图片资源版权归原作者所有"，图像不可再分发；`spreads_db.json` 只有牌阵名 + 营销描述，**没有位置语义**，解决不了我们的缺口 |
| `Sylviali-Maker/lingxi-tarot` | **无许可证文件** | 默认保留所有权利，代码与模型产物均不可复制 |
| `circle-hotaru/tarot-master` | **无许可证文件** | 22 张大牌、`Math.random()` 无 seed、牌义全靠模型记忆，与本项目"计算与解读分离"相反；只借"洗牌中"两拍等待文案这一个交互细节 |
| `tarot-web` / `Tarocard` / `tarot-divination-app` | 未核实 | 小型 Web UI，与本项目架构无交集；本次因 GitHub API 限流未取源码，不做结论性评价 |

## 明令禁止引用（无许可证，2026-11-25 逐一核实）

下面这批是外部术数项目里**没有 LICENSE 文件**的（默认保留所有权利）。
它们常被中文清单/教程推荐，代码看起来也"能抄"，**但抄一行就是侵权**。
列在这里的唯一目的：防止将来有人（包括接手的模型）从这些仓库顺手搬走
干支表、神煞规则、牌义或提示词。

| 项目 | 星数 | 核实方式 |
|---|---|---|
| `china-testing/bazi` | ★1,614 | 常见清单的"八字排盘底层库"首选，**但无证**，不可嵌入 |
| `FANzR-arch/Numerologist_skills` | ★2,212 | 仅可借鉴方法论措辞，不得复制代码（见上一节） |
| `weizeW/mingli-skills` | ★104 | 无证 |
| `eamanc-lab/fortune-telling-skills` | ★28 | 无证 |
| `dglijin-oss/chinese-metaphysics-skills` | ★13 | 无证 |
| `0xfnzero/YiSphere` | ★17 | 无证 |
| `baifengxi/TarotOracle` | ★2 | 无证（Three.js 抽牌动画也不可用） |
| `OlegChe77/star-passport` | ★2 | 无证 |
| `jlankellii/star-mcp` | ★3 | 无证 |

可商用但**本项目不引入**的（许可证允许，只是不需要）：`hhszzzz/taibu`（根 AGPL-3.0-only，
`packages/core` 与 `packages/mcp*` 为 MIT）、`ChiShengChen/bazaar-of-fates`（MIT）、
`ChesterRa/mingpan`（Apache-2.0）、`jinchenma94/bazi-skill`（MIT）、
`katelouie/arcanite`（MIT）、`Ivapol2005/tarotAI`（Apache-2.0）。
复核命令：`python _tools/survey_licences.py`（逐个取 LICENSE 原文，不看 GitHub 的 SPDX 判断）。
完整审查见 `docs/archive/19-参考项目审查意见.md`。

## 随仓库分发的数据

| 数据 | 来源 | 许可证 | 落盘位置 | 说明 |
|---|---|---|---|---|
| 城市坐标（5285 条，含县级驻地；中国大陆 + 港澳台） | [GeoNames](https://www.geonames.org/) `cities1000` | **CC BY 4.0** | `engine/data/cities.json` | 由 `scripts/gen_cities.py` 生成；每条保留 `geonameid`，可在 `geonames.org/<id>` 逐条核对；文件名与来源见 JSON 的 `source` 字段 |
| 省级行政区名（admin1 码 → 中文省名） | [GeoNames](https://www.geonames.org/) `admin1CodesASCII.txt` | **CC BY 4.0** | 生成期读取，落盘为每条城市的 `province` 字段 | 中文省名由 `scripts/gen_cities.py:PROVINCE_CN` 映射（34 个省级行政区，逐条校验，缺一个就生成失败） |
| 省市区三级行政区划 + 中心点坐标（34 省 / 392 市 / 3209 区县） | [AreaCity-JsSpider-StatsGov](https://github.com/xiangyuecn/AreaCity-JsSpider-StatsGov) `ok_geo.csv` | **MIT** | `engine/data/regions.json` | 由 `scripts/gen_regions.py` 生成；保留 `id`（行政区划代码）可回溯；GeoNames 对中国县级政区覆盖不完整（新化县、寿光市等缺失），这是补那一层的数据源 |
| 星曜亮度表（20 颗星 × 12 宫，七档） | `iztro` 2.6.5 `lib/data/stars.js` | MIT | `engine/ziwei/constants.py:BRIGHTNESS` | 由 `_tools/gen_brightness_table.mjs` 从 iztro 数据文件抽取（见下方"仅测试期使用"）；**这是 MIT 数据的再分发，须保留来源说明** |

> **亮度表是 iztro 数据的再分发**：`Brightness` 表逐格来自 iztro 2.6.5（MIT）。
> 保留 MIT 署名要求：数据来源与抽取脚本已写进 `constants.py` 的注释与本文档。
> **口径不等于正确**：`ruleset.brightness_source` 只声明"与 iztro 一致"，不声明"唯一正确"；
> 八颗辅星（左辅/右弼/天魁/天钺/禄存/天马/地空/地劫）与擎羊/陀罗的部分宫位无数据，本盘**不评**，
> 不补、不猜。

> **为什么有两份地理数据**：`cities.json`（GeoNames）负责别名检索（拼音/罗马字/旧名），
> `regions.json`（AreaCity）负责官方三级名称与坐标。二者答的不是同一个问题，
> 合并会两头失真（见 `docs/archive/38-选到县.md` §2）。

> **CC BY 4.0 要求署名**：任何对外发布（报告页、文档、宣传）如需展示城市数据来源，须写明「城市坐标数据来自 GeoNames（CC BY 4.0）」。
> 只收录 `country_code ∈ {CN, HK, MO, TW}` 的居民点，**全是 UTC+8 且无夏令时**，因此时区偏移可以钉死为 +480。
> 一旦要收录海外城市，必须改用 IANA 时区 + 按出生日期判定夏令时，不能沿用固定偏移（见 `scripts/gen_cities.py` 的 `TZ_OFFSETS` 注释）。
> **已知缺口**：GeoNames 对少数县级市没有中文别名（如寿光、常熟），这些地方只能用拼音/罗马字检索；
> 生成时丢弃了 7 条 `admin1` 为空的记录（公园、堂区等），数量记在 JSON 的 `source.dropped_without_admin1`。
> 界面不猜：查不到就明确说查不到，不拿邻近城市顶上（坐标差几十公里，时柱可能整柱不同）。

## 仅借鉴方法论、**未复用代码**

| 项目 | 许可证 | 说明 |
|---|---|---|
| `FANzR-arch/Numerologist_skills` | **无许可证文件**（默认保留所有权利） | 仅借鉴「先追问后输出 / 口径声明 / self_check / 免责声明」等方法论，**未复制任何代码** |
| `iztro`（SylarLong/iztro）→ 38 杂曜与长生/博士十二神的**安星口径** | MIT | 读其 `lib/star/{adjectiveStar,decorativeStar,location}.js` 确认口径，**Python 实现全部自写**（`engine/ziwei/extras.py`，口诀以注释形式写在源码里）。未复制代码、未复制注释文本；用 BaziQA 的 116 例真实盘 + 自建 195 例金样本逐宫核对（1392/1392、2340/2340）。若这段实现被判定为衍生作品，MIT 条款要求署名——来源已在此登记 |

## 仅测试期使用（不进运行时、不分发）
| 项目 | 版本 | 许可证 | 用途 | 说明 |
|---|---|---|---|---|
| `iztro`（SylarLong/iztro） | 2.6.5 | MIT | 紫微斗数 **金样本生成器**（Node 侧） | 用作对齐校验的 oracle；Python 运行时只依赖其产出的 JSON fixture，不依赖该包本身 |

> 金样本与定位表已固化为 `tests/fixtures/*.json`；生成脚本在 `_tools/iztro-oracle/`（**2026-07-20 起已入版本库**——
> 之前整目录被 `.gitignore` 忽略，导致"可复现对齐"实际无法复现，见 `docs/archive/14-iztro对照与借鉴.md` §5）。
> 若未来要重新生成，需 `npm i iztro@2.6.5`，且仅在测试环境运行。
> 亮度表的抽取脚本 `_tools/gen_brightness_table.mjs` 亦已入版本库。

## 视觉素材（随前端分发）

| 文件 | 来源 | 许可 | 用法 |
|---|---|---|---|
| `web/public/patterns/grammar-ornament.jpg` | Owen Jones《The Grammar of Ornament》（1856），图版 XXV（Pompeian No.3）；Wikimedia Commons 扫描件 `The grammar of ornament (1868) (14773766672).jpg` | **公有领域**（PD-old，作者 1874 年去世；扫描件为 PD scan） | 裁取边框纹样、缩到 600×775、quality 72；作塔罗牌背底纹（opacity 0.20），不单独展示 |

> 只取 PD-old 版画，不取现代“免费素材”；使用处不改变原图内容，仅裁剪与降采样。

## 本仓库自身许可证

**AGPL-3.0**（见 `LICENSE`）。该选择由项目负责人裁定，用于换取使用 Swiss Ephemeris（AGPL-3.0）实现西方占星的能力；代价与隔离方案见 `docs/archive/02-技术选型与评审.md` §3。

## 待办（上线前必须闭环）

- [ ] CI 中接入 `pip-licenses` 或 `syft`，把许可证清单变成**自动校验**而不是人工维护的表。
- [ ] `colorama` 的许可证需按其源码仓库补全 SPDX 标识。
- [x] 引入 `pyswisseph`（AGPL-3.0）已在运行时依赖表登记，代码隔离由 `test_only_backend_imports_swisseph` 强制。
- [ ] 确认 `LICENSE` 与「源码获取入口」（AGPL §13 要求提供 Corresponding Source 的获取方式）在部署文档中写清。
