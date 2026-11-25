"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import AnchoredText from "@/components/AnchoredText";
import ChartPanel from "@/components/ChartPanel";
import { reportUrl } from "@/lib/api";
import { READING_URL, type ReadingChart, type ReadingInput, type Suggestion } from "@/lib/reading";
import { streamChat, type ErrorPayload } from "@/lib/sse";

const SEG_LABEL: Record<string, string> = { verdict: "结论", reason: "依据", advice: "建议" };
const KIND_LABEL: Record<string, string> = {
  bazi: "八字", ziwei: "紫微斗数", astro: "西方本命盘", tarot: "塔罗", zodiac: "太阳星座",
};
const MODE_TITLE: Record<string, string> = {
  chart: "三盘合参", zodiac: "太阳星座", tarot: "塔罗开牌",
};
const FOCUS_LABEL: Record<string, string> = {
  overall: "整体", career: "事业", love: "感情", money: "财运", study: "成长",
};

type Segment = { seg: string; text: string; status?: string; why?: string };

/**
 * 结果页：只呈现，不问问题（产品形态是"选择+推荐"，没有输入框）。
 * 数据来自 `POST /api/reading` 的 SSE，逐段浮现。
 */
export default function ReadingView({
  input,
  onReset,
}: {
  input: ReadingInput;
  onReset: () => void;
}) {
  const [charts, setCharts] = useState<ReadingChart[]>([]);
  const [segments, setSegments] = useState<Segment[]>([]);
  const [items, setItems] = useState<Suggestion[]>([]);
  const [notes, setNotes] = useState<string[]>([]);
  const [crisis, setCrisis] = useState<string | null>(null);
  const [errors, setErrors] = useState<ErrorPayload[]>([]);
  const [state, setState] = useState("正在起盘");
  const [degraded, setDegraded] = useState(false);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const started = useRef(false);

  const run = useCallback((signal?: AbortSignal) => streamChat(READING_URL, input, {
    signal,
    onMeta: (headers) => setSessionId(headers.get("x-session-id")),
    onEvent: (event) => {
      const data = event.data ?? {};
      switch (event.type) {
        case "state":
          setState(data.label ?? "");
          break;
        case "chart":
          setCharts((prev) => [...prev, data as ReadingChart]);
          break;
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
          setSegments((prev) => {
            const index = prev.findIndex((item) => item.seg === data.seg);
            const fixed = { seg: data.seg, text: data.text, why: data.why };
            if (index < 0) return [...prev, fixed];
            const next = [...prev];
            next[index] = fixed;
            return next;
          });
          break;
        case "segment":
          setSegments((prev) => prev.map((item) =>
            item.seg === data.seg
              ? { ...item, status: data.status, why: data.why ?? item.why }
              : item));
          break;
        case "suggest":
          setItems(Array.isArray(data) ? data : (data.items ?? []));
          break;
        case "reply":
          if (data.kind === "crisis") setCrisis(data.text);
          else if (data.kind === "note") setNotes((prev) => [...prev, data.text]);
          break;
        case "done":
          setDegraded(!!data.degraded);
          setState("已成盘");
          break;
        case "error":
          // 流里的错误已经是契约形状（code/field/retryable/message/hint）
          setErrors((prev) => [...prev, data as ErrorPayload]);
          setState("失败了");
          break;
        default:
          break;
      }
    },
    onError: (error) => {
      setErrors((prev) => [...prev, error]);
      setState("失败了");
    },
  }), [input]);

  useEffect(() => {
    if (started.current) return;       // 严格模式下 effect 会跑两次，只发一次请求
    started.current = true;
    const controller = new AbortController();
    void run(controller.signal);
    return () => controller.abort();
  }, [run]);

  const retry = () => {
    setErrors([]);
    setSegments([]);
    setCharts([]);
    setItems([]);
    setNotes([]);
    setDegraded(false);
    setState("正在重试");
    void run();
  };

  const loading = !segments.length && !errors.length && !crisis;

  return (
    <div className="py-12">
      <div className="flex flex-wrap items-baseline justify-between gap-4 border-b rule pb-5">
        <div>
          <p className="label">{MODE_TITLE[input.mode] ?? "解读"} · {state}</p>
          <h2 className="mt-3 font-serif text-[1.6rem] tracking-[0.18em]">
            {subtitle(input)}
          </h2>
        </div>
        <div className="flex flex-wrap items-baseline gap-x-6 gap-y-2 text-[11px] tracking-[0.2em]">
          {sessionId && (
            <>
              {/* 新开一页：本页的 SSE 状态留在内存里，不能被导航冲掉 */}
              <a href={`/session/${sessionId}/report`} target="_blank" rel="noreferrer"
                 className="border-b border-[#8f241c]/40 pb-0.5 text-[#8f241c]/85 hover:border-[#8f241c] hover:text-[#8f241c]">
                四段报告 →
              </a>
              <button onClick={() => window.open(reportUrl(sessionId), "_blank")}
                      className="text-ink/40 hover:text-[#8f241c]">
                导出 Markdown
              </button>
            </>
          )}
          <button onClick={onReset} className="text-[#8f241c]/80 hover:text-[#8f241c]">
            重新选择
          </button>
        </div>
      </div>

      {crisis && (
        <div className="rise mt-10 border-l-2 border-[#8f241c] bg-[#8f241c]/[0.04] px-6 py-7">
          <p className="label">先停一下</p>
          <p className="mt-4 whitespace-pre-wrap font-serif text-[1.05rem] leading-[2]">
            {crisis}
          </p>
        </div>
      )}

      {notes.map((note, i) => (
        <p key={i} className="rise mt-6 border-l-2 border-[#8a7442]/60 pl-4 text-[12px] leading-[1.95] text-ink/60">
          {note}
        </p>
      ))}

      {errors.map((error, i) => (
        <div key={i} className="mt-6 border-l-2 border-[#8f241c] pl-4">
          <p className="text-[13px] text-[#8f241c]">{error.message}</p>
          {error.hint && (
            <p className="mt-1.5 text-[12px] leading-relaxed text-ink/55">{error.hint}</p>
          )}
          {error.retryable && (
            <button onClick={retry}
                    className="mt-3 border-b border-[#8f241c]/40 pb-0.5 text-[11px] tracking-[0.2em] text-[#8f241c]/85 hover:border-[#8f241c] hover:text-[#8f241c]">
              重试一次
            </button>
          )}
        </div>
      ))}

      {charts.length > 0 && (
        <section className="mt-12">
          <p className="label mb-1">盘面</p>
          <div className="border-t rule">
            {charts.map((chart) => (
              <div key={chart.kind} className="border-b rule py-5">
                <div className="flex flex-wrap items-baseline gap-x-6 gap-y-2">
                  <span className="w-28 shrink-0 text-[11px] tracking-[0.24em] text-ink/45">
                    {KIND_LABEL[chart.kind] ?? chart.kind}
                  </span>
                  <span className="flex-1 font-mono text-[13px] leading-relaxed text-ink/85">
                    {chart.payload?.cards?.length ? compactDraw(chart) : chart.summary}
                  </span>
                  {chart.kind !== "zodiac" && chart.kind !== "tarot" && (
                    <button
                      onClick={() => setExpanded((prev) => ({ ...prev, [chart.kind]: !prev[chart.kind] }))}
                      className="text-[10.5px] tracking-[0.22em] text-[#8f241c]/70 hover:text-[#8f241c]"
                    >
                      {expanded[chart.kind] ? "收起" : "看盘"}
                    </button>
                  )}
                </div>

                {chart.payload?.cards && chart.payload.cards.length > 0 && (
                  <div className="mt-5 flex flex-wrap gap-4 pl-0 sm:pl-28">
                    {chart.payload.cards.map((card, i) => (
                      <div key={`${card.name}-${i}`}
                           className="w-[104px] border border-[#8a7442]/45 bg-[#fbf7ec] px-2.5 pb-3 pt-2.5 text-center">
                        <span className="num block text-[9px]">
                          {String(i + 1).padStart(2, "0")}
                        </span>
                        {card.position && (
                          <span className="mt-0.5 block text-[9.5px] tracking-[0.16em] text-ink/40">
                            {card.position}
                          </span>
                        )}
                        <span className={`mt-2 block font-serif text-[14px] leading-[1.45] tracking-[0.06em] ${
                          card.reversed ? "text-[#8f241c]" : ""
                        }`}>
                          {card.reversed ? "↓ " : ""}{card.name}
                        </span>
                        <span className="mt-1 block text-[9.5px] tracking-[0.2em] text-[#8f241c]">
                          {card.reversed ? "逆位" : "正位"}
                          {card.is_major ? " · 大牌" : ""}
                        </span>
                      </div>
                    ))}
                  </div>
                )}

                {chart.payload?.traits && chart.payload.traits.length > 0 && (
                  <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-2 pl-0 sm:pl-28">
                    {chart.payload.traits.map((trait) => (
                      <span key={trait} className="text-[12px] text-ink/60">
                        · {trait}
                      </span>
                    ))}
                  </div>
                )}

                {expanded[chart.kind] && (
                  <div className="mt-5 pl-0 sm:pl-28">
                    <ChartPanel kind={chart.kind}
                                slots={(input.slots ?? null) as Record<string, unknown> | null} />
                  </div>
                )}
              </div>
            ))}
          </div>
        </section>
      )}

      {segments.map((item) => {
        if (item.seg === "advice" && items.length > 0) return null;   // 建议已结构化，不重复
        const isVerdict = item.seg === "verdict";
        return (
          <section key={item.seg} className="rise mt-12">
            <p className="label">
              {SEG_LABEL[item.seg] ?? item.seg}
              {item.status === "warn" && (
                <span className="text-[10px] text-ink/35">· 自检未过，原样保留</span>
              )}
            </p>
            {isVerdict ? (
              <p className="mt-5 max-w-3xl whitespace-pre-wrap border-l-[3px] border-[#8f241c] pl-6 font-serif text-[1.5rem] leading-[1.9] tracking-[0.02em]">
                <AnchoredText text={item.text} />
              </p>
            ) : (
              <p className="mt-4 max-w-3xl whitespace-pre-wrap border-l border-[#8a7442]/45 pl-5 text-[14px] leading-[2] text-ink/80">
                <AnchoredText text={item.text} />
              </p>
            )}
            {item.why && item.status === "warn" && (
              <p className="mt-2 pl-5 text-[11px] text-ink/30">未通过项：{item.why}</p>
            )}
          </section>
        );
      })}

      {items.length > 0 && (
        <section className="rise mt-14">
          <p className="label mb-1">可以做的事</p>
          <ol className="border-t rule">
            {items.map((item, i) => (
              <li key={i} className="grid grid-cols-[auto_1fr] gap-x-5 border-b rule py-6">
                <span className="num pt-1">{String(i + 1).padStart(2, "0")}</span>
                <div>
                  <p className="text-[14.5px] leading-[1.95]">
                    <span className="when mr-2">{item.when}</span>
                    {item.do}
                  </p>
                  <p className="mt-2 text-[11.5px] leading-relaxed text-ink/45">
                    自检：{item.verify}
                  </p>
                </div>
              </li>
            ))}
          </ol>
        </section>
      )}

      {loading && (
        <div className="flex items-center gap-3 py-16 text-[12px] tracking-[0.2em] text-ink/40">
          <span className="inline-block h-1.5 w-1.5 animate-pulse rounded-full bg-[#8f241c]" />
          正在推演，逐段给出…
        </div>
      )}

      {degraded && (
        <p className="mt-8 text-[11px] leading-relaxed text-ink/35">
          本次有段落没通过自检，已按原样保留并标注——宁可见瑕疵，也不给空话。
        </p>
      )}

      <p className="mt-14 border-t rule pt-5 text-[11px] leading-[1.95] text-ink/35">
        盘面由程序计算，语言由模型组织；结果用于自我梳理，不预测必然发生的事。
      </p>
    </div>
  );
}

function compactDraw(chart: ReadingChart): string {
  const spread = chart.payload?.spread_name
    || ({ single: "单张", three: "三张" } as Record<string, string>)[chart.payload?.spread ?? ""]
    || chart.payload?.spread
    || "";
  const time = chart.payload?.time_factor ? ` · ${chart.payload.time_factor}` : "";
  return `${spread} · seed ${chart.payload?.seed}${time}`;
}

function subtitle(input: ReadingInput): string {
  const slots = (input.slots ?? {}) as Record<string, unknown>;
  const parts: string[] = [];
  if (input.mode === "tarot") {
    const question = (input.question ?? "").trim();
    if (question) parts.push(question.length > 26 ? `${question.slice(0, 26)}…` : question);
    parts.push(input.spread === "single" ? "单张" : "三张");
  } else if (input.mode === "zodiac") {
    if (input.zodiac_sign) parts.push(`${input.zodiac_sign}座`);
  } else {
    if (slots.birth_date) parts.push(String(slots.birth_date));
    if (slots.hour !== null && slots.hour !== undefined) {
      parts.push(`${String(slots.hour).padStart(2, "0")}:${String(slots.minute ?? 0).padStart(2, "0")}`);
    } else {
      parts.push("时辰未知");
    }
  }
  parts.push(FOCUS_LABEL[input.focus] ?? "整体");
  return parts.join(" · ");
}
