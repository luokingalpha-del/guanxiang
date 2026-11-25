/**
 * P1 自检：等待可见（4.1）／改出生地（错误可修复）／报告入口显性化（4.4）。
 *
 * 三件事都必须看真界面，因为它们的价值全在"用户此刻知不知道发生了什么"，
 * 这不是单元测试能回答的问题。
 *
 * 用法：node _tools/shoot_p1.mjs [输出目录]
 */
import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";

const OUT = process.argv[2] ?? "_tools/shots";
const HTTP = "http://127.0.0.1:9222";
const APP = process.env.APP_URL ?? "http://127.0.0.1:3000/";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const results = [];
const check = (name, pass, extra = "") => {
  results.push(pass);
  console.log(`${pass ? "✅" : "❌"} ${name}${extra ? "  " + extra : ""}`);
};

async function main() {
  mkdirSync(OUT, { recursive: true });
  const targets = await (await fetch(`${HTTP}/json/list`)).json();
  const target = targets.find((t) => t.type === "page");
  if (!target) throw new Error("没有页面目标");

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
    if (res.result?.exceptionDetails) throw new Error(JSON.stringify(res.result.exceptionDetails).slice(0, 300));
    return res.result?.result?.value;
  };
  const shot = async (name, height = 1200) => {
    await send("Emulation.setDeviceMetricsOverride", { width: 1440, height, deviceScaleFactor: 1, mobile: false });
    await sleep(500);
    const res = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: false });
    writeFileSync(join(OUT, name), Buffer.from(res.result.data, "base64"));
    console.log(`saved ${OUT}/${name}`);
  };
  const text = () => evaluate("document.body.innerText");
  const click = (label, exact = false) => evaluate(`
    (() => {
      const want = ${JSON.stringify(label)};
      const btn = [...document.querySelectorAll("button,a")]
        .find((b) => ${exact
          ? "b.textContent.replace(/\\s/g, '') === want.replace(/\\s/g, '')"
          : "b.textContent.includes(want)"});
      if (!btn) return false;
      btn.click();
      return true;
    })()
  `);

  await send("Page.enable");
  await send("Runtime.enable");
  await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 1200, deviceScaleFactor: 1, mobile: false });
  await send("Page.navigate", { url: APP });
  await sleep(2500);

  // ── A. 错误 → 改出生地（应带着已填内容回来） ──────────────────────
  await click("生辰起盘");
  await sleep(900);
  await evaluate(`
    (() => {
      const setValue = (el, value) => {
        const setter = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), "value").set;
        setter.call(el, value);
        el.dispatchEvent(new Event("input", { bubbles: true }));
        el.dispatchEvent(new Event("change", { bubbles: true }));
      };
      setValue(document.querySelector('input[type="date"]'), "1990-05-20");
      setValue(document.querySelector('input[type="time"]'), "14:30");
      setValue(document.querySelector('input[list="cities"]'), "火星城");
      [...document.querySelectorAll("button")].find((b) => b.textContent.trim() === "男")?.click();
    })()
  `);
  await sleep(500);
  await click("起盘", true);
  await sleep(2500);
  const errText = await text();
  check("错误页给了「改出生地」", errText.includes("改出生地"));

  await click("改出生地");
  await sleep(900);
  const prefilled = await evaluate(`
    (() => {
      const date = document.querySelector('input[type="date"]');
      const time = document.querySelector('input[type="time"]');
      const city = document.querySelector('input[list="cities"]');
      const male = [...document.querySelectorAll("button")].find((b) => b.textContent.trim() === "男");
      return { date: date?.value, time: time?.value, city: city?.value,
               maleSelected: male?.className.includes("8f241c") ?? false };
    })()
  `);
  console.log("回填结果：", JSON.stringify(prefilled));
  check("日期被带回", prefilled.date === "1990-05-20");
  check("时刻被带回", prefilled.time === "14:30");
  check("城市被带回（可直接改）", prefilled.city === "火星城");
  check("性别被带回", prefilled.maleSelected === true);
  await shot("p1-edit-prefilled.png", 1000);

  // ── B. 正常流程：等待可见 + 报告入口 ────────────────────────────
  await evaluate(`
    (() => {
      const el = document.querySelector('input[list="cities"]');
      const setter = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), "value").set;
      setter.call(el, "北京");
      el.dispatchEvent(new Event("input", { bubbles: true }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
    })()
  `);
  await sleep(400);

  // 进度条只有在"还没跑完"时才看得见。回放写手几百毫秒就结束，
  // 所以提交前先限速（这正是进度条要救的场景），再轮询采样。
  await send("Network.enable");
  await send("Network.emulateNetworkConditions", {
    offline: false, latency: 900, downloadThroughput: 40 * 1024, uploadThroughput: 40 * 1024,
  });
  await click("起盘", true);

  let during = "";
  let hasProgress = false;
  for (let i = 0; i < 40; i += 1) {
    const snapshot = await text();
    if (snapshot.includes("排盘") && /\d+s/.test(snapshot) && snapshot.includes("解读")) {
      during = snapshot;
      hasProgress = true;
      break;
    }
    if (snapshot.includes("看四段报告") || snapshot.includes("失败了")) {
      during = snapshot;
      break;
    }
    await sleep(100);
  }
  await shot("p1-progress.png", 1000);
  await send("Network.emulateNetworkConditions", {
    offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: -1,
  });
  check("等待时显示阶段与秒数", hasProgress,
        hasProgress ? "" : `（当时文本前 80 字：${during.slice(0, 80).replace(/\n/g, " / ")}）`);

  // 等它成篇
  for (let i = 0; i < 40; i += 1) {
    const now = await text();
    if (now.includes("看四段报告") || now.includes("失败了")) break;
    await sleep(500);
  }
  const done = await text();
  await shot("p1-report-cta.png", 1600);
  check("成篇后有显眼的报告入口", done.includes("看四段报告"));
  check("报告入口说明了里面有什么", done.includes("盘面 / 结论 / 依据 / 建议") || done.includes("四段"));

  const ok = results.every(Boolean);
  console.log(ok ? "\nP1 三项均符合预期" : "\nP1 存在不符合项");
  process.exit(ok ? 0 : 1);
}

main().catch((err) => { console.error(err); process.exit(1); });