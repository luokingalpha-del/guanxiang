/**
 * SSE 客户端：用 fetch + ReadableStream 消费 `text/event-stream`。
 *
 * 为什么不用 EventSource：它只支持 GET，而我们的 `/api/chat` 是 POST（要带会话与文本）。
 *
 * 错误形状统一：`event: error` 与 HTTP 非 2xx 走同一个 `ErrorPayload`，
 * 由后端 `engine/common/errors.py:describe` 生成（code/field/retryable/message/hint）。
 * 前端因此只有一套渲染逻辑，不必区分"流里失败的"和"根本没开流就失败的"。
 */
import { clientId } from "@/lib/client";

export type SseEvent = { type: string; data: unknown };

export type ErrorPayload = {
  code: string;
  field?: string | null;
  retryable?: boolean;
  message: string;
  hint?: string | null;
};

/**
 * 每次请求都带上本机匿名 id（P4 反馈回路）。
 *
 * 放在这一层而不是各个入口里：三个入口（生辰/星座/塔罗）都要带，
 * 分散写会漏一个，而漏掉的那条解读就永远串不进"上次那三条做到了吗"。
 * 拿不到存储（隐私模式）时字段为 undefined，后端按未登录处理。
 */
function withClient(body: unknown): unknown {
  if (!body || typeof body !== "object" || Array.isArray(body)) return body;
  if ("client" in (body as Record<string, unknown>)) return body;
  const id = clientId();
  return id ? { ...(body as Record<string, unknown>), client: id } : body;
}

export async function streamChat(
  url: string,
  body: unknown,
  handlers: {
    onEvent: (event: SseEvent) => void;
    onError?: (error: ErrorPayload) => void;
    onMeta?: (headers: Headers) => void;
    signal?: AbortSignal;
  },
): Promise<void> {
  let resp: Response;
  try {
    resp = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
      body: JSON.stringify(withClient(body)),
      signal: handlers.signal,
    });
  } catch (err) {
    if ((err as Error)?.name === "AbortError") return;
    handlers.onError?.({
      code: "network",
      message: "连不上后端",
      hint: "确认 api 服务已启动（默认 127.0.0.1:8000）",
      retryable: true,
    });
    return;
  }

  if (!resp.ok || !resp.body) {
    let payload: ErrorPayload = {
      code: `http_${resp.status}`,
      message: `请求未完成（HTTP ${resp.status}）`,
      retryable: resp.status >= 500,
    };
    try {
      const parsed = await resp.json();
      payload = {
        code: parsed.code ?? payload.code,
        field: parsed.field ?? null,
        retryable: parsed.retryable ?? payload.retryable,
        // message 优先；detail 是 FastAPI 原生字段，兜底用
        message: parsed.message ?? parsed.detail ?? payload.message,
        hint: parsed.hint ?? null,
      };
    } catch {
      /* 响应不是 JSON，保留状态码兜底 */
    }
    handlers.onError?.(payload);
    return;
  }

  const reader = resp.body.getReader();
  handlers.onMeta?.(resp.headers);
  const decoder = new TextDecoder();
  let buffer = "";
  // 流有没有走到"终止"：`done` 或 `error` 都算。**没有它就会出现"永远在起盘"**——
  // 浏览器侧的读循环正常结束（服务端崩了、代理掐断、进程重启），但界面还在等第一张盘，
  // 计时器一路加到 204s 也不报错（用户实测）。宁可报一条"连接中断"，也不要无声地等。
  let terminal = false;

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    // 帧之间用空行分隔
    let idx: number;
    while ((idx = buffer.indexOf("\n\n")) >= 0) {
      const frame = buffer.slice(0, idx);
      buffer = buffer.slice(idx + 2);
      const parsed = parseFrame(frame);
      if (parsed) {
        if (parsed.type === "done" || parsed.type === "error") terminal = true;
        handlers.onEvent(parsed);
      }
    }
  }

  if (!terminal) {
    handlers.onError?.({
      code: "stream_closed",
      message: "连接中断：后端没说结束就断开了",
      hint: "重试一次；若反复出现，看 api 那边有没有异常日志",
      retryable: true,
    });
  }
}

function parseFrame(frame: string): SseEvent | null {
  let type = "message";
  const dataLines: string[] = [];
  for (const line of frame.split("\n")) {
    if (line.startsWith("event: ")) type = line.slice(7).trim();
    else if (line.startsWith("data: ")) dataLines.push(line.slice(6));
  }
  if (!dataLines.length) return null;
  const raw = dataLines.join("\n");
  try {
    return { type, data: JSON.parse(raw) };
  } catch {
    return { type, data: raw };
  }
}
