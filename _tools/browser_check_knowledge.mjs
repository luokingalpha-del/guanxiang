/**
 * 知识库清单页（/knowledge）的浏览器实测。
 *
 * 这一页的价值是"引的是什么、核到哪一步"说得跟引擎里一模一样，所以断言全是**对账**：
 * 1. 条目真的渲染出来，条数与 `GET /api/knowledge` 一致（一条不多一条不少）；
 * 2. 状态与档位的分布与接口一致（不是"页面看起来有"，而是每个标签都对得上）；
 * 3. `gaps` 至少一条，逐条印在页面上，且带"0 条 / 0/49"这类事实数字；
 * 4. 筛选真的在筛（点体系与档位后条目数等于对应交叉计数）；
 * 5. 禁用词（典籍原文 / 古籍记载 / 有据可查）在**文案层**零出现。
 *
 * 关于第 5 条的分层：条目数据里有一句免责话——`Source.edition` 写着"非典籍原文"，
 * 那是条目表的字段，不是我们在这页上的措辞（docs/58 §7 记过这条边界）。
 * 所以断言拆成两条更严的：
 *   · 文案层（剔除 `[data-quote]` 数据片段后的正文）不含任何一个禁用词；
 *   · 全文若出现"典籍原文"，只允许是"非典籍原文"这种免责形态，裸的宣称一律算红。
 *
 * 就绪条件**不拿静态标题当判据**（P1 踩过：标题先出现、数据还在 fetch，断言全假红）：
 * 一直等到条目数与缺口数都等于接口的真值，才开始断言。
 *
 * 用法（WEB 与 API 都要在跑，且 API 已加载 `/api/knowledge`）：
 *   D:\nodejs\node.exe _tools\browser_check_knowledge.mjs
 */

import { spawn } from "node:child_process";
import { mkdirSync, readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { captureBook, monitorBook, setBookWidth } from "./browser_check_report.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const PROFILE = resolve(HERE, "_scratch", `p5-knowledge-${process.pid}`);
const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const APP = process.argv[2] ?? process.env.WEB_APP ?? "http://127.0.0.1:3000/knowledge";
const API = process.env.API_BASE ?? "http://127.0.0.1:8000";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** 与 docs/22、docs/56 同一口径：一条影印原文都没核过，这三个词不许出现在文案里。 */
const BANNED_WORDS = ["典籍原文", "古籍记载", "有据可查"];

let passed = 0;
const failures = [];
function record(name, okay, extra = "") {
  if (okay) { passed += 1; console.log("  ✓", name, extra ? `· ${extra}` : ""); }
  else { failures.push(name); console.log("  ✗", name, extra ? `· ${extra}` : ""); }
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
      expression: `(async () => { ${expression} })()`, awaitPromise: true, returnByValue: true,
    });
    if (result.exceptionDetails) throw new Error(JSON.stringify(result.exceptionDetails.text));
    return result.result?.value;
  }
}

/** 页面当前的条目数与缺口数：就绪判据与筛选断言都用它，避免各写一套选择器。 */
const COUNT_PROBE = `({
  items: document.querySelectorAll("[data-kb-item]").length,
  gaps: document.querySelectorAll("[data-kb-gap]").length,
})`;

async function main() {
  // 先取一次后端数据，作为"页面该有多少条、每条什么状态"的真值
  const response = await fetch(`${API}/api/knowledge`);
  if (!response.ok) throw new Error(`/api/knowledge 取不到（HTTP ${response.status}）`);
  const payload = await response.json();
  const expectedTotal = payload.counts.total;
  const expectedGaps = payload.gaps.length;

  mkdirSync(PROFILE, { recursive: true });
  const chrome = spawn(CHROME, [
    "--headless=new", "--remote-debugging-port=0", `--user-data-dir=${PROFILE}`,
    "--no-first-run", "--no-default-browser-check", "--disable-gpu", "--hide-scrollbars",
    "--window-size=1440,1800", "about:blank",
  ], { stdio: "ignore" });
  const stop = () => { try { chrome.kill(); } catch { /* 已退出 */ } };
  process.on("exit", stop);

  let ws;
  try {
    let port;
    for (let i = 0; i < 80; i++) {
      try {
        port = Number(readFileSync(resolve(PROFILE, "DevToolsActivePort"), "utf8").split(/\r?\n/)[0]);
        if (port > 0) break;
      } catch { /* Chrome 正在启动 */ }
      if (chrome.exitCode !== null) throw new Error("Chrome 启动失败");
      await sleep(250);
    }
    if (!port) throw new Error("Chrome 调试端口未就绪");
    const target = await (async () => {
      const r = await fetch(`http://127.0.0.1:${port}/json/new?${encodeURIComponent(APP)}`,
        { method: "PUT" });
      return r.ok ? await r.json() : null;
    })();
    ws = new WebSocket(target?.webSocketDebuggerUrl);
    await new Promise((done, reject) => {
      ws.addEventListener("open", done, { once: true });
      ws.addEventListener("error", reject, { once: true });
    });
    const cdp = new Cdp(ws);
    await cdp.send("Page.enable");
    const monitor = await monitorBook(ws, cdp);
    await setBookWidth(cdp, 1440);
    await cdp.send("Page.navigate", { url: APP });

    // 就绪：条目与缺口都真的渲染出来才算数。标题是静态文案，拿它当判据等于没判。
    let ready = false;
    let seen = { items: 0, gaps: 0 };
    for (let i = 0; i < 80; i += 1) {
      seen = await cdp.eval(`return Boolean(document.body) ? (${COUNT_PROBE}) : { items: 0, gaps: 0 };`);
      ready = seen.items === expectedTotal && seen.gaps === expectedGaps;
      if (ready) break;
      await sleep(300);
    }
    record("页面渲染出全部条目与缺口", ready,
      `条目 ${seen.items}/${expectedTotal} · 缺口 ${seen.gaps}/${expectedGaps}`);

    const compactNodes = await cdp.eval(`
      const walker = document.createTreeWalker(document.querySelector("main"), NodeFilter.SHOW_TEXT);
      let count = 0;
      while (walker.nextNode()) if (walker.currentNode.textContent.trim()) count++;
      return count;
    `);
    record("默认仅显示条目摘要及逐条依据入口",
      await cdp.eval('return document.querySelectorAll("[data-kb-source]").length === 0;'),
      `正文非空文本节点 ${compactNodes}`);
    const expectedSources = payload.items.reduce((sum, item) => sum + item.sources.length, 0);
    await cdp.eval('document.querySelectorAll("[data-kb-evidence]").forEach(block => { block.open = true; });');
    let expandedSources = 0;
    for (let i = 0; i < 60; i++) {
      expandedSources = await cdp.eval('return document.querySelectorAll("[data-kb-source]").length;');
      if (expandedSources === expectedSources) break;
      await sleep(125);
    }
    record("全部依据展开后，逐个来源与接口数量一致", expandedSources === expectedSources,
      `${expandedSources}/${expectedSources}`);

    // ── 对账：条目 id、状态分布、档位分布 ───────────────────────────────
    const data = await cdp.eval(`
      const rows = [...document.querySelectorAll("[data-kb-item]")];
      const byStatus = {};
      const byLevel = {};
      for (const row of rows) {
        const status = row.dataset.kbStatus || "";
        const level = row.dataset.kbLevel || "";
        byStatus[status] = (byStatus[status] || 0) + 1;
        byLevel[level] = (byLevel[level] || 0) + 1;
      }
      // innerText 会按渲染折行插入换行：长句子一折行，includes 就假红。
      // 所以统一压掉空白再比对（禁用词、"让人能挑错"那句、条目 id 都按这份走）。
      const text = (document.body.innerText || "").replace(/\\s+/g, " ");
      // 文案层：剔除带 data-quote 的数据片段后再扫禁用词
      const clone = document.body.cloneNode(true);
      clone.querySelectorAll("[data-quote]").forEach((node) => node.remove());
      const prose = (clone.textContent || "").replace(/\\s+/g, " ");
      const occurrences = [];
      for (let i = text.indexOf("典籍原文"); i !== -1; i = text.indexOf("典籍原文", i + 1)) {
        occurrences.push(text[Math.max(0, i - 1)] + "典籍原文");
      }
      return {
        itemCount: rows.length, byStatus, byLevel, text, prose, occurrences,
        gapCount: document.querySelectorAll("[data-kb-gap]").length,
        // 缺口用 textContent 并压掉空白：innerText 会按渲染折行插入换行，
        // 长句子一折行就与接口原文对不上，那是假红。
        gapTexts: [...document.querySelectorAll("[data-kb-gap]")].map(
          (node) => (node.textContent || "").replace(/\\s+/g, " ")),
      };
    `);

    await cdp.eval('document.querySelectorAll("[data-kb-evidence]").forEach(block => { block.open = false; });');

    record("条目数与接口一致", data.itemCount === expectedTotal,
      `${data.itemCount}/${expectedTotal}`);

    const sameMap = (left, right) => {
      const keys = new Set([...Object.keys(left), ...Object.keys(right)]);
      for (const key of keys) if ((left[key] || 0) !== (right[key] || 0)) return false;
      return true;
    };
    record("状态分布与接口一致", sameMap(data.byStatus, payload.counts.by_status),
      JSON.stringify(data.byStatus));
    record("档位分布与接口一致", sameMap(data.byLevel, payload.counts.by_level),
      JSON.stringify(data.byLevel));

    // 每一条 id 都要能在页面上找到（少了哪条，主代理才知道去看哪条）
    const missing = [];
    for (const item of payload.items) {
      if (!data.text.includes(item.id)) missing.push(item.id);
    }
    record("全部条目 id 都印在页面上", missing.length === 0, missing.slice(0, 6).join(","));

    // ── 缺口：至少一条、逐条印出来、带事实数字 ─────────────────────────
    record("缺口至少一条", data.gapCount >= 1, `${data.gapCount} 条`);
    const unprinted = payload.gaps.filter(
      (gap) => !data.gapTexts.some((text) => text.includes(gap.statement.replace(/\s+/g, " "))));
    record("每条缺口都按接口原文印在页面上", unprinted.length === 0,
      unprinted.map((gap) => gap.key).join(","));
    const factual = data.gapTexts.filter((text) => /0 条|0\/\d+|未核|缺 \d+/.test(text));
    record("缺口含事实陈述（0 条 / 0/N / 缺 N）", factual.length >= 1,
      `${factual.length}/${data.gapTexts.length}`);

    // ── 筛选：点一下就真的只剩那一档 ───────────────────────────────────
    const baziTotal = payload.counts.by_system.bazi.total;
    await cdp.eval(`document.querySelector('[data-kb-filter="system:bazi"]').click(); return true;`);
    let after = { items: 0, gaps: 0 };
    for (let i = 0; i < 30; i += 1) {
      after = await cdp.eval(`return (${COUNT_PROBE});`);
      if (after.items === baziTotal) break;
      await sleep(100);
    }
    record("按体系筛选（八字）条数正确", after.items === baziTotal,
      `${after.items}/${baziTotal}`);

    const baziMnemonic = Object.values(payload.counts.cross.bazi["口诀"] || {})
      .reduce((sum, value) => sum + value, 0);
    await cdp.eval(`document.querySelector('[data-kb-filter="level:口诀"]').click(); return true;`);
    for (let i = 0; i < 30; i += 1) {
      after = await cdp.eval(`return (${COUNT_PROBE});`);
      if (after.items === baziMnemonic) break;
      await sleep(100);
    }
    record("再按档位筛选（八字 × 口诀）条数正确", after.items === baziMnemonic,
      `${after.items}/${baziMnemonic}`);

    // 还原成全部，后面的禁用词与截图都按完整页面来
    await cdp.eval(`
      document.querySelector('[data-kb-filter="system:all"]').click();
      document.querySelector('[data-kb-filter="level:all"]').click();
      return true;
    `);
    for (let i = 0; i < 30; i += 1) {
      seen = await cdp.eval(`return (${COUNT_PROBE});`);
      if (seen.items === expectedTotal) break;
      await sleep(100);
    }
    record("筛选可还原成全部", seen.items === expectedTotal, `${seen.items}/${expectedTotal}`);

    // ── 禁用词 ─────────────────────────────────────────────────────────
    const proseBanned = BANNED_WORDS.filter((word) => data.prose.includes(word));
    record("文案层无禁用词", proseBanned.length === 0, proseBanned.join(","));

    const bareQuotes = data.occurrences.filter((fragment) => !fragment.startsWith("非"));
    record("「典籍原文」只以免责形态出现（非…）", bareQuotes.length === 0,
      bareQuotes.join(","));
    record("全文不含「古籍记载」「有据可查」",
      !data.text.includes("古籍记载") && !data.text.includes("有据可查"));

    record("页脚有「让人能挑错」那句",
      data.text.includes("这一页存在的意义是让人能挑错"));

    // ── 整页截图 ───────────────────────────────────────────────────────
    if (process.env.BOOK_AUDIT_MODE !== "development") {
      await captureBook(cdp, "knowledge", monitor, record);
    }
    record("浏览器 console 0 error", monitor.errors.length === 0, String(monitor.errors.length));
    record("React 重复 key 0", monitor.duplicateKeys === 0, String(monitor.duplicateKeys));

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
  console.error("知识库清单实测失败：", error);
  process.exitCode = 1;
});
