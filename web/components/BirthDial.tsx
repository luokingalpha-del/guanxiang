const EARTHLY_BRANCHES = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"];
const CENTER = 120;
const TICK_RADIUS = 73;

function dialPoint(radius: number, index: number, count: number) {
  const angle = (index * 2 * Math.PI) / count;
  return {
    x: (CENTER + radius * Math.sin(angle)).toFixed(2),
    y: (CENTER - radius * Math.cos(angle)).toFixed(2),
  };
}

export default function BirthDial({ className }: { className?: string }) {
  return (
    <svg
      aria-hidden="true"
      className={`block aspect-square ${className ?? ""}`}
      width="100%"
      viewBox="0 0 240 240"
    >
      <g fill="none" stroke="currentColor" strokeOpacity=".38">
        <circle cx={CENTER} cy={CENTER} r="114" />
        <circle cx={CENTER} cy={CENTER} r={TICK_RADIUS} />
        {Array.from({ length: 24 }, (_, index) => {
          const outer = dialPoint(TICK_RADIUS, index, 24);
          const inner = dialPoint(index % 2 === 0 ? 62 : 67, index, 24);
          return <line key={index} x1={outer.x} y1={outer.y} x2={inner.x} y2={inner.y} />;
        })}
      </g>
      <g fill="currentColor" className="font-serif text-note" textAnchor="middle" dominantBaseline="central">
        {EARTHLY_BRANCHES.map((branch, index) => (
          <text key={branch} {...dialPoint(94, index, EARTHLY_BRANCHES.length)}>{branch}</text>
        ))}
      </g>
    </svg>
  );
}
