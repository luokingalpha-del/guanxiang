import { astro } from 'iztro';
import fs from 'node:fs';

const BRANCHES = ['子','丑','寅','卯','辰','巳','午','未','申','酉','戌','亥'];
const JU = { '水二局':2, '木三局':3, '金四局':4, '土五局':5, '火六局':6 };
const map = new Map();   // "ju:day" -> {branch, juName}
const samples = new Map();

// 遍历日期，直到覆盖全部 5x30 组合
const start = new Date(Date.UTC(1950,0,1));
const end   = new Date(Date.UTC(2040,0,1));
let calls = 0;
outer:
for (let d = new Date(start); d < end; d.setUTCDate(d.getUTCDate()+1)) {
  const ds = `${d.getUTCFullYear()}-${d.getUTCMonth()+1}-${d.getUTCDate()}`;
  for (const ti of [0, 6, 12]) {
    let a;
    try { a = astro.bySolar(ds, ti, '男', true, 'zh-CN'); } catch (e) { continue; }
    calls++;
    const ju = JU[a.fiveElementsClass];
    const day = a.rawDates.lunarDate.lunarDay;
    const key = `${ju}:${day}`;
    if (!ju) continue;
    const ziweiPalace = a.palaces.find(p => p.majorStars.some(s => s.name === '紫微'));
    if (!ziweiPalace) continue;
    const branch = ziweiPalace.earthlyBranch;
    if (!map.has(key)) {
      map.set(key, { ju, day, branch, branchIdx: BRANCHES.indexOf(branch),
                     palaceIdx: ziweiPalace.index, juName: a.fiveElementsClass });
    }
    if (map.size === 150) break outer;
  }
}
fs.writeFileSync('ziwei_table.json', JSON.stringify({
  total: map.size,
  calls,
  entries: [...map.values()].sort((x,y)=> x.ju - y.ju || x.day - y.day),
}, null, 0));
console.log(`covered ${map.size}/150 combos with ${calls} iztro calls`);
for (let ju=2; ju<=6; ju++) {
  const row = [];
  for (let day=1; day<=30; day++) {
    const e = map.get(`${ju}:${day}`);
    row.push(e ? e.branch : '?');
  }
  console.log(`局${ju}: ${row.join('')}`);
}
