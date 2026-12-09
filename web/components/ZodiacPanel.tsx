"use client";

import ConstellationArt, { getZodiacGlyph } from "@/components/ConstellationArt";
import type { ZodiacView } from "@/lib/charttypes";

export default function ZodiacPanel({ view }: { view: ZodiacView }) {
  if (!view?.sign) return null;

  const glyph = getZodiacGlyph(view.sign);
  const attributes = [
    { label: "元素", value: view.element },
    { label: "形态", value: view.modality },
    { label: "守护", value: view.ruler },
  ].filter((item) => item.value);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-x-8 gap-y-4">
        <ConstellationArt
          sign={view.sign}
          className="hidden w-full max-w-[14rem] shrink-0 border bg-paper lg:block"
        />

        <div className="min-w-0 flex-1 basis-[11rem] space-y-3">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            {glyph && (
              <span aria-hidden="true" className="font-sans text-[36px] leading-none text-accent">
                {glyph}{"\uFE0E"}
              </span>
            )}
            <span className={`font-serif text-[26px] leading-none tracking-[0.08em] text-ink${glyph ? " lg:hidden" : ""}`}>
              {view.sign}
            </span>
            <dl className="space-y-1">
              {view.range && (
                <div className="flex items-baseline gap-2">
                  <dt className="sr-only">区间</dt>
                  <dd className="font-mono text-[11px] tracking-[0.08em] text-ink/75">{view.range}</dd>
                </div>
              )}
              {view.season && (
                <div className="flex items-baseline gap-2">
                  <dt className="text-[9.5px] tracking-[0.22em] text-ink/75">节气</dt>
                  <dd className="text-[11px] text-ink/85">{view.season}</dd>
                </div>
              )}
            </dl>
          </div>

          <dl className="space-y-2">
            {attributes.map((item) => (
              <div key={item.label} className="flex items-baseline gap-3">
                <dt className="text-[9.5px] tracking-[0.22em] text-ink/75">{item.label}</dt>
                <dd className="text-[12.5px] text-ink/85">{item.value}</dd>
              </div>
            ))}
          </dl>
        </div>
      </div>

      {glyph && (
        <details className="lg:hidden">
          <summary className="cursor-pointer text-[10.5px] text-ink/65">星图</summary>
          <ConstellationArt
            sign={view.sign}
            className="mt-2 block w-full max-w-[14rem] border bg-paper"
          />
        </details>
      )}

      {view.traits.length > 0 && (
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
          {view.traits.map((trait) => (
            <span key={trait} className="text-[12px] text-ink/75">· {trait}</span>
          ))}
        </div>
      )}

      {view.boundary && (
        <p className="max-w-xl border-l-2 border-accent/50 pl-3 text-[11px] leading-[1.95] text-ink/85">
          {view.boundary}
        </p>
      )}

      {view.blindspot && (
        <p className="max-w-xl border-l-2 border-[#8f241c]/40 pl-3 text-[11.5px] leading-[1.95] text-ink/75">
          盲点：{view.blindspot}
        </p>
      )}

      {view.disclaimer && (
        <p className="max-w-xl text-[10.5px] leading-[1.9] text-ink/75">{view.disclaimer}</p>
      )}
    </div>
  );
}
