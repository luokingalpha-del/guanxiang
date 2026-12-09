"use client";

import KnowledgeList from "@/components/KnowledgeList";
import type { BaziRelation, BaziView } from "@/lib/charttypes";

/** 五行配色：木青 / 火赤 / 土黄 / 金白 / 水玄 */
const WUXING: Record<string, string> = {
  木: "text-[#3f7a4f]",
  火: "text-[#b03a2e]",
  土: "text-[#8c6b2f]",
  金: "text-[#7a7a7a]",
  水: "text-[#2f5d8c]",
};

/** 关系名与颜色：冲用朱色（对抗）、刑害用金（摩擦）、其余中性 */
const RELATION_TONE: Record<string, string> = {
  六冲: "text-rouge border-rouge/35",
  天干相冲: "text-rouge border-rouge/35",
  刑: "text-accent border-accent/40",
  六害: "text-accent border-accent/40",
};

export default function BaziPillars({ view, compact }: { view: BaziView; compact?: boolean }) {
  return (
    <div className="space-y-2">
      <PillarGrid view={view} />

      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-ink/60">
        {view.strength && <span>日主强弱：{view.strength}</span>}
        {view.pattern && <span>格局：{view.pattern}</span>}
        {!compact && view.dayun_direction && <span>大运：{view.dayun_direction}</span>}
      </div>

      {!compact && (
        <>
          {/* 定格存疑（P5-73）：引擎在月令被合/冲、或出现从/化/专旺特征时给的"可能"级提示。
              刻意紧贴在「格局」下面，而不是折进附录：读者读到"你是正官格"时，最该紧接着看到的
              就是"这条定格哪里不稳"。措辞是引擎原文，界面不加工、不概括，也不把它写成结论。 */}
          {view.pattern_caveats && view.pattern_caveats.length > 0 && (
            <ul className="space-y-0.5 border-l-2 border-[#8a7442]/40 pl-3 text-[11px] leading-[1.9] text-ink/50">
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
            <div className="flex gap-1 overflow-x-auto pb-1">
              {view.dayun.map((step, i) => (
                <div key={`${step.ganzhi}-${i}`}
                     className="shrink-0 rounded-sm border border-ink/15 bg-ink/[0.03] px-2 py-1 text-center text-[10px]">
                  <div className="font-medium text-ink/80">{step.ganzhi}</div>
                  <div className="text-ink/45">{step.start_age ?? "—"} 岁起</div>
                </div>
              ))}
            </div>
          )}

          {/* 传统读法放最末：它是解释，不是盘面数据，位置上就该跟在盘面之后。
              放中间会让读者以为"四柱关系"和它是一类东西。 */}
          <KnowledgeList items={view.knowledge} />
        </>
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
        {methods.season && <span className="ml-2 text-ink/35">月令属{methods.season}</span>}
      </p>
      <ul className="mt-2 space-y-1.5">
        {methods.rows.map((row) => (
          <li key={row.method} className="text-[11.5px] leading-[1.9] text-ink/65">
            <span className="mr-2 inline-block w-[2.5em] text-ink/45">{row.method}</span>
            {row.available ? (
              <>
                <span className="text-[#8f241c]/85">{row.favorable.join("、")}</span>
                {row.basis && <span className="ml-2 text-ink/55">依据：{row.basis}</span>}
                {row.scope && <span className="ml-2 text-ink/35">边界：{row.scope}</span>}
              </>
            ) : (
              <span className="text-ink/40">
                本盘不出{row.scope && <span className="ml-2">（{row.scope}）</span>}
              </span>
            )}
          </li>
        ))}
      </ul>
      {divergence && (
        <p className="mt-2.5 border-l-2 border-[#8f241c]/35 pl-3 text-[11.5px]
                      leading-[1.95] text-ink/70">
          <span className="mr-2 text-[#8f241c]/75">取法不一致</span>
          {divergence}
        </p>
      )}
      {verdictNote && (
        <p className="mt-1.5 text-[11.5px] leading-[1.9] text-ink/50">{verdictNote}</p>
      )}
      {note && <p className="mt-1.5 text-[10.5px] leading-[1.85] text-ink/35">口径：{note}</p>}
    </section>
  );
}

/**
 * 四柱表格：解读页与录入页右侧的实时预览共用这一份。
 *
 * 抽出来不是为了复用几行 JSX，而是因为"四柱长什么样"是产品的核心识别物：
 * 两份实现会漂——一处改了纳音位置、另一处忘改，用户就会看到两张不一样的盘。
 * 预览（`LiveBazi`）只需要这张表，不需要关系/神煞/大运/知识库。
 */
export function PillarGrid({ view }: { view: BaziView }) {
  return (
    <div className="grid grid-cols-4 gap-1.5 font-serif sm:gap-2">
      {view.pillars.map((pillar) => (
        <div key={pillar.label} className="flex min-w-0 flex-col border border-ink/15 bg-ink/[0.03] px-1 py-1.5 text-center">
          <div className="border-b border-ink/30 pb-1 text-[11px] leading-4 tracking-wider text-ink/70">{pillar.label}</div>
          <div className={`mt-1.5 text-[26px] font-semibold leading-7 ${WUXING[pillar.gan_wuxing] ?? "text-ink"}`}>
            {pillar.gan}
          </div>
          <div className={`text-[24px] font-medium leading-7 ${WUXING[pillar.zhi_wuxing] ?? "text-ink"}`}>
            {pillar.zhi}
          </div>
          <div className="mt-1 text-xs font-medium leading-4 text-ink/80">{pillar.shishen}</div>
          <div className="mb-1 mt-0.5 text-[11px] leading-4 text-ink/65">藏干 {pillar.hide.join(" ") || "—"}</div>
          <div className="mt-auto border-t border-ink/10 pt-1 text-[11px] leading-4 text-ink/65">{pillar.nayin}</div>
        </div>
      ))}
      {view.missing_hour && (
        <div className="flex items-center justify-center border border-dashed border-ink/20 bg-ink/[0.03] px-1 py-1.5 text-center text-[11px] leading-relaxed text-ink/65">
          <span>
            时辰未提供
            <br />
            时柱相关判断已跳过
          </span>
        </div>
      )}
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
      <p className="text-[11px] text-ink/40">
        四柱之间没有合冲刑害——这本身是结构信息，不是"没算"。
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
              <span className="text-[10px] tracking-[0.2em] text-ink/35">{title}</span>
              {list.map((item, index) => (
                <span
                  key={`${item.kind}-${index}`}
                  title={item.text}
                  className={`cursor-help rounded-sm border px-1.5 py-0.5 text-[11px] ${
                    RELATION_TONE[item.kind] ?? "border-ink/15 text-ink/70"
                  }`}
                >
                  {item.at.map((slot) => `${slot.label}${slot.char}`).join("·")}
                  <span className="ml-1 text-ink/45">{item.kind_label || item.kind}</span>
                  {item.hua && <span className="ml-1 text-[10px] text-ink/40">化{item.hua}</span>}
                </span>
              ))}
            </div>
          ),
        )}
      </div>
      <p className="mt-2 text-[10px] leading-relaxed text-ink/40">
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
        <p className="mt-2 text-[11px] text-ink/45">
          本盘神煞一颗未中（十九颗都查过，见下方清单）。
        </p>
      ) : (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {hits.map((star) => (
            <span
              key={star.name}
              title={[star.basis, star.source, star.confidence].filter(Boolean).join(" · ")}
              className="cursor-help rounded-sm border border-ink/20 bg-ink/[0.03] px-1.5 py-0.5 text-[11px] text-ink/75"
            >
              {star.name}
            </span>
          ))}
        </div>
      )}
      {absent.length > 0 && (
        <details className="mt-2">
          <summary className="cursor-pointer text-[10px] text-ink/40">
            已查未中 {absent.length} 颗
          </summary>
          <p className="mt-1 text-[10px] leading-relaxed text-ink/35">
            {absent.join("、")}
          </p>
        </details>
      )}
      {shensha?.note && (
        <p className="mt-2 text-[10px] leading-relaxed text-ink/40">{shensha.note}</p>
      )}
    </section>
  );
}

