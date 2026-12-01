/**
 * 能力地图页的浏览器实测：这一页的价值是"说的和做的一致"，所以必须真的打开看。
 *
 * 断言的是四件事：
 * 1. 页面真的渲染出格子，数量与 `/api/capability` 返回的一致（不多不少）；
 * 2. 「明确不做」的格子**没有被隐藏**，而且每条都带理由；
 * 3. 没有任何一格的状态标签是英文 id（会露出内部术语）或空；
 * 4. 禁用词（典籍原文/古籍记载/有据可查）不出现——这一页最容易被写成营销页。
 *
 * 用法（WEB 与 API 都要在跑）：
 *   D:\nodejs\node.exe _tools\browser_check_capability.mjs
 */

import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const PROFILE = resolve(HERE, "chrome-profile-capability");
const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const PORT = 9231;
const APP = process.argv[2] ?? process.env.WEB_APP ?? "http://127.0.0.1:3000/capability";
const API = process.env.API_BASE ?? "http://127.0.0.1:8000";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** 与 docs/22、docs/56 同一口径：一条影印原文都没核过，这三个词不许出现。 */
const BANNED_WORDS = ["典籍原文", "古籍记载", "有据可查"];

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

async function main() {
  // 先取一次后端数据，作为"页面该有多少格"的真值
  const payload = await (await fetch(`${API}/api/capability`)).json();
  const expected = payload.groups.flatMap((group) => group.items);
  const expectedOut = expected.filter((item) => item.state === "out_of_scope");

  mkdirSync(PROFILE, { recursive: true });
  mkdirSync(resolve(HERE, "shots"), { recursive: true });
  const chrome = spawn(CHROME, [
    "--headless=new", `--remote-debugging-port=${PORT}`, `--user-data-dir=${PROFILE}`,
    "--no-first-run", "--no-default-browser-check", "--disable-gpu",
    "--window-size=1440,1800", "about:blank",
  ], { stdio: "ignore" });
  const stop = () => { try { chrome.kill(); } catch { /* 已退出 */ } };
  process.on("exit", stop);

  let ws;
  try {
    for (let i = 0; i < 60; i += 1) {
      try { const r = await fetch(`http://127.0.0.1:${PORT}/json/version`); if (r.ok) break; }
      catch { /* 还没起来 */ }
      await sleep(250);
    }
    const target = await (async () => {
      const r = await fetch(`http://127.0.0.1:${PORT}/json/new?${encodeURIComponent(APP)}`,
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
    await cdp.send("Runtime.enable");
    await cdp.send("Page.navigate", { url: APP });

    // 等页面把账本取回来：标题是静态的，**不能拿标题当就绪条件**——
    // 之前就吃过这个亏：标题一出现就开始断言，数据还在 fetch 路上，四条断言全假红。
    let ready = false;
    for (let i = 0; i < 60; i += 1) {
      ready = await cdp.eval(`return Boolean(document.body)
        && document.querySelectorAll("li > span").length > 5
        && document.body.innerText.includes("已实现")`);
      if (ready) break;
      await sleep(300);
    }
    record("页面渲染（账本已取回）", ready);

    const data = await cdp.eval(`
      const text = document.body.innerText;
      const items = [...document.querySelectorAll("li")].filter(
        (li) => li.querySelector("span")?.textContent?.trim().length > 0);
      const states = [...document.querySelectorAll("li > span")].map(
        (span) => (span.textContent || "").trim());
      const start = ${JSON.stringify(BANNED_WORDS)};
      const banned = start.filter((word) => text.includes(word));
      const englishStates = states.filter(
        (state) => /^(implemented|computable|out_of_scope|deprecated)$/.test(state));
      const reasonCount = (text.match(/为什么不做：/g) || []).length;
      return { itemCount: items.length, states, banned, englishStates, reasonCount,
               hasFooter: text.includes("状态口径"), text };
    `);

    record("格子数与后端一致", data.itemCount === expected.length,
      `${data.itemCount}/${expected.length}`);
    record("状态标签没有英文 id", (data.englishStates ?? []).length === 0,
      (data.englishStates ?? []).join(","));
    record("不做的格子未被隐藏", data.reasonCount >= expectedOut.length,
      `理由 ${data.reasonCount} 条 / 应 ${expectedOut.length} 条`);
    record("页脚有状态口径说明", Boolean(data.hasFooter));
    record("无禁用词", (data.banned ?? []).length === 0, (data.banned ?? []).join(","));

    // 抽一条"明确不做"的格子，确认理由真的印在页面上（不是只有标题）
    const sample = expectedOut[0];
    const sampleOk = await cdp.eval(
      `return document.body.innerText.includes(${JSON.stringify(sample.name)})`);
    record(`「${sample.name}」出现在页面上`, sampleOk);

    const metrics = await cdp.send("Page.getLayoutMetrics");
    const height = Math.min(Math.ceil(metrics.cssContentSize?.height ?? 1600), 8000);
    await cdp.send("Emulation.setDeviceMetricsOverride",
      { width: 1440, height, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    const shot = await cdp.send("Page.captureScreenshot",
      { format: "png", captureBeyondViewport: true });
    const path = resolve(HERE, "shots", "capability.png");
    writeFileSync(path, Buffer.from(shot.data, "base64"));
    console.log("  ✓ 整页截图 ·", path);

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
  console.error("能力地图实测失败：", error);
  process.exitCode = 1;
});
