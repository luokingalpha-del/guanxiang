import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { monitorBrowser } from "./browser_check.mjs";

const tools = fileURLToPath(new URL("./", import.meta.url));
const out = join(tools, "_scratch", "mockups");
const app = "http://127.0.0.1:3000/";
const chromePath = process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const requested = process.argv.slice(2);
const modes = requested.length ? requested : ["zodiac", "tarot", "astro"];
assert.ok(modes.every((mode) => ["zodiac", "tarot", "astro"].includes(mode)), "使用 zodiac、tarot 或 astro");
mkdirSync(out, { recursive: true });
const evidence = [];

function record(name, detail = "") {
  evidence.push({ name, detail });
  console.log(`✓ ${name}${detail ? ` · ${detail}` : ""}`);
}

async function until(action, label, wait = 25000) {
  const limit = Date.now() + wait;
  while (Date.now() < limit) {
    const value = await action();
    if (value) return value;
    await new Promise((next) => setTimeout(next, 190));
  }
  throw new Error(`等待超时：${label}`);
}

async function connect(wsURL) {
  const ws = new WebSocket(wsURL);
  await new Promise((ready, fail) => {
    ws.addEventListener("open", ready, { once: true });
    ws.addEventListener("error", fail, { once: true });
  });

  const messages = new Map();
  let sequence = 0;
  ws.addEventListener("message", ({ data }) => {
    const message = JSON.parse(data);
    const pending = messages.get(message.id);
    if (!pending) return;
    clearTimeout(pending.timer);
    messages.delete(message.id);
    if (message.error) pending.fail(new Error(message.error.message));
    else pending.done(message.result);
  });

  const send = (method, params = {}) => new Promise((done, fail) => {
    const id = ++sequence;
    const timer = setTimeout(() => {
      messages.delete(id);
      fail(new Error(`Chrome 命令超时：${method}`));
    }, 17000);
    messages.set(id, { done, fail, timer });
    ws.send(JSON.stringify({ id, method, params }));
  });

  const evaluate = async (body) => {
    const response = await send("Runtime.evaluate", {
      expression: `(async () => { ${body} })()`, returnByValue: true, awaitPromise: true,
    });
    if (response.exceptionDetails) throw new Error(response.exceptionDetails.exception?.description ?? "页面脚本错误");
    return response.result.value;
  };

  return { ws, send, eval: evaluate };
}

const helpers = `
const buttonText = (text) => [...document.querySelectorAll("button")]
  .find((button) => button.textContent.trim().replace(/\\s+/g, " ").includes(text));
const ready = (element) => element && Object.keys(element).some((key) => key.startsWith("__reactProps$"));
const fill = (selector, value) => {
  const field = document.querySelector(selector);
  if (!ready(field)) return false;
  Object.getOwnPropertyDescriptor(Object.getPrototypeOf(field), "value").set.call(field, value);
  field.dispatchEvent(new Event("input", { bubbles: true }));
  field.dispatchEvent(new Event("change", { bubbles: true }));
  return true;
};
`;

const click = (cdp, text) => until(() => cdp.eval(`${helpers}
  const button = buttonText(${JSON.stringify(text)});
  if (!ready(button) || button.disabled) return false;
  button.click();
  return true;
`), text);

const fill = (cdp, selector, value) => until(() => cdp.eval(
  `${helpers}return fill(${JSON.stringify(selector)}, ${JSON.stringify(value)});`), selector);

const size = (cdp, width) => cdp.send("Emulation.setDeviceMetricsOverride", {
  width, height: width === 390 ? 844 : 1200, deviceScaleFactor: 1, mobile: width === 390,
});

async function open(port, url) {
  const target = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
  const cdp = await connect(target.webSocketDebuggerUrl);
  try {
    await cdp.send("Page.enable");
    const monitor = await monitorBrowser(cdp.ws, cdp);
    await size(cdp, 1440);
    await cdp.send("Page.navigate", { url });
    return { cdp, monitor, close: () => cdp.ws.close() };
  } catch (error) {
    cdp.ws.close();
    throw error;
  }
}

async function submit(cdp) {
  await until(() => cdp.eval(`${helpers}
    const button = document.querySelector("button[data-entry-submit]");
    if (!ready(button) || button.disabled) return false;
    button.click();
    return true;
  `), "启用后的入口提交按钮");
}

async function finished(cdp, monitor, mode) {
  await until(() => cdp.eval(
    'return document.querySelector(".p3-header-system")?.textContent.includes("已成盘");'),
  mode + " 流式成篇", 180000);
  const done = await monitor.readingDone();
  assert.equal(done?.writer, "llm", `${mode} 使用真模型`);
  assert.equal(done?.degraded, false, `${mode} 真模型无降级`);
  assert.ok(monitor.posts.some(({ path, status }) => path === "/api/reading" && status === 200));
  assert.ok(await cdp.eval('return document.querySelector("[data-testid=reading-verdict]")?.textContent.trim();'));
  record(mode + " 真模型成篇", "writer=llm degraded=false");
}

const auditSource = readFileSync(join(tools, "design_audit.mjs"), "utf8");
const auditStart = auditSource.indexOf("function auditInPage()");
const auditEnd = auditSource.indexOf("\nconst cdp = await Cdp.open");
assert.ok(auditStart >= 0 && auditEnd > auditStart);
const auditExpression = auditSource.slice(auditStart, auditEnd).trim();

async function snapshot(cdp, name, width, height) {
  // Small Chromium capture tiles avoid a single oversized DevTools frame. Chromium also encodes the final PNG.
  const tiles = [];
  for (let top = 0; top < height; top += 1350) {
    const { data } = await cdp.send("Page.captureScreenshot", {
      format: "png", captureBeyondViewport: true,
      clip: { x: 0, y: top, width, height: Math.min(1350, height - top), scale: 1 },
    });
    tiles.push({ top, data });
  }
  if (tiles.length === 1) {
    writeFileSync(join(out, name + ".png"), Buffer.from(tiles[0].data, "base64"));
    return;
  }
  await cdp.eval(`globalThis.__p4Capture = new OffscreenCanvas(${width}, ${height});`);
  try {
    for (const { top, data } of tiles) {
      const chunks = data.match(/.{1,196608}/g);
      await cdp.eval("globalThis.__p4Tile = '';");
      for (const chunk of chunks) await cdp.eval(`__p4Tile += ${JSON.stringify(chunk)};`);
      await cdp.eval(`
        const bytes = Uint8Array.from(atob(__p4Tile), (part) => part.charCodeAt(0));
        const image = await createImageBitmap(new Blob([bytes], { type: "image/png" }));
        __p4Capture.getContext("2d").drawImage(image, 0, ${top});
        image.close();
      `);
    }
    const length = await cdp.eval(`
      globalThis.__p4Png = new Uint8Array(await (await __p4Capture.convertToBlob()).arrayBuffer());
      return __p4Png.length;
    `);
    const buffers = [];
    for (let offset = 0; offset < length; offset += 192000) {
      const block = await cdp.eval(`
        let binary = "";
        const bytes = __p4Png.subarray(${offset}, ${offset + 192000});
        for (let i = 0; i < bytes.length; i += 16000) {
          binary += String.fromCharCode(...bytes.subarray(i, i + 16000));
        }
        return btoa(binary);
      `);
      buffers.push(Buffer.from(block, "base64"));
    }
    writeFileSync(join(out, name + ".png"), Buffer.concat(buffers));
  } finally {
    await cdp.eval("delete globalThis.__p4Capture; delete globalThis.__p4Tile; delete globalThis.__p4Png;");
  }
}

async function auditAndCapture(cdp, monitor, mode, width) {
  await size(cdp, width);
  await cdp.eval("await document.fonts.ready; window.scrollTo(0, 0);");
  const audit = await cdp.eval(`return (${auditExpression})();`);
  const outsideSmall = await cdp.eval(`
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    const found = [];
    while (walker.nextNode()) {
      const node = walker.currentNode;
      const element = node.parentElement;
      if (!node.textContent.trim() || !element ||
          element.closest("[data-astro-wheel], [data-tarot-spread], [data-zodiac-panel]")) continue;
      const r = element.getBoundingClientRect();
      const style = getComputedStyle(element);
      if (r.width && r.height && style.visibility === "visible" && parseFloat(style.fontSize) < 12) {
        found.push(node.textContent.trim().slice(0, 25));
      }
    }
    return found;
  `);
  const height = Math.ceil((await cdp.send("Page.getLayoutMetrics")).cssContentSize.height);
  const name = `p4-${mode}-${width}`;
  writeFileSync(join(out, name + "-audit.json"), JSON.stringify({
    ...audit, outsideSmall, screenshot: { width, height }, errors: monitor.errors,
  }, null, 2));
  assert.equal(audit.text.fail, 0, name + " 对比度违规");
  assert.ok(audit.text.distinctSizes <= 7, name + " 字号档");
  assert.equal(audit.overflowX, false, name + " 横滚");
  assert.deepEqual(outsideSmall, [], name + " 盘外字号");
  await snapshot(cdp, name, width, height);
  record(name, `${width}×${height} 整页图 / 违规 0 / 字号 ${audit.text.distinctSizes} 档 / 无横滚`);
}

async function zodiac(cdp, monitor) {
  await click(cdp, "星座观象");
  await fill(cdp, "#sign-date", "1990-06-02");
  await submit(cdp);
  await finished(cdp, monitor, "星座");
  const panel = await cdp.eval(`
    const panel = document.querySelector("[data-zodiac-panel]");
    const text = (selector) => panel.querySelector(selector)?.textContent.trim();
    return {
      name: text("[data-zodiac-name]"),
      range: text("[data-zodiac-range]"),
      glyph: text("[data-zodiac-glyph]"),
      attributes: [...panel.querySelectorAll("[data-zodiac-attributes] dd")].map(el => el.textContent.trim()),
      traits: panel.querySelectorAll("[data-zodiac-traits] li").length,
      blindspot: text("[data-zodiac-blindspot]"),
      lineOpacity: Number(getComputedStyle(panel.querySelector("polyline")).strokeOpacity),
      navy: getComputedStyle(document.body).backgroundColor,
    };
  `);
  assert.deepEqual([panel.name, panel.range, panel.glyph, ...panel.attributes],
    ["双子座", "05-21 至 06-21", "♊︎", "风", "变动", "水星"]);
  assert.equal(panel.traits, 3);
  assert.ok(panel.blindspot?.includes("盲点") && panel.lineOpacity >= .3);
  assert.equal(panel.navy, "rgb(19, 24, 39)");
  await cdp.send("DOM.enable");
  await cdp.send("CSS.enable");
  const { root } = await cdp.send("DOM.getDocument");
  const { nodeId } = await cdp.send("DOM.querySelector", { nodeId: root.nodeId, selector: "[data-zodiac-glyph]" });
  const { fonts } = await cdp.send("CSS.getPlatformFontsForNode", { nodeId });
  assert.ok(fonts.length > 0 && fonts.every((font) =>
    ["Segoe UI Symbol", "Noto Serif SC", "Noto Sans Symbols 2"].includes(font.familyName)));
  record("星座名称、日期、三属性、三优势与盲点", fonts.map(({ familyName }) => familyName).join(" / "));
}

async function tarot(cdp, monitor, port) {
  await click(cdp, "塔罗开牌");
  await fill(cdp, "#tarot-question", "接下来两周怎样安排新项目的交接？");
  await click(cdp, "三张 · 过去现在未来");
  await submit(cdp);
  await finished(cdp, monitor, "塔罗");
  const cards = await cdp.eval(`
    const raw = document.querySelector("[data-tarot-raw]");
    raw.open = true;
    const view = JSON.parse(raw.querySelector("pre").textContent);
    raw.open = false;
    const data = [...document.querySelectorAll("[data-tarot-card]")].map((item) => {
      const face = item.querySelector("[data-face-kind]");
      return {
        name: item.querySelector("[data-tarot-name]").textContent,
        position: item.querySelector("[data-tarot-position]").textContent,
        orientation: item.querySelector("[data-tarot-orientation]").textContent,
        kind: face?.dataset.faceKind,
        rotate: face?.querySelector("[data-tarot-art]").getAttribute("transform"),
        nameTransform: getComputedStyle(item.querySelector("figcaption")).transform,
        art: Boolean(face?.querySelector("[data-tarot-art] path[d]")),
        faceWidth: Math.round(face.getBoundingClientRect().width),
      };
    });
    return { data, engine: view.cards.map(({ name, position, reversed }) => ({ name, position, reversed })),
      purple: getComputedStyle(document.body).backgroundColor };
  `);
  assert.deepEqual(cards.data.map((card) => card.position), ["过去", "现在", "未来"]);
  assert.equal(new Set(cards.data.map((card) => card.name)).size, 3);
  assert.equal(cards.purple, "rgb(20, 13, 24)");
  for (const [index, card] of cards.data.entries()) {
    const engine = cards.engine[index];
    assert.deepEqual([card.name, card.position, card.orientation],
      [engine.name, engine.position, engine.reversed ? "逆位" : "正位"]);
    assert.ok(card.art && ["major", "pip", "court"].includes(card.kind));
    assert.equal(card.nameTransform, "none");
    assert.equal(card.rotate, engine.reversed ? "rotate(180 60 90)" : null);
    assert.ok(card.faceWidth >= 150 && card.faceWidth <= 170, `桌面牌面 ${card.faceWidth}px`);
  }
  const quotes = await cdp.eval(`
    const details = document.querySelector("[data-tarot-reference]");
    const summary = details.querySelector("summary");
    const closed = !details.open;
    summary.click();
    const opened = details.open && details.querySelectorAll("[data-tarot-reference-card]").length === 3
      && Boolean(details.querySelector("blockquote")?.textContent.trim())
      && details.innerText.includes("同向性");
    summary.click();
    return { closed, opened, closedAgain: !details.open };
  `);
  assert.deepEqual(quotes, { closed: true, opened: true, closedAgain: true });

  await size(cdp, 390);
  const mobile = await cdp.eval(`
    return [...document.querySelectorAll("[data-tarot-card]")].map(item => {
      const box = item.querySelector("svg").getBoundingClientRect();
      return { top: Math.round(box.top), width: Math.round(box.width) };
    });
  `);
  assert.equal(new Set(mobile.map(({ top }) => top)).size, 1, "三张牌同排");
  assert.ok(mobile.every(({ width }) => width >= 90));
  record("塔罗牌名、牌位、正逆位和出处折叠", cards.data.map((card) => card.name + card.orientation).join(" / "));

  const url = await cdp.eval('return [...document.querySelectorAll(".p3-header a")].find(a => a.textContent.includes("四段报告"))?.href;');
  assert.ok(url, "读取现有四段报告入口");
  const report = await open(port, url);
  try {
    await until(() => report.cdp.eval('return Boolean(document.querySelector("[data-tarot-spread]"));'), "四段报告牌阵");
    await click(report.cdp, "做到了");
    const feedback = await until(() => report.monitor.posts.find(({ path, status }) =>
      path === "/api/feedback" && status !== null), "现有建议反馈回执");
    assert.equal(feedback.status, 200);
    await until(() => report.cdp.eval("return document.body.innerText.includes('已记下，可改');"), "建议反馈标记");
    assert.deepEqual(report.monitor.errors, []);
    record("四段报告既有建议反馈", "POST /api/feedback HTTP 200");
  } finally {
    report.close();
  }
}

async function astro(cdp, monitor) {
  await click(cdp, "星座观象");
  await click(cdp, "补出生时辰算本命盘");
  await fill(cdp, "#birth-date-self", "1990-05-20");
  await fill(cdp, "#birth-time-self", "14:30");
  await click(cdp, "男");
  for (const [label, value] of [["省","北京"], ["市","北京"], ["区县","东城"]]) {
    await until(() => cdp.eval(`${helpers}
      const selector = ${JSON.stringify(`select[aria-label="${label}"]`)};
      const field = document.querySelector(selector);
      const option = field && [...field.options].find(item => item.value && item.label.includes(${JSON.stringify(value)}));
      return Boolean(option && fill(selector, option.value));
    `), label);
  }
  await submit(cdp);
  await until(() => cdp.eval('return Boolean(document.querySelector("[data-chart-kind=astro] button"));'), "西方本命盘");
  await click(cdp, "看盘");
  await until(() => cdp.eval('return Boolean(document.querySelector("[data-astro-wheel]"));'), "真实本命盘图");
  for (const width of [1440, 390]) {
    await size(cdp, width);
    const facts = await cdp.eval(`
      const wheel = document.querySelector("[data-astro-wheel]");
      const total = (selector) => wheel.querySelectorAll(selector).length;
      return { ticks: total("[data-astro-ticks] line"), fives: total(".p4-astro-tick--five"), houses: total("[data-astro-house]"),
        signs: total("[data-astro-sign]"), axes: total("[data-astro-axis]"), planets: total("[data-astro-planet]"),
        labels: total("[data-astro-planet-label]"), legend: total("[data-astro-legend-planet]"), aspects: total("[data-astro-legend-aspect]"),
        weights: [...new Set([...wheel.querySelectorAll(".p4-astro-aspect-key i")].map(el => getComputedStyle(el).height))].sort(),
        overflow: wheel.scrollWidth > wheel.clientWidth || document.documentElement.scrollWidth > innerWidth,
      };
    `);
    assert.deepEqual([facts.ticks, facts.fives, facts.houses, facts.signs, facts.axes], [360, 72, 12, 12, 4]);
    assert.ok(facts.planets >= 10 && facts.legend === facts.planets && facts.labels > 0 && facts.aspects > 0);
    assert.deepEqual(facts.weights, ["1px","2px","4px"]);
    assert.equal(facts.overflow, false);
    record(`本命盘 ${width}`, `360 刻度 / 12 宫 / 4 轴 / ${facts.planets} 星体 / ${facts.aspects} 相位`);
  }
  await until(() => cdp.eval('return document.querySelector(".p3-header-system")?.textContent.includes("已成盘");'),
    "本命盘成篇", 180000);
}

const profile = mkdtempSync(join(tools, "_scratch", "p4-chrome-"));
const chrome = spawn(chromePath, [
  "--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profile}`,
  "--no-first-run", "--disable-gpu", "--hide-scrollbars", "--window-size=1440,1200", "about:blank",
], { stdio: "ignore" });

try {
  const port = await until(() => {
    if (chrome.exitCode !== null) throw new Error(`Chrome 启动退出 ${chrome.exitCode}`);
    try { return Number(readFileSync(join(profile, "DevToolsActivePort"), "utf8").split(/\r?\n/)[0]); }
    catch { return 0; }
  }, "Chrome 调试端口");
  for (const mode of modes) {
    const { cdp, monitor, close } = await open(port, app);
    try {
      await ({ zodiac, tarot, astro })[mode](cdp, monitor, port);
      for (const width of [1440, 390]) await auditAndCapture(cdp, monitor, mode, width);
      assert.deepEqual(monitor.errors, [], mode + " 浏览器日志");
      record(mode + " console 0 error");
    } finally {
      close();
    }
  }
} finally {
  if (!chrome.killed) chrome.kill();
  writeFileSync(join(out, `p4-${modes.join("-")}-test.json`), JSON.stringify(evidence, null, 2));
}
