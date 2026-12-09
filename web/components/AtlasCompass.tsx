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
  return (
    <div className="atlas-compass-wrap">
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

        <g className="atlas-compass__axis">
          <path d="M220 145v150m-75-75h150m-128-53 106 106m0-106L167 273" />
          <circle cx="220" cy="220" r="58" strokeDasharray="1 5" />
          <path d="m220 173 47 47-47 47-47-47Z" />
        </g>
      </svg>
      <Seal decorative>象</Seal>
    </div>
  );
}
