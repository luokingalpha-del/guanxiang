/**
 * 将前十二神 / 岁前十二神 对照样本。
 *
 * 这两组只按**年支**定，所以样本按"覆盖 12 个年支"来取，而不是随机日期：
 * 每年支各取 2 个日期（含闰月/晚子时无关，因为不看时辰），共 24 例。
 *
 * 输出：_tools/iztro-oracle/year12_golden.json
 * 结构：[{ date, chineseDate, yearZhi, palaces: [{branch, name, jiangqian12, suiqian12}] }]
 */
import { astro } from 'iztro';
import fs from 'node:fs';

// 12 年支各取两例（1984 甲子起，逐年取，保证年支循环正好一圈两次）
const dates = [];
for (let year = 1984; year <= 1995; year += 1) {
  dates.push(`${year}-03-15`, `${year}-09-08`);
}

const cases = [];
for (const date of dates) {
  const a = astro.bySolar(date, 0, '男', true, 'zh-CN');
  cases.push({
    date,
    chineseDate: a.chineseDate,
    yearZhi: a.chineseDate.split(' ')[0][1],
    palaces: a.palaces.map((p) => ({
      branch: p.earthlyBranch,
      name: p.name,
      jiangqian12: p.jiangqian12 ?? null,
      suiqian12: p.suiqian12 ?? null,
    })),
  });
}

const seen = new Set();
for (const c of cases) {
  if (seen.has(c.yearZhi)) continue;
  seen.add(c.yearZhi);
}
if (seen.size !== 12) throw new Error(`年支覆盖不全：${[...seen].join('')}`);

fs.writeFileSync(
  new URL('./year12_golden.json', import.meta.url),
  JSON.stringify(cases, null, 1),
  'utf8',
);
console.log(`已生成 ${cases.length} 例（覆盖 ${seen.size} 个年支）→ year12_golden.json`);
