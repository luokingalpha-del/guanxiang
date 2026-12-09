/**
 * 首页/入口导航冒烟（只读，不调模型）：
 *   node _tools/ui_flow_check.mjs [url] [width] [height]
 * 断言：四个方法在首页可出现且可点开、能返回、390 无横滚、console 0 error。
 * 不触发起盘，因此没有模型调用成本。
 */
import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";

const APP = process.argv[2] ?? "http://127.0.0.1:3000/";
const W = Number(process.argv[3] ?? 1440);
const H = Number(process.argv[4] ?? 1200);
const OUT = resolve("_tools/_scratch/ui-flow");
mkdirSync(OUT, { recursive: true });
const PORT = 9380 + (process.pid % 40);
const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const child = spawn(CHROME, [
  "--remote-debugging-port=" + PORT,
  "--user-data-dir=" + resolve(OUT, ".chrome-" + PORT),
  "--headless=new", "--hidden=1", "--no-first-run", "--disable-gpu",
  "--window-size=" + W + "," + H, "about:blank",
], { stdio: "ignore" });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function wsUrl() {
  for (let i = 0; i < 80; i += 1) {
    try {
      const list = await (await fetch("http://127.0.0.1:" + PORT + "/json/list")).json();
      const page = list.find((t) => t.type === "page" && t.webSocketDebuggerUrl);
      if (page) return page.webSocketDebuggerUrl;
    } catch { /* 还没起来 */ }
    await sleep(250);
  }
  throw new Error("Chrome 没起来");
}

class Cdp {
  constructor(ws) {
    this.ws = ws;
    this.id = 0;
    this.pending = new Map();
    this.errors = [];
    ws.onmessage = (event) => {
      const msg = JSON.parse(event.data);
      if (msg.method === "Runtime.consoleAPICalled" && msg.params.type === "error") {
        this.errors.push((msg.params.args || []).map((a) => a.value || a.description || "").join(" ").slice(0, 240));
      }
      if (msg.method === "Runtime.exceptionThrown") {
        this.errors.push((msg.params.exceptionDetails.exception?.description || msg.params.exceptionDetails.text || "").slice(0, 240));
      }
      if (msg.id && this.pending.has(msg.id)) {
        const pair = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        msg.error ? pair.reject(new Error(JSON.stringify(msg.error))) : pair.resolve(msg.result);
      }
    };
  }
  static async open(url) {
    const ws = new WebSocket(url);
    await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
    return new Cdp(ws);
  }
  send(method, params) {
    const id = ++this.id;
    return new Promise((ok, reject) => {
      this.pending.set(id, { resolve: ok, reject });
      this.ws.send(JSON.stringify({ id, method, params: params || {} }));
    });
  }
  async eval(expression) {
    const res = await this.send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (res.exceptionDetails) throw new Error(JSON.stringify(res.exceptionDetails).slice(0, 500));
    return res.result?.value;
  }
}

const METHODS = ["生辰起盘", "星座观象", "塔罗开牌", "起卦"];
const results = [];
const check = (name, ok, detail) => {
  results.push({ name, ok, detail: detail || "" });
  console.log((ok ? "PASS " : "FAIL ") + name + (detail ? " · " + detail : ""));
};

const cdp = await Cdp.open(await wsUrl());
await cdp.send("Page.enable");
await cdp.send("Runtime.enable");
await cdp.send("Emulation.setDeviceMetricsOverride", { width: W, height: H, deviceScaleFactor: 1, mobile: W < 600 });
await cdp.send("Page.navigate", { url: APP });
await sleep(2800);

const homeText = await cdp.eval("document.body.innerText");
for (const name of METHODS) {
  check("首页出现「" + name + "」", homeText.includes(name));
}

const overflow = await cdp.eval("document.documentElement.scrollWidth > innerWidth + 1");
check("无整页横滚", !overflow, "scrollWidth=" + (await cdp.eval("document.documentElement.scrollWidth")));

for (const name of METHODS) {
  await cdp.send("Page.navigate", { url: APP });
  await sleep(2000);
  const clicked = await cdp.eval(
    "(() => {" +
    " const nodes = [...document.querySelectorAll('button,a,[role=button]')];" +
    " const hit = nodes.find((el) => (el.textContent || '').includes(" + JSON.stringify(name) + ")" +
    "   && el.getBoundingClientRect().width > 0);" +
    " if (!hit) return 'miss'; hit.click(); return 'ok';" +
    "})()"
  );
  await sleep(1300);
  const text = await cdp.eval("document.body.innerText");
  const hasBack = /←\s*(看这个人|问这件事)/.test(text);
  const hasField = await cdp.eval("!!document.querySelector('input, textarea, select')");
  check("进入「" + name + "」入口页", clicked === "ok" && hasBack && hasField,
    "back=" + hasBack + " field=" + hasField);
  const shot = await cdp.send("Page.captureScreenshot", { format: "png" });
  writeFileSync(resolve(OUT, name + "-" + W + ".png"), Buffer.from(shot.data, "base64"));
  const back = await cdp.eval(
    "(() => {" +
    " const nodes = [...document.querySelectorAll('button,a,[role=button]')];" +
    " const hit = nodes.find((el) => ((el.textContent || '').includes('看这个人') || (el.textContent || '').includes('问这件事')) && el.getBoundingClientRect().width > 0);" +
    " if (!hit) return 'no-back'; hit.click(); return 'ok';" +
    "})()"
  );
  await sleep(1000);
  const backText = await cdp.eval("document.body.innerText");
  check("从「" + name + "」可返回", back === "ok" && backText.includes("盘算清楚")
    && !/←\s*(看这个人|问这件事)/.test(backText), back);
}

const uniqueErrors = [...new Set(cdp.errors)];
check("console 0 error", uniqueErrors.length === 0, uniqueErrors.slice(0, 3).join(" | "));

const failed = results.filter((r) => !r.ok);
writeFileSync(resolve(OUT, "result-" + W + ".json"), JSON.stringify({ url: APP, width: W, results, errors: uniqueErrors }, null, 2));
console.log("\n" + (failed.length ? "FAILED " + failed.length + "/" + results.length : "ALL PASS " + results.length));
child.kill();
process.exit(failed.length ? 1 : 0);
