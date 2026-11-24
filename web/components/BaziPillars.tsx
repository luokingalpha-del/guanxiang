"use client";

import type { BaziView } from "@/lib/charttypes";

/** 五行配色：木青 / 火赤 / 土黄 / 金白 / 水玄 */
const WUXING: Record<string, string> = {
  木: "text-[#3f7a4f]",
  火: "text-[#b03a2e]",
  土: "text-[#8c6b2f]",
  金: "text-[#7a7a7a]",
  水: "text-[#2f5d8c]",
};

export default function BaziPillars({ view }: { view: BaziView }) {
  return (
    <div className="space-y-2">
      <div className="grid grid-cols-4 gap-2">
        {view.pillars.map((pillar) => (
          <div key={pillar.label} className="rounded-lg border border-ink/15 bg-white p-2 text-center">
            <div className="text-[10px] text-ink/45">{pillar.label}</div>
            <div className={`mt-1 text-lg font-semibold ${WUXING[pillar.gan_wuxing] ?? ""}`}>
              {pillar.gan}
            </div>
            <div className={`text-lg font-semibold ${WUXING[pillar.zhi_wuxing] ?? ""}`}>
              {pillar.zhi}
            </div>
            <div className="mt-1 text-[10px] text-ink/60">{pillar.shishen}</div>
            <div className="text-[10px] text-ink/40">藏干 {pillar.hide.join(" ") || "—"}</div>
            <div className="text-[10px] text-ink/40">{pillar.nayin}</div>
          </div>
        ))}
        {view.missing_hour && (
          <div className="flex items-center justify-center rounded-lg border border-dashed border-ink/20 p-2 text-center text-[10px] leading-relaxed text-ink/45">
            时辰未提供
            <br />
            时柱相关判断已跳过
          </div>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-ink/60">
        {view.strength && <span>日主强弱：{view.strength}</span>}
        {view.pattern && <span>格局：{view.pattern}</span>}
        {view.dayun_direction && <span>大运：{view.dayun_direction}</span>}
      </div>

      {view.dayun.length > 0 && (
        <div className="flex gap-1 overflow-x-auto pb-1">
          {view.dayun.map((step, i) => (
            <div key={`${step.ganzhi}-${i}`}
                 className="shrink-0 rounded border border-ink/10 bg-white px-2 py-1 text-center text-[10px]">
              <div className="font-medium text-ink/80">{step.ganzhi}</div>
              <div className="text-ink/45">{step.start_age ?? "—"} 岁起</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
