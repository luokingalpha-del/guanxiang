"use client";

import TarotFace from "@/components/TarotFace";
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
    <section className="p4-tarot" data-tarot-spread>
      <ol className="p4-tarot-cards" data-card-count={cards.length} aria-label={view.spread_name || "塔罗牌阵"}>
        {cards.map((card, index) => (
          <li key={`${card.position}-${index}`} className="p4-tarot-card" data-tarot-card
              data-reversed={card.reversed}>
            <figure>
              <TarotFace name={card.name} reversed={card.reversed} />
              <figcaption>
                <p className="p4-tarot-position" data-tarot-position>{card.position || `第 ${index + 1} 张`}</p>
                <p className="p4-tarot-name" data-tarot-name>{card.name}</p>
                <p className="p4-tarot-orientation" data-tarot-orientation>{card.reversed ? "逆位" : "正位"}</p>
              </figcaption>
            </figure>
          </li>
        ))}
      </ol>

      {cards.some((card) => card.asks || card.watch) && (
        <section className="p4-tarot-notes">
          <h3 className="p4-data-heading">牌位提问</h3>
          <dl>
            {cards.filter((card) => card.asks || card.watch).map((card, index) => (
              <div key={`ask-${card.position}-${index}`} className="p4-tarot-ask">
                <dt>{card.position}</dt>
                <dd>
                  {card.asks}
                  {card.watch && <p className="text-note text-muted">易读偏：{card.watch}</p>}
                </dd>
              </div>
            ))}
          </dl>
        </section>
      )}

      {(view.major_verdict || view.absent_note || view.absent_suits?.length || view.reversed_verdict) && (
        <ul className="p4-tarot-notes text-note">
          {view.major_verdict && <li>{view.major_verdict}</li>}
          {view.reversed_verdict && <li>{view.reversed_verdict}</li>}
          {view.absent_note ? <li>{view.absent_note}</li>
            : Boolean(view.absent_suits?.length) && <li>缺席花色：{view.absent_suits?.join("、")}</li>}
        </ul>
      )}

      {view.adjacent?.some((hints) => hints.length > 0) && (
        <section className="p4-tarot-notes">
          <h3 className="p4-data-heading">相邻牌的相性</h3>
          {view.adjacent.map((hints, index) => hints.length > 0 && (
            <p key={`pair-${index}`} className="text-note">
              {hints.map((hint) => `${hint.label}（${hint.evidence}）`).join(" · ")}
            </p>
          ))}
        </section>
      )}

      {/* 韦特原文：默认折叠；标题上先把"有没有原文、各档几张"摆出来 */}
      {hasReference && (
        <details className="p4-night-fold" data-tarot-reference>
          <summary className="cursor-pointer text-label">
            韦特原文与出处
            <span className="ml-2 text-note tracking-normal text-muted">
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
                  <p data-tarot-reference-card className="text-note text-muted">
                    {card.position || `第 ${index + 1} 张`} · {card.name}
                    <span className="ml-1.5 text-muted">{card.reversed ? "逆位" : "正位"}</span>
                  </p>
                  {ref.available ? (
                    // 原文照抄：不截断、不改写、不翻译。引用样式与「卦辞原文」同一档
                    <blockquote className="p3-prose mt-1 border-l-2 rule pl-3">
                      {ref.quote}
                    </blockquote>
                  ) : (
                    <p className="mt-1 border-l-2 border-ink/20 pl-3 text-note leading-[1.9] text-muted">
                      {ref.no_quote_reason || "这张牌没有收录原典原文。"}
                    </p>
                  )}
                  {ref.our_reading && (
                    <p className="mt-1 pl-3 text-note leading-[1.85] text-muted">
                      <span className="mr-1.5 text-note tracking-[0.1em] text-muted">
                        我们的概括
                      </span>
                      {ref.our_reading}
                    </p>
                  )}
                  {cite && (
                    <p className="mt-1 pl-3 text-note leading-[1.8] text-muted">{cite}</p>
                  )}
                  <p className="pl-3 text-note leading-[1.8] text-muted">
                    {tierLine}
                    {ref.english_support && (
                      <span className="text-muted"> · 原句支持度 {ref.english_support}</span>
                    )}
                  </p>
                  {ref.note && (
                    <p className="pl-3 text-note leading-[1.8] text-muted">{ref.note}</p>
                  )}
                  {ref.reversed_note && (
                    <p className="pl-3 text-note leading-[1.8] text-muted">
                      {ref.reversed_note}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
          {(texts?.what_is_quoted || texts?.doctrine) && (
            <p className="mt-2 text-note leading-[1.8] text-muted">
              {[texts?.what_is_quoted, texts?.doctrine].filter(Boolean).join(" · ")}
            </p>
          )}
        </details>
      )}

      {/* 复现信息是塔罗的必需品：没有 seed 就无法回到同一卦 */}
      {(view.seed !== null && view.seed !== undefined) && (
        <p className="font-mono text-note leading-[1.8] text-muted">
          复现：seed {view.seed} · {view.spread_name || view.spread}
          {view.time_factor ? ` · ${view.time_factor}` : ""}
        </p>
      )}
      <details className="p4-night-fold" data-tarot-raw>
        <summary className="cursor-pointer text-note">牌阵数据（引擎视图）</summary>
        <pre className="p4-tarot-raw text-note" tabIndex={0}>{JSON.stringify(view, null, 2)}</pre>
      </details>
    </section>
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




