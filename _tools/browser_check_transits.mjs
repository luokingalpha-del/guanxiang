/**
 * 行运位置层页面（`/transits`）的浏览器实测。
 *
 * 为什么这一页必须真的打开看，而不是只跑 pytest：
 * 这一层的产品风险不在算法（引擎有 `tests/test_astro_transits.py`），而在**界面把边界说糊**——
 * 位置层被读成"今年会发生什么"、`unknown` 相位被悄悄当成入相、时区退化警告被折叠进说明里。
 * 这三件事只有把页面渲染出来、把 DOM 数一遍才能发现。
 *
 * 断言的是七件事：
 * 1. 页面真的渲染出结果表（不是只有标题和说明文字）；
 * 2. 慢行星的行数与接口一致（顺序也要对得上——顺序就是接口给的顺序）；
 * 3. `ruleset.not_computed` 至少 3 条都显示（逐条比对接口给的原文）；
 * 4. `unknown` 相位有明确标记，且**没有**被写成"入相"；
 * 5. `warnings` 单独成块，条数与接口一致；时区口径与接口一致（P3 修掉根因后不再是退化路径）；
 * 6. `ruleset` 15 键全部显示；
 * 7. 禁用词零出现（这三个词的共同点是宣称核过原书，我们一条都没核）。
 *
 * 就绪条件**不拿静态标题当信号**（P1 踩过：标题先出现、数据还在 fetch，四条断言全假红）。
 * 这里等的是"结果表里出现的行数等于接口返回的行数"。
 *
 * 用法（WEB 与 API 都要在跑）：
 *   D:\nodejs\node.exe _tools\browser_check_transits.mjs
 */

import { spawn } from "node:child_process";
import { mkdirSync, readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { captureBook, monitorBook, setBookWidth } from "./browser_check_report.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const PROFILE = resolve(HERE, "_scratch", `p5-transits-${process.pid}`);
const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const APP = process.argv[2] ?? process.env.WEB_APP ?? "http://127.0.0.1:3000/transits";
const API = process.env.API_BASE ?? "http://127.0.0.1:8000";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** 与 docs/22、docs/56 同一口径：一条影印原文都没核过，这三个词不许出现。 */
const BANNED_WORDS = ["典籍原文", "古籍记载", "有据可查"];

/** 填进表单的那组出生信息与时刻。固定值 = 可复现；这里不是任何真实用户的数据。 */
const BIRTH = {
  birth_date: "1990-05-20", hour: 14, minute: 30,
  time_precision: "L0", gender: "male", calendar_type: "solar",
};
const WHEN = "2026-03-01 12:00";

let passed = 0;
const failures = [];
function record(name, okay, extra = "") {
  if (okay) { passed += 1; console.log("  ✓", name, extra ? `· ${extra}` : ""); }
  else { failures.push(name); console.log("  ✗", name, extra ? `· ${extra}` : ""); }
}

class Cdp {
  constructor(ws) {
    this.ws = ws;
    this.id = 0;
    this.pending = new Map();
    ws.addEventListener("message", (event) => {
      const message = JSON.parse(event.data);
      if (message.id && this.pending.has(message.id)) {
        const { resolve: done, reject } = this.pending.get(message.id);
        this.pending.delete(message.id);
        if (message.error) reject(new Error(JSON.stringify(message.error)));
        else done(message.result);
      }
    });
  }
  send(method, params = {}) {
    const id = ++this.id;
    this.ws.send(JSON.stringify({ id, method, params }));
    return new Promise((done, reject) => this.pending.set(id, { resolve: done, reject }));
  }
  async eval(expression) {
    const result = await this.send("Runtime.evaluate", {
      expression: `(async () => { ${expression} })()`, awaitPromise: true, returnByValue: true,
    });
    if (result.exceptionDetails) throw new Error(JSON.stringify(result.exceptionDetails.text));
    return result.result?.value;
  }
}

/**
 * 给 React 的受控输入赋值。
 *
 * 直接 `el.value = x` 不行：React 在自己的 value setter 上记了"上一次的值"，
 * 直接赋值会把它的记录一起改掉，于是 onChange 认为没变、state 不更新——
 * 页面看起来填好了，提交时发出去的却是空的。所以走原型上的原生 setter，
 * 再派发 input/change 事件，让它走正常的合成事件路径。
 */
async function setField(cdp, selector, value, kind = "input") {
  const proto = kind === "select" ? "HTMLSelectElement" : "HTMLInputElement";
  const event = kind === "select" ? "change" : "input";
  return cdp.eval(`
    const el = document.querySelector(${JSON.stringify(selector)});
    if (!el) return "missing";
    const setter = Object.getOwnPropertyDescriptor(window.${proto}.prototype, "value").set;
    setter.call(el, ${JSON.stringify(value)});
    el.dispatchEvent(new Event(${JSON.stringify(event)}, { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    return el.value === ${JSON.stringify(value)} ? "ok" : "mismatch:" + el.value;
  `);
}

/** 下拉里第一个非空选项（省/市/区县三级的名字由后端区划树给）。 */
async function firstOption(cdp, label) {
  return cdp.eval(`
    const selector = "select[aria-label=" + ${JSON.stringify(JSON.stringify(label))} + "]";
    const el = document.querySelector(selector);
    if (!el) return "";
    const option = [...el.options].find((item) => item.value);
    return option ? option.value : "";
  `);
}

async function waitForOptions(cdp, label, timeoutMs = 15000) {
  const selector = "select[aria-label=" + JSON.stringify(label) + "]";
  for (let waited = 0; waited < timeoutMs; waited += 250) {
    const count = await cdp.eval(`
      const el = document.querySelector(${JSON.stringify(selector)});
      return el ? el.options.length : 0;
    `);
    if (count > 1) return true;
    await sleep(250);
  }
  return false;
}

async function main() {
  mkdirSync(PROFILE, { recursive: true });

  const chrome = spawn(CHROME, [
    "--headless=new", "--remote-debugging-port=0", `--user-data-dir=${PROFILE}`,
    "--no-first-run", "--no-default-browser-check", "--disable-gpu", "--hide-scrollbars",
    "--window-size=1440,1800", "about:blank",
  ], { stdio: "ignore" });
  const stop = () => { try { chrome.kill(); } catch { /* 已退出 */ } };
  process.on("exit", stop);

  let ws;
  try {
    let port;
    for (let i = 0; i < 80; i++) {
      try {
        port = Number(readFileSync(resolve(PROFILE, "DevToolsActivePort"), "utf8").split(/\r?\n/)[0]);
        if (port > 0) break;
      } catch { /* Chrome 正在启动 */ }
      if (chrome.exitCode !== null) throw new Error("Chrome 启动失败");
      await sleep(250);
    }
    if (!port) throw new Error("Chrome 调试端口未就绪");
    const target = await (async () => {
      const r = await fetch(`http://127.0.0.1:${port}/json/new?${encodeURIComponent(APP)}`,
        { method: "PUT" });
      return r.ok ? await r.json() : null;
    })();
    ws = new WebSocket(target?.webSocketDebuggerUrl);
    await new Promise((done, reject) => {
      ws.addEventListener("open", done, { once: true });
      ws.addEventListener("error", reject, { once: true });
    });
    const cdp = new Cdp(ws);
    await cdp.send("Page.enable");
    const monitor = await monitorBook(ws, cdp);
    await setBookWidth(cdp, 1440);
    await cdp.send("Page.navigate", { url: APP });

    // ── 等表单（区划树取回来才算填得动），**不是**等标题 ────────────────
    const formReady = await (async () => {
      for (let i = 0; i < 60; i += 1) {
        const ok = await cdp.eval(`
          const form = document.querySelector('#inputs form');
          const ready = (node) => node && Object.keys(node).some(key => key.startsWith('__reactProps$'));
          return ['#birth-date-transits', '#birth-time-transits', 'input[data-field="when"]', 'button[type="submit"]']
            .every(selector => ready(form?.querySelector(selector)));
        `);
        if (ok) return true;
        await sleep(250);
      }
      return false;
    })();
    record("表单渲染完成", formReady);
    if (!formReady) throw new Error("表单没出现，后面的断言没有意义");

    // ── 填表单：日期 / 时刻 / 性别 / 出生地三级 / 行运时刻 ──────────────
    const dateSet = await setField(cdp, '#birth-date-transits', BIRTH.birth_date);
    const timeSet = await setField(cdp, '#birth-time-transits', "14:30");
    const genderClicked = await cdp.eval(`
      const button = [...document.querySelectorAll("button")]
        .find((item) => item.textContent.trim() === "男");
      if (!button) return false;
      button.click();
      return true;
    `);

    const province = await (async () => {
      if (!(await waitForOptions(cdp, "省"))) return "";
      const name = await firstOption(cdp, "省");
      if (name) await setField(cdp, 'select[aria-label="省"]', name, "select");
      return name;
    })();
    const city = await (async () => {
      if (!province || !(await waitForOptions(cdp, "市"))) return "";
      const name = await firstOption(cdp, "市");
      if (name) await setField(cdp, 'select[aria-label="市"]', name, "select");
      return name;
    })();
    const county = await (async () => {
      if (!city || !(await waitForOptions(cdp, "区县"))) return "";
      const name = await firstOption(cdp, "区县");
      if (name) await setField(cdp, 'select[aria-label="区县"]', name, "select");
      return name;
    })();
    const whenSet = await setField(cdp, 'input[data-field="when"]', WHEN);
    await sleep(200);

    // PlacePicker 提交的出生地就是这样空格连起来的（省 市 区县）
    const birthplace = [province, city, county].filter(Boolean).join(" ");
    record("出生信息填写", Boolean(province) && dateSet === "ok" && timeSet === "ok"
      && whenSet === "ok" && genderClicked, birthplace || "（没选到出生地）");
    if (!birthplace) throw new Error("没选到出生地，接口对不上，后面的比对没有意义");

    // ── 先问后端要一份"真值"，后面逐项比对 ─────────────────────────────
    const expectedResponse = await fetch(`${API}/api/astro/transits`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ slots: { ...BIRTH, birthplace }, when: WHEN }),
    });
    if (!expectedResponse.ok) {
      throw new Error(`接口本身没通过（HTTP ${expectedResponse.status}）：`
        + `${(await expectedResponse.text()).slice(0, 300)}`);
    }
    const expected = await expectedResponse.json();
    const expectedUnknown = expected.aspects.filter((row) => row.phase === "unknown").length;

    // ── 提交 ──────────────────────────────────────────────────────────
    const submitted = await cdp.eval(`
      const button = document.querySelector('#inputs form button[type="submit"]');
      if (!button || button.disabled) return { ok: false, disabled: Boolean(button?.disabled) };
      button.click();
      return { ok: true };
    `);
    record("提交按钮可用并已点击", submitted?.ok === true,
      submitted?.ok ? "" : `disabled=${submitted?.disabled}`);

    // ── 就绪：结果表的行数追上接口返回的行数 ──────────────────────────
    const want = expected.planets.length;
    let rowCount = 0;
    for (let i = 0; i < 80; i += 1) {
      rowCount = await cdp.eval(
        `return document.querySelectorAll('[data-block="planets"] tbody tr').length;`);
      if (rowCount >= want) break;
      await sleep(250);
    }
    const pageError = await cdp.eval(`
      const node = document.querySelector('[data-block="error"]');
      return node ? node.textContent.trim() : "";
    `);
    record("页面渲染出结果表（行数与接口一致后才算就绪）", rowCount === want,
      `${rowCount}/${want}${pageError ? ` · 页面报错：${pageError}` : ""}`);
    if (rowCount !== want) throw new Error(`结果没出来：${pageError || "超时"}`);

    const data = await cdp.eval(`
      const text = document.body.innerText;
      const planetRows = [...document.querySelectorAll('[data-block="planets"] tbody tr')]
        .map((tr) => [...tr.children].map((td) => td.textContent.trim()));
      const aspectRows = document.querySelectorAll('[data-block="aspects"] tbody tr').length;
      const phaseCells = [...document.querySelectorAll('[data-block="aspects"] [data-phase]')];
      const unknownCells = phaseCells
        .filter((el) => el.dataset.phase === "unknown")
        .map((el) => el.textContent.trim());
      const notComputed = [...document.querySelectorAll('[data-not-computed]')]
        .map((el) => el.textContent.trim());
      const warnings = [...document.querySelectorAll('[data-warning]')]
        .map((el) => el.textContent.trim());
      const rulesetKeys = [...document.querySelectorAll('[data-ruleset-key]')]
        .map((el) => el.dataset.rulesetKey);
      const banned = ${JSON.stringify(BANNED_WORDS)}.filter((word) => text.includes(word));
      const orbs = [...document.querySelectorAll('[data-block="aspects"] tbody tr')]
        .map((tr) => parseFloat(tr.children[3]?.textContent ?? ""))
        .filter((value) => Number.isFinite(value));
      return { planetRows, aspectRows, unknownCells, notComputed, warnings,
               rulesetKeys, banned, orbs, text };
    `);

    // ① 行星表：数量与名字顺序都要对得上接口
    const pagePlanets = data.planetRows.map((row) => row[0]);
    record("慢行星行数与接口一致", data.planetRows.length === expected.planets.length,
      `${data.planetRows.length}/${expected.planets.length}`);
    record("慢行星名称与顺序与接口一致",
      JSON.stringify(pagePlanets) === JSON.stringify(expected.planets.map((row) => row.name)),
      pagePlanets.join("／"));

    // ② 相位表行数
    record("相位表行数与接口一致", data.aspectRows === expected.aspects.length,
      `${data.aspectRows}/${expected.aspects.length}`);

    // ③ not_computed 全条都在（至少 3 条，且逐字与接口一致）
    const expectedNotComputed = expected.ruleset.not_computed;
    const missing = expectedNotComputed.filter((item) => !data.notComputed.includes(item));
    record("边界清单条数与接口一致", data.notComputed.length === expectedNotComputed.length,
      `${data.notComputed.length}/${expectedNotComputed.length}`);
    record("边界清单至少 3 条且逐条原文在页面上",
      expectedNotComputed.length >= 3 && missing.length === 0, missing.join(" | "));

    // ④ unknown 相位：数量对得上、标的是「不判方向」、没有被写成入相
    record("unknown 相位有标记且数量与接口一致",
      data.unknownCells.length === expectedUnknown,
      `${data.unknownCells.length}/${expectedUnknown}`);
    record("unknown 相位标的是「不判方向」、没有冒充入相/出相",
      data.unknownCells.every((text) => text.includes("不判") && !text.includes("入相")
        && !text.includes("出相")),
      data.unknownCells.join(" | ") || "（本例接口里没有 unknown 行，机制由下列图例与单元测试守着）");
    record("页面写明了「不判方向」的依据", data.text.includes("判不出方向"));

    // ⑤ warnings 单独一层
    record("warnings 块条数与接口一致", data.warnings.length === expected.warnings.length,
      `${data.warnings.length}/${expected.warnings.length}`);
    // 时区：P3 之前本命盘的 input 不带 IANA 区名，行运只能沿用出生偏移，
    // 于是"可能差 1 小时"那条警告对大陆出生地**常驻**（而且偏移确实是错的）。
    // 现在 input 带上区名、按行运日期重新解偏移，本例（北京 1990 出生 → 行运 2026-03-01）
    // 的实际口径是 +480、UT 04:00。所以这里反过来守两件事：
    //   ① 页面印出了与接口一致的时区来源与偏移；② 不再出现退化警告（出现就说明根因又回去了）。
    const tzOffset = expected.when.tz_offset_minutes;
    const tzSource = expected.when.tz_source;
    record("页面印出与接口一致的时区来源与偏移",
      data.text.includes(String(tzOffset)) || data.text.includes(`+${tzOffset}`),
      `接口 ${tzSource}/${tzOffset}`);
    record("修好时区根因后不再出现退化警告",
      !data.text.includes("可能差 1 小时"),
      data.text.includes("可能差 1 小时") ? "页面仍出现「可能差 1 小时」" : "无");

    // ⑥ ruleset 15 键
    record("ruleset 15 键全部显示",
      data.rulesetKeys.length === Object.keys(expected.ruleset).length
        && data.rulesetKeys.length === 15,
      `${data.rulesetKeys.length} 键`);

    // ⑦ 相位表可按容许度排序（默认紧→松，切换后松→紧）
    const ascending = data.orbs.every((value, index) => index === 0 || value >= data.orbs[index - 1]);
    record("相位表默认按容许度紧→松", ascending, data.orbs.slice(0, 5).join(","));
    await cdp.eval(`
      const button = document.querySelector('[data-sort-dir]');
      if (button) button.click();
      return true;
    `);
    await sleep(300);
    const after = await cdp.eval(`
      return [...document.querySelectorAll('[data-block="aspects"] tbody tr')]
        .map((tr) => parseFloat(tr.children[3]?.textContent ?? ""))
        .filter((value) => Number.isFinite(value));
    `);
    const descending = after.every((value, index) => index === 0 || value <= after[index - 1]);
    record("切换后按容许度松→紧", descending && after.length === data.orbs.length,
      after.slice(0, 5).join(","));

    // ⑧ 页面把"只答位置"说清楚了 + 禁用词零出现
    record("页首写了「不预测事件」", data.text.includes("不预测事件"));
    record("无禁用词", data.banned.length === 0, data.banned.join(","));

    // ── 整页截图 ─────────────────────────────────────────────────────
    if (process.env.BOOK_AUDIT_MODE !== "development") {
      await captureBook(cdp, "transits", monitor, record);
    }
    record("浏览器 console 0 error", monitor.errors.length === 0, String(monitor.errors.length));
    record("React 重复 key 0", monitor.duplicateKeys === 0, String(monitor.duplicateKeys));

    console.log(`\n${passed}/${passed + failures.length} 通过`);
    if (failures.length > 0) {
      console.log("失败：", failures.join(" | "));
      process.exitCode = 1;
    }
  } finally {
    if (ws) ws.close();
    stop();
  }
}

main().catch((error) => {
  console.error("行运页面实测失败：", error);
  process.exitCode = 1;
});
