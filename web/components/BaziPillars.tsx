"use client";

import KnowledgeList from "@/components/KnowledgeList";
import type { BaziRelation, BaziView } from "@/lib/charttypes";

/** 五行配色：木青 / 火赤 / 土黄 / 金白 / 水玄 */
const WUXING: Record<string, string> = {
  木: "text-element-wood",
  火: "text-element-fire",
  土: "text-element-earth",
  金: "text-element-metal",
  水: "text-element-water",
};

/** 关系名与颜色：冲用朱色（对抗）、刑害用金（摩擦）、其余中性 */
const RELATION_TONE: Record<string, string> = {
  六冲: "text-rouge border-rouge/35",
  天干相冲: "text-rouge border-rouge/35",
  刑: "text-accent border-accent/40",
  六害: "text-accent border-accent/40",
};

export default function BaziPillars({ view, compact }: { view: BaziView; compact?: boolean }) {
  const dayMaster = view.pillars.find((pillar) => pillar.label === "日柱")?.gan;
  return (
    <div className="space-y-2">
      <PillarGrid view={view} compact={compact} />

      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-note text-muted">
        {dayMaster && <span>日主 {dayMaster}</span>}
        {view.strength && <span>日主强弱：{view.strength}</span>}
        {!compact && view.pattern && <span>格局：{view.pattern}</span>}
        {!compact && view.dayun_direction && <span>大运：{view.dayun_direction}</span>}
      </div>

      {!compact && (
        <details className="p3-chart-details space-y-2">
          <summary>取用三法、四柱关系与大运</summary>
          {/* 定格存疑（P5-73）：引擎在月令被合/冲、或出现从/化/专旺特征时给的"可能"级提示。
              刻意紧贴在「格局」下面，而不是折进附录：读者读到"你是正官格"时，最该紧接着看到的
              就是"这条定格哪里不稳"。措辞是引擎原文，界面不加工、不概括，也不把它写成结论。 */}
          {view.pattern_caveats && view.pattern_caveats.length > 0 && (
            <ul className="space-y-0.5 border-l-2 border-[#8a7442]/40 pl-3 text-note leading-[1.9] text-muted">
              {view.pattern_caveats.map((item, index) => (
                <li key={index}>定格存疑：{item}</li>
              ))}
            </ul>
          )}

          {/* 取用三法紧跟在强弱/格局之后：它读的就是"日主强弱 → 取什么"这一条线，
              放在四柱关系与神煞之前，读者顺着往下看不会先被术语打断。 */}
          <YongshenMethods methods={view.yongshen_methods} />

          <Relations items={view.relations} />
          <Shensha shensha={view.shensha} />

          {view.dayun.length > 0 && (
            <div className="flex flex-wrap gap-1 pb-1">
              {view.dayun.map((step, i) => (
                <div key={`${step.ganzhi}-${i}`}
                     className="shrink-0 rounded-sm border border-ink/15 bg-ink/[0.03] px-2 py-1 text-center text-note">
                  <div className="font-medium text-ink/80">{step.ganzhi}</div>
                  <div className="text-muted">{step.start_age ?? "—"} 岁起</div>
                </div>
              ))}
            </div>
          )}

          {/* 传统读法放最末：它是解释，不是盘面数据，位置上就该跟在盘面之后。
              放中间会让读者以为"四柱关系"和它是一类东西。 */}
          <KnowledgeList items={view.knowledge} />
        </details>
      )}
    </div>
  );
}

/**
 * 取用三法并列：扶抑 / 调候 / 通关，各一行「取什么 · 依据 · 边界」。
 *
 * 三条硬规矩（与 `api/viewmodel.py` 的取舍、docs/68 §5-2 的 A 口径一致）：
 * ① **并列，不裁决**。界面不给"最终用神"，也不写"综合来看建议取水"——
 *    谁主谁从是流派主张，`verdict_note` 那句就是产品口径，逐字来自后端，不在这里改写。
 * ② 有分歧才写分歧，且写的是引擎原文（`divergence`）。一致时只留 `verdict_note`
 *    的一句"一致"，不硬造一段分歧说明。
 * ③ 「本盘不出」也要占一行：只列引擎给出的那几法，读者会以为别的取法不存在。
 *    调候/通关的缺席是**判过但不出**（条件写在 `scope` 里），不是"没算"。
 *
 * 只在有数据时渲染：老会话的盘没有 `yongshen_methods` 键，整块不出现——
 * 摆一个空标题比不显示更糟，读者会以为盘算坏了。
 */
function YongshenMethods({ methods }: { methods?: BaziView["yongshen_methods"] }) {
  if (!methods || methods.rows.length === 0) return null;
  const divergence = (methods.divergence ?? "").trim();
  const verdictNote = (methods.verdict_note ?? "").trim();
  const note = (methods.note ?? "").trim();
  return (
    <section className="border-t rule pt-3">
      <p className="label">
        取用三法
        {methods.season && <span className="ml-2 text-muted">月令属{methods.season}</span>}
      </p>
      <ul className="mt-2 space-y-1.5">
        {methods.rows.map((row) => (
          <li key={row.method} className="text-note leading-[1.9] text-muted">
            <span className="mr-2 inline-block w-[2.5em] text-muted">{row.method}</span>
            {row.available ? (
              <>
                <span className="text-seal">{row.favorable.join("、")}</span>
                {row.basis && <span className="ml-2 text-muted">依据：{row.basis}</span>}
                {row.scope && <span className="ml-2 text-muted">边界：{row.scope}</span>}
              </>
            ) : (
              <span className="text-muted">
                本盘不出{row.scope && <span className="ml-2">（{row.scope}）</span>}
              </span>
            )}
          </li>
        ))}
      </ul>
      {divergence && (
        <p className="mt-2.5 border-l-2 border-[#8f241c]/35 pl-3 text-note
                      leading-[1.95] text-ink/70">
          <span className="mr-2 text-seal">取法不一致</span>
          {divergence}
        </p>
      )}
      {verdictNote && (
        <p className="mt-1.5 text-note leading-[1.9] text-muted">{verdictNote}</p>
      )}
      {note && <p className="mt-1.5 text-note leading-[1.85] text-muted">口径：{note}</p>}
    </section>
  );
}

export function PillarGrid({ view, compact = false }: { view: BaziView; compact?: boolean }) {
  return (
    <div className={`p3-pillars${compact ? " p3-pillars--compact" : ""}`} data-bazi-pillars>
      {view.pillars.map((pillar) => (
        <div key={pillar.label} className="p3-pillar">
          <h4>{pillar.label}</h4>
          <div className={`p3-pillar-character ${WUXING[pillar.gan_wuxing] ?? "text-ink"}`}>{pillar.gan}</div>
          <div className={`p3-pillar-character ${WUXING[pillar.zhi_wuxing] ?? "text-ink"}`}>{pillar.zhi}</div>
          <div className="p3-pillar-elements" aria-label={`天干属${pillar.gan_wuxing}，地支属${pillar.zhi_wuxing}`}>
            <i className={WUXING[pillar.gan_wuxing]} />
            <i className={WUXING[pillar.zhi_wuxing]} />
          </div>
          {!compact && (
            <dl className="p3-pillar-detail">
              <div><dt>十神</dt><dd>{pillar.shishen || "—"}</dd></div>
              <div><dt>藏干</dt><dd>{pillar.hide.join(" ") || "—"}</dd></div>
              <div><dt>纳音</dt><dd>{pillar.nayin || "—"}</dd></div>
            </dl>
          )}
        </div>
      ))}
      {view.missing_hour && <div className="p3-pillar p3-pillar--missing">时辰未提供<br />时柱相关判断已跳过</div>}
    </div>
  );
}

/**
 * 四柱关系：天干一组、地支一组。
 *
 * 为什么按「天干/地支」而不是按「合/冲/刑」分组：用户看的是"我这四根柱子之间
 * 发生了什么"，按柱别分组才对得上上面的四柱表；按关系类型分组会让人来回找柱子。
 * 每条显示「哪两柱（或哪三支）· 什么关系」，悬停给整句人话。
 */
function Relations({ items }: { items: BaziRelation[] }) {
  if (!items || items.length === 0) {
    return (
      <p className="text-note text-muted">
        四柱之间没有合冲刑害——这本身是结构信息，不是&quot;没算&quot;。
      </p>
    );
  }
  const gan = items.filter((item) => item.group === "天干");
  const zhi = items.filter((item) => item.group === "地支");
  return (
    <section className="border-t rule pt-3">
      <p className="label">四柱关系</p>
      <div className="mt-2 space-y-2">
        {[
          { title: "天干", list: gan },
          { title: "地支", list: zhi },
        ].map(({ title, list }) =>
          list.length === 0 ? null : (
            <div key={title} className="flex flex-wrap items-center gap-1.5">
              <span className="text-note tracking-[0.2em] text-muted">{title}</span>
              {list.map((item, index) => (
                <span
                  key={`${item.kind}-${index}`}
                  title={item.text}
                  className={`cursor-help rounded-sm border px-1.5 py-0.5 text-note ${
                    RELATION_TONE[item.kind] ?? "border-ink/15 text-ink/70"
                  }`}
                >
                  {item.at.map((slot) => `${slot.label}${slot.char}`).join("·")}
                  <span className="ml-1 text-muted">{item.kind_label || item.kind}</span>
                  {item.hua && <span className="ml-1 text-note text-muted">化{item.hua}</span>}
                </span>
              ))}
            </div>
          ),
        )}
      </div>
      <p className="mt-2 text-note leading-relaxed text-muted">
        只报「有这条关系」，不判化气成不成立——化气要看月令时序，本盘不硬判。
      </p>
    </section>
  );
}

/**
 * 神煞：命中逐颗列出，悬停给依据口径（查的是哪个字、落在哪柱）。
 *
 * 未命中的 11 颗放进折叠里：它们证明"这盘查过、没中"，
 * 但摊开占版面反而会让读者以为那是命中的星。
 */
function Shensha({ shensha }: { shensha: BaziView["shensha"] }) {
  const hits = shensha?.hits ?? [];
  const absent = shensha?.absent ?? [];
  return (
    <section className="border-t rule pt-3">
      <p className="label">神煞</p>
      {hits.length === 0 ? (
        <p className="mt-2 text-note text-muted">
          本盘神煞一颗未中（十九颗都查过，见下方清单）。
        </p>
      ) : (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {hits.map((star) => (
            <span
              key={star.name}
              title={[star.basis, star.source, star.confidence].filter(Boolean).join(" · ")}
              className="cursor-help rounded-sm border border-ink/20 bg-ink/[0.03] px-1.5 py-0.5 text-note text-ink/75"
            >
              {star.name}
            </span>
          ))}
        </div>
      )}
      {absent.length > 0 && (
        <details className="mt-2">
          <summary className="cursor-pointer text-note text-muted">
            已查未中 {absent.length} 颗
          </summary>
          <p className="mt-1 text-note leading-relaxed text-muted">
            {absent.join("、")}
          </p>
        </details>
      )}
      {shensha?.note && (
        <p className="mt-2 text-note leading-relaxed text-muted">{shensha.note}</p>
      )}
    </section>
  );
}

