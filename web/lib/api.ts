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
): Promise<import("./charttypes").ChartOut[]> {
  const resp = await fetch(`${API_BASE}/api/chart`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ slots, kinds }),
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

export function reportUrl(sessionId: string): string {
  return `${API_BASE}/api/session/${sessionId}/report`;
}

/** 同一份报告的结构化版本（四段式），前端按段排版；`reportUrl` 仍是 Markdown 下载。 */
export function reportJsonUrl(sessionId: string): string {
  return `${reportUrl(sessionId)}?format=json`;
}
