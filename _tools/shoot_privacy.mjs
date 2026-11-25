/**
 * 出站告知的可见性：入口按钮下那句、报告页页脚那个折叠块。
 *
 * 为什么值得单独截图：这不是装饰，是"按下之前就知道什么会被发出去"。
 * 一句藏在免责声明里的话等于没说，所以它必须在提交按钮下面。
 *
 * 用法：node _tools/shoot_privacy.mjs [输出目录]
 */
import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";

const OUT = process.argv[2] ?? "_tools/shots";
const HTTP = "http://127.0.0.1:9222";
const APP = process.env.APP_URL ?? "http://127.0.0.1:3000/";
const NOTE = "做不到匿名";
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
    await sleep(450);
    const res = await send("Page.captureScreenshot", { format: "png" });
    writeFileSync(join(OUT, name), Buffer.from(res.result.data, "base64"));
    console.log(`saved ${OUT}/${name}`);
  };
  const click = (label) => evaluate(`
    (() => {
      const want = ${JSON.stringify(label)};
      const norm = (s) => s.replace(/\\s/g, "");
      // 精确匹配优先：页头的「观象」与提交按钮的「观 象」只差一个空格，模糊匹配会点错
      const all = [...document.querySelectorAll("button,a")];
      const el = all.find((b) => b.textContent.trim() === want)
        || all.find((b) => norm(b.textContent) === norm(want));
      if (!el) return false;
      el.click();
      return true;
    })()
  `);
  /** 首页入口卡：整张卡可点，标题单独取 */
  const clickEntry = (title) => evaluate(`
    (() => {
      const want = ${JSON.stringify(title)};
      const t = [...document.querySelectorAll(".entry-title")].find((n) => n.textContent.trim() === want);
      if (!t) return false;
      const card = t.closest("button,a,[role=button]") || t.parentElement;
      if (!card) return false;
      card.click();
      return true;
    })()
  `);
  /** 说明必须在提交按钮**之后**紧挨着，不能只在别处出现 */
  const noteAfterSubmit = (label) => evaluate(`
    (() => {
      const want = ${JSON.stringify(label)};
      const btn = [...document.querySelectorAll("button")]
        .find((b) => b.textContent.trim() === want);
      if (!btn) return { found: false, why: "找不到提交按钮" };
      const box = btn.parentElement;
      const text = box ? box.innerText : "";
      return { found: text.includes(${JSON.stringify(NOTE)}), text: text.split("\\n").slice(0, 4) };
    })()
  `);

  await send("Page.enable");
  await send("Runtime.enable");
  await send("Page.navigate", { url: APP });
  await sleep(2500);

  // 三个入口逐个看：说明是共享组件，但共享的前提是"三处都真的渲染了"
  for (const [entry, submitLabel, file, height] of [
    ["生辰起盘", "起 盘", "privacy-1-chart.png", 1700],
    ["星座观象", "观 象", "privacy-2-zodiac.png", 1600],
    ["塔罗开牌", "洗 牌 · 抽 牌", "privacy-3-tarot.png", 1500],
  ]) {
    const opened = await clickEntry(entry);
    await sleep(1400);
    check(`${entry} 能进入入口页`, opened === true);
    const state = await noteAfterSubmit(submitLabel);
    check(`${entry} 的提交按钮下能看到出站说明`, state?.found === true, JSON.stringify(state?.text ?? []));
    await shot(file, height);
    await click("← 换一个");
    await sleep(900);
  }

  // 报告页页脚：读完一份之后回看"这份报告的数据去了哪里"
  await clickEntry("塔罗开牌");
  await sleep(1200);
  await click("三张 · 过去现在未来");
  await evaluate(`
    (() => {
      const label = [...document.querySelectorAll("span")]
        .find((s) => s.textContent.trim() === "你在问什么");
      if (!label) return false;
      const card = label.parentElement.querySelectorAll("button")[0];
      if (!card) return false;
      card.click();
      return true;
    })()
  `);
  await sleep(400);
  const submitted = await click("洗 牌 · 抽 牌");
  check("能提交一次抽牌", submitted === true);
  // 两段流：解读完成后出现「看四段报告」
  let reportReady = false;
  let lastSeen = "";
  for (let i = 0; i < 40; i++) {
    await sleep(1500);
    const state = await evaluate(`
      (() => {
        // 不限定标签：这个入口可能是 button，也可能是 div/a
        const el = [...document.querySelectorAll("button,a,[role=button],div")]
          .find((n) => n.textContent.includes("看四段报告"));
        if (el) return "ready";
        return document.body.innerText.slice(-160);
      })()
    `);
    if (state === "ready") { reportReady = true; break; }
    lastSeen = String(state);
  }
  check("解读完成后能进报告页", reportReady, reportReady ? "" : `尾部文字：${lastSeen.replace(/\s+/g, " ").slice(-80)}`);
  if (reportReady) {
    // 报告是 target=_blank 的新标签页；脚本只连着一个页面，所以取 href 自己跳
    const href = await evaluate(`
      (() => {
        const a = [...document.querySelectorAll("a")]
          .find((n) => n.textContent.includes("看四段报告"));
        return a ? a.getAttribute("href") : null;
      })()
    `);
    check("拿到报告地址", Boolean(href), href ?? "");
    if (href) {
      await send("Page.navigate", { url: new URL(href, APP).href });
      await sleep(5000);
      const fold = await evaluate(`
        (() => {
          const s = [...document.querySelectorAll("summary")]
            .find((n) => n.textContent.includes("这份报告的数据去了哪里"));
          if (!s) return null;
          s.click();
          return s.parentElement.innerText.slice(0, 120);
        })()
      `);
      check("报告页有「数据去了哪里」折叠块", Boolean(fold), JSON.stringify(fold));
      await shot("privacy-4-report-footer.png", 2400);
    }
  }

  const bad = results.filter((r) => !r).length;
  console.log(bad === 0 ? "\n判定：通过" : `\n判定：失败（${bad} 项）`);
  ws.close();
  process.exit(bad === 0 ? 0 : 1);
}

main().catch((err) => { console.error(err); process.exit(1); });
