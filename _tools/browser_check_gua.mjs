/**
 * 浏览器实测（起卦入口）：真的在页面上点一遍。
 *
 * 为什么需要它：`tsc` 与 `next build` 只证明"编译得过"。起卦入口有三件
 * 只能靠真实 DOM 才能证伪的事：
 * 1. **摇卦的随机在浏览器本地**——点「掷一次」不能发出任何 /api/gua 请求；
 * 2. 桩数据到页面的映射（六爻图的爻题、动爻高亮、体用一行与 `cast` 逐字对应）；
 * 3. 390 宽不横向溢出（`scrollWidth <= 390`）。
 *
 * 用法（API 与 WEB 都要在跑）：
 *   D:\nodejs\node.exe _tools\browser_check_gua.mjs
 */

import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const PROFILE = resolve(HERE, "chrome-profile-gua");
const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const PORT = 9224;
/** 默认打产品在跑的那个地址；`GUA_APP` 用于在临时构建上复核（不碰 3000 的进程） */
const APP = process.env.GUA_APP ?? "http://127.0.0.1:3000/";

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

const HELPERS = `
  const setValue = (element, value) => {
    const setter = Object.getOwnPropertyDescriptor(element.__proto__, "value")?.set;
    setter?.call(element, value);
    element.dispatchEvent(new Event("input", { bubbles: true }));
    element.dispatchEvent(new Event("change", { bubbles: true }));
  };
  const hydrated = (element) => Boolean(element) && Object.keys(element)
    .some((key) => key.startsWith("__reactProps$"));
  const clickText = (text, root = document) => {
    const nodes = [...root.querySelectorAll("button, [role=button], a")];
    const hit = nodes.find((node) => (node.textContent || "").replace(/\\s/g, "") === text.replace(/\\s/g, ""))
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
  mkdirSync(resolve(HERE, "shots"), { recursive: true });
  const args = [
    "--headless=new", `--remote-debugging-port=${PORT}`, `--user-data-dir=${PROFILE}`,
    "--no-first-run", "--no-default-browser-check", "--disable-gpu",
    "--window-size=1440,1200",
  ];
  // 打临时构建（不是 3000）时后端 CORS 会拦掉 /api/regions 与 /api/reading：
  // 后端只放行 localhost:3000 与 127.0.0.1:3000（api/main.py CORS_ORIGINS）。
  // 关掉浏览器的同源检查只影响这一次验证，不改后端、不改产品端口。
  if (!APP.includes("3000")) args.push("--disable-web-security", "--disable-site-isolation-trials");
  args.push("about:blank");
  const chrome = spawn(CHROME, args, { stdio: "ignore" });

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

    // ── 1. 起卦在第二层：问这件事 → 起卦 ────────────────────────────
    await waitFor(() => cdp.eval(`return Boolean(document.body)
      && document.body.innerText.includes("问这件事");`),
      { timeout: 30000, label: "首页渲染" });
    await waitFor(() => cdp.eval(`${HELPERS}
      const hit = [...document.querySelectorAll("button")]
        .find((b) => (b.textContent || "").includes("问这件事"));
      return hydrated(hit);
    `), { timeout: 30000, label: "首页水合" });

    const entryCount = await cdp.eval(`
      return [...document.querySelectorAll("button.entry-col")].length;
    `);
    record("首页只有两张意图卡：看这个人 / 问这件事", entryCount === 2,
      `实际 ${entryCount} 张`);

    const chooser = await cdp.eval(`${HELPERS}
      const hit = [...document.querySelectorAll("button")]
        .find((b) => (b.textContent || "").includes("问这件事"));
      if (!hit) return "找不到「问这件事」意图卡";
      hit.click();
      await new Promise((r) => setTimeout(r, 900));
      const text = document.body.innerText;
      const cards = [...document.querySelectorAll("button.entry-col")].length;
      if (!text.includes("塔罗开牌")) return "意图页里没有「塔罗开牌」";
      if (!text.includes("起卦")) return "意图页里没有「起卦」";
      return cards === 2 ? "ok" : ("方式卡 " + cards + " 张");
    `);
    record("问这件事 → 塔罗 / 起卦 两种方式", chooser === "ok",
      chooser === "ok" ? "" : String(chooser));

    const entered = await cdp.eval(`${HELPERS}
      const hit = [...document.querySelectorAll("button.entry-col")]
        .find((b) => (b.textContent || "").includes("起卦"));
      if (!hit) return "方式页里找不到「起卦」";
      hit.click();
      await new Promise((r) => setTimeout(r, 900));
      return document.querySelector('input[type="datetime-local"]') ? "ok" : "点了但表单没出来";
    `);
    record("点「起卦」进入表单", entered === "ok", entered === "ok" ? "" : String(entered));

    // ── 2. 空问题 → 提交按钮禁用 ─────────────────────────────────
    const gated = await cdp.eval(`${HELPERS}
      const submit = [...document.querySelectorAll("button")]
        .find((b) => (b.textContent || "").replace(/\\s/g, "") === "起卦" && b.disabled);
      const hint = document.body.innerText.includes("一卦只回答一件事");
      const when = document.querySelector('input[type="datetime-local"]')?.value || "";
      return { disabled: Boolean(submit), hint, when };
    `);
    record("所问之事为空 → 提交禁用 + 说明原因", gated?.disabled === true && gated?.hint === true);
    record("起卦时间默认已填（挂载后取当前时间）", Boolean(gated?.when), String(gated?.when));

    // ── 3. 摇卦：本地随机，不发请求 ───────────────────────────────
    const toss = await cdp.eval(`${HELPERS}
      window.__guaCalls = [];
      const original = window.fetch;
      window.fetch = (...args) => {
        const url = String(args[0]);
        if (url.includes("/api/gua")) window.__guaCalls.push(url);
        return original(...args);
      };
      if (!clickText("摇卦")) return { error: "找不到「摇卦」方式" };
      await new Promise((r) => setTimeout(r, 300));
      for (let i = 0; i < 6; i += 1) {
        const button = [...document.querySelectorAll("button")]
          .find((b) => (b.textContent || "").includes("掷一次"));
        if (!button) return { error: "找不到「掷一次」按钮（第 " + (i + 1) + " 次）" };
        button.click();
        await new Promise((r) => setTimeout(r, 120));
      }
      const body = document.body.innerText;
      return {
        calls: window.__guaCalls.length,
        marks: (body.match(/本地掷出/g) || []).length,
        full: body.includes("六爻已满"),
        values: (body.match(/(老阴|少阳|少阴|老阳)（[6-9]）/g) || []).length,
      };
    `);
    record("「掷一次」六次都在浏览器本地掷（零 /api/gua 请求）", toss?.calls === 0,
      `${toss?.calls ?? "?"} 次请求`);
    record("六爻掷满并逐个显示结果", toss?.marks === 6 && toss?.full === true && toss?.values === 6,
      `本地掷出标记 ${toss?.marks} · 结果行 ${toss?.values}`);

    // ── 4. 数字卦 + 北京 + 问题 → 起卦 ───────────────────────────
    const submitted = await cdp.eval(`${HELPERS}
      const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
      if (!clickText("数字卦")) return "找不到「数字卦」方式";
      await sleep(300);
      const inputs = [...document.querySelectorAll('input[placeholder="?"]')];
      if (inputs.length !== 2) return "数字卦的数字输入不是两个：" + inputs.length;
      setValue(inputs[0], "8");
      setValue(inputs[1], "8");
      const third = document.querySelector('input[placeholder="留空"]');
      if (third) setValue(third, "1");
      const question = document.querySelector("textarea");
      if (!question) return "找不到所问之事";
      setValue(question, "这份工作要不要接");

      // 区划表是异步取的：省/市两级要等 options 真的到位，不等就会"下拉里没有北京"
      const waitOptions = async (label, want) => {
        for (let i = 0; i < 80; i += 1) {
          const select = document.querySelector("select[aria-label='" + label + "']");
          if (select) {
            const hit = [...select.options].find((o) => (o.textContent || "").includes(want));
            if (hit && hit.value) return { select, hit };
          }
          await sleep(250);
        }
        return null;
      };
      const province = await waitOptions("省", "北京");
      if (!province) return "省份下拉里没有北京（区划数据未到？）";
      setValue(province.select, province.hit.value);
      const city = await waitOptions("市", "北京");
      if (!city) return "城市下拉里没有北京";
      setValue(city.select, city.hit.value);
      await sleep(600);
      const county = document.querySelector("select[aria-label='区县']");
      const first = county && [...county.options].find((o) => o.value);
      if (first) setValue(county, first.value);
      await sleep(500);

      const submit = [...document.querySelectorAll("button")]
        .find((b) => (b.textContent || "").replace(/\\s/g, "") === "起卦" && !b.disabled);
      if (!submit) return "起卦按钮仍是禁用态";
      submit.click();
      return "ok";
    `);
    record("填完 → 点「起卦」", submitted === "ok", submitted === "ok" ? "" : String(submitted));

    // ── 5. 卦象卡 / 声明卡 ───────────────────────────────────────
    await waitFor(() => cdp.eval(`
      return document.body.innerText.includes("按这个起卦");
    `), { timeout: 90000, interval: 600, label: "起卦声明卡" });

    const cast = await cdp.eval(`
      const body = document.body.innerText;
      return {
        lines: (body.match(/(初六|初九|六二|九二|六三|九三|六四|九四|六五|九五|上六|上九)/g) || []).join(","),
        primary: body.includes("地地坤"),
        moving: body.includes("六五"),
        changed: body.includes("水地比"),
        bodyUse: body.includes("坤土 / 坤土"),
        leaning: body.includes("比和"),
        label: body.includes("卦象"),
      };
    `);
    record("六爻图逐爻爻题（自下而上 6 条）",
      (cast?.lines ?? "").split(",").filter(Boolean).length >= 6, String(cast?.lines));
    record("本卦 / 动爻 / 变卦 与 cast 一致",
      cast?.primary === true && cast?.moving === true && cast?.changed === true);
    record("体用一行与 cast 一致（坤土 / 坤土 · 比和）",
      cast?.bodyUse === true && cast?.leaning === true);

    const declared = await cdp.eval(`
      const body = document.body.innerText;
      return {
        methodSource: body.includes("数字卦（用户报数取余：上卦 %8、下卦 %8、动爻 %6）"),
        raw: body.includes("报数") && body.includes("8、8、1"),
        solarApplied: !body.includes("未校正"),
        lunar: body.includes("农历取数")
          && /[甲乙丙丁戊己庚辛壬癸][子丑寅卯辰巳午未申酉戌亥]年.+月.+日/.test(body),
        place: body.includes("北京") || body.includes("东城"),
      };
    `);
    record("声明卡：起卦方式原文照抄", declared?.methodSource === true);
    record("声明卡：真太阳时已校正 / 农历取数 / 地点",
      declared?.solarApplied === true && declared?.lunar === true && declared?.place === true);
    record("声明卡：原始输入（报数 8、8、1）", declared?.raw === true);

    // ── 6. 解读：主题卡 / 边界 / 反馈 / 无 focus 切换 ─────────────
    await waitFor(() => cdp.eval(`
      const body = document.body.innerText;
      return body.includes("哪里不可靠") || body.includes("已成卦");
    `), { timeout: 180000, interval: 800, label: "整篇写完" });
    await sleep(1200);

    const reading = await cdp.eval(`
      const body = document.body.innerText;
      return {
        cards: [...document.querySelectorAll("ol > li > div > h3")].length,
        boundary: body.includes("这卦哪里不可靠"),
        heading: body.includes("这一卦最突出的"),
        boundaryItems: (body.match(/一卦一事/g) || []).length,
        feedback: ["符合我", "不太像", "想深入"].filter((t) => body.includes(t)).length,
        depth: ["简洁", "标准", "专业"].filter((t) => body.includes(t)).length,
        focusSwitch: body.includes("换个方向再看"),
        followUp: body.includes("还想问什么"),
        forbidden: ["上升", "宫位", "十神", "大限"].filter((t) => body.includes(t)),
        rawFolds: body.includes("原始数据（引擎输出）"),
        insight: (document.querySelector("p.border-l-\\\\[3px\\\\]")?.textContent || "").trim(),
      };
    `);
    record("主题卡 2–3 张（一卦一事的张数契约）",
      (reading?.cards ?? 0) >= 2 && (reading?.cards ?? 0) <= 3, `${reading?.cards} 张`);
    record("边界段（含「一卦一事」）", reading?.boundary === true && (reading?.boundaryItems ?? 0) > 0);
    record("栏目名跟着体系走（「这一卦最突出的 / 这卦哪里不可靠」）",
      reading?.heading === true);
    record("反馈按钮复用现有实现（3 个）", reading?.feedback === 3, `${reading?.feedback}`);
    record("简洁/标准/专业三档存在", reading?.depth === 3, `${reading?.depth}`);
    record("起卦板块没有「换个方向再看」", reading?.focusSwitch === false);
    record("起卦板块没有「还想问什么」追问", reading?.followUp === false);
    record("界面不出现其他体系术语（上升/宫位/十神/大限）",
      (reading?.forbidden ?? []).length === 0,
      (reading?.forbidden ?? []).join("/") || "干净");
    record("没有空的「原始数据」折叠按钮", reading?.rawFolds === false);
    record("洞察句渲染", Boolean(reading?.insight), String(reading?.insight ?? "").slice(0, 36) + "…");

    // ── 7. 桌面整页截图 ─────────────────────────────────────────
    let metrics = await cdp.send("Page.getLayoutMetrics");
    let height = Math.min(Math.ceil(metrics.cssContentSize?.height ?? 2000), 12000);
    await cdp.send("Emulation.setDeviceMetricsOverride",
      { width: 1440, height, deviceScaleFactor: 1, mobile: false });
    let shot = await cdp.send("Page.captureScreenshot", { format: "png", captureBeyondViewport: true });
    writeFileSync(resolve(HERE, "shots", "gua_reading.png"), Buffer.from(shot.data, "base64"));
    record("桌面截图", true, "_tools/shots/gua_reading.png");

    // ── 8. 390 宽：不能横向溢出 ─────────────────────────────────
    await cdp.send("Emulation.setDeviceMetricsOverride",
      { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
    await sleep(1000);
    const mobile = await cdp.eval(`
      const doc = document.documentElement;
      const overflow = [...document.querySelectorAll("*")]
        .filter((el) => el.getBoundingClientRect().width > 390.5)
        .map((el) => el.tagName + "." + String(el.className || "").slice(0, 40));
      return { scrollWidth: doc.scrollWidth, clientWidth: doc.clientWidth,
               wider: overflow.slice(0, 5) };
    `);
    record("390 宽不横向溢出", (mobile?.scrollWidth ?? 0) <= 390,
      `scrollWidth=${mobile?.scrollWidth} · 超宽元素 ${JSON.stringify(mobile?.wider)}`);
    metrics = await cdp.send("Page.getLayoutMetrics");
    height = Math.min(Math.ceil(metrics.cssContentSize?.height ?? 2000), 14000);
    await cdp.send("Emulation.setDeviceMetricsOverride",
      { width: 390, height, deviceScaleFactor: 2, mobile: true });
    shot = await cdp.send("Page.captureScreenshot", { format: "png", captureBeyondViewport: true });
    writeFileSync(resolve(HERE, "shots", "gua_reading_390.png"), Buffer.from(shot.data, "base64"));
    record("390 宽截图", true, "_tools/shots/gua_reading_390.png");

    // ── 9. 地点未解析 / 体用不专：另一卦（不填地点 + 手动摇卦） ──
    const back = await cdp.eval(`${HELPERS}
      await new Promise((r) => setTimeout(r, 200));
      if (!clickText("重新选择")) return "找不到「重新选择」";
      await new Promise((r) => setTimeout(r, 1200));
      // 回首页后是两层入口：先「问这件事」，再「起卦」
      const intent = [...document.querySelectorAll("button")]
        .find((b) => (b.textContent || "").includes("问这件事"));
      if (!intent) return "回不到首页（找不到「问这件事」）";
      intent.click();
      await new Promise((r) => setTimeout(r, 900));
      const hit = [...document.querySelectorAll("button.entry-col")]
        .find((b) => (b.textContent || "").includes("起卦"));
      if (!hit) return "意图页里找不到「起卦」";
      hit.click();
      await new Promise((r) => setTimeout(r, 900));
      if (!clickText("摇卦")) return "找不到「摇卦」";
      await new Promise((r) => setTimeout(r, 300));
      // 自下而上：7 8 9 6 7 8（上卦与下卦都有动爻 → 体用不专）
      const order = ["少阳", "少阴", "老阳", "老阴", "少阳", "少阴"];
      const rows = [...document.querySelectorAll("li")]
        .filter((li) => (li.textContent || "").includes("第") && (li.textContent || "").includes("爻"));
      // 界面自上而下是第 6→1 爻，所以按倒序点
      const byPosition = {};
      for (const row of rows) {
        const hit = (row.textContent || "").match(/第\\s*([1-6])\\s*爻/);
        if (hit) byPosition[Number(hit[1])] = row;
      }
      for (let position = 1; position <= 6; position += 1) {
        const row = byPosition[position];
        if (!row) return "找不到第 " + position + " 爻";
        const button = [...row.querySelectorAll("button")]
          .find((b) => (b.textContent || "").includes(order[position - 1]));
        if (!button) return "第 " + position + " 爻点不到「" + order[position - 1] + "」";
        button.click();
        await new Promise((r) => setTimeout(r, 120));
      }
      const question = document.querySelector("textarea");
      setValue(question, "这次要不要答应");
      await new Promise((r) => setTimeout(r, 400));
      const submit = [...document.querySelectorAll("button")]
        .find((b) => (b.textContent || "").replace(/\\s/g, "") === "起卦" && !b.disabled);
      if (!submit) return "起卦按钮仍是禁用态";
      submit.click();
      return "ok";
    `);
    record("手动摇卦（自下而上 7/8/9/6/7/8）+ 不填地点 → 起卦", back === "ok",
      back === "ok" ? "" : String(back));

    await waitFor(() => cdp.eval(`
      return document.body.innerText.includes("按这个起卦");
    `), { timeout: 90000, interval: 600, label: "第二卦声明卡" });

    const second = await cdp.eval(`
      const body = document.body.innerText;
      return {
        consequence: body.includes("不做真太阳时校正"),
        solarOff: body.includes("未校正"),
        uncertain: body.includes("这一项不确定"),
        uncertainItems: (body.match(/未做真太阳时校正/g) || []).length,
        bothMove: body.includes("体用不专"),
        // 原文版本问题（断句/异文）必须单列：它不是"这张卦不可信"，
        // 而是"我们引的那份文本不够硬"，混进红色不确定框会误导读者。
        textualBlock: body.includes("原文版本说明"),
        // 这一卦不一定是"断句存疑"的那几卦（只有讼/剥/坎三卦标了 disputed），
        // 所以正向断言写成"有则显示、无则不占位"，而不是硬要求出现。
        disputedShown: /各本略有不同|断句/.test(body),
        textualInUncertain: /这一项不确定[\s\S]{0,120}断句/.test(body),
      };
    `);
    record("地点未解析 → 显示 consequence 那句话", second?.consequence === true);
    record("真太阳时未做 → 写明原因", second?.solarOff === true);
    record("不确定项显眼列出", second?.uncertain === true && (second?.uncertainItems ?? 0) > 0);
    record("体用不专 → 卦象卡标出原因", second?.bothMove === true);
    record("原文版本问题单列（有则显示、无则不占位）",
      (second?.textualBlock ?? null) === (second?.disputedShown ?? null),
      `block=${second?.textualBlock} disputed=${second?.disputedShown}`);
    record("断句问题不混进「这一项不确定」", second?.textualInUncertain === false);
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
}

main().catch((error) => {
  console.error("浏览器实测失败：", error);
  process.exitCode = 2;
});
