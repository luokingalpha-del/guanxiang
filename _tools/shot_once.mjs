/**
 * 单页截图：node _tools/shot_once.mjs <url> <out.png> [w] [h]
 * 只做一件事：起 headless Chrome，等 2.5s，截视口。
 */
import { spawn } from "node:child_process";
import { writeFileSync, mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
const url = process.argv[2];
const out = resolve(process.argv[3]);
const W = Number(process.argv[4] || 1440);
const H = Number(process.argv[5] || 1200);
mkdirSync(dirname(out), { recursive: true });
const PORT = 9420 + (process.pid % 60);
const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const child = spawn(CHROME, ["--remote-debugging-port=" + PORT, "--user-data-dir=" + resolve(dirname(out), ".chrome-shot-" + PORT), "--headless=new", "--hidden=1", "--no-first-run", "--disable-gpu", "--window-size=" + W + "," + H, "about:blank"], { stdio: "ignore" });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function wsUrl() {
  for (let i = 0; i < 80; i += 1) {
    try {
      const list = await (await fetch("http://127.0.0.1:" + PORT + "/json/list")).json();
      const page = list.find((t) => t.type === "page" && t.webSocketDebuggerUrl);
      if (page) return page.webSocketDebuggerUrl;
    } catch { /* wait */ }
    await sleep(250);
  }
  throw new Error("no chrome");
}
const ws = new WebSocket(await wsUrl());
await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
let id = 0;
const pending = new Map();
ws.onmessage = (e) => {
  const m = JSON.parse(e.data);
  if (m.id && pending.has(m.id)) {
    const p = pending.get(m.id);
    pending.delete(m.id);
    m.error ? p.reject(new Error(JSON.stringify(m.error))) : p.resolve(m.result);
  }
};
const send = (method, params) => new Promise((resolve, reject) => {
  const i = ++id;
  pending.set(i, { resolve, reject });
  ws.send(JSON.stringify({ id: i, method, params: params || {} }));
});
await send("Page.enable");
await send("Emulation.setDeviceMetricsOverride", { width: W, height: H, deviceScaleFactor: 1, mobile: W < 600 });
await send("Page.navigate", { url });
await sleep(3000);
const shot = await send("Page.captureScreenshot", { format: "png" });
writeFileSync(out, Buffer.from(shot.data, "base64"));
console.log("saved " + out);
child.kill();
