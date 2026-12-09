"use client";

import { useState } from "react";
import FlyingSihua from "@/components/FlyingSihua";
import KnowledgeList from "@/components/KnowledgeList";
import { MUTAGEN_FULL, MUTAGEN_STYLE } from "@/lib/ziweiStyle";
import type { ZiweiView } from "@/lib/charttypes";

/**
 * 亮度七档：庙 → 旺 → 得 → 利 → 平 → 不 → 陷。
 *
 * 这是斗数最基础的一层信息（同一颗星落不同宫，强弱差很多），
 * 引擎在 `engine/ziwei/constants.py::BRIGHTNESS` 里早就算好了，视图层到这里才通。
 * **只表示星曜在此宫的明暗，不是吉凶判决**——所以配色只在红/绿/灰三档内做浓淡，
 * 不做红绿灯，免得被读成"庙就好、陷就坏"。
 */
const BRIGHT_TICKS: Record<string, number> = { 庙: 5, 旺: 5, 得: 4, 利: 3, 平: 2, 不: 1, 陷: 1 };
const BRIGHT_TONE: Record<string, string> = {
  庙: "bg-[#8f241c]/12 text-[#8f241c]",
  旺: "bg-[#8f241c]/10 text-[#8f241c]/90",
  得: "bg-[#4a6b5c]/12 text-[#3d5a4c]",
  利: "bg-[#4a6b5c]/10 text-[#3d5a4c]/90",
  平: "bg-ink/[0.07] text-ink/55",
  不: "bg-ink/[0.06] text-ink/45",
  陷: "bg-ink/[0.09] text-ink/40",
};

const BRANCHES = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"];

/**
 * 宫格底色：四档**实色**，不用透明叠加。
 *
 * 早先写成 `bg-[#fdfbf6] bg-jade/[0.035]`，两层的 alpha 会互相覆盖，
 * 高亮宫算出来的颜色反而比未高亮的更深更灰（截图里像"脏了一块"）。
 */
const CELL_BG = {
  plain: "bg-[#fdfbf6]",
  sanfang: "bg-[#f2f5ec]",
  lit: "bg-[#e7eede]",
  soul: "bg-[#faf2e6]",
};

/** 三合组：申子辰 / 巳酉丑 / 寅午戌 / 亥卯未——地支序 `index % 4` 恰好分组 */
function trineOf(branch: string): number {
  const index = BRANCHES.indexOf(branch);
  return index < 0 ? -1 : index % 4;
}

/** 对宫：相隔六位 */
function oppositeOf(branch: string): string {
  const index = BRANCHES.indexOf(branch);
  return index < 0 ? "" : BRANCHES[(index + 6) % 12];
}

/**
 * 紫微斗数本命盘：4×4 环 + 中宫。
 *
 * 版面分层（由重到轻，不靠颜色堆）：
 *   宫名 + 命/身标记 › 主星（名 + 亮度 + 四化）› 辅星 › 杂曜 › 长生/博士/将前/岁前
 * 交互：悬停任一宫 → 同时点亮它的三方四正（同三合组 + 对宫），这是读盘最基本的动作，
 * 以前只能靠肉眼数格子。
 */
export default function ZiweiGrid({ view, compact = false, onEnableFlying }: {
  view: ZiweiView;
  compact?: boolean;
  /** 解读页能按需重取带飞化图层的盘；报告页的盘是快照，不传 */
  onEnableFlying?: () => void;
}) {
  const { cells, center } = view;
  const [hover, setHover] = useState<string | null>(null);

  const palaceOf = new Map(cells.map((cell) => [cell.branch, cell.palace]));
  // 当前大限 / 流年命宫：盘上标出来，否则"今年落在哪一宫"要回头数
  const daxianRange = view.liunian?.daxian?.range ?? [];
  const liunianBranch = view.liunian?.soul?.branch ?? "";
  const hoverTrine = hover ? trineOf(hover) : -1;
  const hoverOpposite = hover ? oppositeOf(hover) : "";

  return (
    <div>
      {!compact && (
        <div className="mb-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[10px] text-ink/45">
          <span className="flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-accent/80" />命宫
          </span>
          <span className="flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-jade/70" />三方四正（命宫）
          </span>
          <span className="text-ink/30">|</span>
          <span className="flex items-center gap-1">
            {(["禄", "权", "科", "忌"] as const).map((kind) => (
              <span key={kind} className={`rounded-[2px] px-1 text-[9px] ${MUTAGEN_STYLE[kind]}`}>
                {kind}
              </span>
            ))}
            生年四化
          </span>
        </div>
      )}

      <div className={compact ? "pb-1" : "-mx-1 overflow-x-auto pb-1"}>
      <div className={`grid grid-cols-4 grid-rows-4 gap-px overflow-hidden rounded-sm border border-ink/25 bg-ink/20 ${
        compact ? "w-full" : "min-w-[560px]"
      }`}>
        {cells.map((cell) => {
          const minorStars = compact ? cell.minor.filter((star) => star.mutagen) : cell.minor;
          const isDecadal = daxianRange.length === 2
            && cell.decadal[0] === daxianRange[0] && cell.decadal[1] === daxianRange[1];
          const isLiunian = Boolean(liunianBranch) && cell.branch === liunianBranch;
          // 空宫借对宫：把对宫的主星写出来，否则"空宫"三个字等于没说
          const borrowed = cell.major.length === 0
            ? (cells.find((item) => item.branch === oppositeOf(cell.branch))?.major ?? [])
              .map((star) => star.name)
            : [];
          const lit = Boolean(hover) && (
            cell.branch === hover
            || cell.branch === hoverOpposite
            || (hoverTrine >= 0 && trineOf(cell.branch) === hoverTrine)
          );
          return (
            <div
              key={`${cell.palace}-${cell.branch}`}
              style={{ gridRow: cell.row + 1, gridColumn: cell.col + 1 }}
              onMouseEnter={() => setHover(cell.branch)}
              onMouseLeave={() => setHover(null)}
              className={[
                "relative flex flex-col transition-colors",
                compact ? "min-h-[104px] px-1.5 py-1" : "min-h-[132px] px-2 py-1.5",
                cell.is_soul ? "ring-1 ring-inset ring-accent/40" : "",
                lit ? CELL_BG.lit : cell.is_soul ? CELL_BG.soul
                  : cell.sanfang ? CELL_BG.sanfang : CELL_BG.plain,
              ].join(" ")}
            >
              {/* 头部：宫名 + 命/身 + 干支与大限 */}
              <div className={`flex items-baseline justify-between gap-1 ${compact ? "flex-wrap gap-y-0.5" : ""}`}>
                <span className={`flex items-baseline ${compact ? "flex-wrap gap-0.5" : "gap-1"}`}>
                  <span className={`font-medium text-ink/85 ${compact
                    ? "text-[11px] tracking-[0.08em]"
                    : "text-[12.5px] tracking-[0.16em]"}`}>
                    {cell.palace}
                  </span>
                  {cell.is_soul && (
                    <span className="rounded-[2px] bg-accent px-1 text-[8.5px] leading-[14px] text-white">
                      命
                    </span>
                  )}
                  {cell.is_body && (
                    <span className="rounded-[2px] border border-jade/60 px-1 text-[8.5px] leading-[13px] text-jade">
                      身
                    </span>
                  )}
                  {isDecadal && (
                    <span className="rounded-[2px] border border-[#8a7442]/50 px-1 text-[8.5px] leading-[13px] text-[#8a6a2a]">
                      大限
                    </span>
                  )}
                  {isLiunian && (
                    <span className="rounded-[2px] border border-ink/25 px-1 text-[8.5px] leading-[13px] text-ink/55">
                      流年
                    </span>
                  )}
                </span>
                {!compact && (
                  <span className="shrink-0 text-[9.5px] tabular-nums text-ink/40">
                    {cell.stem}
                    {cell.branch}
                    {cell.decadal.length > 0 && (
                      <span className="text-ink/30"> · {cell.decadal[0]}–{cell.decadal[1]}</span>
                    )}
                  </span>
                )}
              </div>

              {/* 主星：一颗一行，名 + 亮度 + 四化 */}
              <div className="mt-1.5 space-y-[3px]">
                {cell.major.map((star) => (
                  <div key={star.name} className="flex items-center gap-1.5">
                    <span className={`font-semibold leading-[1.35] tracking-[0.08em] text-ink ${
                      compact ? "text-[13px]" : "text-[14px]"
                    }`}>
                      {star.name}
                    </span>
                    {!compact && star.brightness && <BrightnessBadge level={star.brightness} />}
                    {star.mutagen && <Mutagen kind={star.mutagen} />}
                  </div>
                ))}
                {cell.major.length === 0 && (
                  <span className="text-[10.5px] leading-[1.5] text-ink/35">
                    空宫
                    {palaceOf.get(oppositeOf(cell.branch))
                      ? ` · 借对宫${palaceOf.get(oppositeOf(cell.branch))}`
                      : ""}
                    {borrowed.length > 0 && (
                      <span className="text-ink/45">（{borrowed.join(" ")}）</span>
                    )}
                  </span>
                )}
              </div>

              {/* 辅星：与主星拉开一档字重 */}
              {minorStars.length > 0 && (
                <div className="mt-1 flex flex-wrap items-center gap-x-1.5 gap-y-0.5">
                  {minorStars.map((star) => (
                    <span key={star.name} className={`flex items-center gap-0.5 leading-[1.5] text-ink/65 ${
                      compact ? "text-[10px]" : "text-[11px]"
                    }`}>
                      {star.name}
                      {!compact && star.brightness && (
                        <span className="text-[8.5px] text-ink/35">{star.brightness}</span>
                      )}
                      {star.mutagen && <Mutagen kind={star.mutagen} variant={compact ? "compactMinor" : "minor"} />}
                    </span>
                  ))}
                </div>
              )}

              {/* 杂曜：38 颗年/月/日/时四系，不参与四化 */}
              {!compact && cell.adjective.length > 0 && (
                <div className="mt-0.5 flex flex-wrap gap-x-1 text-[9.5px] leading-[1.4] text-ink/35">
                  {cell.adjective.map((name) => (
                    <span key={name}>{name}</span>
                  ))}
                </div>
              )}

              {/* 四颗十二神：每宫各一颗，都带二字标签。
                  博士与岁前同名的「小耗·大耗·病符」不加标签会看起来像画重了。 */}
              {!compact && (
                <div className="mt-auto grid grid-cols-2 gap-x-2 gap-y-[1px] border-t border-ink/[0.07] pt-1 text-[9px] leading-[1.45]">
                  <God label="长生" value={cell.changsheng} />
                  <God label="博士" value={cell.boshi} />
                  <God label="将前" value={cell.jiangqian} />
                  <God label="岁前" value={cell.suiqian} />
                </div>
              )}
            </div>
          );
        })}

        {/* 中宫：不参与排布，占 2×2 */}
        <div
          style={{ gridRow: "2 / span 2", gridColumn: "2 / span 2" }}
          className="relative flex flex-col justify-center gap-3 bg-ink/[0.02] px-6 py-4"
        >
          <span aria-hidden
                className="absolute right-5 top-4 flex h-10 w-10 items-center justify-center
                           bg-seal text-[15px] leading-none text-[#f6ecd6]">命</span>
          <svg aria-hidden viewBox="0 0 200 200"
               className="pointer-events-none absolute inset-0 m-auto h-[300px] w-[300px] opacity-[0.05]">
            <circle cx="100" cy="100" r="92" fill="none" stroke="currentColor" strokeWidth="0.6" />
            {Array.from({ length: 24 }, (_, index) => {
              const angle = (index * Math.PI) / 12;
              const long = index % 2 === 0;
              const outer = 92;
              const inner = long ? 82 : 87;
              return (
                <line key={index}
                      x1={100 + inner * Math.cos(angle)} y1={100 + inner * Math.sin(angle)}
                      x2={100 + outer * Math.cos(angle)} y2={100 + outer * Math.sin(angle)}
                      stroke="currentColor" strokeWidth={long ? 0.7 : 0.4} />
              );
            })}
          </svg>

          <div className="relative text-center">
            <div className="text-[10px] tracking-[0.5em] text-ink/35">紫微斗数</div>
            <div className="mt-1 text-[13px] tracking-[0.34em] text-ink/70">本命盘</div>
          </div>

          {!compact && (
            <dl className="grid grid-cols-2 gap-x-5 gap-y-1.5 text-[11px]">
              <CenterRow label="命宫" value={`${center.soul_palace_ganzhi}（${center.soul_branch}）`} />
              <CenterRow label="身宫" value={center.body_branch} />
              <CenterRow label="五行局" value={center.five_elements} />
              <CenterRow label="命宫纳音" value={center.soul_palace_nayin || "—"} />
              <CenterRow label="命主" value={center.soul_star || "—"} />
              <CenterRow label="身主" value={center.body_star || "—"} />
              <CenterRow label="紫微" value={center.ziwei_branch} />
              <CenterRow label="天府" value={center.tianfu_branch} />
            </dl>
          )}

          <div className="border-t border-ink/[0.08] pt-2.5">
            <div className="mb-1.5 text-center text-[9.5px] tracking-[0.2em] text-ink/35">
              生年四化
            </div>
            <div className="flex flex-wrap justify-center gap-1">
              {Object.entries(center.sihua).map(([kind, star]) => (
                <span
                  key={kind}
                  className="inline-flex items-center gap-1 rounded-[3px] border border-ink/10 bg-ink/[0.04] px-1.5 py-0.5 text-[10px] text-ink/75"
                >
                  <span className={`rounded-[2px] px-1 text-[9px] ${MUTAGEN_STYLE[kind] ?? "bg-ink/10"}`}>
                    {kind}
                  </span>
                  {star}
                </span>
              ))}
            </div>
          </div>

          {!compact && center.soul_four?.branches && (
            <div className="text-center text-[10px] leading-[1.7] text-ink/45">
              <span className="tracking-[0.14em] text-ink/35">命宫三方四正</span>
              <br />
              {center.soul_four.branches.split("").join(" ")}
              {center.soul_four.names && (
                <span className="text-ink/40"> · {center.soul_four.names}</span>
              )}
            </div>
          )}
        </div>
      </div>
      </div>

      {!compact && (
        <details className="group mt-2.5 text-[10px] leading-relaxed text-ink/45">
          <summary className="cursor-pointer list-none text-ink/50 transition-colors hover:text-ink/75">
            <span className="mr-1 inline-block transition-transform group-open:rotate-90">›</span>
            图例与读法
          </summary>
          <div className="mt-1.5 space-y-1 border-l border-ink/10 pl-2.5">
            <p>
              主星加粗并带亮度条（庙 → 陷 五格，只是明暗，不是吉凶）；辅星居次；杂曜（年/月/日/时四系）更淡，
              不参与四化，所以不带禄权科忌标记。
            </p>
            <p>
              最后一行是<span className="text-ink/60"> 长生 / 博士 / 将前 / 岁前 </span>
              四颗十二神，每宫各一颗，都带二字标签——博士与岁前同名的「小耗·大耗·病符」不加标签会看起来像画重了。
              将前/岁前只按生年支定，与性别、时辰无关，不是今年的流年神煞。
            </p>
            <p>悬停任一宫会点亮它的三方四正（同三合组 + 对宫）。空宫标注「借对宫」，只是读法提示，不表示该宫无内容。</p>
          </div>
        </details>
      )}

      {!compact && view.liunian && <Liunian liunian={view.liunian} />}

      {/* 宫干飞化：飞星派的另一套读法，默认折叠、与生年四化分开摆。
          没有这一层时它也占位——写"本次未启用"，而不是留白。 */}
      {!compact && (
        <>
          <FlyingSihua flying={view.flying} onEnable={onEnableFlying} />
          <KnowledgeList items={view.knowledge} />
        </>
      )}
    </div>
  );
}

/** 亮度：五格递增的竖条 + 档位字。竖条给相对感，字给传统叫法。 */
function BrightnessBadge({ level }: { level: string }) {
  const filled = BRIGHT_TICKS[level] ?? 0;
  return (
    <span
      className={`flex items-center gap-1 rounded-[2px] px-1 py-[1px] text-[9.5px] leading-[12px] ${
        BRIGHT_TONE[level] ?? "bg-ink/[0.06] text-ink/45"
      }`}
      title={`亮度「${level}」（庙→旺→得→利→平→不→陷）`}
    >
      {level}
      <span className="flex items-end gap-[1.5px]">
        {[1, 2, 3, 4, 5].map((step) => (
          <span
            key={step}
            style={{ height: `${2.5 + step * 1.6}px` }}
            className={`w-[3px] rounded-[1px] ${
              step <= filled ? "bg-current" : "bg-black/10"
            }`}
          />
        ))}
      </span>
    </span>
  );
}

const MUTAGEN_SIZE = {
  major: "px-1 text-[9px] leading-[14px]",
  minor: "px-[2px] text-[8px] leading-[12px]",
  compactMinor: "px-[2px] text-[10px] leading-[12px]",
};

function Mutagen({ kind, variant = "major" }: { kind: string; variant?: keyof typeof MUTAGEN_SIZE }) {
  return (
    <span
      title={MUTAGEN_FULL[kind] ?? kind}
      className={`rounded-[2px] ${MUTAGEN_SIZE[variant]} ${
        MUTAGEN_STYLE[kind] ?? "bg-ink/10"
      }`}
    >
      {kind}
    </span>
  );
}

function God({ label, value }: { label: string; value: string }) {
  return (
    <span className="flex items-baseline gap-1 truncate">
      <span className="text-[8.5px] text-ink/45">{label}</span>
      <span className="text-ink/50">{value || "—"}</span>
    </span>
  );
}

function CenterRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-2 border-b border-ink/[0.06] pb-[3px]">
      <dt className="shrink-0 text-ink/40">{label}</dt>
      <dd className="truncate font-medium text-ink/80">{value}</dd>
    </div>
  );
}

/** 流年块：模型在报告里会谈流年，盘面上就必须查得到这些数。
 *  放在本命十二宫之下、传统读法之上——它是"另一张盘"，不是本命的注解。 */
function Liunian({ liunian }: { liunian: NonNullable<ZiweiView["liunian"]> }) {
  const { daxian } = liunian;
  return (
    <section className="mt-4 rounded-md border border-ink/12 bg-white p-3">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className="label mb-0">流年</span>
        <span className="text-[13px] font-semibold tracking-wide text-ink">
          {liunian.year_ganzhi} 年
        </span>
        <span className="text-[11px] text-ink/55">
          {liunian.solar} · {liunian.lunar} · 虚岁 {liunian.nominal_age ?? "—"}
        </span>
        <span className="text-[11px] text-ink/45">
          大限 {daxian.range.length ? `${daxian.range[0]}–${daxian.range[1]}（${daxian.label}）` : "未起运"}
        </span>
      </div>

      <dl className="mt-2 grid gap-x-4 gap-y-1 text-[11px] sm:grid-cols-2">
        <div className="flex justify-between gap-2">
          <dt className="text-ink/45">流年命宫</dt>
          <dd className="text-ink/80">
            {liunian.soul.branch}（本命{liunian.soul.natal_palace}）
            {liunian.soul.major.length ? ` · ${liunian.soul.major.join("、")}` : " · 无主星"}
          </dd>
        </div>
      </dl>

      <div className="mt-2 flex flex-wrap items-center gap-1.5">
        <span className="text-[10px] text-ink/45">流年四化</span>
        {liunian.sihua.map((item) => (
          <span
            key={item.kind}
            className="inline-flex items-center gap-1 rounded-sm border border-ink/10 px-1.5 py-0.5 text-[10px] text-ink/70"
            title={`流年${item.kind}：${item.star}${item.palace ? ` 在${item.palace}（${item.branch}）` : "（本盘星曜表里没有这颗）"}`}
          >
            <span className={`rounded-sm px-1 text-[9px] ${MUTAGEN_STYLE[item.kind] ?? "bg-ink/10"}`}>
              {item.kind}
            </span>
            {item.star}
            <span className="text-ink/45">{item.palace ? `${item.palace}` : "未落宫"}</span>
          </span>
        ))}
      </div>

      {/* 流曜：11 颗，只随流年干支变。单列一行，与四化分开——
          四化是"哪几颗星起了作用"，流曜是"哪些小星今年挪到了哪"，
          两者的读法完全不同，混在一排会被当成同一类证据。 */}
      <div className="mt-2 flex flex-wrap items-center gap-1.5">
        <span className="text-[10px] text-ink/45">流曜</span>
        {liunian.flow_stars.map((item) => (
          <span
            key={item.name}
            className="inline-flex items-center gap-1 rounded-sm border border-ink/10 px-1.5 py-0.5 text-[10px] text-ink/70"
            title={`${item.name} 落在${item.branch}（本命${item.palace}）`}
          >
            {item.name}
            <span className="text-ink/45">
              {item.branch}
              {item.palace ? `·${item.palace}` : ""}
            </span>
          </span>
        ))}
      </div>

      {liunian.warnings.length > 0 && (
        <ul className="mt-2 space-y-0.5 text-[10px] leading-relaxed text-rouge">
          {liunian.warnings.map((text) => (
            <li key={text}>· {text}</li>
          ))}
        </ul>
      )}

      <p className="mt-2 text-[10px] leading-relaxed text-ink/40">
        {liunian.note} 流曜只随流年干支变，与生年、性别、时辰无关；大限运曜与流月及以下不排。
      </p>
    </section>
  );
}


