"use client";

import type { ZodiacView } from "@/lib/charttypes";

/**
 * 太阳星座：一条属性带，不画轮盘。
 *
 * 刻意不画十二宫圆盘：单星座只有 1 个位置、1/12 的精度，画成轮盘会让人以为
 * "我也有本命盘了"。属性带 + 精度声明才是这张"盘"该有的样子（docs/33）。
 */
export default function ZodiacPanel({ view }: { view: ZodiacView }) {
  if (!view?.sign) return null;

  const attributes = [
    { label: "区间", value: view.range },
    { label: "元素", value: view.element },
    { label: "形态", value: view.modality },
    { label: "守护", value: view.ruler },
    { label: "节气", value: view.season },
  ].filter((item) => item.value);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-baseline gap-x-6 gap-y-2">
        <span className="font-serif text-[26px] leading-none tracking-[0.08em] text-ink">
          {view.sign}
        </span>
        {view.range && (
          <span className="font-mono text-[11px] tracking-[0.08em] text-ink/40">{view.range}</span>
        )}
      </div>

      <dl className="flex flex-wrap gap-x-8 gap-y-2">
        {attributes.map((item) => (
          <div key={item.label} className="flex items-baseline gap-2">
            <dt className="text-[9.5px] uppercase tracking-[0.22em] text-ink/30">{item.label}</dt>
            <dd className="text-[12.5px] text-ink/70">{item.value}</dd>
          </div>
        ))}
      </dl>

      {view.traits.length > 0 && (
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
          {view.traits.map((trait) => (
            <span key={trait} className="text-[12px] text-ink/60">· {trait}</span>
          ))}
        </div>
      )}

      {view.boundary && (
        <p className="max-w-xl border-l-2 border-[#8a7442]/50 pl-3 text-[11px] leading-[1.95] text-[#8a6a2a]">
          {view.boundary}
        </p>
      )}

      {view.blindspot && (
        <p className="max-w-xl border-l-2 border-[#8f241c]/40 pl-3 text-[11.5px] leading-[1.95] text-ink/55">
          盲点：{view.blindspot}
        </p>
      )}

      {view.disclaimer && (
        <p className="max-w-xl text-[10.5px] leading-[1.9] text-ink/35">{view.disclaimer}</p>
      )}
    </div>
  );
}
