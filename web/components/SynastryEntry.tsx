"use client";

import { useState } from "react";
import {
  BirthFields, EntryPlates, EntrySubmit, birthEmpty, birthMissing, birthReady, birthSlots,
  entryInput, useEntryDraft, type EntryDrafts,
} from "@/components/Entries";
import LiveBazi from "@/components/LiveBazi";
import { postSynastry, type Slots, type SynastryResult } from "@/lib/synastry";

export default function SynastryEntry({ drafts, onDone }: {
  drafts: EntryDrafts; onDone: (result: SynastryResult) => void;
}) {
  const [people, setPeople] = useEntryDraft(drafts, "birthPair", () => [
    { label: "甲方", value: birthEmpty() }, { label: "乙方", value: birthEmpty() },
  ]);
  const [previewIndex, setPreviewIndex] = useState<0 | 1>(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const ready = people.every((person) => birthReady(person.value)) && !busy;
  const selected = people[previewIndex];
  const missing = birthMissing(selected.value);

  const run = async () => {
    setBusy(true);
    setError("");
    const [a, b] = people;
    try {
      onDone(await postSynastry(
        birthSlots(a.value) as Slots, birthSlots(b.value) as Slots,
        [a.label.trim() || "甲方", b.label.trim() || "乙方"],
      ));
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
              <label className="block text-label"> {hint}称呼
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
              <BirthFields idSuffix={`pair-${index}`} value={person.value} onChange={(value) => {
                setPeople((previous) => {
                  const next = [...previous] as typeof previous;
                  next[index] = { ...previous[index], value };
                  return next;
                });
                setPreviewIndex(index === 0 ? 0 : 1);
              }} />
            </section>
          );
        })}
        {error && <p role="alert" className="text-note text-seal">{error}</p>}
        <EntrySubmit disabled={!ready} onClick={run}
                     note="生辰仅本次计算，不进历史；请先征得对方同意。"
                     boundary="合盘展示双方盘面的关系，不调模型、不评匹配度。">
          {busy ? "计算中" : "合盘"}
        </EntrySubmit>
      </>
    } preview={
      <>
        <div role="group" aria-label="预览哪一方" className="flex gap-2">
          {([0, 1] as const).map((index) => (
            <button type="button" key={index} aria-pressed={index === previewIndex}
                    className={`border-fine px-3 py-1 text-label ${index === previewIndex
                      ? "border-seal bg-surface-inset text-seal" : "border-edge text-muted"}`}
                    onClick={() => setPreviewIndex(index)}>{people[index].label || (index === 0 ? "甲方" : "乙方")}</button>
          ))}
        </div>
        <LiveBazi slots={missing.length ? null : birthSlots(selected.value)} missing={missing} />
      </>
    } caption="样张单独显示所选一方的四柱与十二宫。" />
  );
}
