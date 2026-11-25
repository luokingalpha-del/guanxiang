/**
 * 流曜（流魁/流钺/流昌/流曲/流禄/流羊/流陀/流马/流鸾/流喜 + 年解）对照样本。
 *
 * 流曜只由**流年干支**决定（与生年、性别、时辰无关），所以要覆盖完整的 60 甲子：
 * 连续 60 个流年（1984–2043），每年取年中（6 月 1 日）取盘，避开正月初一与立春的换年歧义。
 *
 * 注意 `horoscope().yearly.stars` 是**按宫分组的二维数组**（12 个宫各一组），不是平铺列表。
 *
 * 输出：_tools/iztro-oracle/flow_golden.json
 * 结构：[{ target, yearGanzhi, stars: [{name, branch}] }]
 */
import { astro } from 'iztro';
import fs from 'node:fs';

// 一张固定的本命盘（流曜不依赖它，但 iztro 要有个盘才能算运限）
const chart = astro.bySolar('1990-05-20', 0, '男', true, 'zh-CN');

const FLOW_NAMES = new Set([
  '流魁', '流钺', '流昌', '流曲', '流禄', '流羊', '流陀', '流马', '流鸾', '流喜', '年解',
]);

const cases = [];
for (let year = 1984; year <= 2043; year += 1) {
  const target = `${year}-06-01`;
  const h = chart.horoscope(target);
  const stars = [];
  h.yearly.stars.forEach((group, palaceIndex) => {
    const branch = chart.palaces[palaceIndex].earthlyBranch;
    for (const star of group ?? []) {
      if (FLOW_NAMES.has(star.name)) stars.push({ name: star.name, branch });
    }
  });
  cases.push({
    target,
    yearGanzhi: h.yearly.heavenlyStem + h.yearly.earthlyBranch,
    stars: stars.sort((a, b) => a.name.localeCompare(b.name, 'zh')),
  });
}

// 60 甲子必须全覆盖，否则样本不足以证明安法
const seen = new Set(cases.map((c) => c.yearGanzhi));
if (seen.size !== 60) throw new Error(`干支覆盖不全：${seen.size}/60`);

// 每个流年都该有 11 颗（十颗流曜 + 年解），少一颗就是口径缺口
const bad = cases.filter((c) => c.stars.length !== 11);
if (bad.length) {
  throw new Error(`年末流曜数量异常：${bad.map((c) => `${c.yearGanzhi}:${c.stars.length}`).join(',')}`);
}

fs.writeFileSync(
  new URL('./flow_golden.json', import.meta.url),
  JSON.stringify(cases, null, 1),
  'utf8',
);
console.log(`已生成 ${cases.length} 例（${seen.size} 个干支，每例 11 颗）→ flow_golden.json`);
