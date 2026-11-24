/**
 * 罗盘线描（纯 SVG，无外部素材）。
 *
 * 为什么自己画：贴一张"罗盘 PNG"是最廉价的命理感，尺寸一变就糊。
 * 这里的层次是有信息的——外圈刻线、十二地支、八卦爻线、中心十字，
 * 全靠线宽与墨色区分，不用任何图片素材。
 *
 * 注意：它必须是**清楚可读**的图形。线太细、字太小时，观感不是"精致"而是"脏"。
 */
export default function Rose({
  size = 420,
  className = "",
}: {
  size?: number;
  className?: string;
}) {
  const cx = 200;
  const cy = 200;
  const BRANCHES = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"];
  // 八卦爻线：1 = 阳（连），0 = 阴（断）。按内→外排列。
  const TRIGRAMS: [number, number, number][] = [
    [1, 1, 1], // 乾
    [0, 1, 1], // 兑
    [1, 0, 1], // 离
    [0, 0, 1], // 震
    [1, 1, 0], // 巽
    [0, 1, 0], // 坎
    [1, 0, 0], // 艮
    [0, 0, 0], // 坤
  ];
  const INK = "#17150f";
  const GOLD = "#8a7442";

  return (
    <svg viewBox="0 0 400 400" width={size} height={size} className={className}
         role="img" aria-label="罗盘线描：外圈刻线与十二地支，内圈八卦">
      {/* 外框：双圈，像旧式刻度盘 */}
      <g fill="none" stroke={INK} strokeOpacity="0.62">
        <circle cx={cx} cy={cy} r="186" strokeWidth="1.4" />
        <circle cx={cx} cy={cy} r="180" strokeWidth="0.6" strokeOpacity="0.35" />
      </g>

      {/* 24 道刻线，长短交替 */}
      <g stroke={INK} strokeOpacity="0.45">
        {Array.from({ length: 24 }).map((_, i) => {
          const angle = ((i * 15 - 90) * Math.PI) / 180;
          const long = i % 2 === 0;
          return (
            <line key={i} strokeWidth={long ? 1.1 : 0.6}
                  x1={cx + 162 * Math.cos(angle)} y1={cy + 162 * Math.sin(angle)}
                  x2={cx + (long ? 180 : 172) * Math.cos(angle)}
                  y2={cy + (long ? 180 : 172) * Math.sin(angle)} />
          );
        })}
      </g>

      {/* 内圈：地支所在环 */}
      <g fill="none" stroke={INK} strokeOpacity="0.4">
        <circle cx={cx} cy={cy} r="152" strokeWidth="0.9" />
        <circle cx={cx} cy={cy} r="118" strokeWidth="0.7" strokeOpacity="0.3" />
      </g>

      {BRANCHES.map((branch, i) => {
        const angle = ((i * 30 - 90) * Math.PI) / 180;
        return (
          <text key={branch}
                x={cx + 135 * Math.cos(angle)} y={cy + 135 * Math.sin(angle)}
                fill={INK} fillOpacity="0.72" fontSize="15" textAnchor="middle"
                dominantBaseline="central" fontFamily="Songti SC, SimSun, serif">
            {branch}
          </text>
        );
      })}

      {/* 八卦爻线 */}
      {TRIGRAMS.map((lines, index) => {
        const angle = ((index * 45 - 90) * Math.PI) / 180;
        const x = cx + 86 * Math.cos(angle);
        const y = cy + 86 * Math.sin(angle);
        return (
          <g key={`t${index}`} transform={`translate(${x} ${y}) rotate(${index * 45})`}>
            {lines.map((solid, row) => (
              <g key={row} transform={`translate(0 ${(row - 1) * 5})`}>
                {solid ? (
                  <line x1={-9} y1={0} x2={9} y2={0} stroke={GOLD} strokeWidth="1.6" />
                ) : (
                  <>
                    <line x1={-9} y1={0} x2={-3} y2={0} stroke={GOLD} strokeWidth="1.6" />
                    <line x1={3} y1={0} x2={9} y2={0} stroke={GOLD} strokeWidth="1.6" />
                  </>
                )}
              </g>
            ))}
          </g>
        );
      })}

      <g stroke={INK} strokeOpacity="0.3" strokeWidth="0.7">
        <line x1={cx} y1={cy - 58} x2={cx} y2={cy + 58} />
        <line x1={cx - 58} y1={cy} x2={cx + 58} y2={cy} />
        <circle cx={cx} cy={cy} r="58" fill="none" />
      </g>

      <circle cx={cx} cy={cy} r="4.6" fill="#9c2b22" fillOpacity="0.9" />
      {/* 朱砂一点，落在寅位：取"始"的意思，不做功能含义 */}
      <circle cx={cx + 186 * Math.cos(-60 * (Math.PI / 180))}
              cy={cy + 186 * Math.sin(-60 * (Math.PI / 180))}
              r="3.4" fill="#9c2b22" fillOpacity="0.85" />
    </svg>
  );
}
