"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import AnchoredText from "@/components/AnchoredText";
import { API_BASE } from "@/lib/api";
import { streamChat, type ErrorPayload } from "@/lib/sse";
import type { Slots } from "@/lib/synastry";

/**
 * 合盘解读：模型写的那三段，逐句挂 `[合盘.…]` 锚点。
 *
 * 三处刻意的设计：
 *
 * 1. **这里是可选的**，不是自动生成。合盘的确定性部分（差异表、相位表）已经
 *    能独立成页；解读是"再请一个人把表读给你听"，做不做由用户决定。
 * 2. **降级要说出来**。段级闸门没过（锚点值错、写了关系结论）时后端会带
 *    `degraded`，这里显式标出来——用户有权利知道这段没通过自检。
 * 3. **关系结论不在这里兜底**。前端不做"把违禁词抹掉"这种事：
 *    抹掉之后用户看到的是一段没被校验过的文字，比看到"这段没通过"更糟。
 */

const READING_URL = `${API_BASE}/api/synastry/reading`;

const SEG_LABEL: Record<string, string> = { verdict: "结论", reason: "依据", advice: "建议" };
const SEG_ORDER = ["verdict", "reason", "advice"];

type Segment = { seg: string; text: string; status?: string; why?: string };

export default function SynastryReading({ a, b, labels }: {
  a: Slots;
  b: Slots;
  labels: [string, string];
}) {
  const [segments, setSegments] = useState<Segment[]>([]);
  const [running, setRunning] = useState(false);
  const [done, setDone] = useState(false);
  const [degraded, setDegraded] = useState(false);
  const [error, setError] = useState<ErrorPayload | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => () => abortRef.current?.abort(), []);

  const run = useCallback(() => {
    const controller = new AbortController();
    abortRef.current = controller;
    setRunning(true);
    setDone(false);
    setDegraded(false);
    setError(null);
    setSegments([]);

    void streamChat(READING_URL, { a, b, labels, focus: "overall" }, {
      signal: controller.signal,
      onEvent: (event) => {
        const raw = event.data ?? {};
        const data = asSynastryEventData(raw);
        switch (event.type) {
          case "delta":
            setSegments((prev) => {
              const index = prev.findIndex((item) => item.seg === data.seg);
              if (index < 0) return [...prev, { seg: data.seg, text: data.text }];
              const next = [...prev];
              next[index] = { ...next[index], text: next[index].text + data.text };
              return next;
            });
            break;
          case "corrected":
            setSegments((prev) => prev.map((item) =>
              item.seg === data.seg ? { ...item, text: data.text, why: data.why } : item));
            break;
          case "segment":
            setSegments((prev) => prev.map((item) =>
              item.seg === data.seg
                ? { ...item, status: data.status, why: data.why ?? item.why }
                : item));
            break;
          case "done":
            setDegraded(Boolean(data.degraded));
            setDone(true);
            setRunning(false);
            break;
          case "error":
            setError(raw as ErrorPayload);
            setRunning(false);
            break;
          default:
            break;
        }
      },
      onError: (payload) => {
        setError(payload);
        setRunning(false);
      },
    });
  }, [a, b, labels]);

  const ordered = SEG_ORDER
    .map((seg) => segments.find((item) => item.seg === seg))
    .filter((item): item is Segment => Boolean(item));

  return (
    <section className="border-t rule pt-7">
      <div className="mb-4 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
        <h3 className="text-[13px] tracking-[0.26em] text-ink/80">解读</h3>
        <span className="text-[10.5px] leading-relaxed text-ink/30">
          这一段是模型写的，每句都挂 <span className="text-[#8f241c]/60">合</span> 号夹注；
          点开夹注可以回到上面的表核对
        </span>
      </div>

      {segments.length === 0 && !running && !error && (
        <div>
          <p className="max-w-[46rem] text-[12.5px] leading-[2] text-ink/45">
            上面的表是算出来的；这里请模型把它读成三段话：一句结论、几句依据、几条建议。
            解读不改变盘面——它对不上任何一行，就会在自检里被退回重写。
          </p>
          <button onClick={run}
                  className="mt-4 border-b border-[#8f241c]/40 pb-1 text-[12.5px] tracking-[0.2em] text-[#8f241c] transition-colors hover:border-[#8f241c]">
            生成解读 →
          </button>
        </div>
      )}

      {(running || segments.length > 0) && (
        <div className="space-y-7">
          {ordered.map((item) => (
            <div key={item.seg}>
              <p className="mb-2 flex items-baseline gap-3 text-[11px] tracking-[0.2em] text-ink/35">
                {SEG_LABEL[item.seg] ?? item.seg}
                {item.status === "warn" && (
                  <span className="text-[10px] tracking-normal text-[#8f241c]/70">
                    未通过自检{item.why ? `：${item.why}` : ""}
                  </span>
                )}
                {item.status === "ok" && (
                  <span className="text-[10px] tracking-normal text-ink/25">已核对</span>
                )}
              </p>
              <p className="whitespace-pre-wrap text-[13.5px] leading-[2.05] text-ink/80">
                <AnchoredText text={item.text} />
              </p>
            </div>
          ))}
          {running && <p className="text-[11px] tracking-[0.18em] text-ink/30">生成中……</p>}
        </div>
      )}

      {error && (
        <p className="mt-3 border-l-2 border-[#8f241c] pl-4 text-[12px] leading-relaxed text-[#8f241c]">
          {error.message}
          {error.hint ? `　${error.hint}` : ""}
        </p>
      )}

      {done && (
        <p className="mt-4 text-[11px] leading-[1.9] text-ink/35">
          {degraded
            ? "这一段有段落没通过自检：上面标了原因的那几段，请以下面的表为准，不要以文字为准。"
            : "三段都通过了自检：锚点值、建议格式、不写关系结论，逐条核过。"}
        </p>
      )}
    </section>
  );
}

type SynastryEventData = {
  seg: string;
  text: string;
  why?: string;
  status?: string;
  degraded?: boolean;
};

function asSynastryEventData(value: unknown): SynastryEventData {
  return (value ?? {}) as SynastryEventData;
}