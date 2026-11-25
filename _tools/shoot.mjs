/**
 * 设计自检用的截图脚本（不参与产品运行，只在本地开发时跑）。
 *
 * 为什么需要它：布局是否好看，只能看图判断。用 Chrome DevTools Protocol
 * 走一次「首页 → 入口 → 结果页」的真实点击，把每一步截下来，
 * 免得把"我觉得应该还行"当成验收。
 *
 * 用法：
 *   1) 先启动带调试端口的 headless Chrome（见下方 README 命令）
 *   2) node _tools/shoot.mjs [输出目录]
 */
import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";

const OUT = process.argv[2] ?? "_tools/shots";
const HTTP = "http://127.0.0.1:9222";
const APP = process.env.APP_URL ?? "http://127.0.0.1:3000/";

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
    if (res.result?.exceptionDetails) {
      throw new Error(JSON.stringify(res.result.exceptionDetails).slice(0, 300));
    }
    return res.result?.result?.value;
  };

  // 视口截图：captureBeyondViewport 会让带无限动画的合成层（罗盘/牌）在拼接时被丢掉，
  // 那是截图假象。改成一屏一屏按视口抓，才等于用户真实看到的东西。
  const shot = async (name, height = 1400) => {
    await send("Emulation.setDeviceMetricsOverride", {
      width: 1440, height, deviceScaleFactor: 1, mobile: false,
    });
    await sleep(900);
    const res = await send("Page.captureScreenshot", {
      format: "png", captureBeyondViewport: false,
    });
    const path = join(OUT, name);
    writeFileSync(path, Buffer.from(res.result.data, "base64"));
    console.log(`saved ${path}`);
  };

  await send("Page.enable");
  await send("Runtime.enable");
  await send("Emulation.setDeviceMetricsOverride", {
    width: 1440, height: 1200, deviceScaleFactor: 1, mobile: false,
  });
  await send("Page.navigate", { url: APP });
  await sleep(3000);
  await shot("step1-home.png", 900);
  await evaluate("window.scrollTo(0, 780)");
  await sleep(700);
  await shot("step1b-home-entries.png", 900);
  await evaluate("window.scrollTo(0, 0)");
  await sleep(400);

  // 入口页：塔罗（有牌背动画与文本域，最能看出表单样式）
  await evaluate(`
    [...document.querySelectorAll("button")]
      .find((b) => b.textContent.includes("塔罗抽牌")).click()
  `);
  await sleep(900);
  await shot("step2-entry-tarot.png", 1100);

  // 填问题并提交，等流式解读
  await evaluate(`
    (() => {
      const ta = document.querySelector("textarea");
      const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set;
      setter.call(ta, "要不要接下这个新项目？");
      ta.dispatchEvent(new Event("input", { bubbles: true }));
      return ta.value;
    })()
  `);
  await sleep(500);
  await evaluate(`
    [...document.querySelectorAll("button")]
      .find((b) => b.textContent.replace(/\\s/g, "").includes("洗牌"))
      .click()
  `);
  await sleep(7000);
  await shot("step3-reading.png", 1700);

  // 星座入口（12 格选星座的版式）
  await evaluate(`
    [...document.querySelectorAll("button")].find((b) => b.textContent.includes("重新选择")).click()
  `);
  await sleep(800);
  await evaluate(`
    [...document.querySelectorAll("button")]
      .find((b) => b.textContent.includes("星座观象")).click()
  `);
  await sleep(800);
  await shot("step4-entry-sign.png", 1200);

  // 生辰起盘入口（八卦生肖水印 + 表单）
  await evaluate(`
    [...document.querySelectorAll("button")]
      .find((b) => b.textContent.includes("换一个")).click()
  `);
  await sleep(700);
  await evaluate(`
    [...document.querySelectorAll("button")]
      .find((b) => b.textContent.includes("生辰起盘")).click()
  `);
  await sleep(900);
  await shot("step5-entry-chart.png", 1200);

  ws.close();
}

main().catch((err) => {
  console.error("失败：", err.message);
  process.exit(1);
});
