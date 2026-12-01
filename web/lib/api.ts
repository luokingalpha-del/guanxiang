/**
 * API 客户端与类型。
 *
 * M1 手写类型；接上 `openapi-typescript` 之后这份类型由后端的 Pydantic 模型生成，
 * 两端不再各写一份（见 docs/10 §11.2）。
 */
export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE ?? "http://127.0.0.1:8000";

export type ChartKind = "bazi" | "ziwei" | "astro" | "tarot";

export interface Suggestion {
  when: string;
  do: string;
  verify: string;
}

export interface ChartCard {
  kind: ChartKind;
  summary: string;
  anchors?: string[];
}

export interface SessionOut {
  id: string;
  state: string;
  slots: Record<string, unknown>;
  charts: string[];
  domain: string | null;
}

export async function createSession(): Promise<SessionOut> {
  const resp = await fetch(`${API_BASE}/api/session`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({}),
  });
  if (!resp.ok) throw new Error(`create session failed: ${resp.status}`);
  return resp.json();
}

export async function fetchSession(id: string): Promise<SessionOut | null> {
  const resp = await fetch(`${API_BASE}/api/session/${id}`);
  if (resp.status === 404) return null;
  if (!resp.ok) throw new Error(`fetch session failed: ${resp.status}`);
  return resp.json();
}

export interface DrawOut {
  seed: number;
  time_factor: string;
  spread: string;
  question: string;
  cards: { name?: string; reversed?: boolean }[];
  reproduce_url: string;
}

export async function fetchDraw(seed: number, spread: string, timeFactor: string,
                                question: string): Promise<DrawOut> {
  const q = new URLSearchParams({ spread, time_factor: timeFactor, question });
  const resp = await fetch(`${API_BASE}/api/draw/${seed}?${q.toString()}`);
  if (!resp.ok) throw new Error(`draw reproduce failed: ${resp.status}`);
  return resp.json();
}

export const CHAT_URL = `${API_BASE}/api/chat`;

export async function fetchCharts(
  slots: Record<string, unknown>,
  kinds: string[],
  /** 防抖排盘用：改了输入就把上一次请求掐掉，免得旧结果盖住新结果 */
  signal?: AbortSignal,
  /**
   * 宫干飞化（飞星派图层）。**默认 false**：这一层与三合派「生年四化」是两套读法，
   * 默认打开就是混派，还会改变默认响应（后端测试逐字节钉着）。
   */
  flying = false,
): Promise<import("./charttypes").ChartOut[]> {
  const query = flying ? "?flying=1" : "";
  const resp = await fetch(`${API_BASE}/api/chart${query}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ slots, kinds }),
    signal,
  });
  if (!resp.ok) {
    let detail = `排盘失败（HTTP ${resp.status}）`;
    try {
      const body = await resp.json();
      detail = body.detail || body.message || detail;
    } catch {
      /* 响应不是 JSON */
    }
    throw new Error(detail);
  }
  return resp.json();
}

export interface FollowupOut {
  answer: string;
  question: string;
  anchor_errors: string[];
}

/** 追问：同一张盘的第二句话（2–4 句，不分三段）。 */
export async function askFollowup(sessionId: string,
                                  question: string): Promise<FollowupOut> {
  const resp = await fetch(`${API_BASE}/api/followup`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ session_id: sessionId, question }),
  });
  if (!resp.ok) {
    let detail = `追问失败（HTTP ${resp.status}）`;
    try {
      const body = await resp.json();
      detail = body.detail || body.message || detail;
    } catch {
      /* 响应不是 JSON */
    }
    throw new Error(detail);
  }
  return resp.json();
}

export function reportUrl(sessionId: string): string {
  return `${API_BASE}/api/session/${sessionId}/report`;
}

/** 同一份报告的结构化版本（四段式），前端按段排版；`reportUrl` 仍是 Markdown 下载。 */
export function reportJsonUrl(sessionId: string): string {
  return `${reportUrl(sessionId)}?format=json`;
}

/** 建议落地三态。只回答"做没做"，不回答"准不准"（准不准没有外部真值）。 */
export type Verdict = "done" | "partial" | "not_done";

export const VERDICT_LABEL: Record<Verdict, string> = {
  done: "做到了",
  partial: "做了一部分",
  not_done: "没做",
};

export interface FeedbackMark {
  verdict: Verdict;
  note?: string | null;
  updated_at?: string | null;
}

export interface CarryoverAdvice {
  index: number;
  when: string;
  do: string;
  verify: string;
  verdict: Verdict | null;
  note: string | null;
}

export interface Carryover {
  has_data: boolean;
  summary: {
    sessions: number;
    rated_items: number;
    has_data: boolean;
    by_focus: Record<string, { rated: number; done: number; partial: number;
                               not_done: number; done_rate: number | null }>;
  };
  last_session: { session_id: string; focus: string; created_at: string } | null;
  advice: CarryoverAdvice[];
  next_focus: string;
  ranking: { focus: string; label: string; reason: string }[];
}

/** 记一条反馈；重复提交同一 index 会覆盖（人会改答案）。 */
export async function postFeedback(
  sessionId: string,
  itemIndex: number,
  verdict: Verdict,
  client: string | null,
): Promise<FeedbackMark> {
  const resp = await fetch(`${API_BASE}/api/feedback`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ session_id: sessionId, item_index: itemIndex,
                           verdict, client: client ?? undefined }),
  });
  if (!resp.ok) {
    const body = await resp.json().catch(() => ({}));
    throw new Error(body.message ?? `提交失败（${resp.status}）`);
  }
  const data = await resp.json();
  return { verdict: data.verdict, note: data.note, updated_at: data.updated_at };
}

/** 某个会话已有的反馈标记（刷新后恢复按钮状态）。 */
export async function fetchFeedback(
  sessionId: string,
): Promise<Record<string, FeedbackMark>> {
  const resp = await fetch(`${API_BASE}/api/session/${sessionId}/feedback`);
  if (!resp.ok) return {};                       // 标记取不到不该挡住报告
  const data = await resp.json().catch(() => ({}));
  return (data.marks ?? {}) as Record<string, FeedbackMark>;
}

/** 「承接上次」：上次的建议 + 标记 + 这次先看哪块。没有历史时 `has_data=false`。 */
export async function fetchCarryover(client: string): Promise<Carryover | null> {
  const resp = await fetch(
    `${API_BASE}/api/carryover?client=${encodeURIComponent(client)}`);
  if (!resp.ok) return null;
  return resp.json();
}
