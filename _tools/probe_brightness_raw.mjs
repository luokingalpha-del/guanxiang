// 精确列出 iztro 亮度表的每个格（含空格），供"要不要照抄"这个判断用。
import fs from "node:fs";

const BASE = "_tools/iztro-oracle/node_modules/iztro/lib";
const src = fs.readFileSync(`${BASE}/data/stars.js`, "utf8");
const names = Object.fromEntries(
  [...fs.readFileSync(`${BASE}/i18n/locales/zh-CN/star.js`, "utf8").matchAll(/(\w+):\s*'([^']+)'/g)]
    .map((m) => [m[1], m[2]]),
);
const LVL = { miao: "庙", wang: "旺", de: "得", li: "利", ping: "平", bu: "不", xian: "陷" };
const ORDER = ["寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥", "子", "丑"];

for (const m of src.matchAll(/(\w+):\s*\{\s*brightness:\s*\[([^\]]*)\]/g)) {
  const cells = m[2].split(",").map((s) => s.trim().replace(/['"]/g, ""));
  const pairs = ORDER.map((z, i) => {
    const v = cells[i] ?? "";
    return `${z}:${v === "" ? "·" : LVL[v] ?? v}`;
  });
  const blanks = pairs.filter((p) => p.endsWith("·")).map((p) => p.split(":")[0]);
  console.log(
    `${(names[m[1]] ?? m[1]).padEnd(4, "　")} ${String(cells.length).padStart(2)}格 `
    + pairs.join(" ")
    + (blanks.length ? `   ← 空白宫：${blanks.join("")}` : ""),
  );
}
