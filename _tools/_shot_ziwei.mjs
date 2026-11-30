/**
 * 紫微盘面截图：走完整路径打开「看盘」里的紫微斗数，2× 原分辨率截两版
 * （常态 + 悬停命宫时的三方四正高亮）。
 *
 * 为什么单独一支：整页截图缩到 1150px 宽之后，9–10px 的杂曜与十二神已经糊了，
 * 靠它判断版面好坏等于没看。这个脚本只截盘面本身。
 */
import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const PROFILE = resolve(HERE, "chrome-profile");
const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const PORT = 9225;
const APP = "http://127.0.0.1:3000/";
const WIDTH = Number(process.env.SHOT_WIDTH || 1440);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

mkdirSync(PROFILE, { recursive: true });
const chrome = spawn(CHROME, ["--headless=new", `--remote-debugging-port=${PORT}`,
  `--user-data-dir=${PROFILE}`, "--no-first-run", "--disable-gpu",
  "--window-size=1440,1400", "about:blank"], { stdio: "ignore" });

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
  if (result.exceptionDetails) {
    throw new Error("页面异常：" + JSON.stringify(result.exceptionDetails.exception?.description
      ?? result.exceptionDetails.text));
  }
  return result.result?.value;
};

await send("Page.enable");
await send("Runtime.enable");
await send("Emulation.setDeviceMetricsOverride",
  { width: WIDTH, height: 1400, deviceScaleFactor: 2, mobile: false });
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

for (let i = 0; i < 80; i += 1) {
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
  setValue(document.querySelector('input[placeholder="1990-05-20"]'), "1990-05-20");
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

for (let i = 0; i < 400; i += 1) {
  const done = await evaluate(`return document.body.innerText.includes("这盘哪里不可靠")`);
  if (done) break;
  await sleep(800);
}
await sleep(1000);

// 打开紫微斗数的「看盘」：盘面区按 八字 / 紫微斗数 / 星盘 排列，取第二个
const opened = await evaluate(`${HELPERS}
  const buttons = [...document.querySelectorAll("button")]
    .filter((b) => (b.textContent || "").trim() === "看盘");
  if (buttons.length < 2) return "只有 " + buttons.length + " 个看盘按钮";
  buttons[1].click();
  return "ok";
`);
console.log("打开紫微看盘：", opened);

for (let i = 0; i < 120; i += 1) {
  const grid = await evaluate(`
    const node = [...document.querySelectorAll("div")]
      .find((el) => (el.className || "").toString().includes("grid-rows-4"));
    return Boolean(node);
  `);
  if (grid) break;
  await sleep(500);
}
await sleep(1200);

const box = await evaluate(`
  const node = [...document.querySelectorAll("div")]
    .find((el) => (el.className || "").toString().includes("grid-rows-4"));
  if (!node) return null;
  const rect = node.getBoundingClientRect();
  return { x: Math.max(0, rect.x - 8), y: window.scrollY + rect.y - 8,
           width: rect.width + 16, height: rect.height + 16 };
`);
if (!box) {
  const diagnostic = await evaluate(`
    const buttons = [...document.querySelectorAll("button")].map((b) => (b.textContent || "").trim());
    const grids = [...document.querySelectorAll("div")]
      .map((el) => (el.className || "").toString())
      .filter((cls) => cls.includes("grid"));
    return { buttons: buttons.slice(-12), grids: grids.slice(0, 8),
             text: document.body.innerText.slice(-600) };
  `);
  console.log(JSON.stringify(diagnostic, null, 2));
  throw new Error("没找到盘面网格");
}

async function shot(name) {
  const result = await send("Page.captureScreenshot",
    { format: "png", clip: { ...box, scale: 1 }, captureBeyondViewport: true });
  const path = resolve(HERE, "ziwei_" + name + (WIDTH === 1440 ? "" : "_" + WIDTH) + ".png");
  writeFileSync(path, Buffer.from(result.data, "base64"));
  console.log(name + " → " + path);
}

await shot("grid");

const dump = await evaluate(`
  const cells = [...document.querySelectorAll("div")].filter((el) => {
    const cls = (el.className || "").toString();
    return cls.includes("min-h-[152px]");
  });
  return cells.map((el) => ({
    text: (el.textContent || "").slice(0, 6),
    bg: getComputedStyle(el).backgroundColor,
    cls: (el.className || "").toString().split(" ").filter((c) => c.startsWith("bg-")).join(" "),
  }));
`);
console.log(JSON.stringify(dump, null, 1));

// 悬停命宫 → 三方四正高亮
const hovered = await evaluate(`
  const cells = [...document.querySelectorAll("div")].filter((el) => {
    const cls = (el.className || "").toString();
    return cls.includes("min-h-[152px]") ;
  });
  if (!cells.length) return "没找到宫格";
  const soul = cells.find((el) => (el.className || "").toString().includes("ring-accent"));
  const target = soul || cells[0];
  const rect = target.getBoundingClientRect();
  target.dispatchEvent(new MouseEvent("mouseover", { bubbles: true, clientX: rect.x + 5,
    clientY: rect.y + 5 }));
  return (target.textContent || "").slice(0, 12);
`);
console.log("悬停：", hovered);
await sleep(700);
await shot("hover");

ws.close();
chrome.kill();
