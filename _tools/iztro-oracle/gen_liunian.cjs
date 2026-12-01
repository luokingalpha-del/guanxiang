const fs = require('fs');
const { astro } = require('iztro');

const CASES = [
  ['1990-5-20', 7, 'male'], ['1990-5-20', 0, 'female'], ['1990-1-25', 6, 'male'],
  ['1990-12-20', 11, 'female'], ['1995-3-5', 5, 'male'], ['2000-2-5', 12, 'male'],
  ['2001-8-15', 3, 'female'], ['2020-5-15', 7, 'male'], ['1985-7-1', 2, 'female'],
  ['1975-11-30', 9, 'male'], ['2010-6-1', 4, 'female'], ['1960-9-9', 8, 'male'],
];
const YEARS = [2026, 2027, 2028, 2029, 2030, 2031, 2032, 2033, 2034, 2035];

const out = { meta: { source: 'iztro@2.6.5', generated: 'probe', target: 'liunian' }, records: [] };
for (const [solar, ti, gender] of CASES) {
  const a = astro.bySolar(solar, ti, gender === 'male' ? '男' : '女', true, 'zh-CN');
  for (const y of YEARS) {
    const target = `${y}-06-01`;
    const h = a.horoscope(target);
    out.records.push({
      solar, timeIndex: ti, gender,
      target,
      iztro_lunar_birth: h.astrolabe.rawDates.lunarDate,
      yearly_index: h.yearly.index,
      yearly_palace_names: h.yearly.palaceNames,
      yearly_mutagen: h.yearly.mutagen,
      yearly_stem: h.yearly.heavenlyStem,
      yearly_branch: h.yearly.earthlyBranch,
      monthly_index: h.monthly.index,
      monthly_stem: h.monthly.heavenlyStem,
      monthly_branch: h.monthly.earthlyBranch,
      lunar_date: h.lunarDate,
    });
  }
}
// 输出路径按脚本自身位置推导：写死绝对路径（曾经是 D:/DeepSeek/紫薇斗数/...）换机器或换盘符
// 就会把金样本写到别处，而测试读的是固定位置——这种"看起来跑成功了"的失败最难发现。
// 注意本文件是 .cjs（CommonJS），没有 import.meta，只能用 __dirname。
const path = require('path');
fs.writeFileSync(path.join(__dirname, '..', 'ziwei_liunian_golden_raw.json'),
  JSON.stringify(out, null, 1), 'utf8');
console.log('records:', out.records.length);
console.log('sample:', JSON.stringify(out.records[0]).slice(0, 400));
