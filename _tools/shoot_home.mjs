/**
 * 截首页（三个入口）。只做设计自检，不参与产品运行。
 *
 * 用法：node _tools\shoot_home.mjs [输出目录] [URL]
 */
import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";

const OUT = process.argv[2] ?? "_tools/shots";
const URL_ = process.argv[3] ?? "http://127.0.0.1:3000/";
const HTTP = "http://127.0.0.1:9222";

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function main() {
  mkdirSync(OUT, { recursive: true });
  const targets = await (await fetch(`${HTTP}/json/list`)).json();
  const target = targets.find((t) => t.type === "page");
  if (!target) throw new Error("没有可用的页面目标，先启动 headless Chrome");

  const ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    ws.onopen = resolve;
    ws.onerror = reject;
  });

  let nextId = 0;
  const pending = new Map();
  ws.onmessage = (event) => {
    const msg = JSON.parse(event.data);
    if (msg.id && pending.has(msg.id)) {
      pending.get(msg.id)(msg);
      pending.delete(msg.id);
    }
  };
  const send = (method, params = {}) =>
    new Promise((resolve) => {
      const id = ++nextId;
      pending.set(id, resolve);
      ws.send(JSON.stringify({ id, method, params }));
    });
  const evaluate = async (expression) => {
    const res = await send("Runtime.evaluate", { expression, returnByValue: true });
    return res.result?.result?.value;
  };
  const shot = async (name, height, width = 1440) => {
    await send("Emulation.setDeviceMetricsOverride", {
      width, height, deviceScaleFactor: 1, mobile: width < 700,
    });
    await sleep(900);
    const res = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: false });
    writeFileSync(join(OUT, name), Buffer.from(res.result.data, "base64"));
    console.log(`saved ${join(OUT, name)}`);
  };

  await send("Page.enable");
  await send("Runtime.enable");
  await send("Emulation.setDeviceMetricsOverride", {
    width: 1440, height: 900, deviceScaleFactor: 1, mobile: false,
  });
  await send("Page.navigate", { url: URL_ });
  await sleep(3000);

  console.log("--- 首页文字（前 700 字）---");
  console.log(await evaluate(`document.body.innerText.slice(0, 700)`));
  await shot("home-1-wide.png", 900);
  await shot("home-2-narrow.png", 1200, 390);

  ws.close();
}

main().catch((err) => {
  console.error("失败：", err.message);
  process.exit(1);
});
