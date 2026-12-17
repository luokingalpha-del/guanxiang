<p align="center">
  <img src="docs/assets/hero-banner.jpg" alt="观象 GuanXiang Hero Banner" width="100%" />
</p>

<h1 align="center">观象 · GuanXiang</h1>

<p align="center">
  盘算清楚，再谈选择。<br />
  <sub>—— 计算与解读分离、原典与推读分账的多体系确定性排盘与透明解读系统</sub>
</p>

<p align="center">
  <img alt="Python 3.11" src="https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white" />
  <img alt="Next.js 15.5" src="https://img.shields.io/badge/Next.js-15.5-000000?logo=nextdotjs&logoColor=white" />
  <img alt="React 19" src="https://img.shields.io/badge/React-19.1-61DAFB?logo=react&logoColor=black" />
  <img alt="Pytest 4096 passed" src="https://img.shields.io/badge/Pytest-4096%20passed-0A9EDC?logo=pytest&logoColor=white" />
  <img alt="ESLint 9 0 errors" src="https://img.shields.io/badge/ESLint%209-0%20errors-4B32C3?logo=eslint&logoColor=white" />
  <img alt="AGPL-3.0" src="https://img.shields.io/badge/License-AGPL--3.0-blue" />
</p>

<p align="center">
  <a href="#principles">核心理念</a> ·
  <a href="#screens">界面一览</a> ·
  <a href="#capabilities">功能与边界</a> ·
  <a href="#knowledge">原典与审定</a> ·
  <a href="#architecture">架构</a> ·
  <a href="#quickstart">快速开始</a> ·
  <a href="#examples">引擎示例</a> ·
  <a href="#quality">验证与许可</a>
</p>

---

<a id="principles"></a>
## 一、核心理念与两条硬红线

观象不是一个“让模型自由发挥的算命聊天框”。它把命理拆成三层：

| 层 | 负责什么 | 不负责什么 |
|---|---|---|
| **确定性引擎** | 历法换算、四柱、紫微十二宫/四化/流年、星盘、卦象、塔罗抽牌、规则命中 | 不做心理揣测，不下命运判决 |
| **原典与知识层** | 条目、卷次段落、逐字引文、失效条件、同向性判定 | 不替流派裁决，不把“通行说法”装成原典 |
| **LLM 表达层** | 选材、组织、把术语翻成生活语言 | 不重新排盘，不发明原文，不新造断语 |

### 红线一：计算与解读分离

盘面数字由程序算、由程序校验，模型只能消费结构化结果。提示词、卡片、报告与导出都走同一份引擎事实；模型写错锚点会被服务端拦下。`bazi`、`ziwei`、`astro`、`tarot`、`gua` 各自有独立的确定性引擎和 `ruleset`。

### 红线二：原典与推读分账——Fail-Closed 服务端门禁

一句判断要么有出处，要么老实说没出处。全库 **151 条**三体系规则中，`bazi` 44 + `ziwei` 89 = **133 条**由 `term_v1` 三态门禁覆盖（当前 7 条人工审定可授 `source`，其余 **126 条**走 `inference`）；星盘 `astro` 18 条在含 `astro` 的请求下按 `oneshot.py:238-239` 走 `legacy` 合同，`publication.py:65-66` 直接透传 `status=legacy`，不走 `term_v1` 的 `source`/`inference`/`unpublished` 投影（三体系规则总计仍为 151 条）。`term_v1` 内，服务端 `project_card` **先核盘面锚点**：没有有效锚点，或锚点与盘面矛盾（`value_mismatch`），直接判 `unpublished`（Fail-closed，不发表，不进入正文 / 反馈 / 正常计数）。锚点通过后再核原典：`rule_id in delivered`、`依据` 行恰有单条 `原文「...」`，并由服务端 `_EvaluationQuery.qualify(rule_id, claim_text, sources, scope=scope, system=system)` 核对同会话同批次 `EvaluationScope`、7 条人工审定 `LIMITED_CLAIMS` 与 `REVIEWED` 固定版次 / 核定段；全部通过才授 `source`（「原典支持」）。任一条件不满足，则如实降级为 `inference`（「盘面推读 · 无原典支持」：剥离 `basis` / `judgments` / `source_claim`，保留正文与有效锚点），**不是** `unpublished`。

```mermaid
flowchart LR
    U["用户 / 浏览器"] --> W["web/ · Next.js 15 + React 19"]
    W --> A["api/ · FastAPI + SSE"]
    A --> O["engine/orchestrator · 计划 / 主题卡 / 发表门禁"]
    O --> E["engine/ · 确定性排盘与规则命中"]
    E --> J["盘面 JSON + 规则命中 + 原典证据"]
    J --> O
    O --> P["source / inference 发表投影"]
    P --> W
    O --> D[("SQLite · session / report")]
    D --> R["/session/:id/report · Markdown 导出"]
```

```mermaid
flowchart TD
    C["主题卡候选"] --> T{"合同是否为 term_v1：mode=chart、charts 非空且 charts ⊆ {bazi, ziwei}（133 条）？"}
    T -->|"否"| L["legacy · 含 astro 的请求（18 条）/ 非 bazi+ziwei；直接透传 status=legacy，不走 term_v1 三态投影"]
    T -->|"是"| A{"盘面锚点是否有效：至少一个通过，且不存在与盘面矛盾的 value_mismatch？"}
    A -->|"否"| X["unpublished · Fail-closed / 不发表，不进入正文、反馈与正常计数"]
    A -->|"是"| M{"主命题 rule_id 是否在本次实际送达的判据集合内？"}
    M -->|"否"| I["inference · 盘面推读 / 无原典支持<br/>保留正文与有效锚点；剥离 basis / judgments / source_claim"]
    M -->|"是"| Q{"单条原文「...」 + _EvaluationQuery.qualify(rule_id, claim_text, sources, scope=scope, system=system) 核对同会话同批次 EvaluationScope / 7 条人工审定 LIMITED_CLAIMS / REVIEWED 固定版次，是否全通？"}
    Q -->|"否"| I
    Q -->|"是"| P["project_card + EvaluationScope · 服务端最终判定"]
    P --> S["source · 原典支持 / 限定主断"]
```

---

<a id="screens"></a>
## 二、产品界面一览（2× 真机截图）

<p align="center">
  <img src="docs/assets/ui-home.png" alt="观象首页：两层意图入口与观象罗盘" width="100%" />
</p>

<p align="center"><sub>首页 · 两层意图入口「看这个人 / 问这件事」+ 观象罗盘 + 宣纸/朱砂纸本美学</sub></p>

<p align="center">
  <img src="docs/assets/ui-reading.png" alt="合成演示展示图：bazi/ziwei/astro 三盘摘要与 term_v1 的 source/inference 双态主题卡" width="100%" />
</p>

<p align="center"><sub>解读页 · 合成演示展示图：隔离演示会话将 bazi / ziwei / astro 三盘摘要与 term_v1 的 source / inference 双态主题卡同屏呈现，以便一图看全</sub></p>

<p align="center">
  <img src="docs/assets/ui-report.png" alt="观象四段报告页：报告头、下载入口与能量总览" width="100%" />
</p>

<p align="center"><sub>报告页 · 结构化四段报告、能量总览、原典判据与 Markdown 一键下载</sub></p>

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/assets/ui-capability.png" alt="观象能力地图：50 格能力矩阵" width="100%" />
      <p align="center"><sub>能力地图 · 50 格透明账本（28 已实现 / 5 可算无可核来源 / 17 明确不做）</sub></p>
    </td>
    <td width="50%" valign="top">
      <img src="docs/assets/ui-knowledge.png" alt="观象知识库：151 条规则与出处状态" width="100%" />
      <p align="center"><sub>知识库 · 151 条规则与出处/依据档位；支持按体系与档位筛选</sub></p>
    </td>
  </tr>
</table>

> 五张截图均由 headless Chrome 以 `deviceScaleFactor: 2` 在临时隔离环境中拍摄；截图中的合成演示生辰为 `1988-02-03 12:00 男，北京市东城区`，不代表任何真实用户。
>
> `ui-reading.png` 是**合成演示展示图**：由隔离演示会话将 `bazi`/`ziwei`/`astro` 三盘摘要与 `term_v1` 的 `source`/`inference` 双态主题卡同屏呈现，以便一图看全；生产入口中「生辰起盘」默认 `bazi+ziwei` 走 `term_v1`，含 `astro` 的请求走 `legacy` 合同（见 §三、§四）。

---

<a id="capabilities"></a>
## 三、功能全景与能力边界

### 两层入口：先问“看什么”，再选集

| 意图层 | 入口 | 做什么 |
|---|---|---|
| **看这个人** | 生辰起盘 | 生产默认排 **八字 + 紫微**（`web/components/Entries.tsx:284`，`term_v1` 三态门禁覆盖 133 条：7 条 `source` / 126 条 `inference`）；公历/农历含闰月；1986–1991 中国历史夏令时；3209 个区县真太阳时坐标；L0–L3 出生时刻精度逐级显式降级。西方本命盘可由「星座观象 → 补出生时辰算本命盘」或 API 指定 `astro` 进入；含 `astro` 的请求（包括 `bazi+ziwei+astro` 三盘调用）走 `legacy` 合同 |
| **看这个人** | 星座观象 | 只要出生月日；36 条太阳星座事实；明确标注只有 1/12 精度，可一键“补出生时辰算本命盘” |
| **看这个人** | 合盘比对 | 两人盘交叉确定性计算（日主生克、地支关系、合盘相位、夫妻宫×命宫、喜用重叠）；**`score=null`，不打匹配度**；第三方生辰不落库 |
| **问这件事** | 塔罗开牌 | 78 张韦特塔罗、6 种牌阵；牌义按 PKT 1911 公版做三档溯源 |
| **问这件事** | 梅花起卦 | 时间卦 / 数字卦 / 摇卦三种起法；《周易》64 卦与爻辞；体用生克、互卦/变卦 |

**延伸能力**：

- **紫微宫干飞化图层**：`POST /api/chart?flying=1` 或 `options.flying_sihua=true`；默认关闭，关闭时 payload 逐字节不变；明确标注“飞星派图层 · 与生年四化是两套读法”。
- **西方行运位置层**：独立页面 `/transits`，只出慢行星、相位与位置事实，页面明说“不预测事件”。
- **一键追问**：`POST /api/followup`，预设 5 问 + 单行输入，独立提示词契约。
- **反馈校准回路**：建议三态（做到 / 一部分 / 没做）只影响下次默认先看哪个议题；主题卡反馈（符合我 / 不太像 / 想深入）回写下一次提示词。盘面与正文逐字节不变，凶信号不能被反馈软化。

### 能力矩阵：50 个技法格，8 个体系

> 数据源：`engine/capability.py`。状态不是营销词：`implemented` 必须有口径出处 + oracle/真值 + 回归测试；`computable` 必须有规则但明确缺外部真值；`out_of_scope` 必须写清“为什么不做”，不接受“暂不支持/TODO”式空话。

| 体系 | 已实现 | 可算 · 无可核来源 | 明确不做 | 已下线 | 合计 |
|---|---:|---:|---:|---:|---:|
| 八字 · 子平法 | 7 | 3 | 5 | 0 | 15 |
| 紫微斗数 · 三合派 | 9 | 0 | 1 | 0 | 10 |
| 西方本命盘 · 回归黄道 Placidus | 4 | 1 | 6 | 0 | 11 |
| 塔罗 · 韦特体系 | 3 | 0 | 1 | 0 | 4 |
| 梅花易数 | 3 | 0 | 2 | 0 | 5 |
| 合盘 | 1 | 0 | 2 | 0 | 3 |
| 知识条目 | 0 | 1 | 0 | 0 | 1 |
| 跨体系融合 | 1 | 0 | 0 | 0 | 1 |
| **合计** | **28** | **5** | **17** | **0** | **50** |

边界例子：

- 八字「日主强弱 / 喜用神 / 格局」是**可算·无可核来源**：有明确算法和盘面，但命理没有外部真值，不能包装成“原典定论”。
- 八字「暗合 / 合化成立与否 / 流月流日 / 神煞吉凶判词」、紫微「中州派独有杂曜」、星盘「阿拉伯点 / 推运 / 三王星尊贵」等**明确不做**；页面必须写明理由，而不是默认为“暂未开放”。
- **知识条目**（`knowledge.rules`）在 50 格矩阵中占 1 格并标为**可算·无可核来源（computable）**，覆盖 151 条三体系规则并按数据现算核对水位；**跨体系融合**只做同一议题在不同体系下是否同向的对照，不出加总评分。

---

<a id="knowledge"></a>
## 四、原典证据链与当前审定水位（诚实透明）

### 全库构成

| 层 | 数量 | 说明 |
|---|---:|---|
| 三体系规则（全库） | **151** | 紫微 89 / 八字 44 / 星盘 18 |
| `term_v1` 门禁范围 | **133** | 八字 44 + 紫微 89；7 条人工审定 `source` / 126 条 `inference` |
| `legacy` 合同（星盘 astro） | **18** | 含 `astro` 的请求按 `oneshot.py:238-239` 走 `legacy`，`publication.py:65-66` 透传 `status=legacy`，不走 `term_v1` 三态投影 |
| 太阳星座 | **36** | 12 星座 × 3 主题；全部「通行说法（无底本）」，不冒充原典 |
| 周易 | **64 卦** | 卦辞、爻辞全；独立 `gua` 契约，不走三体系 source 门禁 |
| 韦特塔罗 | **78 张** | 6 牌阵；按 PKT 1911 公版做三档溯源（直引 / 部分支持 / 推演） |

### 当前 7 条人工审定、可授 `source` 的限定主断

> 来源真源：`engine/knowledge/limited_claims.py`。全部 7 条都是“限定主断”与固定版次；`source` 只覆盖被审定的这一小句，不代表整条规则、整本书或整个体系都已完成影印本核对。

| rule_id | 体系 | 限定主断 | 典籍 · 段落 | 版次 |
|---|---|---|---|---|
| `bz.ditian.shuaiwang` | 八字 | 旺中有衰者存，不可損也 | 《滴天髓》 · 衰旺論·旺則宜洩宜傷 | 维基文库电子本（未与影印本对校） |
| `bz.tiande` | 八字 | 能回凶作善 | 《三命通會》 · 卷三·论天月德（天德） | 维基文库电子本（未与影印本对校） |
| `zw.tianfu.caibo` | 紫微 | 天府富足 | 《紫微斗數全書》 · 卷二·五财帛·天府 | 维基文库电子本（未与影印本对校） |
| `zw.tianji.caibo` | 紫微 | 天机劳心费力生财 | 《紫微斗數全書》 · 卷二·五财帛·天机 | 维基文库电子本（未与影印本对校） |
| `zw.tianxiang.guanlu` | 紫微 | 官祿得之則顯榮 | 《紫微斗數全書》 · 卷一·問天相星所主若何？ | 维基文库电子本（未与影印本对校） |
| `zw.lianzhen.guanlu` | 紫微 | 在官祿有威權 | 《紫微斗數全書》 · 卷一·問廉貞所主若何？ | 维基文库电子本（未与影印本对校） |
| `zw.wuqu.caibo` | 紫微 | 武曲丰足 | 《紫微斗數全書》 · 卷二·五财帛·武曲 | 维基文库电子本（未与影印本对校） |

**`term_v1` 范围内其余 126 条只走 `inference`（盘面推读 / 无原典支持）；星盘 `astro` 18 条不走 `term_v1`，含 `astro` 的请求按 `legacy` 合同透传。** 注意：151 条中有 145 条已挂卷次/段落定位，但“有落点”不等于“能授 source”；`source` 还需要人工同向性审定、固定版次与限定主断匹配，由服务端门禁 fail-closed 判定。

**底本与抽校**：当前底本以维基文库电子本为主，尚未与影印本通校。影印本抽校按 10 条抽样推进，目前完成 2 条：其中仅 #1 天刑由用户逐字复核并作为反证入仓；#2 天府为工具自校、用户未复核，未升为影印本来源；余 8 条待做（见 [`docs/66-影印本核对记录.md`](docs/66-影印本核对记录.md)）。星盘 18 条全部挂 Ptolemy《Tetrabiblos》（Ashmand 1822 英译）抽样，仍全部是「原典部分支持 / 弱支持」；Lilly 1647/1659 目前没有可用的全文公版底本，不伪造全文。

---

<a id="architecture"></a>
## 五、系统架构与目录结构

```text
.
├─ api/                 FastAPI 路由：SSE 解读、报告、排盘、合盘、反馈、追问、行运、能力/知识库
├─ engine/
│  ├─ common/           历法、干支、真太阳时、IANA 时区、错误契约
│  ├─ bazi/             八字确定性盘（四柱 / 十神 / 格局候选 / 用神 / 大运 / 流年）
│  ├─ ziwei/            紫微本命 / 流年 / 宫干飞化图层
│  ├─ astro/            西方本命盘（pyswisseph + Placidus）与行运位置层
│  ├─ tarot/            韦特塔罗 78 张 + 6 牌阵 + PKT 引文
│  ├─ gua/              梅花易数（时间 / 数字 / 摇卦）与《周易》64 卦
│  ├─ zodiac/           36 条太阳星座事实（无底本，通行说法）
│  ├─ knowledge/        151 条规则、证据、同向性、scoped 匹配、人工审定
│  ├─ orchestrator/     SSE 事件、计划、主题卡、统一发表门禁
│  ├─ reading/          提示词、锚点、事实校验、同向性、校正
│  ├─ llm/              DeepSeek 流式 provider（标准库）
│  └─ fusion/           合盘/融合、口径冲突与可核对差异
├─ web/                 Next.js 15 + React 19 + Tailwind；ESLint 9 flat config
├─ scripts/             dev-api.ps1 / dev-web.ps1
├─ tests/               4096 passed / 0 failed / 7 skipped
├─ docs/                现行台账 + assets/ + archive/（87 份历史）
├─ docker/              Docker 文件（本地未实测构建）
├─ docker-compose.yml   本地 compose（未实测构建）
├─ requirements.txt
├─ _tools/              本地运行时与探针（部分不入版本控制）
├─ LICENSE              AGPL-3.0
└─ THIRD_PARTY.md
```

关键模块：`engine` 只做确定性计算；`engine/knowledge` 是规则、证据与同向性的唯一真源；`engine/orchestrator` 负责把盘面、判据、主题卡与服务端发表门禁串起来；`api` 只做契约与传输；`web` 只做呈现与交互。前端不复制业务口径，必要的能力矩阵、知识库与报告内容都由 API 下发。

---

<a id="quickstart"></a>
## 六、快速开始（本地双命令启动）

环境：**Python 3.11**（`pyswisseph` 没有 cp312 wheel）与 Node.js 20.x（≥20.19.0）、22.x（≥22.13.0），或 24 及以上（对齐 web/package-lock.json 约束；本机实测 24.16.0）。本仓库的 Python 依赖见 [`requirements.txt`](requirements.txt)，Web 依赖见 `web/package.json`。

### 干净 `git clone` 启动（仓库不包含 `_tools/python311/`）

仓库不包含被 `.gitignore` 忽略的 `_tools/python311/`。干净克隆后先建 Python 3.11 虚拟环境：

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

然后**分别开两个终端**启动前台服务：

```powershell
# 终端 1：API → http://127.0.0.1:8000（OpenAPI: /docs）
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload

# 终端 2：Web → http://127.0.0.1:3000
cd web
npm install
npm run dev
```

也可用 `.\scripts\dev-web.ps1` 代替终端 2（按需安装依赖并启动）。若本机按 [`THIRD_PARTY.md`](THIRD_PARTY.md) 在 `_tools\python311\python.exe` 放置了免安装 Python 3.11，可直接运行 `.\scripts\dev-api.ps1` 代替终端 1；**缺少 `_tools\python311` 时该脚本会报错退出**。`dev-api.ps1` 会把本地 SQLite 放到 `_tools/m1.db`；`dev-web.ps1` 在缺少 `node_modules` 时自动安装，并把 API 基址默认设为 `http://127.0.0.1:8000`。打开 <http://127.0.0.1:3000>。

### 零密钥回放 vs 真模型

- **不设 `DEEPSEEK_API_KEY`**：后端自动使用 `ReplayWriter`，`/api/health` 显示 `"writer":"replay"`；前端会明确标注这是回放结果。可离线看完整 UI 流程。
- **设置 `DEEPSEEK_API_KEY`**：自动切到 `LLMWriter(DeepSeekProvider())`，走 token 级流式、段级校验与失败段重写。

官方端点示例（密钥只从你自己的环境读取，不写进仓库、不打印）：

```powershell
$env:DEEPSEEK_API_KEY = [Environment]::GetEnvironmentVariable("DEEPSEEK_API_KEY", "User")
$env:DEEPSEEK_BASE_URL = "https://api.deepseek.com"
$env:DEEPSEEK_MODEL = "deepseek-chat"

.\.venv\Scripts\python.exe _tools\check_llm.py
```

`check_llm.py` 会先检查通道/模型/密钥/流式；它只报告“密钥已设置及长度”，不会输出密钥。`scripts/dev-api.ps1` 在未设置 `DEEPSEEK_BASE_URL` 时默认走 aiping 代理（`https://aiping.cn/api/v1` / `DeepSeek-V4.1-Flash-1017`）；要用官方端点，按上面的环境变量覆盖即可。**密钥绝不落盘、绝不写进 README。** 若使用本地免安装 `_tools\python311\python.exe`，可将上述解释器路径替换为它。

### Docker（本地未实测）

```bash
docker compose up --build
```

[`docker-compose.yml`](docker-compose.yml) 已做静态审读；本项目开发机没有 Docker，**没有实际构建/运行过**，请勿把它当作已验证路径。

---

<a id="examples"></a>
## 七、Python 引擎调用示例

以下示例在仓库根目录运行，全部只调用确定性引擎，不需要密钥、不联网。

<details>
<summary>八字排盘 · build_bazi_chart</summary>

```python
from engine.bazi.engine import build_bazi_chart

chart = build_bazi_chart({
    "calendar_type": "solar",
    "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
    "gender": "male",
    "time_precision": "L0",
    "options": {"late_zi_rule": "same_day", "true_solar_time": False},
    "query_year": 2026,
})
print(chart["pillars"]["day"]["ganzhi"])   # 日柱
print(chart["ruleset"]["engine_version"])  # 口径版本
```

</details>

<details>
<summary>紫微本命 + 流年 · build_ziwei_chart / build_ziwei_liunian</summary>

```python
from datetime import date
from engine.ziwei.engine import build_ziwei_chart
from engine.ziwei.liunian import build_ziwei_liunian

ziwei = build_ziwei_chart({
    "calendar_type": "solar",
    "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
    "gender": "male",
    "time_precision": "L0",
})
liunian = build_ziwei_liunian(ziwei, date(2026, 6, 1))

print(ziwei["core"]["soul_branch"], ziwei["core"]["five_elements"])
print(liunian["target"]["year_ganzhi"], liunian["tai_sui"]["branch"])
```

</details>

<details>
<summary>西方本命盘 · build_astro_chart</summary>

```python
from engine.astro.engine import build_astro_chart

astro = build_astro_chart({
    "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
    "gender": "male",
    "time_precision": "L0",
    "birthplace": {"name": "北京", "latitude": 39.9, "longitude": 116.4,
                   "tz_offset_minutes": 480},
})

print(astro["angles"]["上升"])
print(astro["planets"][0]["name"], astro["planets"][0]["sign"])
```

</details>

<details>
<summary>梅花起卦 · GuaRequest / build</summary>

```python
from engine.gua.record import GuaRequest, build

gua = build(GuaRequest(method="时间卦", when="2026-11-30 15:22", place="北京"))
out = gua.to_dict()

print(out["declaration"]["method"], out["cast"]["primary"]["full"])
print(out["cast"]["moving_labels"])
```

</details>

<details>
<summary>塔罗开牌 · build_tarot_draw</summary>

```python
from engine.tarot.engine import build_tarot_draw

tarot = build_tarot_draw({
    "spread": "three",
    "question": "要不要换工作",
    "seed": 20261123,
    "time_factor": "night",
})

print(tarot["draw"]["cards"])
print(tarot["analysis"]["major_verdict"])
```

</details>

---

<a id="quality"></a>
## 八、质量验证基线、安全边界、文档索引与许可证

### 可复现验证命令

```powershell
$env:PYTHONIOENCODING='utf-8'; $env:DB_PATH=':memory:'
.\.venv\Scripts\python.exe -B -m pytest -o 'addopts=' -p no:cacheprovider -q -rs

cd web
npm run lint
npx tsc --noEmit
npm run build
```

> 若本机按 `THIRD_PARTY.md` 放置了免安装运行时 `_tools\python311\python.exe`，可替换上述解释器路径。

当前实测基线（`ac1d7ff`，已同步 `origin/main`；Stages 0–5B 已通过 Codex 独立验收并推送）：

- **Python**：`4096 passed / 0 failed / 7 skipped`。7 skipped 是既有专项分流（6 项立春窗口 + 1 项紫微魁钺常量表）。
- **Web**：纯 MIT 原生 ESLint 9 flat config，`npm run lint` 为 **0 errors**；`tsc=0`；`npm run build`：Next.js 生产构建静态生成 7/7，`/session/[id]/report` 为动态路由。
- **已知 warning**：[`web/components/ReadingView.tsx:288`](web/components/ReadingView.tsx#L288) 的 `react-hooks/exhaustive-deps` 有 1 条 warning，**有意保留**：`run` 必须稳定，effect 依赖 `[run, input]`；若把 `charts.length` / `input.mode` 放进依赖，流式图表到达时 effect 会反复 abort/重启 SSE。
- **Stage 2B**：真实外部 DeepSeek LLM E2E 已在外部密钥环境通过；本仓库的公共测试不依赖密钥，也不会重放该调用。

### 安全边界

**不做**医疗诊断、法律意见、投资买卖建议与重大人生决定。自伤表达出现时暂停占卜并给出中国大陆心理援助热线 **400-161-9995**；其他入口也保留同一条安全红线。命理内容只提供观察角度，不替代现实证据与专业判断。

### 文档索引

- [docs/README.md](docs/README.md) —— 文档总索引（现行 / 生成表 / 展示素材 / 历史归档）
- [docs/70-整体方案与交接.md](docs/70-整体方案与交接.md) —— 新窗口从这里开始
- [docs/65-P5排期-四板块权威底层.md](docs/65-P5排期-四板块权威底层.md) —— 进度权威与 Stage 2A–5B 收口
- [docs/66-影印本核对记录.md](docs/66-影印本核对记录.md) —— 影印本抽校
- [docs/67-同向性判定规程.md](docs/67-同向性判定规程.md) —— 同向性四值判定
- [docs/79-样本评分说明.md](docs/79-样本评分说明.md) / [CSV](docs/79-样本评分表.csv) —— 50 条样本人工评分
- [docs/71-覆盖矩阵.md](docs/71-覆盖矩阵.md) —— 板块 × 主题覆盖矩阵（生成表）
- [docs/57-技法口径总表.md](docs/57-技法口径总表.md) —— 技法口径总表（生成表）

### 许可证

本项目采用 **AGPL-3.0**，见 [`LICENSE`](LICENSE)。第三方依赖、复用代码与公有领域底本的许可说明见 [`THIRD_PARTY.md`](THIRD_PARTY.md)。
