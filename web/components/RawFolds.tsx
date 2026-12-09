"use client";

import { useState } from "react";

import { API_BASE } from "@/lib/api";
import type { ReadingChart, SubjectCard } from "@/lib/reading";

/**
 * 「术语解释」与「原始数据」——两层折叠，默认全部收起。
 *
 * 为什么必须收：这是给"想核对"的人用的，不是给第一次来的人看的。
 * 摊在正文里会把卡片淹没（前几轮的教训就是这么来的）。
 *
 * 原始数据是**引擎的原始输出**（点开才请求 `/api/chart`），不是模型复述：
 * 用户要核的是"盘是不是这么排的"，看模型的转述没有意义。
 */
export default function RawFolds({ charts, subject, slots }: {
  charts: ReadingChart[]; subject: SubjectCard | null;
  /** 原始数据的入参：直接用这次解读的 slots，不从确认卡里拼——
   *  拼出来的那份缺 gender 之类字段，接口会 422 */
  slots: Record<string, unknown> | null;
}) {
  const [terms, setTerms] = useState(false);
  const [raw, setRaw] = useState(false);
  const [payload, setPayload] = useState<string>("");
  const [error, setError] = useState<string>("");

  const knowledge = charts.flatMap((chart) =>
    ((chart.payload?.knowledge ?? []) as { id?: unknown; claim?: unknown; topic?: unknown }[])
      .map((entry) => ({ id: String(entry.id ?? ""), claim: String(entry.claim ?? ""),
                         kind: chart.kind })));
  const seen = new Set<string>();
  const glossary = knowledge.filter((entry) =>
    entry.id && !seen.has(entry.id) && (seen.add(entry.id), true));

  const loadRaw = async () => {
    const next = !raw;
    setRaw(next);
    if (!next || payload || !slots?.birth_date) return;
    try {
      const response = await fetch(`${API_BASE}/api/chart`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ slots }),
      });
      if (!response.ok) {
        setError(`取原始数据失败（HTTP ${response.status}）`);
        return;
      }
      const body = await response.json();
      setPayload(JSON.stringify(body, null, 2));
    } catch {
      setError("取原始数据失败（网络或服务未启动）");
    }
  };

  return (
    <section className="mt-12 border-t rule pt-5">
      <div className="flex flex-wrap gap-x-6 gap-y-2 text-note">
        {glossary.length > 0 && (
          <button type="button" onClick={() => setTerms((prev) => !prev)}
                  className="border-b border-dashed border-ink/25 pb-px text-muted
                             transition-colors hover:text-ink/70">
            {terms ? "收起术语" : `术语与出处（${glossary.length}）`}
          </button>
        )}
        {Boolean(slots?.birth_date) && (
          <button type="button" onClick={loadRaw}
                  className="border-b border-dashed border-ink/25 pb-px text-muted
                             transition-colors hover:text-ink/70">
            {raw ? "收起原始数据" : "原始数据（引擎输出）"}
          </button>
        )}
      </div>

      {terms && glossary.length > 0 && (
        <ul data-reading-glossary className="mt-4 space-y-2">
          {glossary.map((entry) => (
            <li key={entry.id} className="flex flex-wrap gap-x-2
                                                            text-note leading-[1.85]">
              <span className="text-muted">{entry.kind}</span>
              <span className="text-ink/70">{entry.claim}</span>
              <span className="text-muted">{entry.id}</span>
            </li>
          ))}
        </ul>
      )}

      {raw && (
        <div className="mt-4">
          {error ? (
            <p className="text-note text-seal">{error}</p>
          ) : payload ? (
            <pre data-reading-raw className="max-h-80 overflow-auto rounded-sm bg-ink/[0.05] p-4
                            text-note leading-[1.7] text-muted">{payload}</pre>
          ) : (
            <p className="text-note text-muted">正在取…</p>
          )}
        </div>
      )}
    </section>
  );
}

