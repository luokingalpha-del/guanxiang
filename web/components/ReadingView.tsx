"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import AnchoredText from "@/components/AnchoredText";
import FollowUp from "@/components/FollowUp";
import SubjectCardView from "@/components/SubjectCard";
import GuaSubjectCard from "@/components/GuaSubjectCard";
import GuaCastCard from "@/components/GuaCastCard";
import RawFolds from "@/components/RawFolds";
import SelfCheckFold from "@/components/SelfCheckFold";
import TimeWindow from "@/components/TimeWindow";
import ThemeCards, { type Depth } from "@/components/ThemeCards";
import ReadingOverview from "@/components/ReadingOverview";
import StructuredReason from "@/components/StructuredReason";
import ChartPanel from "@/components/ChartPanel";
import ZodiacPanel from "@/components/ZodiacPanel";
import TarotSpread from "@/components/TarotSpread";
import { reportUrl } from "@/lib/api";
import type { TarotView } from "@/lib/charttypes";
import { remember } from "@/lib/history";
import { FOCUS_LABEL, READING_URL, subtitle, type GuaSubject, type ReadingCard,
         type ReadingChart, type ReadingInput, type SubjectCard as SubjectCardData,
         type Suggestion } from "@/lib/reading";
import { knowledgeIndex } from "@/lib/report";
import { selfCheckOf, type SelfCheck } from "@/lib/selfcheck";
import { streamChat, type ErrorPayload } from "@/lib/sse";
import { themeOf, useTheme } from "@/lib/theme";

// 三段正文的栏目标签。整篇级判据（`seg=form`）**不在这里**：
// 它没有正文可贴，落点是页脚的「本篇自检」折叠块（`SelfCheckFold`）。
const SEG_LABEL: Record<string, string> = {
  verdict: "结论",
  reason: "依据",
  advice: "建议",
};
const KIND_LABEL: Record<string, string> = {
  bazi: "八字", ziwei: "紫微斗数", astro: "西方本命盘", tarot: "塔罗", zodiac: "太阳星座",
  gua: "卦象",
};
const MODE_TITLE: Record<string, string> = {
  chart: "三盘合参", zodiac: "太阳星座", tarot: "塔罗开牌", gua: "梅花起卦",
};

type Segment = { seg: string; text: string; status?: string; why?: string };

/** 等待阶段：盘面在算 → 解读在写 → 收尾。顺序来自后端的 state/chart/delta 事件。 */
type Phase = "charts" | "writing" | "done" | "failed";

const PROGRESS: [Phase, string][] = [
  ["charts", "排盘"],
  ["writing", "解读"],
  ["done", "成篇"],
];

/** 卦的等待阶段不叫"排盘"：起卦是取数，不是排一张盘。 */
const GUA_PROGRESS: [Phase, string][] = [
  ["charts", "起卦"],
  ["writing", "解读"],
  ["done", "成篇"],
];

const PHASE_ORDER: Record<Phase, number> = { charts: 0, writing: 1, done: 2, failed: 3 };

function phaseAtLeast(current: Phase, target: Phase): boolean {
  if (current === "failed") return false;
  return PHASE_ORDER[current] >= PHASE_ORDER[target];
}

/**
 * 写剪贴板。两条路：
 * 1. `navigator.clipboard`——正路，但页面没有焦点时会抛 NotAllowedError；
 * 2. 隐藏 textarea + `execCommand("copy")`——旧接口，只在前者失败时兜底。
 * 返回 false 就如实告诉用户"复制失败"，绝不假装成功。
 */
async function writeClipboard(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    /* 落到下面的兜底 */
  }
  try {
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.top = "-1000px";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(area);
    return ok;
  } catch {
    return false;
  }
}

/**
 * 结果页：只呈现，不问问题（产品形态是"选择+推荐"，没有输入框）。
 * 数据来自 `POST /api/reading` 的 SSE，逐段浮现。
 */
export default function ReadingView({
  input,
  onReset,
  onEdit,
}: {
  input: ReadingInput;
  onReset: () => void;
  /** 带着已填内容回到入口（出生地写错时用） */
  onEdit?: () => void;
}) {
  const [charts, setCharts] = useState<ReadingChart[]>([]);
  // 主题（P0）：命盘/卦=纸本，星座/塔罗=夜底。只换 token，不换组件。
  useTheme(themeOf(input.mode));
  // 主题卡（docs/46）：一张卡一个事件，卡片写完就渲染，不等整篇
  const [cards, setCards] = useState<ReadingCard[]>([]);
  const [boundary, setBoundary] = useState<string[]>([]);
  // 确认卡有两种：出生信息卡（chart）与起卦声明卡（gua）。字段完全不同，
  // 所以各存一份取值、各画一个组件，靠 `system` 字段区分——混在一张卡上
  // 「起卦时间」会和「出生时间」互相冒充。
  const [subject, setSubject] = useState<SubjectCardData | GuaSubject | null>(null);
  // 简洁 / 标准 / 专业：只改展开程度，不改内容
  const [depth, setDepth] = useState<Depth>("standard");
  const [segments, setSegments] = useState<Segment[]>([]);
  // 整篇自检（`seg=form`）：**没有正文 delta**，是一条独立的检查结果，
  // 所以不进 `segments`（那里按 seg 累加 text，form 永远是空串），单独存。
  const [selfCheck, setSelfCheck] = useState<SelfCheck | null>(null);
  const [items, setItems] = useState<Suggestion[]>([]);
  const [notes, setNotes] = useState<string[]>([]);
  const [crisis, setCrisis] = useState<string | null>(null);
  const [errors, setErrors] = useState<ErrorPayload[]>([]);
  const [state, setState] = useState(input.mode === "gua" ? "正在起卦" : "正在起盘");
  const [degraded, setDegraded] = useState(false);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<Record<string, boolean>>(
    input.mode === "zodiac" ? { zodiac: true } : {},
  );
  const birthReading = input.mode === "chart";
  const compactChartClass: Partial<Record<string, string>> = {
    bazi: birthReading && !expanded.bazi ? "hidden lg:block" : undefined,
    ziwei: birthReading && !expanded.ziwei ? "hidden md:block" : undefined,
  };
  // 换个方向再看：同一份输入换 focus 重发一次即可。
  // 排盘实测只要 43 ms（_tools/probe_chart_speed.py），所以不为此在后端存"盘面复用"——
  // 真正省的是用户不用回入口重填一遍生日，不是省那几十毫秒。
  const [activeFocus, setActiveFocus] = useState<ReadingInput["focus"]>(input.focus);
  const [copied, setCopied] = useState<string | null>(null);
  // 等待可见（4.1）：用户不知道 47 秒是慢还是卡死，所以把阶段与秒数摆出来
  const [phase, setPhase] = useState<Phase>("charts");
  const [finished, setFinished] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const startedAt = useRef(Date.now());
  // 流式回调里读不到最新的 state，所以会话 id 另外存一份 ref
  const sessionRef = useRef<string | null>(null);

  // 起卦（gua）走同一套事件流，只是：盘面只有一张卦象卡、确认卡换成起卦声明、
  // 没有"换个方向再看"（一卦一事，换个方向就等于换一卦）。
  const guaMode = input.mode === "gua";
  const guaSubject = subject && (subject as GuaSubject).system === "gua"
    ? (subject as GuaSubject) : null;
  const birthSubject = guaSubject ? null : (subject as SubjectCardData | null);
  const progress = guaMode ? GUA_PROGRESS : PROGRESS;

  useEffect(() => {
    if (finished) return;
    const timer = setInterval(
      () => setElapsed(Math.round((Date.now() - startedAt.current) / 1000)), 1000);
    return () => clearInterval(timer);
  }, [finished]);

  const run = useCallback((body: ReadingInput, signal?: AbortSignal) => streamChat(READING_URL, body, {
    signal,
    onMeta: (headers) => {
      sessionRef.current = headers.get("x-session-id");
      setSessionId(sessionRef.current);
    },
    onEvent: (event) => {
      const data = event.data ?? {};
      switch (event.type) {
        case "state":
          setState(data.label ?? "");
          // 盘面已经到齐、状态说"正在解读"时，把阶段推到"解读"——
          // 否则阶段会一直停在"排盘"，用户看到的是"排盘 204 秒"（实测）。
          if (charts.length > 0) setPhase((prev) => (prev === "charts" ? "writing" : prev));
          break;
        case "chart":
          // 按 kind 覆盖而不是追加：换方向重看时盘面相同，追加会造成重复 key 与闪一下
          setCharts((prev) => {
            const incoming = data as ReadingChart;
            const index = prev.findIndex((item) => item.kind === incoming.kind);
            if (index < 0) return [...prev, incoming];
            const next = [...prev];
            next[index] = incoming;
            return next;
          });
          break;
        case "delta":
          setPhase((prev) => (prev === "charts" ? "writing" : prev));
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
          // `seg=form` 先接走：它从来没有 `delta` 事件，走下面那次 `prev.map`
          // （只更新**已存在**的段）会被静默丢掉——P5-56 盘查出来的就是这个：
          // 整篇级判据全在 SSE 里，界面上是 0。form 自己一条事件一条结论，
          // 收进独立状态，由页脚的 `SelfCheckFold` 画。
          if (data.seg === "form") {
            setSelfCheck(selfCheckOf(data));
            break;
          }
          setSegments((prev) => prev.map((item) =>
            item.seg === data.seg
              ? { ...item, status: data.status, why: data.why ?? item.why }
              : item));
          break;
        case "suggest":
          setItems(Array.isArray(data) ? data : (data.items ?? []));
          break;
        case "subject":
          setSubject(data as SubjectCardData | GuaSubject);
          break;
        case "card":
          // 按 index 覆盖：换方向重看时同一张卡会重发，追加会重复
          setCards((prev) => {
            const incoming = data as ReadingCard;
            const index = prev.findIndex((item) => item.index === incoming.index);
            if (index < 0) return [...prev, incoming];
            const next = [...prev];
            next[index] = incoming;
            return next;
          });
          setPhase((prev) => (prev === "charts" ? "writing" : prev));
          break;
        case "boundary":
          setBoundary((data.items ?? []) as string[]);
          break;
        case "reply":
          if (data.kind === "crisis") setCrisis(data.text);
          else if (data.kind === "note") setNotes((prev) => [...prev, data.text]);
          break;
        case "done":
          setDegraded(!!data.degraded);
          setState(input.mode === "gua" ? "已成卦" : "已成盘");
          setFinished(true);
          setPhase("done");
          // 成篇才记进历史：失败/中断的那些没有报告可回看
          if (sessionRef.current) remember(sessionRef.current, body);
          break;
        case "error":
          // 流里的错误已经是契约形状（code/field/retryable/message/hint）
          setErrors((prev) => [...prev, data as ErrorPayload]);
          setState("失败了");
          setFinished(true);
          setPhase("failed");
          break;
        default:
          break;
      }
    },
    onError: (error) => {
      setErrors((prev) => [...prev, error]);
      setState("失败了");
      setFinished(true);
      setPhase("failed");
    },
  }), []);

  useEffect(() => {
    // **不要**用 `started` ref 挡第二次 effect：React 18 严格模式的顺序是
    // 「effect → cleanup（abort）→ effect」，挡了第二次，等于把唯一一次请求掐死。
    // 真实现场：浏览器发完 CORS 预检（OPTIONS 200）就再没发出 POST，
    // 界面一直停在「排盘」等到 204 秒（用户实测，服务端日志里能看到 OPTIONS 之后什么都没有）。
    // 正确做法是让 effect 重跑一次：第一次被 cleanup 取消，第二次正常跑。
    const controller = new AbortController();
    void run(input, controller.signal);
    return () => controller.abort();
  }, [run, input]);

  /** 清掉上一轮解读（盘面留着：换方向时盘是同一张） */
  const resetReading = () => {
    setErrors([]);
    setSegments([]);
    setSelfCheck(null);
    setItems([]);
    setNotes([]);
    setDegraded(false);
    setFinished(false);
    setPhase("charts");
    setElapsed(0);
    startedAt.current = Date.now();
  };

  const retry = () => {
    resetReading();
    setState("正在重试");
    void run({ ...input, focus: activeFocus });
  };

  const switchFocus = (focus: ReadingInput["focus"]) => {
    if (focus === activeFocus || !finished) return;
    setActiveFocus(focus);
    resetReading();
    setState("正在解读");
    void run({ ...input, focus });
  };

  /** 复制成纯文本：贴进备忘录就能用，不带 Markdown 记号 */
  const put = async (text: string, key: string) => {
    const ok = await writeClipboard(text);
    setCopied(ok ? key : "failed");
    if (ok) setTimeout(() => setCopied((prev) => (prev === key ? null : prev)), 1800);
  };
  const copyOne = (item: Suggestion, index: number) =>
    put(`${item.when}：${item.do}` + (item.why ? `\n因为：${item.why}` : "")
        + `\n自检：${item.verify}`, `item-${index}`);
  const copyAll = (list: Suggestion[]) =>
    put(list.map((item, i) => `${i + 1}. ${item.when}：${item.do}`
                                 + (item.why ? `\n   因为：${item.why}` : "")
                                 + `\n   自检：${item.verify}`).join("\n"), "all");

  // 知识库索引：正文里的 `[KB.<id>]` 要显示成读法（带失效条件），否则用户看到一串机器 id。
  // 条目随盘面卡一起来（`payload.knowledge`，实测 2–3 条），不额外请求。
  const kb = knowledgeIndex(
    Object.fromEntries(charts.map((chart) => [chart.kind, { knowledge: chart.payload?.knowledge }])),
  );

  const segmentOf = (name: string) => segments.find((item) => item.seg === name);

  const renderSegment = (item?: Segment, hide = false) => {
    if (!item || hide) return null;
    const isVerdict = item.seg === "verdict";
    // 「依据：…」行从正文里拆出来（P1-8）：它占 1–3 行，混在正文里像附录，
    // 读者扫到那儿就断了。拆出来放进折叠块，正文只留"说了什么"。
    //
    // 流式时还要处理**半截行**：`依据：火象两张` 这种还没换行、也还没写完的尾巴，
    // 若不提前切掉，正文会先显示半句代码，等下一块 delta 到了才消失（闪一下）。
    const evidenceLines: string[] = [];
    const trailing = item.text.match(/\s*依据\s*[：:][^\n]*$/);
    const head = trailing ? item.text.slice(0, trailing.index) : item.text;
    if (trailing) {
      evidenceLines.push(trailing[0].trim().replace(/^依据\s*[：:]\s*/, ""));
    }
    const bodyText = head
      .split("\n")
      .filter((line) => {
        if (/^\s*依据\s*[：:]/.test(line)) {
          evidenceLines.push(line.trim().replace(/^\s*依据\s*[：:]\s*/, ""));
          return false;
        }
        return true;
      })
      .join("\n")
      .trim();
    return (
      <section key={item.seg} className="rise mt-12">
        <p className="label">
          {SEG_LABEL[item.seg] ?? item.seg}
          {item.status === "warn" && (
            <span title={item.why || "自检未过，正文按原样保留"}
                  className="cursor-help text-[10px] text-ink/30">· 待核</span>
          )}
        </p>
        {isVerdict ? (
          <p className="mt-5 max-w-3xl whitespace-pre-wrap border-l-[3px] border-seal pl-6 font-serif text-[1.5rem] leading-[1.9] tracking-[0.02em]">
            <AnchoredText text={bodyText} knowledge={kb} />
          </p>
        ) : item.seg === "reason" ? (
          <div className="mt-4 border-l border-accent/45 pl-5">
            <StructuredReason text={bodyText} knowledge={kb} />
          </div>
        ) : (
          <p className="mt-4 max-w-3xl whitespace-pre-wrap border-l border-accent/45 pl-5 text-[14px] leading-[2] text-ink/80">
            <AnchoredText text={bodyText} knowledge={kb} />
          </p>
        )}
        {evidenceLines.length > 0 && (
          <details className="mt-3 max-w-3xl">
            <summary className="cursor-pointer text-[11.5px] tracking-[0.12em] text-ink/40">
              依据 {evidenceLines.length} 条
            </summary>
            <ul className="mt-2 space-y-1.5 text-[12.5px] leading-[1.8] text-ink/55">
              {evidenceLines.map((line, index) => <li key={index}>{line}</li>)}
            </ul>
          </details>
        )}
      </section>
    );
  };

  // 有盘面（或确认卡）才摆左栏；塔罗/纯文本不占一列空白。
  const hasRail = charts.length > 0 || Boolean(birthSubject) || Boolean(guaSubject);

  return (
    <div className="py-12">
      {/* 返回上一页并**带回填过的内容**：重排一次只要几十毫秒，
          让用户从头再填一遍生日才是真正的成本。位置与入口页的返回一致——左上角。 */}
      {onEdit && (
        <button onClick={onEdit}
                className="mb-5 block text-[11px] tracking-[0.2em] text-ink/40 transition-colors hover:text-seal">
          ← 返回
        </button>
      )}
      <div className="flex flex-wrap items-baseline justify-between gap-4 border-b rule pb-5">
        <div>
          <p className="label">{MODE_TITLE[input.mode] ?? "解读"} · {state}</p>
          <h2 className="mt-3 font-serif text-[1.6rem] tracking-[0.18em]">
            {subtitle({ ...input, focus: activeFocus })}
          </h2>
        </div>
        <div className="flex flex-wrap items-baseline gap-x-6 gap-y-2 text-[11px] tracking-[0.2em]">
          {sessionId && (
            <>
              {/* 新开一页：本页的 SSE 状态留在内存里，不能被导航冲掉 */}
              <a href={`/session/${sessionId}/report`} target="_blank" rel="noreferrer"
                 className="border-b border-seal/40 pb-0.5 text-seal/85 hover:border-seal hover:text-seal">
                四段报告 →
              </a>
              <button onClick={() => window.open(reportUrl(sessionId), "_blank")}
                      className="text-ink/40 hover:text-seal">
                导出 Markdown
              </button>
            </>
          )}
          <button onClick={onReset} className="text-seal/80 hover:text-seal">
            重新选择
          </button>
        </div>
      </div>

      {/* 换个方向再看：盘不用重排（实测 43 ms），要省的是用户回入口重填生日这件事。
          起卦没有这一栏：「一卦一事」，换个方向就等于换一卦，不是换个看法。 */}
      {!crisis && !errors.length && !guaMode && (finished || segments.length > 0) && (
        <div className="mt-6 flex flex-wrap items-baseline gap-x-6 gap-y-2 text-[11.5px] tracking-[0.18em]">
          <span className="text-ink/30">换个方向再看</span>
          {(Object.keys(FOCUS_LABEL) as ReadingInput["focus"][]).map((key) => (
            <button key={key} onClick={() => switchFocus(key)}
                    disabled={!finished}
                    className={`border-b pb-0.5 transition-colors disabled:cursor-not-allowed ${
                      key === activeFocus
                        ? "border-seal text-seal"
                        : "border-transparent text-ink/45 hover:text-ink/80 disabled:hover:text-ink/45"
                    }`}>
              {FOCUS_LABEL[key]}
            </button>
          ))}
        </div>
      )}

      {crisis && (
        <div className="rise mt-10 border-l-2 border-seal bg-seal/[0.04] px-6 py-7">
          <p className="label">先停一下</p>
          <p className="mt-4 whitespace-pre-wrap font-serif text-[1.05rem] leading-[2]">
            {crisis}
          </p>
        </div>
      )}

      {notes.map((note, i) => (
        <p key={i} className="rise mt-6 border-l-2 border-accent/60 pl-4 text-[12px] leading-[1.95] text-ink/60">
          {note}
        </p>
      ))}

      {errors.map((error, i) => (
        <div key={i} className="mt-6 border-l-2 border-seal pl-4">
          <p className="text-[13px] text-seal">{error.message}</p>
          {error.hint && (
            <p className="mt-1.5 text-[12px] leading-relaxed text-ink/55">{error.hint}</p>
          )}
          <div className="mt-3 flex flex-wrap items-baseline gap-x-6 gap-y-2">
            {/* 出生地写错不该是死路：带着日期时辰回表单，只改那一格 */}
            {error.field === "birthplace" && onEdit && (
              <button onClick={onEdit}
                      className="border-b border-seal pb-0.5 text-[11px] tracking-[0.2em] text-seal">
                改出生地
              </button>
            )}
            {error.retryable && (
              <button onClick={retry}
                      className="border-b border-seal/40 pb-0.5 text-[11px] tracking-[0.2em] text-seal/85 hover:border-seal hover:text-seal">
                重试一次
              </button>
            )}
          </div>
        </div>
      ))}

      {/* 等待可见（4.1）：阶段 + 秒数。47 秒的星盘如果不说话，用户会以为卡死 */}
      {!finished && !crisis && (
        <div className="rise mt-8 flex flex-wrap items-center gap-x-7 gap-y-3 border-l-2 border-accent/40 pl-5 text-[11px] tracking-[0.2em] text-ink/40">
          {progress.map(([key, label]) => (
            <span key={key}
                  className={phaseAtLeast(phase, key) ? "text-seal/80" : "text-ink/25"}>
              {phaseAtLeast(phase, key) ? "●" : "○"} {label}
            </span>
          ))}
          <span className="num ml-auto tabular-nums text-ink/50">{elapsed}s</span>
        </div>
      )}

      {phase === "charts" && charts.length === 0 && !finished && !crisis && (
        <p className="mt-3 pl-5 text-[11.5px] leading-relaxed text-ink/45">
          正在排盘…
        </p>
      )}

      {/* 桌面端左盘右读：盘面本身承担解释，右侧只放结论与卡片。
          没有盘面（塔罗/纯文本）时不摆空栏。 */}
      <div className={`mt-10 ${hasRail
        ? (input.mode === "zodiac"
          ? "grid gap-x-14 gap-y-10 lg:grid-cols-[minmax(0,360px)_minmax(0,1fr)]"
          : "grid gap-x-14 gap-y-10 lg:grid-cols-[minmax(0,560px)_minmax(0,1fr)]")
        : ""}`}>
        {hasRail && (
        <div className={`min-w-0 lg:self-start${birthReading ? "" : " lg:sticky lg:top-6"}`}>
      {charts.length > 0 && (
        <section>
          <p className="label mb-1">{guaMode ? "卦象" : "盘面"}</p>
          <div className="border-t rule">
            {charts.map((chart) => (
              <div key={chart.kind} className="border-b rule py-5">
                {/* 卦只有一张卡：六爻图 + 本/互/变 + 体用。
                    数据全部来自 `subject.cast`（引擎算好的），不看 payload 的扁平副本，
                    避免同一件事有两个来源。subject 没到时先用引擎给的一行摘要。 */}
                {chart.kind === "gua" ? (
                  guaSubject?.cast ? (
                    <GuaCastCard cast={guaSubject.cast} />
                  ) : (
                    <span className="font-mono text-[13px] leading-relaxed text-ink/85">
                      {chart.summary}
                    </span>
                  )
                ) : (
                <>
                <div className="flex flex-wrap items-baseline gap-x-6 gap-y-2">
                  <span className="w-28 shrink-0 text-[11px] tracking-[0.24em] text-ink/45">
                    {KIND_LABEL[chart.kind] ?? chart.kind}
                  </span>
                  <span className="flex-1 font-mono text-[13px] leading-relaxed text-ink/85">
                    {chart.payload?.cards?.length ? compactDraw(chart) : chart.summary}
                  </span>
                  {chart.kind !== "tarot" && (
                    <button
                      onClick={() => setExpanded((prev) => ({ ...prev, [chart.kind]: !prev[chart.kind] }))}
                      className="text-[10.5px] tracking-[0.22em] text-seal/70 hover:text-seal"
                    >
                      {expanded[chart.kind] ? "收起" : "看盘"}
                    </button>
                  )}
                </div>

                {chart.payload?.cards && chart.payload.cards.length > 0 && (
                  <div className="mt-5 pl-0 sm:pl-28">
                    {/* 与报告页同一个组件：牌面排版只留一份（docs/33） */}
                    <TarotSpread view={chart.payload as unknown as TarotView} />
                  </div>
                )}

                {chart.kind === "zodiac" && expanded.zodiac && chart.payload?.sign ? (
                  <div className="mt-5 pl-0 sm:pl-28">
                    <ZodiacPanel view={{
                      ...chart.payload,
                      sign: chart.payload.sign,
                      traits: chart.payload.traits ?? [],
                    }} />
                  </div>
                ) : (
                  <>
                    {chart.payload?.boundary && (
                      <p className="mt-4 max-w-xl border-l-2 border-accent/50 pl-3 text-[11px] leading-[1.95] text-accent sm:pl-28">
                        {chart.payload.boundary}
                      </p>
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
                  </>
                )}

                {chart.kind !== "zodiac" && (expanded[chart.kind] || compactChartClass[chart.kind]) && (
                  <div className={`mt-5 ${compactChartClass[chart.kind] ??
                    (chart.kind === "ziwei" ? "pl-0" : "pl-0 sm:pl-28")}`}>
                    <ChartPanel kind={chart.kind}
                                compact={Boolean(compactChartClass[chart.kind])}
                                slots={(input.slots ?? null) as Record<string, unknown> | null} />
                  </div>
                )}
                </>
                )}
              </div>
            ))}
          </div>
        </section>
      )}

      {/* 固定顺序：结论 → 三盘一瞥 → 依据。
          不按 SSE 到达顺序排版——盘面先到、结论后到，读者会先看到一堆数字，
          再看到"这盘说了什么"，中间缺一个把两边连起来的层。 */}
      {birthSubject && <SubjectCardView data={birthSubject} />}
      {guaSubject && <GuaSubjectCard data={guaSubject} />}
      {charts.length > 0 && <ReadingOverview charts={charts} />}
      {/* 时间维度：只放引擎算得出的（大运/流年/命宫），不编月份窗口 */}
      {charts.some((chart) => chart.kind === "bazi") && <TimeWindow charts={charts} />}
        </div>
        )}
        <div className="min-w-0">
      {renderSegment(segmentOf("verdict"), cards.length > 0)}
      {cards.length > 0 ? (
        <ThemeCards insight={segmentOf("verdict")?.text ?? ""} cards={cards}
                    boundary={boundary} sessionId={sessionId}
                    depth={depth} onDepthChange={setDepth}
                    // 分栏说明：八字/紫微各给一句结构（引擎算的 summary），
                    // 读者一眼能看到"这部分在算什么"（P5-102）。
                    summaries={Object.fromEntries(
                      charts.map((chart) => [chart.kind, chart.summary]))}
                    // 卦不叫"盘"：栏目名跟着体系走，不跟着组件走
                    title={guaMode ? "这一卦最突出的" : undefined}
                    boundaryTitle={guaMode ? "这卦哪里不可靠" : undefined} />
      ) : (
        <>
          {renderSegment(segmentOf("reason"))}
          {renderSegment(segmentOf("advice"), items.length > 0)}
        </>
      )}
      {/* 术语与原始数据：两层折叠，默认收起（给要核对的人用）。
          卦这一档没有可折叠的原始数据：起卦时间/地点/取数/不确定项已经全在
          起卦声明卡上，再摆一个空壳按钮只是留一条横线。 */}
      {!guaMode && (
        <RawFolds charts={charts} subject={birthSubject}
                  slots={(input.slots as Record<string, unknown> | undefined) ?? null} />
      )}

      {items.length > 0 && (
        <section className="rise mt-14">
          <div className="mb-1 flex flex-wrap items-baseline justify-between gap-3">
            <p className="label">可以做的事</p>
            {/* 建议要能带走：这两行是给"记进备忘录"的人用的 */}
            <button onClick={() => copyAll(items)}
                    className={`text-[11px] tracking-[0.18em] hover:text-seal ${
                      copied === "failed" ? "text-seal/80" : "text-ink/35"}`}>
              {copied === "all" ? "已复制" : copied === "failed" ? "复制失败，请手动选中" : "复制全部"}
            </button>
          </div>
          <ol className="border-t rule">
            {items.map((item, i) => (
              <li key={i} className="grid grid-cols-[auto_1fr] gap-x-5 border-b rule py-6">
                <span className="num pt-1">{String(i + 1).padStart(2, "0")}</span>
                <div>
                  {/* 时间窗独立成签：一眼能看出"什么时候做"，比埋在一句话开头好扫 */}
                  <p className="mb-2 flex flex-wrap items-baseline gap-x-3 gap-y-1">
                    <span className="rounded-sm border border-accent/40 bg-ink/[0.05] px-2 py-0.5 text-[12px] tracking-[0.04em] text-accent">
                      {item.when}
                    </span>
                  </p>
                  <p className="text-[15px] leading-[1.95] text-ink/85">{item.do}</p>

                  {/* 为什么是这条：模型给的指针（≤20 字）。没有就不占位。 */}
                  {item.why && (
                    <p className="mt-2 border-l-2 border-accent/35 pl-3 text-[12.5px] leading-relaxed text-ink/55">
                      {item.why}
                    </p>
                  )}

                  <div className="mt-3 flex flex-wrap items-baseline justify-between gap-3 border-t border-ink/8 pt-2.5">
                    <p className="flex items-baseline gap-1.5 text-[12px] leading-relaxed text-ink/55">
                      <span className="text-accent/70">✓</span>
                      <span>{item.verify}</span>
                    </p>
                    <button onClick={() => copyOne(item, i)}
                            className="shrink-0 text-[10.5px] tracking-[0.18em] text-ink/30 hover:text-seal">
                      {copied === `item-${i}` ? "已复制"
                        : copied === "failed" ? "复制失败" : "复制"}
                    </button>
                  </div>
                </div>
              </li>
            ))}
          </ol>
        </section>
      )}

      {/* 追问不发给起卦：追问问的是"这一盘还能问什么"（事业/感情/钱/身体），
          而一卦只回答当初问的那一件事。给它一排别的问题，等于默许它换一个题目。 */}
      {sessionId && finished && !errors.length && !crisis && !guaMode && (
        <FollowUp sessionId={sessionId} charts={charts} />
      )}

      {/* 整篇自检（`seg=form`）：降级与自检共用这一块，不再单独占一行字。
          没有条目时组件自己 return null，不留空抽屉。 */}
      <SelfCheckFold check={selfCheck} degraded={degraded} />
        </div>
      </div>

      <p className="mt-14 border-t rule pt-5 text-[11px] leading-[1.95] text-ink/35">
        盘由程序算，话由模型说；不预测必然。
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



