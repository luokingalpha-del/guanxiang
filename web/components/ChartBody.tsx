"use client";

import AstroWheel from "@/components/AstroWheel";
import BaziPillars from "@/components/BaziPillars";
import TarotSpread from "@/components/TarotSpread";
import ZiweiGrid from "@/components/ZiweiGrid";
import ZodiacPanel from "@/components/ZodiacPanel";
import type {
  AstroView, BaziView, TarotView, ZiweiView, ZodiacView,
} from "@/lib/charttypes";

/**
 * 按 kind 把**已经拿到手的视图数据**画成盘。
 *
 * 存在的理由：盘面有两个来源——解读页由 `ChartPanel` 取盘，
 * 报告页是会话里早就存好的（`appendix.views`）。两边若各自写一遍
 * `kind === "ziwei" ? <ZiweiGrid/> : …`，加一张新盘就会漏掉一边。
 * 所以派发只在这里写一次，取数各自负责。
 *
 * 塔罗与星座也在这一层：它们没有"轮盘"，但有各自的呈现（牌阵 / 属性带）。
 * 以前它们落进"不是排盘类结果"的分支，结果报告页的「附 · 盘面」对塔罗与星座
 * 只剩一句话——而它们各自是一个入口（docs/33）。
 */
export default function ChartBody({ kind, view, compact, onEnableFlying }: {
  kind: string;
  view: unknown;
  compact?: boolean;
  /** 只有解读页能重新取盘（报告页的盘是会话快照，重算等于篡改） */
  onEnableFlying?: () => void;
}) {
  if (!view) {
    return <p className="py-4 text-[11px] text-ink/40">这张盘没有可画的视图数据。</p>;
  }
  if (kind === "ziwei") {
    return <ZiweiGrid view={view as ZiweiView} compact={compact} onEnableFlying={onEnableFlying} />;
  }
  if (kind === "astro") return <AstroWheel view={view as AstroView} />;
  if (kind === "bazi") return <BaziPillars view={view as BaziView} compact={compact} />;
  if (kind === "tarot") return <TarotSpread view={view as TarotView} />;
  if (kind === "zodiac") return <ZodiacPanel view={view as ZodiacView} />;
  return (
    <p className="py-4 text-[11px] text-ink/40">
      「{kind}」还没有专门的呈现方式。
    </p>
  );
}
