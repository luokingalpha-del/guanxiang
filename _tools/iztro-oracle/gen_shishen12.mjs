/**
 * 博士十二神 / 长生十二神 对照样本（BaziQA 的盘里没有 boshi12，只能直接问 iztro）。
 *
 * 输出：_tools/iztro-oracle/shishen12_golden.json
 * 结构：[{ date, timeIndex, gender, soul, body, ju, palaces: [{branch, changsheng12, boshi12}] }]
 */
import { astro } from 'iztro';
import fs from 'node:fs';

const cases = [];
const seen = new Set();

function add(date, timeIndex, gender) {
  const key = `${date}|${timeIndex}|${gender}`;
  if (seen.has(key)) return;
  seen.add(key);
  let a;
  try {
    a = astro.bySolar(date, timeIndex, gender, true, 'zh-CN');
  } catch (e) {
    return;
  }
  cases.push({
    date,
    timeIndex,
    gender,
    soul: a.earthlyBranchOfSoulPalace,
    body: a.earthlyBranchOfBodyPalace,
    ju: a.fiveElementsClass,
    chineseDate: a.chineseDate,
    palaces: a.palaces.map((p) => ({
      branch: p.earthlyBranch,
      name: p.name,
      changsheng12: p.changsheng12 ?? null,
      boshi12: p.boshi12 ?? null,
    })),
  });
}

// 覆盖：五行局 × 阴阳男女 × 十二时辰（含晚子时 12）
for (const date of [
  '1990-05-20', '1985-11-03', '2000-02-29', '1972-01-15', '1968-08-08',
  '1999-12-31', '2004-07-19', '1957-03-06', '2011-10-10', '2023-01-22',
  '1979-04-05', '1995-09-27', '1963-06-14', '2008-03-03', '2015-12-12',
]) {
  for (let t = 0; t <= 12; t += 1) {
    add(date, t, t % 2 === 0 ? '男' : '女');
  }
}

fs.writeFileSync(
  new URL('./shishen12_golden.json', import.meta.url),
  JSON.stringify(cases, null, 1),
  'utf8',
);
console.log(`已生成 ${cases.length} 例 → shishen12_golden.json`);
