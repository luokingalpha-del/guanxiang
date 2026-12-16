/**
 * 报告数据层：`GET /api/session/{id}/report?format=json`。
 *
 * 字段口径以 `api/report.py` 的 `build_report_sections` 为准，四段固定顺序：
 * `overview`（总览表）/ `base`（底牌）/ `advice`（破局）/ `line`（金句）。
 * 这里只做**收窄**：后端多给的字段丢掉、缺的字段降级成空值，
 * 前端不补造字段、不改名——两边同一份口径，改口径先改后端。
 *
 * 收窄的必要性：报告页可以直接按 URL 打开，后端换了字段或返回了错误体时，
 * 页面应当退化成"报告暂不可用"，而不是在 `.map()` 上整页崩掉。
 */

import { reportJsonUrl } from "@/lib/api";
import type { JudgmentRow } from "@/lib/charttypes";
import type { SelfCheckEvent } from "@/lib/selfcheck";

/* ── 类型（照抄后端字段名） ─────────────────────────────────── */

export interface ReportMeta {
  session_id: string;
  generated_at: string;
  /** 后端给的是 charts 的键：bazi / ziwei / astro / tarot / zodiac */
  kinds: string[];
  has_reading: boolean;
}

/** 总览表一行：`from` 是出处（bazi / ziwei / astro / tarot） */
export interface ReportRow {
  key: string;
  value: string;
  from: string;
}

/** 底牌：`summary` 是各体系摘要（带 label），`qa` 是一问一答 */
export interface ReportSummaryBlock {
  type: "summary";
  from: string;
  label: string;
  text: string;
}

export interface ReportQaBlock {
  type: "qa";
  from: string;
  question: string;
  answer: string;
  /** 「为什么是这样说的？」：这条解读引用的盘面字段与实际值（后端 verify.anchor_evidence 同源） */
  evidence: EvidenceRow[];
}

/**
 * 一条可核对的证据。
 *
 * `ok` 三态：true=正文与盘面一致 / false=不一致（后端会判编造并重写，这里只是留痕）
 * / null=盘面无法一眼核对（该体系没排盘，或字段是结构化值）。不许把 null 显示成"错"。
 */
export interface EvidenceRow {
  anchor: string;
  kind: string;
  key: string;
  claimed: string | null;
  actual: string | number | null;
  ok: boolean | null;
  reason: string | null;
}

export type ReportBaseBlock = ReportSummaryBlock | ReportQaBlock;

/** 破局一条：三要素（时间窗 / 动作 / 自检），`when` 允许为空 */
export interface ReportAdviceItem {
  /** 在 `suggestion_items` 里的原始序号：反馈按它回写，不能用渲染下标 */
  index: number;
  when: string;
  do: string;
  verify: string;
}

/**
 * 依据引到的一段原文落在哪（同书多段时会有多条）。
 */
export interface KnowledgeLocator {
  book: string;
  paragraph: string;
  /**
   * 这一段是否申报了可重取的坐标（`collation`/`revision` 任一非空）。
   * 有坐标＝引文与本仓底本快照逐字核过（`canon.verify_entry` 在测试里天天跑）；
   * 没有坐标就不能说「核过」，只能算「知道这本书这么说」。
   */
  checked: boolean;
}

/**
 * 知识库条目（正文里 `[KB.<id>]` 指向它）。
 *
 * 为什么前端要解析它：锚点渲染成小字「补」以后，读者看到的只有一个字；
 * 悬停若只显示 `zw.qisha.ming` 这种机器 id，等于解释了等于没解释。
 * 这里收窄出「读法 + 依据档 + 落点 + 失效条件」，悬停时一起给。
 *
 * **措辞纪律（P5-23 修）**：原来的注释写着「依据档一律标注未核校原文」，
 * 而那是不成立的——`evidence.sources[].collation/revision` 非空就说明这段原文
 * 确实与本仓底本快照逐字核过。一律说"没核过"和一律说"核过"是同一种毛病：
 * 说一句与本仓数据不符的话。所以措辞由 `locators` 决定，
 * 有落点写落点、没落点才说「只到书名」。
 */
export interface KnowledgeNote {
  id: string;
  claim: string;
  /** 这条读法的失效条件：与 claim 同权重，不许丢 */
  counter: string;
  level: string;
  book: string;
  strength: string;
  /**
   * 依据引到的段落。空数组＝只到书名（这不是缺陷，是口径：没挂落点的条目就该显得空）。
   * P5-23 之前这里根本没有这个字段，于是报告里读者永远只能看到书名。
   */
  locators: KnowledgeLocator[];
  /**
   * 该条目**主源**的逐字原文（`evidence.sources[0].quote`）；没有就空串，
   * **不是**我们的读法。P5-70 之前这一格被收窄层丢掉，悬停里于是只有我们的解释，
   * 读者无从分辨哪句是书上的话、哪句是我们说的。
   *
   * 收窄时"没有"落成 `undefined`（不是 `""`）：调用方靠它区分
   * 「有原文」与「这一条没有可引原文」，空串会让两者都假。
   */
  quote?: string;
  /**
   * 这份载荷里到底带没带「原文」这一格。
   *
   * `true` = 来源链在手上（报告页走 `appendix.charts`，带完整 `evidence`）；
   * `false` = 载荷没带证据（解读页的卡片负载是 `card_view()` 的 7 字段展示形状，
   * 为了 6 KB 预算故意不带 `evidence`）。
   *
   * 为什么非要有这一格：两种情况在界面上长得很像，含义却相反——报告页说
   * 「这一条没有可引原文」是**查过的结论**；解读页那么说就是**假话**（书上明明有）。
   * 少一格字段的代价，就是把"没查"说成"没有"。
   */
  quoteKnown?: boolean;
}

export interface OverviewSection {
  id: "overview";
  title: string;
  kind: "table";
  rows: ReportRow[];
}

export interface BaseSection {
  id: "base";
  title: string;
  kind: "blocks";
  blocks: ReportBaseBlock[];
}

export interface AdviceSection {
  id: "advice";
  title: string;
  kind: "list";
  items: ReportAdviceItem[];
}

export interface LineSection {
  id: "line";
  title: string;
  kind: "quote";
  text: string;
  basis: string[];
  from: string;
  note: string;
}

export interface ReportCardItem {
  title: string;
  takeaway?: string;
  main_claim?: string;
  publication_status: string;
  unsupported: boolean;
  source_claim?: string;
  basis?: string;
  basis_line?: string;
  observe: string;
  scenes: string[];
  tension?: string;
  attempt?: string;
  reflect: string[];
  tradition?: string;
  anchors: string[];
  judgments: string[];
}

export interface CardsSection {
  id: "cards";
  title: string;
  kind: "cards";
  insight?: string;
  items: ReportCardItem[];
  boundary: string[];
}

export type ReportSection = OverviewSection | BaseSection | AdviceSection | LineSection | CardsSection;

export interface ReportCapability {
  id: string;
  name: string;
  state: "implemented" | "computable" | "deprecated";
  spec: string;
  reason: string;
}

export interface ReportPayload {
  meta: ReportMeta;
  /** 出生信息，后端给的是 Markdown 列表行：`- 出生日期：1990-05-20` */
  birth: string[];
  sections: ReportSection[];
  /** `charts` 是盘面原始数据（审计用）；`views` 是可画版本，与 `/api/chart` 同一套视图模型。
   *  `views` 缺省时只是不画盘，不影响正文——老会话没有它。 */
  appendix: { charts: Record<string, unknown>; views: Record<string, unknown> };
  /** 本会话命中的原典判据（原文 + 出处 + 同向性 + 档位），**不设条数上限**。
   *  形状由后端 `judgment_cards.resolve` 给（与解读页同一份），这里只按 id 合并各盘的几份；
   *  空数组＝本会话没有判据，报告页整块不渲染。 */
  judgments: JudgmentRow[];
  /**
   * 整篇级自检（`seg=form`）：与解读页 SSE 那条事件**同一个对象**（后端原样透传，
   * `status` / `why` / `detail` 逐字段相同，另带判别位 `seg`）。
   * 缺省（P5-59 之前落库的老会话）＝没有这段，整块不渲染——不补造空自检。
   */
  self_check: SelfCheckEvent | null;
  /** 本次用到的技法格子（docs/56）：implemented 可作主证，computable 只能作旁证。
   *  老会话没有这段，缺省按空数组处理——不补造。 */
  capabilities?: ReportCapability[];
  disclaimer: string;
  markdown: string;
  /** 后端返回的是消息条数（数字），不是消息数组 */
  messages: number;
}

/* ── 出处标签：与后端 `KIND_LABEL` 同一套叫法 ───────────────── */

export const SOURCE_LABEL: Record<string, string> = {
  bazi: "八字",
  ziwei: "紫微斗数",
  astro: "西方本命盘",
  tarot: "塔罗",
  zodiac: "太阳星座",
  gua: "卦象",
  reading: "解读",
};

export function sourceLabel(from: string): string {
  return SOURCE_LABEL[from] ?? from;
}

/* ── 收窄 ─────────────────────────────────────────────────── */

type Raw = Record<string, unknown>;

function isRecord(value: unknown): value is Raw {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function str(value: unknown): string {
  if (typeof value === "string") return value;
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  return "";
}

function strList(value: unknown): string[] {
  return Array.isArray(value) ? value.map(str).filter((item) => item.length > 0) : [];
}

function normalizeRows(value: unknown): ReportRow[] {
  if (!Array.isArray(value)) return [];
  const out: ReportRow[] = [];
  for (const item of value) {
    if (!isRecord(item)) continue;
    const key = str(item.key);
    if (!key) continue;
    out.push({ key, value: str(item.value), from: str(item.from) });
  }
  return out;
}

function normalizeEvidence(value: unknown): EvidenceRow[] {
  if (!Array.isArray(value)) return [];
  const out: EvidenceRow[] = [];
  for (const item of value) {
    if (!isRecord(item)) continue;
    const anchor = str(item.anchor);
    if (!anchor) continue;
    const ok = typeof item.ok === "boolean" ? item.ok : null;
    const actual = item.actual;
    out.push({
      anchor,
      kind: str(item.kind),
      key: str(item.key),
      claimed: typeof item.claimed === "string" ? item.claimed : null,
      actual: typeof actual === "string" || typeof actual === "number" ? actual : null,
      ok,
      reason: str(item.reason) || null,
    });
  }
  return out;
}

function normalizeBlocks(value: unknown): ReportBaseBlock[] {
  if (!Array.isArray(value)) return [];
  const out: ReportBaseBlock[] = [];
  for (const item of value) {
    if (!isRecord(item)) continue;
    if (item.type === "qa") {
      out.push({ type: "qa", from: str(item.from),
                 question: str(item.question), answer: str(item.answer),
                 evidence: normalizeEvidence(item.evidence) });
    } else {
      out.push({ type: "summary", from: str(item.from),
                 label: str(item.label), text: str(item.text) });
    }
  }
  return out;
}

function normalizeAdvice(value: unknown): ReportAdviceItem[] {
  if (!Array.isArray(value)) return [];
  const out: ReportAdviceItem[] = [];
  for (const item of value) {
    if (!isRecord(item)) continue;
    const doText = str(item.do);
    const verify = str(item.verify);
    if (!doText || !verify) continue;      // 缺三要素的条目后端已滤掉，这里再兜一次
    const index = typeof item.index === "number" ? item.index : out.length;
    out.push({ index, when: str(item.when), do: doText, verify });
  }
  return out;
}

/**
 * 从 `evidence.sources[]` 里取出落点。
 *
 * 三条口径，都跟后端对齐（`api/routes/knowledge.py:151`、`engine/knowledge/provenance.py`）：
 * ① 「段落就是正文本身」的口诀档不算落点——那是韵文本身，不是书页定位；
 * ② 同一 (book, paragraph) 只留一条，同书两段合引就是两条；
 * ③ 缺字段就跳过，不补造：宁可少显示一条落点，也不要编一个段落名出来。
 */
function locatorsOf(evidence: Record<string, unknown>): KnowledgeLocator[] {
  const raw = Array.isArray(evidence.sources) ? evidence.sources : [];
  const text = str(evidence.text);
  const seen = new Set<string>();
  const out: KnowledgeLocator[] = [];
  for (const source of raw) {
    if (!isRecord(source)) continue;
    const paragraph = str(source.paragraph);
    if (!paragraph || paragraph === text) continue;
    const book = str(source.book);
    const key = `${book}\u0000${paragraph}`;
    if (seen.has(key)) continue;
    seen.add(key);
    out.push({
      book,
      paragraph,
      checked: Boolean(str(source.collation) || str(source.revision)),
    });
  }
  return out;
}

/**
 * 从 `evidence.sources[]` 里取出**主源**的逐字原文（P5-70）。
 *
 * 口径：只认 `sources[0].quote` 这一格。三种"没有"一律返回 `undefined`——
 * `sources` 不存在、`sources` 是空数组、主源 `quote` 是空串（含纯空白）。
 *
 * 为什么不拿 `claim` / `evidence.text` 兜底：那两格是**我们的读法**，
 * 顶到"原文："后面就等于替一本古书认领一句它没说过的话。
 * 为什么不用 `str()` 之外的处理：原文一字不改，既不截断也不拼接；
 * 只用 `trim()` 判空（与后端 `reading/judgment_cards.py:119` 的空值判据同义），
 * 返回值仍是原字符串，不返回 trim 后的版本。
 */
function primaryQuote(evidence: Record<string, unknown>): string | undefined {
  const sources = Array.isArray(evidence.sources) ? evidence.sources : [];
  const first = sources.length > 0 ? sources[0] : undefined;
  if (!isRecord(first)) return undefined;
  const quote = str(first.quote);
  return quote.trim() ? quote : undefined;
}

/**
 * 从 `appendix.charts` 里抽出知识库索引：id → 条目。
 *
 * 盘面原始数据本来就跟着报告一起下发（appendix），所以这一步不需要后端改接口；
 * 缺字段就跳过该条，不补造——找不到的 id 悬停时会退化成只显示 id，
 * 而正文里那些 id 早已被后端校验过（未命中的锚点会被判编造并重写），
 * 所以「查不到」只可能是接口降级，不是内容造假。
 */
export function knowledgeIndex(charts: Record<string, unknown> | undefined): Record<string, KnowledgeNote> {
  const out: Record<string, KnowledgeNote> = {};
  for (const chart of Object.values(charts ?? {})) {
    if (!isRecord(chart) || !Array.isArray(chart.knowledge)) continue;
    for (const item of chart.knowledge) {
      if (!isRecord(item)) continue;
      const id = str(item.id);
      const claim = str(item.claim);
      if (!id || !claim) continue;
      const evidence = isRecord(item.evidence) ? item.evidence : {};
      out[id] = {
        id,
        claim,
        counter: str(item.counter),
        level: str(evidence.level),
        book: str(evidence.book),
        strength: str(item.strength),
        locators: locatorsOf(evidence),
        quote: primaryQuote(evidence),
        quoteKnown: isRecord(item.evidence),
      };
    }
  }
  return out;
}

/**
 * 本会话的原典判据：各盘 view 各带自己那一份（后端 `view_for` 挂的
 * `judgment_cards.resolve` 形状），这里按 id 合并成一块。
 *
 * 为什么合并放在前端、裁形状放在后端：形状（原文/出处/同向性/档位）必须与
 * 解读页逐字一致，那只能由 Python 的 `resolve` 定义一次；而"本会话有哪几张盘"
 * 只有报告页知道（`appendix.views` 是所有盘共用的通道，视图函数只看得到自己那一张）。
 * 合并规则刻意做成最笨的一种：按视图顺序拼接、同 id 只留第一份——
 * 与后端 `index_of` 的 `setdefault` 同义，读者看到的条数因此等于
 * `index_of(charts)` 的条数（`tests/test_p541_report_yongshen_and_judgments.py`
 * 用同一规则对账过）。
 */
export function sessionJudgments(views: Record<string, unknown> | undefined): JudgmentRow[] {
  const seen = new Set<string>();
  const out: JudgmentRow[] = [];
  for (const view of Object.values(views ?? {})) {
    if (!isRecord(view)) continue;
    const rows = Array.isArray(view.judgments) ? view.judgments : [];
    for (const row of rows) {
      if (!isRecord(row)) continue;
      const id = str(row.id);
      if (!id || seen.has(id)) continue;
      seen.add(id);
      out.push({
        id,
        claim: str(row.claim) || undefined,
        // 原文一字不改：这里只做「有没有」的判断，不做任何裁剪/截断/换行处理。
        quote: str(row.quote),
        // 我们的读法：与 `quote` 是两件事，原样搬过来，不做拼接、不拿它兜底 quote。
        reading: str(row.reading) || undefined,
        lang: str(row.lang) || undefined,
        source: str(row.source),
        verdict: str(row.verdict),
        grade: str(row.grade) || undefined,
      });
    }
  }
  return out;
}

function normalizeSection(value: unknown): ReportSection | null {
  if (!isRecord(value)) return null;
  const title = str(value.title);
  switch (str(value.id)) {
    case "overview":
      return { id: "overview", title, kind: "table", rows: normalizeRows(value.rows) };
    case "base":
      return { id: "base", title, kind: "blocks", blocks: normalizeBlocks(value.blocks) };
    case "advice":
      return { id: "advice", title, kind: "list", items: normalizeAdvice(value.items) };
    case "cards":
      return {
        id: "cards", title, kind: "cards",
        insight: str(value.insight),
        boundary: strList(value.boundary),
        items: (Array.isArray(value.items) ? value.items : []).filter(isRecord).map((item) => {
          const publicationStatus = str(item.publication_status) || "legacy";
          return {
            title: str(item.title),
            takeaway: str(item.takeaway) || undefined,
            main_claim: str(item.main_claim) || undefined,
            publication_status: publicationStatus,
            unsupported: Boolean(item.unsupported),
            source_claim: publicationStatus === "source" ? (str(item.source_claim) || undefined) : undefined,
            basis: publicationStatus === "inference" ? undefined : (str(item.basis) || undefined),
            basis_line: str(item.basis_line) || undefined,
            observe: str(item.observe),
            scenes: strList(item.scenes),
            tension: str(item.tension) || undefined,
            attempt: str(item.attempt) || undefined,
            reflect: strList(item.reflect),
            tradition: str(item.tradition) || undefined,
            anchors: strList(item.anchors),
            judgments: publicationStatus === "inference" ? [] : strList(item.judgments),
          };
        }),
      };
    case "line":
      return { id: "line", title, kind: "quote", text: str(value.text),
               basis: strList(value.basis), from: str(value.from), note: str(value.note) };
    default:
      return null;                        // 不认识的段直接丢，不猜它想说什么
  }
}

/** 把接口返回的 unknown 收窄成 `ReportPayload`；连顶层都不对就返回 null。 */
export function asReport(value: unknown): ReportPayload | null {
  if (!isRecord(value) || !Array.isArray(value.sections)) return null;
  const meta = isRecord(value.meta) ? value.meta : {};
  const appendix = isRecord(value.appendix) ? value.appendix : {};
  const charts = isRecord(appendix.charts) ? appendix.charts : {};
  const views = isRecord(appendix.views) ? appendix.views : {};
  return {
    meta: {
      session_id: str(meta.session_id),
      generated_at: str(meta.generated_at),
      kinds: strList(meta.kinds),
      has_reading: meta.has_reading === true,
    },
    birth: strList(value.birth),
    sections: value.sections
      .map(normalizeSection)
      .filter((section): section is ReportSection => section !== null),
    appendix: { charts, views },
    judgments: sessionJudgments(views),
    // 原样透传：报告页交给 `selfCheckOf`，与解读页吃的是同一个对象形状。
    // 只认对象；`null`/缺省/坏值一律当"本会话没有这段"（老会话不报错、不画空抽屉）。
    self_check: isRecord(value.self_check) ? (value.self_check as SelfCheckEvent) : null,
    disclaimer: str(value.disclaimer),
    markdown: str(value.markdown),
    messages: typeof value.messages === "number" ? value.messages : 0,
  };
}

/** 按段取，返回带类型的段（缺失即 undefined，调用方决定不渲染）。 */
export function pickSection<T extends ReportSection["id"]>(
  sections: ReportSection[],
  id: T,
): Extract<ReportSection, { id: T }> | undefined {
  return sections.find((section): section is Extract<ReportSection, { id: T }> => section.id === id);
}

/* ── 取数 ─────────────────────────────────────────────────── */

/** 报告取不回来的原因，直接当文案用（不吞成"出错了"）。 */
export class ReportUnavailable extends Error {}

export async function fetchReport(sessionId: string,
                                  signal?: AbortSignal): Promise<ReportPayload> {
  let resp: Response;
  try {
    resp = await fetch(reportJsonUrl(sessionId), {
      signal,
      headers: { Accept: "application/json" },
    });
  } catch (error) {
    if (signal?.aborted) throw error;     // 组件卸载导致的中断，交给调用方静默处理
    throw new ReportUnavailable("连不上后端，报告没取回来。");
  }

  if (resp.status === 404) throw new ReportUnavailable("后端已经没有这个会话，换个会话或重新起一次盘。");
  if (!resp.ok) throw new ReportUnavailable(`后端返回 ${resp.status}，报告没生成成功。`);

  const raw: unknown = await resp.json();
  const report = asReport(raw);
  if (!report) throw new ReportUnavailable("报告结构不对，字段和前端读的对不上。");
  return report;
}
