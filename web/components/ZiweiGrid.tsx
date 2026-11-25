"use client";

import KnowledgeList from "@/components/KnowledgeList";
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
    <div>
      <div className="grid grid-cols-4 grid-rows-4 gap-px overflow-hidden rounded-lg border border-ink/15 bg-ink/10 text-[11px]">
        {cells.map((cell) => (
          <div
            key={`${cell.palace}-${cell.branch}`}
            style={{ gridRow: cell.row + 1, gridColumn: cell.col + 1 }}
            className={[
              "flex min-h-[132px] flex-col gap-1 bg-white p-1.5",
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

            {/* 38 杂曜：比辅星更淡一档。版面上靠字重和浓度分层，
                不靠颜色——用色区分星等会让整张盘变成调色板。 */}
            {cell.adjective.length > 0 && (
              <div className="flex flex-wrap gap-x-1 text-[9.5px] leading-tight text-ink/40">
                {cell.adjective.map((name) => (
                  <span key={name}>{name}</span>
                ))}
              </div>
            )}

            {/* 四颗十二神：长生、博士、将前、岁前，每宫各一颗。
                传统排盘把这一排写在角落，本盘用发丝线隔开，避免与杂曜混成一团。

                **每颗都带标签，不能只按顺序拼一串。**
                这几组同名很多：博士十二神与岁前十二神都有「小耗」「大耗」「病符」，
                所以「临官·小耗·劫煞·小耗」这种无标签串会被读成本盘画重了。
                拆成两行、各带二字标签，多花一行高度，换掉一个必然被误读的写法。 */}
            <div className="mt-auto space-y-0.5 border-t border-ink/[0.07] pt-1 text-[9px] leading-[1.3] text-ink/45">
              <div className="flex items-center justify-between gap-1">
                <span>
                  <span className="text-ink/30">长生</span> {cell.changsheng || "—"}
                  <span className="mx-1 text-ink/20">·</span>
                  <span className="text-ink/30">博士</span> {cell.boshi || "—"}
                </span>
                <span className="shrink-0 text-ink/60">{cell.palace}</span>
              </div>
              <div>
                <span className="text-ink/30">将前</span> {cell.jiangqian || "—"}
                <span className="mx-1 text-ink/20">·</span>
                <span className="text-ink/30">岁前</span> {cell.suiqian || "—"}
                {cell.is_body && <span className="ml-1 text-jade">身</span>}
              </div>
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

      <p className="mt-2 text-[10px] leading-relaxed text-ink/40">
        格内：主星加粗、辅星居次、杂曜（年/月/日/时四系）更淡；最后两行为
        <span className="text-ink/60"> 长生 / 博士 / 将前 / 岁前 </span>
        四颗十二神（每宫各一颗，都带标签——博士与岁前同名的「小耗·大耗·病符」不加标签会看起来像画重了）。
        杂曜不参与四化，所以不带禄权科忌标记。将前/岁前只按生年支定，与性别、时辰无关——不是今年的流年神煞。
      </p>

      {view.liunian && <Liunian liunian={view.liunian} />}

      <KnowledgeList items={view.knowledge} />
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

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between gap-2">
      <dt className="text-ink/45">{label}</dt>
      <dd className="font-medium text-ink/80">{value}</dd>
    </div>
  );
}
