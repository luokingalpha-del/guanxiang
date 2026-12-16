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
 * 8. 真结果的两宽截图与完整 DOM 审计写入 `_tools/_scratch/mockups/`。
 *
 * 用法（API 与 WEB 都要在跑）：
 *   node _tools/browser_check.mjs
 */

import { spawn } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const MOCKUPS = resolve(HERE, "_scratch", "mockups");
const PROFILE = resolve(HERE, "_scratch", `p3-chart-chrome-${process.pid}`);
const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const APP = "http://127.0.0.1:3000/";
// engine/orchestrator/cards.py 的 CARD_MIN / CARD_MAX。
const BIRTH_CARD_MIN = 3;
const BIRTH_CARD_MAX = 4;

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
        const { resolve: done, reject, stopTimer } = this.pending.get(message.id);
        clearTimeout(stopTimer);
        this.pending.delete(message.id);
        if (message.error) reject(new Error(JSON.stringify(message.error)));
        else done(message.result);
      }
    });
  }

  send(method, params = {}) {
    const id = ++this.id;
    return new Promise((done, reject) => {
      const stopTimer = setTimeout(() => {
        this.pending.delete(id);
        reject(new Error(`Chrome 调试请求超时：${method}`));
      }, 15000);
      this.pending.set(id, { resolve: done, reject, stopTimer });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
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

export async function monitorBrowser(ws, cdp) {
  const errors = [];
  const posts = [];
  const known = new Map();
  ws.addEventListener("message", ({ data }) => {
    const { method, params } = JSON.parse(data);
    if (method === "Runtime.exceptionThrown") errors.push("运行时异常");
    if (method === "Runtime.consoleAPICalled" && params.type === "error") errors.push("console.error");
    if (method === "Log.entryAdded" && params.entry.level === "error") {
      errors.push(`浏览器日志 ${params.entry.source}`);
    }
    if (method === "Network.requestWillBeSent" && params.request.method === "POST") {
      const path = new URL(params.request.url).pathname;
      if (path === "/api/reading" || path === "/api/feedback") {
        const entry = { path, status: null, finished: false };
        posts.push(entry);
        known.set(params.requestId, entry);
      }
    }
    if (method === "Network.responseReceived" && known.has(params.requestId)) {
      known.get(params.requestId).status = params.response.status;
    }
    if (method === "Network.loadingFinished" && known.has(params.requestId)) {
      known.get(params.requestId).finished = true;
    }
  });
  for (const domain of ["Runtime", "Log", "Network"]) await cdp.send(`${domain}.enable`);
  await cdp.send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
  return {
    errors, posts,
    async readingDone() {
      const requestId = await waitFor(() => [...known].find(([, post]) =>
        post.path === "/api/reading" && post.finished)?.[0], { label: "等待 SSE 完成" });
      const reply = await cdp.send("Network.getResponseBody", { requestId });
      const body = reply.base64Encoded ? Buffer.from(reply.body, "base64").toString("utf8") : reply.body;
      const events = body.split(/\r?\n\r?\n/);
      const payload = (frame) => {
        const line = frame?.split(/\r?\n/).find(item => item.startsWith("data: "));
        return line ? JSON.parse(line.slice(6)) : null;
      };
      const result = payload(events.find(frame => /^event: done(?:\r?\n)/.test(frame)));
      const indices = new Set(events.filter(frame => /^event: card(?:\r?\n)/.test(frame))
        .map(frame => payload(frame)?.index).filter(Number.isInteger));
      return result ? { ...result, cards: indices.size } : null;
    },
  };
}

export async function captureReading(cdp, kind, width, monitor, record) {
  const height = width === 390 ? 844 : 1200;
  await cdp.send("Emulation.setDeviceMetricsOverride",
    { width, height, deviceScaleFactor: 1, mobile: width === 390 });
  await cdp.eval("await document.fonts.ready; window.scrollTo(0, 0); return true;");
  const source = readFileSync(resolve(HERE, "design_audit.mjs"), "utf8");
  const start = source.indexOf("function auditInPage()");
  const end = source.indexOf("\nconst cdp = await Cdp.open");
  if (start < 0 || end < start) throw new Error("找不到原始设计审计函数");
  const audit = await cdp.eval(`return (${source.slice(start, end).trim()})();`);
  const outsideSmall = await cdp.eval(`
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    const found = [];
    while (walker.nextNode()) {
      const node = walker.currentNode;
      const el = node.parentElement;
      if (!node.textContent.trim() || !el || el.closest(".p3-reading-rail")) continue;
      const bounds = el.getBoundingClientRect();
      if (bounds.width && bounds.height && getComputedStyle(el).visibility !== "hidden" &&
          parseFloat(getComputedStyle(el).fontSize) < 12) found.push(node.textContent.trim().slice(0, 24));
    }
    return found;
  `);
  const layout = await cdp.send("Page.getLayoutMetrics");
  // Capture the plate and the opening of the article. Audit the entire DOM even if the article keeps going.
  const clip = { x: 0, y: 0, width, height: Math.min(2750, Math.ceil(layout.cssContentSize.height)), scale: 1 };
  mkdirSync(MOCKUPS, { recursive: true });
  const name = `p3-${kind}-${width}`;
  writeFileSync(resolve(MOCKUPS, `${name}-audit.json`),
    JSON.stringify({ ...audit, outsideSmall, screenshot: clip, errors: monitor.errors, posts: monitor.posts }, null, 2));
  record(`${width} 全页设计审计`,
    audit.text.fail === 0 && audit.text.distinctSizes <= 7 && !audit.overflowX && outsideSmall.length === 0,
    `违规 ${audit.text.fail} / ${audit.text.distinctSizes} 档 / 盘外小字 ${outsideSmall.length} / 横滚 ${audit.overflowX}`);
  const shot = await cdp.send("Page.captureScreenshot", { format: "png", captureBeyondViewport: true, clip });
  writeFileSync(resolve(MOCKUPS, `${name}.png`), Buffer.from(shot.data, "base64"));
  record(`${width} 盘面与正文实页截图`, true, `${clip.width}×${clip.height}`);
}

async function main() {
  mkdirSync(PROFILE, { recursive: true });
  const chrome = spawn(CHROME, [
    "--headless=new", "--remote-debugging-port=0", `--user-data-dir=${PROFILE}`,
    "--no-first-run", "--no-default-browser-check", "--hide-scrollbars", "--disable-gpu",
    "--window-size=1440,1200", "about:blank",
  ], { stdio: "ignore" });

  const stop = () => { try { chrome.kill(); } catch { /* 已经退出 */ } };
  process.on("exit", stop);

  let ws;
  try {
    const connection = await waitFor(async () => {
      if (chrome.exitCode !== null) throw new Error(`Chrome 启动退出 ${chrome.exitCode}`);
      try {
        const port = Number(readFileSync(resolve(PROFILE, "DevToolsActivePort"), "utf8").split(/\r?\n/)[0]);
        if (!Number.isInteger(port) || port <= 0) return null;
        const response = await fetch(`http://127.0.0.1:${port}/json/version`);
        return response.ok ? { port, version: await response.json() } : null;
      } catch { return null; }
    }, { timeout: 20000, label: "Chrome 调试端口" });

    const target = await (async () => {
      const response = await fetch(`http://127.0.0.1:${connection.port}/json/new?${encodeURIComponent(APP)}`,
        { method: "PUT" });
      return response.ok ? await response.json() : null;
    })();

    ws = new WebSocket(target?.webSocketDebuggerUrl
      ?? connection.version.webSocketDebuggerUrl.replace(/\/devtools\/browser\/.*/, `/devtools/page/${target.id}`));
    await new Promise((done, reject) => {
      ws.addEventListener("open", done, { once: true });
      ws.addEventListener("error", reject, { once: true });
    });
    const cdp = new Cdp(ws);
    await cdp.send("Page.enable");
    const monitor = await monitorBrowser(ws, cdp);
    await cdp.send("Emulation.setDeviceMetricsOverride",
      { width: 1440, height: 1200, deviceScaleFactor: 1, mobile: false });
    await cdp.send("Page.navigate", { url: APP });

    // 1. 页面骨架
    // body 在导航瞬间可能是 null（实测偶发）：先判存在再读 innerText
    await waitFor(() => cdp.eval(
      `return Boolean(document.body) && document.body.innerText.includes("起")`),
      { timeout: 30000, label: "首页渲染" });
    record("首页渲染", true);

    await waitFor(() => cdp.eval(`${HELPERS}
      return hydrated(document.querySelector('.home-method'));
    `), { label: "首页水合" });
    const intents = await cdp.eval(`
      const sections = [...document.querySelectorAll('.home-intent')];
      return sections.length === 2
        && sections[0].querySelector('h2').textContent === '看这个人'
        && sections[1].querySelector('h2').textContent === '问这件事'
        && sections.every(section => section.querySelectorAll('.home-method').length === 2);
    `);
    record("首页两组意图各保留两个直达方式", intents);
    record("在「看这个人」直接选择「生辰起盘」", await cdp.eval(`${HELPERS}
      return clickText("生辰起盘", document.querySelector('[aria-labelledby="person"]') || document.querySelector('.home-intent'));
    `));
    await waitFor(() => cdp.eval("return Boolean(document.querySelector('#birth-date-self'));"), { label: "生辰表单" });

    // 2. 填表
    const filled = await cdp.eval(`${HELPERS}
      const date = document.querySelector('#birth-date-self');
      if (!date) return "找不到日期输入";
      setValue(date, "1990-05-20");
      date.dispatchEvent(new Event("blur", { bubbles: true }));
      const time = document.querySelector('#birth-time-self');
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
      const submit = document.querySelector("button[data-entry-submit]");
      if (!submit || submit.disabled || submit.textContent.trim() !== "起盘") return "起盘按钮仍禁用或定位失败";
      submit.click();
      return "ok";
    `);
    record("点「起盘」", submitted === "ok", submitted === "ok" ? "" : String(submitted));

    // 4. 等结果：主题卡渲染出来（模型约 8–20 秒，给 180 秒余量）
    const insight = await waitFor(() => cdp.eval(`
      const paragraph = document.querySelector('[data-testid="reading-verdict"]');
      return paragraph && paragraph.textContent.trim() ? paragraph.textContent.trim() : null;
    `), { timeout: 180000, interval: 800, label: "洞察句" });
    record("洞察句渲染", Boolean(insight), String(insight).slice(0, 40) + "…");

    // 整篇写完（边界段出现 / 状态变成「已成盘」）再做结构断言
    await waitFor(() => cdp.eval(`
      const body = document.body.innerText;
      return body.includes("已成盘");
    `), { timeout: 180000, interval: 800, label: "整篇写完" });
    await sleep(1200);   // 最后一张卡与边界的事件通常紧挨着

    const structure = await cdp.eval(`
      const body = document.body.innerText;
      return {
        subjectCard: body.includes("按这个算"),
        precision: body.includes("精确到分钟") || body.includes("精度"),
        cards: document.querySelectorAll("[data-reading-card]").length,
        mainClaims: document.querySelectorAll('[data-card-main-claim]:not([data-card-main-claim=""])').length,
        boundary: body.includes("这盘哪里不可靠"),
        timeWindow: body.includes("时间维度"),
        overview: body.includes("三盘") || body.includes("一瞥"),
        attempt: body.includes("可尝试"),
        reflect: body.includes("想一想"),
        evidenceButtons: document.querySelectorAll("[data-card-evidence]").length,
        feedback: ["符合我", "不太像", "想深入"]
          .filter((label) => body.includes(label)).length,
        folds: ["术语与出处", "原始数据"].filter((label) => body.includes(label)).length,
        depth: ["简洁", "标准", "专业"].filter((label) => body.includes(label)).length,
        // 档位说明只在展开依据/专业档时出现：此刻还是「标准」且全部折叠，应为 false
        tierNote: body.includes("依据档位"),
      };
    `);
    record("出生信息确认卡与输入精度", structure.subjectCard && structure.precision);
    record("三盘一瞥", structure.overview);
    record(`主题卡 ${BIRTH_CARD_MIN}–${BIRTH_CARD_MAX} 张`,
      structure.cards >= BIRTH_CARD_MIN && structure.cards <= BIRTH_CARD_MAX, `${structure.cards} 张`);
    record("边界声明", structure.boundary);
    // 若边界说明裁切了多余卡片，同时核验说明中的上限、引擎契约和可见卡片数。
    const capNote = await cdp.eval(`
      const text = document.body.innerText;
      const surplus = text.match(/多写了\\s*(\\d+)\\s*张/);
      const visible = text.match(/只展示前\\s*(\\d+)\\s*张/);
      return surplus ? { extra: Number(surplus[1]), limit: visible ? Number(visible[1]) : null } : null;
    `);
    if (capNote) {
      record("封顶说明与卡片数自洽", capNote.extra > 0 && capNote.limit === BIRTH_CARD_MAX && structure.cards === capNote.limit,
        `多写 ${capNote.extra} 张、说明上限 ${capNote.limit}、页面 ${structure.cards} 张`);
    }
    record("时间维度", structure.timeWindow);
    record("行动层/反思层", structure.attempt && structure.reflect);
    record("每卡「盘面依据」入口", structure.evidenceButtons === structure.cards,
      `${structure.evidenceButtons}/${structure.cards}`);
    record("每卡绑定主命题", structure.mainClaims === structure.cards,
      `${structure.mainClaims}/${structure.cards}`);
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
      const rows = [...button.closest("[data-reading-card]").querySelectorAll("[data-card-evidence-rows] li")]
        .map((li) => li.textContent.trim()).filter((text) => text.length > 2);
      const body = document.body.innerText;
      // 禁用词清单与主脚本里那份一致：文案一旦把通行读法说成有出处就必须红
      const banned = ${JSON.stringify(BANNED_WORDS)}.filter((word) => body.includes(word));
      return { body: body.slice(0, 200), rows: rows.slice(0, 6),
               expanded: button.getAttribute("aria-expanded") === "true",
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
      const body = document.body.innerText;
      const banned = ${JSON.stringify(BANNED_WORDS)}.filter((word) => body.includes(word));
      const controls = [...document.querySelectorAll("[data-card-evidence]")];
      return { expert: [...document.querySelectorAll('[aria-label="解读深度"] button')]
                 .some(button => button.textContent === "专业" && button.getAttribute("aria-pressed") === "true"),
               evidenceVisible: controls.length > 0 && controls.every(button =>
                 button.getAttribute("aria-expanded") === "true" &&
                 button.closest("[data-reading-card]").querySelector("[data-card-evidence-rows] li")),
               tierNotes: document.querySelectorAll("[data-evidence-tier]").length, banned };
    `);
    record("切到「专业」档且各卡依据默认展开", Boolean(expert?.expert && expert?.evidenceVisible));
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

    const feedbackResponse = await waitFor(() => monitor.posts.find((post) =>
      post.path === "/api/feedback" && post.status !== null), { label: "反馈 POST 回执" });
    record("反馈 POST 返回 2xx", feedbackResponse.status >= 200 && feedbackResponse.status < 300,
      `HTTP ${feedbackResponse.status}`);

    const terms = await cdp.eval(`${HELPERS}
      const first = clickText("术语与出处");
      await new Promise(requestAnimationFrame);
      const rows = document.querySelectorAll('[data-reading-glossary] li').length;
      const close = clickText("收起术语");
      await new Promise(requestAnimationFrame);
      return first && rows > 0 && close && !document.querySelector("[data-reading-glossary]");
    `);
    record("术语折叠展开有条目，收起后移除", terms);

    const raw = await cdp.eval(`${HELPERS} return clickText("原始数据");`);
    const rawLength = await waitFor(() => cdp.eval(`
      const pre = document.querySelector("[data-reading-raw]");
      if (!pre) return 0;
      const data = JSON.parse(pre.textContent);
      return data && typeof data === "object" ? pre.textContent.length : 0;
    `), { label: "原始数据返回" });
    record("点开原始数据 → 引擎 JSON", raw && rawLength > 400, `${rawLength} 字符`);
    record("收起原始数据", await cdp.eval(`${HELPERS} return clickText("收起原始数据");`));

    const palace = await waitFor(() => cdp.eval(`
      const grid = document.querySelector("[data-ziwei-grid]");
      if (!grid || !document.querySelector("[data-bazi-pillars]")) return null;
      const cells = [...grid.querySelectorAll("[data-palace]")];
      const other = cells.find(cell => cell.getAttribute("aria-pressed") === "false");
      if (!other) return null;
      other.dispatchEvent(new MouseEvent("mouseover", { bubbles: true }));
      await new Promise(requestAnimationFrame);
      const linked = cells.filter(cell => cell.dataset.linked === "true").length;
      other.dispatchEvent(new MouseEvent("mouseout", { bubbles: true }));
      other.click();
      await new Promise(requestAnimationFrame);
      const detail = document.querySelector("[data-palace-detail]").innerText;
      return { count: cells.length, linked, selected: other.getAttribute("aria-pressed") === "true",
        compactSize: getComputedStyle(document.querySelector('.p3-pillar-character')).fontSize,
        order: Array.from(document.querySelectorAll('[data-chart-kind]'), plate => plate.dataset.chartKind).slice(0, 2),
        detail: detail.includes(other.dataset.palace) && detail.includes("辅星") && detail.includes("长生") };
    `), { label: "桌面四柱、十二宫与细目" });
    record("紫微十二宫、三方四正与选宫细目", palace.count === 12 && palace.linked === 4 && palace.selected && palace.detail);
    record("桌面先八字再紫微，紧凑干支 36px", palace.order.join("/") === "bazi/ziwei" && palace.compactSize === "36px");
    const closed = await cdp.eval(`${HELPERS} return clickText("标准");`);
    record("切回标准阅读留档", closed);
    record("真结果 SSE POST 返回 2xx", monitor.posts.some((post) => post.path === "/api/reading"
      && post.status >= 200 && post.status < 300));
    const done = await monitor.readingDone();
    record("SSE 完成事件来自真模型且无降级", done?.writer === "llm" && done.degraded === false,
      `writer=${done?.writer ?? "缺失"} degraded=${done?.degraded ?? "缺失"} SSE 卡片索引数=${done?.cards ?? "缺失"}`);
    record("SSE 卡片索引数与页面张数一致", done?.cards === structure.cards, `${done?.cards ?? "缺失"}/${structure.cards}`);

    await captureReading(cdp, "chart", 1440, monitor, record);
    await cdp.send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
    const collapsed = await cdp.eval(`
      return [...document.querySelectorAll('[data-chart-kind="bazi"] [data-bazi-pillars], [data-chart-kind="ziwei"] [data-ziwei-grid]')]
        .filter(el => el.getBoundingClientRect().width === 0).length;
    `);
    record("390 默认收起八字、紫微", collapsed === 2);
    await cdp.eval(`
      document.querySelector('[data-chart-kind="bazi"] button[aria-expanded=false]').click();
      document.querySelector('[data-chart-kind="ziwei"] button[aria-expanded=false]').click();
    `);
    const mobile = await waitFor(() => cdp.eval(`
      const grid = document.querySelector("[data-ziwei-grid]");
      if (!grid?.getBoundingClientRect().width) return null;
      return {
        columns: getComputedStyle(grid).gridTemplateColumns.split(" ").length,
        count: grid.querySelectorAll("[data-palace]").length,
        overflow: grid.scrollWidth > grid.clientWidth,
        fullSize: getComputedStyle(document.querySelector('.p3-pillar-character')).fontSize,
      };
    `), { label: "手机展开紫微盘" });
    record("390 展开十二宫四列无盘内横滚", mobile.columns === 4 && mobile.count === 12 && !mobile.overflow);
    record("390 四柱详盘干支 52px", mobile.fullSize === "52px");
    await captureReading(cdp, "chart", 390, monitor, record);
    record("浏览器 console 0 error", monitor.errors.length === 0, monitor.errors.join("、"));
  } finally {
    try { ws?.close(); } catch { /* ignore */ }
    stop();
  }

  const failed = results.filter((item) => !item.ok);
  mkdirSync(MOCKUPS, { recursive: true });
  writeFileSync(resolve(MOCKUPS, "p3-chart-test.json"), JSON.stringify(results, null, 2));
  console.log(`\n${results.length - failed.length}/${results.length} 通过`);
  if (failed.length) {
    console.log("未通过：");
    for (const item of failed) console.log(`  ✗ ${item.name} ${item.detail}`);
    process.exitCode = 1;
  }
  return results;
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  main().catch((error) => {
    console.error("浏览器实测失败：", error);
    process.exitCode = 2;
  });
}
