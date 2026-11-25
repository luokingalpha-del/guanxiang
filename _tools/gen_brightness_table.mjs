// 从 iztro 2.6.5（MIT）的数据文件生成 Python 亮度表字面量。
// 之所以用脚本生成而不是手抄：抄 20 行 × 12 格极易错位，而且错位无法肉眼发现。
// 生成后由 tests/test_ziwei_brightness.py 用"结构性质"再验一遍（太阳最亮在午、最暗在子；太阴相反），
// 这条性质不依赖任何一派的表，能抓住"寅起写成子起"这类整体偏移。
import fs from "node:fs";

const BASE = "_tools/iztro-oracle/node_modules/iztro/lib";
const src = fs.readFileSync(`${BASE}/data/stars.js`, "utf8");
const names = Object.fromEntries(
  [...fs.readFileSync(`${BASE}/i18n/locales/zh-CN/star.js`, "utf8").matchAll(/(\w+):\s*'([^']+)'/g)]
    .map((m) => [m[1], m[2]]),
);
const LVL = { miao: "庙", wang: "旺", de: "得", li: "利", ping: "平", bu: "不", xian: "陷" };
const ORDER = ["寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥", "子", "丑"];

const rows = [];
for (const m of src.matchAll(/(\w+):\s*\{\s*brightness:\s*\[([^\]]*)\]/g)) {
  const cells = m[2].split(",").map((s) => s.trim().replace(/['"]/g, ""));
  const chars = ORDER.map((_, i) => {
    const v = cells[i] ?? "";
    return v === "" ? "·" : LVL[v] ?? v;
  });
  rows.push({ name: names[m[1]] ?? m[1], chars: chars.join("") });
}

const MAJOR = ["紫微", "天机", "太阳", "武曲", "天同", "廉贞",
  "天府", "太阴", "贪狼", "巨门", "天相", "天梁", "七杀", "破军"];
const order = (list) => [...list].sort((a, b) => {
  const ia = rows.findIndex((r) => r.name === a);
  const ib = rows.findIndex((r) => r.name === b);
  return ia - ib;
});

const emit = (title, list) => {
  console.log(`# ${title}`);
  for (const name of order(list)) {
    const row = rows.find((r) => r.name === name);
    const blank = [...row.chars].map((c, i) => (c === "·" ? ORDER[i] : "")).filter(Boolean);
    console.log(
      `    "${name}": "${row.chars}",` + (blank.length ? `   # ${blank.join("")}宫无值` : ""),
    );
  }
};

console.log("# 星曜亮度表：7 档（庙旺得利平不陷），每星 12 格，**寅宫起**。");
console.log("# 来源：iztro 2.6.5（MIT）lib/data/stars.js，2026-07-20 抽取。");
console.log("# 「·」= 原始数据该宫无值：本盘不评，不补、不猜（详见 ruleset.brightness_note）。");
console.log("BRIGHTNESS = {");
emit("十四主星", MAJOR);
emit("辅星（iztro 有表的 6 颗）", ["文昌", "文曲", "火星", "铃星", "擎羊", "陀罗"]);
console.log("}");
console.log("");
console.log("# 本盘不评亮度的辅星：iztro 2.6.5 未提供这几颗的数据。");
console.log("# 宁可不评，也不拿别的流派的表补进来——补一格就是编一个事实。");
console.log("BRIGHTNESS_MISSING_AUX = (");
console.log('    "左辅", "右弼", "天魁", "天钺", "禄存", "天马", "地空", "地劫",');
console.log(")");
