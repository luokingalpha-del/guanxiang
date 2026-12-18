<p align="center">
  <a href="docs/assets/hero-banner.jpg"><img src="docs/assets/hero-banner.jpg" alt="观象 GuanXiang · 盘算清楚，再谈选择" width="100%" /></a>
</p>

<h1 align="center">🔭 观象 · GuanXiang</h1>

<p align="center">
  <strong>盘算清楚，再谈选择。—— 计算与解读分离、原典与推读分账的多体系排盘与透明解读系统</strong>
</p>

<p align="center">
  填生辰或提问题 → 程序确定性排盘 → 原典判据核对 → AI 译成生活语言 → 导出结构化报告
</p>

<p align="center">
  <img alt="Python 3.11" src="https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white" />
  <img alt="Next.js 15.5" src="https://img.shields.io/badge/Next.js-15.5-000000?logo=nextdotjs&logoColor=white" />
  <img alt="Pytest 4096 passed" src="https://img.shields.io/badge/Pytest-4096%20passed-0A9EDC?logo=pytest&logoColor=white" />
  <img alt="License AGPL-3.0" src="https://img.shields.io/badge/License-AGPL--3.0-blue" />
</p>

<p align="center">
  <a href="#demo">效果演示</a> ·
  <a href="#features">核心特性</a> ·
  <a href="#architecture">架构总览</a> ·
  <a href="#quickstart">快速开始</a> ·
  <a href="#structure">项目结构</a> ·
  <a href="#api">API 概览</a> ·
  <a href="#stack">技术栈</a> ·
  <a href="#docs">文档索引</a> ·
  <a href="#license">许可证</a>
</p>

---

<a id="intro"></a>
## ✨ 项目简介

观象把命理拆成“算”和“说”两层：排盘、历法、规则命中与证据核对全部由确定性引擎完成，AI 只负责把已经算清楚的结构讲成人话。在八字与紫微的发布流程中，一句判断要么有可核对的原文出处，要么明确标注「盘面推读 · 无原典支持」，缺有效盘面锚点的卡片直接不发表（含西方本命盘等其它入口沿用既有发布流程）——计算与解读分离，原典与推读分账。

技术上，它是 **FastAPI** 后端 + **Next.js 15 / React 19** 前端。主页按「看这个人 / 问这件事」两类意图提供四个起点：「看这个人」下是生辰起盘（默认八字 + 紫微）与星座观象（可用「补出生时辰算本命盘」进入西方本命盘），并内置合盘比对；「问这件事」下是塔罗开牌与梅花起卦。独立导航还提供行运位置层（`/transits`）、能力地图（`/capability`）与知识库（`/knowledge`）。

<a id="ui"></a>
## 🖥️ 系统界面

宣纸为底、朱砂为线：首页把「看这个人 / 问这件事」两层意图、四个起点与观象罗盘放在第一屏。

<p align="center">
  <a href="docs/assets/ui-home.webp"><img src="docs/assets/ui-home.webp" width="100%" alt="观象首页：两层意图入口「看这个人 / 问这件事」、四个起点与观象罗盘" /></a>
</p>
<p align="center"><sub>首页 · 宣纸/朱砂纸本美学、两层意图入口「看这个人 / 问这件事」与观象罗盘</sub></p>

---

<a id="demo"></a>
## 📎 效果演示

以下截图为 2× 像素密度（主界面以 1440 宽视口拍摄；视觉墙为 1200×725 视口、2400×1450 输出）：点击图片可打开原图；图注说明每张图实际演示了什么。

<p align="center">
  <a href="docs/assets/showcase-wall.webp"><img src="docs/assets/showcase-wall.webp" width="100%" alt="观象六大核心界面视觉墙：两层入口 · 观象罗盘；三盘合参 · 原典与推读双态；紫微十二宫 · 四化与三方四正；韦特塔罗 · 夜本牌阵与原文溯源；梅花易数 · 六爻点朱与周易原文；西方行运 · 慢行星位置与相位层" /></a>
</p>
<p align="center"><sub><strong>六大核心界面视觉墙（6 格）</strong>：两层入口 · 观象罗盘 → 三盘合参 · 原典与推读双态 → 紫微十二宫 · 四化与三方四正 → 韦特塔罗 · 夜本牌阵与原文溯源 → 梅花易数 · 六爻点朱与周易原文 → 西方行运 · 慢行星位置与相位层。<br />全部截图由隔离演示环境以合成生辰 <code>1988-02-03 12:00 男，北京市东城区</code> 与合成问题拍摄，非默认单次请求原样，不含任何真实用户数据。</sub></p>

### 生辰起盘 · 三盘解读与四段报告

<p align="center">
  <a href="docs/assets/ui-reading.webp"><img src="docs/assets/ui-reading.webp" width="100%" alt="合成演示展示图：八字、紫微、西方本命盘三盘摘要与「原典支持」「盘面推读」双态主题卡同屏" /></a>
</p>
<p align="center"><sub><strong>合成演示展示图</strong>：隔离演示会话将八字 / 紫微 / 西方本命盘三盘摘要与「原典支持」「盘面推读」双态主题卡同屏呈现；生产主页「生辰起盘」默认请求八字 + 紫微并走三态门禁，含西方本命盘的请求沿用旧发布流程。</sub></p>

<p align="center">
  <a href="docs/assets/ui-ziwei.webp"><img src="docs/assets/ui-ziwei.webp" width="49%" alt="紫微十二宫特写：命宫高亮、四化徽标、中宫罗盘纹与命宫细目" /></a>
  <a href="docs/assets/ui-report.webp"><img src="docs/assets/ui-report.webp" width="49%" alt="观象四段报告页：四段结构化报告、能量总览与 Markdown 下载" /></a>
</p>
<p align="center"><sub><strong>左 · 紫微十二宫特写</strong>：命宫高亮、四化徽标、中宫罗盘与命宫细目　｜　<strong>右 · 四段报告</strong>：四段结构化报告、能量总览与 Markdown 下载</sub></p>

### 问事双入口 · 塔罗夜本与梅花起卦

<p align="center">
  <a href="docs/assets/ui-tarot.webp"><img src="docs/assets/ui-tarot.webp" width="49%" alt="韦特塔罗夜本三张牌阵：过去恋人、现在星币七、未来节制；展开 韦特原文（1910）与溯源档位" /></a>
  <a href="docs/assets/ui-gua.webp"><img src="docs/assets/ui-gua.webp" width="49%" alt="梅花易数数字卦：六爻图、地地坤变水地比、体用生克与展开的《周易》原文" /></a>
</p>
<p align="center"><sub><strong>左 · 韦特塔罗</strong>：夜本三张牌阵 + 展开 韦特原文（1910）与溯源档位；隔离演示写手拍摄，固定 seed <code>20261217</code>。　｜　<strong>右 · 梅花易数</strong>：「地地坤 → 水地比」六爻点朱 + 展开《周易》原文与卦象主题卡；数字卦 <code>8/8/1</code> 隔离演示写手拍摄。</sub></p>

### 透明账本与行运位置层

<p align="center">
  <a href="docs/assets/ui-transits.webp"><img src="docs/assets/ui-transits.webp" width="100%" alt="西方行运位置层：页首不预测事件声明、五颗慢行星位置表与行运相位入相 / 出相表" /></a>
</p>
<p align="center"><sub>独立导航 <code>/transits</code>：页首 7 项边界清单 + 五颗慢行星位置与相位入相 / 出相表，明确<strong>只给位置与相位，不预测事件</strong>。</sub></p>

<p align="center">
  <a href="docs/assets/ui-capability.webp"><img src="docs/assets/ui-capability.webp" width="49%" alt="观象能力地图：50 格能力矩阵，28 已实现 / 5 可算无可核来源 / 17 明确不做" /></a>
  <a href="docs/assets/ui-knowledge.webp"><img src="docs/assets/ui-knowledge.webp" width="49%" alt="观象知识库：151 条三体系规则库与出处状态筛选" /></a>
</p>
<p align="center"><sub><strong>左 · 能力地图</strong>：50 格透明账本（28 已实现 / 5 可算·无可核来源 / 17 明确不做）　｜　<strong>右 · 知识库</strong>：151 条三体系规则库与出处状态筛选</sub></p>

---

<a id="features"></a>
## 🚀 核心特性

### 🧮 确定性排盘与历法校验

- **六套引擎，同一份盘面事实**：八字 · 子平法、紫微斗数 · 三合派（宫干飞化是可选图层，`?flying=1` 才出现）、西方本命盘 + 行运位置层、韦特塔罗 78 张 / 6 牌阵、梅花易数 + 《周易》64 卦、合盘比对（`score=null`，不打匹配度；第三方生辰不落库）。
- **历法与精度是盘面的一部分**：公历 / 农历（含闰月）、1986–1991 中国历史夏令时、3209 个区县真太阳时坐标；L0–L3 出生时刻精度逐级显式降级。
- **同输入同输出**：排盘、抽牌与起卦都由本地确定性引擎负责；AI 不参与数字与牌面。

### 📜 原典与推读分账

- **133 条规则，7 条资格**：八字与紫微共 **133 条**规则（八字 44 + 紫微 89）里，目前只有 **7 条**经人工审定的限定短句有资格获得「原典支持」；通过盘面核验但没有原典支持的主题卡显示「盘面推读」，缺有效锚点或锚点与盘面矛盾的卡不发表。**7 条是资格数，具体卡片仍需现场通过门禁。**
- **西方本命盘走旧发布流程**：含西方本命盘的请求沿用旧发布流程，不使用这一三态门禁；西方本命盘规则库共 **18 条**（全为原典部分支持 / 弱支持）。三体系规则全库合计 **151 条**，另含 36 条太阳星座（通行说法、无底本）、64 卦《周易》与 78 张韦特塔罗。
- **底本水位**：当前底本以维基文库电子本为主；影印本抽样 10 条目前完成 **2/10**——其中仅 #1 天刑由用户逐字复核并反证入仓；#2 天府为工具自校、用户未复核、未升为影印本来源；余 8 条待校，详见 [`docs/66-影印本核对记录.md`](docs/66-影印本核对记录.md)。

<details>
<summary>🔬 深入：一句判断如何被服务端放行（三态门禁与 7 条已审定限定主断）</summary>

#### ① 三态门禁：`term_v1` / `legacy`

`term_v1` 仅当 `mode == "chart"`、`charts` 非空且只含 `bazi` / `ziwei` 时启用（[`oneshot.py:238-239`](engine/orchestrator/oneshot.py#L238-L239)）；其余请求（含 `astro` 的 18 条）走 `legacy`。进入 `term_v1` 后，[`project_card`](engine/orchestrator/publication.py#L60-L140) 按下面的顺序判定。

```mermaid
flowchart TD
    A["主题卡候选"] --> T{"合同判定：mode = chart，charts 非空且只含 bazi / ziwei ？"}
    T -->|"否 · legacy"| L["legacy：含 astro 的请求（18 条）与其它入口<br/>project_card 直接返回 status = legacy，不走三态投影"]
    T -->|"是 · term_v1（八字 44 + 紫微 89 = 133 条）"| C{"先核盘面锚点：至少 1 个有效，且不存在 value_mismatch ？"}
    C -->|"否"| U["unpublished · Fail-closed<br/>不发表，不进入正文 / 反馈 / 正常计数"]
    C -->|"是"| D{"主命题 rule_id 在本次实际送达的判据内，且依据行可抽出单条原文「…」？"}
    D -->|"否"| I["inference · 盘面推读 · 无原典支持<br/>剥离 basis / judgments / source_claim，保留正文与有效锚点"]
    D -->|"是"| E{"_EvaluationQuery.qualify(rule_id, claim_text, sources, scope=scope, system=system)<br/>核对同会话同批次 EvaluationScope、7 条人工审定 LIMITED_CLAIMS、REVIEWED 固定版次与核定段 全部通过？"}
    E -->|"否"| I
    E -->|"是"| S["source · 原典支持 / 限定主断<br/>只覆盖被审定的这一句"]
    classDef paper fill:#F8EFDF,stroke:#8B3026,stroke-width:1.2px,color:#262015
    classDef sand fill:#EDE3D0,stroke:#8B3026,stroke-width:1.2px,color:#262015
    classDef seal fill:#8B3026,stroke:#8B3026,stroke-width:1.2px,color:#F8EFDF
    classDef ink fill:#262015,stroke:#262015,stroke-width:1.2px,color:#F8EFDF
    class T,C,D,E paper
    class L sand
    class U,I ink
    class S seal
    linkStyle default stroke:#8B3026,stroke-width:1.4px
```

#### ② 7 条已审定限定主断（`LIMITED_CLAIMS`）

| rule_id | 体系 | 限定主断 | 典籍 · 段落 | 版次（电子本 revid） |
|---|---|---|---|---|
| `bz.ditian.shuaiwang` | 八字 | 旺中有衰者存，不可損也 | 《滴天髓》· 衰旺論·旺則宜洩宜傷 | 维基文库电子本 `844360`（未与影印本对校） |
| `bz.tiande` | 八字 | 能回凶作善 | 《三命通會》· 卷三·论天月德（天德） | 维基文库电子本 `2184219`（未与影印本对校） |
| `zw.tianfu.caibo` | 紫微 | 天府富足 | 《紫微斗數全書》· 卷二·五财帛·天府 | 维基文库电子本 `1963110`（未与影印本对校） |
| `zw.tianji.caibo` | 紫微 | 天机劳心费力生财 | 《紫微斗數全書》· 卷二·五财帛·天机 | 维基文库电子本 `1963110`（未与影印本对校） |
| `zw.tianxiang.guanlu` | 紫微 | 官祿得之則顯榮 | 《紫微斗數全書》· 卷一·問天相星所主若何？ | 维基文库电子本 `13706661`（未与影印本对校） |
| `zw.lianzhen.guanlu` | 紫微 | 在官祿有威權 | 《紫微斗數全書》· 卷一·問廉貞所主若何？ | 维基文库电子本 `13706661`（未与影印本对校） |
| `zw.wuqu.caibo` | 紫微 | 武曲丰足 | 《紫微斗數全書》· 卷二·五财帛·武曲 | 维基文库电子本 `1963110`（未与影印本对校） |

> 7 条是「有资格授 `source`」的上限，不是每张主题卡都必然 `source`；具体卡片仍需满足本次实际送达的 `rule_id`、依据行单条原文 `claim_text`、同会话同批次 `EvaluationScope`、7 条人工审定 `LIMITED_CLAIMS` 与 `REVIEWED` 固定版次 / 核定段。`source` 只覆盖被审定的这一句，不代表整条规则、整本书或整个体系都已核完。

其余 **126 条**（八字 42 + 紫微 84）只走 `inference`（盘面推读 / 无原典支持）；星盘 `astro` **18 条**全部是「原典部分支持 / 弱支持」，含 `astro` 的请求走 `legacy` 合同，不使用 `term_v1` 三态门禁。三体系合计仍为 **151 条**；其中 145 条已挂卷次 / 段落定位，但「有落点」不等于「能授 source」。另有太阳星座 36 条（通行说法、无底本）、《周易》64 卦与 78 张韦特塔罗，不在这 151 条 source 门禁内。

</details>

### 🔍 公开能力边界账本

50 个技法格、8 个体系：**28 已实现 / 5 可算·无可核来源 / 17 明确不做**。`implemented` 每格都有口径出处 + oracle 或回归测试；`computable` 有规则但缺可对核的外部真值；`out_of_scope` 逐格写明为什么不做，拒绝「暂不支持」式空话（`engine/capability.py` 自检：0 个问题）。

| 体系 | 已实现 | 可算·无可核来源 | 明确不做 | 已下线 | 合计 |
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

边界示例：八字「日主强弱 / 喜用神 / 格局」是 `可算·无可核来源`；「调候用神、暗合、流月流日、神煞吉凶判词」等 `明确不做`，理由见下表。

<details>
<summary>📋 展开：8 体系 · 50 格公开能力账本明细</summary>

状态图例：✅ 已实现（口径出处 + oracle 或回归测试） · ◐ 可算·无可核来源（规则确定，但缺外部真值） · ⛔ 明确不做（逐格写清为什么）。`implemented` 的逐格 spec / oracle / tests 见 [`engine/capability.py`](engine/capability.py)；`—` 表示该格没有额外边界备注。

**八字 · 子平法**（15 格：7 已实现 / 3 可算·无可核来源 / 5 明确不做）

| 格（id） | 能力 | 状态 | 边界 / 理由 |
|---|---|---|---|
| `bazi.pillars` | 四柱 · 节气 · 真太阳时 | ✅ 已实现 | 立春与正月初一之间会与紫微的换年口径分歧，这是设计而非 bug |
| `bazi.ten_gods` | 十神 · 藏干 · 纳音 | ✅ 已实现 | 十神/藏干由库给，我们没有自己的《渊海子平》校勘 |
| `bazi.dayun` | 大运（起运/顺逆/8 步） | ✅ 已实现 | — |
| `bazi.liunian` | 流年（干支与十神） | ✅ 已实现 | — |
| `bazi.shensha` | 神煞 19 颗（口诀档） | ✅ 已实现 | 阴干羊刃各派取法不一，本盘只对阳干出羊刃；吉凶判词不做 |
| `bazi.relations` | 刑冲合会（核心集） | ✅ 已实现 | 天干五合/相冲、地支六合/三合/三会/六冲/六害/相刑；三合局不齐的情况见 bazi.banhe_gonghe，暗合与合化见 bazi.relations_extended |
| `bazi.strength` | 日主强弱（扶抑法 v1） | ◐ 可算·无可核来源 | 简化扶抑法 v1，命理无外部真值；权重系数（藏干 1/0.5/0.25、月支 ×1.5）是我们选定的口径，不是唯一解 |
| `bazi.yongshen` | 喜用神 | ◐ 可算·无可核来源 | 由扶抑法推出，同为 disputed；调候用神缺席时它只能算一半 |
| `bazi.pattern` | 格局（伤官格等候选） | ◐ 可算·无可核来源 | 只出候选名，不做正格/外格的成格与破格判定 |
| `bazi.tiaohou` | 调候用神 | ⛔ 明确不做 | 需要《穷通宝鉴》原文逐条校勘后才能上表；本轮无影印本，不想用通行说法的转述冒充考据 |
| `bazi.geju` | 格局成破（正格/外格） | ⛔ 明确不做 | 需要《子平真诠》口径原文；且成破判定依赖月令透干等我这轮无法核实的前提 |
| `bazi.banhe_gonghe` | 半合 · 拱合 | ✅ 已实现 | 两类分开报：中神在不在场是「合有主」与「虚拱」的分界，合并后读者看不出强弱；强弱只给序（半合>拱合），不写吉凶；属通行读法，未核校原文 |
| `bazi.relations_extended` | 暗合 · 合化成立与否 | ⛔ 明确不做 | 暗合取法从藏干穷推（66 对地支里 30 对成立）到只认固定四对（子巳/寅丑/卯申/午亥）不等，差一个量级且无原文可核；合化「化不化」需月令与时序条件，各派无统一判据 |
| `bazi.liuyue` | 流月 · 小运 · 流日 | ⛔ 明确不做 | 没有排到这一层的需求；加了会诱导「预测具体某月」，与不预测未来的边界冲突 |
| `bazi.shensha_verdict` | 神煞吉凶判词 | ⛔ 明确不做 | 吉凶判词是宿命断言，与本产品「只写倾向与代价」的红线直接冲突 |

**紫微斗数 · 三合派**（10 格：9 已实现 / 0 可算·无可核来源 / 1 明确不做）

| 格（id） | 能力 | 状态 | 边界 / 理由 |
|---|---|---|---|
| `ziwei.palaces` | 命身宫 · 五行局 · 十二宫 | ✅ 已实现 | 换年用农历正月初一（与八字的立春口径不同，ruleset 已声明） |
| `ziwei.stars` | 十四主星 + 14 辅星安星 | ✅ 已实现 | — |
| `ziwei.sihua_birth` | 生年四化 | ✅ 已实现 | 三合派口径：生年四化是主证，只此一份（对齐 iztro 2.6.5）；宫干飞化是独立图层（ziwei.sihua_palace_stem），不得并入这一套断语 |
| `ziwei.dayun` | 大限 | ✅ 已实现 | — |
| `ziwei.liunian` | 流年（含流曜） | ✅ 已实现 | — |
| `ziwei.minor_stars` | 38 杂曜 + 长生/博士/将前/岁前十二神 | ✅ 已实现 | 中州派独有的龙德/截空/劫杀/大耗不排（走 iztro default 口径） |
| `ziwei.brightness` | 星曜亮度（七档） | ✅ 已实现 | 亮度取值随流派而异，本盘只代表与 iztro 一致；8 颗辅星与擎羊陀罗部分宫位无值，不评 |
| `ziwei.sihua_palace_stem` | 宫干飞星四化（图层，默认关） | ✅ 已实现 | 图层：options.flying_sihua=True（或 /api/chart?flying=1）才出现，关闭时 payload 逐字节不变；盘面上是折叠块，标题常显「飞星派图层·与生年四化是两套读法」；自化只作几何标记（所化之星落回本宫），未区分离心/向心自化，不据此判吉凶；流年宫干飞化未做 |
| `ziwei.dayun_sihua` | 大限四化（图层，默认关） | ✅ 已实现 | 不传 limit 时取「今日」虚岁所属大限，因此结果逐日变化；复现报告须记下日期或改用 limit 指定；起运前属童限，本盘不排，返回空并写明原因 |
| `ziwei.liu_periods` | 流月 · 流日 · 流时 | ⛔ 明确不做 | 与八字流月同理：排到日时会诱导「预测某一天」，越过不预测未来的边界 |

**西方本命盘 · 回归黄道 Placidus**（11 格：4 已实现 / 1 可算·无可核来源 / 6 明确不做）

| 格（id） | 能力 | 状态 | 边界 / 理由 |
|---|---|---|---|
| `astro.planets` | 落座 · 落宫（Placidus/整宫/等宫） | ✅ 已实现 | 回归黄道，无 ayanamsa；极圈内 Placidus 无解时退回整宫制并写进 ruleset |
| `astro.aspects` | 主要五相位（0/60/90/120/180） | ✅ 已实现 | 容许度是本工具选定值，不是唯一标准 |
| `astro.nodes` | 真交点（True Node） | ✅ 已实现 | — |
| `astro.transits_positions` | 行运位置层（慢行星过宫/相位） | ✅ 已实现 | 只答「某时刻五颗慢行星在哪、与本命哪些点成相、落第几宫」；入相/出相靠相邻一天重算得出，变化极小标 unknown（界面标「不判方向」，不默认成入相）；界面是 POST /api/astro/transits + /transits 页，**不预测事件**——事件层是另一格（astro.transits），仍不做 |
| `astro.transits` | 行运事件层（会发生什么） | ⛔ 明确不做 | 位置算得出来不代表可以断言事件：行运与「某段时间会发生什么」之间没有可核对的映射，等于把解读伪装成推算 |
| `astro.progressions` | 次限 · 三限 · 太阳弧 | ⛔ 明确不做 | 推运盘各派起算方式不同（尤其是太阳弧的 naibod 与 daily）且没有统一真值 |
| `astro.aspects_minor` | 次要相位（30/45/135/150） | ⛔ 明确不做 | 次要相位会显著增加相位数量，而我们的卡片上限是 5 张，增加噪声会挤掉主相位 |
| `astro.asteroids` | 凯龙星与小行星 | ⛔ 明确不做 | swisseph 能给位置，但小行星的解读体系分歧大、且中文语料质量不可控 |
| `astro.classical` | 尊贵 · 阿拉伯点 · 宫主星飞星 | ⛔ 明确不做 | 古典占星技法需要完整的尊贵表与界/面体系，且与「不预测」的产品定位冲突更强 |
| `astro.sidereal` | 恒星黄道 · 印度占星 | ⛔ 明确不做 | 需要 ayanamsa 选择（Lahiri/Raman/KP 各不同），选哪个都没有更强理由 |
| `astro.knowledge` | 星盘的原典层（逐条出处） | ◐ 可算·无可核来源 | 已有 12 条挂 Tetrabiblos 键；原书只讲行星性质与宫位归主，没有「某星落某宫」的逐条判读，12 条全判弱支持、只作旁证。Lilly 全文仍不可得。 |

**塔罗 · 韦特体系**（4 格：3 已实现 / 0 可算·无可核来源 / 1 明确不做）

| 格（id） | 能力 | 状态 | 边界 / 理由 |
|---|---|---|---|
| `tarot.meanings` | 78 张牌义（正/逆位关键词） | ✅ 已实现 | 牌义属「本工具推演」档，不是韦特手册译文；提示词已限定只能用这张表 |
| `tarot.spreads` | 6 个牌阵 + 位置语义 | ✅ 已实现 | — |
| `tarot.questions` | 问题卡（把问题收窄成可回答的形态） | ✅ 已实现 | — |
| `tarot.decks` | 马赛 / 透特牌系 | ⛔ 明确不做 | 两套体系的牌义与牌序都不同，混用会让同一张牌出现两种解释 |

**梅花易数**（5 格：3 已实现 / 0 可算·无可核来源 / 2 明确不做）

| 格（id） | 能力 | 状态 | 边界 / 理由 |
|---|---|---|---|
| `gua.meihua` | 梅花易数起卦（时间/数字/摇卦） | ✅ 已实现 | 摇卦是六爻的取数方式，记录里已把 method_source 与 reading 分开声明 |
| `gua.body_use` | 体用生克 · 互卦 · 变卦 | ✅ 已实现 | 只出「体用关系」与倾向，不出吉凶断语 |
| `gua.texts` | 64 卦卦辞 + 爻辞原文 | ✅ 已实现 | **单一来源、无第二版本互校**；讼/剥/坎三卦断句存疑，已进 uncertain |
| `gua.liuyao` | 六爻纳甲（六亲/世应/六神） | ⛔ 明确不做 | 纳甲要安世应、定六亲、排六神，是一整套独立体系；与梅花共用「卦」会让同一个卦名出现两套读法 |
| `gua.qimen` | 奇门遁甲 | ⛔ 明确不做 | 奇门是另一套排盘（九宫/八门/九星/八神），与本产品现有四个体系没有共用引擎，成本远超一轮迭代 |

**合盘**（3 格：1 已实现 / 0 可算·无可核来源 / 2 明确不做）

| 格（id） | 能力 | 状态 | 边界 / 理由 |
|---|---|---|---|
| `synastry.contacts` | 合盘（落宫/相位/元素） | ✅ 已实现 | — |
| `synastry.composite` | 组合盘 / 时空中点盘 | ⛔ 明确不做 | 组合盘的中点算法有几套变体（Davison 与 composite 不是一回事），在合盘本身的读者需求还没验证前不铺开 |
| `synastry.bazi_hepan` | 八字合婚 / 紫微合参 | ⛔ 明确不做 | 跨体系合参没有可对核的判据，且容易滑向「合不合」的宿命断言 |

**知识条目**（1 格：0 已实现 / 1 可算·无可核来源 / 0 明确不做）

| 格（id） | 能力 | 状态 | 边界 / 理由 |
|---|---|---|---|
| `knowledge.rules` | 知识条目（条件可求值） | ◐ 可算·无可核来源 | 规则可求值，但命理没有外部真值；状态机 draft→cited→corroborated→verified，升档需要两个独立版本的原文互校。 |

**跨体系融合**（1 格：1 已实现 / 0 可算·无可核来源 / 0 明确不做）

| 格（id） | 能力 | 状态 | 边界 / 理由 |
|---|---|---|---|
| `cross.fusion` | 跨体系融合（三盘互证） | ✅ 已实现 | 融合只做「同一件事在不同体系里的说法是否同向」，不出加总分数 |

</details>

### 🔁 反馈校准与一键追问

- **反馈只调方向，不改盘**：建议三态（做到 / 做了一部分 / 没做）与主题卡反馈（符合我 / 不太像 / 想深入）只影响下一次的关注角度与展开；盘面与正文逐字节不变，不软化凶信号。
- **独立追问契约**：`POST /api/followup` 是同盘的下一句追问，不是重排盘；预设 5 问与单行输入走同一份独立提示词契约。

### 🛡️ 安全边界

**不做**医疗诊断、法律意见、投资买卖建议与重大人生决定。自伤表达出现时暂停占卜并提供中国大陆心理援助热线 **400-161-9995**；命理内容只提供观察角度，不替代现实证据与专业判断。

---

<a id="architecture"></a>
## 📐 架构总览

下面是同一套组件的两种视角：品牌色 Mermaid 看请求数据流，ASCII 看模块分层。

```mermaid
flowchart LR
    U["用户 / 浏览器"] --> W["web/ · Next.js 15 + React 19<br/>页面 · 组件 · API 客户端"]
    W --> A["api/ · FastAPI<br/>22 路径 / 23 操作 · SSE"]
    A --> O["engine/orchestrator<br/>计划 · 主题卡 · 发表门禁"]
    O --> E["engine/ 六个确定性模块<br/>八字 · 紫微 · 星盘 · 塔罗 · 卦 · 合盘"]
    O --> K["engine/knowledge<br/>151 条规则 · 原典证据 · 同向性"]
    E --> J["盘面 JSON<br/>规则命中 · 原典证据"]
    K --> J
    J --> O
    O --> P["source / inference / unpublished / legacy<br/>发表投影"]
    P --> W
    O --> D[("SQLite<br/>session / report")]
    D --> R["/session/[id]/report<br/>报告页 · Markdown / JSON 导出"]
    O -.-> L["DeepSeek API（可选）<br/>选材 · 组织 · 译成生活语言"]
    classDef paper fill:#F8EFDF,stroke:#8B3026,stroke-width:1.4px,color:#262015
    classDef sand fill:#EDE3D0,stroke:#8B3026,stroke-width:1.4px,color:#262015
    classDef seal fill:#8B3026,stroke:#8B3026,stroke-width:1.4px,color:#F8EFDF
    classDef ink fill:#262015,stroke:#262015,stroke-width:1.4px,color:#F8EFDF
    class W,E,K,P,J,R paper
    class U,D sand
    class A,O seal
    class L ink
    linkStyle default stroke:#8B3026,stroke-width:1.4px
```

```text
+--------------------------------------------------------------------+
| Next.js 15 / React 19   (web/app · components · lib)               |
|  /   /transits   /capability   /knowledge   /session/[id]/report    |
+---------------------------------+----------------------------------+
                                  | fetch / SSE
+---------------------------------v----------------------------------+
| FastAPI   (api/)   --   22 paths / 23 operations                   |
| /api/*   /docs   /openapi.json                                     |
+---------------------------------+----------------------------------+
                                  |
+---------------------------------v----------------------------------+
| deterministic engines (6): bazi . ziwei . astro . tarot .          |
|                            gua . synastry                          |
| knowledge / evidence: 151 rules . quotes . direction              |
| orchestrator: plans . theme cards . publication gate              |
+---------------------------------+----------------------------------+
                                  |
                     +------------+------------+
                     |                         |
                     v                         v
               SQLite (stdlib)           DeepSeek API (optional)
               session / report          expression only: organize /
                                         translate; never computes
```

`web` 只呈现与交互，不复制业务口径；`api` 只做契约与传输；`engine` 负责确定性计算、证据与发表门禁。

---

<a id="quickstart"></a>
## 🏁 快速开始

**环境要求**：Python **3.11**（`pyswisseph==2.10.3.2` 没有 cp312 wheel）与 Node.js **20.x（≥20.19.0）、22.x（≥22.13.0），或 24 及以上**（对齐 `web/package-lock.json` 的引擎约束；本机实测 **24.16.0**）。Python 依赖见 [`requirements.txt`](requirements.txt)，Web 依赖见 [`web/package.json`](web/package.json)。

### 1. 克隆仓库

```powershell
git clone https://github.com/luokingalpha-del/guanxiang.git
cd guanxiang
```

### 2. 建立 Python 3.11 虚拟环境并安装依赖

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 3. 安装前端依赖

```powershell
cd web
npm install
cd ..
```

### 4. 配置模型密钥（可选）

不设 `DEEPSEEK_API_KEY` 时，后端自动走 `ReplayWriter` 回放模式，`/api/health` 返回 `"writer":"replay"`，**无需密钥即可体验完整流程**。要启用真模型，请在本机环境设置密钥，并显式使用官方端点 `https://api.deepseek.com` / `deepseek-chat`：

```powershell
$env:DEEPSEEK_API_KEY = [Environment]::GetEnvironmentVariable("DEEPSEEK_API_KEY", "User")
$env:DEEPSEEK_BASE_URL = "https://api.deepseek.com"
$env:DEEPSEEK_MODEL = "deepseek-chat"
.\.venv\Scripts\python.exe _tools\check_llm.py
```

`check_llm.py` 只检查通道 / 模型 / 密钥 / 流式，不输出密钥。**密钥绝不落盘、绝不写进仓库**（不要提交 `.env`）。

### 5. 分两个终端启动前后端

```powershell
# 终端 1：API → http://127.0.0.1:8000（文档 /docs）
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload
```

```powershell
# 终端 2：Web → http://127.0.0.1:3000
cd web
npm run dev
```

打开 <http://127.0.0.1:3000>。本机已有免安装 `_tools\python311\python.exe` 时，可用 `.\scripts\dev-api.ps1` 与 `.\scripts\dev-web.ps1` 代替上面的前后端命令（缺少该目录时脚本会报错退出）。`dev-api.ps1` 把本地 SQLite 放到 `_tools/m1.db`；`dev-web.ps1` 在缺少 `node_modules` 时自动安装。`dev-api.ps1` 在未显式设置 `DEEPSEEK_BASE_URL` 时默认走 aiping 兼容网关（`https://aiping.cn/api/v1` / `DeepSeek-V4.1-Flash-1017`）；要走步骤 4 的官方端点，请在启动 API 的同一终端先设置 `DEEPSEEK_BASE_URL` 与 `DEEPSEEK_MODEL`。

> 🐳 `docker-compose.yml` 随仓库提供，但**本地未实测构建 / 运行**（开发机没有 Docker）；请勿把它当作已验证路径。

<details>
<summary>🐍 Python 确定性引擎调用示例（5 大引擎零密钥离线运行）</summary>

以下 5 段示例已在本机 Python 3.11 实跑通过；在仓库根目录运行，只调用确定性引擎，不需要密钥、不联网。

**1. 八字排盘 · `build_bazi_chart`**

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

**2. 紫微本命 + 流年 · `build_ziwei_chart` / `build_ziwei_liunian`**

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

**3. 西方本命盘 · `build_astro_chart`**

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

**4. 梅花起卦 · `GuaRequest` / `build`**

```python
from engine.gua.record import GuaRequest, build

gua = build(GuaRequest(method="时间卦", when="2026-11-30 15:22", place="北京"))
out = gua.to_dict()

print(out["declaration"]["method"], out["cast"]["primary"]["full"])
print(out["cast"]["moving_labels"])
```

**5. 塔罗开牌 · `build_tarot_draw`**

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

<a id="structure"></a>
## 📁 项目结构

主干如下（与 `git ls-files` 对齐；`_tools/` 为本地工具，部分不入版本控制）：

```text
.
├── api/                      FastAPI：22 路径 / 23 操作，契约、SSE、报告与持久化入口
│   └── routes/               capability · chart · draw · feedback · followup · gua
│                             knowledge · places · questions · reading · report · session
│                             synastry · synastry_reading · transits
├── engine/
│   ├── bazi/                 八字 · 子平法
│   ├── ziwei/                紫微斗数 · 三合派（本命 / 流年 / 宫干飞化）
│   ├── astro/                西方本命盘 + 行运位置层（pyswisseph）
│   ├── tarot/                韦特塔罗 78 张 / 6 牌阵 / PKT 引文
│   ├── gua/                  梅花易数 + 《周易》64 卦
│   ├── zodiac/               36 条太阳星座事实（通行说法，无底本）
│   ├── synastry/             合盘比对
│   ├── knowledge/            151 条规则 · 原典证据 · 同向性
│   ├── orchestrator/         SSE 事件 · 计划 · 主题卡 · 发表门禁
│   ├── reading/              提示词 · 锚点 · 事实与同向性校验
│   ├── fusion/               跨体系对照
│   ├── llm/                  DeepSeek 流式 provider（标准库）
│   ├── common/               历法 / 时区 / 错误契约
│   ├── data/                 GeoNames 城市、AreaCity 区划
│   └── capability.py         50 格能力账本
├── web/                      Next.js 15 + React 19 + Tailwind CSS
│   ├── app/                  页面与路由
│   ├── components/           界面组件
│   ├── lib/                  客户端逻辑
│   ├── public/               静态素材
│   ├── package.json
│   └── package-lock.json
├── scripts/                  dev-api.ps1 · dev-web.ps1 · gen_cities.py · gen_regions.py
├── tests/                    pytest 套件（4096 passed / 0 failed / 7 skipped 基线）
├── docs/
│   ├── README.md             文档总索引
│   ├── 57-技法口径总表.md     生成表
│   ├── 65-P5排期-四板块权威底层.md
│   ├── 66-影印本核对记录.md
│   ├── 67-同向性判定规程.md
│   ├── 70-整体方案与交接.md
│   ├── 71-覆盖矩阵.md         生成表
│   ├── 79-样本评分说明.md / 79-样本评分表.csv
│   ├── assets/               11 个视觉素材
│   └── archive/              87 份历史归档
├── docker/                   api.Dockerfile · web.Dockerfile（本地未实测）
├── _tools/                   本地验证 / 生成 / 探针脚本（部分不入版本控制）
├── docker-compose.yml
├── requirements.txt
├── pytest.ini
├── LICENSE
├── THIRD_PARTY.md
└── README.md
```

---

<a id="api"></a>
## 🔌 API 概览

由 `create_app().openapi()` 实测：**22 个路径 / 23 个方法+路径操作**；业务路由统一挂在 `/api`。其中包括注册在 [`api/main.py:60`](api/main.py#L60) 的 `GET /api/health`。下表逐项列出全部 23 项：

| 方法 | 路径 | 说明 |
|---|---|---|
| `POST` | `/api/session` | 新建会话 |
| `GET` | `/api/session/{session_id}` | 读取会话（含消息） |
| `DELETE` | `/api/session/{session_id}` | 删除会话 |
| `POST` | `/api/chart` | 确定性排盘；`?flying=1` 开启紫微宫干飞化图层 |
| `POST` | `/api/draw` | 塔罗抽牌（可带 seed / time_factor） |
| `GET` | `/api/draw/{seed}` | 按同一 seed 复现（同 time_factor + 牌阵 + 问题） |
| `POST` | `/api/reading` | 选择式解读；**SSE**（`text/event-stream`），mode = chart / zodiac / tarot / gua |
| `GET` | `/api/session/{session_id}/report` | 导出报告，`format` 可取 `md` / `json`（默认 `md`） |
| `GET` | `/api/tarot/questions` | 塔罗问题卡与深度档位 |
| `POST` | `/api/feedback` | 提交建议 / 主题卡反馈 |
| `GET` | `/api/carryover` | 按 client 取「承接上次」（`client` 必填，`limit` 可选） |
| `GET` | `/api/session/{session_id}/feedback` | 读取某会话已有反馈标记 |
| `POST` | `/api/synastry` | 双人合盘结构交叉（`score=null`，不打匹配度） |
| `POST` | `/api/synastry/zodiac` | 太阳星座合盘 |
| `GET` | `/api/places` | 地名搜索（行政区划 + GeoNames；`q` / `limit`） |
| `GET` | `/api/regions` | 省市区三级区划树 |
| `POST` | `/api/gua` | 梅花易数起卦（时间 / 数字 / 摇卦） |
| `POST` | `/api/followup` | 一键追问；**JSON** |
| `POST` | `/api/synastry/reading` | 合盘解读；**SSE**（`text/event-stream`） |
| `GET` | `/api/capability` | 公开能力矩阵与状态计数 |
| `GET` | `/api/knowledge` | 知识库条目、来源清单与缺口 |
| `POST` | `/api/astro/transits` | 行运位置层：慢行星位置 / 相位 / 落宫 |
| `GET` | `/api/health` | 健康检查；`writer` 显示 `replay` 或 `llm` |

> FastAPI 的独立文档入口是 `/docs` 与 `/openapi.json`（不属于上面的 22 个业务路径）。`POST /api/reading` 与 `POST /api/synastry/reading` 返回 **SSE**（`text/event-stream`）；`POST /api/followup` 返回 **JSON**；`GET /api/session/{session_id}/report` 支持 `format=md|json`（默认 `md`）。JSON 格式供四段报告使用。前端页面路由是 Next.js 的 `/session/[id]/report`，与 API 的 `/api/session/{session_id}/report` 不是同一条路径。

---

<a id="quality"></a>
## 🧪 测试与质量基线

可复现命令（在仓库根目录，Windows PowerShell）：

```powershell
$env:PYTHONIOENCODING='utf-8'; $env:DB_PATH=':memory:'
.\.venv\Scripts\python.exe -B -m pytest -o 'addopts=' -p no:cacheprovider -q -rs

cd web
npm run lint
npx tsc --noEmit
npm run build
```

> 若本机按 [`THIRD_PARTY.md`](THIRD_PARTY.md) 放置了免安装运行时 `_tools\python311\python.exe`，可把上面 `.venv` 解释器的路径替换为它。

**既有全仓验证基线（`ac1d7ff`）**

- **Python**：`4096 passed / 0 failed / 7 skipped`。7 skipped 是既有专项分流（6 项立春窗口 + 1 项紫微魁钺常量表）。
- **Web**：纯 MIT 原生 ESLint 9 flat config，`npm run lint` = **0 errors**；保留 1 条有意 `react-hooks/exhaustive-deps` warning，见 [`web/components/ReadingView.tsx:288`](web/components/ReadingView.tsx#L288)（`run` 必须稳定，effect 依赖 `[run, input]`；把 `charts.length` / `input.mode` 放进依赖会让流式图表到达时反复 abort / 重启 SSE）。`tsc=0`；Next.js 生产构建静态生成 **7/7**，`/session/[id]/report` 为动态路由。
- **Stage 2B**：真实外部 DeepSeek E2E 在外部密钥环境单独验收（已通过）；本仓库公共测试不依赖密钥，也不重放该调用。
- **未闭合长尾**：50 条样本人工评分**待做**，方法与评分表见 [`docs/79-样本评分说明.md`](docs/79-样本评分说明.md) / [`docs/79-样本评分表.csv`](docs/79-样本评分表.csv)。

---

<a id="stack"></a>
## 🔧 技术栈

| 层 | 选型与版本 |
|---|---|
| 运行时 | Python 3.11；Node.js 20.x（≥20.19.0）/ 22.x（≥22.13.0）/ 24+；SQLite（标准库） |
| Web | Next.js `15.5.29` · React `19.1.1` · Tailwind CSS `3.4.17` · TypeScript `5.7.2` · ESLint `9.39.5`（纯 MIT flat config） |
| API | FastAPI `>=0.115,<1.0` · Pydantic `>=2,<3` · Uvicorn `>=0.30,<1.0` |
| 历法与星历 | `lunar_python 1.4.9` · `pyswisseph 2.10.3.2`（AGPL-3.0）· `tzdata >=2024.1` |
| 可选表达层 | DeepSeek API（标准库 `urllib`，无第三方 SDK） |
| 测试期工具 | 紫微金样本校验 `iztro 2.6.5`（不进运行时） |

版本来源：[`requirements.txt`](requirements.txt)、[`web/package-lock.json`](web/package-lock.json) 与 [`THIRD_PARTY.md`](THIRD_PARTY.md)。

---

<a id="docs"></a>
## 📚 文档索引

- [docs/README.md](docs/README.md) —— 文档总索引（现行 / 生成表 / 展示素材 / 历史归档）
- [docs/70-整体方案与交接.md](docs/70-整体方案与交接.md) —— 新窗口从这里开始：三层分工、当前水位、工程约定
- [docs/65-P5排期-四板块权威底层.md](docs/65-P5排期-四板块权威底层.md) —— P5 进度权威与 Stage 2A–5B 收口
- [docs/66-影印本核对记录.md](docs/66-影印本核对记录.md) —— 影印本抽校：10 条抽样，已完成 2/10（仅 #1 经用户逐字复核）
- [docs/67-同向性判定规程.md](docs/67-同向性判定规程.md) —— 同向性四值判定与控制规程
- [docs/79-样本评分说明.md](docs/79-样本评分说明.md) / [docs/79-样本评分表.csv](docs/79-样本评分表.csv) —— 50 条样本人工评分（待做）
- [docs/71-覆盖矩阵.md](docs/71-覆盖矩阵.md) —— 板块 × 主题覆盖矩阵（生成表）
- [docs/57-技法口径总表.md](docs/57-技法口径总表.md) —— 技法口径总表（生成表）

---

<a id="license"></a>
## 📄 许可证

本项目采用 **AGPL-3.0**（见 [`LICENSE`](LICENSE)）：可按许可条款使用、修改、分发及用于商业用途；分发须遵守相应的许可与源码义务（§4–6），通过网络向用户提供交互式使用的修改版本须显著提供免费获取对应源码的机会（§13）。

第三方依赖、地理数据（GeoNames `cities1000`，CC BY 4.0，需署名；AreaCity-JsSpider-StatsGov，MIT）及公有领域底本各有自己的许可证，详见 [`THIRD_PARTY.md`](THIRD_PARTY.md)；不把第三方内容一概标为 AGPL。
