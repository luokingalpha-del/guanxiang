/**
 * 最近的记录（P2-5.1）——只存在浏览器本地。
 *
 * 为什么不做后端 `GET /api/sessions`（方案里原本写了，我否决）：
 * 现在没有账号体系，`session id` 本身就是唯一凭据。一旦提供"列出全部会话"的接口，
 * 任何够得到 API 的人都能枚举出所有生辰与报告链接——把一个需要猜 ID 的东西
 * 变成公开清单。历史记录要解决的问题（翻回上次的盘）用 localStorage 就能解决，
 * 代价是换浏览器/清缓存会丢；那也比新增这个暴露面划算。
 * 等将来有账号了，服务端列表应该按账号过滤，而不是"全部"。
 *
 * 存的东西：会话 id、时间、一行摘要、完整的输入参数。
 * 存输入参数是为了「再看一次」能直接重跑，不用重填生日。
 */
import type { ReadingInput } from "@/lib/reading";
import { subtitle } from "@/lib/reading";

const KEY = "guanxiang.history.v1";
const LIMIT = 20;

export interface HistoryItem {
  sessionId: string;
  /** ISO 时间串（本地时区无关，展示时再格式化） */
  at: string;
  /** 一行摘要，写时定稿：以后改了 subtitle 也不会让旧记录变样 */
  label: string;
  input: ReadingInput;
}

function storage(): Storage | null {
  // SSR 阶段没有 window；隐私模式下 localStorage 也可能直接抛异常
  try {
    if (typeof window === "undefined") return null;
    return window.localStorage;
  } catch {
    return null;
  }
}

export function loadHistory(): HistoryItem[] {
  const store = storage();
  if (!store) return [];
  try {
    const raw = store.getItem(KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed
      .filter((item): item is HistoryItem =>
        Boolean(item) && typeof item.sessionId === "string" && item.input?.mode)
      .slice(0, LIMIT);
  } catch {
    return [];
  }
}

export function remember(sessionId: string, input: ReadingInput): void {
  const store = storage();
  if (!store || !sessionId) return;
  const entry: HistoryItem = {
    sessionId,
    at: new Date().toISOString(),
    label: subtitle(input),
    input,
  };
  // 按 sessionId 去重：同一轮解读（含重试）只留一条，时间刷新为最新
  const rest = loadHistory().filter((item) => item.sessionId !== sessionId);
  try {
    store.setItem(KEY, JSON.stringify([entry, ...rest].slice(0, LIMIT)));
  } catch {
    /* 配额满或隐私模式：记不住就算了，不能因此打断解读 */
  }
}

export function forget(sessionId: string): void {
  const store = storage();
  if (!store) return;
  try {
    store.setItem(KEY, JSON.stringify(
      loadHistory().filter((item) => item.sessionId !== sessionId)));
  } catch {
    /* 同上 */
  }
}

export function clearHistory(): void {
  const store = storage();
  if (!store) return;
  try {
    store.removeItem(KEY);
  } catch {
    /* 同上 */
  }
}

/** 列表里显示的时间：今天只给时:分，更早给月-日 */
export function whenLabel(iso: string, now: Date = new Date()): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  const sameDay = date.toDateString() === now.toDateString();
  const hh = String(date.getHours()).padStart(2, "0");
  const mm = String(date.getMinutes()).padStart(2, "0");
  if (sameDay) return `今天 ${hh}:${mm}`;
  return `${date.getMonth() + 1} 月 ${date.getDate()} 日 ${hh}:${mm}`;
}