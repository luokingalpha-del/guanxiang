const { astro } = require('iztro');
const ZHI = ['寅','卯','辰','巳','午','未','申','酉','戌','亥','子','丑'];
const cases = [
  ['1990-5-20', 7, '未时'],
  ['1990-5-20', 0, '早子'],
  ['1990-5-20', 5, '巳时'],
  ['1990-5-20', 10, '戌时'],
  ['1990-3-20', 7, '二月未时'],
  ['1990-8-20', 7, '七月未时'],
  ['1990-12-20', 7, '冬月未时'],
  ['1991-5-20', 7, '另一年未时'],
];
for (const [d, ti, tag] of cases) {
  const a = astro.bySolar(d, ti, 'male', true, 'zh-CN');
  const h = a.horoscope('2026-02-20');
  console.log(tag.padEnd(14), 'dayin=', a.rawDates?.lunarDate ? JSON.stringify(a.rawDates.lunarDate).slice(0,60) : '?', '| soul=', a.palaces?.[a.soulIndex]?.earthlyBranch, '| 斗君(正月)=', h.monthly.index, ZHI[h.monthly.index]);
}
