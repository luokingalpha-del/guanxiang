/**
 * 背景水印：三条入口各一套。
 *
 * 上一版三处错误，这版逐条改：
 *   ① 八卦爻线画错了 —— 传统爻序自下而上，我按自上而下列，还把卦符旋转了 45°，
 *      整圈卦象都是歪的。现在直接用 Unicode 标准卦符 ☰☱☲☳☴☵☶☷，爻线由字体保证，
 *      卦符一律不旋转。
 *   ② 生肖与地支没配上位置 —— 现在每 30° 一格，地支（小字）与生肖（大字）成对放置。
 *   ③ 塔罗牌只有线稿，太单薄 —— 改成"牌"：底色、金线、实心纹样、四角花边。
 */

const INK = "#17150f";
const GOLD = "#8a7442";
const CINNABAR = "#8f241c";

/** 地支 → 生肖：对应固定，不是装饰 */
const ANIMALS = ["鼠", "牛", "虎", "兔", "龙", "蛇", "马", "羊", "猴", "鸡", "狗", "猪"];
const BRANCHES = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"];

/** 八卦：先用先天卦序（乾兑离震巽坎艮坤）排布，卦符取自 Unicode，不手绘爻线 */
const TRIGRAMS: [string, string][] = [
  ["☰", "乾"], ["☱", "兑"], ["☲", "离"], ["☳", "震"],
  ["☴", "巽"], ["☵", "坎"], ["☶", "艮"], ["☷", "坤"],
];

/** 黄道十二宫：Unicode 标准符号 */
const SIGN_GLYPHS = ["♈", "♉", "♊", "♋", "♌", "♍", "♎", "♏", "♐", "♑", "♒", "♓"];

const SYMBOL_FONT = "Segoe UI Symbol, Noto Sans Symbols 2, DejaVu Sans, serif";
const HAN_FONT = "Songti SC, SimSun, serif";

const roundCoordinate = (value: number) => value.toFixed(2);

/** 入口预览共用的牌背。牌位作为可换行的图注留在牌外。 */
export function TarotBackArt() {
  return (
    <svg viewBox="0 0 120 180" aria-hidden="true" className="block w-full text-accent">
      <rect x="1" y="1" width="118" height="178" fill="var(--surface-inset)" stroke="currentColor" strokeWidth="2" />
      <rect x="6" y="6" width="108" height="168" fill="none" stroke="currentColor" strokeOpacity=".7" />
      <g fill="none" stroke="currentColor" strokeOpacity=".42">
        {Array.from({ length: 12 }, (_, i) => (
          <path key={i} d={`M${12 + i * 8} 14l-4 12m${i % 2 ? 0 : 4} 128l4 12`} />
        ))}
        <path d="M60 33 102 90 60 147 18 90Z" />
        <circle cx="60" cy="90" r="32" />
        <circle cx="60" cy="90" r="26" />
      </g>
      <g fill="none" stroke="currentColor" strokeWidth="2">
        <path d="M13 25V13h12m70 0h12v12m0 130v12H95m-70 0H13v-12" />
        <path d="m60 51 6 29 21-17-17 21 29 6-29 6 17 21-21-17-6 29-6-29-21 17 17-21-29-6 29-6-17-21 21 17Z" />
      </g>
      <circle cx="60" cy="90" r="4" fill="currentColor" />
    </svg>
  );
}

/* ────────────────────────────────────────────────────────────
   十二生肖环 + 八卦
   ──────────────────────────────────────────────────────────── */
export function BaguaRing({ size = 520, className = "", monochrome = false }: {
  size?: number;
  className?: string;
  monochrome?: boolean;
}) {
  const c = 200;
  const ink = monochrome ? "currentColor" : INK;
  const gold = monochrome ? ink : GOLD;
  const center = monochrome ? ink : CINNABAR;
  return (
    <svg viewBox="0 0 400 400" width={size} height={size} className={className}
         role="img" aria-label="十二生肖与八卦环">
      <g fill="none" stroke={ink} strokeOpacity="0.5">
        <circle cx={c} cy={c} r="193" strokeWidth="1.1" />
        <circle cx={c} cy={c} r="176" strokeWidth="0.5" strokeOpacity="0.45" />
        <circle cx={c} cy={c} r="130" strokeWidth="0.7" strokeOpacity="0.5" />
        <circle cx={c} cy={c} r="72" strokeWidth="0.6" strokeOpacity="0.4" />
      </g>

      {/* 24 道刻线 */}
      <g stroke={ink} strokeOpacity="0.35">
        {Array.from({ length: 24 }).map((_, i) => {
          const a = ((i * 15 - 90) * Math.PI) / 180;
          const major = i % 2 === 0;
          return (
            <line key={i} strokeWidth={major ? 0.9 : 0.5}
                  x1={roundCoordinate(c + 176 * Math.cos(a))} y1={roundCoordinate(c + 176 * Math.sin(a))}
                  x2={roundCoordinate(c + (major ? 193 : 184) * Math.cos(a))}
                  y2={roundCoordinate(c + (major ? 193 : 184) * Math.sin(a))} />
          );
        })}
      </g>

      {/* 十二格：分界线 + 地支 + 生肖 */}
      {BRANCHES.map((branch, i) => {
        const a = ((i * 30 - 90) * Math.PI) / 180;
        const mid = a + (15 * Math.PI) / 180;
        return (
          <g key={branch}>
            <line x1={roundCoordinate(c + 130 * Math.cos(a))} y1={roundCoordinate(c + 130 * Math.sin(a))}
                  x2={roundCoordinate(c + 176 * Math.cos(a))} y2={roundCoordinate(c + 176 * Math.sin(a))}
                  stroke={ink} strokeOpacity="0.22" strokeWidth="0.6" />
            <text x={roundCoordinate(c + 164 * Math.cos(mid))} y={roundCoordinate(c + 164 * Math.sin(mid))}
                  fontSize="10.5" fill={gold} fillOpacity="0.8" textAnchor="middle"
                  dominantBaseline="central" fontFamily={HAN_FONT}>
              {branch}
            </text>
            <text x={roundCoordinate(c + 146 * Math.cos(mid))} y={roundCoordinate(c + 146 * Math.sin(mid))}
                  fontSize="17" fill={ink} fillOpacity="0.62" textAnchor="middle"
                  dominantBaseline="central" fontFamily={HAN_FONT}>
              {ANIMALS[i]}
            </text>
          </g>
        );
      })}

      {/* 八卦：标准卦符，不旋转 */}
      {TRIGRAMS.map(([glyph, name], i) => {
        const a = ((i * 45 - 90) * Math.PI) / 180;
        return (
          <g key={name}>
            <text x={roundCoordinate(c + 100 * Math.cos(a))} y={roundCoordinate(c + 94 * Math.sin(a))}
                  fontSize="23" fill={ink} fillOpacity="0.6" textAnchor="middle"
                  dominantBaseline="central" fontFamily={SYMBOL_FONT}>
              {glyph}
            </text>
            <text x={roundCoordinate(c + 100 * Math.cos(a))} y={roundCoordinate(c + 113 * Math.sin(a))}
                  fontSize="11" fill={ink} fillOpacity="0.5" textAnchor="middle"
                  dominantBaseline="central" fontFamily={HAN_FONT}>
              {name}
            </text>
          </g>
        );
      })}

      <circle cx={c} cy={c} r="34" fill="none" stroke={ink} strokeOpacity="0.3" strokeWidth="0.7" />
      <circle cx={c} cy={c} r="18" fill="none" stroke={gold} strokeOpacity="0.4" strokeWidth="0.8" />
      <circle cx={c} cy={c} r="3.6" fill={center} fillOpacity="0.65" />
    </svg>
  );
}

/* ────────────────────────────────────────────────────────────
   星座观象：黄道十二宫盘
   ──────────────────────────────────────────────────────────── */
export function ZodiacWheel({ size = 520, className = "" }: { size?: number; className?: string }) {
  const c = 200;
  return (
    <svg viewBox="0 0 400 400" width={size} height={size} className={className}
         role="img" aria-label="黄道十二宫盘">
      <g opacity="0.14" fill="none" stroke="currentColor">
        <g strokeOpacity="0.5">
          <circle cx={c} cy={c} r="193" strokeWidth="1" />
          <circle cx={c} cy={c} r="168" strokeWidth="0.5" strokeOpacity="0.4" />
          <circle cx={c} cy={c} r="126" strokeWidth="0.8" strokeOpacity="0.5" />
          <circle cx={c} cy={c} r="70" strokeWidth="0.6" strokeOpacity="0.35" />
        </g>

        <g strokeOpacity="0.35">
          {Array.from({ length: 72 }).map((_, i) => {
            const a = ((i * 5 - 90) * Math.PI) / 180;
            const major = i % 6 === 0;
            return (
              <line key={i} strokeWidth={major ? 0.9 : 0.4}
                    x1={roundCoordinate(c + 168 * Math.cos(a))} y1={roundCoordinate(c + 168 * Math.sin(a))}
                    x2={roundCoordinate(c + (major ? 193 : 178) * Math.cos(a))}
                    y2={roundCoordinate(c + (major ? 193 : 178) * Math.sin(a))} />
            );
          })}
        </g>

        {SIGN_GLYPHS.map((glyph, i) => {
          const a = ((i * 30 - 90) * Math.PI) / 180;
          const mid = a + (15 * Math.PI) / 180;
          return (
            <g key={glyph}>
              <line x1={roundCoordinate(c + 126 * Math.cos(a))} y1={roundCoordinate(c + 126 * Math.sin(a))}
                    x2={roundCoordinate(c + 168 * Math.cos(a))} y2={roundCoordinate(c + 168 * Math.sin(a))}
                    strokeOpacity="0.22" strokeWidth="0.6" />
              <text x={roundCoordinate(c + 147 * Math.cos(mid))} y={roundCoordinate(c + 147 * Math.sin(mid))}
                    fontSize="19" fill="currentColor" fillOpacity="0.55" stroke="none" textAnchor="middle"
                    dominantBaseline="central" fontFamily={SYMBOL_FONT}>
                {glyph}
              </text>
            </g>
          );
        })}

        <g strokeOpacity="0.28" strokeWidth="0.8">
          <line x1={c} y1={c - 126} x2={c} y2={c + 126} />
          <line x1={c - 126} y1={c} x2={c + 126} y2={c} />
        </g>
        <circle cx={c} cy={c} r="3" fill="currentColor" fillOpacity="0.5" stroke="none" />
      </g>
      <g fill="none" stroke="currentColor" strokeWidth="1" opacity="0.1">
        <polygon points="200.00,56.00 324.71,272.00 75.29,272.00" />
        <polygon points="200.00,344.00 75.29,128.00 324.71,128.00" />
      </g>
    </svg>
  );
}

/* ────────────────────────────────────────────────────────────
   星野：闪烁星点（动画由 CSS 负责，尊重 reduced-motion）
   ──────────────────────────────────────────────────────────── */
const STARS: [number, number, number][] = [
  [12, 18, 1.1], [26, 62, 0.8], [8, 84, 1.4], [38, 12, 0.9], [46, 44, 1.2],
  [58, 76, 0.7], [66, 22, 1.3], [74, 58, 0.9], [86, 34, 1.1], [92, 72, 0.8],
  [18, 46, 1.0], [52, 8, 0.8], [78, 88, 1.2], [34, 92, 0.9], [64, 48, 0.7],
];

export function StarField({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 100 100" preserveAspectRatio="none" className={className} aria-hidden>
      {STARS.map(([x, y, r], i) => (
        <g key={i} className="twinkle" style={{ animationDelay: `${(i % 6) * 0.9}s` }}>
          <line x1={x - r * 2} y1={y} x2={x + r * 2} y2={y}
                stroke={GOLD} strokeOpacity="0.55" strokeWidth="0.16" />
          <line x1={x} y1={y - r * 2} x2={x} y2={y + r * 2}
                stroke={GOLD} strokeOpacity="0.55" strokeWidth="0.16" />
        </g>
      ))}
    </svg>
  );
}

/* ────────────────────────────────────────────────────────────
   塔罗抽牌：三张有质感的牌
   ──────────────────────────────────────────────────────────── */
function TarotCard({ x, y, rotate, motif }: {
  x: number; y: number; rotate: number; motif: "sun" | "moon" | "star";
}) {
  // 公版纹样（Owen Jones《The Grammar of Ornament》, 1856）压在牌背，
  // 只做材质、不抢符号；授权写在 THIRD_PARTY.md。
  const clipId = `tarot-clip-${Math.round(x)}-${Math.round(y)}`;
  return (
    <g transform={`translate(${x} ${y}) rotate(${rotate})`}>
      <defs>
        <clipPath id={clipId}>
          <rect x="-44" y="-70" width="88" height="140" rx="4" />
        </clipPath>
      </defs>
      <rect x="-44" y="-70" width="88" height="140" rx="4"
            fill={INK} fillOpacity="0.09"
            stroke={GOLD} strokeOpacity="0.8" strokeWidth="1.3" />
      <image href="/patterns/grammar-ornament.jpg" x="-44" y="-70" width="88" height="140"
             preserveAspectRatio="xMidYMid slice" opacity="0.20"
             clipPath={`url(#${clipId})`} />
      <rect x="-37" y="-63" width="74" height="126" rx="2.5"
            fill="none" stroke={GOLD} strokeOpacity="0.42" strokeWidth="0.7" />
      {[[-31, -55], [31, -55], [-31, 55], [31, 55]].map(([cx, cy], i) => (
        <rect key={i} x={cx - 2} y={cy - 2} width="4" height="4"
              transform={`rotate(45 ${cx} ${cy})`}
              fill={GOLD} fillOpacity="0.45" />
      ))}

      {motif === "sun" && (
        <g>
          <circle cx="0" cy="0" r="15" fill={GOLD} fillOpacity="0.26"
                  stroke={GOLD} strokeOpacity="0.85" strokeWidth="1.1" />
          {Array.from({ length: 12 }).map((_, i) => {
            const a = (i * 30 * Math.PI) / 180;
            const r2 = (n: number) => Math.round(n * 100) / 100;
            return <line key={i} x1={r2(19 * Math.cos(a))} y1={r2(19 * Math.sin(a))}
                         x2={r2(28 * Math.cos(a))} y2={r2(28 * Math.sin(a))}
                         stroke={GOLD} strokeOpacity="0.7" strokeWidth="1.1" />;
          })}
        </g>
      )}

      {motif === "moon" && (
        <g>
          <path d="M7,-16 A16,16 0 1,0 7,16 A12,12 0 1,1 7,-16 Z"
                fill={GOLD} fillOpacity="0.24" stroke={GOLD} strokeOpacity="0.85" strokeWidth="1.1" />
          <circle cx="21" cy="-12" r="2.4" fill={GOLD} fillOpacity="0.6" />
          <circle cx="26" cy="3" r="1.6" fill={GOLD} fillOpacity="0.5" />
        </g>
      )}

      {motif === "star" && (
        <g stroke={GOLD} strokeOpacity="0.85" strokeWidth="1.1" strokeLinejoin="round">
          <path d="M0,-22 L5,-6 L21,0 L5,6 L0,22 L-5,6 L-21,0 L-5,-6 Z"
                fill={GOLD} fillOpacity="0.22" />
          <circle cx="0" cy="0" r="2.6" fill={GOLD} fillOpacity="0.75" stroke="none" />
        </g>
      )}
    </g>
  );
}

export function TarotFan({ size = 480, className = "" }: { size?: number; className?: string }) {
  return (
    <svg viewBox="0 0 400 400" width={size} height={size} className={className}
         role="img" aria-label="塔罗牌扇形">
      <circle cx="200" cy="204" r="152" fill="none"
              stroke={GOLD} strokeOpacity="0.22" strokeWidth="0.8" strokeDasharray="1 7" />
      <TarotCard x={200 - 62} y={210} rotate={-14} motif="sun" />
      <TarotCard x={200} y={198} rotate={0} motif="star" />
      <TarotCard x={200 + 62} y={210} rotate={14} motif="moon" />
    </svg>
  );
}
