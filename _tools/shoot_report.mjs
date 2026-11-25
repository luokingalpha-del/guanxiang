/**
 * 只截「四段报告」这一页（本地设计自检用，不参与产品运行）。
 *
 * 为什么不复用 shoot.mjs：那个跑完整流程（八次点击 + 七秒等待），
 * 我只是要看报告的版式，没必要每次都走一遍。
 */
import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";

const OUT = process.argv[2] ?? "_tools/shots";
const SID = process.argv[3] ?? "s_3c801851d2e6";
const HTTP = "http://127.0.0.1:9222";
const URL_ = `http://127.0.0.1:3000/session/${SID}/report`;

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
  const shot = async (name, height = 1400, width = 1440) => {
    await send("Emulation.setDeviceMetricsOverride", {
      width, height, deviceScaleFactor: 1, mobile: width < 700,
    });
    await sleep(900);
    const res = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: false });
    const path = join(OUT, name);
    writeFileSync(path, Buffer.from(res.result.data, "base64"));
    console.log(`saved ${path}`);
  };

  await send("Page.enable");
  await send("Runtime.enable");
  await send("Emulation.setDeviceMetricsOverride", {
    width: 1440, height: 1400, deviceScaleFactor: 1, mobile: false,
  });
  await send("Page.navigate", { url: URL_ });
  await sleep(3500);

  // 先把渲染结果打出来：截图只能证明"看起来有东西"，文字才证明"数据真的到了"
  const text = await evaluate(`document.body.innerText.slice(0, 1200)`);
  console.log("--- 页面文字（前 1200 字）---");
  console.log(text);
  const rows = await evaluate(`document.querySelectorAll("table tbody tr").length`);
  const details = await evaluate(`document.querySelectorAll("details").length`);
  console.log(`table 行数=${rows}  details=${details}`);

  await shot("report-1-top.png", 1500);
  await evaluate("window.scrollTo(0, 900)");
  await sleep(700);
  await shot("report-2-mid.png", 1500);
  await evaluate("window.scrollTo(0, document.body.scrollHeight)");
  await sleep(700);
  await shot("report-3-bottom.png", 1500);

  // 窄屏：总览表格是不是真的挤坏了
  await evaluate("window.scrollTo(0, 0)");
  await sleep(400);
  await shot("report-4-narrow.png", 1200, 390);

  ws.close();
}

main().catch((err) => {
  console.error("失败：", err.message);
  process.exit(1);
});
