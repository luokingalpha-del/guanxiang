import { spawn } from "node:child_process";
import { resolve } from "node:path";
import { writeFileSync, mkdirSync } from "node:fs";

const PORT = 9470;
const OUT = resolve("_tools/_scratch/transition");
mkdirSync(OUT, { recursive: true });
const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const child = spawn(CHROME, [
  "--remote-debugging-port=" + PORT, "--user-data-dir=" + resolve(OUT, ".chrome"),
  "--headless=new", "--hidden=1", "--no-first-run", "--disable-gpu",
  "--window-size=1440,1200", "about:blank",
], { stdio: "ignore" });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function wsUrl() {
  for (let i = 0; i < 80; i += 1) {
    try {
      const list = await (await fetch("http://127.0.0.1:" + PORT + "/json/list")).json();
      const page = list.find((t) => t.type === "page" && t.webSocketDebuggerUrl);
      if (page) return page.webSocketDebuggerUrl;
    } catch {}
    await sleep(250);
  }
  throw new Error("no chrome");
}
const ws = new WebSocket(await wsUrl());
await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
let id = 0; const pending = new Map(); const errors = [];
ws.onmessage = (event) => {
  const msg = JSON.parse(event.data);
  if (msg.method === "Runtime.consoleAPICalled" && msg.params.type === "error") errors.push("console.error");
  if (msg.method === "Runtime.exceptionThrown") errors.push(msg.params.exceptionDetails.text);
  if (msg.id && pending.has(msg.id)) {
    const p = pending.get(msg.id); pending.delete(msg.id);
    msg.error ? p.reject(new Error(JSON.stringify(msg.error))) : p.resolve(msg.result);
  }
};
const send = (method, params) => new Promise((resolve_, reject) => {
  const i = ++id; pending.set(i, { resolve: resolve_, reject });
  ws.send(JSON.stringify({ id: i, method, params: params || {} }));
});
const evalx = async (expression) => {
  const r = await send("Runtime.evaluate", {
    expression: "(async () => { " + expression + " })()",
    awaitPromise: true, returnByValue: true,
  });
  if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails).slice(0, 500));
  return r.result.value;
};
const checks = [];
const record = (name, ok, detail = "") => {
  checks.push({ name, ok, detail });
  console.log((ok ? "PASS " : "FAIL ") + name + (detail ? " · " + detail : ""));
};

await send("Page.enable");
await send("Runtime.enable");
await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 1200, deviceScaleFactor: 1, mobile: false });

const home = async () => {
  await send("Page.navigate", { url: "http://127.0.0.1:3000/" });
  await sleep(2200);
};
const click = async (label) => evalx(
  "const b=[...document.querySelectorAll('button')].find(x=>(x.textContent||'').includes(" + JSON.stringify(label) + ")); if(!b) return false; b.click(); return true;"
);

await home();
record("首页有 page-settle", await evalx("return !!document.querySelector('.home-main.page-settle');"));
record("首页首帧动画 160ms", (await evalx("return getComputedStyle(document.querySelector('.home-main')).animationDuration;")) === "0.16s");

// 真实文档链接 → 目录锚点 → 浏览器后退
await evalx("document.querySelector('a[href=\"/knowledge\"]')?.click(); 1");
await sleep(2600);
const docLink = await evalx("return { main: !!document.querySelector('.p5-book-main.page-settle--doc'), name: getComputedStyle(document.querySelector('.p5-book-main')).animationName, duration: getComputedStyle(document.querySelector('.p5-book-main')).animationDuration };");
record("真实链接进文档：120ms 淡入", docLink.main && docLink.name === "page-settle-doc" && docLink.duration === "0.12s", JSON.stringify(docLink));
await evalx("document.querySelector('a[href=\"#items\"]')?.click(); 1");
await sleep(600);
const anchor = await evalx("return { hash: location.hash, y: window.scrollY };");
record("目录锚点生效", anchor.hash === "#items" && anchor.y > 0, JSON.stringify(anchor));
await evalx("history.go(-2); 1");
await sleep(2200);
record("后退回首页", await evalx("return !!document.querySelector('.home-main');"));
await home();

await evalx("window.scrollTo(0, 600); 1");
await click("生辰起盘");
await sleep(60);
const entered = await evalx("return { scrollY: window.scrollY, theme: document.documentElement.dataset.theme, duration: getComputedStyle(document.querySelector('main.page-settle')).animationDuration, active: document.activeElement?.tagName + ':' + (document.activeElement?.textContent || '').slice(0, 8) };");
record("首页→入口：回顶", entered.scrollY === 0, String(entered.scrollY));
record("首页→入口：主题首帧为 chart", entered.theme === "chart", entered.theme);
record("首页→入口：160ms 落定", entered.duration === "0.16s", entered.duration);
record("首页→入口：焦点落页题", entered.active.startsWith("H1:生辰起盘"), entered.active);

await click("← 看这个人");
await sleep(80);
const returned = await evalx("return { scrollY: window.scrollY, active: document.activeElement?.id || document.activeElement?.tagName, theme: document.documentElement.dataset.theme };");
record("入口→首页：回顶", returned.scrollY === 0, String(returned.scrollY));
record("入口→首页：焦点回意图组", returned.active === "person", returned.active);
record("入口→首页：主题回到 paper", returned.theme === "paper", returned.theme);
record("入口→首页：120ms 回退", (await evalx("return getComputedStyle(document.querySelector('.home-main')).animationDuration;")) === "0.12s");

await click("星座观象");
await sleep(60);
const night = await evalx("return { theme: document.documentElement.dataset.theme, bg: getComputedStyle(document.body).backgroundColor, duration: getComputedStyle(document.querySelector('main.page-settle')).animationDuration };");
record("纸本→夜本：首帧为 zodiac", night.theme === "zodiac", night.theme);
record("纸本→夜本：夜底已生效", night.bg === "rgb(19, 24, 39)", night.bg);
record("纸本→夜本：160ms 落定", night.duration === "0.16s", night.duration);

// 入口→入口：星座页的「补出生时辰算本命盘」
await click("补出生时辰算本命盘");
await sleep(80);
const upgrade = await evalx("return { scrollY: window.scrollY, theme: document.documentElement.dataset.theme, title: document.querySelector('main h1')?.textContent, active: document.activeElement?.tagName, duration: getComputedStyle(document.querySelector('main.page-settle')).animationDuration };");
record("入口→入口：回顶", upgrade.scrollY === 0, String(upgrade.scrollY));
record("入口→入口：页题换成本命盘", (upgrade.title || "").includes("出生本命盘"), upgrade.title || "");
record("入口→入口：主题 chart", upgrade.theme === "chart", upgrade.theme);
record("入口→入口：焦点落页题", upgrade.active === "H1", upgrade.active);
record("入口→入口：160ms 落定", upgrade.duration === "0.16s", upgrade.duration);

await send("Page.navigate", { url: "http://127.0.0.1:3000/knowledge" });
await sleep(2200);
const doc = await evalx("return { doc: !!document.querySelector('.page-settle--doc'), duration: getComputedStyle(document.querySelector('.p5-book-main')).animationDuration };");
record("文档路由有 120ms 落定", doc.doc && doc.duration === "0.12s", JSON.stringify(doc));
record("文档只淡入不位移", (await evalx("return getComputedStyle(document.querySelector('.p5-book-main')).transform;")) === "none");

await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
await home();
const reduced = await evalx("return getComputedStyle(document.querySelector('.home-main')).animationName;");
record("reduced-motion：无动画", reduced === "none", reduced);
record("console 0 error", errors.length === 0, String(errors.length));
const shot = await send("Page.captureScreenshot", { format: "png" });
writeFileSync(resolve(OUT, "transition-home.png"), Buffer.from(shot.data, "base64"));
writeFileSync(resolve(OUT, "transition-check.json"), JSON.stringify({ checks, errors }, null, 2));
console.log("\n" + (checks.every((c) => c.ok) ? "ALL PASS " + checks.length : "FAILED " + checks.filter((c) => !c.ok).length + "/" + checks.length));
child.kill();
process.exit(checks.every((c) => c.ok) ? 0 : 1);
