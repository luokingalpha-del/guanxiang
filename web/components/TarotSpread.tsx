"use client";

import type { TarotCardReference, TarotView } from "@/lib/charttypes";

/**
 * 塔罗牌面（阅读页与报告页共用一份）。
 *
 * 为什么抽出来：这段排版原本只存在于阅读页，报告页的「附 · 盘面」对塔罗只有一句
 * "没有盘面可画"——塔罗却是三个入口之一。两处各画一套必然漂移（牌位语义、正逆标法
 * 都会各自演化），所以只留这一份，数据形状由 `api/viewmodel.py::tarot_view` 决定。
 *
 * 「韦特原文与出处」这一块是卦的 `GuaSubjectCard`「卦辞原文与来源」的对应物：
 * 英文原句照抄（`reference.quote`），出处与同向性档位写在下面一行小字里。
 * 数据侧的纪律在 `engine/tarot/reference.py::card_text`，界面这一侧只做三件事：
 * 1. 引文**一字不改**：不截断、不改写、不翻译。中文只出现在「我们的概括」那一栏，
 *    而且那一栏明说是我们的读法，不是原文的译文；
 * 2. 没有原文的牌**就说没有**（`reference.no_quote_reason`），不拿"通行说法"顶替；
 * 3. 档位随牌走，界面**不许合并成一个更好听的说法**——谁读的是原典、谁读的是
 *    本工具推演，逐张显示，抽到逆位时还要把"这一档只及正位"写出来。
 *
 * 折叠还是常显：**默认折叠**（`<details>`，与卦的原文卡同一处理）。理由：
 * - 这一页的主线是中文解读，1910 年的英文判语是**核对用**的；卦的原文卡也默认折叠，
 *   两处口径要一致，否则用户会以为塔罗的原文比卦的更重要；
 * - 凯尔特十字十张牌，每张一条引文，展开就是一大段英文，会把「结论」推到几屏之外，
 *   而这一页的第一眼必须还是"我抽到了什么"；
 * - 但**档位不许藏在折叠里**：折叠标题上就写出"几张有原文、各档各几张"，
 *   不展开也看得见谁有原典支撑。否则"看得见原文"这件事反而变成替自撰读法背书。
 */
export default function TarotSpread({ view }: { view: TarotView }) {
  const cards = view.cards ?? [];
  if (!cards.length) return null;

  const texts = view.texts;
  const refs = cards
    .map((card) => card.reference)
    .filter((ref): ref is TarotCardReference => Boolean(ref));
  const quoted = refs.filter((ref) => ref.available).length;
  const tierTally = tallyTiers(refs);
  const hasReference = refs.some((ref) => ref.available || ref.no_quote_reason);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-4">
        {cards.map((card, index) => (
          <div key={`${card.position}-${index}`}
               className="relative flex aspect-[2/3] w-[132px] max-w-full flex-col items-center justify-between
                          border border-accent/60 bg-paper bg-gradient-to-b from-accent/10 to-transparent
                          px-3 py-3 text-ink
                          shadow-[0_22px_44px_-32px_rgba(0,0,0,.9)]">
            {/* 内金线：牌面是"物"，不是表格单元格 */}
            <span aria-hidden className="pointer-events-none absolute inset-[6px] border border-accent/30" />
            <span className="block text-[10px] tabular-nums text-accent/80">
              {String(index + 1).padStart(2, "0")}
            </span>
            <div className="max-w-full break-words text-center">
              <span className={`block font-serif text-base leading-snug tracking-[0.06em] ${
                card.reversed ? "text-accent" : ""
              }`}>
                {card.reversed ? "↓ " : ""}{card.name}
              </span>
              <span className="mt-1.5 block text-[10px] tracking-[0.16em] text-accent">
                {card.reversed ? "逆位" : "正位"}
                {card.is_major ? " · 大牌" : ""}
              </span>
            </div>
            <span className="block max-w-full break-words text-center text-[11px]
                             leading-snug tracking-[0.16em] text-ink/80">
              {card.position}
            </span>
          </div>
        ))}
      </div>

      {cards.some((card) => card.asks) && (
        <dl className="space-y-1">
          <span className="block text-[9.5px] tracking-[0.24em] text-ink/35">
            这一位在问什么
          </span>
          {cards.filter((card) => card.asks).map((card, index) => (
            <div key={`ask-${card.position}-${index}`}
                 className="flex gap-3 text-[10.5px] leading-[1.7] tracking-[0.05em]">
              <dt className="w-16 shrink-0 text-seal/90">{card.position}</dt>
              <dd className="flex-1 text-ink/50">
                {card.asks}
                {card.watch && (
                  <span className="mt-0.5 block text-[10px] text-ink/30">易读偏：{card.watch}</span>
                )}
              </dd>
            </div>
          ))}
        </dl>
      )}

      {(view.major_verdict || view.absent_note || view.reversed_verdict) && (
        <ul className="space-y-1 text-[10.5px] leading-[1.9] text-ink/45">
          {view.major_verdict && <li>{view.major_verdict}</li>}
          {view.reversed_verdict && <li>{view.reversed_verdict}</li>}
          {view.absent_note && <li>{view.absent_note}</li>}
        </ul>
      )}

      {view.adjacent?.some((hints) => hints.length > 0) && (
        <div className="space-y-1">
          <span className="block text-[9.5px] tracking-[0.24em] text-ink/35">相邻牌的相性</span>
          {view.adjacent.map((hints, index) => (
            <p key={`pair-${index}`} className="text-[10.5px] leading-[1.8] text-ink/45">
              {hints.map((hint) => `${hint.label}（${hint.evidence}）`).join(" · ")}
            </p>
          ))}
        </div>
      )}

      {/* 韦特原文：默认折叠；标题上先把"有没有原文、各档几张"摆出来 */}
      {hasReference && (
        <details className="border-t rule pt-3">
          <summary className="cursor-pointer text-[11.5px] tracking-[0.1em] text-seal/75 outline-none hover:text-[#8f241c]">
            韦特原文与出处
            <span className="ml-2 text-[10px] tracking-normal text-ink/35">
              {quoted}/{cards.length} 张有原文{tierTally ? ` · ${tierTally}` : ""}
            </span>
          </summary>
          <div className="mt-2.5 space-y-3">
            {cards.map((card, index) => {
              const ref = card.reference;
              if (!ref) return null;
              const tier = ref.provenance
                ? `${ref.provenance}${ref.provenance_scope ? `（仅${ref.provenance_scope}读法）` : ""}`
                : "档位未给";
              const cite = [ref.section, ref.page, texts?.source].filter(Boolean).join(" · ");
              const tierLine = [
                `同向性：${tier}`,
                ref.provenance_why,
              ].filter(Boolean).join(" · ");
              return (
                <div key={`ref-${card.position}-${index}`}>
                  <p className="text-[11px] tracking-[0.12em] text-ink/45">
                    {card.position || `第 ${index + 1} 张`} · {card.name}
                    <span className="ml-1.5 text-ink/30">{card.reversed ? "逆位" : "正位"}</span>
                  </p>
                  {ref.available ? (
                    // 原文照抄：不截断、不改写、不翻译。引用样式与「卦辞原文」同一档
                    <blockquote className="mt-1 border-l-2 border-[#8a7442]/45 pl-3 font-serif text-[13px] leading-[1.95] text-ink/80">
                      {ref.quote}
                    </blockquote>
                  ) : (
                    <p className="mt-1 border-l-2 border-ink/20 pl-3 text-[12px] leading-[1.9] text-ink/55">
                      {ref.no_quote_reason || "这张牌没有收录原典原文。"}
                    </p>
                  )}
                  {ref.our_reading && (
                    <p className="mt-1 pl-3 text-[11px] leading-[1.85] text-ink/50">
                      <span className="mr-1.5 text-[10px] tracking-[0.1em] text-ink/35">
                        我们的概括
                      </span>
                      {ref.our_reading}
                    </p>
                  )}
                  {cite && (
                    <p className="mt-1 pl-3 text-[10px] leading-[1.8] text-ink/35">{cite}</p>
                  )}
                  <p className="pl-3 text-[10px] leading-[1.8] text-ink/40">
                    {tierLine}
                    {ref.english_support && (
                      <span className="text-ink/30"> · 原句支持度 {ref.english_support}</span>
                    )}
                  </p>
                  {ref.note && (
                    <p className="pl-3 text-[10px] leading-[1.8] text-seal/80">{ref.note}</p>
                  )}
                  {ref.reversed_note && (
                    <p className="pl-3 text-[10px] leading-[1.8] text-accent/90">
                      {ref.reversed_note}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
          {(texts?.what_is_quoted || texts?.doctrine) && (
            <p className="mt-2 text-[10px] leading-[1.8] text-ink/35">
              {[texts?.what_is_quoted, texts?.doctrine].filter(Boolean).join(" · ")}
            </p>
          )}
        </details>
      )}

      {/* 复现信息是塔罗的必需品：没有 seed 就无法回到同一卦 */}
      {(view.seed !== null && view.seed !== undefined) && (
        <p className="font-mono text-[9.5px] leading-[1.8] text-ink/25">
          复现：seed {view.seed} · {view.spread_name || view.spread}
          {view.time_factor ? ` · ${view.time_factor}` : ""}
        </p>
      )}
    </div>
  );
}

/**
 * 折叠标题上的档位张数。**不在这里合并档位**：`原典直引 / 原典部分支持 / 本工具推演`
 * 三档是 `engine/tarot/reference.py::provenance()` 按数据算出来的，界面照抄；
 * 顺序按牌阵里出现的先后，避免前端再抄一份档位名单（抄了就会各改各的）。
 */
function tallyTiers(refs: TarotCardReference[]): string {
  const counts = new Map<string, number>();
  for (const ref of refs) {
    const tier = ref.provenance;
    if (tier) counts.set(tier, (counts.get(tier) ?? 0) + 1);
  }
  return Array.from(counts, ([tier, count]) => `${tier} ${count}`).join(" · ");
}




