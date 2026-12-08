"use client";

import type { GuaCast, GuaHexagram } from "@/lib/reading";
import YaoLine from "@/components/YaoLine";

/**
 * 卦象卡：六爻图 + 本卦 / 互卦 / 变卦 + 体用。
 *
 * 三条纪律，和本项目其他盘面卡一致：
 * 1. **一个数字都不算**。爻的阴阳、动爻是哪几爻、体用是哪两卦、五行关系与倾向，
 *    全部来自引擎的 `cast`（`engine/gua/meihua.py`）。前端只按数据画线，不做取余、
 *    不判生克、不推「变卦」——口径复制到渲染层，就会有两份会各自漂移的读法。
 * 2. **缺字段显示「—」**。静卦没有变卦（`changed: null`）是正常结果，写「无变卦」而不是空着；
 *    字段真缺（数据没到）才写「—」，两者不能混。
 * 3. 六爻图画法是宋版书的"爻"：阳爻一条实线、阴爻断开成两段，动爻点朱并标出爻题。
 *    用原生 div + 边框，不引图表库（本项目零依赖前端图表的惯例）。
 */
export default function GuaCastCard({ cast }: { cast: GuaCast }) {
  const lines = cast.lines ?? [];
  const moving = new Set(cast.moving_labels ?? []);
  const bodyUse = cast.body_use ?? {};
  const relation = bodyUse.relation ?? {};
  const primary = cast.primary;

  return (
    <section className="rise">
      <div className="grid gap-6 sm:grid-cols-[minmax(0,2fr)_minmax(0,3fr)] sm:items-start sm:gap-7">
        {/* 六爻：自下而上画，所以渲染时倒序——第 6 爻在上 */}
        <div className="min-w-0 border rule bg-paper/70 px-3 py-3.5">
          <div className="flex flex-col gap-2">
            {[...lines].reverse().map((line) => (
              <YaoLine
                key={line.position ?? line.label}
                yang={Boolean(line.yang)}
                moving={line.label ? moving.has(line.label) : false}
                label={line.label ?? "—"}
              />
            ))}
          </div>
          {lines.length === 0 && (
            <p className="text-[12px] text-ink/35">六爻数据未到（—）</p>
          )}
        </div>

        {/* 三个卦名 + 体用。窄屏时落到六爻图下面，不并排挤成一条 */}
        <div className="min-w-0">
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
            <span className="font-serif text-[1.35rem] tracking-[0.1em] text-ink/90">
              {cast.primary_text ?? "—"}
            </span>
            {primary?.number != null && (
              <span className="num text-[11px] text-ink/40">第 {primary.number} 卦</span>
            )}
          </div>

          <dl className="mt-3 flex flex-wrap gap-x-7 gap-y-2 text-[12.5px] leading-relaxed">
            <div className="flex items-baseline gap-2">
              <dt className="text-[11px] tracking-[0.14em] text-ink/40">动爻</dt>
              <dd className={cast.moving_labels?.length ? "text-seal" : "text-ink/60"}>
                {cast.moving_labels?.length ? cast.moving_labels.join("、") : "无动爻"}
              </dd>
            </div>
            <div className="flex items-baseline gap-2">
              <dt className="text-[11px] tracking-[0.14em] text-ink/40">互卦</dt>
              <dd className="text-ink/80">{hexName(cast.mutual)}</dd>
            </div>
            <div className="flex items-baseline gap-2">
              <dt className="text-[11px] tracking-[0.14em] text-ink/40">变卦</dt>
              <dd className="text-ink/80">
                {cast.changed
                  ? hexName(cast.changed)
                  : cast.moving_labels?.length ? "—" : "无变卦（六爻皆静）"}
              </dd>
            </div>
          </dl>

          <div className="mt-4 border-t rule pt-3">
            <p className="flex flex-wrap items-baseline gap-x-2 gap-y-1 text-[13px] text-ink/80">
              <span className="text-[11px] tracking-[0.14em] text-ink/60">体用</span>
              <span className="whitespace-nowrap font-serif tracking-[0.04em]">
                <span aria-hidden="true" className="text-base leading-none text-accent">{glyphOf(bodyUse.body)}</span>
                {" "}{trigramText(bodyUse.body)}{" / "}
                <span aria-hidden="true" className="text-base leading-none text-accent">{glyphOf(bodyUse.use)}</span>
                {" "}{trigramText(bodyUse.use)}
              </span>
              <span className="text-ink/30">·</span>
              <span>{relation.kind ?? "—"}</span>
              <span className="text-ink/30">·</span>
              <span className="text-seal">{relation.leaning ?? "—"}</span>
            </p>
            {relation.gloss && (
              <p className="mt-1.5 text-[12.5px] leading-[1.85] text-ink/60">{relation.gloss}</p>
            )}
            {/* 体用不专（上下皆动 / 六爻皆静）时必须写在它旁边：
                这两处正是"看起来有结论、其实取法不成立"的地方 */}
            {bodyUse.uncertain && (
              <p className="mt-2 border-l border-seal/50 pl-2.5 text-[11.5px] leading-relaxed text-seal">
                体用不专：{bodyUse.reason ?? "—"}
              </p>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}

/** 互卦/变卦只给名字：它们没有逐爻数据可画，硬画就要前端自己换算（不做）。 */
function hexName(hexagram: GuaHexagram | null | undefined): string {
  if (!hexagram) return "—";
  return hexagram.full ?? "—";
}

function trigramText(trigram?: { name?: string; element?: string }): string {
  if (!trigram?.name && !trigram?.element) return "—";
  return `${trigram.name ?? ""}${trigram.element ?? ""}`;
}

/** 八个卦符：只在体用这一行当"卦的记号"，不参与任何判定。 */
const TRIGRAM_GLYPH: Record<string, string> = {
  乾: "☰", 兑: "☱", 离: "☲", 震: "☳", 巽: "☴", 坎: "☵", 艮: "☶", 坤: "☷",
};

function glyphOf(trigram?: { name?: string }): string {
  return trigram?.name ? TRIGRAM_GLYPH[trigram.name] ?? "" : "";
}

