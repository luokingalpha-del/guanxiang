/**
 * 截原型页（本地设计评审用，不参与产品运行）。
 *
 * 用法：node _tools\shoot_proto.mjs <html 文件名> <输出 png> [宽] [高]
 * 例：  node _tools\shoot_proto.mjs a-ink.html proto-a.png 1440 1000
 *
 * 走 file:// 直接打开本地 HTML，不依赖 next dev / 生产服务——
 * 原型要能在生产代码不动的前提下独立评审。
 */
import { writeFileSync, mkdirSync } from "node:fs";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const [file, out, w = "1440", h = "1000"] = process.argv.slice(2);
if (!file || !out) {
  console.error("用法：node _tools\\shoot_proto.mjs <html> <out.png> [宽] [高]");
  process.exit(2);
}
const HTTP = "http://127.0.0.1:9222";
const url = pathToFileURL(resolve("_tools/proto", file)).href;
const width = Number(w);
const height = Number(h);

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function main() {
  mkdirSync("_tools/shots", { recursive: true });
  const targets = await (await fetch(`${HTTP}/json/list`)).json();
  const target = targets.find((t) => t.type === "page");
  if (!target) throw new Error("没有可用的页面目标，先启动 headless Chrome");

  const ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((res, rej) => {
    ws.onopen = res;
    ws.onerror = rej;
  });
  let nextId = 0;
  const pending = new Map();
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data);
    if (m.id && pending.has(m.id)) {
      pending.get(m.id)(m);
      pending.delete(m.id);
    }
  };
  const send = (method, params = {}) =>
    new Promise((res) => {
      const id = ++nextId;
      pending.set(id, res);
      ws.send(JSON.stringify({ id, method, params }));
    });

  await send("Page.enable");
  await send("Runtime.enable");
  await send("Emulation.setDeviceMetricsOverride", {
    width, height, deviceScaleFactor: 1, mobile: width < 700,
  });
  await send("Page.navigate", { url });
  await sleep(1600);

  const res = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: false });
  const path = join("_tools/shots", out);
  writeFileSync(path, Buffer.from(res.result.data, "base64"));
  console.log(`saved ${path}  ${width}x${height}`);
  ws.close();
}

main().catch((err) => {
  console.error("失败：", err.message);
  process.exit(1);
});
