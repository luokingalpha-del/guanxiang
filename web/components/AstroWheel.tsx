"use client";

import { getZodiacGlyph } from "@/components/ConstellationArt";
import type { AstroView } from "@/lib/charttypes";

const CENTER = 210;
const RIM = 188;
const TICKS_INNER = 177;
const ZODIAC_INNER = 146;
const ASPECT_RADIUS = 78;
const PLANET_RADIUS = 113;

const SIGNS = ["白羊", "金牛", "双子", "巨蟹", "狮子", "处女",
  "天秤", "天蝎", "射手", "摩羯", "水瓶", "双鱼"];

const PLANET_GLYPH: Record<string, string> = {
  太阳: "☉", 月亮: "☽", 水星: "☿", 金星: "♀", 火星: "♂",
  木星: "♃", 土星: "♄", 天王星: "♅", 海王星: "♆", 冥王星: "♇", 北交点: "☊", 南交点: "☋",
};

const AXES = [
  { name: "上升", label: "ASC", house: 1 },
  { name: "天底", label: "IC", house: 4 },
  { name: "下降", label: "DSC", house: 7 },
  { name: "天顶", label: "MC", house: 10 },
] as const;

const ASPECT_STYLE = {
  合: { label: "合", weight: 4, tone: "silver" },
  三分: { label: "拱", weight: 2, tone: "ice" },
  六分: { label: "六合", weight: 1, tone: "ice" },
  四分: { label: "刑", weight: 2, tone: "rose" },
  对分: { label: "冲", weight: 4, tone: "rose" },
} as const;

function aspectStyle(kind: string) {
  return ASPECT_STYLE[kind as keyof typeof ASPECT_STYLE] ?? { label: kind, weight: 1, tone: "silver" };
}

function point(longitude: number, radius: number) {
  const rad = longitude * Math.PI / 180;
  // Aries 0° is at the left. Increasing longitude proceeds counterclockwise.
  return { x: CENTER - radius * Math.cos(rad), y: CENTER + radius * Math.sin(rad) };
}

function RadialLine({ longitude, from, to, className }: {
  longitude: number; from: number; to: number; className: string;
}) {
  const outer = point(longitude, from);
  const inner = point(longitude, to);
  return <line x1={outer.x} y1={outer.y} x2={inner.x} y2={inner.y} className={className} />;
}

function planetMark(name: string) {
  return PLANET_GLYPH[name] ? `${PLANET_GLYPH[name]}\uFE0E` : name;
}

function degree(value: number) {
  return Number.isFinite(value) ? `${value.toFixed(2)}°` : "—";
}

export default function AstroWheel({ view }: { view: AstroView }) {
  const { planets, cusps, aspects, angles } = view;
  const positions = new Map(planets.map(({ name, lon }) => [name, lon]));
  const axes = AXES.map((axis) => ({ ...axis, position: angles?.[axis.name] }))
    .filter((axis) => axis.position && Number.isFinite(axis.position.lon));
  for (const axis of axes) positions.set(axis.name, axis.position.lon);

  const planetLabels = planets.map((planet) => ({
    planet, anchor: point(planet.lon, ZODIAC_INNER - 6), label: point(planet.lon, PLANET_RADIUS),
  }));
  const crowd = new Set(planetLabels.filter(({ planet, label }) =>
    planetLabels.some(({ planet: other, label: otherLabel }) =>
      other.name !== planet.name && Math.abs(label.x - otherLabel.x) < 32 && Math.abs(label.y - otherLabel.y) < 35),
  ).map(({ planet }) => planet.name));

  return (
    <section className="p4-astro" data-astro-wheel>
      <svg viewBox="0 0 420 420" className="p4-astro-svg" role="img" aria-label="西方出生本命盘轮盘">
        <circle cx={CENTER} cy={CENTER} r={RIM} className="p4-astro-disc" />
        <circle cx={CENTER} cy={CENTER} r={TICKS_INNER} className="p4-astro-ring" />
        <circle cx={CENTER} cy={CENTER} r={ZODIAC_INNER} className="p4-astro-ring" />
        <circle cx={CENTER} cy={CENTER} r={ASPECT_RADIUS} className="p4-astro-aspect-ring" />

        <g data-astro-ticks aria-hidden="true">
          {Array.from({ length: 360 }, (_, index) => (
            <RadialLine key={index} longitude={index} from={RIM}
                        to={index % 5 === 0 ? TICKS_INNER : RIM - 5}
                        className={index % 5 === 0 ? "p4-astro-tick p4-astro-tick--five" : "p4-astro-tick"} />
          ))}
        </g>

        {SIGNS.map((sign, index) => {
          const label = point(index * 30 + 15, 161);
          const glyph = getZodiacGlyph(sign);
          return (
            <g key={sign} data-astro-sign>
              <RadialLine longitude={index * 30} from={TICKS_INNER} to={ZODIAC_INNER} className="p4-astro-ring" />
              <text {...label} textAnchor="middle" dominantBaseline="central" className="glyph p4-astro-sign">
                {glyph ? `${glyph}\uFE0E` : sign}
              </text>
            </g>
          );
        })}

        {cusps.map((cusp, index) => {
          const next = cusps[(index + 1) % cusps.length];
          const mid = cusp.lon + ((next.lon - cusp.lon + 360) % 360) / 2;
          const marker = point(mid, 91);
          const axis = axes.some(({ house }) => house === cusp.house);
          return (
            <g key={cusp.house} data-astro-house>
              <RadialLine longitude={cusp.lon} from={ZODIAC_INNER} to={ASPECT_RADIUS}
                          className={axis ? "p4-astro-axis" : "p4-astro-cusp"} />
              <text {...marker} textAnchor="middle" dominantBaseline="central"
                    className="p4-astro-house-number">{cusp.house}</text>
            </g>
          );
        })}

        {aspects.map((aspect, index) => {
          const a = positions.get(aspect.a);
          const b = positions.get(aspect.b);
          if (a === undefined || b === undefined) return null;
          const start = point(a, ASPECT_RADIUS);
          const end = point(b, ASPECT_RADIUS);
          const style = aspectStyle(aspect.type);
          return (
            <line key={`${aspect.a}-${aspect.b}-${index}`} x1={start.x} y1={start.y} x2={end.x} y2={end.y}
                  data-astro-aspect={aspect.type} data-tone={style.tone} data-weight={style.weight}
                  className="p4-astro-aspect" opacity={Math.max(.3, .8 - (aspect.orb ?? 4) * .055)} />
          );
        })}

        {axes.map((axis) => {
          const label = point(axis.position.lon, 199);
          return (
            <g key={axis.label} data-astro-axis={axis.label}>
              <RadialLine longitude={axis.position.lon} from={TICKS_INNER} to={RIM + 2} className="p4-astro-axis" />
              <text {...label} textAnchor="middle" dominantBaseline="central" className="p4-astro-axis-label">
                {axis.label}
              </text>
            </g>
          );
        })}

        {planetLabels.map(({ planet, anchor, label }) => (
          <g key={planet.name} data-astro-planet={planet.name}>
            <circle cx={anchor.x} cy={anchor.y} r="2.5" className="p4-astro-planet-point" />
            {!crowd.has(planet.name) && (
              <g data-astro-planet-label>
                <text x={label.x} y={label.y - 6} textAnchor="middle" className="glyph p4-astro-planet">
                  {planetMark(planet.name)}
                </text>
                <text x={label.x} y={label.y + 10} textAnchor="middle" className="p4-astro-degree">
                  {Math.floor(planet.deg)}°
                </text>
              </g>
            )}
          </g>
        ))}
      </svg>
      <div className="p4-astro-guide">
        <p className="p4-astro-caption text-note">外圈每小格 1°，长格 5°。相近星体在盘上保留定位点，名称及精确度数见下表。</p>
        {axes.length > 0 && (
          <dl className="p4-astro-axes">
            {axes.map(({ name, label, position }) => (
              <div key={label}><dt>{label} · {name}</dt><dd>{position.sign} {degree(position.deg)}</dd></div>
            ))}
          </dl>
        )}
        <div className="p4-astro-legend" aria-label="星体度数与宫位">
          <h3 className="p4-astro-heading">星体度数与宫位</h3>
          <ul>
            {planets.map((planet) => (
              <li key={planet.name} data-astro-legend-planet>
                <span className="glyph p4-astro-legend-glyph" aria-hidden="true">{planetMark(planet.name)}</span>
                <div>
                  <p>{planet.name}{planet.retrograde && <span className="p4-astro-caption"> · 逆行</span>}</p>
                  <p className="p4-astro-caption">{planet.sign} {degree(planet.deg)} · {planet.house ? `第 ${planet.house} 宫` : "宫位未定"}</p>
                </div>
              </li>
            ))}
          </ul>
        </div>
        <div className="p4-astro-aspect-key" aria-label="相位线宽图例">
          {Object.entries(ASPECT_STYLE).map(([name, style]) => (
            <span key={name}><i className="p4-astro-aspect" data-tone={style.tone} data-weight={style.weight} />{style.label}</span>
          ))}
        </div>
        {aspects.length > 0 && (
          <details className="p4-astro-aspects">
            <summary>逐项相位与容许度（{aspects.length}）</summary>
            <ul>
              {aspects.map((aspect, index) => (
                <li key={`${aspect.a}-${aspect.b}-${index}`} data-astro-legend-aspect>
                  <span>{aspect.a} {aspectStyle(aspect.type).label} {aspect.b}</span>
                  <span className="p4-astro-caption">
                    容许度 {degree(aspect.orb)}{aspect.applying !== undefined && (aspect.applying ? " · 入相" : " · 出相")}
                  </span>
                </li>
              ))}
            </ul>
          </details>
        )}
      </div>
    </section>
  );
}
