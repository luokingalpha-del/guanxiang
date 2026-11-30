"use client";

import type { PlaceNote } from "@/lib/charttypes";

/**
 * 「这张盘是按哪个地方算的」。
 *
 * 为什么非显示不可：出生地出错时**盘照样算得出来**，只是算的是另一个地方。
 * 例如「开平」——河北唐山开平区还是广东江门开平市？差 17 个经度，时柱差一小时。
 * 「高雄」在缺坐标的旧数据里拿到的是台北的坐标，差 350 公里。
 * 用户看不见出生地，就永远发现不了这类错误，只会觉得"这盘怎么不像我"。
 *
 * 三种状态都要说清：
 *   解析成功 → 链路 + 经纬度 + 坐标来源
 *   按上级估算 → 「按市驻地估算」（差几十公里，必须讲）
 *   查不到 → 后果直说（八字缺真太阳时、星盘算不了）
 */
export default function PlaceNoteLine({ place }: { place?: PlaceNote | null }) {
  if (!place) return null;

  if (!place.resolved) {
    return (
      <p className="mt-2 max-w-[62ch] border-l-2 border-rouge/40 pl-2.5 text-[10.5px] leading-relaxed text-rouge/85">
        出生地「{place.typed || "（未填）"}」{place.reason}。
        {place.consequence ? ` ${place.consequence}。` : ""}
      </p>
    );
  }

  const coords = place.latitude != null && place.longitude != null
    ? `${place.latitude.toFixed(3)}, ${place.longitude.toFixed(3)}`
    : "";
  const sourceText: Record<string, string> = {
    curated: "人工校准",
    regions: "行政区划表",
    geonames: "GeoNames",
  };

  return (
    <p className="mt-2 flex flex-wrap items-baseline gap-x-2.5 gap-y-1 text-[10.5px] leading-relaxed text-ink/45">
      <span className="text-ink/65">{place.label}</span>
      {coords && <span className="num text-ink/38">{coords}</span>}
      {place.approximate && (
        <span className="text-[#8a6a2a]">按上级驻地估算</span>
      )}
      {place.source && (
        <span className="text-ink/28">坐标：{sourceText[place.source] ?? place.source}</span>
      )}
      {(place.ambiguous ?? 0) > 1 && (
        <span className="text-[#8f241c]/80">
          「{place.typed}」有 {place.ambiguous} 个同名地
          {place.alternatives && place.alternatives.length > 0
            ? `（还有 ${place.alternatives.join(" / ")}）`
            : ""}
          ，按上面这个算；不对就回到上面重选
        </span>
      )}
    </p>
  );
}