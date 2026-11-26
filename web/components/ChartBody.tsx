"use client";

import AstroWheel from "@/components/AstroWheel";
import BaziPillars from "@/components/BaziPillars";
import ZiweiGrid from "@/components/ZiweiGrid";
import type { AstroView, BaziView, ZiweiView } from "@/lib/charttypes";

/**
 * 按 kind 把**已经拿到手的视图数据**画成盘。
 *
 * 存在的理由：盘面有两个来源——解读页是点开时去取（`ChartPanel`），
 * 报告页是会话里早就存好的（`appendix.views`）。两边若各自写一遍
 * `kind === "ziwei" ? <ZiweiGrid/> : …`，加一张新盘就会漏掉一边。
 * 所以派发只在这里写一次，取数各自负责。
 *
 * 注意：塔罗与星座没有"盘"，它们的数据在事件负载里直接渲染，不走这里。
 */
export default function ChartBody({ kind, view }: { kind: string; view: unknown }) {
  if (!view) {
    return <p className="py-4 text-[11px] text-ink/40">这张盘没有可画的视图数据。</p>;
  }
  if (kind === "ziwei") return <ZiweiGrid view={view as ZiweiView} />;
  if (kind === "astro") return <AstroWheel view={view as AstroView} />;
  if (kind === "bazi") return <BaziPillars view={view as BaziView} />;
  return (
    <p className="py-4 text-[11px] text-ink/40">
      「{kind}」不是排盘类结果，没有盘面可画。
    </p>
  );
}
