/**
 * SSE 客户端：用 fetch + ReadableStream 消费 `text/event-stream`。
 *
 * 为什么不用 EventSource：它只支持 GET，而我们的 `/api/chat` 是 POST（要带会话与文本）。
 */
export type SseEvent = { type: string; data: any };

export async function streamChat(
  url: string,
  body: unknown,
  handlers: {
    onEvent: (event: SseEvent) => void;
    onError?: (message: string) => void;
    onMeta?: (headers: Headers) => void;
    signal?: AbortSignal;
  },
): Promise<void> {
  let resp: Response;
  try {
    resp = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
      body: JSON.stringify(body),
      signal: handlers.signal,
    });
  } catch (err) {
    handlers.onError?.("连不上后端，确认 api 服务已启动");
    return;
  }

  if (!resp.ok || !resp.body) {
    let detail = `HTTP ${resp.status}`;
    try {
      const parsed = await resp.json();
      detail = parsed.message || parsed.detail || detail;
    } catch {
      /* 响应不是 JSON，保留状态码 */
    }
    handlers.onError?.(detail);
    return;
  }

  const reader = resp.body.getReader();
  handlers.onMeta?.(resp.headers);
  const decoder = new TextDecoder();
  let buffer = "";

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
      if (parsed) handlers.onEvent(parsed);
    }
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
