/**
 * 截三张图：首页（两张意图卡）、问这件事、看这个人。零依赖，走 CDP。
 * 不触发任何模型调用，只用来看版式。
 */
import { mkdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { spawn } from "node:child_process";

const APP = process.argv[2] ?? process.env.GUA_APP ?? "http://127.0.0.1:3000/";
const HERE = resolve(import.meta.dirname ?? ".", "shots");
const PORT = 9333;
const CHROME = process.env.CHROME_PATH
  ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";

mkdirSync(HERE, { recursive: true });

const profile = resolve(HERE, ".chrome-profile-shots");
const child = spawn(CHROME, [
  `--remote-debugging-port=${PORT}`,
  `--user-data-dir=${profile}`,
  "--headless=new",
  "--hidden=1",
  "--no-first-run",
  "--disable-gpu",
  "--window-size=1440,1200",
  "about:blank",
], { stdio: "ignore" });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function wsUrl() {
  for (let i = 0; i < 60; i += 1) {
    try {
      // 要连**页面**目标，不是浏览器目标：浏览器目标上没有 Page.enable
      const list = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json();
      const page = list.find((item) => item.type === "page" && item.webSocketDebuggerUrl);
      if (page) return page.webSocketDebuggerUrl;
    } catch { /* 还没起来 */ }
    await sleep(300);
  }
  throw new Error("Chrome 页面目标没起来");
}

class Cdp {
  constructor(ws) {
    this.ws = ws;
    this.id = 0;
    this.pending = new Map();
    ws.onmessage = (event) => {
      const message = JSON.parse(event.data);
      if (message.id && this.pending.has(message.id)) {
        const { resolve: done, reject } = this.pending.get(message.id);
        this.pending.delete(message.id);
        if (message.error) reject(new Error(JSON.stringify(message.error)));
        else done(message.result);
      }
    };
  }
  static async open(url) {
    const ws = new WebSocket(url);
    await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
    return new Cdp(ws);
  }
  send(method, params = {}) {
    const id = ++this.id;
    return new Promise((resolve_, reject) => {
      this.pending.set(id, { resolve: resolve_, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  async eval(expression) {
    const result = await this.send("Runtime.evaluate", {
      expression: `(async () => { ${expression} })()`,
      awaitPromise: true, returnByValue: true,
    });
    if (result.exceptionDetails) throw new Error(JSON.stringify(result.exceptionDetails));
    return result.result?.value;
  }
}

async function main() {
  const cdp = await Cdp.open(await wsUrl());
  await cdp.send("Page.enable");
  await cdp.send("Runtime.enable");
  await cdp.send("Emulation.setDeviceMetricsOverride",
    { width: 1440, height: 1300, deviceScaleFactor: 1, mobile: false });
  await cdp.send("Page.navigate", { url: APP });
  await sleep(4000);

  const home = await cdp.send("Page.captureScreenshot", { format: "png" });
  writeFileSync(resolve(HERE, "entry_home.png"), Buffer.from(home.data, "base64"));

  const click = (label) => cdp.eval(`
    const hit = [...document.querySelectorAll("button")]
      .find((b) => (b.textContent || "").includes(${JSON.stringify(label)}));
    if (!hit) return "找不到「" + ${JSON.stringify(label)} + "」";
    hit.click();
    await new Promise((r) => setTimeout(r, 1200));
    return "ok";
  `);

  const said = await click("问这件事");
  const question = await cdp.send("Page.captureScreenshot", { format: "png" });
  writeFileSync(resolve(HERE, "entry_question.png"), Buffer.from(question.data, "base64"));
  console.log("问这件事：", said);

  await cdp.send("Page.navigate", { url: APP });
  await sleep(3000);
  const said2 = await click("看这个人");
  const person = await cdp.send("Page.captureScreenshot", { format: "png" });
  writeFileSync(resolve(HERE, "entry_person.png"), Buffer.from(person.data, "base64"));
  console.log("看这个人：", said2);

  console.log("截图：_tools/shots/entry_home.png, entry_question.png, entry_person.png");
  child.kill();
}

main().catch((error) => { console.error(error); child.kill(); process.exit(1); });
