/**
 * 可复现检查：出生时刻 ↔ 时辰 的互斥规则。
 *
 * 为什么单独跑：这条规则错了**不会报错**，只会安静地少算一柱。
 * 实测踩到：填了 06:30、又点过「时辰未知」→ 排盘按 L3 走三柱，
 * 界面上那个灰掉的时间看起来仍像"已填好"，用户以为算了时柱。
 *
 * 用法：node _tools/check_birth.mjs
 * 退出码 0 = 全部不变式成立。
 */
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

const require = createRequire(import.meta.url);
const outDir = "_tools/tsout_birth";

execFileSync(
  process.execPath,
  ["web/node_modules/typescript/bin/tsc", "web/lib/birth.ts",
   "--outDir", outDir, "--module", "commonjs", "--target", "es2020",
   "--moduleResolution", "node", "--skipLibCheck"],
  { stdio: "inherit" },
);

// tsc 会保留目录结构：web/lib/birth.js → _tools/tsout_birth/birth.js
const birth = require(path.resolve(outDir, "birth.js"));

let failed = 0;
const check = (name, condition, detail = "") => {
  if (condition) {
    console.log(`  ✓ ${name}`);
  } else {
    failed += 1;
    console.log(`  ✗ ${name}${detail ? ` — ${detail}` : ""}`);
  }
};

const base = birth.birthEmpty();

console.log("1. 填了时刻就以时刻为准（自动关掉「时辰未知」）");
const typed = birth.withTime({ ...base, unknownHour: true, time: "" }, "06:30");
check("unknownHour 被关掉", typed.unknownHour === false);
check("time 保留 06:30", typed.time === "06:30");
check("slots 走 L0 并带上小时", birth.birthSlots(typed).time_precision === "L0"
      && birth.birthSlots(typed).hour === 6);
check("算得上巳时那一柱（不再报缺时刻）", !birth.birthMissing(typed).includes("出生时刻"));

console.log("2. 点「时辰未知」清空残值，不留 06:30 挂着");
const unknown = birth.withUnknownHour({ ...base, time: "06:30" });
check("unknownHour 置真", unknown.unknownHour === true);
check("time 被清空", unknown.time === "");
check("slots 走 L3 且不给小时", birth.birthSlots(unknown).time_precision === "L3"
      && birth.birthSlots(unknown).hour === null);

console.log("3. 再点回来是：未知 → 已知，不要凭空填一个时间");
const back = birth.withUnknownHour(unknown);
check("unknownHour 置假", back.unknownHour === false);
check("time 仍为空（等用户填）", back.time === "");
check("此时算缺时刻，而不是偷偷按 00:00 排", birth.birthMissing(back).includes("出生时刻"));
check("slots 仍走 L3（空时刻绝不冒充 00:00）",
      birth.birthSlots(back).time_precision === "L3" && birth.birthSlots(back).hour === null);

console.log("4. 退格删空时刻 = 回到未知态");
const cleared = birth.withTime({ ...base, time: "06:30", unknownHour: false }, "");
check("unknownHour 自动置真", cleared.unknownHour === true);
check("仍是缺时刻状态（不会假装已知）", birth.birthMissing(cleared).includes("出生时刻"));

console.log("5. 时刻格式不合法时也不放过");
const bad = { ...base, time: "6:30", unknownHour: false };
check("6:30 不算有效时刻", birth.birthMissing(bad).includes("出生时刻"));
check("slots 退回 L3", birth.birthSlots(bad).time_precision === "L3");

console.log("6. 完整输入 → 可提交且四柱齐全");
const full = { ...base, date: "1997-09-09", time: "06:30", gender: "male", city: "北京" };
check("birthReady", birth.birthReady(full) === true);
check("缺项为空", birth.birthMissing(full).length === 0);

console.log(failed === 0 ? "\n全部不变式成立" : `\n${failed} 条不成立`);
process.exit(failed === 0 ? 0 : 1);
