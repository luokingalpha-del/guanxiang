"use client";

import { useState } from "react";

import { BirthFields, birthEmpty, birthReady, birthSlots, type BirthFieldsValue } from "@/components/Entries";
import { postSynastry, type Slots, type SynastryResult } from "@/lib/synastry";

/**
 * 合盘入口：两张生辰。
 *
 * 设计上的两个刻意选择：
 * - **并排两份、同样的字段顺序**：让人一眼看出"填的是同一件事，只是换个人"；
 * - **提交前就把"不给你打分"写在按钮下面**：这个页面最容易被误读成婚配打分器，
 *   等结果出来再解释就晚了（用户已经带着"我要一个分数"的预期在读了）。
 */
export default function SynastryEntry({ onDone }: { onDone: (result: SynastryResult) => void }) {
  const [a, setA] = useState<BirthFieldsValue>(birthEmpty);
  const [b, setB] = useState<BirthFieldsValue>(birthEmpty);
  const [labelA, setLabelA] = useState("甲方");
  const [labelB, setLabelB] = useState("乙方");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const ready = birthReady(a) && birthReady(b) && !busy;

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      const result = await postSynastry(
        birthSlots(a) as Slots, birthSlots(b) as Slots,
        [labelA.trim() || "甲方", labelB.trim() || "乙方"],
      );
      onDone(result);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-9">
      <div className="grid gap-x-10 gap-y-10 lg:grid-cols-2">
        {([
          ["a", "甲方", labelA, setLabelA, a, setA] as const,
          ["b", "乙方", labelB, setLabelB, b, setB] as const,
        ]).map(([key, hint, label, setLabel, value, setValue]) => (
          <section key={key} className="border-t rule pt-6">
            <div className="mb-5 flex items-baseline gap-3">
              <input
                value={label}
                onChange={(e) => setLabel(e.target.value.slice(0, 8))}
                aria-label={`${hint}的称呼`}
                className="w-24 border-b border-transparent bg-transparent text-[13px] tracking-[0.2em] text-ink/70 outline-none transition-colors hover:border-ink/20 focus:border-[#8f241c]/50"
              />
              <span className="text-[11px] tracking-[0.2em] text-ink/30">{hint}</span>
            </div>
            <BirthFields value={value} onChange={setValue} idSuffix={`synastry-${key}`} />
          </section>
        ))}
      </div>

      {error && (
        <p className="border-l-2 border-[#8f241c] pl-4 text-[12.5px] leading-relaxed text-[#8f241c]">
          {error}
        </p>
      )}

      <div>
        <button
          type="button"
          disabled={!ready}
          onClick={run}
          className={`w-full py-3.5 text-[13px] tracking-[0.42em] text-[#f1e9d8] transition-all ${
            ready ? "bg-[#8f241c] hover:bg-[#7c1d16]" : "cursor-not-allowed bg-[#17150f]/10 text-[#17150f]/30"
          }`}
        >
          {busy ? "计 算 中" : "合 盘"}
        </button>
        <p className="mt-3 text-[11px] leading-[1.9] tracking-[0.05em] text-ink/55">
          合盘这一步<span className="text-ink/80">不调模型</span>：两个人的盘交叉算出哪些关系成立，逐条可核对。
          不给匹配度、不写合婚断语——那个分数没有外部真值，见 docs/35。
        </p>
        <p className="mt-1.5 text-[11px] leading-[1.9] tracking-[0.05em] text-ink/40">
          两个人的生辰只用于这一次计算，不进历史记录；对方的生辰请先取得对方同意。
        </p>
      </div>
    </div>
  );
}