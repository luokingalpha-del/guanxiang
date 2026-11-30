"use client";

import type { ReadingChart } from "@/lib/reading";

/**
 * 三盘一瞥：把三套体系的"同一件事"并排放在一起。
 *
 * 为什么要有这一块：原先的页面从上到下全是句子——结论一句、依据一段、建议几条，
 * 读起来像在读文档，"三盘互证"这个卖点只以文字形式存在过一次。
 * 这里让它变成**结构**：三列并排，每列是那套体系自己的读法，
 * 眼睛一比就能看到"八字说身弱、紫微说命宫天机天梁、星盘说上升处女"——
 * 不是三句结论，是同一个人的三个切面。
 *
 * 数据全部来自后端 `payload.facts`（`engine/orchestrator/glance.py`），
 * 前端只排版，不换算、不推断：卡片上的每个数字都能在盘面里原样找到。
 */

const WUXING: Record<string, string> = {
  木: "text-[#3f7a4f]", 火: "text-[#b03a2e]", 土: "text-[#8c6b2f]",
  金: "text-[#7a7a7a]", 水: "text-[#2f5d8c]",
};
const ELEMENT_BAR: Record<string, string> = {
  木: "bg-[#3f7a4f]", 火: "bg-[#b03a2e]", 土: "bg-[#8c6b2f]",
  金: "bg-[#7a7a7a]", 水: "bg-[#2f5d8c]",
  风: "bg-[#7f8b96]",  // 星盘的"风"没有单独配色传统，用中性灰蓝
};

const SIHUA_TONE: Record<string, string> = {
  禄: "border-[#3f7a4f]/40 text-[#3f7a4f]",
  权: "border-[#b03a2e]/40 text-[#b03a2e]",
  科: "border-[#8a7442]/45 text-[#8a6a2a]",
  忌: "border-ink/25 text-ink/55",
};

const KIND_TITLE: Record<string, string> = { bazi: "八字", ziwei: "紫微", astro: "星盘" };

/** 每套体系一个记号：四柱 / 九宫 / 圆盘。不用图标库，避免和宣纸风格打架。 */
function Mark({ kind }: { kind: string }) {
  if (kind === "bazi") {
    return (
      <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden className="shrink-0">
        {[2, 6, 10, 14].map((x) => (
          <rect key={x} x={x} y="3" width="2" height="12" rx="0.8"
                fill="currentColor" opacity="0.65" />
        ))}
      </svg>
    );
  }
  if (kind === "ziwei") {
    return (
      <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden className="shrink-0">
        {[3, 8, 13].map((y) =>
          [3, 8, 13].map((x) => (
            <rect key={`${x}-${y}`} x={x} y={y} width="2" height="2" rx="0.6"
                  fill="currentColor" opacity={x === 8 && y === 8 ? 0.9 : 0.45} />
          )),
        )}
      </svg>
    );
  }
  return (
    <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden className="shrink-0">
      <circle cx="9" cy="9" r="6.6" fill="none" stroke="currentColor" strokeWidth="1"
              opacity="0.6" />
      <line x1="9" y1="1.4" x2="9" y2="16.6" stroke="currentColor" strokeWidth="0.8"
            opacity="0.35" />
      <line x1="1.4" y1="9" x2="16.6" y2="9" stroke="currentColor" strokeWidth="0.8"
            opacity="0.35" />
    </svg>
  );
}

/** 元素条：只画有数的，宽度按占比；没有数据就不画，不摆一排 0。 */
function ElementBar({ data }: { data: Record<string, number> }) {
  const entries = Object.entries(data).filter(([, value]) => Number(value) > 0);
  const total = entries.reduce((sum, [, value]) => sum + Number(value), 0);
  if (entries.length === 0 || total <= 0) return null;
  return (
    <div className="mt-2.5">
      <div className="flex h-1.5 w-full overflow-hidden rounded-full bg-ink/8">
        {entries.map(([name, value]) => (
          <span key={name} className={ELEMENT_BAR[name] ?? "bg-ink/25"}
                style={{ width: `${(Number(value) / total) * 100}%` }} />
        ))}
      </div>
      <div className="mt-1 flex flex-wrap gap-x-2.5 text-[11px] text-ink/45">
        {entries.map(([name, value]) => (
          <span key={name}>{name} {Math.round(Number(value))}</span>
        ))}
      </div>
    </div>
  );
}

export default function ReadingOverview({ charts }: { charts: ReadingChart[] }) {
  const shown = charts.filter((chart) => (chart.payload?.facts?.length ?? 0) > 0);
  if (shown.length === 0) return null;

  // 时间条：只取盘里现成的时间刻度（八字的当前大运/流年、紫微的大限），
  // 不在这里做"几年后"的算术——那会变成一套新的推算口径。
  const clock: { label: string; value: string }[] = [];
  const factOf = (kind: string, key: string) =>
    charts.find((chart) => chart.kind === kind)?.payload?.facts
      ?.find((fact) => fact.k === key)?.v ?? "";
  const dayun = factOf("bazi", "大运");
  const daxian = factOf("ziwei", "大限");
  const liunian = factOf("ziwei", "流年") || factOf("bazi", "流年");
  if (daxian) clock.push({ label: "大限", value: daxian });
  if (dayun) clock.push({ label: "大运", value: dayun });
  if (liunian) clock.push({ label: "流年", value: liunian });

  return (
    <section className="rise mt-12">
      <div className="mb-4 flex flex-wrap items-baseline justify-between gap-3">
        <p className="label">三盘一瞥</p>
        <span className="text-[11px] tracking-[0.12em] text-ink/35">同一件事，三种读法</span>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {shown.map((chart) => {
          const payload = chart.payload ?? {};
          return (
            <article key={chart.kind}
                     className="flex flex-col rounded-lg border border-ink/12 bg-white/70 p-4">
              <header className="flex items-center gap-2 text-ink/50">
                <Mark kind={chart.kind} />
                <span className="text-[12px] tracking-[0.2em]">
                  {KIND_TITLE[chart.kind] ?? chart.kind}
                </span>
              </header>

              {/* 八字：八个字就是这张脸。紫微/星盘没有等价物，就不硬凑。 */}
              {payload.pillars && payload.pillars.length > 0 && (
                <div className="mt-3 grid grid-cols-4 gap-1">
                  {payload.pillars.map((pillar) => (
                    <div key={pillar.label} className="text-center">
                      <div className="text-[10.5px] text-ink/35">{pillar.label}</div>
                      <div className={`text-[17px] font-medium leading-tight ${WUXING[pillar.gan_wuxing] ?? ""}`}>
                        {pillar.gan}
                      </div>
                      <div className={`text-[17px] font-medium leading-tight ${WUXING[pillar.zhi_wuxing] ?? ""}`}>
                        {pillar.zhi}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              <dl className="mt-3 space-y-1.5">
                {(payload.facts ?? []).map((fact) => (
                  <div key={fact.k} className="flex items-baseline gap-2">
                    <dt className="w-16 shrink-0 text-[11.5px] tracking-[0.06em] text-ink/40">
                      {fact.k}
                    </dt>
                    <dd className="min-w-0 flex-1 text-[13px] leading-relaxed text-ink/80">
                      {fact.v}
                    </dd>
                  </div>
                ))}
              </dl>

              {payload.sihua && payload.sihua.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {payload.sihua.map((item) => (
                    <span key={item.kind}
                          className={`rounded border px-1.5 py-0.5 text-[11.5px] ${
                            SIHUA_TONE[item.kind] ?? "border-ink/20 text-ink/50"}`}>
                      {item.kind} {item.star}
                    </span>
                  ))}
                </div>
              )}

              {payload.elements && <ElementBar data={payload.elements} />}
            </article>
          );
        })}
      </div>

      {clock.length > 0 && (
        <div className="mt-3 flex flex-wrap items-stretch gap-0 overflow-hidden rounded-lg border border-ink/12">
          <span className="flex items-center px-3 text-[11px] tracking-[0.16em] text-ink/35">
            现在
          </span>
          {clock.map((item, index) => (
            <div key={item.label}
                 className={`flex-1 basis-40 border-l border-ink/10 px-3 py-2.5 ${
                   index === clock.length - 1 ? "bg-[#8f241c]/[0.035]" : ""}`}>
              <div className="text-[11.5px] tracking-[0.1em] text-ink/40">{item.label}</div>
              <div className="mt-1 text-[13px] text-ink/85">{item.value}</div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
