/**
 * 宫干飞化图层的浏览器实测：这一层的价值全在"读者看没看见、有没有被误导"，
 * 这两件事 `tsc` 与 pytest 都答不了。
 *
 * 断言（每一条都能证伪"我把它默认打开了"或"我把话说满了"）：
 *   1. 块是**默认折叠**的（`details.open === false`）；
 *   2. 没请求这一层时，展开显示「本次未启用该图层」，不是空白；
 *   3. 点「启用这一层」后真的重新取盘，并出现 12 行 × 4 化（48 个格子）；
 *   4. 口径段写清三件事：飞星派 vs 三合派、自化只作几何标记、大限随日期变；
 *   5. 大限那一层写出了**它所依据的虚岁与目标日期**（不写就无法复现）；
 *   6. 整块文案里没有吉凶判词（"不判吉凶"这类否定句不算——它本身是红线）；
 *   7. 三个禁用词（典籍原文/古籍记载/有据可查）不出现。
 *
 * 就绪条件**不拿静态标题当就绪**（P1 踩过：标题一出现就断言，数据还在路上，四条全假红）：
 * 这里等的是 `[data-flying-block][data-flying-state]`——`data-flying-state` 由
 * `view.flying` 有没有决定，只可能在 ChartPanel 把 `/api/chart` 取回来之后出现。
 *
 * 页面侧脚本全部集中在 `PAGE` 里，`--selfcheck` 会逐个用 `new Function` 编译一遍：
 * 内联字符串里的语法错误在 `node --check` 阶段是看不见的，而它一旦写错，
 * 这里只会得到一句"页面异常"，看不出错在哪。
 *
 * 用法（API 与 WEB 都要在跑）：
 *   D:\nodejs\node.exe _tools\browser_check_flying.mjs
 *   D:\nodejs\node.exe _tools\browser_check_flying.mjs --selfcheck   # 只验内联脚本语法
 *
 * 截图：_tools/shots/flying.png（裁到这一块，不是整页）
 */

import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const PROFILE = resolve(HERE, "chrome-profile-flying");
const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const PORT = 9234;
const APP = process.env.FLYING_APP ?? "http://127.0.0.1:3000/";

const BANNED_WORDS = ["典籍原文", "古籍记载", "有据可查"];

let passed = 0;
const failures = [];
const record = (name, okay, extra = "") => {
  if (okay) { passed += 1; console.log("  ✓", name, extra ? `· ${extra}` : ""); }
  else { failures.push(name); console.log("  ✗", name, extra ? `· ${extra}` : ""); }
};

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitFor(fn, { timeout = 40000, interval = 300, label = "" } = {}) {
  const started = Date.now();
  for (;;) {
    const value = await fn();
    if (value) return value;
    if (Date.now() - started > timeout) {
      throw new Error(`超时：${label || "等待条件"}（${timeout}ms）`);
    }
    await sleep(interval);
  }
}

/** 页面侧公用小工具：水合判断 / 输入框赋值 / 按文字点按钮 / 找飞化块。 */
const HELPERS = `
  const setValue = (element, value) => {
    const setter = Object.getOwnPropertyDescriptor(element.__proto__, "value")?.set;
    setter?.call(element, value);
    element.dispatchEvent(new Event("input", { bubbles: true }));
    element.dispatchEvent(new Event("change", { bubbles: true }));
  };
  const hydrated = (element) => Boolean(element) && Object.keys(element)
    .some((key) => key.startsWith("__reactProps$"));
  const clickText = (text, exact = false, root = document) => {
    const nodes = [...root.querySelectorAll("button, [role=button], a")];
    const hit = nodes.find((node) => exact
      ? (node.textContent || "").replace(/\\s/g, "") === text.replace(/\\s/g, "")
      : (node.textContent || "").includes(text));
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
  const block = () => document.querySelector("[data-flying-block]");
  const details = () => document.querySelector("[data-flying-details]");
`;

/**
 * 所有在浏览器里执行的片段都放这里：
 * `--selfcheck` 逐个编译，跑真流程时逐个 `cdp.eval(PAGE.x)`。
 */
const PAGE = {
  /** 首页水合：按钮有 React props 才说明事件接上了，否则点了没反应。 */
  homeHydrated: `${HELPERS}
    // 首页第一层是「看这个人 / 问这件事」两张意图卡，「生辰起盘」在第二层。
    // 拿第二层的按钮等首页水合，等于等一个还不存在的元素——脚本会一直等到超时。
    return hydrated([...document.querySelectorAll("button")]
      .find((b) => (b.textContent || "").includes("看这个人")));
  `,

  /** 走真实入口：生辰起盘 → 填生辰 → 起盘。 */
  /**
   * 首页是两层入口：先「看这个人」，再「生辰起盘」。
   *
   * 这里照抄 `_tools/browser_check.mjs` 已经跑通的那条路（含省市区分三级下拉）。
   * 原先这一版直接点「生辰起盘」、并用 `input[type="date"]` 找日期框——
   * 两处都与当前首页不符，结果脚本在第一步就红，看着像"飞化功能坏了"，
   * 实际是**脚本自己没走对门**。测试脚本走错门是最贵的假红：它会让人去改没坏的东西。
   */
  fillBirthForm: `${HELPERS}
    const intent = [...document.querySelectorAll("button")]
      .find((b) => (b.textContent || "").includes("看这个人"));
    if (!intent) return "找不到「看这个人」意图卡";
    intent.click();
    await new Promise((r) => setTimeout(r, 900));
    if (!clickText("生辰起盘")) return "意图页里找不到「生辰起盘」";
    await new Promise((r) => setTimeout(r, 1200));
    const date = document.querySelector('input[placeholder="1990-05-20"]');
    if (!date) return "生辰表单没出来";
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
    await new Promise((r) => setTimeout(r, 400));
    if (!clickText("起盘", true)) return "找不到「起盘」";
    return "ok";
  `,

  /** 紫微盘卡就绪：`看盘` 按钮只在 charts 事件到达后才存在（不是静态标题）。 */
  ziweiCardReady: `${HELPERS}
    const cards = [...document.querySelectorAll("div.border-b.rule")];
    const card = cards.find((item) => (item.innerText || "").includes("紫微斗数"));
    if (!card) return false;
    return Boolean([...card.querySelectorAll("button")]
      .find((button) => (button.textContent || "").trim() === "看盘"));
  `,

  /** 点紫微那张卡里的「看盘」——不按按钮序号取，卡名变了会静默点错盘。 */
  openZiweiPanel: `${HELPERS}
    const cards = [...document.querySelectorAll("div.border-b.rule")];
    const card = cards.find((item) => (item.innerText || "").includes("紫微斗数"));
    if (!card) return "找不到紫微那张盘卡";
    const hit = [...card.querySelectorAll("button")]
      .find((button) => (button.textContent || "").trim() === "看盘");
    if (!hit) return "紫微卡上没有「看盘」按钮";
    hit.click();
    return "ok";
  `,

  /** 就绪：`data-flying-state` 由 `view.flying` 决定，盘没取回不会有这个属性。 */
  flyingState: `${HELPERS}
    const node = block();
    return node ? node.getAttribute("data-flying-state") : "";
  `,

  foldedState: `${HELPERS}
    const node = details();
    return { hasDetails: Boolean(node), open: node ? node.open : null,
             hasBadge: (block()?.innerText || "").includes("可选图层") };
  `,

  /** 展开（默认关闭的 details 需要显式打开）后看"未启用"提示。 */
  expandWhenOff: `${HELPERS}
    const node = details();
    if (node) node.open = true;
    await new Promise((r) => setTimeout(r, 250));
    const hint = document.querySelector("[data-flying-off]");
    return { text: hint ? hint.innerText : "",
             hasRows: document.querySelectorAll("[data-flying-row]").length };
  `,

  enableLayer: `${HELPERS}
    const scope = block();
    if (!scope) return "找不到飞化块";
    const hit = [...scope.querySelectorAll("button")]
      .find((button) => (button.textContent || "").includes("启用这一层"));
    if (!hit) return "找不到启用按钮";
    hit.click();
    return "ok";
  `,

  layerOn: `${HELPERS}
    const node = block();
    return Boolean(node) && node.getAttribute("data-flying-state") === "on";
  `,

  /** 启用后重新展开并取表：行数、格子数、自化标签、口径段、大限层。 */
  tableSnapshot: `${HELPERS}
    const node = details();
    if (node) node.open = true;          // 重新取盘会重建 DOM，折叠态回到默认
    await new Promise((r) => setTimeout(r, 300));
    const rows = document.querySelectorAll("[data-flying-row]");
    const decadal = document.querySelector("[data-flying-decadal]");
    return {
      rows: rows.length,
      cells: document.querySelectorAll("[data-flying-row] td").length,
      selfHuaTags: document.querySelectorAll("[data-flying-self-hua]").length,
      noteText: [...document.querySelectorAll("[data-flying-note]")]
        .map((p) => p.innerText).join("\\n"),
      decadalText: decadal ? decadal.innerText : "",
      hasOffHint: Boolean(document.querySelector("[data-flying-off]")),
    };
  `,

  /** 判词检查：先抠掉"判吉凶"这类否定短语，再找吉/凶/好/坏。 */
  copyVerdict: `${HELPERS}
    const raw = block()?.innerText || "";
    const stripped = raw
      .replace(/判吉凶/g, "").replace(/论吉凶/g, "")
      .replace(/言吉凶/g, "").replace(/断吉凶/g, "");
    return {
      hit: ["吉", "凶", "好", "坏"].filter((word) => stripped.includes(word)),
      banned: ${JSON.stringify(BANNED_WORDS)}.filter((word) => raw.includes(word)),
      keepsNegation: raw.includes("判吉凶"),
    };
  `,

  /** 截图范围：裁到这一块，前后各留 8px 边距。 */
  blockRect: `${HELPERS}
    const node = block();
    if (!node) return null;
    node.scrollIntoView({ block: "center" });
    await new Promise((r) => setTimeout(r, 400));
    const box = node.getBoundingClientRect();
    return { x: Math.max(0, box.x - 8), y: Math.max(0, box.y - 8),
             width: Math.min(box.width + 16, 1440), height: Math.ceil(box.height) + 16 };
  `,
};

/** `node --check` 看不见内联字符串里的语法错误，所以自己编译一遍。 */
function selfcheck() {
  let bad = 0;
  for (const [name, code] of Object.entries(PAGE)) {
    try {
      // 与 Cdp.eval 的包装完全一致，编译的就是会送进浏览器的那段代码。
      new Function(`(async () => { ${code} })()`);
      console.log("  ✓", name);
    } catch (error) {
      bad += 1;
      console.log("  ✗", name, "·", error.message);
    }
  }
  console.log(`\n内联脚本语法 ${Object.keys(PAGE).length - bad}/${Object.keys(PAGE).length} 通过`);
  return bad === 0;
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

async function main() {
  if (process.argv.includes("--selfcheck")) {
    process.exitCode = selfcheck() ? 0 : 1;
    return;
  }

  mkdirSync(PROFILE, { recursive: true });
  mkdirSync(resolve(HERE, "shots"), { recursive: true });
  const chrome = spawn(CHROME, [
    "--headless=new", `--remote-debugging-port=${PORT}`, `--user-data-dir=${PROFILE}`,
    "--no-first-run", "--no-default-browser-check", "--disable-gpu",
    "--window-size=1440,1200", "about:blank",
  ], { stdio: "ignore" });
  const stop = () => { try { chrome.kill(); } catch { /* 已退出 */ } };
  process.on("exit", stop);

  let ws;
  try {
    await waitFor(async () => {
      try {
        const response = await fetch(`http://127.0.0.1:${PORT}/json/version`);
        return response.ok;
      } catch { return false; }
    }, { timeout: 20000, label: "Chrome 调试端口" });

    const target = await (async () => {
      const response = await fetch(`http://127.0.0.1:${PORT}/json/new?${encodeURIComponent(APP)}`,
        { method: "PUT" });
      return response.ok ? await response.json() : null;
    })();
    ws = new WebSocket(target?.webSocketDebuggerUrl);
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

    // ── 1. 走真实入口排一张紫微盘 ────────────────────────────────
    await waitFor(() => cdp.eval(`return Boolean(document.body)
      && document.body.innerText.includes("看这个人");`),
      { timeout: 30000, label: "首页渲染" });
    await waitFor(() => cdp.eval(PAGE.homeHydrated),
      { timeout: 30000, label: "首页水合" });

    const filled = await cdp.eval(PAGE.fillBirthForm);
    record("能走到起盘入口", filled === "ok", filled === "ok" ? "" : String(filled));

    const cardReady = await waitFor(() => cdp.eval(PAGE.ziweiCardReady),
      { timeout: 60000, label: "紫微盘卡出现" });
    record("解读页出现紫微盘卡", Boolean(cardReady));

    const openResult = await cdp.eval(PAGE.openZiweiPanel);
    record("点开紫微盘面", openResult === "ok", openResult === "ok" ? "" : String(openResult));

    // ── 2. 就绪条件与折叠态 ──────────────────────────────────────
    const state0 = await waitFor(() => cdp.eval(PAGE.flyingState),
      { timeout: 40000, label: "飞化块渲染（盘已取回）" });
    record("盘取回后出现飞化块", Boolean(state0), `state=${state0}`);

    const folded = await cdp.eval(PAGE.foldedState);
    record("默认折叠", folded.hasDetails === true && folded.open === false,
      `open=${folded.open}`);
    record("标题旁标了「可选图层」", folded.hasBadge === true);

    // ── 3. 未启用时明说"本次未启用该图层" ─────────────────────────
    const offText = await cdp.eval(PAGE.expandWhenOff);
    record("未启用时显示「本次未启用该图层」",
      (offText.text || "").includes("本次未启用该图层"));
    record("未启用时没有假装有数据", offText.hasRows === 0, `行数 ${offText.hasRows}`);

    // ── 4. 启用这一层：真的重新取盘 ──────────────────────────────
    const clicked = await cdp.eval(PAGE.enableLayer);
    record("有「启用这一层」入口", clicked === "ok", clicked === "ok" ? "" : String(clicked));

    const state1 = await waitFor(() => cdp.eval(PAGE.layerOn),
      { timeout: 40000, label: "飞化图层启用" }).catch(() => false);
    record("启用后视图真的带上图层", Boolean(state1));

    const table = await cdp.eval(PAGE.tableSnapshot);
    record("12 宫各一行", table.rows === 12, `实际 ${table.rows} 行`);
    record("12 宫 × 4 化 = 48 格", table.cells === 48, `实际 ${table.cells} 格`);
    record("启用后不再显示「未启用」", table.hasOffHint === false);
    record("自化用小标签标出（几何标记）", table.selfHuaTags >= 1,
      `${table.selfHuaTags} 处`);

    // ── 5. 口径段三件事 ─────────────────────────────────────────
    const notes = table.noteText || "";
    record("口径段写明这是飞星派图层", notes.includes("飞星派"));
    record("口径段写明与生年四化是两套",
      notes.includes("生年四化") && notes.includes("三合派"));
    record("口径段写明自化只是几何标记",
      notes.includes("自化") && notes.includes("几何标记"));
    record("口径段写明流年飞化未做", notes.includes("流年") && notes.includes("未做"));

    // ── 6. 大限层必须写出它依据的虚岁与目标日期 ──────────────────
    const decadalText = table.decadalText || "";
    record("大限层写出虚岁", /虚岁\s*\d+/.test(decadalText), decadalText.slice(0, 40));
    record("大限层写出目标日期", /\d{4}-\d{2}-\d{2}/.test(decadalText));
    record("大限层写出起限宫", decadalText.includes("起限宫"));

    // ── 7. 没有吉凶判词 ─────────────────────────────────────────
    const verdict = await cdp.eval(PAGE.copyVerdict);
    record("没有吉凶判词", (verdict.hit ?? []).length === 0, (verdict.hit ?? []).join(","));
    record("保留「不判吉凶」这句边界", verdict.keepsNegation === true);
    record("无禁用词", (verdict.banned ?? []).length === 0, (verdict.banned ?? []).join(","));

    // ── 8. 截图（只裁这一块，报告里要给的就是它） ────────────────
    const rect = await cdp.eval(PAGE.blockRect);
    if (rect) {
      const shot = await cdp.send("Page.captureScreenshot", {
        format: "png", captureBeyondViewport: true,
        clip: { x: rect.x, y: rect.y, width: rect.width, height: rect.height, scale: 1 },
      });
      const path = resolve(HERE, "shots", "flying.png");
      writeFileSync(path, Buffer.from(shot.data, "base64"));
      record("截图已保存", true, path);
    } else {
      record("截图已保存", false, "找不到飞化块的范围");
    }

    console.log(`\n${passed}/${passed + failures.length} 通过`);
    if (failures.length > 0) {
      console.log("失败：", failures.join(" | "));
      process.exitCode = 1;
    }
  } finally {
    if (ws) ws.close();
    stop();
  }
}

main().catch((error) => {
  console.error("飞化图层实测失败：", error);
  process.exitCode = 1;
});
