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
    <div className="p3-gua-board" data-gua-board>
      <div className="p3-gua-primary">
        <div className="p3-gua-name">
          <div className="text-note text-muted">本卦{primary?.number != null && ` · 第 ${primary.number} 卦`}</div>
          <h3>{cast.primary_text ?? "—"}</h3>
        </div>
        <div className="p3-gua-lines" aria-label="本卦六爻">
          {[...lines].reverse().map((line) => (
            <div key={line.position ?? line.label} data-yao-line={line.label} data-moving={moving.has(line.label ?? "")}>
              <YaoLine yang={Boolean(line.yang)} moving={moving.has(line.label ?? "")} label={line.label ?? "—"} />
            </div>
          ))}
          {lines.length === 0 && <p className="text-note text-muted">六爻数据未到（—）</p>}
        </div>
      </div>

      <dl className="p3-gua-variants">
        <div>
          <dt>动爻</dt>
          <dd>{cast.moving_labels?.length ? cast.moving_labels.join("、") : "无动爻"}</dd>
        </div>
        <div>
          <dt>互卦</dt>
          <dd>{hexName(cast.mutual)}</dd>
        </div>
        <div>
          <dt>变卦</dt>
          <dd>{cast.changed ? hexName(cast.changed) : moving.size ? "—" : "无变卦（六爻皆静）"}</dd>
        </div>
      </dl>

      <div className="p3-gua-body-use" data-gua-body-use>
        <p className="flex flex-wrap items-baseline gap-x-2 gap-y-1 text-label">
          <span className="text-note text-muted">体用</span>
          <span className="font-serif">
            <span aria-hidden="true" className="text-seal">{glyphOf(bodyUse.body)} </span>
            {trigramText(bodyUse.body)}{" / "}{trigramText(bodyUse.use)}
            <span aria-hidden="true" className="text-seal"> {glyphOf(bodyUse.use)}</span>
          </span>
          <span>{relation.kind ?? "—"}</span>
          <span className="text-seal">{relation.leaning ?? "—"}</span>
        </p>
        {relation.gloss && <p className="mt-1 text-note text-muted">{relation.gloss}</p>}
        {bodyUse.uncertain && (
          <p className="mt-2 border-l-2 border-seal pl-2.5 text-note text-seal">
            体用不专：{bodyUse.reason ?? "—"}
          </p>
        )}
      </div>
    </div>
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

