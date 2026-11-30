"use client";

import type { SubjectCard as Subject } from "@/lib/reading";

/**
 * 出生信息确认卡：**先核对"我按什么算的"**，再读结论。
 *
 * 这一层是信任地基，也是最容易被跳过的一层——所以它做得很短：一行地点与坐标、
 * 一行时刻与精度、一行宫制与黄道。真要说清的是**精度**：
 * 出生时间只到小时（L0 但分钟未知）或时辰未知（L3）时，上升与宫位都不该被当成事实。
 */
export default function SubjectCard({ data }: { data: Subject }) {
  if (!data || !data.date) return null;

  const tz = data.tz_offset_minutes;
  const tzText = typeof tz === "number"
    ? `UTC${tz >= 0 ? "+" : "−"}${String(Math.floor(Math.abs(tz) / 60)).padStart(2, "0")}:` +
      `${String(Math.abs(tz) % 60).padStart(2, "0")}`
    : null;
  const time = data.hour === null || data.hour === undefined
    ? "时辰未知"
    : `${String(data.hour).padStart(2, "0")}:${String(data.minute ?? 0).padStart(2, "0")}`;
  const precision = data.precision_label ?? data.precision ?? "";
  const lowPrecision = (data.precision ?? "L0") !== "L0";

  return (
    <section className="rise mt-10 rounded-sm border border-ink/12 bg-white/40 px-5 py-4">
      <div className="flex flex-wrap items-baseline gap-x-6 gap-y-2 text-[12.5px] text-ink/65">
        <span className="text-[11.5px] tracking-[0.14em] text-ink/40">按这个算</span>
        <span>
          {data.calendar === "lunar" ? "农历 " : ""}
          {data.date}
          <span className="mx-1.5 text-ink/25">·</span>
          {time}
        </span>
        <span className={lowPrecision ? "text-[#8f241c]/85" : ""}>{precision}</span>
        {data.birthplace && (
          <span>
            {data.birthplace}
            {typeof data.latitude === "number" && typeof data.longitude === "number" && (
              <span className="ml-1 text-ink/35">
                {data.latitude.toFixed(2)}, {data.longitude.toFixed(2)}
              </span>
            )}
          </span>
        )}
        {tzText && <span className="text-ink/40">{tzText}</span>}
        {data.house_system && <span className="text-ink/40">{data.house_system} 宫制</span>}
      </div>

      {lowPrecision && (
        <p className="mt-2 text-[12px] leading-[1.8] text-[#8f241c]/80">
          出生时间精度不足：上升、天顶与宫位落点会漂移，涉及宫位的结论只按倾向读。
        </p>
      )}
    </section>
  );
}
