/**
 * 设计验收测量（只读）：把"看起来小/虚/平"变成数字。
 *   node _tools/design_audit.mjs <url> [width] [height]
 * 输出：字号分布、小于 12px 的文字占比、正文对比度违规、线宽/圆角/阴影种类、横向溢出。
 */
import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";

const URL_ARG = process.argv[2] ?? "http://127.0.0.1:3000/";
const W = Number(process.argv[3] ?? 1440);
const H = Number(process.argv[4] ?? 1200);
const PORT = 9336 + (process.pid % 50);
const OUT = resolve("_tools/_scratch/design-audit");
mkdirSync(OUT, { recursive: true });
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
      const res = await fetch("http://127.0.0.1:" + PORT + "/json/list");
      const list = await res.json();
      const page = list.find((t) => t.type === "page" && t.webSocketDebuggerUrl);
      if (page) return page.webSocketDebuggerUrl;
    } catch { /* 没起来 */ }
    await sleep(250);
  }
  throw new Error("Chrome 没起来");
}

class Cdp {
  constructor(ws) {
    this.ws = ws;
    this.id = 0;
    this.pending = new Map();
    ws.onmessage = (event) => {
      const msg = JSON.parse(event.data);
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
    const res = await this.send("Runtime.evaluate", {
      expression: expression,
      awaitPromise: true,
      returnByValue: true,
    });
    if (res.exceptionDetails) throw new Error(JSON.stringify(res.exceptionDetails).slice(0, 800));
    return res.result && res.result.value;
  }
}

// 在页面里跑，不引用外部变量；返回可 JSON 化的结果
function auditInPage() {
  const parse = (c) => {
    const m = c.match(/rgba?\(([^)]+)\)/);
    if (!m) return null;
    const p = m[1].split(/[ ,\/]+/).filter(Boolean).map(Number);
    return { r: p[0], g: p[1], b: p[2], a: p[3] === undefined ? 1 : p[3] };
  };
  const lum = (c) => {
    const f = (v) => {
      v = v / 255;
      return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
    };
    return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b);
  };
  const over = (fg, bg) => ({
    r: fg.r * fg.a + bg.r * (1 - fg.a),
    g: fg.g * fg.a + bg.g * (1 - fg.a),
    b: fg.b * fg.a + bg.b * (1 - fg.a),
    a: 1,
  });
  const ratio = (a, b) => {
    const l1 = lum(a), l2 = lum(b);
    return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
  };
  const bgOf = (el) => {
    let node = el;
    while (node && node !== document.documentElement) {
      const cs = getComputedStyle(node);
      const c = parse(cs.backgroundColor);
      if (c && c.a > 0.5) return c;
      node = node.parentElement;
    }
    const bodyBg = parse(getComputedStyle(document.body).backgroundColor);
    return bodyBg || { r: 255, g: 255, b: 255, a: 1 };
  };
  const visible = (el) => {
    const r = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && cs.visibility !== "hidden" &&
      cs.display !== "none" && Number(cs.opacity) > 0.05;
  };
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const sizes = new Map();
  const borders = new Map();
  const radii = new Map();
  const shadows = new Map();
  const failures = [];
  const samples = [];
  let total = 0, under12 = 0, under14 = 0, fail = 0;
  while (walker.nextNode()) {
    const node = walker.currentNode;
    const t = (node.textContent || "").trim();
    if (!t) continue;
    const el = node.parentElement;
    if (!el || !visible(el)) continue;
    const cs = getComputedStyle(el);
    const fs = parseFloat(cs.fontSize);
    total += 1;
    sizes.set(fs, (sizes.get(fs) || 0) + 1);
    if (fs < 12) under12 += 1;
    if (fs < 14) under14 += 1;
    const color = parse(cs.color);
    const bg = bgOf(el);
    if (color && bg) {
      const fg = over(color, bg);
      const r = ratio(fg, bg);
      const large = fs >= 24 || (fs >= 18.66 && Number(cs.fontWeight) >= 700);
      if (r < 4.5 && !large) {
        fail += 1;
        if (failures.length < 40) {
          failures.push({
            text: t.slice(0, 28),
            ratio: Math.round(r * 100) / 100,
            fs: fs,
            color: cs.color,
            bg: "rgb(" + bg.r + "," + bg.g + "," + bg.b + ")",
          });
        }
      }
    }
    if (fs <= 11.5 && samples.length < 30) samples.push({ fs: fs, text: t.slice(0, 24) });
  }
  for (const el of document.querySelectorAll("*")) {
    if (!visible(el)) continue;
    const cs = getComputedStyle(el);
    const sides = ["Top", "Right", "Bottom", "Left"];
    for (const side of sides) {
      const w = parseFloat(cs["border" + side + "Width"]);
      const st = cs["border" + side + "Style"];
      if (w > 0 && st !== "none") {
        const key = cs["border" + side + "Width"] + " " + cs["border" + side + "Color"];
        borders.set(key, (borders.get(key) || 0) + 1);
      }
    }
    if (cs.borderRadius !== "0px") radii.set(cs.borderRadius, (radii.get(cs.borderRadius) || 0) + 1);
    if (cs.boxShadow !== "none") shadows.set(cs.boxShadow, (shadows.get(cs.boxShadow) || 0) + 1);
  }
  const top = (map, n) => Array.from(map.entries()).sort((a, b) => b[1] - a[1]).slice(0, n);
  return {
    url: location.href,
    viewport: [innerWidth, innerHeight],
    scrollWidth: document.documentElement.scrollWidth,
    scrollHeight: document.documentElement.scrollHeight,
    overflowX: document.documentElement.scrollWidth > innerWidth + 1,
    text: { total: total, under12: under12, under14: under14, fail: fail, distinctSizes: sizes.size },
    sizes: top(sizes, 30),
    borders: top(borders, 12),
    radii: top(radii, 8),
    shadows: top(shadows, 8),
    failures: failures,
    samples: samples,
  };
}

const cdp = await Cdp.open(await wsUrl());
await cdp.send("Page.enable");
await cdp.send("Runtime.enable");
await cdp.send("Emulation.setDeviceMetricsOverride",
  { width: W, height: H, deviceScaleFactor: 1, mobile: W < 600 });
await cdp.send("Page.navigate", { url: URL_ARG });
await sleep(3200);

const height = await cdp.eval("document.documentElement.scrollHeight");
for (let y = 0; y < height; y += 700) {
  await cdp.eval("window.scrollTo(0," + y + "); 1");
  await sleep(80);
}
await cdp.eval("window.scrollTo(0,0); 1");
await sleep(500);

const audit = await cdp.eval("(" + auditInPage.toString() + ")()");
const name = (new URL(URL_ARG).pathname.replace(/\//g, "_") || "_home");
const path = resolve(OUT, name + "-" + W + ".json");
writeFileSync(path, JSON.stringify(audit, null, 2));
console.log(JSON.stringify(audit, null, 2));
console.log("\n-> " + path);
child.kill();
