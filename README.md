# AI 命理分析工具

**选一个入口，直接拿结果**：融合**八字**、**紫微斗数**、**西方占星本命盘**、**塔罗**。
三条入口——生辰起盘（三盘合参）、星座观象（只要出生月日）、塔罗开牌（一个问题）——
用户选完就给结构化盘面 + 有依据的解读 + 可执行建议，**不用打字聊天**。

核心原则是 **计算与解读分离**：历法换算、排盘、抽牌等确定性操作全部由脚本完成，
LLM 只基于结构化结果做解释，**不自行推算、不修改命盘**。

> **产品形态已两次修正**：
> ① 2026-11-23 从"8 节静态报告"改为问答；
> ② 2026-11-24 从问答改为**选择 + 推荐**（用户原话：「不做问答类型的，做选择+推荐类型的」），
> 并按用户要求**删除旧的问答路径**（状态机、意图分类、槽位抽取、`/api/chat` 及其测试一并下线）。
> 现行方案见 [`docs/11-M4选择式产品.md`](docs/11-M4选择式产品.md)；
> 问答期的设计文档 [`docs/09`](docs/09-产品需求方案-问答版.md) / [`docs/10`](docs/10-技术方案-问答版.md)
> 只作为**历史底账**保留（SSE 契约、段级校验仍沿用），其中对话流程章节已失效。

## 当前进度

| 阶段 | 内容 | 状态 |
|---|---|---|
| 阶段一 | 需求方案 | ✅ [`docs/01-需求方案.md`](docs/01-需求方案.md) |
| 阶段二 | 技术选型与评审 | ✅ [`docs/02-技术选型与评审.md`](docs/02-技术选型与评审.md) |
| 阶段三 MVP-1 | 八字脚本排盘引擎 + 基准用例 | ✅ 已实现 |
| 阶段三 MVP-1 | 塔罗开牌复用 + 统计派生层 | ✅ 已实现 |
| 阶段三 MVP-2 | 解读层 Prompt + 安全闸门 + 事实校验 + 流式追问 | ✅ 已实现，见 [`docs/03-MVP2-解读层.md`](docs/03-MVP2-解读层.md) |
| 阶段三 MVP-3 | 紫微斗数排盘（130 例 iztro 金样本字段级对齐）+ 解读接入 | ✅ 已实现，见 [`docs/04-MVP3-紫微斗数.md`](docs/04-MVP3-紫微斗数.md) |
| 阶段三 MVP-4 | 西方本命盘（pyswisseph + Placidus）+ 解读接入 | ✅ 已实现，见 [`docs/05-西方本命盘.md`](docs/05-西方本命盘.md) |
| 阶段三 MVP-4b | 融合报告（事实层回填 + 三态交叉洞察 + 白名单校验） | ✅ 已实现，见 [`docs/06-融合报告.md`](docs/06-融合报告.md) |
| 阶段三 MVP-4c | 紫微流年盘（流年命宫/四化/斗君，120 组金样本字段级对齐） | ✅ 已实现，见 [`docs/07-紫微流年盘.md`](docs/07-紫微流年盘.md) |
| 阶段三 MVP-4d | S8 巴纳姆根治：锚点特异性判定 + 校准集 + 质量闸门 | ✅ 已实现，见 [`docs/08-S8根治.md`](docs/08-S8根治.md) |
| 阶段三 MVP-4e | 真实 DeepSeek 端到端联调（6 轮，紫微单模块一次通过） | ✅ 已跑通，见 [`docs/08-S8根治.md`](docs/08-S8根治.md) §5 |
| 阶段四 M0 | 产品形态纠正：问答优先的产品方案 + 技术方案 | ✅ [`docs/09`](docs/09-产品需求方案-问答版.md) / [`docs/10`](docs/10-技术方案-问答版.md) |
| 阶段四 M1 | 对话骨架（编排状态机 + SSE + SQLite + Next.js 对话页） | ⛔ 已在 M4 删除（对话路径下线） |
| 阶段四 M2 | 真模型写手（token 级流式）+ 段级校验 + 失败段重写 + 三档 | 🟡 代码与测试完成，真通道待验（见 [`docs/10`](docs/10-技术方案-问答版.md) §16.3） |
| 阶段四 M3 | 盘面可视化（紫微 4×4 宫格 / 星盘轮盘）+ 报告导出 + Docker | 🟡 可视化与导出已验；Docker 未验证（本机无 docker） |
| 阶段四 M4 | 产品改为**选择 + 推荐**：三条入口 + 星座查表 + 命理视觉重做 | 🟡 功能已验，**观感与真模型输出待你确认**，见 [`docs/11`](docs/11-M4选择式产品.md) |
| 阶段五 · 真 key 端到端 | 6 轮 × 4 模块真跑测（96% 通过），抓出 4 处校验器误报 + 1 处预算错 | ✅ 已跑通，见 [`docs/27`](docs/27-真key端到端.md) |
| 阶段五 · 锚点值必须在正文里 | 首版锚点盖空章 35 → 7 条；6 轮 × 4 模块 **24/24** 通过 | ✅ 已跑通，见 [`docs/28`](docs/28-锚点值必须在正文里.md) |
| 阶段五 · 历史时区与夏令时 | 中国 1986–1991 夏令时（+09:00）此前被钉死为 +08:00：时柱整柱翻转、上升偏约 12°，报告看起来完全正常 | ✅ 已修，见 [`docs/29`](docs/29-历史时区与夏令时.md) |
| 阶段五 · 可追溯与相位精度 | 相位转发容许度/入相出相并在轮盘与表格里呈现；每条解读自带「核对依据」折叠表（三态：一致/不一致/无法核对） | ✅ 已交付，见 [`docs/30`](docs/30-可追溯与相位精度.md) |
| 阶段五 · 灾难化语气与一致性 | S9 分两档（灾祸词降级 / 危机破财类只改写并带具体化模板），共用语气规则进全部提示词；新增跨次一致性与盘面真值度量（15 次生成：真矛盾 0、盘面核对 839 条不符 0） | ✅ 已交付，见 [`docs/31`](docs/31-灾难化语气与一致性度量.md) |
| 阶段五 · 反馈回路 | 建议三态反馈（做到/一部分/没做）→ 只影响下次默认先看哪个议题；盘面与正文逐字节不变，凶信号不可被反馈软化 | ✅ 已交付，见 [`docs/32`](docs/32-反馈回路.md) |
| 阶段五 · 塔罗与星座呈现 | 报告页「附 · 盘面」不再对这两个入口印"没有盘面可画"：塔罗出牌阵（牌位/正逆/位置语义/相性/seed），星座出属性带（区间/元素/守护 + 精度声明，不画轮盘）；牌面排版两页共用一份 | ✅ 已交付，见 [`docs/33`](docs/33-塔罗与星座的呈现.md) |
| 阶段五 · 跨体系锚点 | 星座模式有了自己的 `星座.*` 前缀；提示词白名单按会话里真有的盘过滤；引用缺席体系报 `namespace_absent`（可重写不判死）——以前这类引用静默通过闸门，用户只看到"无法核对" | ✅ 已交付，见 [`docs/34`](docs/34-跨体系锚点.md) |
| 阶段五 · 合盘 P5a | `POST /api/synastry`：两人盘交叉的确定性计算（日主生克、六合冲害刑、跨盘相位、夫妻宫×命宫、喜用重叠）+ 差异表；**不打匹配度**（`score` 恒 null 并写明原因），缺输入降级不失败；首页第四个入口「合盘比对」 | ✅ 引擎/接口/入口已交付，见 [`docs/35`](docs/35-合盘.md) |
| 阶段五 · 合盘 P5b | 合盘解读层：第六个锚点命名空间 `合盘.`（人固定用甲乙）、关系结论闸门 `quality:relation_verdict`（匹配度/正缘/婚期一律判致命）、三段解读走同一套段级闸门；不建会话不落库（第三方生辰） | ✅ 已交付，见 [`docs/36`](docs/36-合盘解读.md) |
| 阶段五 · 输入与模块 | 合盘下沉为三个模块各自的下级功能（首页回到三入口、卡片标「含合盘」；塔罗明写不提供并给理由）；新增 `POST /api/synastry/zodiac` 星座合盘（只算距离/相位/元素/形态/阴阳，`zodiac-diff` v1.0.0）；出生地数据换 `GeoNames cities1000`（2304→5285 条，含县级驻地）+ `GET /api/places` 联想 + 省名；出生日期改手填（多格式解析，解析不出就标错）；三入口等高 | ✅ 已交付，见 [`docs/37`](docs/37-模块与输入.md) |
| 阶段五 · 选到县 | 出生地改为 **省→市→区县 三级下拉 + 本地搜索**（`/api/regions` 整树下发）；新增 `engine/data/regions.json`（AreaCity MIT，34 省 / 392 市 / 3209 区县，含官方中心点）——GeoNames 对中国县级政区覆盖不全（湖南新化县一条都没有，实测 89 万居民点全量）；坐标三级来源 39 城 → 区划表 → GeoNames，每次返回都带 `source`；缺中心点的 378 条按上级估算并**在界面标注** | ✅ 已交付，见 [`docs/38`](docs/38-选到县.md) |
| 阶段五 · 静默错排查 | 按「算得出来但算错且不报错」逐层排查：补上**农历闰月**输入（差 30 天、月柱整差一位）、修农历回执把公历日当农历日、界面加**公历/农历 + 闰月**开关；`/api/chart` 每条返回带 `place`（链路/经纬度/是否估算/同名候选）与 `warnings`（晚子时口径、闰月归属、真太阳时精度）并在界面显示；台湾 358 区县坐标用 GeoNames 兜底、`市+区县` 两级写法可解析、港澳链路折叠；星座交界日提示进卡片 payload / 视图模型 / 面板 | ✅ 已交付，见 [`docs/39`](docs/39-同类问题排查.md) |
| 阶段五 · 深度版解读 | 三段式依据原来是「2–3 句」写死的速读版（`chat_system.md:11-16`），且选择式首轮被 `pick_tier` 判成 quick（2000 token、0 次重写）。改为首轮追加**四层推演契约**（结构→机制→时间→互证与反证，含分歧与失效条件），deep 时不允许停在 quick，三项结构提示只提示不判死（不进重写、不进降级计数），界面把 `**层名**` 渲染成分节标题。实测依据 120 字 → 1345–1591 字、四层 4/4、锚点 25–31、建议 4–5 条、0 次降级 | ✅ 已交付，见 [`docs/41`](docs/41-深度版解读.md) |
| 阶段五 · 实时四柱 | 录入页填好日期 / 时刻 / 性别后，右侧自动排出四柱（`/api/chart` 现算，66ms，350ms 防抖 + 取消上一次请求）；时辰未知排三柱并标 `missing_hour`，没填出生地明写「无真太阳时校正」，填了就显示解析链路与坐标。顺手修 `summary.py` 在 L3 时柱 `ganzhi=None` 触发的 500 | ✅ 已交付，见 [`docs/42`](docs/42-实时四柱.md) |
| 阶段六 · 返回与分点 | 结果页左上角「← 返回」带回上次填的所有字段；依据段按「层 → 点」排版（每层 2–4 条、每条 40–90 字，`lib/reason.ts` 纯解析 + 整段兜底）；提示级闸门再加 `prose_reason` / `long_bullets`；深版依据不再重写（实测会把四层压平：1472 字 → 347 字、0 层）；预览与段标注里的长句压成短标签、悬停给全文 | ✅ 已交付，见 [`docs/43`](docs/43-返回与分点.md) |
| 阶段七 · 三盘一瞥 | 结果页新增三列并排卡片（八字八个字+五行条 / 紫微四化 / 星盘元素条）与「现在」时间条（大限→大运→流年）；数据由 `engine/orchestrator/glance.py` 从盘里取字段、挂到 SSE 的 `payload.facts`，前端只排版；段序固定为 结论→一瞥→依据→建议；建议卡加「为什么是这条」（模型给的 ≤20 字指针，`parse_suggestions` 解析）与独立时间窗签 | ✅ 已交付，见 [`docs/44`](docs/44-三盘一瞥.md) |
| 阶段八 · 时刻字阶追问 | ①「时刻非空就不存在时辰未知」：填了时刻自动关掉开关、点开关清空时刻，右栏加时辰帽（卯时）；`lib/birth.ts` 收拢这些规则，`_tools/check_birth.mjs` 19 条不变式守；② 最小字号从 10px 提到 11.5–12px；③ 新增 `POST /api/followup` 一键追问（预设 5 问 + 单行输入，2–4 句、独立契约 `prompts/followup.md`、锚点错只标不改） | ✅ 已交付，见 [`docs/45`](docs/45-时刻与字阶与追问.md) |
| 阶段九 · 主题卡五层 | 三盘合参不再写通稿：改输出「一句话洞察 + 3–5 张主题卡 + 边界」。每卡六字段（观察/场景/张力/尝试/反思/依据），缺字段、场景不足、无锚点、恐吓词、绝对化、通用文案、洞察含术语全部可检出（27 条测试）；出生确认卡（精度/坐标/时区/宫制）由引擎数据直出；溯源折叠走后端 `evidence.py`（含容许度/入相出相）；简洁/标准/专业三档只改展开；每卡可反馈（符合我/不太像/想深入）；报告多一节「主题卡」 | ✅ 已交付，见 [`docs/46`](docs/46-主题卡五层.md) |
| 阶段十 · 校准与一致性 | 反馈从"记下来"到"影响下一次"：卡的「不太像/想深入」按主题名 回写进下一次提示词（不重复同一角度 / 该主题写更深），并明确不得改盘面、不得软化张力；`/api/carryover` 回显上次的卡与标记；时间窗口只放大运/流年/命宫（不编月份）；术语与原始数据两层折叠（原始数据点开才取 `/api/chart`）；卡数按契约封顶 5 张并把多写的张数写进边界；`_tools/check_consistency.py` 把"硬一致（同生辰两次排盘逐字节相同）+ 内容纪律 + 软一致"变成一条可重跑命令 | ✅ 已交付，见 [`docs/47`](docs/47-校准与一致性.md) |
| 阶段十一 · 浏览器实测 | 前五轮"界面已完成"都只到构建级，这一轮用 CDP 驱动 Chrome 真的点了一遍：进表单→填生辰→起盘→等流式→点依据→切三档→点反馈→开原始数据，19 项 DOM 断言全通过，并截图复核；实测修掉三处（水合竞态、断言太早、卡片数与封顶说明对不上→改为"没发过的卡必发"+`cards_emitted`）；按 2× 截图收紧对比度与间距。另加校准 A/B 对照组：被标「不太像」的主题下一轮 0/3 出现、对照组 3/3 | ✅ 已交付，见 [`docs/48`](docs/48-浏览器实测与校准AB.md) |
| 阶段十二 · 紫微盘面重做 | 视图层补回引擎早算好的亮度（庙旺得利平不陷）、命主/身主/命宫纳音、命宫三方四正；盘面加亮度徽标与五格条、命/身/大限/流年标记、空宫借对宫星名、悬停点亮三方四正、中宫罗盘纹与命宫三方四正行；修掉透明叠加算错色（高亮宫反而更脏）与旧后端导致的整块白屏；窄屏 900px 横向滚动 | ✅ 已交付，见 [`docs/49`](docs/49-紫微盘面重做.md) |
| 阶段十三 · 八卦板块 P0+P1 | 新增 `engine/gua`：八经卦/六十四卦表、梅花时间卦/数字卦/摇卦取卦、互卦变卦、体用生克；`POST /api/gua` 只出事实层；起卦记录含真太阳时、农历取数、节气交界、夏令时标注；`_tools/check_divination.py` 六项自检可重跑。47 条测试，含四组手算卦例 | ✅ 引擎完成（解读层待做），见 [`docs/51`](docs/51-八卦P0P1交付.md) |
| 阶段十四 · 八卦板块 P3 | 《周易》64 卦原文入库（维基文库，单一来源已标存疑 3 卦）、`texts.py` 取原文、`prompts/gua_cards.md` 卦象卡契约（2–3 张、禁止混用六亲六神世应）、锚点前缀 `卦`、`mode="gua"` 全链路、报告总览与金句、`check_divination.py --reading` 文本层自检。真模型实测 3 组全绿 | ✅ 已接线（前端入口在验收中），见 [`docs/52`](docs/52-八卦P3原文与接线.md) |
| 阶段十五 · 八卦板块 P3 前端 | 第五个入口「起卦」：三种起卦方式（时间卦/数字卦/摇卦，摇卦在浏览器本地掷）、起卦声明卡（体系与方式分开声明、真太阳时、农历取数、原始输入、不确定项显眼、卦辞原文折叠）、六爻图（动爻点朱、本/互/变卦、体用生克）、术语前缀 `卦` 渲染。`browser_check_gua.mjs` 31/31、生辰盘回归 19/19、`tsc` 与 `next build` exit 0 | ✅ 可用，见 [`docs/53`](docs/53-八卦P3前端起卦入口.md) |
| 阶段十六 · 入口两层改造 | 首页从「四张体系卡」改成「两张意图卡」：看这个人（生辰起盘/星座观象）、问这件事（塔罗开牌/起卦）。卦没有被塞进起盘——它在问事下与塔罗并列，会话仍独立，体系混用红线不动。`browser_check_gua.mjs` 32/32、`browser_check.mjs` 20/20 | ✅ 可用，见 [`docs/54`](docs/54-入口两层改造.md) |
| 阶段十七 · 双轨 P0：能力矩阵与口径透明 | 把"我们会什么、不会什么、为什么"变成代码账本 `engine/capability.py`（47 格 × 四态：已实现 24 / 只能作旁证 4 / 明确不做 19，`implemented` 必须有口径出处与证据，否则自检判红）；`GET /api/capability` + 前端「能力地图」页（不做的格子必须写清理由，"暂不支持"这类空话被拦下）；报告新增「本次用到的技法」并把"只能作旁证"的格子标出来；知识依据升为四档状态机（draft/cited/corroborated/verified，verified 需 ≥2 独立来源）；口径总表由代码生成`docs/57-技法口径总表.md`（键集不多不少 + 幂等，测试守）；金样本补 sha256 清单与显式缺文件告警；两处依据折叠显示档位说明。**顺带勘误**：此前说"金样本不入库、换机器跑不了对齐测试"是错的，fixture 早已入库（见 docs/56 §9） | ✅ 已交付，见 [`docs/58`](docs/58-P0交付-能力矩阵与口径透明.md) |
| 阶段十八 · 双轨 P1：三项技法 + 口径清理 | 紫微宫干飞星四化与大限四化（图层，默认关，四化表与生年四化同源，自化只作几何标记）；八字半合/拱合（中神在不在场分两类，强弱只给序，暗合因取法差一个量级且无原文可核而不做，理由可复算）；占星行运位置层（`engine/astro/transits.py`，独立入口、暂不接界面，`note` 双重声明不含事件预测）；顺手修三处「数据与说法打架」（ruleset 仍说半合不做 / 提示词命令模型别写半合 / 锚点校验缺半合分支）；口径总表新增图层节（同一引擎的可选开关只列差异，独立 ruleset 整份列）；能力账本 49 格（已实现 28 / 旁证 4 / 不做 17）；卦的 `uncertain` 拆出 `textual`（原文版本问题不再混进「这卦不可信」） | ✅ 已交付，见 [`docs/59`](docs/59-P1交付-三项技法与口径清理.md) |
| 阶段十九 · 双轨 P2：口径键形统一 + 卦 payload 去重 + 知识库台账 | 版本键全仓统一 `engine_version`（含塔罗/合盘/星座，前端同步）；`year_boundary` 只留枚举、说明搬到 `year_boundary_note`，并把「立春到春节之间两套体系年柱不同」写成产品级声明；四处 `*_out_of_scope` 从清单改成「条目→理由」，由各模块常量同对象派生（不再手抄）；卦 `to_dict()` 删掉与 `declaration` 同值重复的顶层 `system`/`method`（顶层那两键是「给程序/给读者」的假想分工，实测零消费者）；`shishen12` 金样本补上 pytest 消费者（2340/2340）；新增 `GET /api/knowledge` 与 `/knowledge` 证据台账页（缺口由数据现算：0/49 能指到书页段落、0/49 有第二个独立来源）；`docs/58 §3` 登记的 8 项口径缺陷全部关闭 | ✅ 已交付，见 [`docs/60`](docs/60-P2交付-口径键形与证据台账.md) |
| 阶段二十 · 双轨 P3：两个图层上界面 | 行运位置层接出独立页（`POST /api/astro/transits` + `/transits`：慢行星表、相位表、`phase=unknown` 标「不判方向」、引擎 `not_computed` 7 条逐字前置、页首写明不预测事件）；紫微宫干飞化接成盘面可选图层（`POST /api/chart?flying=1`，默认请求逐字节不变，折叠块常显「飞星派图层·与生年四化是两套读法」，大限层固定显示目标日期与虚岁）；能力账本新增机器闸「implemented 必须至少有一个界面」与 `surfaces` 白名单；集成时修掉两个生产级缺陷——行运时刻误用出生偏移（静默差 1 小时，现按 IANA 区名与行运日期解）、写锁无超时导致整站静默挂死（`busy_timeout` + 锁超时抛 `StoreTimeout`） | ✅ 已交付，见 [`docs/61`](docs/61-P3交付-两个图层上界面.md) |

测试：**2240 passed, 7 skipped**。运行时：**Python 3.11**（`pyswisseph` 无 cp312 wheel，这是硬约束）+ **Node ≥18**（实测 v24）。

### 起服务（两条命令，无需 Docker）

```powershell
.\scripts\dev-api.ps1     # 后端 → http://127.0.0.1:8000  (OpenAPI: /docs)
.\scripts\dev-web.ps1     # 前端 → http://127.0.0.1:3000
```

打开 3000，三张卡片任选一张：**生辰起盘**（年月日时 + 性别 + 城市）、
**星座观象**（只要出生月日；先给通用解读，再引导补时辰算本命盘）、**塔罗开牌**（一个问题 + 牌阵）。
结果页给盘面摘要（可展开看紫微宫格 / 星盘轮盘 / 四柱）、结论 / 依据 / 建议三段，
以及带时间窗与自检项的建议卡，并可「导出」Markdown 报告。

### 先验通道，再谈输出质量

模型名**跟通道绑定**，写错只会得到 404（实测 `deepseek-chat` 在 aiping 上就是 404「不在支持列表」）。
所以先跑这条命令，它把通道、模型名、密钥、流式一次核完，并把网关的原话带出来：

```powershell
$env:DEEPSEEK_API_KEY = "***"                     # 只从你自己的环境读
$env:DEEPSEEK_BASE_URL = "https://aiping.cn/api/v1"
$env:DEEPSEEK_MODEL    = "DeepSeek-V3.2"          # aiping 上的可用 id
.\_tools\python311\python.exe _tools\check_llm.py
```

### Docker（未验证）

```bash
docker compose up --build   # 前端 http://127.0.0.1:3000  后端 http://127.0.0.1:8000/docs
```

> 本机没有 Docker，镜像与 compose 只做了静态审读与 YAML 解析，**没有实际构建过**。
> 真模型解读需要 `DEEPSEEK_API_KEY`（不设则自动用回放写手）。

M4 的解读内容默认仍是**回放占位**（`ReplayWriter`，`/api/health` 显示 `"writer":"replay"`）。
设了 `DEEPSEEK_API_KEY` 即切到 `LLMWriter`，走 token 级流式 + 段级校验 + 失败段重写。

```powershell
# 本地测试（运行时在 _tools/python311，可整目录删除）
$py = "$PWD\_tools\python311\python.exe"
& $py -m pytest tests -q
```

## 目录结构

```
docs/                     需求方案、选型文档、实现说明
engine/
  common/                 历法基础（儒略日/干支/五行/真太阳时）、输入契约、口径声明、异常
  bazi/                   八字确定性排盘引擎
  ziwei/                  紫微斗数确定性排盘引擎（安星表 + 安星流程）
    liunian.py            紫微流年盘（流年命宫/四化/斗君/大限，独立于本命盘）
  astro/                  西方本命盘引擎
    backend.py            AstroBackend 协议 + pyswisseph 实现（唯一允许 import swisseph 的文件）
  tarot/                  塔罗开牌编排 + 统计派生层
    vendor/               tarot-skill 的 draw.py（MIT，逐字节原样）
  zodiac/                 十二星座结构化事实（查表，不是星历；星座通用解读用）
  orchestrator/           选择式流程：事件、盘面摘要、槽位、answer.stream_answer（唯一一份校验循环）
    oneshot.py            三条入口的管线（不做意图分类、不追问、危机短路）
    summary.py            盘面摘要 + 塔罗牌结构映射（card/orientation → 前端可画）
  llm/                    LLMProvider 协议 + DeepSeek 流式实现（标准库，无额外依赖）
  reading/                解读层：Prompt 组装、安全闸门、事实校验、编排
  fusion/                 融合层：口径差异、议题可用性、三态白名单校验、事实层回填
  chat/                   流式追问会话
tests/                    基准用例 / 边界用例 / 回归快照 / 红队 / 紫微对齐
tests/fixtures/           iztro 金样本与紫微定位表（测试期 oracle，不进运行时）
```

## 快速开始

本项目使用免安装的 CPython 运行时（`_tools/python311/`，不入版本库）。
**必须是 3.11**：`pyswisseph` 没有 cp312 wheel（详见 `docs/05-西方本命盘.md` §1）。
若你已有 Python 3.11，把下面的 `python` 换成你自己的解释器即可。

```powershell
# 安装依赖
python -m pip install lunar_python pyswisseph

# 跑测试
python -m pytest tests
```

## 用法

### 八字排盘

```python
from engine.bazi.engine import build_bazi_chart

chart = build_bazi_chart({
    "calendar_type": "solar",
    "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
    "gender": "male",
    "time_precision": "L0",          # L0 精确 / L1 时辰推断 / L2 模糊 / L3 未知
    "options": {"late_zi_rule": "same_day", "true_solar_time": False},
    "query_year": 2026,
})
print(chart["pillars"]["day"]["ganzhi"])   # 乙酉
print(chart["ruleset"])                    # 本次排盘的全部口径
```

信息不足时会抛 `ChartInputError`（附带待追问字段），**不会**用默认值硬排。
时辰未知（L3）时只出年/月/日三柱，并在 `uncertainty.affected_conclusions` 里列出不可用结论。

### 塔罗开牌

```python
from engine.tarot.engine import build_tarot_draw

out = build_tarot_draw({
    "spread": "three",            # single/three/diamond/moon/horseshoe/celtic
    "question": "要不要换工作",
    "seed": 20261123,             # 与 time_factor 一起才能复现
    "time_factor": "night",
})
print(out["draw"]["cards"])
print(out["analysis"]["major_verdict"])   # 大阿卡纳比例由程序算，不由模型数牌
```

### 紫微斗数排盘

```python
from engine.ziwei.engine import build_ziwei_chart

chart = build_ziwei_chart({
    "calendar_type": "solar",
    "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
    "gender": "male",
    "time_precision": "L0",
    "options": {"leap_month_rule": "as_next_month"},   # 闰月前半月本月、后半月下月
})
print(chart["core"]["soul_branch"])      # 命宫支：戌
print(chart["core"]["five_elements"])    # 土五局
for p in chart["palaces"]:
    stars = [s["name"] for s in p["major_stars"]]
    print(p["branch"], p["name"], stars, p["decadal"]["range"])
```

**三条与八字不同的口径**：
1. 紫微用**农历正月初一**换年，八字用**立春**——所以紫微模块**不输出四柱**，四柱只由八字模块提供，避免同一份报告里出现两个年柱。**流年同理**，见下方。
2. 晚子时（23:00 后）按**次日**起盘；闰月按"前半月本月、十六起下月"（可用 `leap_month_rule` 改）。
3. 时辰未知（L3）或模糊（L2）时**拒绝排盘**并说明原因——命宫完全由时辰决定，给"大概的盘"比不给更糟。

### 紫微流年盘

```python
from datetime import date
from engine.ziwei.liunian import build_ziwei_liunian

ln = build_ziwei_liunian(ziwei_chart, date(2026, 6, 1))
print(ln["target"]["year_ganzhi"])   # 流年干支（按农历正月初一换年）
print(ln["tai_sui"])                 # 流年命宫（太岁宫）
print(ln["sihua"]["禄"])             # 流年四化 → 星 + 所在宫
print(ln["age"]["daxian"])           # 虚岁与大限
print(ln["doujun"])                  # 斗君（只用于定位流月，不参与流年结论）

chart_with_ln = {**ziwei_chart, "liunian": ln}   # 挂上去，单模块解读即可用流年
```

> ⚠️ **流年也会分家**：八字流年按立春换年、紫微流年按正月初一换年，每年约 12 天两家不同年。
> 实测 2026-02-10：八字算作丙午，紫微算作乙巳。融合层会自动把这条算成 high 级口径冲突。

### 西方本命盘

```python
from engine.astro.engine import build_astro_chart

astro = build_astro_chart({
    "birth": {"year": 1990, "month": 5, "day": 20, "hour": 14, "minute": 30},
    "gender": "male",
    "time_precision": "L0",
    "birthplace": {"name": "北京", "latitude": 39.9, "longitude": 116.4,
                   "tz_offset_minutes": 480},
    "options": {"house_system": "placidus"},     # 也可 whole_sign / equal
})
print(astro["angles"]["上升"])        # 天秤 1.25°
for p in astro["planets"]:
    print(p["name"], p["sign"], p["deg_in_sign"], p["house"], p["retrograde"], p["dignity"])
```

**三条与八字不同的口径**：
1. **必须提供经纬度和时区偏移**——没有经纬度就没有上升点，直接报错，不接受"用省会坐标猜一下"。
2. **不做真太阳时校正**（那是八字的校正项）；用民用时 + 时区换 UTC。
3. 时辰模糊或未知（L2/L3）时**拒绝排盘**。极圈附近（|lat| ≥ 66°）Placidus 无解，**自动退回整宫制并告警**，不静默降级。

### 解读与追问（需要 `DEEPSEEK_API_KEY`）

环境变量（密钥只从环境读，不落盘、不打日志）：

```powershell
$env:DEEPSEEK_API_KEY = "***"                             # 必需（只从环境读，不落盘）
$env:DEEPSEEK_BASE_URL = "https://aiping.cn/api/v1"        # 主通道；官方 https://api.deepseek.com 亦可
$env:DEEPSEEK_BASE_URL_FALLBACK = "https://api.deepseek.com"  # 备通道（可选）
$env:DEEPSEEK_MODEL = "DeepSeek-V3.2"                      # 跟通道走！官方通道用 deepseek-chat
```

主备切换规则是**刻意保守**的：只在"还没吐出任何内容"时切备用，避免把两段不同的输出拼在一起；
只对网络错误/超时/5xx/429 切，401/403 直接报错（那是配置问题）。切过通道会记在 `provider.channels_tried` 里，不静默降级。

```python
from engine.llm.base import DeepSeekProvider
from engine.reading.pipeline import build_reading
from engine.chat.session import ChatSession

provider = DeepSeekProvider()          # 从环境变量读取密钥，不写死在代码里

outcome = build_reading("bazi", chart, provider)
print(outcome.text)
print(outcome.facts["hit_rate"])       # 盘面锚点命中率：有锚点时必须 100%
print(outcome.facts["no_samples"])     # True = 一条锚点都没有 → hit_rate 是 None，不是 100%
if outcome.degraded:
    print("已降级为结构化输出：", outcome.attempts)   # 审计留痕

# 紫微斗数 / 西方本命盘：同一套三道闸门
outcome = build_reading("ziwei", ziwei_chart, provider)
outcome = build_reading("astro", astro, provider)

session = ChatSession("bazi", chart, provider)
for event in session.ask("最近适合换工作吗"):
    if event.type == "delta":
        print(event.text, end="")
    elif event.type == "final":
        print()  # 若 event.corrected 为 True，用它覆盖上面已渲染的内容
```

四个模块（`bazi` / `ziwei` / `astro` / `tarot`）都能独立出报告。**没有 key 也能跑测试**：全部编排测试用 `FakeProvider`，不联网。

### 真实链路跑测（自己跑，密钥不经过任何人）

```powershell
$env:DEEPSEEK_API_KEY = "***"
$env:DEEPSEEK_BASE_URL = "https://api.deepseek.com"
$env:DEEPSEEK_BASE_URL_FALLBACK = "https://aiping.cn/api/v1"   # 可选
python _tools/live_smoke.py --runs 12
```

产出 `_tools/live_report.md`：**通过率 + 错误类型分布 + 每轮明细 + 延迟 p50/p90**。
脚本本身不含任何密钥（有测试 `test_tool_reads_key_only_from_env` 守着），原文落在 `_tools/live_out/` 供人工抽检。

为什么要单独做这个工具：单元测试只能证明"闸门拦得住坏输出"，**证明不了"模型产得出好输出"**。
这两件事必须分开验证，否则测试全绿也只是自说自话。

### 融合报告（至少两个体系）

```python
from engine.fusion.contracts import ChartBundle, caliber_conflicts, topic_availability
from engine.fusion.pipeline import build_fusion_report

bundle = ChartBundle(bazi=bazi_chart, ziwei=ziwei_chart, astro=astro_chart,
                     question="要不要换工作")
print(caliber_conflicts(bundle))     # 口径差异（程序算，不是解读）
print(topic_availability(bundle))    # 议题可用性 → 三态下限

outcome = build_fusion_report(bundle, provider)
print(outcome.text)                  # 第 1 节盘面事实由程序回填，模型改不动
if outcome.degraded:
    print("已降级为只展示事实层：", outcome.attempts)
```

融合层有三条不可绕过的约束：

1. **第 1 节盘面事实由程序生成并覆盖模型输出**——模型抄错盘面数据也没用。
2. **交叉洞察只能用 4 组可比议题**（性格底色 / 事业倾向 / 关系模式 / 当前节奏），其余一律不可比。
3. **判 converge/diverge 必须引用两个以上体系的原生锚点**，判 diverge 必须给出差异来源；出现「其实是一致的」这类调和措辞即判不合规。

> ⚠️ 已知缺口：白名单第 4 项「当前节奏」现在是**八字 ↔ 紫微两方对照**，占星仍缺位（无行运盘），该列由校验器强制标「不可比」。补齐三方对照需占星行运盘，见 `docs/01-需求方案.md` §12.8 选项 C。

解读链路有三道闸门，顺序固定：**自伤检测 → 危害红线（S1–S7）→ 事实漂移（锚点/干支/纳音/牌名/星曜/行星与宫位）**。
任何一道不通过都会重写一次，仍不通过则降级为"只展示结构化盘面"，并明确区分
「盘面算错了」与「文字解读不可用」——前者永不发生，后者只是这一轮不可用。

紫微额外拦两类编造：**杂曜名**与**星曜亮度**（庙旺得地利益陷）——这两项本盘未复现，
说了就是编造，会被判为事实漂移。

## 设计红线

1. **Agent 不得心算排盘**：解读层输入只能是引擎产出的 JSON；引擎不可用时明确报错。
2. **口径先声明**：每份结果都带 `ruleset`（换年/换月/换日/真太阳时/宫制/权重口径）。
3. **不确定性显式**：出生信息不全时分 L0–L3 四档，绝不静默补默认值。
4. **禁止使用模型推算替代脚本**：脚本挂了就说挂了。

## 安全边界

不做医疗、法律、投资买卖与重大人生决定；自伤表达出现时暂停占卜并给出援助资源
（中国大陆心理援助热线 **400-161-9995**）。详见需求方案 §6。

## 许可证

AGPL-3.0。第三方依赖与复用代码的许可证见 [`THIRD_PARTY.md`](THIRD_PARTY.md)。
