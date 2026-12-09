import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const tools = dirname(fileURLToPath(import.meta.url));
const out = resolve(tools, "_scratch", "mockups");
const auditSource = readFileSync(resolve(tools, "design_audit.mjs"), "utf8");
const auditStart = auditSource.indexOf("function auditInPage()");
const auditEnd = auditSource.indexOf("\nconst cdp = await Cdp.open");
assert.ok(auditStart >= 0 && auditEnd > auditStart, "找不到 design_audit 的原始测量函数");

export async function monitorBook(ws, cdp) {
  const errors = [];
  let duplicateKeys = 0;
  ws.addEventListener("message", ({ data }) => {
    const { method, params } = JSON.parse(data);
    if (method === "Runtime.consoleAPICalled") {
      const message = params.args.map((arg) => arg.value ?? "").join(" ");
      if (/same key|unique ["']key["']|keys should be unique/i.test(message)) duplicateKeys++;
      if (params.type === "error") errors.push("console.error");
    }
    if (method === "Runtime.exceptionThrown") errors.push("运行时异常");
    if (method === "Log.entryAdded" && params.entry.level === "error") errors.push(`Chrome 日志 ${params.entry.source}`);
  });
  await cdp.send("Runtime.enable");
  await cdp.send("Log.enable");
  await cdp.send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
  return { errors, get duplicateKeys() { return duplicateKeys; } };
}

export async function setBookWidth(cdp, width) {
  await cdp.send("Emulation.setDeviceMetricsOverride", {
    width, height: width === 390 ? 844 : 1200, deviceScaleFactor: 1, mobile: width === 390,
  });
}

export async function captureBook(cdp, name, monitor, record) {
  mkdirSync(out, { recursive: true });
  for (const width of [1440, 390]) {
    await setBookWidth(cdp, width);
    await cdp.eval("await document.fonts.ready; window.scrollTo(0, 0); return true;");
    const audit = await cdp.eval(`return (${auditSource.slice(auditStart, auditEnd).trim()})();`);
    if (name === "report") audit.url = "/session/[id]/report";
    const layout = await cdp.send("Page.getLayoutMetrics");
    const captureLimit = name === "transits" && width === 390 ? 3800 : 2600;
    const height = Math.min(captureLimit, Math.ceil(layout.cssContentSize.height));
    const filename = `p5-${name}-${width}`;
    writeFileSync(resolve(out, filename + "-audit.json"), JSON.stringify({
      ...audit, errors: monitor.errors, duplicateKeys: monitor.duplicateKeys, screenshot: [width, height],
    }, null, 2));
    const shot = await cdp.send("Page.captureScreenshot", {
      format: "png", captureBeyondViewport: true, clip: { x: 0, y: 0, width, height, scale: 1 },
    });
    writeFileSync(resolve(out, filename + ".png"), Buffer.from(shot.data, "base64"));
    record(`${width} 宽设计审计与截图`,
      audit.text.fail === 0 && audit.text.distinctSizes <= 7 && audit.text.under12 === 0 && !audit.overflowX,
      `对比违规 ${audit.text.fail} · 字号 ${audit.text.distinctSizes} 档 · 小字 ${audit.text.under12} · 横滚 ${audit.overflowX}`);
  }
}

async function connect(debug) {
  const ws = new WebSocket(debug);
  await new Promise((ready, fail) => {
    ws.addEventListener("open", ready, { once: true });
    ws.addEventListener("error", fail, { once: true });
  });
  let next = 0;
  const pending = new Map();
  ws.addEventListener("message", ({ data }) => {
    const reply = JSON.parse(data);
    const action = pending.get(reply.id);
    if (!action) return;
    pending.delete(reply.id);
    clearTimeout(action.timer);
    if (reply.error) action.fail(new Error(reply.error.message));
    else action.done(reply.result);
  });
  const send = (method, params = {}) => new Promise((done, fail) => {
    const id = ++next;
    const timer = setTimeout(() => {
      pending.delete(id);
      fail(new Error(`Chrome 命令超时：${method}`));
    }, 20000);
    pending.set(id, { done, fail, timer });
    ws.send(JSON.stringify({ id, method, params }));
  });
  const evaluate = async (body) => {
    const result = await send("Runtime.evaluate", {
      expression: `(async () => { ${body} })()`, returnByValue: true, awaitPromise: true,
    });
    if (result.exceptionDetails) throw new Error(result.exceptionDetails.exception?.description ?? "浏览器表达式异常");
    return result.result.value;
  };
  return { ws, send, eval: evaluate };
}

async function until(action, name) {
  const deadline = Date.now() + 25000;
  while (Date.now() < deadline) {
    const result = await action();
    if (result) return result;
    await new Promise((ready) => setTimeout(ready, 125));
  }
  throw new Error(`未找到 ${name}`);
}

async function report(session) {
  assert.match(session ?? "", /^s_[0-9a-z]+$/i, "传入现有报告会话 ID");
  const url = new URL(`/session/${session}/report`, process.env.WEB_APP ?? "http://127.0.0.1:3000");
  const chrome = process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
  const profile = mkdtempSync(resolve(tools, "_scratch", "p5-report-"));
  const processHandle = spawn(chrome, [
    "--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profile}`,
    "--disable-gpu", "--hide-scrollbars", "--no-first-run", "about:blank",
  ], { stdio: "ignore" });
  let cdp;
  let count = 0;
  const failures = [];
  const record = (name, ok, detail = "") => {
    count++;
    if (!ok) failures.push(name);
    console.log(`  ${ok ? "✓" : "✗"} ${name}${detail ? ` · ${detail}` : ""}`);
  };
  try {
    const port = await until(() => {
      if (processHandle.exitCode !== null) throw new Error("Chrome 启动失败");
      try { return Number(readFileSync(resolve(profile, "DevToolsActivePort"), "utf8").split(/\r?\n/)[0]); }
      catch { return 0; }
    }, "Chrome 调试端口");
    const [tab] = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
    cdp = await connect(tab.webSocketDebuggerUrl);
    await cdp.send("Page.enable");
    const monitor = await monitorBook(cdp.ws, cdp);
    await setBookWidth(cdp, 1440);
    await cdp.send("Page.navigate", { url: url.href });
    await until(() => cdp.eval('return Boolean(document.querySelector("[data-report-section]"));'), "实报告正文");
    const ids = ["overview", "base", "advice", "line"];
    const sections = await cdp.eval('return [...document.querySelectorAll("[data-report-section]")].map(el => [el.id, el.innerText.length]);');
    record("四段都有正文", sections.length === 4 && sections.every(([id, length], i) => id === ids[i] && length > 0));
    const type = await cdp.eval(`
      const body = getComputedStyle(document.querySelector("#base .p5-book-prose"));
      const cells = [...document.querySelectorAll("#overview th, #overview td")];
      return { family: body.fontFamily, size: body.fontSize, leading: body.lineHeight,
        tables: cells.length > 0 && cells.every(cell => getComputedStyle(cell).fontSize === "12px") };
    `);
    record("报告使用 17px／1.9 宋体正文与 12px 表格", type.family.includes("Noto Serif SC")
      && type.size === "17px" && Math.abs(parseFloat(type.leading) - 32.3) < 0.1 && type.tables);
    const jump = async (width) => {
      await setBookWidth(cdp, width);
      return cdp.eval(`
        const narrow = ${width} < 1024;
        const mobile = document.querySelector("[data-book-contents-mobile]");
        if (narrow && mobile.open) return false;
        if (narrow) mobile.querySelector("summary").click();
        const menu = document.querySelector(narrow ? "[data-book-contents-mobile] nav" : ".p5-book-contents-desktop nav");
        if (!menu?.getBoundingClientRect().width) return false;
        const ids = ${JSON.stringify(ids)};
        const correct = ids.every(id => {
          const link = menu.querySelector('a[href="#' + id + '"]');
          if (!link) return false;
          link.click();
          return location.hash === "#" + id && document.querySelector("#" + id + ":target") !== null;
        });
        if (narrow) mobile.open = false;
        history.replaceState(null, "", location.pathname);
        window.scrollTo(0, 0);
        return correct;
      `);
    };
    record("1440 目录四段可跳", await jump(1440));
    record("390 目录默认收起，展开后四段可跳", await jump(390));
    const download = await cdp.eval('return document.querySelector("[data-report-download]")?.href;');
    const path = new URL(download);
    const response = await fetch(path);
    const markdown = await response.text();
    record("下载链接实际返回 Markdown", path.pathname === `/api/session/${session}/report`
      && response.ok && /markdown|text\/plain/i.test(response.headers.get("content-type") ?? "") && markdown.includes("#"),
      `HTTP ${response.status}`);
    await cdp.send("Emulation.setEmulatedMedia", { media: "print" });
    const print = await cdp.eval(`
      const frame = document.querySelector(".page-frame");
      const chart = document.querySelector(".p5-report-appendix");
      return {
        white: getComputedStyle(frame).backgroundColor === "rgb(255, 255, 255)",
        hidden: getComputedStyle(frame.querySelector(".page-frame__rules")).display === "none",
        pagination: getComputedStyle(chart || document.querySelector("#line blockquote"))[chart ? "breakBefore" : "breakInside"],
        table: getComputedStyle(document.querySelector("#overview thead")).display,
      };
    `);
    record("打印白底、去框、分页与重复表头", print.white && print.hidden
      && ["page", "avoid"].includes(print.pagination) && print.table === "table-header-group");
    await cdp.send("Emulation.setEmulatedMedia", { media: "screen", features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
    await captureBook(cdp, "report", monitor, record);
    record("console 0 error，重复 key 0", monitor.errors.length === 0 && monitor.duplicateKeys === 0);
    console.log(`${count - failures.length}/${count} 通过`);
    if (failures.length) process.exitCode = 1;
  } finally {
    cdp?.ws.close();
    processHandle.kill();
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  report(process.argv[2]).catch((error) => {
    console.error(error.message);
    process.exitCode = 2;
  });
}
