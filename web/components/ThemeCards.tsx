"use client";

import { useMemo, useState } from "react";

import AnchoredText from "@/components/AnchoredText";
import { EVIDENCE_TIER_NOTE } from "@/lib/evidence";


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

export type ReadingCard = import("@/lib/reading").ReadingCard & {
  /** 后端翻好的溯源行（含容许度/入相出相）；没有时退回只显示锚点原文 */
  evidence?: { system: string; field: string; value: string; detail?: string }[];
};

export type Depth = "brief" | "standard" | "expert";

const DEPTH_LABEL: Record<Depth, string> = { brief: "简洁", standard: "标准", expert: "专业" };

export default function ThemeCards({
  insight,
  cards,
  boundary,
  sessionId,
  depth,
  onDepthChange,
  title = "这张盘最突出的",
  boundaryTitle = "这盘哪里不可靠",
}: {
  insight: string;
  cards: ReadingCard[];
  boundary: string[];
  sessionId: string | null;
  depth: Depth;
  onDepthChange: (next: Depth) => void;
  /** 栏目名。默认是"盘"的说法；起卦（梅花）传"卦"，不把卦叫成盘。 */
  title?: string;
  boundaryTitle?: string;
}) {
  if (!cards.length && !insight) return null;

  return (
    <section className="rise mt-12">
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <p className="label">{title}</p>
        {/* 档位切换：只改展开程度，不改内容 */}
        <div className="flex items-baseline gap-3 text-[11.5px]">
          {(Object.keys(DEPTH_LABEL) as Depth[]).map((key) => (
            <button key={key} type="button" onClick={() => onDepthChange(key)}
                    className={`border-b pb-0.5 tracking-[0.08em] transition-colors ${
                      depth === key
                        ? "border-[#8f241c] text-[#8f241c]"
                        : "border-transparent text-ink/35 hover:text-ink/65"
                    }`}>
              {DEPTH_LABEL[key]}
            </button>
          ))}
        </div>
      </div>

      {insight && (
        <p className="max-w-3xl border-l-[3px] border-[#8f241c] pl-6 font-serif text-[1.45rem]
                      leading-[1.95] tracking-[0.02em]">
          {insight}
        </p>
      )}

      <ol className="mt-8 space-y-8">
        {cards.map((card) => (
          <CardBlock key={card.index} card={card} sessionId={sessionId} depth={depth} />
        ))}
      </ol>

      {boundary.length > 0 && (
        <div className="mt-10 border-t rule pt-6">
          <p className="mb-2.5 text-[11.5px] tracking-[0.14em] text-ink/50">{boundaryTitle}</p>
          <ul className="space-y-1.5">
            {boundary.map((item, index) => (
              <li key={index} className="flex gap-2 text-[12.5px] leading-[1.9] text-ink/65">
                <span className="text-[#8a6a2a]/70">·</span>
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

function CardBlock({ card, sessionId, depth }: {
  card: ReadingCard; sessionId: string | null; depth: Depth;
}) {
  const [openEvidence, setOpenEvidence] = useState(false);
  const [verdict, setVerdict] = useState<string>("");
  const evidence = useMemo(() => card.evidence ?? [], [card.evidence]);
  const warn = (card.quality ?? []).length > 0 || (card.blocked ?? []).length > 0;

  return (
    <li className="grid grid-cols-[auto_1fr] gap-x-5 border-b rule pb-9">
      <span className="num pt-1">{String(card.index + 1).padStart(2, "0")}</span>
      <div>
        <h3 className="font-serif text-[1.05rem] tracking-[0.06em] text-ink/85">
          {card.title}
          {warn && (
            <span title={[...(card.blocked ?? []), ...(card.quality ?? []).map((q) => q.reason)]
                          .join("\n")}
                  className="ml-2 cursor-help text-[10.5px] text-ink/30">· 待核</span>
          )}
        </h3>

        {/* 金句：慢读者靠它一秒抓重点，扫读者滑过去也知道这张卡在说什么。
            放卡头而不是卡尾——它是"骨头"，不是总结。 */}
        {card.takeaway && (
          <p className="mt-2.5 font-serif text-[1.12rem] leading-[1.75] tracking-[0.04em] text-ink/75">
            <span aria-hidden className="mr-2 text-[#8f241c]/70">「</span>
            {card.takeaway}
            <span aria-hidden className="ml-0.5 text-[#8f241c]/70">」</span>
          </p>
        )}

        <p className="mt-3 text-[15px] leading-[1.95] text-ink/85">
          <AnchoredText text={card.observe} />
        </p>

        {depth !== "brief" && (
          <>
            {card.scenes.length > 0 && (
              <ul className="mt-3 space-y-1.5">
                {card.scenes.map((scene, index) => (
                  <li key={index} className="flex gap-2 text-[13.5px] leading-[1.9] text-ink/65">
                    <span className="mt-[0.55em] h-1 w-1 shrink-0 rounded-full bg-ink/25" />
                    <span><AnchoredText text={scene} /></span>
                  </li>
                ))}
              </ul>
            )}

            {card.tension && (
              <p className="mt-3 text-[13.5px] leading-[1.95] text-ink/65">
                <span className="mr-2 text-[11.5px] tracking-[0.1em] text-[#8a6a2a]/80">张力</span>
                <AnchoredText text={card.tension} />
              </p>
            )}

            {card.attempt && (
              <p className="mt-3 border-l-2 border-[#8f241c]/35 pl-4 text-[13.5px]
                            leading-[1.95] text-ink/80">
                <span className="mr-2 text-[11.5px] tracking-[0.1em] text-[#8f241c]/70">可尝试</span>
                <AnchoredText text={card.attempt} />
              </p>
            )}

            {card.reflect.length > 0 && (
              <p className="mt-3 text-[13px] leading-[1.9] text-ink/55">
                <span className="mr-2 text-[11.5px] tracking-[0.1em] text-ink/35">想一想</span>
                {card.reflect.join("　")}
              </p>
            )}
          </>
        )}

        <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-2 text-[11.5px]">
          {depth !== "brief" && (
            <button type="button" onClick={() => setOpenEvidence((prev) => !prev)}
                    className="border-b border-dashed border-ink/25 pb-px text-ink/45
                               transition-colors hover:text-ink/70">
              {openEvidence ? "收起盘面依据" : `盘面依据（${card.anchors.length}）`}
            </button>
          )}
          <Feedback sessionId={sessionId} index={card.index} verdict={verdict}
                    onPick={setVerdict} />
        </div>

        {(openEvidence || depth === "expert") && evidence.length > 0 && (
          <>
            <ul className="mt-3 space-y-1 rounded-sm bg-[#fbf7ec]/60 px-4 py-3">
              {evidence.map((row, index) => (
                <li key={index} className="flex flex-wrap items-baseline gap-x-2 text-[12px]
                                           leading-[1.8] text-ink/60">
                  <span className="text-ink/40">{row.system}</span>
                  <span className="text-ink/75">{row.field}</span>
                  <span className="text-[#8f241c]/75">{row.value}</span>
                  {row.detail && <span className="text-ink/40">{row.detail}</span>}
                </li>
              ))}
            </ul>

            {/* 依据档位：这句属于"较真的人才需要"的元信息，所以跟依据一起折叠——
                不展开就不占常规阅读的版面（普通读者先看说中他没有）。
                文案取自 lib/evidence.ts，与报告页「核对依据」同一句：
                依据只到通行说法、我们没核过影印原文，两处说法必须一致，
                否则读者会以为其中一处更权威（docs/22 的分档只有三档）。 */}
            <p className="mt-1.5 text-[11.5px] leading-[1.8] text-ink/40">
              {EVIDENCE_TIER_NOTE}
            </p>
          </>
        )}
      </div>
    </li>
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
    return <span className="text-[11.5px] text-[#8f241c]/80">{thanks}</span>;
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
                  verdict === key ? "text-[#8f241c]" : "text-ink/45 hover:text-ink/80"
                }`}>
          {label}
        </button>
      ))}
      {asking && (
        <>
          <span className="text-[11.5px] text-ink/40">是哪部分不太像？</span>
          {reasons.map(([key, label, reply]) => (
            <button key={key} type="button"
                    onClick={async () => {
                      setAsking(false);
                      setThanks(reply);
                      await send("partial", label);
                    }}
                    className="border-b border-dashed border-ink/25 pb-px text-[11.5px]
                               text-ink/45 transition-colors hover:text-[#8f241c]">
              {label}
            </button>
          ))}
        </>
      )}
    </span>
  );
}
