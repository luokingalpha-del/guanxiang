/**
 * 历史记录自检（P2-5.1）。
 *
 * 要验证的是"真的能翻回来"，所以每一步都走界面，不看内存：
 * 做完一次解读 → 回首页看到记录 → 刷新页面后还在 → 清空后消失。
 *
 * 用法：node _tools/shoot_history.mjs [输出目录]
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
  const shot = async (name, height = 1400) => {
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
      const el = [...document.querySelectorAll("button,a")]
        .find((b) => ${exact
          ? "b.textContent.replace(/\\s/g, '') === want.replace(/\\s/g, '')"
          : "b.textContent.includes(want)"});
      if (!el) return false;
      el.click();
      return true;
    })()
  `);

  await send("Page.enable");
  await send("Runtime.enable");
  await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 1400, deviceScaleFactor: 1, mobile: false });

  // 从干净状态开始：清掉上一轮跑测试留下的记录
  await send("Page.navigate", { url: APP });
  await sleep(2200);
  await evaluate("window.localStorage.removeItem('guanxiang.history.v1')");
  await send("Page.navigate", { url: APP });
  await sleep(2200);
  check("初始没有记录段", !(await text()).includes("最近的记录"));

  // 做一次真实解读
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
      setValue(document.querySelector('input[list="cities"]'), "北京");
      [...document.querySelectorAll("button")].find((b) => b.textContent.trim() === "男")?.click();
    })()
  `);
  await sleep(400);
  await click("起盘", true);
  for (let i = 0; i < 60; i += 1) {
    if ((await text()).includes("看四段报告")) break;
    await sleep(400);
  }
  check("解读已完成", (await text()).includes("看四段报告"));

  const stored = await evaluate("window.localStorage.getItem('guanxiang.history.v1')");
  check("成篇后写入了 localStorage", Boolean(stored) && stored.includes("s_"),
        stored ? `长度 ${stored.length}` : "（没有写入）");

  // 回首页
  await click("重新选择");
  await sleep(1200);
  const home1 = await text();
  check("首页出现「最近的记录」", home1.includes("最近的记录"));
  check("记录里带日期与方向", home1.includes("1990-05-20") && home1.includes("整体"));
  check("记录里有「看报告」", home1.includes("看报告"));
  await evaluate("window.scrollTo(0, document.body.scrollHeight)");
  await sleep(700);
  await shot("history-1-list.png", 1200);

  // 刷新页面后仍在（localStorage 持久化）
  await send("Page.navigate", { url: APP });
  await sleep(2200);
  const home2 = await text();
  check("刷新后记录还在", home2.includes("最近的记录") && home2.includes("1990-05-20"));

  // 再看一次：应直接进入结果页并开跑
  await click("再看一次");
  await sleep(1200);
  const rerun = await text();
  check("「再看一次」进入解读页", rerun.includes("三盘合参") || rerun.includes("排盘"),
        rerun.slice(0, 40).replace(/\n/g, " / "));

  // 回首页清空
  await click("重新选择");
  await sleep(1000);
  await click("清空", true);
  await sleep(600);
  const home3 = await text();
  check("清空后记录段消失", !home3.includes("最近的记录"));
  const after = await evaluate("window.localStorage.getItem('guanxiang.history.v1')");
  check("localStorage 已清空", after === null || after === "[]", String(after));
  await shot("history-2-cleared.png", 900);

  const ok = results.every(Boolean);
  console.log(ok ? "\n历史记录符合预期" : "\n存在不符合项");
  process.exit(ok ? 0 : 1);
}

main().catch((err) => { console.error(err); process.exit(1); });