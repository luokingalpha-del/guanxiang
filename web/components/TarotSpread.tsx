"use client";

import type { TarotView } from "@/lib/charttypes";

/**
 * 塔罗牌面（阅读页与报告页共用一份）。
 *
 * 为什么抽出来：这段排版原本只存在于阅读页，报告页的「附 · 盘面」对塔罗只有一句
 * "没有盘面可画"——塔罗却是三个入口之一。两处各画一套必然漂移（牌位语义、正逆标法
 * 都会各自演化），所以只留这一份，数据形状由 `api/viewmodel.py::tarot_view` 决定。
 */
export default function TarotSpread({ view }: { view: TarotView }) {
  const cards = view.cards ?? [];
  if (!cards.length) return null;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-4">
        {cards.map((card, index) => (
          <div key={`${card.position}-${index}`}
               className="w-[104px] border border-[#8a7442]/45 bg-[#fbf7ec] px-2.5 pb-3 pt-2.5 text-center">
            <span className="num block text-[9px]">{String(index + 1).padStart(2, "0")}</span>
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

      {cards.some((card) => card.asks) && (
        <dl className="space-y-1">
          <span className="block text-[9.5px] tracking-[0.24em] text-ink/35">
            这一位在问什么
          </span>
          {cards.filter((card) => card.asks).map((card, index) => (
            <div key={`ask-${card.position}-${index}`}
                 className="flex gap-3 text-[10.5px] leading-[1.7] tracking-[0.05em]">
              <dt className="w-16 shrink-0 text-[#8f241c]/65">{card.position}</dt>
              <dd className="flex-1 text-ink/50">
                {card.asks}
                {card.watch && (
                  <span className="mt-0.5 block text-[10px] text-ink/30">易读偏：{card.watch}</span>
                )}
              </dd>
            </div>
          ))}
        </dl>
      )}

      {(view.major_verdict || view.absent_note || view.reversed_verdict) && (
        <ul className="space-y-1 text-[10.5px] leading-[1.9] text-ink/45">
          {view.major_verdict && <li>{view.major_verdict}</li>}
          {view.reversed_verdict && <li>{view.reversed_verdict}</li>}
          {view.absent_note && <li>{view.absent_note}</li>}
        </ul>
      )}

      {view.adjacent?.some((hints) => hints.length > 0) && (
        <div className="space-y-1">
          <span className="block text-[9.5px] tracking-[0.24em] text-ink/35">相邻牌的相性</span>
          {view.adjacent.map((hints, index) => (
            <p key={`pair-${index}`} className="text-[10.5px] leading-[1.8] text-ink/45">
              {hints.map((hint) => `${hint.label}（${hint.evidence}）`).join(" · ")}
            </p>
          ))}
        </div>
      )}

      {/* 复现信息是塔罗的必需品：没有 seed 就无法回到同一卦 */}
      {(view.seed !== null && view.seed !== undefined) && (
        <p className="font-mono text-[9.5px] leading-[1.8] text-ink/25">
          复现：seed {view.seed} · {view.spread_name || view.spread}
          {view.time_factor ? ` · ${view.time_factor}` : ""}
        </p>
      )}
    </div>
  );
}
