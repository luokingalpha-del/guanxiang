/**
 * 换方向再看 + 建议可复制的自检。
 *
 * 关键断言是"盘面没有重复"：换方向会重发一次请求，chart 事件会再来一遍；
 * 如果前端按追加处理，用户会看到两张八字盘（React 还会报重复 key）。
 *
 * 用法：node _tools/shoot_focus.mjs [输出目录]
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
  const shot = async (name, height = 1500) => {
    await send("Emulation.setDeviceMetricsOverride", { width: 1440, height, deviceScaleFactor: 1, mobile: false });
    await sleep(500);
    const res = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: false });
    writeFileSync(join(OUT, name), Buffer.from(res.result.data, "base64"));
    console.log(`saved ${OUT}/${name}`);
  };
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
  const chartRows = () => evaluate(`
    (() => {
      const label = [...document.querySelectorAll("p")].find((p) => p.textContent.trim() === "盘面");
      if (!label) return [];
      return [...label.nextElementSibling.querySelectorAll(":scope > div")]
        .map((row) => row.querySelector("span")?.textContent.trim());
    })()
  `);
  const reportHref = () => evaluate(`
    (() => {
      const a = [...document.querySelectorAll("a")].find((x) => x.textContent.includes("四段报告"));
      return a?.getAttribute("href") ?? null;
    })()
  `);
  const waitFor = async (predicate, tries = 60) => {
    for (let i = 0; i < tries; i += 1) {
      if (await predicate()) return true;
      await sleep(400);
    }
    return false;
  };

  await send("Page.enable");
  await send("Runtime.enable");
  await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 1500, deviceScaleFactor: 1, mobile: false });
  await send("Page.navigate", { url: APP });
  await sleep(2500);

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

  const done = await waitFor(async () => (await evaluate("document.body.innerText")).includes("看四段报告"));
  check("第一次解读完成", done);
  const firstHref = await reportHref();
  const rowsBefore = await chartRows();
  console.log("盘面行：", JSON.stringify(rowsBefore));
  check("盘面三行", rowsBefore.length === 3, `实得 ${rowsBefore.length}`);

  const hasSwitcher = Boolean(await evaluate("document.querySelector('[data-focus-switch]')"));
  check("成篇后出现「换方向」", hasSwitcher);
  await shot("focus-1-before.png");

  // 切到「事业」
  await click("事业", true);
  await sleep(500);
  const duringText = await evaluate("document.body.innerText");
  check("切换后标题跟着变", duringText.includes("事业"), "副标题应显示新方向");

  const again = await waitFor(async () => {
    const t = await evaluate("document.body.innerText");
    return t.includes("已成盘") && t.includes("看四段报告");
  });
  check("新方向解读完成", again);
  const rowsAfter = await chartRows();
  console.log("切换后盘面行：", JSON.stringify(rowsAfter));
  check("盘面没有重复（仍三行）", rowsAfter.length === 3, `实得 ${rowsAfter.length}`);
  const secondHref = await reportHref();
  check("报告指向新一轮解读", Boolean(secondHref) && secondHref !== firstHref,
        `${firstHref} → ${secondHref}`);

  // 复制
  // headless 里页面默认没有焦点，`navigator.clipboard.writeText` 会抛 NotAllowedError。
  // 这一步不是绕过测试，而是复现真实条件：用户点按钮时浏览器窗口是聚焦的。
  await send("Emulation.setFocusEmulationEnabled", { enabled: true }).catch(() => {});
  await send("Page.bringToFront").catch(() => {});
  await sleep(300);
  await send("Browser.grantPermissions", {
    origin: new URL(APP).origin,
    permissions: ["clipboardReadWrite", "clipboardSanitizedWrite"],
  }).catch(() => {});
  await click("复制全部");
  await sleep(700);
  const pageAfterCopy = await evaluate("document.body.innerText");
  check("复制全部有反馈", pageAfterCopy.includes("已复制"),
        pageAfterCopy.includes("复制失败") ? "（界面报复制失败）" : "");
  const clipboard = await evaluate("navigator.clipboard.readText().catch(() => null)");
  if (clipboard) console.log("剪贴板内容：\n" + clipboard.split("\n").slice(0, 3).join("\n"));
  check("剪贴板里是建议正文", Boolean(clipboard) && clipboard.includes("自检"),
        clipboard ? "" : "（读不到剪贴板，可能未授权）");
  await shot("focus-2-after.png");

  const ok = results.every(Boolean);
  console.log(ok ? "\n换方向与复制均符合预期" : "\n存在不符合项");
  process.exit(ok ? 0 : 1);
}

main().catch((err) => { console.error(err); process.exit(1); });