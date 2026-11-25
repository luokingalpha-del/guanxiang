import { astro } from 'iztro';
import fs from 'node:fs';

const B = ['子','丑','寅','卯','辰','巳','午','未','申','酉','戌','亥'];

function pick(a) {
  const soul = a.palaces.find(p => p.name === '命宫');
  const body = a.palaces.find(p => p.isBodyPalace);
  return {
    input: { date: a.solarDate, timeIndex: a.rawDates ? undefined : undefined },
    chineseDate: a.chineseDate.split(' '),
    lunar: a.rawDates.lunarDate,
    timeRange: a.timeRange,
    soulBranch: a.earthlyBranchOfSoulPalace,
    bodyBranch: a.earthlyBranchOfBodyPalace,
    fiveElements: a.fiveElementsClass,
    soulStar: a.soul,
    bodyStar: a.body,
    palaces: a.palaces.map(p => ({
      index: p.index,
      name: p.name,
      stem: p.heavenlyStem,
      branch: p.earthlyBranch,
      isBodyPalace: p.isBodyPalace,
      isOriginalPalace: p.isOriginalPalace,
      majors: p.majorStars.map(s => ({ name: s.name, brightness: s.brightness ?? '', mutagen: s.mutagen ?? '' })),
      minors: p.minorStars.map(s => ({ name: s.name, brightness: s.brightness ?? '', mutagen: s.mutagen ?? '' })),
      decadal: { range: p.decadal.range, stem: p.decadal.heavenlyStem, branch: p.decadal.earthlyBranch },
    })),
  };
}

const cases = [];
const seen = new Set();

function add(dateStr, timeIndex, gender, fixLeap = true, tag = '') {
  const key = `${dateStr}|${timeIndex}|${gender}|${fixLeap}`;
  if (seen.has(key)) return;
  let a;
  try { a = astro.bySolar(dateStr, timeIndex, gender, fixLeap, 'zh-CN'); } catch (e) { return; }
  seen.add(key);
  const rec = pick(a);
  rec.input = { solarDate: dateStr, timeIndex, gender, fixLeap, tag };
  cases.push(rec);
}

// 1) 覆盖全部 13 个时辰索引 x 两种性别
for (let ti = 0; ti <= 12; ti++) {
  add('1990-5-20', ti, '男', true, 'timeindex-male');
  add('1987-1-30', ti, '女', true, 'timeindex-female');
}
// 2) 立春 / 春节边界（紫微用农历正月初一换年，八字用立春，二者会分歧）
for (const d of ['1990-1-26','1990-1-27','1990-1-28','1990-2-3','1990-2-4','1990-2-5','2000-2-4','2000-2-5','2024-2-3','2024-2-4','2024-2-10']) {
  add(d, 6, '男', true, 'year-boundary');
  add(d, 0, '女', true, 'year-boundary');
}
// 3) 闰月（2020 闰四月 / 2023 闰二月 / 2025 闰六月 / 2017 闰六月）
for (const d of ['2020-5-23','2020-6-10','2020-6-20','2023-3-22','2023-4-5','2025-7-25','2025-8-10','2017-7-23','2017-8-5']) {
  add(d, 6, '男', true, 'leap-month');
  add(d, 6, '男', false, 'leap-month-nofix');
  add(d, 11, '女', true, 'leap-month');
}
// 4) 随机（确定性步进）扩样：覆盖五行局与紫微星落宫
let t = 0;
for (let i = 0; i < 400 && cases.length < 130; i++) {
  const base = Date.UTC(1950, 0, 1) + (i * 613 + 37) * 86400000;
  const dt = new Date(base);
  const ds = `${dt.getUTCFullYear()}-${dt.getUTCMonth()+1}-${dt.getUTCDate()}`;
  add(ds, t % 13, (i % 2 === 0) ? '男' : '女', true, 'spread');
  t += 7;
}

const juSet = new Set(cases.map(c => c.fiveElements));
const ziweiSet = new Set(cases.map(c => {
  const p = c.palaces.find(x => x.majors.some(s => s.name === '紫微'));
  return p ? p.branch : '?';
}));
fs.writeFileSync('ziwei_golden.json', JSON.stringify({ cases }, null, 0));
console.log(`cases=${cases.length}`);
console.log(`五行局覆盖=${[...juSet].join(',')} (${juSet.size}/5)`);
console.log(`紫微落宫覆盖=${ziweiSet.size}/12`);
console.log(`时辰索引覆盖=${new Set(cases.map(c=>c.input.timeIndex)).size}/13`);
