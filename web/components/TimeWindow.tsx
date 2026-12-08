"use client";

import { useMemo } from "react";

import type { ReadingChart } from "@/lib/reading";

/**
 * 时间窗口：**只放引擎算得出来的东西**（当前大运、流年干支、本命命宫）。
 *
 * 为什么不在这里编"近期 1–3 个主题窗口"：月度/事件级窗口需要行运、
 * 流月、回归盘等引擎还没有的计算，硬写就是猜。主题级的窗口在卡片的「尝试」里，
 * 那是模型基于盘面给的方向，这里不重复。
 *
 * 每行不再带解释句：口径统一收在末尾一行，版面留给数字。
 */
export default function TimeWindow({ charts }: { charts: ReadingChart[] }) {
  const rows = useMemo(() => {
    const bazi = charts.find((chart) => chart.kind === "bazi")?.payload?.facts ?? [];
    const ziwei = charts.find((chart) => chart.kind === "ziwei")?.payload?.facts ?? [];
    const pick = (facts: { k: string; v: string }[], key: string) =>
      facts.find((fact) => fact.k === key)?.v;
    const dayun = pick(bazi, "大运");
    const liunian = pick(bazi, "流年");
    const soul = pick(ziwei, "命宫");
    return [
      dayun && { label: "当前大运", value: dayun },
      liunian && { label: "今年流年", value: liunian },
      soul && { label: "本命命宫", value: soul },
    ].filter(Boolean) as { label: string; value: string }[];
  }, [charts]);

  if (!rows.length) return null;

  return (
    <section className="rise mt-10">
      <p className="label mb-3">时间维度</p>
      <div className="grid gap-x-8 gap-y-3 sm:grid-cols-3">
        {rows.map((row) => (
          <div key={row.label} className="border-l-2 border-ink/12 pl-4">
            <p className="text-[11.5px] tracking-[0.1em] text-ink/50">{row.label}</p>
            <p className="mt-1 text-[14px] text-ink/90">{row.value}</p>
          </div>
        ))}
      </div>
      <p className="mt-3 text-[11.5px] leading-[1.8] text-ink/50">
        行运只说明倾向，不预示具体事件；换运按节气算，出生时间精度不足时前后可能差几天。
      </p>
    </section>
  );
}
