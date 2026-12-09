"use client";

import { useId, useState } from "react";
import FlyingSihua from "@/components/FlyingSihua";
import KnowledgeList from "@/components/KnowledgeList";
import { MUTAGEN_FULL } from "@/lib/ziweiStyle";
import type { ZiweiStar, ZiweiView } from "@/lib/charttypes";

const BRANCHES = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"];
const BRANCH_ELEMENTS = ["水", "土", "木", "木", "土", "火", "火", "土", "金", "金", "土", "水"];
const ELEMENT_TONE: Record<string, string> = {
  木: "text-element-wood", 火: "text-element-fire", 土: "text-element-earth",
  金: "text-element-metal", 水: "text-element-water",
};

export default function ZiweiGrid({ view, compact = false, onEnableFlying }: {
  view: ZiweiView;
  compact?: boolean;
  onEnableFlying?: () => void;
}) {
  const { cells, center } = view;
  const detailId = useId();
  const [selection, setSelection] = useState<string | null>(null);
  const [hover, setHover] = useState<string | null>(null);
  const selected = cells.find((cell) => cell.branch === selection)
    ?? cells.find((cell) => cell.is_soul) ?? cells[0];
  const activeIndex = BRANCHES.indexOf(hover ?? selected?.branch ?? "");
  const opposite = selected
    ? cells.find((cell) => cell.branch === BRANCHES[(BRANCHES.indexOf(selected.branch) + 6) % 12])
    : undefined;
  const daxianRange = view.liunian?.daxian?.range ?? [];

  return (
    <div className="p3-ziwei">
      <div className="p3-ziwei-grid" data-ziwei-grid aria-label="紫微十二宫">
        {cells.map((cell) => {
          const branchIndex = BRANCHES.indexOf(cell.branch);
          const element = BRANCH_ELEMENTS[branchIndex];
          const linked = activeIndex >= 0 && branchIndex >= 0
            && (branchIndex % 4 === activeIndex % 4 || branchIndex === (activeIndex + 6) % 12);
          const transformations = [...cell.major, ...cell.minor].filter((star) => star.mutagen);
          return (
            <button key={cell.branch} type="button" className="p3-palace" data-palace={cell.palace}
                    data-linked={linked} aria-pressed={cell.branch === selected?.branch}
                    aria-controls={detailId}
                    style={{ gridRow: cell.row + 1, gridColumn: cell.col + 1 }}
                    onMouseEnter={() => setHover(cell.branch)} onMouseLeave={() => setHover(null)}
                    onClick={() => setSelection(cell.branch)}>
              <span className="p3-palace-heading">
                {cell.palace}
                {element && <i className={ELEMENT_TONE[element]} title={`${cell.branch}属${element}`} />}
              </span>
              <span className="p3-palace-stars">
                {cell.major.length ? cell.major.map((star) => <span key={star.name}>{star.name}</span>) : (
                  <span className="p3-empty-palace">空宫</span>
                )}
              </span>
              {transformations.length > 0 && (
                <span className="p3-palace-mutations">
                  {transformations.map((star) => <Mutagen key={star.name} kind={star.mutagen} star={star.name} />)}
                </span>
              )}
            </button>
          );
        })}
        <div className="p3-ziwei-center">
          <svg viewBox="0 0 120 120" className="p3-ziwei-orbit" aria-hidden="true">
            <circle cx="60" cy="60" r="57" />
            <circle cx="60" cy="60" r="44" />
            {BRANCHES.map((branch, index) => (
              <path key={branch} d="M60 3v9" transform={`rotate(${index * 30} 60 60)`} />
            ))}
          </svg>
          <div className="p3-ziwei-stamp" aria-label={`命宫在${center.soul_branch}，身宫在${center.body_branch}`}>
            <span>命</span><span>身</span>
          </div>
          <p className="text-note text-muted">{center.five_elements}</p>
        </div>
      </div>

      {selected && (
        <section id={detailId} className="p3-palace-detail" data-palace-detail aria-live="polite">
          <header className="flex flex-wrap items-baseline justify-between gap-2">
            <h4 className="text-label">{selected.palace}细目</h4>
            <span className="text-note text-muted">
              {[selected.stem + selected.branch, selected.is_soul ? "命宫" : "", selected.is_body ? "身宫" : "",
                selected.decadal.length >= 2 ? `大限 ${selected.decadal.join("–")}` : "",
                daxianRange.length >= 2 && daxianRange.every((age, index) => age === selected.decadal[index]) ? "当前大限" : "",
                selected.branch === view.liunian?.soul.branch ? "流年命宫" : ""].filter(Boolean).join(" · ")}
            </span>
          </header>
          <dl className="p3-palace-facts">
            <Detail label="主星">
              {selected.major.length ? <StarNames stars={selected.major} /> : (
                opposite ? `空宫 · 借对宫${opposite.palace}${opposite.major.length ? `（${opposite.major.map((star) => star.name).join("、")}）` : ""}` : "空宫"
              )}
            </Detail>
            <Detail label="辅星"><StarNames stars={selected.minor} /></Detail>
            {selected.adjective.length > 0 && <Detail label="杂曜">{selected.adjective.join("、")}</Detail>}
            <Detail label="十二神">
              {[
                ["长生", selected.changsheng], ["博士", selected.boshi],
                ["将前", selected.jiangqian], ["岁前", selected.suiqian],
              ].map(([label, value]) => <span key={label}>{label} {value || "—"}</span>)}
            </Detail>
          </dl>
        </section>
      )}

      {!compact && (
        <details className="p3-chart-details">
          <summary>命身、流年与图层</summary>
          <dl className="p3-palace-facts">
            <Detail label="命宫">{center.soul_palace_ganzhi} · {center.soul_palace_nayin}</Detail>
            <Detail label="身宫">{center.body_branch}</Detail>
            <Detail label="命主 / 身主">{center.soul_star} / {center.body_star}</Detail>
            <Detail label="紫微 / 天府">{center.ziwei_branch} / {center.tianfu_branch}</Detail>
            {center.soul_four && <Detail label="三方四正">{center.soul_four.branches} · {center.soul_four.names}</Detail>}
            <Detail label="生年四化">
              {Object.entries(center.sihua ?? {}).map(([kind, star]) => (
                <span key={kind}><Mutagen kind={kind} /> {star}</span>
              ))}
            </Detail>
          </dl>
          <p className="mt-2 text-note text-muted">
            主星亮度由庙至陷，表示明暗。将前、岁前按生年支定。
          </p>
          {view.liunian && <Liunian liunian={view.liunian} />}
          <FlyingSihua flying={view.flying} onEnable={onEnableFlying} />
          <KnowledgeList items={view.knowledge} />
        </details>
      )}
    </div>
  );
}

function Mutagen({ kind, star }: { kind: string; star?: string }) {
  return (
    <span className="p3-mutagen" data-kind={kind} title={[star, MUTAGEN_FULL[kind] ?? kind].filter(Boolean).join(" · ")}>
      {kind}
    </span>
  );
}

function StarNames({ stars }: { stars: ZiweiStar[] }) {
  if (!stars.length) return "—";
  return stars.map((star) => (
    <span key={star.name}>
      {star.name}{star.brightness && <span className="text-muted"> {star.brightness}</span>}
      {star.mutagen && <> <Mutagen kind={star.mutagen} /></>}
    </span>
  ));
}

function Detail({ label, children }: { label: string; children: React.ReactNode }) {
  return <div><dt>{label}</dt><dd>{children}</dd></div>;
}

/** 流年块：模型在报告里会谈流年，盘面上就必须查得到这些数。
 *  放在本命十二宫之下、传统读法之上——它是"另一张盘"，不是本命的注解。 */
function Liunian({ liunian }: { liunian: NonNullable<ZiweiView["liunian"]> }) {
  const { daxian } = liunian;
  return (
    <section className="mt-4 rounded-md border border-ink/12 bg-surface p-3">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className="label mb-0">流年</span>
        <span className="text-note font-semibold tracking-wide text-ink">
          {liunian.year_ganzhi} 年
        </span>
        <span className="text-note text-muted">
          {liunian.solar} · {liunian.lunar} · 虚岁 {liunian.nominal_age ?? "—"}
        </span>
        <span className="text-note text-muted">
          大限 {daxian.range.length ? `${daxian.range[0]}–${daxian.range[1]}（${daxian.label}）` : "未起运"}
        </span>
      </div>

      <dl className="mt-2 grid gap-x-4 gap-y-1 text-note sm:grid-cols-2">
        <div className="flex justify-between gap-2">
          <dt className="text-muted">流年命宫</dt>
          <dd className="text-ink/80">
            {liunian.soul.branch}（本命{liunian.soul.natal_palace}）
            {liunian.soul.major.length ? ` · ${liunian.soul.major.join("、")}` : " · 无主星"}
          </dd>
        </div>
      </dl>

      <div className="mt-2 flex flex-wrap items-center gap-1.5">
        <span className="text-note text-muted">流年四化</span>
        {liunian.sihua.map((item) => (
          <span
            key={item.kind}
            className="inline-flex items-center gap-1 rounded-sm border border-ink/10 px-1.5 py-0.5 text-note text-ink/70"
            title={`流年${item.kind}：${item.star}${item.palace ? ` 在${item.palace}（${item.branch}）` : "（本盘星曜表里没有这颗）"}`}
          >
            <Mutagen kind={item.kind} />
            {item.star}
            <span className="text-muted">{item.palace ? `${item.palace}` : "未落宫"}</span>
          </span>
        ))}
      </div>

      {/* 流曜：11 颗，只随流年干支变。单列一行，与四化分开——
          四化是"哪几颗星起了作用"，流曜是"哪些小星今年挪到了哪"，
          两者的读法完全不同，混在一排会被当成同一类证据。 */}
      <div className="mt-2 flex flex-wrap items-center gap-1.5">
        <span className="text-note text-muted">流曜</span>
        {liunian.flow_stars.map((item) => (
          <span
            key={item.name}
            className="inline-flex items-center gap-1 rounded-sm border border-ink/10 px-1.5 py-0.5 text-note text-ink/70"
            title={`${item.name} 落在${item.branch}（本命${item.palace}）`}
          >
            {item.name}
            <span className="text-muted">
              {item.branch}
              {item.palace ? `·${item.palace}` : ""}
            </span>
          </span>
        ))}
      </div>

      {liunian.warnings.length > 0 && (
        <ul className="mt-2 space-y-0.5 text-note leading-relaxed text-rouge">
          {liunian.warnings.map((text) => (
            <li key={text}>· {text}</li>
          ))}
        </ul>
      )}

      <p className="mt-2 text-note leading-relaxed text-muted">
        {liunian.note} 流曜只随流年干支变，与生年、性别、时辰无关；大限运曜与流月及以下不排。
      </p>
    </section>
  );
}


