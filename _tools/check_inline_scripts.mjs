/**
 * 自检小工具：把浏览器实测脚本里**下发到页面的内联 JS** 单独做语法解析。
 *
 * 为什么需要它：`node --check` 只检查文件本身的语法，模板字符串里的那段 JS
 * 在运行前不会被解析。一个拼错的引号不会在写脚本时暴露，只会在真跑时报
 * `SyntaxError`——而真跑往往已经是半小时之后、服务也起着的时候。
 *
 * 做法：抓脚本里所有反引号模板体，把 ${...} 插值替换成 null（那部分是 Node 侧求值，
 * 不属于浏览器脚本的语法），再交给 `vm.Script` 解析。只验证可解析，**不执行**；
 * 与真实页面的交互仍由 `browser_check_transits.mjs` 真跑覆盖。
 *
 * 用法：
 *   node _tools\check_inline_scripts.mjs [_tools\browser_check_transits.mjs ...]
 */

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const HERE = dirname(fileURLToPath(import.meta.url));
const targets = process.argv.slice(2);
// 显式传入的路径按**当前工作目录**解析（使用时通常站在仓库根），默认值按本文件位置
const files = (targets.length > 0
  ? targets.map((path) => resolve(path))
  : [resolve(HERE, "browser_check_transits.mjs")]);

let checked = 0;
let total = 0;
const problems = [];

for (const file of files) {
  const text = readFileSync(file, "utf8");
  for (const match of text.matchAll(/`([^`]*)`/g)) {
    const body = match[1];
    // 只挑看起来是 JS 语句的模板体；普通文案字符串没有 return/const
    if (!/\breturn\b|\bconst\b/.test(body)) continue;
    total += 1;
    const rendered = body.replace(/\$\{[^}]*\}/g, "null");
    try {
      new vm.Script(`(async () => {${rendered}})()`);
      checked += 1;
    } catch (error) {
      problems.push(`${file}\n${error.message}\n---\n${rendered.slice(0, 400)}`);
    }
  }
}

console.log(`内联片段：${checked}/${total} 可解析`);
if (problems.length > 0) {
  console.log("解析失败：\n" + problems.join("\n\n"));
  process.exitCode = 1;
}
