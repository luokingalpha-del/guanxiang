"use client";

import type { ZiweiView } from "@/lib/charttypes";

/** 四化配色：禄红 / 权蓝 / 科绿 / 忌黑（docs/10 §11.1 与 react-iztro 的设计语言一致） */
const MUTAGEN_STYLE: Record<string, string> = {
  禄: "bg-[#b03a2e] text-white",
  权: "bg-[#2f5d8c] text-white",
  科: "bg-[#4a6b5c] text-white",
  忌: "bg-[#1b1a17] text-white",
};

export default function ZiweiGrid({ view }: { view: ZiweiView }) {
  const { cells, center } = view;
  return (
    <div className="grid grid-cols-4 grid-rows-4 gap-px overflow-hidden rounded-lg border border-ink/15 bg-ink/10 text-[11px]">
      {cells.map((cell) => (
        <div
          key={`${cell.palace}-${cell.branch}`}
          style={{ gridRow: cell.row + 1, gridColumn: cell.col + 1 }}
          className={[
            "flex min-h-[104px] flex-col gap-1 bg-white p-1.5",
            cell.is_soul ? "bg-accent/[0.07] ring-1 ring-inset ring-accent/50" : "",
            cell.sanfang && !cell.is_soul ? "bg-jade/[0.04]" : "",
          ].join(" ")}
        >
          <div className="flex items-baseline justify-between text-[10px] text-ink/45">
            <span className="font-medium text-ink/70">
              {cell.stem}
              {cell.branch}
            </span>
            <span>{cell.decadal.length ? `${cell.decadal[0]}–${cell.decadal[1]}` : ""}</span>
          </div>

          <div className="space-y-0.5">
            {cell.major.map((star) => (
              <div key={star.name} className="flex items-center gap-1">
                <span className="font-medium text-ink">{star.name}</span>
                {star.mutagen && (
                  <span
                    className={`rounded-sm px-1 text-[9px] leading-4 ${
                      MUTAGEN_STYLE[star.mutagen] ?? "bg-ink/10"
                    }`}
                  >
                    {star.mutagen}
                  </span>
                )}
              </div>
            ))}
            {cell.major.length === 0 && <span className="text-ink/30">（空宫）</span>}
          </div>

          <div className="flex flex-wrap gap-x-1.5 text-[10px] text-ink/55">
            {cell.minor.map((star) => (
              <span key={star.name} className={star.mutagen ? "font-medium text-ink/80" : ""}>
                {star.name}
              </span>
            ))}
          </div>

          <div className="mt-auto flex items-center justify-between text-[10px]">
            <span className={cell.is_soul ? "font-semibold text-accent" : "text-ink/60"}>
              {cell.palace}
            </span>
            {cell.is_body && <span className="text-jade">身</span>}
          </div>
        </div>
      ))}

      {/* 中宫：不参与排布，占 2×2 */}
      <div
        style={{ gridRow: "2 / span 2", gridColumn: "2 / span 2" }}
        className="flex flex-col justify-center gap-1.5 bg-white p-3 text-[11px] leading-relaxed"
      >
        <div className="text-center text-[12px] font-semibold tracking-wide text-ink">
          紫微斗数
        </div>
        <dl className="space-y-0.5 text-ink/70">
          <Row label="命宫" value={`${center.soul_palace_ganzhi}（${center.soul_branch}）`} />
          <Row label="身宫" value={center.body_branch} />
          <Row label="五行局" value={center.five_elements} />
          <Row label="紫微" value={center.ziwei_branch} />
          <Row label="天府" value={center.tianfu_branch} />
        </dl>
        <div className="flex flex-wrap justify-center gap-1 pt-1">
          {Object.entries(center.sihua).map(([kind, star]) => (
            <span
              key={kind}
              className={`rounded-sm px-1.5 py-0.5 text-[10px] ${
                MUTAGEN_STYLE[kind] ?? "bg-ink/10"
              }`}
            >
              {kind} {star}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between gap-2">
      <dt className="text-ink/45">{label}</dt>
      <dd className="font-medium text-ink/80">{value}</dd>
    </div>
  );
}
