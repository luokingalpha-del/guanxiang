const { astro } = require('iztro');
const a = astro.bySolar('1990-5-20', 7, 'male', true, 'zh-CN');
const h = a.horoscope('2026-11-23');
console.log('--top keys--', Object.keys(h));
console.log('--yearly--', JSON.stringify(h.yearly, null, 1).slice(0, 1600));
console.log('--decadal keys--', Object.keys(h.decadal));
console.log('--decadal--', JSON.stringify({range: h.decadal.range, names: h.decadal.palaceNames, h: h.decadal.heavenlyStem, e: h.decadal.earthlyBranch}).slice(0,400));
console.log('--age--', JSON.stringify(h.age));
console.log('--ageIdx--', JSON.stringify(h.age?.index));
