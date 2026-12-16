"use client";

import { useMemo, useState } from "react";

import AnchoredText from "@/components/AnchoredText";
import { EVIDENCE_TIER_NOTE, JUDGMENT_QUOTE_NOTE } from "@/lib/evidence";


/**
 * 主题卡：一次解读的主体。
 *
 * 结构来自后端 `orchestrator.cards`（五层里的解释层/行动层/溯源层/边界层），
 * 这里只做排版与**渐进披露**：
 *  - 简洁：洞察 + 每张卡一句观察（读者先知道"说中我没有"）；
 *  - 标准：加上场景、张力、尝试、反思（默认）；
 *  - 专业：再展开依据（锚点 + 容许度）与自检明细。
 *
 * 为什么要三档而不是一套：同一份内容塞满术语会挡住新手，只给结论又留不住进阶用户。
 * 档位只影响**展开程度**，不影响内容——不会因为选了"简洁"就少算一次。
 */

// `judgments` 的形状只有 `lib/charttypes.ts::JudgmentRow` 一处真源（`ReadingCard` 已引用它）。
// 这里只补卡片路径独有的 `evidence`（后端翻好的溯源行）。
export type ReadingCard = import("@/lib/reading").ReadingCard & {
  /** 后端翻好的溯源行（含容许度/入相出相）；没有时退回只显示锚点原文 */
  evidence?: { system: string; field: string; value: string; detail?: string }[];
};

export type Depth = "brief" | "standard" | "expert";

/**
 * 分点字段（`scenes` / `reflect`）的清洗：剔除空条目与首尾空白。
 *
 * 后端现在按内容取舍，「场景」可能只写一条，也可能整段没有。空条目要是漏到版面上，
 * 读者看到的会是一个孤零零的圆点、或者一个跟着空白的「想一想」——
 * 那比不显示更糟，因为它看起来像坏了。统一在这里剔干净，
 * 下面各处只需要判 `length > 0`，不会再出现"标题在、内容空"的一行。
 *
 * 非字符串条目按没有处理：宁可少一条，也不要往版面上印 `[object Object]`。
 */
function cleanList(items?: string[] | null): string[] {
  return (items ?? [])
    .map((item) => (typeof item === "string" ? item.trim() : ""))
    .filter((item) => item.length > 0);
}

export default function ThemeCards({
  cards,
  boundary,
  sessionId,
  depth,
  title = "要点",
  boundaryTitle = "这盘哪里不可靠",
  summaries,
}: {
  cards: ReadingCard[];
  boundary: string[];
  sessionId: string | null;
  depth: Depth;
  /** 栏目名。默认是"盘"的说法；起卦（梅花）传"卦"，不把卦叫成盘。 */
  title?: string;
  boundaryTitle?: string;
  /**
   * 按体系分段时的说明行：`{bazi: "庚午 辛巳 乙酉 癸未 · 身弱 · 伤官格"}`。
   * 有它就按 `card.script` 分栏（生辰测算 = 八字 + 紫微，P5-102）；
   * 没有就照旧一列排（塔罗/卦/星盘）。
   */
  summaries?: Record<string, string>;
}) {
  if (!cards.length) return null;

  // 前端兜底去重（P5-115）：流式过程中模型偶尔把整组卡写两遍，
  // 后端按签名去重也可能因字段顺序微差漏掉。读者不该看到两张一样的卡，
  // 所以渲染前按「标题 + 解释」再滤一次——只影响显示，不改数据。
  const uniqueCards: ReadingCard[] = [];
  const seenKeys = new Set<string>();
  for (const card of cards) {
    const title = (card.title ?? "").trim();
    const observe = (card.observe ?? "").trim();
    // 字段还没到（流式半张卡）时不能按空值去重，否则四张会被折成一张。
    if (!title && !observe) { uniqueCards.push(card); continue; }
    const key = `${title}|${observe}`;
    if (seenKeys.has(key)) continue;
    seenKeys.add(key);
    uniqueCards.push(card);
  }
  cards = uniqueCards;

  // 分栏：按体系顺序稳定排列，只有真的有两种以上体系时才分。
  const SCRIPT_ORDER = ["八字", "紫微", "星盘", "塔罗", "卦"];
  const scripts = Array.from(new Set(cards.map((card) => card.script).filter(Boolean))) as string[];
  const grouped = scripts.length > 1;
  const ordered = grouped
    ? [...cards].sort((a, b) =>
        SCRIPT_ORDER.indexOf(a.script ?? "") - SCRIPT_ORDER.indexOf(b.script ?? ""))
    : cards;
  const summaryOf = (script: string) =>
    summaries?.[script === "八字" ? "bazi" : script === "紫微" ? "ziwei"
      : script === "星盘" ? "astro" : ""] ?? "";

  return (
    <section className="p3-theme-cards" aria-label={title}>
      <h2 className="p3-section-title">{title}</h2>
      <ol className="p3-card-list">
        {ordered.map((card, index) => {
          const previous = index > 0 ? ordered[index - 1].script : null;
          const script = card.script ?? "";
          const head = grouped && script !== "" && script !== previous;
          // 分区内重新编号：同一分区里连续计数，换分区归 1。
          const order = grouped
            ? ordered.slice(0, index + 1).filter((item) => item.script === script).length
            : undefined;
          return (
            <li key={card.index} data-reading-card>
              {head && (
                <div className="mb-5 border-t rule pt-5">
                  <p className="flex flex-wrap items-baseline gap-x-3">
                    <span className="text-note tracking-[0.24em] text-seal">{script}</span>
                    {summaryOf(script) && (
                      <span className="text-note leading-[1.7] tracking-[0.02em] text-muted">
                        {summaryOf(script)}
                      </span>
                    )}
                  </p>
                </div>
              )}
              <CardBlock card={card} sessionId={sessionId} depth={depth} order={order} />
            </li>
          );
        })}
      </ol>

      {boundary.length > 0 && (
        <div className="mt-10 border-t rule pt-6">
          <p className="mb-2.5 text-note tracking-[0.14em] text-muted">{boundaryTitle}</p>
          <ul className="space-y-1.5">
            {boundary.map((item, index) => (
              <li key={index} className="p3-prose flex gap-2">
                <span className="text-accent">·</span>
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

function CardBlock({ card, sessionId, depth, order }: {
  card: ReadingCard; sessionId: string | null; depth: Depth;
  /** 分区内的序号（1 起）。分栏时每段从 01 重排，不用全局 index——
   *  否则八字从 02 起、紫微又从 01 起，读者看到的是断掉的编号。 */
  order?: number;
}) {
  const [evidenceChoice, setEvidenceChoice] = useState<{ depth: Depth; open: boolean }>();
  const openEvidence = evidenceChoice?.depth === depth ? evidenceChoice.open : depth === "expert";
  const [verdict, setVerdict] = useState<string>("");
  const evidence = useMemo(() => card.evidence ?? [], [card.evidence]);
  const judgments = useMemo(() => card.judgments ?? [], [card.judgments]);
  const [openJudgments, setOpenJudgments] = useState(false);
  const warn = (card.quality ?? []).length > 0 || (card.blocked ?? []).length > 0;
  // hard gate 的卡不展示「原典」：不能用别的有效 id 冒充主命题的依据。
  const unsupported = card.unsupported === true || card.publication_status === "inference";
  const sourceClaim = card.publication_status === "source" && !unsupported
    ? (card.source_claim ?? "").trim() : "";
  const visibleJudgments = (Boolean(card.tradition) && (card.blocked ?? []).length > 0)
    || unsupported ? [] : judgments;

  // 六个字段里只有「卡名 + 观察」是骨架，其余都可能整段没有（见 lib/reading.ts）。
  // 缺失在线上有两种样子：键不出现（`undefined`）与空串/空数组。这里统一收敛成
  // "空字符串 / 空数组"，下面每个区块只判一次真假——缺就整段不渲染，
  // 不写「暂无」「待补充」之类的填充词：宁可不显示，也不编一条出来。
  const takeaway = (card.takeaway ?? "").trim();
  const observe = (card.observe ?? "").trim();
  /** 盘面行：一句推理（术语 + 白话 + 所以）。后端没写就整行不渲染。 */
  const basisLine = (card.basis_line ?? "").trim();
  const tension = (card.tension ?? "").trim();
  const attempt = (card.attempt ?? "").trim();
  const tradition = (card.tradition ?? "").trim();
  const termStyle = Boolean(tradition);
  const scenes = cleanList(card.scenes);
  const reflect = cleanList(card.reflect);
  const anchors = cleanList(card.anchors);
  // 标题与金句现在都是「术语：断语」：同一个术语重复两遍只会让卡头变吵。
  // 术语相同就不重复渲染金句；术语不同（金句补充了另一面）才留作副题。
  const termOf = (text: string) => (text ?? "").split(/[：:]/)[0].trim();
  const showTakeaway = Boolean(takeaway) && termOf(takeaway) !== termOf(card.title);
  const basisBlock = basisLine ? (
    <p className="mt-2.5 border-l border-[#8a6a2a]/30 pl-3 text-note
                  leading-[1.85] text-muted">
      <AnchoredText text={basisLine} />
    </p>
  ) : null;

  return (
    <div className="p3-theme-card" data-card-main-claim={card.main_claim ?? ""}
         data-publication-status={card.publication_status ?? ""}>
      <span className="p3-reading-number">{String(order ?? card.index + 1).padStart(2, "0")}</span>
      <div className="min-w-0">
        <h3 className={showTakeaway ? "p3-card-title" : "p3-card-takeaway"}>
          {card.title}
          {warn && (
            <span title={[...(card.blocked ?? []), ...(card.quality ?? []).map((q) => q.reason)]
                          .join("\n")}
                  className="ml-2 cursor-help text-note text-muted">· 待核</span>
          )}
        </h3>

        {/* 金句：慢读者靠它一秒抓重点，扫读者滑过去也知道这张卡在说什么。
            放卡头而不是卡尾——它是"骨头"，不是总结。
            没有金句就整段不渲染：卡名（h3）下面直接接观察，不留空行、
            不补一句占位。卡头因此仍是满的，读者不会看到"开头是空的"。 */}
        {showTakeaway && (
          <p className="p3-card-takeaway mt-1">
            {takeaway}
          </p>
        )}

        {/* 观察是骨架里必填的那一句：它缺了，这张卡就没有可读的正文。
            所以不摆一个空段落占位——这一行也一起不渲染。 */}
        {/* 术语型新卡：先给盘面/术语出处，再读意象；旧卡仍先观察、后盘面。 */}
        {termStyle && basisBlock}

        {observe && (
          <p className="p3-prose mt-3">
            <AnchoredText text={observe} />
          </p>
        )}

        {!termStyle && basisBlock}

        {depth !== "brief" && (
          <>
            {/* 场景可以只有一条：一条就是一行，不加序号，也不为了对齐凑满三条
                （凑出来的那几条正是"套话感"的来源）。空条目已在 cleanList 里剔掉。 */}
            {scenes.length > 0 && (
              <ul className="mt-3 space-y-1.5">
                {scenes.map((scene, index) => (
                  <li key={index} className="p3-prose flex gap-2">
                    <span className="mt-[0.55em] h-1 w-1 shrink-0 rounded-full bg-ink/25" />
                    <span><AnchoredText text={scene} /></span>
                  </li>
                ))}
              </ul>
            )}

            {/* 三处小标（张力 / 可尝试 / 想一想）都放在条件**里面**：字段缺了，
                连同小标一起不渲染。这是本组件最容易退化成"空标题行"的地方——
                一旦把标签挪到条件外面、只留内容在条件里，页面就会出现
                一个写着「张力」后面什么都没有的行。 */}
            {tension && (
              <p className="p3-prose mt-5 border-t border-dashed rule pt-3.5">
                <AnchoredText text={tension} />
              </p>
            )}

            {attempt && (
              <p className="p3-prose mt-3 border-l-2 border-seal/40 pl-4">
                <span className="p3-card-label">可尝试</span><AnchoredText text={attempt} />
              </p>
            )}

            {/* 反思可以是 1 条，也可以整段没有。1 条就是一句追问，不需要序号；
                多条仍并排在同一行（"想一想"紧跟第一问，是刻意的紧凑设计）。 */}
            {reflect.length > 0 && (
              <p className="p3-prose mt-4">
                <span className="p3-card-label">想一想</span>{reflect.join("　")}
              </p>
            )}
          </>
        )}

        {unsupported && (
          <p data-card-inference className="mt-3 border-l-2 border-amber-700/40 pl-3 text-note text-muted">
            盘面推读 · 无原典支持
          </p>
        )}

        {!unsupported && sourceClaim && (
          <p data-card-source-claim className="mt-3 border-l-2 border-[#8a6a2a]/45 pl-3 text-note text-muted">
            原典支持 · 「{sourceClaim}」
          </p>
        )}

        {termStyle && tradition && (
          <p className="mt-4 border-t border-dashed rule pt-3 text-note leading-[1.85] text-muted">
            {tradition}
          </p>
        )}

        <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-2 text-note">
          {/* 没有锚点就不留这颗按钮：写着「盘面依据（0）」、点开又是空的，
              读者会以为页面坏了。依据是这张卡的溯源，缺了是后端的硬错（card:no_anchor），
              界面上只负责不把缺口画成一个能点的空抽屉。 */}
          {depth !== "brief" && anchors.length > 0 && (
            <button type="button" data-card-evidence aria-expanded={openEvidence}
                    onClick={() => setEvidenceChoice({ depth, open: !openEvidence })}
                    className="border-b border-dashed border-ink/25 pb-px text-muted
                               transition-colors hover:text-ink/70">
              {openEvidence ? "收起盘面依据" : `盘面依据 ${anchors.length}`}
            </button>
          )}
          {/* 原典依据：这是「凭什么这么判」的入口。盘面依据回答"值对不对"，
              原典依据回答"判断有没有出处"——两件事，所以两颗按钮，不合并。 */}
          {visibleJudgments.length > 0 && (
            <button type="button" data-card-judgments aria-expanded={openJudgments} onClick={() => setOpenJudgments((prev) => !prev)}
                    className="border-b border-dashed border-ink/25 pb-px text-muted
                               transition-colors hover:text-ink/70">
              {openJudgments ? "收起" : "原典 " + visibleJudgments.length}
            </button>
          )}
          <Feedback sessionId={sessionId} index={card.index} verdict={verdict}
                    onPick={setVerdict} />
        </div>

        {openJudgments && visibleJudgments.length > 0 && (
          <ul data-card-judgment-rows className="mt-3 space-y-2 bg-paper px-4 py-3">
            {visibleJudgments.map((row, index) => {
              // 「读法」是我们的概括，**不是原文**：只有在它确实有别于逐字原文时才摆出来。
              // 空串 / 纯空白 / 与 `quote` 相同（含只差首尾空白）都不显示——
              // 把原文再念一遍会给读者一个错觉：那也是书上的一行。
              const reading = (row.reading ?? "").trim();
              // 外文底本（星盘）：版面按中文读法展示，英文原文留在数据里供核对。
              // 依据是后端给的 `lang`，不靠"看起来有没有汉字"猜——§10 第 1 错就是
              // "英文原文进中文正文"，这里是从展示层把它挡住。
              const foreign = row.lang === "en" && reading.length > 0;
              const showReading = !foreign && reading.length > 0 && reading !== row.quote.trim();
              return (
                <li key={index} className="text-note leading-[1.9] text-muted">
                  <blockquote className="border-l-2 border-seal/25 pl-2.5
                                         text-ink/70">{foreign ? reading : row.quote}</blockquote>
                  {foreign && (
                    <p className="mt-1 text-note leading-[1.75] text-muted">
                      原文为英文，本版面按中文读法展示；原文可在数据中核对。
                    </p>
                  )}
                  {showReading && (
                    <p className="mt-1.5 break-words text-note leading-[1.8] text-muted">
                      <span className="mr-1.5 text-note tracking-[0.1em] text-accent">读法</span>
                      {reading}
                    </p>
                  )}
                  <div className="mt-1 flex flex-wrap items-baseline gap-x-2 text-note text-muted">
                    <span>{row.source}</span>
                    {row.verdict && <span className="text-seal">同向性：{row.verdict}</span>}
                  </div>
                </li>
              );
            })}
            <li className="pt-1 text-note leading-[1.75] text-muted">
              {JUDGMENT_QUOTE_NOTE}
            </li>
          </ul>
        )}

        {depth !== "brief" && openEvidence && anchors.length > 0 && (
          <>
            <ul data-card-evidence-rows className="mt-3 space-y-1 bg-paper px-4 py-3">
              {evidence.length ? evidence.map((row, index) => (
                <li key={index} className="flex flex-wrap items-baseline gap-x-2 text-note
                                           leading-[1.8] text-muted">
                  <span className="text-muted">{row.system}</span>
                  <span className="text-ink/75">{row.field}</span>
                  <span className="text-seal">{row.value}</span>
                  {row.detail && <span className="text-muted">{row.detail}</span>}
                </li>
              )) : anchors.map((anchor, index) => <li key={index}>{anchor}</li>)}
            </ul>

            {/* 依据档位：这句属于"较真的人才需要"的元信息，所以跟依据一起折叠——
                不展开就不占常规阅读的版面（普通读者先看说中他没有）。
                文案取自 lib/evidence.ts，与报告页「核对依据」同一句：
                依据只到通行说法、我们没核过影印原文，两处说法必须一致，
                否则读者会以为其中一处更权威（docs/22 的分档只有三档）。 */}
            <p data-evidence-tier className="mt-1.5 text-note text-muted">
              {EVIDENCE_TIER_NOTE}
            </p>
          </>
        )}
      </div>
    </div>
  );
}

/**
 * 反馈：符合 / 不太像 / 想深入。
 *
 * 位置贴着结论而不是放页脚：读者判断"像不像"的那一刻就在读这句话，
 * 走开去别处点赞，多数人不会做。
 */
function Feedback({ sessionId, index, verdict, onPick }: {
  sessionId: string | null; index: number; verdict: string;
  onPick: (next: string) => void;
}) {
  /** "不太像"之后要问一句为什么：只变个颜色，读者会觉得反馈被吞了（docs/55 §7）。 */
  const [asking, setAsking] = useState(false);
  const [thanks, setThanks] = useState("");

  const send = async (verdictKey: string, note?: string) => {
    if (!sessionId) return;
    try {
      await fetch(`${process.env.NEXT_PUBLIC_API_BASE ?? "http://127.0.0.1:8000"}/api/feedback`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sessionId, item_index: index,
                               verdict: verdictKey === "think" ? "partial" : verdictKey,
                               target: "card", note }),
      });
    } catch {
      /* 记不上不影响阅读；下次仍会显示可点 */
    }
  };

  const options: [string, string][] = [
    ["done", "符合我"], ["partial", "不太像"], ["think", "想深入"],
  ];
  const reasons: [string, string, string][] = [
    ["scene", "场景不对", "收到，下次少写这类场景。"],
    ["feel", "我的感受不是这样", "收到，下次换成别的说法试试。"],
    ["harsh", "说得太绝对了", "收到，下次把话说轻一点。"],
  ];

  if (thanks) {
    return <span className="text-note text-seal">{thanks}</span>;
  }

  return (
    <span className="flex flex-wrap items-baseline gap-x-3 gap-y-1.5">
      {!asking && options.map(([key, label]) => (
        <button key={key} type="button"
                onClick={async () => {
                  onPick(key);
                  if (key === "partial") {
                    setAsking(true);
                    return;
                  }
                  await send(key);
                }}
                className={`transition-colors ${
                  verdict === key ? "text-seal" : "text-muted hover:text-ink/80"
                }`}>
          {label}
        </button>
      ))}
      {asking && (
        <>
          <span className="text-note text-muted">是哪部分不太像？</span>
          {reasons.map(([key, label, reply]) => (
            <button key={key} type="button"
                    onClick={async () => {
                      setAsking(false);
                      setThanks(reply);
                      await send("partial", label);
                    }}
                    className="border-b border-dashed border-ink/25 pb-px text-note
                               text-muted transition-colors hover:text-seal">
              {label}
            </button>
          ))}
        </>
      )}
    </span>
  );
}


