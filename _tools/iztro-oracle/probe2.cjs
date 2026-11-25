const { astro } = require('iztro');
const a = astro.bySolar('1990-5-20', 7, 'male', true, 'zh-CN');
const dates = ['2026-02-20','2026-03-20','2026-04-20','2026-05-20','2026-06-20','2026-07-20','2026-08-20','2026-09-20','2026-10-20','2026-11-20','2026-12-20','2027-01-20'];
for (const d of dates) {
  const h = a.horoscope(d);
  console.log(d, '| lunar=', JSON.stringify(h.lunarDate), '| yearlyIdx=', h.yearly.index, '| monthlyIdx=', h.monthly.index, '| monthlyStemBranch=', h.monthly.heavenlyStem+h.monthly.earthlyBranch);
}
