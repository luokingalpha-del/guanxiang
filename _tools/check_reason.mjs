/**
 * 可复现检查：依据段的「层 → 点」解析。
 *
 * 为什么单独跑：分点排版出错时，用户看到的只是一大片字，
 * 看不出是模型没分点、还是前端把分点拆塌了。这里把两者分开验。
 *
 * 用法：node _tools/check_reason.mjs [样本文件]
 * 默认样本是 _tools/last_reason.md（由 _tools/probe_depth.py 落盘的真实输出）。
 */
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);

execFileSync(
  process.execPath,
  ["web/node_modules/typescript/bin/tsc", "web/lib/reason.ts",
   "--outDir", "_tools/tsout", "--module", "commonjs", "--target", "es2020"],
  { stdio: "inherit" },
);

const { parseReason } = require("./tsout/reason.js");

const failures = [];
const check = (name, condition, detail) => {
  if (!condition) failures.push(`${name}：${detail}`);
};

const samplePath = process.argv[2] ?? "_tools/last_reason.md";
const sample = fs.existsSync(samplePath) ? fs.readFileSync(samplePath, "utf8") : "";
const blocks = parseReason(sample);

if (sample) {
  console.log(`样本：${samplePath}（${sample.length} 字）`);
  console.log(`层：${blocks.map((b) => b.heading || "(无标题)").join(" / ")}`);
  console.log(`每层点数：${blocks.map((b) => `${b.heading}=${b.items.length}`).join(" ")}`);
  check("真实样本分成四层", blocks.length === 4, `实际 ${blocks.length} 层`);
  check("每层至少两点", blocks.every((b) => b.items.length >= 2),
        blocks.map((b) => `${b.heading}=${b.items.length}`).join(" "));
  check("没有空标题", blocks.every((b) => b.heading.length > 0), "出现了无标题块");
} else {
  console.log(`样本不存在（${samplePath}），只跑合成用例`);
}

// ① 整段兜底：模型不听话写成一整段时，按句号拆开，而不是原样堆着
const prose = "**结构**。甲木身弱，扛不住耗泄。月令酉金正官，取正官格。" +
              "**机制**。官星当令所以先承压。正官给的是外部框架。";
const fallback = parseReason(prose);
check("整段能拆开", fallback.length === 2 && fallback[0].items.length === 2,
      JSON.stringify(fallback.map((b) => b.items.length)));

// ② 拆不开就不硬切：一句话没标点 → 一条
const one = parseReason("只有一句话没有标点");
check("拆不开时保持一条", one[0].items.length === 1, `实际 ${one[0].items.length}`);

// ③ 空输入不许炸
check("空串安全", parseReason("").length === 1, "空串应返回一个空块");

// ④ 星号标题不许被当成分点删除
const starred = parseReason("**时间**\n- 2026 年 7 月中到 9 月中火土最旺\n- 11 月中水气回来");
check("分点去掉的是列表符，不是正文", starred[0].items[1].startsWith("11 月中"),
      starred[0].items[1]);

if (failures.length > 0) {
  console.error("失败：\n" + failures.map((f) => ` - ${f}`).join("\n"));
  process.exit(1);
}
console.log("全部通过");
