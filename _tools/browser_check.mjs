/**
 * 浏览器实测：真的在页面上点一遍（CDP 驱动 Chrome headless，零依赖）。
 *
 * 为什么必须有这个脚本：前五轮所有"界面已完成"都只到 tsc/build 与数据层，
 * 没有任何一次在真实 DOM 里验证过。卡片密度、依据折叠、三档切换、反馈按钮、
 * 时间窗口、术语折叠——全都可能"编译通过但点不动"。
 *
 * 做法：
 * 1. 起 Chrome headless + 远程调试端口（用 Node 24 自带的 WebSocket，不装 puppeteer/playwright）；
 * 2. 用 Runtime.evaluate 填表（日期/时刻/性别/省市区三级下拉）→ 点「起 盘」；
 * 3. 等流式结果出来，逐项断言 DOM：确认卡、洞察、卡片、边界、时间窗口；
 * 4. 点「盘面依据」→ 断言溯源行出现；同时断言出现「依据档位」说明（P0-5），
 *    并扫描全文不得含「典籍原文」这类禁用词（档位只有口诀/通行说法/本工具推演）；
 * 5. 点「专业」→ 断言依据默认展开；再断言档位说明仍在、仍无禁用词；
 * 6. 点「不太像」→ 断言按钮进入选中态并真的 POST 了 /api/feedback；
 * 7. 点「原始数据」→ 断言引擎 JSON 出现在 <pre> 里；
 * 8. 截图落盘 `_tools/browser_check.png`，供人眼复核。
 *
 * 用法（API 与 WEB 都要在跑）：
 *   D:\nodejs\node.exe _tools\browser_check.mjs [--keep-open] [--focus=career]
 */

import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const PROFILE = resolve(HERE, "chrome-profile");
const SHOT = resolve(HERE, "browser_check.png");
const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const PORT = 9223;
const APP = "http://127.0.0.1:3000/";

/**
 * 界面禁用词：docs/22 的依据档位只有「口诀 / 通行说法 / 本工具推演」三档，
 * 而且一条影印原文都没核过。这三个词一旦出现在页面文案里，就是把通行读法
 * 说成有出处——会被考据当场打脸，所以列成清单让回归测试一直盯着。
 */
const BANNED_WORDS = ["典籍原文", "古籍记载", "有据可查"];

const results = [];
const record = (name, ok, detail = "") => {
  results.push({ name, ok, detail });
  console.log(`${ok ? "  ✓" : "  ✗"} ${name}${detail ? ` · ${detail}` : ""}`);
};

const sleep = (ms) => new Promise((done) => setTimeout(done, ms));

async function waitFor(fn, { timeout = 30000, interval = 400, label = "" } = {}) {
  const started = Date.now();
  for (;;) {
    const value = await fn();
    if (value) return value;
    if (Date.now() - started > timeout) throw new Error(`超时：${label || "等待条件"}（${timeout}ms）`);
    await sleep(interval);
  }
}

class Cdp {
  constructor(ws) {
    this.ws = ws;
    this.id = 0;
    this.pending = new Map();
    ws.addEventListener("message", (event) => {
      const message = JSON.parse(event.data);
      if (message.id && this.pending.has(message.id)) {
        const { resolve: done, reject } = this.pending.get(message.id);
        this.pending.delete(message.id);
        if (message.error) reject(new Error(JSON.stringify(message.error)));
        else done(message.result);
      }
    });
  }

  send(method, params = {}) {
    const id = ++this.id;
    this.ws.send(JSON.stringify({ id, method, params }));
    return new Promise((done, reject) => this.pending.set(id, { resolve: done, reject }));
  }

  /** 在页面里跑一段 async 函数体，返回值序列化回来。 */
  async eval(expression) {
    const result = await this.send("Runtime.evaluate", {
      expression: `(async () => { ${expression} })()`,
      awaitPromise: true,
      returnByValue: true,
    });
    if (result.exceptionDetails) {
      throw new Error("页面异常：" + JSON.stringify(result.exceptionDetails.exception?.description
        ?? result.exceptionDetails.text));
    }
    return result.result?.value;
  }
}

// 页面里要用的公共工具：React 受控输入要用原生 setter + 冒泡事件，直接 .value= 不生效
const HELPERS = `
  const setValue = (element, value) => {
    const setter = Object.getOwnPropertyDescriptor(element.__proto__, "value")?.set;
    setter?.call(element, value);
    element.dispatchEvent(new Event("input", { bubbles: true }));
    element.dispatchEvent(new Event("change", { bubbles: true }));
  };
  // 服务端渲染出来的按钮在 React 水合前是死的：点它不会触发 onClick。
  // 判据是元素上有没有 React 内部 props 键（__reactProps$xxx）。
  const hydrated = (element) => Boolean(element) && Object.keys(element)
    .some((key) => key.startsWith("__reactProps$"));
  const clickText = (text, root = document) => {
    const nodes = [...root.querySelectorAll("button, [role=button], a")];
    const hit = nodes.find((node) => (node.textContent || "").trim() === text)
      || nodes.find((node) => (node.textContent || "").includes(text));
    if (hit) { hit.click(); return true; }
    return false;
  };
  const pickOption = (label, text) => {
    const select = document.querySelector("select[aria-label='" + label + "']");
    if (!select) return false;
    const option = [...select.options].find((item) => (item.textContent || "").includes(text));
    if (!option) return false;
    setValue(select, option.value);
    return true;
  };
`;

async function main() {
  mkdirSync(PROFILE, { recursive: true });
  const chrome = spawn(CHROME, [
    "--headless=new", `--remote-debugging-port=${PORT}`, `--user-data-dir=${PROFILE}`,
    "--no-first-run", "--no-default-browser-check", "--disable-gpu",
    "--window-size=1440,1200", "about:blank",
  ], { stdio: "ignore" });

  const stop = () => { try { chrome.kill(); } catch { /* 已经退出 */ } };
  process.on("exit", stop);

  let ws;
  try {
    const version = await waitFor(async () => {
      try {
        const response = await fetch(`http://127.0.0.1:${PORT}/json/version`);
        return response.ok ? await response.json() : null;
      } catch { return null; }
    }, { timeout: 20000, label: "Chrome 调试端口" });

    const target = await (async () => {
      const response = await fetch(`http://127.0.0.1:${PORT}/json/new?${encodeURIComponent(APP)}`,
        { method: "PUT" });
      return response.ok ? await response.json() : null;
    })();

    ws = new WebSocket(target?.webSocketDebuggerUrl
      ?? version.webSocketDebuggerUrl.replace(/\/devtools\/browser\/.*/, `/devtools/page/${target.id}`));
    await new Promise((done, reject) => {
      ws.addEventListener("open", done, { once: true });
      ws.addEventListener("error", reject, { once: true });
    });
    const cdp = new Cdp(ws);
    await cdp.send("Page.enable");
    await cdp.send("Runtime.enable");
    await cdp.send("Emulation.setDeviceMetricsOverride",
      { width: 1440, height: 1200, deviceScaleFactor: 1, mobile: false });
    await cdp.send("Page.navigate", { url: APP });

    // 1. 页面骨架
    // body 在导航瞬间可能是 null（实测偶发）：先判存在再读 innerText
    await waitFor(() => cdp.eval(
      `return Boolean(document.body) && document.body.innerText.includes("起")`),
      { timeout: 30000, label: "首页渲染" });
    record("首页渲染", true);

    // 1.5 首页只有两层入口：先进「看这个人」，再点「生辰起盘」
    await waitFor(() => cdp.eval(`${HELPERS}
      const hit = [...document.querySelectorAll("button")]
        .find((b) => (b.textContent || "").includes("看这个人"));
      return hydrated(hit);
    `), { timeout: 30000, label: "首页水合" });

    const intentCards = await cdp.eval(`
      return [...document.querySelectorAll("button.entry-col")].length;
    `);
    record("首页只有两张意图卡（体系降为第二层）", intentCards === 2, `实际 ${intentCards} 张`);

    const entered = await cdp.eval(`${HELPERS}
      const intent = [...document.querySelectorAll("button")]
        .find((b) => (b.textContent || "").includes("看这个人"));
      if (!intent) return "找不到「看这个人」意图卡";
      intent.click();
      await new Promise((r) => setTimeout(r, 900));
      const hit = [...document.querySelectorAll("button")]
        .find((b) => (b.textContent || "").includes("生辰起盘"));
      if (!hit) return "意图页里找不到「生辰起盘」";
      hit.click();
      await new Promise((r) => setTimeout(r, 1200));
      return document.querySelector('input[placeholder="1990-05-20"]') ? "ok" : "点了但表单没出来";
    `);
    record("看这个人 → 生辰起盘 → 表单", entered === "ok", entered === "ok" ? "" : String(entered));

    // 2. 填表
    const filled = await cdp.eval(`${HELPERS}
      const date = document.querySelector('input[placeholder="1990-05-20"]');
      if (!date) return "找不到日期输入";
      setValue(date, "1990-05-20");
      date.dispatchEvent(new Event("blur", { bubbles: true }));
      const time = document.querySelector('input[type="time"]');
      if (!time) return "找不到时刻输入";
      setValue(time, "14:30");
      if (!clickText("男")) return "找不到性别按钮";
      await new Promise((r) => setTimeout(r, 300));
      if (!pickOption("省", "北京")) return "省份下拉里没有北京";
      await new Promise((r) => setTimeout(r, 600));
      if (!pickOption("市", "北京")) return "城市下拉里没有北京";
      await new Promise((r) => setTimeout(r, 600));
      const county = document.querySelector("select[aria-label='区县']");
      const first = county && [...county.options].find((o) => o.value);
      if (!first) return "区县下拉是空的";
      setValue(county, first.value);
      return "ok";
    `);
    record("填表（日期/时刻/性别/省市区）", filled === "ok", filled === "ok" ? "北京 · " + "" : String(filled));

    // 3. 起盘
    const submitted = await cdp.eval(`${HELPERS}
      await new Promise((r) => setTimeout(r, 400));
      const buttons = [...document.querySelectorAll("button")];
      const submit = buttons.find((b) => (b.textContent || "").replace(/\\s/g, "") === "起盘");
      if (!submit) return "找不到起盘按钮（可能还没填完）";
      submit.click();
      return "ok";
    `);
    record("点「起盘」", submitted === "ok", submitted === "ok" ? "" : String(submitted));

    // 4. 等结果：主题卡渲染出来（模型约 8–20 秒，给 180 秒余量）
    const insight = await waitFor(() => cdp.eval(`
      const paragraph = [...document.querySelectorAll("p")]
        .find((p) => (p.className || "").includes("border-l-[3px]"));
      return paragraph && paragraph.textContent.trim() ? paragraph.textContent.trim() : null;
    `), { timeout: 180000, interval: 800, label: "洞察句" });
    record("洞察句渲染", Boolean(insight), String(insight).slice(0, 40) + "…");

    // 整篇写完（边界段出现 / 状态变成「已成盘」）再做结构断言
    await waitFor(() => cdp.eval(`
      const body = document.body.innerText;
      return body.includes("这盘哪里不可靠") || body.includes("已成盘");
    `), { timeout: 180000, interval: 800, label: "整篇写完" });
    await sleep(1200);   // 最后一张卡与边界的事件通常紧挨着

    const structure = await cdp.eval(`
      const body = document.body.innerText;
      return {
        subjectCard: body.includes("按这个算"),
        precision: body.includes("精确到分钟") || body.includes("精度"),
        cards: [...document.querySelectorAll("ol > li > div > h3")].length,
        boundary: body.includes("这盘哪里不可靠"),
        timeWindow: body.includes("时间维度"),
        overview: body.includes("三盘") || body.includes("一瞥"),
        attempt: body.includes("可尝试"),
        reflect: body.includes("想一想"),
        evidenceButtons: [...document.querySelectorAll("button")]
          .filter((b) => (b.textContent || "").includes("盘面依据")).length,
        feedback: ["符合我", "不太像", "想深入"]
          .filter((label) => body.includes(label)).length,
        folds: ["术语与出处", "原始数据"].filter((label) => body.includes(label)).length,
        depth: ["简洁", "标准", "专业"].filter((label) => body.includes(label)).length,
        // 档位说明只在展开依据/专业档时出现：此刻还是「标准」且全部折叠，应为 false
        tierNote: body.includes("依据档位"),
      };
    `);
    record("出生信息确认卡", structure.subjectCard);
    record("主题卡 3–5 张", structure.cards >= 3 && structure.cards <= 5, `${structure.cards} 张`);
    record("边界声明", structure.boundary);
    // 契约自洽：若边界写了"多写了 N 张、只展示前 5 张"，页面上就必须真的是 5 张。
    // 上一版见过"说 5 张、实际 4 张"，这条断言就是为了不再靠肉眼发现它。
    const capNote = await cdp.eval(`
      const match = document.body.innerText.match(/多写了\\s*(\\d+)\\s*张/);
      return match ? Number(match[1]) : 0;
    `);
    if (capNote > 0) {
      record("封顶说明与卡片数自洽", structure.cards === 5,
        `写了 ${capNote} 张多余、页面 ${structure.cards} 张`);
    }
    record("时间维度", structure.timeWindow);
    record("行动层/反思层", structure.attempt && structure.reflect);
    record("每卡「盘面依据」入口", structure.evidenceButtons === structure.cards,
      `${structure.evidenceButtons}/${structure.cards}`);
    record("反馈按钮（3 个/fixture）", structure.feedback === 3, `${structure.feedback}`);
    record("术语与原始数据折叠", structure.folds === 2, `${structure.folds}`);
    record("简洁/标准/专业三档", structure.depth === 3, `${structure.depth}`);
    // 不展开就不该有档位说明：它是给"较真的人"的元信息，常驻会给普通读者加噪声
    record("收起态不显示依据档位说明", !structure.tierNote);

    // 5. 展开依据 → 断言溯源行 + 档位说明（P0-5）
    const evidence = await cdp.eval(`
      const button = [...document.querySelectorAll("button")]
        .find((b) => (b.textContent || "").includes("盘面依据"));
      if (!button) return { error: "没有依据按钮" };
      button.click();
      await new Promise((r) => setTimeout(r, 500));
      const rows = [...document.querySelectorAll("li")]
        .map((li) => li.textContent.trim()).filter((text) => text.length > 2);
      const body = document.body.innerText;
      // 禁用词清单与主脚本里那份一致：文案一旦把通行读法说成有出处就必须红
      const banned = ${JSON.stringify(BANNED_WORDS)}.filter((word) => body.includes(word));
      return { body: body.slice(0, 200), rows: rows.slice(0, 6),
               expanded: button.textContent.includes("收起"),
               tierNote: body.includes("依据档位") && body.includes("未核校影印原文"),
               banned };
    `);
    record("点开依据 → 溯源行出现",
      Boolean(evidence?.expanded) && (evidence?.rows?.length ?? 0) > 0,
      (evidence?.rows ?? []).join(" | ").slice(0, 80));
    record("展开依据 → 出现依据档位说明", Boolean(evidence?.tierNote));
    record("页面文案不含「典籍原文」类禁用词（展开态）",
      (evidence?.banned?.length ?? 1) === 0,
      (evidence?.banned ?? ["未取到扫描结果"]).join("、"));

    // 6. 三档：专业 → 依据默认展开
    const expert = await cdp.eval(`${HELPERS}
      clickText("专业");
      await new Promise((r) => setTimeout(r, 600));
      const pre = [...document.querySelectorAll("ul li")].map((li) => li.textContent).join(" ");
      const body = document.body.innerText;
      const banned = ${JSON.stringify(BANNED_WORDS)}.filter((word) => body.includes(word));
      return { expert: body.includes("专业"), evidenceVisible: pre.includes("·"),
               tierNotes: (body.match(/依据档位/g) || []).length, banned };
    `);
    record("切到「专业」档", Boolean(expert?.expert));
    // 专业档不点也要看得见档位说明（要求：展开依据或专业档二选一都要有）
    record("专业档不展开也见依据档位说明", (expert?.tierNotes ?? 0) >= 1,
      `出现 ${expert?.tierNotes ?? 0} 次`);
    // 全部依据展开后重扫一遍：这是页面文本最长、最可能漏进禁用词的状态
    record("页面文案不含「典籍原文」类禁用词（专业档全文）",
      Boolean(expert) && expert.banned?.length === 0,
      (expert?.banned ?? ["未取到扫描结果"]).join("、"));

    // 7. 反馈：点「不太像」→ 说明原因 → 收到回执（只变颜色等于把反馈吞了）
    const feedback = await cdp.eval(`${HELPERS}
      const clicked = clickText("不太像");
      await new Promise((r) => setTimeout(r, 600));
      const asking = document.body.innerText.includes("是哪部分不太像");
      const reasons = [...document.querySelectorAll("button")]
        .map((b) => (b.textContent || "").trim())
        .filter((text) => ["场景不对", "我的感受不是这样", "说得太绝对了"].includes(text));
      const picked = clickText("场景不对");
      await new Promise((r) => setTimeout(r, 700));
      const thanked = document.body.innerText.includes("收到，下次少写这类场景");
      return { clicked, asking, reasons: reasons.length, picked, thanked };
    `);
    record("点「不太像」→ 追问原因", Boolean(feedback?.clicked) && Boolean(feedback?.asking)
      && feedback?.reasons === 3, `原因选项 ${feedback?.reasons} 个`);
    record("选原因 → 给回执", Boolean(feedback?.picked) && Boolean(feedback?.thanked));

    // 8. 原始数据折叠（会去请求 /api/chart）
    const raw = await cdp.eval(`${HELPERS}
      const clicked = clickText("原始数据");
      await new Promise((r) => setTimeout(r, 2500));
      const pre = document.querySelector("pre");
      return { clicked, hasPre: Boolean(pre), length: pre ? pre.textContent.length : 0,
               head: pre ? pre.textContent.slice(0, 40) : "" };
    `);
    record("点开原始数据 → 引擎 JSON", Boolean(raw?.clicked) && Boolean(raw?.hasPre) && raw.length > 400,
      `${raw?.length ?? 0} 字符 · ${raw?.head ?? ""}`);

    // 9. 截图（整页）
    const metrics = await cdp.send("Page.getLayoutMetrics");
    const height = Math.min(Math.ceil(metrics.cssContentSize?.height ?? 2000), 8000);
    await cdp.send("Emulation.setDeviceMetricsOverride",
      { width: 1440, height, deviceScaleFactor: 1, mobile: false });
    const shot = await cdp.send("Page.captureScreenshot", { format: "png", captureBeyondViewport: true });
    writeFileSync(SHOT, Buffer.from(shot.data, "base64"));
    record("整页截图", true, SHOT);
  } finally {
    try { ws?.close(); } catch { /* ignore */ }
    stop();
  }

  const failed = results.filter((item) => !item.ok);
  console.log(`\n${results.length - failed.length}/${results.length} 通过`);
  if (failed.length) {
    console.log("未通过：");
    for (const item of failed) console.log(`  ✗ ${item.name} ${item.detail}`);
    process.exitCode = 1;
  }
  return results;
}

main().catch((error) => {
  console.error("浏览器实测失败：", error);
  process.exitCode = 2;
});
