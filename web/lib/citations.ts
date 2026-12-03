/**
 * 引用语法（盘面锚点 / 知识库引用）的**前端唯一真源**。
 *
 * 权威在后端 `engine/reading/verify.py`，不是这里：
 * - 盘面锚点前缀 = 该文件 `KIND_BY_PREFIX` 的键；
 * - `citation:` 只是**外壳**，可带可不带（P5-39：外壳是包装、不是证据）；
 * - 知识库引用 = 该文件 `KB_REF_RE` 的三个形态：`[KB.<id>]` / `[citation:KB.<id>]` /
 *   `[citation:<id>]`，id 必须是点分的 ascii 段（= `KB_ID_PATTERN`）；
 * - 锚点主体 `[^\]\n]*(?:\[[^\]\n]*\][^\]\n]*)*` **逐字照抄**后端 `ANCHOR_RE`，包括它那段
 *   嵌套方括号分支。两侧必须同形：同一句话，后端认到哪、前端就认到哪，
 *   否则会出现"校验器看得见、读者看不见"（或反过来）的另一半。
 *
 * 前后端各有一份文本、无法互相 import，所以这两份清单靠一条**机器对账**钉住：
 * `node _tools/_scratch/p563_parity.cjs` 解析本文件的 `ANCHOR_PREFIXES` /
 * `KB_ID_PATTERN_SOURCE`，与 `verify.py` 的 `KIND_BY_PREFIX` / `KB_ID_PATTERN` 逐项比对。
 * 改这里必须同步那边，反之亦然——只改一边，对账脚本先红。
 */

/** 与后端 `verify.KIND_BY_PREFIX` 的键一一对应（顺序也照着排列，便于肉眼对账）。 */
export const ANCHOR_PREFIXES = [
  "八字", "紫微", "星盘", "占星", "星座", "塔罗", "合盘", "卦",
] as const;

/** 知识库引用的标记（`[KB.<id>]` 与 `[citation:KB.<id>]` 都认）。 */
export const KB_PREFIX = "KB";

/** 知识库 id 的形状：点分的 ascii 段，逐字抄自后端 `KB_ID_PATTERN`。 */
export const KB_ID_PATTERN_SOURCE = String.raw`[A-Za-z0-9_\-]+(?:\.[A-Za-z0-9_\-]+)+`;

const PREFIX_ALTERNATION = [...ANCHOR_PREFIXES, KB_PREFIX].join("|");

/**
 * 一条引用的正则**源码**，供调用方拼进自己的大正则（与加粗小标题共用一趟扫描，
 * 免得两遍扫描改变既有排版）。带命名捕获组，拼接时不会因位置偏移而读错组：
 * - `prefix` + `body`：盘面锚点（`KB` 也走这一支，与裸 `[KB.<id>]` 同一支）；
 * - `kbId`：不带 `KB.` 的知识库长形态 `[citation:<id>]`；
 * - `drop`：认不出的 citation 壳（`[citation:胡说八道]`），内容捕获出来但不用，整条丢。
 *
 * 三个分支的顺序有意义：先认锚点、再认知识库 id、最后才是"壳里什么都不是"。
 * `[citation:KB.zw.ming]` 会被第一支认走（前缀 `KB`），与裸形态同一个结果。
 */
export const CITATION_TOKEN_SOURCE =
  // 1) 盘面锚点，`citation:` 外壳可有可无
  String.raw`\[(?:citation:)?(?<prefix>` + PREFIX_ALTERNATION + String.raw`)\.`
  + String.raw`(?<body>[^\]\n]*(?:\[[^\]\n]*\][^\]\n]*)*)\]`
  // 2) 知识库长形态
  + String.raw`|\[(?:KB\.|citation:(?:KB\.)?)(?<kbId>` + KB_ID_PATTERN_SOURCE + String.raw`)\]`
  // 3) 认不出的 citation 壳
  + String.raw`|\[citation:(?<drop>[^\]\n]*)\]`;
