"use client";

import { useEffect, useRef } from "react";
import { Seal } from "@/components/PageFrame";

const ZODIAC = Array.from("♈♉♊♋♌♍♎♏♐♑♒♓");
const DIRECTIONS = Array.from("子癸丑艮寅甲卯乙辰巽巳丙午丁未坤申庚酉辛戌乾亥壬");
const BRANCHES = Array.from("子丑寅卯辰巳午未申酉戌亥");
const CENTER = 220;

function RingMarks({ labels, radius, tickRadius, tickLength, glyph = false }: {
  labels: readonly string[];
  radius: number;
  tickRadius: number;
  tickLength: number;
  glyph?: boolean;
}) {
  const textY = CENTER - radius;
  return labels.map((label, index) => {
    const angle = index * 360 / labels.length;
    return (
      <g key={label} transform={`rotate(${angle} ${CENTER} ${CENTER})`}>
        <path d={`M${CENTER} ${CENTER - tickRadius}v${tickLength}`} />
        <text
          className={glyph ? "glyph" : undefined}
          x={CENTER}
          y={textY}
          transform={`rotate(${-angle} ${CENTER} ${textY})`}
        >
          {glyph ? `${label}\uFE0E` : label}
        </text>
      </g>
    );
  });
}

export default function AtlasCompass() {
  const wrapRef = useRef<HTMLDivElement>(null);
  const axisRef = useRef<SVGGElement>(null);

  useEffect(() => {
    const wrap = wrapRef.current;
    const axis = axisRef.current;
    if (!wrap || !axis) return;

    const fineMq = window.matchMedia("(pointer: fine)");
    const hoverMq = window.matchMedia("(hover: hover)");
    const reduceMq = window.matchMedia("(prefers-reduced-motion: reduce)");
    let frame = 0;
    let pendingX = 0;
    let pendingY = 0;

    // 所有条件都在事件/帧里重读：不靠挂载那一刻的窗口宽度或媒体状态。
    const canTilt = () => window.innerWidth >= 1024
      && fineMq.matches && hoverMq.matches && !reduceMq.matches && !document.hidden;
    const reset = (instant = false) => {
      if (frame) { cancelAnimationFrame(frame); frame = 0; }
      axis.classList.remove("is-live");
      if (instant) axis.style.transition = "none";
      axis.style.transform = "";
      if (instant) {
        // 先 flush 掉归零，再恢复 120ms，失去启用条件时不拖尾。
        void axis.getBoundingClientRect();
        axis.style.transition = "";
      }
    };
    const apply = () => {
      frame = 0;
      if (!canTilt()) { reset(true); return; }
      const rect = wrap.getBoundingClientRect();
      if (!rect.width || !rect.height) { reset(true); return; }
      // CSS px 在 500px 宽的 440 viewBox 里会被放大；按屏幕坐标限幅，
      // 再换回用户坐标，避免 4px 在屏幕上变成 4.0016。
      const userScale = 440 / rect.width;
      const screenScale = rect.width / 440;
      let tx = ((pendingX - rect.left) / rect.width - 0.5) * 8;
      let ty = ((pendingY - rect.top) / rect.height - 0.5) * 8;
      const screenLen = Math.hypot(tx * screenScale, ty * screenScale);
      if (screenLen > 3.98) {
        const k = 3.98 / screenLen;
        tx *= k;
        ty *= k;
      }
      const rot = Math.max(-0.8, Math.min(0.8, (tx / 8) * 1.6));
      axis.classList.add("is-live");
      axis.style.transform = "translate3d(" + (tx * userScale).toFixed(3) + "px," +
        (ty * userScale).toFixed(3) + "px,0) rotate(" + rot.toFixed(3) + "deg)";
    };
    const onMove = (event: PointerEvent) => {
      if (event.pointerType === "touch" || !canTilt()) { reset(true); return; }
      pendingX = event.clientX;
      pendingY = event.clientY;
      if (!frame) frame = requestAnimationFrame(apply);
    };
    const onLeave = () => reset();
    const onResize = () => { if (!canTilt()) reset(true); };
    const onVisibility = () => { if (document.hidden) reset(true); };
    const media = [fineMq, hoverMq, reduceMq];
    const onMedia = () => { if (!canTilt()) reset(true); };

    wrap.addEventListener("pointermove", onMove, { passive: true });
    wrap.addEventListener("pointerleave", onLeave);
    wrap.addEventListener("pointercancel", onLeave);
    window.addEventListener("resize", onResize);
    document.addEventListener("visibilitychange", onVisibility);
    media.forEach((mq) => mq.addEventListener("change", onMedia));
    return () => {
      wrap.removeEventListener("pointermove", onMove);
      wrap.removeEventListener("pointerleave", onLeave);
      wrap.removeEventListener("pointercancel", onLeave);
      window.removeEventListener("resize", onResize);
      document.removeEventListener("visibilitychange", onVisibility);
      media.forEach((mq) => mq.removeEventListener("change", onMedia));
      if (frame) cancelAnimationFrame(frame);
      axis.style.transform = "";
    };
  }, []);

  return (
    <div ref={wrapRef} className="atlas-compass-wrap">
      <svg className="atlas-compass" viewBox="0 0 440 440" role="img" aria-label="观象罗盘，黄道、二十四向、十二支三层刻度示意">
        <circle className="atlas-compass__rim" cx="220" cy="220" r="206" />
        <g className="atlas-compass__zodiac">
          <circle cx="220" cy="220" r="200" pathLength="360" strokeDasharray=".66 4.34" />
          <circle cx="220" cy="220" r="164" />
          <RingMarks labels={ZODIAC} radius={181} tickRadius={204} tickLength={11} glyph />
        </g>

        <g className="atlas-compass__directions">
          <circle cx="220" cy="220" r="158" />
          <circle cx="220" cy="220" r="116" />
          <RingMarks labels={DIRECTIONS} radius={135} tickRadius={157} tickLength={10} />
        </g>

        <g className="atlas-compass__branches">
          <circle cx="220" cy="220" r="111" />
          <circle cx="220" cy="220" r="75" />
          <RingMarks labels={BRANCHES} radius={91} tickRadius={110} tickLength={8} />
        </g>

        <g ref={axisRef} className="atlas-compass__axis">
          <path d="M220 145v150m-75-75h150m-128-53 106 106m0-106L167 273" />
          <circle cx="220" cy="220" r="58" strokeDasharray="1 5" />
          <path d="m220 173 47 47-47 47-47-47Z" />
        </g>
      </svg>
      <Seal decorative>象</Seal>
    </div>
  );
}
