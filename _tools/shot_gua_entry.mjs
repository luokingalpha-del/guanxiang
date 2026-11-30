/**
 * 只看入口（起卦）：三种方式各截一张，供人眼复核版式。
 * 不起卦、不花模型调用——这一步只回答"表单排得对不对"。
 *
 * 用法：D:\nodejs\node.exe _tools\shot_gua_entry.mjs [GUA_APP]
 */
import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const PROFILE = resolve(HERE, "chrome-profile-gua");
const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const PORT = 9225;
const APP = process.argv[2] ?? process.env.GUA_APP ?? "http://127.0.0.1:3000/";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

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

const HELPERS = `
  const setValue = (element, value) => {
    const setter = Object.getOwnPropertyDescriptor(element.__proto__, "value")?.set;
    setter?.call(element, value);
    element.dispatchEvent(new Event("input", { bubbles: true }));
    element.dispatchEvent(new Event("change", { bubbles: true }));
  };
  const clickText = (text) => {
    const hit = [...document.querySelectorAll("button")]
      .find((b) => (b.textContent || "").replace(/\\s/g, "") === text.replace(/\\s/g, ""))
      || [...document.querySelectorAll("button, a")]
        .find((b) => (b.textContent || "").includes(text));
    if (hit) { hit.click(); return true; }
    return false;
  };
`;

async function main() {
  mkdirSync(PROFILE, { recursive: true });
  mkdirSync(resolve(HERE, "shots"), { recursive: true });
  const args = ["--headless=new", `--remote-debugging-port=${PORT}`,
    `--user-data-dir=${PROFILE}`, "--no-first-run", "--no-default-browser-check",
    "--disable-gpu", "--window-size=1440,1600"];
  if (!APP.includes("3000")) args.push("--disable-web-security");
  args.push("about:blank");
  const chrome = spawn(CHROME, args, { stdio: "ignore" });
  const stop = () => { try { chrome.kill(); } catch { /* 已退出 */ } };
  process.on("exit", stop);

  let ws;
  try {
    for (let i = 0; i < 60; i += 1) {
      try { const r = await fetch(`http://127.0.0.1:${PORT}/json/version`); if (r.ok) break; }
      catch { /* 还没起来 */ }
      await sleep(250);
    }
    const target = await (async () => {
      const r = await fetch(`http://127.0.0.1:${PORT}/json/new?${encodeURIComponent(APP)}`,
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
    await cdp.send("Runtime.enable");
    await cdp.send("Emulation.setDeviceMetricsOverride",
      { width: 1440, height: 1600, deviceScaleFactor: 1, mobile: false });
    await cdp.send("Page.navigate", { url: APP });
    await sleep(3500);

    const shoot = async (name, width) => {
      const metrics = await cdp.send("Page.getLayoutMetrics");
      const height = Math.min(Math.ceil(metrics.cssContentSize?.height ?? 1200), 4000);
      await cdp.send("Emulation.setDeviceMetricsOverride",
        { width, height, deviceScaleFactor: width > 600 ? 1 : 2, mobile: width <= 600 });
      await sleep(500);
      const shot = await cdp.send("Page.captureScreenshot",
        { format: "png", captureBeyondViewport: true });
      const path = resolve(HERE, "shots", `${name}.png`);
      writeFileSync(path, Buffer.from(shot.data, "base64"));
      await cdp.send("Emulation.setDeviceMetricsOverride",
        { width: 1440, height: 1600, deviceScaleFactor: 1, mobile: false });
      console.log("  ✓", name, path);
    };

    console.log("点起卦 →", await cdp.eval(`${HELPERS}
      if (!clickText("起卦")) return false;
      await new Promise((r) => setTimeout(r, 900));
      return Boolean(document.querySelector('input[type="datetime-local"]'));
    `));
    await sleep(600);
    await shoot("gua_entry_time", 1440);

    await cdp.eval(`${HELPERS}
      clickText("摇卦");
      await new Promise((r) => setTimeout(r, 400));
      for (let i = 0; i < 2; i += 1) {
        const button = [...document.querySelectorAll("button")]
          .find((b) => (b.textContent || "").includes("掷一次"));
        button?.click();
        await new Promise((r) => setTimeout(r, 200));
      }
    `);
    await sleep(400);
    await shoot("gua_entry_toss", 1440);

    await cdp.eval(`${HELPERS}
      clickText("数字卦");
      await new Promise((r) => setTimeout(r, 400));
      const inputs = [...document.querySelectorAll('input[placeholder="?"]')];
      setValue(inputs[0], "8");
      setValue(inputs[1], "8");
      setValue(document.querySelector('input[placeholder="留空"]'), "1");
      setValue(document.querySelector("textarea"), "这份工作要不要接");
      await new Promise((r) => setTimeout(r, 400));
    `);
    await sleep(400);
    await shoot("gua_entry_numbers", 1440);
    await shoot("gua_entry_numbers_390", 390);

    // 摇卦面板在 390 宽下最容易挤：单独截一张
    await cdp.eval(`${HELPERS}
      await new Promise((r) => setTimeout(r, 200));
    `);
    await shoot("gua_entry_390", 390);
  } finally {
    try { ws?.close(); } catch { /* ignore */ }
    stop();
  }
}

main().catch((error) => { console.error("截图失败：", error); process.exitCode = 2; });
