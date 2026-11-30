"use client";

import { useEffect, useRef, useState } from "react";

import { PillarGrid } from "@/components/BaziPillars";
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
  const place = row?.place;
  const warnings = row?.warnings ?? [];

  return (
    <section className="rounded-lg border border-ink/12 bg-white/60 p-4">
      <div className="mb-3 flex items-baseline justify-between gap-3">
        <p className="label">四柱 · 实时</p>
        <span className="text-[10px] text-ink/30">
          {pending ? "排盘中…" : view ? "随填随算" : ""}
        </span>
      </div>

      {!slots && (
        <p className="text-[11.5px] leading-relaxed text-ink/40">
          {missing.length > 0
            ? `还差「${missing.join("」「")}」——填好就自动排出四柱。`
            : "填好出生信息，这里自动排出四柱。"}
          <br />
          四柱由程序计算，不做任何推测。
        </p>
      )}

      {slots && error && (
        <p className="text-[11.5px] leading-relaxed text-[#8f241c]/80">{error}</p>
      )}

      {view && (
        <div className="space-y-3">
          <PillarGrid view={view} />

          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1 text-[11px] text-ink/55">
            {view.strength && <span>日主：{view.strength}</span>}
            {view.pattern && <span>格局：{view.pattern}</span>}
          </div>

          {/* 两张"这张盘是怎么算出来的"说明，都只在真成立时才显示 */}
          {place?.resolved === false && (
            <p className="text-[10.5px] leading-relaxed text-ink/40">
              未填出生地：按钟表时间排，没有真太阳时校正（可能差十几分钟，跨时辰边界时柱会变）。
            </p>
          )}
          {place?.resolved && (
            <p className="text-[10.5px] leading-relaxed text-ink/40">
              {place.label} · {place.latitude?.toFixed(4)}, {place.longitude?.toFixed(4)}
              {place.approximate ? "（按上级驻地估算）" : ""}
              {place.ambiguous ? `（「${place.typed}」有 ${place.ambiguous} 个同名地，按这个算）` : ""}
            </p>
          )}
          {warnings.slice(0, 2).map((item) => (
            <p key={item} className="text-[10.5px] leading-relaxed text-[#8a6a2a]">
              {item}
            </p>
          ))}
        </div>
      )}
    </section>
  );
}
