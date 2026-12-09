"use client";

import { useState } from "react";
import { EntryPlates, EntrySubmit, SignChoices, SignPreview, entryInput, useEntryDraft, type EntryDrafts } from "@/components/Entries";
import { postZodiacSynastry, type ZodiacResult } from "@/lib/synastry";

export default function ZodiacSynastryEntry({ drafts, onDone }: {
  drafts: EntryDrafts; onDone: (result: ZodiacResult) => void;
}) {
  const [people, setPeople] = useEntryDraft(drafts, "signPair", () => [
    { label: "甲方", value: null }, { label: "乙方", value: null },
  ]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [a, b] = people;
  const ready = Boolean(a.value && b.value && !busy);

  const run = async () => {
    if (!a.value || !b.value) return;
    setBusy(true);
    setError("");
    try {
      onDone(await postZodiacSynastry(a.value, b.value, [a.label.trim() || "甲方", b.label.trim() || "乙方"]));
    } catch (exception) {
      setError(exception instanceof Error ? exception.message : "合盘计算失败");
    } finally {
      setBusy(false);
    }
  };

  return (
    <EntryPlates fields={
      <>
        {people.map((person, index) => {
          const hint = index === 0 ? "甲方" : "乙方";
          return (
            <section key={hint} className="space-y-3 border-b border-divider pb-4">
              <label className="block text-label">{hint}称呼
                <input className={`${entryInput} mt-1`} value={person.label}
                       onChange={(event) => {
                         const label = event.target.value.slice(0, 8);
                         setPeople((previous) => {
                           const next = [...previous] as typeof previous;
                           next[index] = { ...previous[index], label };
                           return next;
                         });
                       }} />
              </label>
              <SignChoices label={`${hint}太阳星座`} active={person.value} onPick={(sign) => {
                setPeople((previous) => {
                  const next = [...previous] as typeof previous;
                  next[index] = { ...previous[index], value: sign };
                  return next;
                });
              }} />
            </section>
          );
        })}
        {error && <p role="alert" className="text-note text-seal">{error}</p>}
        <EntrySubmit disabled={!ready} onClick={run}
                     note="只比较太阳星座距离、四元素、三形态和阴阳。月亮、上升与宫位需生辰合盘。"
                     boundary="两人的太阳星座各保留自己的读数，不合并成匹配度。">
          {busy ? "计算中" : "观其相对"}
        </EntrySubmit>
      </>
    } preview={
      <div className="space-y-3">
        {people.map((person, index) => (
          <div key={index}>
            <p className="mb-1 text-note text-muted">{person.label || (index === 0 ? "甲方" : "乙方")}</p>
            <SignPreview sign={person.value} />
          </div>
        ))}
      </div>
    } caption="两幅示意星图随两人的选择各自更新。" />
  );
}
