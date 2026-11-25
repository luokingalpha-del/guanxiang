/**
 * 错误态自检：真的在界面上把「出生地查不到」走一遍，看用户看到什么。
 *
 * 为什么必须走浏览器：契约对不对看测试就够了，但**用户到底看见什么**只能截图。
 * 这一步要验证三件事：
 *   1. 界面上没有 LookupError 这类实现字样；
 *   2. 有 message、有 hint；
 *   3. 不可重试的错误**不出现**重试按钮（出现就是骗人）。
 *
 * 用法：node _tools/shoot_error.mjs [输出目录]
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
  if (!target) throw new Error("没有可用的页面目标，先启动带 9222 调试端口的 Chrome");

  const ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject; });

  let nextId = 0;
  const pending = new Map();
  ws.onmessage = (event) => {
    const msg = JSON.parse(event.data);
    if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg); pending.delete(msg.id); }
  };
  const send = (method, params = {}) => new Promise((resolve) => {
    const id = ++nextId;
    pending.set(id, resolve);
    ws.send(JSON.stringify({ id, method, params }));
  });
  const evaluate = async (expression) => {
    const res = await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
    if (res.result?.exceptionDetails) {
      throw new Error(JSON.stringify(res.result.exceptionDetails).slice(0, 300));
    }
    return res.result?.result?.value;
  };
  const shot = async (name, height = 1200) => {
    await send("Emulation.setDeviceMetricsOverride",
               { width: 1440, height, deviceScaleFactor: 1, mobile: false });
    await sleep(700);
    const res = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: false });
    const path = join(OUT, name);
    writeFileSync(path, Buffer.from(res.result.data, "base64"));
    console.log(`saved ${path}`);
  };

  await send("Page.enable");
  await send("Runtime.enable");
  await send("Emulation.setDeviceMetricsOverride",
             { width: 1440, height: 1200, deviceScaleFactor: 1, mobile: false });
  await send("Page.navigate", { url: APP });
  await sleep(2500);

  // 1) 进「生辰起盘」
  const entered = await evaluate(`
    (() => {
      const btn = [...document.querySelectorAll("button")]
        .find((b) => b.textContent.includes("生辰起盘"));
      if (!btn) return false;
      btn.click();
      return true;
    })()
  `);
  if (!entered) throw new Error("找不到「生辰起盘」入口");
  await sleep(1200);

  // 2) 填一个必然查不到的地名（React 受控输入要用原生 setter）
  const filled = await evaluate(`
    (() => {
      const setValue = (el, value) => {
        const proto = Object.getPrototypeOf(el);
        const setter = Object.getOwnPropertyDescriptor(proto, "value").set;
        setter.call(el, value);
        el.dispatchEvent(new Event("input", { bubbles: true }));
        el.dispatchEvent(new Event("change", { bubbles: true }));
      };
      const date = document.querySelector('input[type="date"]');
      const time = document.querySelector('input[type="time"]');
      const city = document.querySelector('input[list="cities"]');
      if (!date || !city) return { ok: false, reason: "表单控件没找到" };
      setValue(date, "1990-05-20");
      if (time) setValue(time, "14:30");
      setValue(city, "火星城");
      const male = [...document.querySelectorAll("button")].find((b) => b.textContent.trim() === "男");
      male?.click();
      return { ok: true, city: city.value };
    })()
  `);
  console.log("填表结果：", JSON.stringify(filled));
  await sleep(600);

  // 3) 提交
  const submitted = await evaluate(`
    (() => {
      const btn = [...document.querySelectorAll("button")]
        .find((b) => b.textContent.replace(/\\s/g, "") === "起盘");
      if (!btn) return false;
      btn.click();
      return true;
    })()
  `);
  if (!submitted) throw new Error("找不到「起盘」按钮");
  await sleep(2500);

  const pageText = await evaluate("document.body.innerText");
  await shot("step-error-place.png", 1100);

  const checks = [
    ["消息里点名了城市", pageText.includes("火星城")],
    ["说了缺什么", pageText.includes("坐标")],
    ["给了下一步", pageText.includes("换一个城市名")],
    ["没有实现字样", !/LookupError|Traceback|ChartInputError/.test(pageText)],
    ["不可重试就没有重试按钮", !pageText.includes("重试一次")],
  ];
  let ok = true;
  for (const [name, pass] of checks) {
    ok &&= pass;
    console.log(`${pass ? "✅" : "❌"} ${name}`);
  }
  console.log(ok ? "\n错误态符合预期" : "\n错误态存在问题");
  process.exit(ok ? 0 : 1);
}

main().catch((err) => { console.error(err); process.exit(1); });