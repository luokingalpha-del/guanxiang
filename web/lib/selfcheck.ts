/**
 * 「本篇自检」：整篇级判据（SSE `type=segment, seg=form`）的入口与文案。
 *
 * 为什么单独一层：这条事件**没有正文 delta**。它不描述"某一段写了什么"，
 * 而是回答"整篇能不能扫读、引用站不站得住"——`card:repeated_frame`、
 * `form:identical_card_fields`、`plan:*`、`shape:*`、`insight:jargon`、
 * `quality:internal_language` 那一批（P5-25 / P5-40 / P5-55 / P5-56）。
 * 所以它既不能进 `segments` 的流式正文（那里按 seg 累加 text，form 永远是空串），
 * 也不该退回逐卡："每张卡一条黄条"会让 5 张卡常驻 5 条同样的提醒。
 *
 * `detail` 的形状由后端 `Event.segment` 定死：`list[dict]`，最多 6 条
 * （`engine/orchestrator/events.py` 的 `detail[:6]`）。每条 finding 至少带
 * `kind`（机器码）与 `reason`（人话），有的还带 `detail`（被点出来的原句）。
 *
 * 这里只做**取原文**，不做改写、不截断、不翻译：
 * `reason` 是给维护者看的那句自检结论，读者要看到的是它本来的样子。
 * `kind` 不往界面上放——`form:identical_card_fields` 这类内部 id 不该出现在
 * 面向读者的字里（本轮纪律）。看不清形状的条目直接跳过：宁可少一条，
 * 也不把 JSON 片段拼成一句读不懂的话。
 */

/** 块标题：不带任何内部术语，读者一眼知道这是"这一篇自己的体检结果"。 */
export const SELF_CHECK_TITLE = "本篇自检";

/**
 * 块说明。两件事：① 这些条目在说什么（结构 / 引用）；② 这些字是后端原话。
 * 刻意不写"内容有误"——这批判据全是 advisory，正文照原样保留，
 * 把它们说成"错了"会让读者怀疑整份解读（`degraded` 那条才说降级）。
 */
export const SELF_CHECK_NOTE =
  "这一篇的结构、引用或措辞有几处需要留意。下面照录自检给出的原话，未作改写。";

/** 一条 finding 里可以当"人话"用的字段，按优先级取第一个非空的。 */
const TEXT_KEYS = ["reason", "detail", "message", "text"] as const;

function noteText(item: unknown): string {
  if (typeof item === "string") return item.trim();
  if (!item || typeof item !== "object") return "";
  const row = item as Record<string, unknown>;
  for (const key of TEXT_KEYS) {
    const value = row[key];
    if (typeof value === "string" && value.trim()) return value.trim();
  }
  return "";
}

/**
 * 把 `segment.detail` 收成可渲染的若干行原文。
 *
 * 四种输入都要能吃下（后端换形状时页面不许崩，也不许画出空块）：
 * `undefined` / 字符串 / 对象 / 数组；数组里再混字符串与对象也照收。
 * 返回空数组 ⇒ 调用方不渲染这个块（反证验收：没有 form 事件就没有抽屉）。
 */
export function selfCheckNotes(detail: unknown): string[] {
  const rows = Array.isArray(detail) ? detail : detail == null ? [] : [detail];
  const notes: string[] = [];
  for (const row of rows) {
    const text = noteText(row);
    if (text) notes.push(text);
  }
  return notes;
}

/**
 * `seg=form` 事件的原始数据（后端 `Event.segment` 的 `data`）。
 *
 * 报告页的 `self_check` 与 SSE 那条事件是**同一个形状**（`api/report.py`
 * 原样透传落库事件），所以两页共用 `selfCheckOf` 这一个入口——
 * 各自再写一份解析，迟早会一处认 `reason`、一处只认 `why`。
 */
export interface SelfCheckEvent {
  status?: unknown;
  why?: unknown;
  detail?: unknown;
}

/**
 * 一条 `seg=form` 事件收下来的东西。
 *
 * `why` 只在 `detail` 为空时兜底用：后端 `why` 是 `summarize()`——
 * 最多三条理由用「；」连起来，是有损摘要；有 `detail` 就以 `detail` 为准。
 */
export interface SelfCheck {
  status: string;
  notes: string[];
}

export function selfCheckOf(data: SelfCheckEvent): SelfCheck | null {
  const notes = selfCheckNotes(data.detail);
  if (!notes.length && typeof data.why === "string" && data.why.trim()) {
    notes.push(data.why.trim());
  }
  if (!notes.length) return null;
  return { status: typeof data.status === "string" ? data.status : "warn", notes };
}
