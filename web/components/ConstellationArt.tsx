type Point = readonly [x: number, y: number];

interface Constellation {
  name: string;
  glyph: string;
  stars: readonly Point[];
  lines: readonly (readonly number[])[];
}

// 示意星图使用固定坐标。连线按星点下标依次连接。
const constellations: readonly Constellation[] = [
  {
    name: "白羊",
    glyph: "♈",
    stars: [[72, 45], [106, 31], [146, 47], [180, 64], [201, 83], [214, 101]],
    lines: [[0, 1, 2, 3, 4, 5]],
  },
  {
    name: "金牛",
    glyph: "♉",
    stars: [[121, 61], [102, 74], [81, 88], [101, 101], [134, 90], [165, 73], [209, 50], [172, 28], [221, 18]],
    lines: [[0, 1, 2, 3, 4, 0, 7, 8], [4, 5, 6]],
  },
  {
    name: "双子",
    glyph: "♊",
    stars: [[115, 32], [97, 52], [75, 79], [49, 95], [68, 108], [171, 27], [150, 51], [129, 75], [104, 103]],
    lines: [[0, 1, 2, 3], [2, 4], [5, 6, 7, 8], [1, 6]],
  },
  {
    name: "巨蟹",
    glyph: "♋",
    stars: [[121, 56], [113, 30], [139, 18], [96, 79], [66, 102], [153, 76], [180, 96]],
    lines: [[2, 1, 0, 3, 4], [0, 5, 6]],
  },
  {
    name: "狮子",
    glyph: "♌",
    stars: [[140, 86], [144, 61], [172, 51], [196, 36], [180, 17], [152, 22], [88, 54], [38, 72], [77, 96]],
    lines: [[0, 1, 2, 3, 4, 5, 1, 6, 7, 8, 0]],
  },
  {
    name: "处女",
    glyph: "♍",
    stars: [[108, 94], [97, 69], [123, 54], [148, 67], [173, 43], [202, 29], [148, 86], [174, 106], [65, 49], [40, 56]],
    lines: [[0, 1, 2, 3, 6, 0], [1, 8, 9], [3, 4, 5], [6, 7]],
  },
  {
    name: "天秤",
    glyph: "♎",
    stars: [[93, 72], [113, 22], [164, 51], [148, 81], [171, 103], [126, 106]],
    lines: [[0, 1, 2, 3, 0], [3, 4], [0, 5]],
  },
  {
    name: "天蝎",
    glyph: "♏",
    stars: [[91, 53], [50, 45], [36, 22], [33, 66], [114, 66], [124, 89], [150, 104], [178, 105], [198, 89], [191, 72]],
    lines: [[2, 1, 3], [1, 0, 4, 5, 6, 7, 8, 9]],
  },
  {
    name: "射手",
    glyph: "♐",
    stars: [[110, 59], [124, 27], [149, 56], [151, 96], [104, 94], [61, 66], [180, 50], [189, 79]],
    lines: [[0, 1, 2, 3, 4, 0, 2, 6, 7, 3], [0, 5, 4]],
  },
  {
    name: "摩羯",
    glyph: "♑",
    stars: [[44, 31], [58, 46], [83, 78], [124, 100], [153, 91], [184, 63], [207, 42], [150, 53], [99, 50]],
    lines: [[0, 1, 2, 3, 4, 5, 6, 7, 8, 1]],
  },
  {
    name: "水瓶",
    glyph: "♒",
    stars: [[135, 41], [160, 29], [181, 39], [173, 56], [153, 48], [104, 69], [75, 57], [51, 80], [65, 105], [198, 78]],
    lines: [[0, 1, 2, 3, 4, 1], [0, 5, 6, 7, 8], [3, 9]],
  },
  {
    name: "双鱼",
    glyph: "♓",
    stars: [[68, 100], [91, 76], [104, 50], [94, 27], [119, 20], [134, 94], [176, 82], [199, 65], [216, 79], [196, 96]],
    lines: [[4, 3, 2, 1, 0, 5, 6], [6, 7, 8, 9, 6]],
  },
];

function findConstellation(sign?: string | null) {
  const name = sign?.trim().replace(/座$/, "");
  return constellations.find((constellation) => constellation.name === name);
}

export function getZodiacGlyph(sign: string) {
  return findConstellation(sign)?.glyph;
}

export default function ConstellationArt({
  sign,
  className,
}: {
  sign?: string | null;
  className?: string;
}) {
  const constellation = findConstellation(sign);
  if (!constellation) return null;

  return (
    <svg
      viewBox="0 0 240 148"
      className={className}
      role="img"
      aria-label={`${constellation.name}星图`}
      color="rgb(var(--ink-rgb, 232 238 248))"
    >
      <g
        fill="none"
        stroke="currentColor"
        strokeWidth="1"
        strokeOpacity="0.7"
        strokeLinejoin="round"
      >
        {constellation.lines.map((line) => {
          const points = line.map((index) => constellation.stars[index].join(",")).join(" ");
          return <polyline key={points} points={points} />;
        })}
      </g>
      <g fill="currentColor">
        {constellation.stars.map(([x, y], index) => (
          <circle key={`${x},${y}`} cx={x} cy={y} r={index === 0 ? 3 : 1.8} />
        ))}
      </g>
      <text
        x="120"
        y="134"
        textAnchor="middle"
        fill="currentColor"
        className="font-serif text-[14px] tracking-[0.14em]"
      >
        {sign?.trim()}
      </text>
    </svg>
  );
}
