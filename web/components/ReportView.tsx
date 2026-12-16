"use client";

import { useEffect, useState } from "react";
import { BookColumns, type BookLink } from "@/components/BookPage";
import AnchoredText from "@/components/AnchoredText";
import ChartBody from "@/components/ChartBody";
import SelfCheckFold from "@/components/SelfCheckFold";
import { PRIVACY_NOTE } from "@/lib/reading";
import { EVIDENCE_TIER_NOTE, JUDGMENT_QUOTE_NOTE } from "@/lib/evidence";
import type { JudgmentRow } from "@/lib/charttypes";
import { selfCheckOf } from "@/lib/selfcheck";
import { VERDICT_LABEL, fetchFeedback, postFeedback, type FeedbackMark,
         type Verdict } from "@/lib/api";
import { clientId } from "@/lib/client";
import {
  fetchReport,
  knowledgeIndex,
  pickSection,
  sourceLabel,
  type ReportAdviceItem,
  type ReportBaseBlock,
  type EvidenceRow,
  type KnowledgeNote,
  type ReportPayload,
  type ReportRow,
} from "@/lib/report";

/**
 * 四段式报告的排版：总览（表）/ 底牌（段落）/ 破局（编号清单）/ 金句（引文块）。
 *
 * 三条硬规矩，和 `api/report.py` 的取舍保持一致：
 * ① 空段不渲染——后端说"没有的东西不补写"，前端更不该留空气泡；
 * ② 出处一律显示，总览每行、金句下方都标，读者自己能看出这句话出自哪套体系；
 * ③ 只用既有 token（纸/墨/朱/金发丝线）与既有类（.label/.when/.rise/.display…），
 *    朱色只落在小标、时间窗和引文的那根竖线上。
 */
export default function ReportView({ sessionId }: { sessionId: string }) {
  const [report, setReport] = useState<ReportPayload | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setReport(null);
    setError(null);
    fetchReport(sessionId, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setReport(data);
      })
      .catch((reason: unknown) => {
        if (controller.signal.aborted) return;     // 卸载/重试导致的取消不算失败
        setError(reason instanceof Error ? reason.message : "请求没有完成。");
      });
    return () => controller.abort();
  }, [sessionId, attempt]);

  if (error) return <Unavailable detail={error} onRetry={() => setAttempt((n) => n + 1)} />;
  if (!report) return <Loading />;
  return <ReportBody report={report} />;
}

/* ── 三态：加载中 / 失败 / 有内容 ───────────────────────────── */

function Loading() {
  return (
    <p className="py-24 text-note tracking-[0.24em] text-muted">正在调取报告…</p>
  );
}

function Unavailable({ detail, onRetry }: { detail: string; onRetry: () => void }) {
  return (
    <div className="mt-14 border-t rule pt-9">
      <p className="label">取报告</p>
      <h1 className="p5-book-title mt-4">报告暂不可用</h1>
      <p className="mt-5 max-w-xl text-note leading-[2] text-muted">{detail}</p>
      <button
        type="button"
        onClick={onRetry}
        className="mt-7 border-b border-[#8f241c]/45 pb-1 text-note tracking-[0.26em] text-seal transition-colors hover:border-[#8f241c]"
      >
        重 试
      </button>
    </div>
  );
}

/** 排版主体：与取数分开，便于单独预览/服务端渲染这一段。 */
export function ReportBody({ report }: { report: ReportPayload }) {
  const overview = pickSection(report.sections, "overview");
  const base = pickSection(report.sections, "base");
  const advice = pickSection(report.sections, "advice");
  const line = pickSection(report.sections, "line");
  const cards = pickSection(report.sections, "cards");

  const rows = (overview?.rows ?? []).filter((row) => row.value.trim().length > 0);
  const blocks = (base?.blocks ?? []).filter((block) =>
    block.type === "qa" ? Boolean(block.question || block.answer) : Boolean(block.text.trim()));
  const items = advice?.items ?? [];
  // 只有术语型新卡进报告；卦/旧卡仍走原来的四段，不在报告里多出一节。
  const cardItems = (cards?.items ?? []).filter(
    (item) => Boolean(item.tradition) && item.publication_status !== "unpublished");
  const lineText = (line?.text ?? "").trim();
  const birth = report.birth.map(splitBirthLine).filter((item) => item.value.length > 0);
  const charts = report.appendix.charts;
  // 可画版本：与 /api/chart 同一套视图模型，由后端从会话里存下的盘搬运（不重算）。
  // 老会话没有 views，此时只少一块盘面，正文与知识库照旧。
  const views = report.appendix.views;
  // 知识库索引：正文里的 `[KB.<id>]` 靠它显示读法与失效条件。
  // 后端已校验过锚点 id 必须真实命中，所以这里查不到只可能是接口降级。
  const knowledge = knowledgeIndex(charts);
  const hasCharts = Object.keys(charts).length > 0;
  // 能画的盘：八字/紫微/星盘，**加上塔罗牌阵与太阳星座属性带**。
  // 塔罗不是"盘"，但它有专门的呈现（`TarotSpread`：牌位 + 正逆 + 韦特原文与出处），
  // 后端也一直在 `appendix.views.tarot` 里给这份数据——不画它，等于把抽牌结果与
  // 那几张牌的原文藏在 JSON 里（docs/33 当初补这个 view 就是为了这件事）。
  // 星座现在画的是**属性带**（`ZodiacPanel`：区间/元素/形态/守护/节气 + traits +
  // 交界日 + 盲点 + 精度声明），**不画十二宫轮盘**：单星座只有 1 个位置、1/12 的精度，
  // 画成轮盘会让人以为"我也有本命盘了"，而报告要交代的恰恰是它没有本命盘那层精度。
  // 派发仍走 `ChartBody`，与解读页同一套分支，不在报告页另写一份 kind 判断。
  const drawn = ["bazi", "ziwei", "astro", "tarot", "zodiac"].filter((kind) => kind in views);
  // 本会话的判据：各盘 view 各带自己那份（后端 `index_of` 不设条数上限），
  // 在 `lib/report.ts` 里按 id 合并成一块。**没有就整块不渲染**——
  // 例如只有占星盘的会话命中 0 条，画一个空抽屉会让人以为页面坏了。
  const judgments = report.judgments;
  // 整篇自检：与解读页 SSE `seg=form` 那条事件是同一个对象（后端原样透传落库事件）。
  // 解析/文案全部走 `lib/selfcheck` + `SelfCheckFold`，这里不另写一份；
  // 老会话没有这段（`self_check` 为 null）或 detail 为空时，组件自己 return null。
  const selfCheck = selfCheckOf(report.self_check ?? {});
  const disclaimer = report.disclaimer.replace(/^>\s*/, "").trim();
  // 本次用到哪几格技法：报告会被截图转发，它得自己交代"这些结论背后是什么"。
  // 只列 implemented / computable——不做的格子归能力地图页，不在这里铺免责。
  const capabilities = report.capabilities ?? [];
  const provisional = capabilities.filter((item) => item.state === "computable");
  const hasNothing = !rows.length && !blocks.length && !cardItems.length && !items.length && !lineText
    && drawn.length === 0 && judgments.length === 0;

  const contents: BookLink[] = [];
  if (rows.length) contents.push({ id: "overview", title: overview?.title || "能量总览" });
  if (blocks.length) contents.push({ id: "base", title: base?.title || "底牌" });
  if (cardItems.length) contents.push({ id: "cards", title: cards?.title || "主题卡" });
  if (items.length) contents.push({ id: "advice", title: advice?.title || "破局" });
  if (lineText) contents.push({ id: "line", title: line?.title || "今日金句" });
  if (judgments.length) contents.push({ id: "references", title: "原典判据" });
  if (drawn.length) contents.push({ id: "appendix", title: "盘面附录" });

  return (
    <>
      <Masthead report={report} />
      {birth.length > 0 && <BirthStrip items={birth} />}

      <BookColumns contents={contents}>
      <div>
        {rows.length > 0 && (
          <section id="overview" data-report-section="overview" className="p5-book-section">
            <SectionHead ordinal="一" title={overview?.title || "能量总览"} />
            <OverviewTable rows={rows} />
          </section>
        )}

        {blocks.length > 0 && (
          <section id="base" data-report-section="base" className="p5-book-section">
            <SectionHead ordinal="二" title={base?.title || "底牌"} />
            <BaseBlocks blocks={blocks} knowledge={knowledge} />
          </section>
        )}

        {cardItems.length > 0 && (
          <section id="cards" data-report-section="cards" className="p5-book-section">
            <SectionHead ordinal="附" title={cards?.title || "主题卡"} hint="术语 · 意象 · 落点 · 传统" />
            {cards?.insight && <p className="p3-prose mt-6">{cards.insight}</p>}
            {cardItems.map((card, index) => {
              const isInference = card.unsupported || card.publication_status === "inference";
              const sourceClaim = card.publication_status === "source" && !isInference
                ? (card.source_claim ?? "").trim() : "";
              return (
              <article key={`${index}-${card.title}`} className="p3-theme-card mt-5"
                       data-publication-status={card.publication_status}>
                <span className="p3-reading-number">{String(index + 1).padStart(2, "0")}</span>
                <div className="min-w-0">
                  <h3 className="p3-card-title">{card.title}</h3>
                  {isInference && (
                    <p data-report-inference className="mt-1 text-note text-muted">盘面推读 · 无原典支持</p>
                  )}
                  {sourceClaim && (
                    <p data-report-source-claim className="mt-1 border-l-2 border-[#8a6a2a]/45 pl-3 text-note text-muted">
                      原典支持 · 「{sourceClaim}」
                    </p>
                  )}
                  {card.takeaway && <p className="p3-card-takeaway mt-1">{card.takeaway}</p>}
                  {card.basis_line && (
                    <p className="mt-2.5 border-l border-[#8a6a2a]/30 pl-3 text-note leading-[1.85] text-muted">
                      {card.basis_line}
                    </p>
                  )}
                  {card.observe && <p className="p3-prose mt-3">{card.observe}</p>}
                  {card.scenes.length > 0 && (
                    <ul className="mt-3 space-y-1.5">
                      {card.scenes.map((scene) => (
                        <li key={scene} className="p3-prose flex gap-2">
                          <span className="mt-[0.55em] h-1 w-1 shrink-0 rounded-full bg-ink/25" />
                          <span>{scene}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                  {card.tension && <p className="p3-prose mt-5 border-t border-dashed rule pt-3.5">{card.tension}</p>}
                  {card.attempt && <p className="p3-prose mt-3 border-l-2 border-seal/40 pl-4"><span className="p3-card-label">可尝试</span>{card.attempt}</p>}
                  {card.reflect.length > 0 && <p className="p3-prose mt-4"><span className="p3-card-label">想一想</span>{card.reflect.join("　")}</p>}
                  {card.tradition && (
                    <p className="mt-4 border-t border-dashed rule pt-3 text-note leading-[1.85] text-muted">{card.tradition}</p>
                  )}
                  {(card.anchors.length > 0 || (!isInference && card.judgments.length > 0)) && (
                    <details className="mt-4 text-note text-muted">
                      <summary className="cursor-pointer">
                        依据 {card.anchors.length + (isInference ? 0 : card.judgments.length)}
                      </summary>
                      {card.anchors.length > 0 && <p className="mt-2 leading-[1.9]">盘面：{card.anchors.join("　")}</p>}
                      {!isInference && card.judgments.length > 0 && <p className="mt-2 leading-[1.9]">原典：{card.judgments.join("、")}</p>}
                    </details>
                  )}
                </div>
              </article>
              );
            })}
          </section>
        )}

        {items.length > 0 && (
          <section id="advice" data-report-section="advice" className="p5-book-section">
            <SectionHead ordinal="三" title={advice?.title || "破局"} hint="时间窗 · 动作 · 自检" />
            <AdviceList items={items} sessionId={report.meta.session_id} />
          </section>
        )}

        {lineText.length > 0 && (
          <section id="line" data-report-section="line" className="p5-book-section">
            <SectionHead ordinal="四" title={line?.title || "今日金句"}
                         hint={line?.from ? sourceLabel(line.from) : ""} />
            <GoldenLine text={lineText} basis={line?.basis ?? []} note={line?.note ?? ""} />
          </section>
        )}

        {hasNothing && (
          <p className="mt-16 border-t rule pt-7 text-note leading-[2] text-muted">
            这次会话还没有能成段的盘面内容。重新起一次盘，四段才会齐。
          </p>
        )}

        {/* 五、原典判据：放在四段之后、盘面之前。
            四段讲"这张盘说了什么"，这里回答"凭什么这么说"——它比盘面更接近
            读者要的那个"可查"，所以不放附录；但也不是正文（正文是解读），
            所以不带解读口吻，只摆原文与出处。 */}
        {judgments.length > 0 && (
          <section id="references" className="p5-book-section">
            <SectionHead ordinal="五" title="原典判据"
                         hint={`${judgments.length} 条 · 原文照录`} />
            <JudgmentList rows={judgments} />
          </section>
        )}

        {drawn.length > 0 && (
          <section id="appendix" className="p5-book-section p5-report-appendix">
            <SectionHead ordinal="附" title="盘面" hint="与会话同时刻的排盘 · 不重算" />
            {drawn.map((kind) => (
              <div key={kind} className="mt-8">
                <p className="label mb-3">{sourceLabel(kind)}</p>
                <ChartBody kind={kind} view={views[kind]} />
              </div>
            ))}
            <p className="mt-6 max-w-2xl text-note leading-[2] text-muted">
              盘面取自本会话生成解读时排出的那一份，不做重算——流年也不会随打开日期变。
              紫微的流年、八字的大运都在各自盘面下方，标注了口径与缺口。
              星座只有太阳一个位置，所以是属性带而不是轮盘；它那 1/12 的精度写在属性带末尾。
            </p>
          </section>
        )}
      </div>

      {/* 本篇自检（解读页页脚那一块）：报告页以前**没有**，因为载荷里没有 form 判据，
          只留了一条注释。P5-60 起 `seg=form` 随会话落库、报告载荷原样透传，
          两页读同一份，所以这里直接复用 `SelfCheckFold`——不写第二套块、不换文案。
          位置在页脚、默认折叠：它答的是"这一篇整体有没有问题"，不是正文。 */}
      {(hasCharts || disclaimer || selfCheck) && (
        <footer className="mt-20 border-t rule pt-2">
          <SelfCheckFold check={selfCheck} />
          {hasCharts && (
            <Fold summary="附录 · 盘面原始数据（审计用）">
              <p className="mb-2 max-w-2xl text-note leading-[2] text-muted">
                上面的盘面是排版视图；这里保留引擎原始输出，便于核对每个字段从哪来。
              </p>
              <pre className="p5-book-raw p5-book-paper font-mono text-note text-muted">
                {JSON.stringify(charts, null, 1)}
              </pre>
            </Fold>
          )}
          {capabilities.length > 0 && (
          <section className="mt-14 border-t rule pt-6">
            <p className="label">本次用到的技法</p>
            <p className="mt-3 max-w-2xl text-note leading-[2] text-muted">
              共 {capabilities.length} 格。其中
              <span className="text-element-earth"> {provisional.length} 格只能作旁证</span>
              （规则确定，但命理没有外部真值可对，不能当唯一标准答案）：
              {provisional.length > 0
                ? provisional.map((item) => item.name).join("、")
                : "无"}
              。
            </p>
            <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1.5">
              {capabilities.map((item) => (
                <span key={item.id}
                      title={item.state === "computable" ? item.reason : item.spec}
                      className={`border px-2 py-0.5 text-note tracking-[0.04em] ${
                        item.state === "computable"
                          ? "border-[#8a6a2a]/30 text-element-earth"
                          : "border-ink/20 text-muted"
                      }`}>
                  {item.name}
                </span>
              ))}
            </div>
            <p className="mt-3 text-note leading-[1.9] text-muted">
              完整账本（含明确不做的部分与理由）见
              <a href="/capability" className="ml-1 border-b border-ink/20 pb-px hover:text-seal">
                能力地图
              </a>
            </p>
          </section>
        )}

        {disclaimer && (
            <Fold summary="免责声明">
              <p className="max-w-2xl text-note leading-[2] text-muted">{disclaimer}</p>
            </Fold>
          )}
          {/* 出站数据：报告生成后仍要让用户能回看"发出去的是什么" */}
          <Fold summary="这份报告的数据去了哪里">
            <p className="max-w-2xl text-note leading-[2] text-muted">{PRIVACY_NOTE}</p>
            <p className="mt-2 max-w-2xl text-note leading-[2] text-muted">
              具体字段清单与取舍见 <code className="text-muted">docs/17-出站数据清单.md</code>；
              可用 <code className="text-muted">python _tools/audit_outbound.py</code> 复核。
            </p>
          </Fold>
        </footer>
      )}
      </BookColumns>
    </>
  );
}

/* ── 版头 ─────────────────────────────────────────────────── */

function Masthead({ report }: { report: ReportPayload }) {
  const kinds = report.meta.kinds.map(sourceLabel);
  const meta = [
    report.meta.generated_at ? report.meta.generated_at : "",
    kinds.length > 0 ? `盘面 ${kinds.join(" · ")}` : "",
    report.messages > 0 ? `消息 ${report.messages} 条` : "",
  ].filter(Boolean);

  return (
    <header className="p5-book-intro">
      <h1 className="p5-book-title">命理分析报告</h1>
      {meta.length > 0 && (
        <div className="mt-7 flex flex-wrap items-baseline gap-x-7 gap-y-2 text-note tracking-[0.16em] text-muted">
          {meta.map((item) => <span key={item}>{item}</span>)}
        </div>
      )}
    </header>
  );
}

/* 后端给的是 Markdown 列表行 `- 出生日期：1990-05-20`，这里拆成「项 / 值」两栏 */
function splitBirthLine(line: string): { label: string; value: string } {
  const body = line.replace(/^[-*]\s*/, "").trim();
  const cut = body.indexOf("：");
  if (cut < 0) return { label: "", value: body };
  return { label: body.slice(0, cut), value: body.slice(cut + 1).trim() };
}

function BirthStrip({ items }: { items: { label: string; value: string }[] }) {
  return (
    <dl className="p5-book-paper mb-5 grid gap-x-6 gap-y-1 sm:grid-cols-2">
      {items.map((item, index) => (
        <div key={`${item.label}-${index}`} className="flex items-baseline gap-3 text-note leading-[1.9]">
          <dt className="w-[4.6rem] shrink-0 text-muted">{item.label}</dt>
          <dd className="text-muted">{item.value}</dd>
        </div>
      ))}
    </dl>
  );
}

/* ── 段头：宋版书的"栏目小标 + 界栏" ───────────────────────── */

function SectionHead({ ordinal, title, hint }: { ordinal: string; title: string; hint?: string }) {
  return (
    <div className="p5-book-rule">
      <h2 className="p5-book-heading">
        <span className="mr-4 align-baseline text-note tracking-[0.3em] text-seal">{ordinal}</span>
        {title}
      </h2>
      {hint && <span className="shrink-0 text-note tracking-[0.22em] text-muted">{hint}</span>}
    </div>
  );
}

/* ── 一、能量总览：表格 ───────────────────────────────────── */

function OverviewTable({ rows }: { rows: ReportRow[] }) {
  return (
    <table className="p5-book-table p5-report-overview">
      <thead>
        <tr className="border-b rule">
          <th scope="col" className="w-[5.2rem] py-2.5 pr-4 text-note font-normal uppercase tracking-[0.26em] text-muted">项目</th>
          <th scope="col" className="py-2.5 pr-4 text-note font-normal uppercase tracking-[0.26em] text-muted">内容</th>
          <th scope="col" className="w-[5rem] py-2.5 text-right text-note font-normal uppercase tracking-[0.26em] text-muted">出处</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row, index) => (
          <tr key={`${row.key}-${index}`} className="border-b rule align-top">
            <th scope="row" className="py-2.5 pr-4 text-left font-serif text-note font-normal tracking-[0.06em] text-muted">
              {row.key}
            </th>
            <td className="break-words py-2.5 pr-4 text-note leading-[1.85] text-ink/85">{row.value}</td>
            <td className="py-2.5 text-right text-note tracking-[0.2em] text-muted">
              {sourceLabel(row.from)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/* ── 二、底牌：正常段落 ───────────────────────────────────── */

function BaseBlocks({ blocks, knowledge }: {
  blocks: ReportBaseBlock[];
  knowledge: Record<string, KnowledgeNote>;
}) {
  return (
    <div>
      {blocks.map((block, index) => (
        <article key={`${block.type}-${index}`} className="border-b rule py-7 last:border-b-0">
          {block.type === "qa" ? (
            <>
              {block.question && (
                <p className="p5-book-prose font-semibold">
                  <span className="mr-2 text-note tracking-[0.24em] text-seal">问</span>
                  {block.question}
                </p>
              )}
              {block.answer && (
                <p className="mt-3 whitespace-pre-wrap p5-book-prose">
                  <AnchoredText text={block.answer} knowledge={knowledge} />
                </p>
              )}
              <Evidence evidence={block.evidence} />
            </>
          ) : (
            <>
              {block.label && (
                <p className="text-note uppercase tracking-[0.26em] text-muted">{block.label}</p>
              )}
              <p className="mt-2.5 whitespace-pre-wrap p5-book-prose">
                <AnchoredText text={block.text} knowledge={knowledge} />
              </p>
            </>
          )}
        </article>
      ))}
    </div>
  );
}

/* ── 溯源：这段解读凭什么这么说 ───────────────────────────── */

/**
 * 「为什么是这样说的？」折叠块。
 *
 * 正文里的 `[八字.日主.强弱=身弱]` 对普通读者是一串黑话，对会看盘的人是唯一的锚。
 * 这里把两者接起来：左边是正文声称的，右边是盘里实际存的。
 *
 * 三态必须分开显示（写在 tests/test_evidence_panel.py 里）：
 * 一致 / 不一致 / 无法核对——把"无法核对"画成"错"会让用户怀疑整份报告，
 * 而这恰恰是我们最不想给的体验。
 */
function Evidence({ evidence }: { evidence?: EvidenceRow[] }) {
  if (!evidence?.length) return null;
  const agree = evidence.filter((row) => row.ok === true).length;
  return (
    <details className="group mt-3">
      <summary className="flex cursor-pointer list-none items-baseline gap-2 text-note tracking-[0.12em] text-muted hover:text-muted">
        <span className="group-open:hidden">▸ 核对依据</span>
        <span className="hidden group-open:inline">▾ 收起依据</span>
        <span className="text-muted">
          {agree}/{evidence.length} 条与盘面一致
        </span>
      </summary>
      <table className="p5-book-table mt-2 tabular-nums">
        <thead>
          <tr className="text-note uppercase tracking-[0.18em] text-muted">
            <th scope="col" className="py-1 text-left font-normal">正文锚点</th>
            <th scope="col" className="py-1 text-left font-normal">盘面值</th>
            <th scope="col" className="py-1 text-right font-normal">核对</th>
          </tr>
        </thead>
        <tbody>
          {evidence.map((row, index) => (
            <tr key={`${row.anchor}-${index}`} className="border-t rule align-baseline">
              <td className="py-1 pr-3 font-mono text-note text-muted">{row.key}</td>
              <td className="py-1 pr-3 text-muted">
                {row.actual === null || row.actual === undefined
                  ? "—"
                  : String(row.actual)}
              </td>
              <td className="py-1 text-right">
                <span className={row.ok === true ? "text-[#4a6b5c]"
                                : row.ok === false ? "text-seal" : "text-muted"}>
                  {row.ok === true ? "一致" : row.ok === false ? "不一致" : "无法核对"}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {/* 同一个档位说明（卡片外的依据位置）：主题卡与这里必须说同一句话。
          注意这里的行是「正文锚点 vs 盘面值」，证明的是"这句话引用的字段确实在盘里"，
          不是出处；所以档位说明跟在表后，不冒充表里某一列。
          文案来自 lib/evidence.ts，两处漂移就会让读者以为哪一处更权威。 */}
      <p className="mt-2.5 text-note leading-[1.8] text-muted">{EVIDENCE_TIER_NOTE}</p>
    </details>
  );
}

/* ── 三、破局：编号清单，三要素分行 ───────────────────────── */

function AdviceList({ items, sessionId }: { items: ReportAdviceItem[]; sessionId: string }) {
  const [marks, setMarks] = useState<Record<string, FeedbackMark>>({});
  const [pending, setPending] = useState<number | null>(null);
  const [note, setNote] = useState<string | null>(null);

  // 刷新后恢复：标记存在服务端，但只在用户点了按钮时才写
  useEffect(() => {
    let alive = true;
    fetchFeedback(sessionId).then((data) => {
      if (alive) setMarks(data);
    });
    return () => { alive = false; };
  }, [sessionId]);

  async function submit(index: number, verdict: Verdict) {
    setPending(index);
    setNote(null);
    try {
      const mark = await postFeedback(sessionId, index, verdict, clientId());
      setMarks((prev) => ({ ...prev, [String(index)]: mark }));
    } catch (reason) {
      setNote(reason instanceof Error ? reason.message : "没记上，稍后再试。");
    } finally {
      setPending(null);
    }
  }

  return (
    <>
      <ol>
        {items.map((item, index) => (
          <li key={item.index} className="p5-report-advice grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 border-b rule py-5 last:border-b-0">
            <span className="pt-1 text-note tabular-nums tracking-[0.16em] text-muted">
              {String(index + 1).padStart(2, "0")}
            </span>
            <div>
              {item.when && (
                <p>
                  <span className="p5-book-stamp text-seal">{item.when}</span>
                </p>
              )}
              <p className={`p5-book-prose ${item.when ? "mt-3" : ""}`}>
                {item.do}
              </p>
              <p className="mt-2.5 text-note leading-[1.9] text-muted">自检：{item.verify}</p>
              <VerdictRow mark={marks[String(item.index)]} pending={pending === item.index}
                          onPick={(verdict) => submit(item.index, verdict)} />
            </div>
          </li>
        ))}
      </ol>
      {note && <p className="mt-4 text-note text-seal">{note}</p>}
    </>
  );
}

/**
 * 「做到了吗」——产品里唯一一处向用户要信息的地方。
 *
 * 只问落地，不问准不准：准不准没有外部真值，问了也只是在收集客套话。
 * 这三态的用途只有一个，就是决定**下次先看哪块**（`/api/carryover`）。
 */
function VerdictRow({ mark, pending, onPick }: {
  mark?: FeedbackMark;
  pending: boolean;
  onPick: (verdict: Verdict) => void;
}) {
  return (
    <div className="p5-report-feedback mt-3 flex flex-wrap items-center gap-x-4 gap-y-1.5">
      <span className="text-note tracking-[0.18em] text-muted">做到了吗</span>
      {(Object.keys(VERDICT_LABEL) as Verdict[]).map((verdict) => {
        const active = mark?.verdict === verdict;
        return (
          <button
            key={verdict}
            type="button"
            disabled={pending}
            onClick={() => onPick(verdict)}
            aria-pressed={active}
            className={`border-b pb-0.5 text-note tracking-[0.1em] transition-colors disabled:opacity-40 ${
              active
                ? "border-[#8f241c] text-seal"
                : "border-transparent text-muted hover:border-ink/25 hover:text-muted"
            }`}
          >
            {VERDICT_LABEL[verdict]}
          </button>
        );
      })}
      {mark && <span className="text-note tracking-[0.1em] text-muted">已记下，可改</span>}
    </div>
  );
}

/* ── 四、今日金句：引文块 + 依据 ──────────────────────────── */

function GoldenLine({ text, basis, note }: { text: string; basis: string[]; note: string }) {
  return (
    <figure className="p5-report-line mt-4">
      <blockquote className="font-serif text-reading leading-[1.95] tracking-[0.04em] text-ink">
        {text}
      </blockquote>
      <figcaption className="mt-6">
        {basis.length > 0 && (
          <p className="text-note leading-[2] tracking-[0.06em] text-muted">
            依据：{basis.join("；")}
          </p>
        )}
        {note && <p className="mt-1.5 text-note leading-[1.9] tracking-[0.06em] text-muted">{note}</p>}
      </figcaption>
    </figure>
  );
}

/* ── 五、原典判据：原文 + 出处 + 同向性 + 档位 ─────────────── */

/**
 * 本会话命中的原典判据，**全部**列出来（`judgment_cards.index_of` 不设条数上限）。
 *
 * 与解读页「原典依据（N）」的关系：同一条判据在两页上是**同一份数据、同一个形状**
 * （后端 `judgment_cards.resolve` 给的 `id/claim/quote/reading/source/verdict/grade`），
 * 所以这里不做任何再加工——不截断引文、不把 `quote` 概括成一句、
 * 不把「原典部分支持」写成「有原文支持」。
 *
 * `quote`（原书逐字原文）与 `reading`（我们的读法）必须分行画：
 * 文字块只放 `quote`，`reading` 只作下方一行小字，且与原文相同时不重复显示。
 * 把两者并成一段，等于让读者以为概括也是书上写的。
 *
 * 为什么要把 `grade`（档位）单独摆出来：`verdict`（同向性）说的是"这条读法与原典
 * 同不同向"，`grade` 说的是"原典支持到哪一层"。只给同向性，读者会把
 * 「支持」当成「原书就是这么说的」——这两件事中间还差一层原典覆盖度。
 *
 * 为什么整块跟着 `rows` 走：`rows` 为空时 ReportBody 直接不渲染本节
 * （占星会话 0 条判据就是这样），不给空抽屉。
 */
function JudgmentList({ rows }: { rows: JudgmentRow[] }) {
  return (
    <>
      <ul className="mt-8 space-y-7">
        {rows.map((row, index) => {
          // 「读法」是我们的概括，**不是原书文字**：仅当它确实有别于逐字原文时才单独摆一行。
          // 空串 / 纯空白 / 与 `quote` 相同（含只差首尾空白）都不显示——
          // 原文旁边再抄一遍，读者会把它也当成引文。
          const reading = (row.reading ?? "").trim();
          // 外文底本（星盘）：按中文读法展示，英文原文留在数据里供核对。
          // 与解读页同一口径，判据只认后端给的 `lang`。
          const foreign = row.lang === "en" && reading.length > 0;
          const showReading = !foreign && reading.length > 0 && reading !== row.quote.trim();
          return (
            <li key={`${row.id}-${index}`} className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 border-b rule pb-5 last:border-b-0">
              <span className="pt-1 text-note tabular-nums tracking-[0.16em] text-muted">
                {String(index + 1).padStart(2, "0")}
              </span>
              <div>
                {/* 引文一字不改：不加省略号、不截断、不改排比、不翻译。
                    `whitespace-pre-wrap` 保留原文自己的换行（韵文体靠它才不会糊成一段）。
                    外文底本例外：版面摆中文读法，英文只在数据里（`lang === "en"`）。 */}
                <blockquote className="whitespace-pre-wrap border-l-2 border-[#8f241c]/30 pl-4
                                       p5-book-prose">
                  {foreign ? reading : row.quote}
                </blockquote>
                {foreign && (
                  <p className="mt-1.5 text-note leading-[1.8] tracking-[0.02em] text-muted">
                    原文为英文，本版面按中文读法展示；原文可在数据中核对。
                  </p>
                )}
                {showReading && (
                  <p className="mt-2.5 break-words text-note leading-[1.9] tracking-[0.02em] text-muted">
                    <span className="mr-2 text-note tracking-[0.12em] text-element-earth">读法</span>
                    {reading}
                  </p>
                )}
                <div className="mt-2.5 flex flex-wrap items-baseline gap-x-4 gap-y-1
                                text-note tracking-[0.04em] text-muted">
                  {row.source && <span>{row.source}</span>}
                  {row.verdict && <span className="text-seal">同向性：{row.verdict}</span>}
                  {row.grade && <span>档位：{row.grade}</span>}
                </div>
              </div>
            </li>
          );
        })}
      </ul>
      <p className="mt-4 text-note leading-[1.9] text-muted">{JUDGMENT_QUOTE_NOTE}</p>
    </>
  );
}

/* ── 附录 / 免责声明：原生 details，不引第三方折叠件 ──────── */

function Fold({ summary, children }: { summary: string; children: React.ReactNode }) {
  return (
    <details className="group border-b rule py-5">
      <summary className="flex cursor-pointer list-none items-baseline gap-3 text-note tracking-[0.22em] text-muted [&::-webkit-details-marker]:hidden hover:text-seal">
        <span aria-hidden className="inline-block group-open:hidden">▸</span>
        <span aria-hidden className="hidden group-open:inline-block">▾</span>
        {summary}
      </summary>
      <div className="mt-4">{children}</div>
    </details>
  );
}
