"use client";

import { useEffect, useRef, useState } from "react";

import { PillarGrid } from "@/components/BaziPillars";
import BirthDial from "@/components/BirthDial";
import { fetchCharts } from "@/lib/api";
import type { BaziView, ChartOut } from "@/lib/charttypes";

/**
 * 录入页右侧的实时四柱：填好日期 + 时刻（+ 性别）就自动排，不用等起盘。
 *
 * 为什么值得单独做：
 *
 * 1. **时柱是最容易填错、也最容易被忽略的一格**。日期填错，用户多半能立刻感觉"这盘不像我"；
 *    但 06:30 与 07:30 只差一个时辰，整根时柱、藏干、十神全换。用户在提交之后才看到盘，
 *    发现不对已经走完一次解读、一次提问。
 * 2. **这是一次真正的计算，不是预览渲染**。四柱由 `/api/chart` 现算（本机 ~10ms），
 *    前端不做任何换算——「计算与解读分离」在录入页同样成立。
 * 3. **缺什么就说缺什么**。少了性别不必静默等待：八字要靠性别定大运顺逆，
 *    所以这里明写"还差：性别"，而不是给一个默认值把盘排出来。
 *
 * 没填出生地时**照排**，但必须说清代价：没有经纬度就没有真太阳时校正，
 * 钟表 06:30 与真太阳时可能差十几分钟——恰好跨在时辰边界上时，时柱会不一样。
 */
export default function LiveBazi({
  slots,
  missing,
}: {
  /** 可提交的 slots；为 null 表示还排不了（缺日期/时刻/性别） */
  slots: Record<string, unknown> | null;
  /** 还缺哪些字段，按人话写在空白态里 */
  missing: string[];
}) {
  const [row, setRow] = useState<ChartOut | null>(null);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const signature = slots ? JSON.stringify(slots) : "";
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const inflight = useRef<AbortController | null>(null);

  useEffect(() => {
    if (timer.current) clearTimeout(timer.current);
    inflight.current?.abort();
    if (!slots) {
      setRow(null);
      setError("");
      setPending(false);
      return;
    }
    // 350ms 防抖：用户在时刻/日期上连续按键时，不必每敲一下排一次盘。
    timer.current = setTimeout(() => {
      const controller = new AbortController();
      inflight.current = controller;
      setPending(true);
      fetchCharts(slots, ["bazi"], controller.signal)
        .then((rows) => {
          if (controller.signal.aborted) return;
          setRow(rows[0] ?? null);
          setError("");
        })
        .catch((exc: unknown) => {
          if (controller.signal.aborted) return;
          // 排不出来就说排不出来，绝不保留上一张盘当"新结果"——
          // 那正是"改了时间但盘没变"这类静默错的来源。
          setRow(null);
          setError(exc instanceof Error ? exc.message : "排盘失败");
        })
        .finally(() => {
          if (!controller.signal.aborted) setPending(false);
        });
    }, 350);
    return () => {
      if (timer.current) clearTimeout(timer.current);
      controllerCleanup();
    };
    // signature 已经把所有会影响盘面的字段串起来了，不再逐个列依赖
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [signature]);

  function controllerCleanup() {
    inflight.current?.abort();
    inflight.current = null;
  }

  const view = (row?.view ?? null) as BaziView | null;
  // 时柱的地支就是时辰名（乙酉日 06:30 → 己卯时 → 卯时）。不自己算，从盘上取。
  const hourBranch = view && !view.missing_hour
    ? (view.pillars.find((item) => item.label === "时柱")?.zhi ?? "")
    : "";
  const place = row?.place;
  const warnings = row?.warnings ?? [];

  return (
    <section className="relative isolate overflow-hidden border border-ink/15 bg-ink/[0.03] p-3 font-serif">
      {!slots && (
        <p className="text-xs leading-relaxed text-ink/65">
          {missing.length > 0 ? `还差「${missing.join("」「")}」` : "填好出生信息"}
        </p>
      )}

      {slots && error && (
        <p className="text-xs leading-relaxed text-seal/80">{error}</p>
      )}

      {view && (
        <>
          <BirthDial className="pointer-events-none absolute inset-x-0 top-1/2 -z-10 mx-auto max-w-40 -translate-y-1/2 text-ink opacity-[0.06]" />
          <div className={pending ? "space-y-2.5 opacity-55 transition-opacity" : "space-y-2.5 transition-opacity"}>
            <PillarGrid view={view} />

            <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-1 text-xs leading-relaxed text-ink/70">
              {/* 时辰名放在最前面：用户填的是"06:30"，要看的是"卯时"——
                  换算这一步得看得见，否则会怀疑有没有按时刻算。 */}
              {hourBranch && (
                <span className="border border-seal/25 bg-seal/[0.04] px-1.5 py-0.5 tracking-wider text-seal/85">
                  {hourBranch}时
                </span>
              )}
              {view.strength && <span>{view.strength}</span>}
              {view.pattern && <span className="text-ink/65">{view.pattern}</span>}
              {/* 口径类信息一律压成一个可悬停的短标签：这里不是解释页，
                  读者要的是"这盘按什么算的"，一句话就够，长句会盖过盘面本身。 */}
              {place?.resolved === false && (
                <span title="没有出生地就没有经纬度，真太阳时未校正：钟表 06:30 与真太阳时可能差十几分钟，恰好跨在时辰边界上时时柱会变。"
                      className="cursor-help border-b border-dashed border-ink/25 pb-px text-[11px] text-ink/65">
                  未校正真太阳时
                </span>
              )}
              {place?.approximate && (
                <span title="该区县没有中心点，坐标按上级驻地估算。"
                      className="cursor-help border-b border-dashed border-ink/25 pb-px text-[11px] text-ink/65">
                  坐标估算
                </span>
              )}
              {Boolean(place?.ambiguous) && (
                <span title={(place?.alternatives ?? []).join("；") || "此名有多个同名地"}
                      className="cursor-help border-b border-dashed border-accent/50 pb-px text-[11px] text-accent">
                  同名 {place?.ambiguous}
                </span>
              )}
              {place?.resolved && (
                <span className="text-[11px] text-ink/65">
                  {place.latitude?.toFixed(2)}, {place.longitude?.toFixed(2)}
                </span>
              )}
            </div>

            {/* 口径类提示（农历换算、晚子时）**不截断**：截一半会读成病句
                （截图里就出现过「已换算为公历 1997-10-1… +1」）。
                多条时只显示第一条全文，其余挂到悬停上。 */}
            {warnings.length > 0 && (
              <p title={warnings.slice(1).join("\n")}
                 className={`text-[11px] leading-relaxed text-accent ${
                   warnings.length > 1 ? "cursor-help" : ""}`}>
                {warnings[0]}
                {warnings.length > 1 ? `（另有 ${warnings.length - 1} 条，悬停查看）` : ""}
              </p>
            )}
          </div>
        </>
      )}
    </section>
  );
}
