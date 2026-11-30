"use client";

import { useState } from "react";

import { SIGNS } from "@/components/Entries";
import { postZodiacSynastry, type ZodiacResult } from "@/lib/synastry";

/**
 * 星座合盘入口：两个人各选一个太阳星座。
 *
 * 为什么只要星座、不要生日：星座模式本身就是「无时辰」路径，只需要太阳落座。
 * 让用户再填生日，等于暗示这里会算得更多——它不会。填了日期也只是换来同一个星座名。
 *
 * 为什么仍然分成两份：合盘要区分"谁对谁"，星座距离是有方向的（甲→乙 3 格 ≠ 乙→甲 3 格
 * 只在对分时相等）。所以顺序有意义，标签也可以改。
 */
export default function ZodiacSynastryEntry({ onDone }: {
  onDone: (result: ZodiacResult) => void;
}) {
  const [a, setA] = useState<string | null>(null);
  const [b, setB] = useState<string | null>(null);
  const [labelA, setLabelA] = useState("甲方");
  const [labelB, setLabelB] = useState("乙方");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const ready = Boolean(a && b && !busy);

  const run = async () => {
    if (!a || !b) return;
    setBusy(true);
    setError(null);
    try {
      const result = await postZodiacSynastry(
        a, b, [labelA.trim() || "甲方", labelB.trim() || "乙方"]);
      onDone(result);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-9">
      <div className="grid gap-x-10 gap-y-9 lg:grid-cols-2">
        {([
          ["a", "甲方", labelA, setLabelA, a, setA] as const,
          ["b", "乙方", labelB, setLabelB, b, setB] as const,
        ]).map(([key, hint, label, setLabel, value, setValue]) => (
          <section key={key} className="border-t rule pt-6">
            <div className="mb-4 flex items-baseline gap-3">
              <input
                value={label}
                onChange={(e) => setLabel(e.target.value.slice(0, 8))}
                aria-label={`${hint}的称呼`}
                className="w-24 border-b border-transparent bg-transparent text-[13px] tracking-[0.2em] text-ink/70 outline-none transition-colors hover:border-ink/20 focus:border-[#8f241c]/50"
              />
              <span className="text-[11px] tracking-[0.2em] text-ink/30">{hint}的太阳星座</span>
            </div>
            <div className="grid grid-cols-4 gap-2">
              {SIGNS.map((item) => {
                const on = value === item.name;
                return (
                  <button key={item.name} type="button" onClick={() => setValue(item.name)}
                          className={`border px-2 py-2.5 text-center transition-colors ${
                            on
                              ? "border-[#8f241c] bg-[#8f241c]/[0.06] text-[#8f241c]"
                              : "border-[#8a7442]/30 text-ink/60 hover:border-[#8a7442]/70 hover:text-ink/85"
                          }`}>
                    <span aria-hidden className="block text-[15px]">{item.glyph}</span>
                    <span className="mt-1 block text-[12px] tracking-[0.08em]">{item.name}</span>
                    <span className="mt-0.5 block text-[9.5px] opacity-55">
                      {item.element}·{item.modality}
                    </span>
                  </button>
                );
              })}
            </div>
          </section>
        ))}
      </div>

      {error && (
        <p className="border-l-2 border-[#8f241c] pl-4 text-[12.5px] leading-relaxed text-[#8f241c]">
          {error}
        </p>
      )}

      <div>
        <button type="button" disabled={!ready} onClick={run}
                className={`w-full py-3.5 text-[13px] tracking-[0.42em] text-[#f1e9d8] transition-all ${
                  ready
                    ? "bg-[#8f241c] hover:bg-[#7c1d16]"
                    : "cursor-not-allowed bg-[#17150f]/10 text-[#17150f]/30"
                }`}>
          {busy ? "计 算 中" : "观 其 相 对"}
        </button>
        <p className="mt-3 text-[11px] leading-[1.9] tracking-[0.05em] text-ink/55">
          这里只比两个人的<span className="text-ink/80">太阳星座</span>：星座距离、四元素、
          三形态、阴阳。<span className="text-ink/80">不算</span>月亮、上升、宫位与相位度数——
          那些要出生时刻与出生地，属于「生辰起盘 → 合盘」那一层。
        </p>
        <p className="mt-1.5 text-[11px] leading-[1.9] tracking-[0.05em] text-ink/40">
          不给匹配度：两个各占十二分之一的位置，压成一个分数只会盖掉四项各自可核对的事实。
        </p>
      </div>
    </div>
  );
}