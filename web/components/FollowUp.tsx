"use client";

import { useState } from "react";

import AnchoredText from "@/components/AnchoredText";
import { askFollowup } from "@/lib/api";
import type { ReadingChart } from "@/lib/reading";

/**
 * 继续问：一键追问。
 *
 * 产品形态是"选择 + 推荐"，所以这里**不做聊天框**：
 * 一排现成的问题（点一下就等于把话说完），加一个可选的单行输入。
 * 想自己问的人能问，不想打字的人也不用面对一个空输入框发呆。
 *
 * 三个约束：
 * 1. 问题必须是**这盘答得了**的。所以预设问题只问盘面上有的东西
 *    （流年、事业、关系、钱、身体），不问"我该不该辞职"这种要外部信息的。
 * 2. 一次一问。追问的回答固定 2–4 句（`prompts/followup.md`），
 *    所以界面按"问答对"排列，不做成一整条长对话。
 * 3. 回答里如果锚点对不上，标出来但不改写——用户要的是"你刚才说的那句"，
 *    悄悄换掉不是纠正，是篡改。
 */

const BASE_QUESTIONS = [
  "事业上该往哪个方向使劲？",
  "感情里我反复遇到的模式是什么？",
  "钱最容易从哪儿漏？",
  "身体上要提前防什么？",
];

type Entry = { question: string; answer: string; anchors: string[] };

export default function FollowUp({
  sessionId,
  charts,
}: {
  sessionId: string | null;
  charts: ReadingChart[];
}) {
  const [entries, setEntries] = useState<Entry[]>([]);
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");

  if (!sessionId) return null;

  // 「这一年」用盘上的流年，而不是前端拼一个年份：盘说哪年就哪年。
  const liunian = charts
    .flatMap((chart) => chart.payload?.facts ?? [])
    .find((fact) => fact.k === "流年")?.v;
  const questions = [
    ...(liunian ? [`${liunian.split(" ·")[0]} 这一年，哪几个月最要紧？`] : []),
    ...BASE_QUESTIONS,
  ];

  const ask = async (question: string) => {
    const q = question.trim();
    if (!q || pending) return;
    setPending(true);
    setError("");
    try {
      const result = await askFollowup(sessionId, q);
      setEntries((prev) => [...prev, { question: q, answer: result.answer,
                                       anchors: result.anchor_errors ?? [] }]);
      setDraft("");
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "这次没答上来");
    } finally {
      setPending(false);
    }
  };

  const asked = new Set(entries.map((entry) => entry.question));

  return (
    <section className="rise mt-14 border-t rule pt-7">
      <div className="mb-4 flex flex-wrap items-baseline justify-between gap-3">
        <p className="label" data-followup>追问</p>
        {pending && <span className="text-note text-muted">正在回答…</span>}
      </div>

      <div className="flex flex-wrap gap-2">
        {questions.map((question) => (
          <button key={question} type="button" disabled={pending}
                  onClick={() => ask(question)}
                  className={`rounded-full border px-3.5 py-1.5 text-note transition-colors
                              disabled:cursor-not-allowed ${
                    asked.has(question)
                      ? "border-ink/10 text-muted"
                      : "border-ink/20 text-ink/70 hover:border-[#8f241c]/60 hover:text-seal"
                  }`}>
            {question}
          </button>
        ))}
      </div>

      <form onSubmit={(event) => { event.preventDefault(); void ask(draft); }}
            className="mt-4 flex items-baseline gap-3 border-b rule pb-2">
        <input value={draft} onChange={(event) => setDraft(event.target.value)}
               maxLength={120} placeholder="或者自己问一句（只问这盘能答的）"
               className="w-full bg-transparent text-label outline-none
                          placeholder:text-muted" />
        <button type="submit" disabled={pending || draft.trim().length < 2}
                className="shrink-0 text-note tracking-[0.16em] text-seal
                           transition-colors hover:text-seal
                           disabled:cursor-not-allowed disabled:text-muted">
          问
        </button>
      </form>

      {error && <p className="mt-4 text-note leading-relaxed text-seal">{error}</p>}

      {entries.length > 0 && (
        <ol className="mt-7 space-y-7">
          {entries.map((entry, index) => (
            <li key={index} className="grid grid-cols-[auto_1fr] gap-x-4">
              <span className="num pt-0.5 text-note">{String(index + 1).padStart(2, "0")}</span>
              <div>
                <p className="text-note leading-relaxed text-muted">{entry.question}</p>
                <p className="p3-prose mt-2 whitespace-pre-wrap border-l-2 border-seal/35 pl-4">
                  <AnchoredText text={entry.answer} />
                </p>
                {entry.anchors.length > 0 && (
                  <p title={entry.anchors.join("\n")}
                     className="mt-2 cursor-help pl-4 text-note text-muted">
                    · 有 {entry.anchors.length} 处引用的盘面字段对不上（悬停查看）
                  </p>
                )}
              </div>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
