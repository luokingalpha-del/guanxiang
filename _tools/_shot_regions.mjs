/**
 * 局部放大截图：把「时间维度」「一张卡」「边界 + 折叠」三块各截一张 2× 图。
 *
 * 整页截图缩到 1153px 宽之后，11–12px 的小字（时间窗口注释、反馈按钮、边界条）
 * 已经看不清了，靠它判断可读性不靠谱。这个脚本只做一件事：把三块区域原分辨率截下来。
 */
import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const PROFILE = resolve(HERE, "chrome-profile");
const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const PORT = 9224;
const APP = "http://127.0.0.1:3000/";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

mkdirSync(PROFILE, { recursive: true });
const chrome = spawn(CHROME, ["--headless=new", `--remote-debugging-port=${PORT}`,
  `--user-data-dir=${PROFILE}`, "--no-first-run", "--disable-gpu",
  "--window-size=1440,1200", "about:blank"], { stdio: "ignore" });

async function json(url, options) {
  for (let i = 0; i < 60; i += 1) {
    try {
      const response = await fetch(url, options);
      if (response.ok) return await response.json();
    } catch { /* 端口还没起 */ }
    await sleep(400);
  }
  throw new Error("调试端口没起来");
}

const version = await json(`http://127.0.0.1:${PORT}/json/version`);
const target = await json(`http://127.0.0.1:${PORT}/json/new?${encodeURIComponent(APP)}`,
  { method: "PUT" });
const ws = new WebSocket(target.webSocketDebuggerUrl ?? version.webSocketDebuggerUrl);
await new Promise((done) => ws.addEventListener("open", done, { once: true }));

let id = 0;
const pending = new Map();
ws.addEventListener("message", (event) => {
  const message = JSON.parse(event.data);
  if (pending.has(message.id)) { pending.get(message.id)(message.result); pending.delete(message.id); }
});
const send = (method, params = {}) => new Promise((done) => {
  const next = ++id;
  pending.set(next, done);
  ws.send(JSON.stringify({ id: next, method, params }));
});
const evaluate = async (expression) => {
  const result = await send("Runtime.evaluate",
    { expression: `(async () => { ${expression} })()`, awaitPromise: true, returnByValue: true });
  if (result.exceptionDetails) throw new Error(JSON.stringify(result.exceptionDetails));
  return result.result?.value;
};

await send("Page.enable");
await send("Runtime.enable");
await send("Emulation.setDeviceMetricsOverride",
  { width: 1440, height: 1200, deviceScaleFactor: 2, mobile: false });
await send("Page.navigate", { url: APP });

const HELPERS = `
  const setValue = (el, v) => {
    Object.getOwnPropertyDescriptor(el.__proto__, "value").set.call(el, v);
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
  };
  const hydrated = (el) => Boolean(el) && Object.keys(el).some((k) => k.startsWith("__reactProps$"));
  const pick = (label, text) => {
    const select = document.querySelector("select[aria-label='" + label + "']");
    const option = select && [...select.options].find((o) => (o.textContent || "").includes(text));
    if (!option) return false;
    setValue(select, option.value);
    return true;
  };
`;

for (let i = 0; i < 60; i += 1) {
  const ready = await evaluate(`${HELPERS}
    const hit = [...document.querySelectorAll("button")]
      .find((b) => (b.textContent || "").includes("生辰起盘"));
    return hydrated(hit);
  `);
  if (ready) break;
  await sleep(400);
}
await evaluate(`${HELPERS} [...document.querySelectorAll("button")]
  .find((b) => (b.textContent || "").includes("生辰起盘")).click();`);
await sleep(1500);

await evaluate(`${HELPERS}
  const date = document.querySelector('input[placeholder="1990-05-20"]');
  setValue(date, "1990-05-20");
  setValue(document.querySelector('input[type="time"]'), "14:30");
  [...document.querySelectorAll("button")].find((b) => b.textContent.trim() === "男").click();
  await new Promise((r) => setTimeout(r, 400));
  pick("省", "北京");
  await new Promise((r) => setTimeout(r, 700));
  pick("市", "北京");
  await new Promise((r) => setTimeout(r, 700));
  const county = document.querySelector("select[aria-label='区县']");
  setValue(county, [...county.options].find((o) => o.value).value);
  await new Promise((r) => setTimeout(r, 500));
  [...document.querySelectorAll("button")]
    .find((b) => b.textContent.replace(/\\s/g, "") === "起盘").click();
`);
console.log("已提交，等结果…");

for (let i = 0; i < 300; i += 1) {
  const done = await evaluate(`return document.body.innerText.includes("这盘哪里不可靠")`);
  if (done) break;
  await sleep(800);
}
await sleep(1500);

const regions = await evaluate(`
  const findSection = (text) => [...document.querySelectorAll("p, div")]
    .find((el) => (el.textContent || "").trim() === text);
  const box = (el) => {
    if (!el) return null;
    const rect = el.getBoundingClientRect();
    return { x: Math.max(0, rect.x - 12), y: window.scrollY + rect.y - 12,
             width: Math.min(1420, rect.width + 24), height: Math.min(1600, rect.height + 24) };
  };
  const time = findSection("时间维度");
  const firstCard = document.querySelector("ol > li");
  const boundary = findSection("这盘哪里不可靠");
  const out = {};
  if (time) out.time = box(time.parentElement);
  if (firstCard) out.card = box(firstCard);
  if (boundary) out.boundary = box(boundary.parentElement);
  return out;
`);

const shots = {};
for (const [name, clip] of Object.entries(regions)) {
  if (!clip) continue;
  const shot = await send("Page.captureScreenshot",
    { format: "png", clip: { ...clip, scale: 1 }, captureBeyondViewport: true });
  const path = resolve(HERE, "browser_" + name + ".png");
  writeFileSync(path, Buffer.from(shot.data, "base64"));
  shots[name] = path;
  console.log(name + " → " + path);
}

ws.close();
chrome.kill();
