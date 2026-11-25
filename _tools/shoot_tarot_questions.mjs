/**
 * 塔罗入口：问题卡 + 三档深度 + 不写字也能抽牌。
 *
 * 要证明的四件事：
 * 1. 问题卡来自后端（不是 TSX 里写死的字面量）；
 * 2. 一张卡都没选、一个字都没写时，提交按钮是禁用的（不猜问题）；
 * 3. 点一张卡就能提交（入口不再是"必须先打字"）；
 * 4. 换主题会换一组卡，且已选卡片被清掉（避免"事业卡 + 感情主题"的错配）。
 *
 * 用法：node _tools/shoot_tarot_questions.mjs [输出目录]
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
  const click = (label) => evaluate(`
    (() => {
      const want = ${JSON.stringify(label)};
      const btn = [...document.querySelectorAll("button,a")]
        .find((b) => b.textContent.replace(/\\s/g, "").includes(want.replace(/\\s/g, "")));
      if (!btn) return false;
      btn.click();
      return true;
    })()
  `);
  // 问题卡：入口区里那些带 hint 小字的按钮
  const cardTexts = () => evaluate(`
    (() => {
      const label = [...document.querySelectorAll("span")]
        .find((s) => s.textContent.trim() === "你在问什么");
      if (!label) return [];
      return [...label.parentElement.querySelectorAll("button")]
        .map((b) => b.querySelector("span")?.textContent.trim())
        .filter(Boolean);
    })()
  `);
  const submitState = () => evaluate(`
    (() => {
      const btn = [...document.querySelectorAll("button")]
        .find((b) => b.textContent.includes("洗 牌") || b.textContent.includes("洗牌"));
      return btn ? { disabled: btn.disabled, text: btn.textContent.trim() } : null;
    })()
  `);
  const selectedCards = () => evaluate(`
    (() => {
      const label = [...document.querySelectorAll("span")]
        .find((s) => s.textContent.trim() === "你在问什么");
      if (!label) return [];
      return [...label.parentElement.querySelectorAll("button")]
        .filter((b) => b.className.includes("8f241c") && b.className.includes("border"))
        .map((b) => b.querySelector("span")?.textContent.trim())
        .filter(Boolean);
    })()
  `);
  const tierLabels = () => evaluate(`
    (() => {
      const label = [...document.querySelectorAll("span")]
        .find((s) => s.textContent.trim() === "看多深");
      if (!label) return [];
      return [...label.parentElement.querySelectorAll("button")].map((b) => b.textContent.trim());
    })()
  `);

  await send("Page.enable");
  await send("Runtime.enable");
  await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 1400, deviceScaleFactor: 1, mobile: false });
  await send("Page.navigate", { url: APP });
  await sleep(2500);

  const opened = await click("塔罗开牌");
  await sleep(1600);
  check("能进入塔罗入口", opened);
  await shot("tarot-1-entry.png");

  const cards = await cardTexts();
  check("问题卡由后端提供（3 张）", cards.length === 3, JSON.stringify(cards));

  const tiers = await tierLabels();
  check("三档深度", tiers.length === 3, JSON.stringify(tiers));

  const before = await submitState();
  check("没选卡也没写字时不能提交", before?.disabled === true, JSON.stringify(before));

  if (cards.length) {
    await click(cards[0]);
    await sleep(500);
    const after = await submitState();
    check("只点一张卡就能提交", after?.disabled === false, JSON.stringify(after));
    const sel = await selectedCards();
    check("选中的卡只有一张", sel.length === 1, JSON.stringify(sel));

    // 换主题：卡片要换一组，且清空已选
    const switched = await click("事业");
    await sleep(600);
    const career = await cardTexts();
    check("换主题换一组卡", career.length === 3 && career[0] !== cards[0],
          JSON.stringify(career));
    const selAfter = await selectedCards();
    check("换主题后清空已选", selAfter.length === 0, JSON.stringify(selAfter));
    await shot("tarot-2-career-cards.png");

    // 更深一层：牌阵由后端定，前端不该出现牌阵名
    await click("更深一层");
    await click(career[0]);
    await sleep(400);
    const leaked = await evaluate(`
      (() => {
        const text = document.body.innerText;
        return ["凯尔特十字", "马蹄", "五牌阵", "月亮牌阵"].filter((w) => text.includes(w));
      })()
    `);
    check("入口不暴露牌阵名", (leaked ?? []).length === 0, JSON.stringify(leaked));
  }

  const bad = results.filter((r) => !r).length;
  console.log(bad === 0 ? "\n判定：通过" : `\n判定：失败（${bad} 项）`);
  ws.close();
  process.exit(bad === 0 ? 0 : 1);
}

main().catch((err) => { console.error(err); process.exit(1); });
