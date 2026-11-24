"use client";

import type { AstroView } from "@/lib/charttypes";

/**
 * 本命盘轮盘（SVG，自绘）。
 *
 * 约定：白羊 0° 在正左，度数逆时针增长（占星轮盘的标准朝向）。
 * 角度→坐标只在 `point()` 里算一次，别散落到各处。
 */
const CX = 200;
const CY = 200;
const R_OUT = 188;
const R_SIGN = 156;
const R_CUSP_IN = 54;
const R_PLANET = 118;
const R_ASPECT = 84;

const SIGNS = ["白羊", "金牛", "双子", "巨蟹", "狮子", "处女",
               "天秤", "天蝎", "射手", "摩羯", "水瓶", "双鱼"];

const ASPECT_COLOR: Record<string, string> = {
  合: "#1b1a17",
  三分: "#4a6b5c",
  六分: "#2f5d8c",
  四分: "#b03a2e",
  对分: "#8c5b36",
};

function point(lon: number, radius: number) {
  const rad = (lon * Math.PI) / 180;
  return { x: CX - radius * Math.cos(rad), y: CY - radius * Math.sin(rad) };
}

export default function AstroWheel({ view }: { view: AstroView }) {
  const { planets, cusps, aspects, angles } = view;

  // 邻近行星不叠字：同 6° 内依次内缩
  const placed = [...planets]
    .sort((a, b) => a.lon - b.lon)
    .map((planet, index, all) => {
      const prev = all[index - 1];
      const crowded = prev ? Math.abs(planet.lon - prev.lon) < 6 : false;
      return { ...planet, radius: crowded ? R_PLANET - 20 : R_PLANET };
    });

  return (
    <div className="flex flex-col items-center gap-2">
      <svg viewBox="0 0 400 400" className="w-full max-w-[420px]" role="img"
           aria-label="西方本命盘轮盘">
        <circle cx={CX} cy={CY} r={R_OUT} fill="#fdfcf9" stroke="#1b1a17" strokeOpacity={0.25} />
        <circle cx={CX} cy={CY} r={R_SIGN} fill="none" stroke="#1b1a17" strokeOpacity={0.15} />

        {/* 十二星座分区 */}
        {SIGNS.map((sign, i) => {
          const start = point(i * 30, R_OUT);
          const end = point(i * 30, R_SIGN);
          const label = point(i * 30 + 15, (R_OUT + R_SIGN) / 2);
          return (
            <g key={sign}>
              <line x1={start.x} y1={start.y} x2={end.x} y2={end.y}
                    stroke="#1b1a17" strokeOpacity={0.18} />
              <text x={label.x} y={label.y} textAnchor="middle" dominantBaseline="middle"
                    fontSize={9} fill="#1b1a17" fillOpacity={0.55}>
                {sign}
              </text>
            </g>
          );
        })}

        {/* 宫头线：1 宫头 = 上升 */}
        {cusps.map((cusp) => {
          const outer = point(cusp.lon, R_SIGN);
          const inner = point(cusp.lon, R_CUSP_IN);
          const label = point(cusp.lon + 3, R_SIGN - 8);
          return (
            <g key={cusp.house}>
              <line x1={outer.x} y1={outer.y} x2={inner.x} y2={inner.y}
                    stroke="#1b1a17"
                    strokeOpacity={cusp.house % 3 === 1 ? 0.5 : 0.18}
                    strokeWidth={cusp.house % 3 === 1 ? 1.2 : 0.6} />
              <text x={label.x} y={label.y} fontSize={7.5} fill="#8c5b36">
                {cusp.house}
              </text>
            </g>
          );
        })}

        {/* 相位线（画在内圈，避免遮住行星） */}
        {aspects.map((aspect, i) => {
          const a = planets.find((p) => p.name === aspect.a);
          const b = planets.find((p) => p.name === aspect.b);
          if (!a || !b) return null;
          const p1 = point(a.lon, R_ASPECT);
          const p2 = point(b.lon, R_ASPECT);
          return (
            <line key={`${aspect.a}-${aspect.b}-${i}`}
                  x1={p1.x} y1={p1.y} x2={p2.x} y2={p2.y}
                  stroke={ASPECT_COLOR[aspect.type] ?? "#1b1a17"}
                  strokeOpacity={0.45} strokeWidth={1} />
          );
        })}

        {/* 行星 */}
        {placed.map((planet) => {
          const pos = point(planet.lon, planet.radius);
          return (
            <g key={planet.name}>
              <circle cx={pos.x} cy={pos.y} r={2.6} fill="#1b1a17" />
              <text x={pos.x} y={pos.y - 5} textAnchor="middle" fontSize={8} fill="#1b1a17">
                {planet.name.replace("星", "")}
                {planet.retrograde ? "℞" : ""}
              </text>
              <text x={pos.x} y={pos.y + 11} textAnchor="middle" fontSize={6.5}
                    fill="#1b1a17" fillOpacity={0.45}>
                {planet.sign}
                {planet.deg.toFixed(0)}°
              </text>
            </g>
          );
        })}

        {/* 四轴 */}
        {(["上升", "天顶"] as const).map((name) => {
          const angle = angles[name];
          if (!angle) return null;
          const pos = point(angle.lon, R_OUT + 8);
          return (
            <text key={name} x={pos.x} y={pos.y} textAnchor="middle"
                  dominantBaseline="middle" fontSize={8} fontWeight={600} fill="#8c5b36">
              {name === "上升" ? "ASC" : "MC"}
            </text>
          );
        })}
      </svg>

      <p className="text-center text-[11px] text-ink/45">
        相位线：
        {Object.entries(ASPECT_COLOR).map(([name, color]) => (
          <span key={name} className="mx-1 inline-flex items-center gap-1">
            <span className="inline-block h-px w-3" style={{ background: color }} />
            {name}
          </span>
        ))}
      </p>
    </div>
  );
}
