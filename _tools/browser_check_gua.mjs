/**
 * 浏览器实测（起卦入口）：真的在页面上点一遍。
 *
 * 为什么需要它：`tsc` 与 `next build` 只证明"编译得过"。起卦入口有三件
 * 只能靠真实 DOM 才能证伪的事：
 * 1. **摇卦的随机在浏览器本地**——录完六爻才允许一次只读取已掷爻的卦象预览；
 * 2. 真盘到页面的映射（六爻图的爻题、动爻高亮、体用一行与 `cast` 逐字对应）；
 * 3. 390 宽不横向溢出（`scrollWidth <= 390`）。
 *
 * 用法（API 与 WEB 都要在跑）：
 *   D:\nodejs\node.exe _tools\browser_check_gua.mjs
 */

import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { captureReading, monitorBrowser } from "./browser_check.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const PROFILE = resolve(HERE, "_scratch", `p3-gua-chrome-${process.pid}`);
const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const PORT = 9700 + (process.pid % 300);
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
  const args = [
    "--headless=new", `--remote-debugging-port=${PORT}`, `--user-data-dir=${PROFILE}`,
    "--no-first-run", "--no-default-browser-check", "--hide-scrollbars", "--disable-gpu",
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
    const monitor = await monitorBrowser(ws, cdp);
    await cdp.send("Emulation.setDeviceMetricsOverride",
      { width: 1440, height: 1200, deviceScaleFactor: 1, mobile: false });
    await cdp.send("Page.navigate", { url: APP });

    await waitFor(() => cdp.eval(`${HELPERS}
      return hydrated(document.querySelector('.home-method'));
    `), { label: "首页水合" });
    const intents = await cdp.eval(`
      const sections = [...document.querySelectorAll('.home-intent')];
      const methods = [...sections[1].querySelectorAll('.home-method')].map(button => button.textContent);
      return { groups: sections.map(section => section.querySelector('h2').textContent),
        methods: methods.map(text => text.includes("塔罗开牌") ? "塔罗开牌" : text.includes("起卦") ? "起卦" : text) };
    `);
    record("首页保留看这个人／问这件事两组意图",
      intents.groups.join("/") === "看这个人/问这件事");
    record("问这件事提供塔罗、起卦两个直达方式", intents.methods.join("/") === "塔罗开牌/起卦");
    const entered = await cdp.eval(`${HELPERS}
      return clickText("起卦", document.querySelectorAll('.home-intent')[1]);
    `);
    await waitFor(() => cdp.eval("return Boolean(document.querySelector('#gua-when'));"), { label: "起卦表单" });
    record("点「起卦」直接进入表单", entered);

    // ── 2. 空问题 → 提交按钮禁用 ─────────────────────────────────
    const gated = await waitFor(() => cdp.eval(`
      const submit = document.querySelector("button[data-entry-submit]");
      const hint = document.querySelector('label[for="gua-question"]')?.textContent.includes("一卦一事");
      const when = document.querySelector("#gua-when")?.value;
      return when && { disabled: submit?.disabled, hint, when };
    `), { label: "起卦时间默认值" });
    record("所问之事为空 → 提交禁用 + 说明原因", gated.disabled === true && gated.hint === true);
    record("起卦时间默认已填（挂载后取当前时间）", Boolean(gated.when), gated.when);
    await waitFor(() => cdp.eval("return Boolean(document.querySelector('[data-preview=ready]'));"),
      { label: "等默认时间卦预览完成" });

    // P2 的完整预览会在第六爻后请求一次。前五次必须纯本地，第六次请求只能提交既成的六爻。
    await cdp.eval(`${HELPERS}
      window.__guaCalls = [];
      const fetchPreview = window.fetch.bind(window);
      window.fetch = (url, options) => {
        if (new URL(url, location.href).pathname === "/api/gua" && options?.method === "POST") {
          window.__guaCalls.push(JSON.parse(options.body));
        }
        return fetchPreview(url, options);
      };
      return clickText("摇卦");
    `);
    const localThrows = await cdp.eval(`
      const checkpoints = [];
      for (let index = 1; index <= 6; index++) {
        const toss = [...document.querySelectorAll("button")].find(button => button.textContent.includes("掷一次"));
        if (!toss) throw new Error("无法继续本地掷第 " + index + " 爻");
        toss.click();
        await new Promise(requestAnimationFrame);
        const row = document.querySelector("#gua-line-" + index);
        checkpoints.push({ value: row.value, calls: window.__guaCalls.length,
          marked: row.closest("li").textContent.includes("本地掷出") });
      }
      return checkpoints;
    `);
    await waitFor(() => cdp.eval("return Boolean(document.querySelector('[data-preview=ready]'));"),
      { label: "摇卦直接预览显示" });
    const toss = await cdp.eval(`
      const values = Array.from({ length: 6 }, (_, index) => Number(document.querySelector("#gua-line-" + (index + 1)).value));
      return { values, all: document.body.innerText.includes("六爻已满"),
        calls: window.__guaCalls, marks: (document.body.innerText.match(/本地掷出/g) || []).length };
    `);
    record("前五爻无请求，第六爻仅预览已在本地掷好的六爻",
      localThrows.slice(0, 5).every(checkpoint => checkpoint.calls === 0)
      && toss.calls.length === 1 && toss.calls[0].method === "摇卦"
      && JSON.stringify(toss.calls[0].throws) === JSON.stringify(toss.values),
      `完整六爻后预览 ${toss.calls.length} 次`);
    record("六爻掷满并逐个显示有效爻值",
      toss.marks === 6 && toss.all && localThrows.every(checkpoint => checkpoint.marked && /^[6-9]$/.test(checkpoint.value)));

    // ── 4. 数字卦 + 北京 + 问题 → 起卦 ───────────────────────────
    const submitted = await cdp.eval(`${HELPERS}
      const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
      if (!clickText("数字卦")) return "找不到「数字卦」方式";
      await sleep(300);
      const inputs = [...document.querySelectorAll('input[id^="gua-number-"]')];
      if (inputs.length !== 3) return "数字卦的数字输入数：" + inputs.length;
      setValue(inputs[0], "8");
      setValue(inputs[1], "8");
      setValue(inputs[2], "1");
      const question = document.querySelector("#gua-question");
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

      const submit = document.querySelector("button[data-entry-submit]");
      if (!submit || submit.disabled || submit.textContent.trim() !== "起卦") return "起卦按钮仍是禁用态";
      submit.click();
      return "ok";
    `);
    record("填完 → 点「起卦」", submitted === "ok", submitted === "ok" ? "" : String(submitted));

    // ── 5. 卦象卡 / 声明卡 ───────────────────────────────────────
    await waitFor(() => cdp.eval(`
      return Boolean(document.querySelector("[data-gua-board]")) && document.body.innerText.includes("按这个起卦");
    `), { timeout: 90000, interval: 600, label: "起卦声明卡" });

    const cast = await cdp.eval(`
      const board = document.querySelector("[data-gua-board]");
      const body = board.innerText;
      const lines = [...board.querySelectorAll("[data-yao-line]")];
      const bodyUse = board.querySelector("[data-gua-body-use]").innerText;
      return {
        lines: lines.map(line => line.dataset.yaoLine),
        moving: lines.filter(line => line.dataset.moving === "true").map(line => line.dataset.yaoLine),
        thick: lines.every(line => {
          const strokes = [...line.querySelectorAll('[role="img"] > div:not([aria-hidden])')];
          return strokes.length === 2 && strokes.every(stroke => getComputedStyle(stroke).height === "4px");
        }),
        ring: Boolean(board.querySelector('[data-moving="true"] [role="img"] > [aria-hidden]')),
        primary: body.includes("地地坤"),
        mutual: [...board.querySelectorAll('dt')].some(term => term.textContent === "互卦"
          && term.nextElementSibling.textContent === "地地坤"),
        changed: body.includes("水地比"),
        bodyUse: bodyUse.includes("坤土 / 坤土"),
        leaning: bodyUse.includes("比和"),
      };
    `);
    record("六爻逐爻标题（顶六至初六），爻线厚 4px",
      cast.lines.join(",") === "上六,六五,六四,六三,六二,初六" && cast.thick, cast.lines.join(" / "));
    record("本卦 / 互卦 / 动爻 / 变卦 与 cast 一致",
      cast.primary && cast.mutual && cast.moving.join(",") === "六五" && cast.ring && cast.changed);
    record("体用一行与 cast 一致（坤土 / 坤土 · 比和）", cast.bodyUse && cast.leaning);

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
      return body.includes("已成卦");
    `), { timeout: 180000, interval: 800, label: "整篇写完" });
    await sleep(1200);

    const reading = await cdp.eval(`
      const body = document.body.innerText;
      return {
        cards: document.querySelectorAll("[data-reading-card]").length,
        boundary: body.includes("这卦哪里不可靠"),
        heading: body.includes("卦意要点"),
        boundaryItems: (body.match(/一卦一事/g) || []).length,
        feedback: ["符合我", "不太像", "想深入"].filter((t) => body.includes(t)).length,
        depth: ["简洁", "标准", "专业"].filter((t) => body.includes(t)).length,
        focusSwitch: Boolean(document.querySelector("[data-focus-switch]")),
        followUp: Boolean(document.querySelector("[data-followup]")),
        forbidden: ["上升", "宫位", "十神", "大限"].filter((t) => body.includes(t)),
        rawFolds: body.includes("原始数据（引擎输出）"),
        insight: (document.querySelector('[data-testid="reading-verdict"]')?.textContent || "").trim(),
      };
    `);
    record("主题卡 2–3 张（一卦一事的张数契约）",
      (reading?.cards ?? 0) >= 2 && (reading?.cards ?? 0) <= 3, `${reading?.cards} 张`);
    record("边界段（含「一卦一事」）", reading?.boundary === true && (reading?.boundaryItems ?? 0) > 0);
    record("栏目名跟着体系走（「卦意要点 / 这卦哪里不可靠」）",
      reading?.heading === true);
    record("反馈按钮复用现有实现（3 个）", reading?.feedback === 3, `${reading?.feedback}`);
    record("简洁/标准/专业三档存在", reading?.depth === 3, `${reading?.depth}`);
    record("起卦板块没有「换方向」", reading?.focusSwitch === false);
    record("起卦板块没有「追问」", reading?.followUp === false);
    record("界面不出现其他体系术语（上升/宫位/十神/大限）",
      (reading?.forbidden ?? []).length === 0,
      (reading?.forbidden ?? []).join("/") || "干净");
    record("没有空的「原始数据」折叠按钮", reading?.rawFolds === false);
    record("洞察句渲染", Boolean(reading?.insight), String(reading?.insight ?? "").slice(0, 36) + "…");

    record("真结果 SSE POST 返回 2xx", monitor.posts.some((post) => post.path === "/api/reading"
      && post.status >= 200 && post.status < 300));
    const done = await monitor.readingDone();
    record("SSE 完成事件来自真模型且无降级", done?.writer === "llm" && done.degraded === false,
      `writer=${done?.writer ?? "缺失"} degraded=${done?.degraded ?? "缺失"}`);
    await captureReading(cdp, "gua", 1440, monitor, record);
    await captureReading(cdp, "gua", 390, monitor, record);

    // ── 9. 地点未解析 / 体用不专：另一卦（不填地点 + 手动摇卦） ──
    const back = await cdp.eval(`${HELPERS}
      await new Promise((r) => setTimeout(r, 200));
      if (!clickText("重新选择")) return "找不到「重新选择」";
      await new Promise((r) => setTimeout(r, 1200));
      if (!clickText("起卦", document.querySelectorAll('.home-intent')[1])) return "找不到直达起卦";
      await new Promise((r) => setTimeout(r, 700));
      if (!clickText("摇卦")) return "找不到「摇卦」";
      await new Promise((r) => setTimeout(r, 350));
      const place = document.querySelector('select[aria-label="省"]');
      if (!place) return "找不到省份下拉";
      setValue(place, "");
      const order = [7, 8, 9, 6, 7, 8];
      for (let position = 1; position <= 6; position += 1) {
        const row = document.querySelector("#gua-line-" + position);
        if (!row) return "找不到第 " + position + " 爻";
        setValue(row, String(order[position - 1]));
        await new Promise(requestAnimationFrame);
        if (Number(row.value) !== order[position - 1]) return "第 " + position + " 爻取值错误";
      }
      const question = document.querySelector("#gua-question");
      setValue(question, "这次要不要答应");
      await new Promise((r) => setTimeout(r, 400));
      const submit = document.querySelector("button[data-entry-submit]");
      if (!submit || submit.disabled || place.value !== "") return "起卦没有就绪或地点未清空";
      submit.click();
      return "ok";
    `);
    record("手动摇卦（自下而上 7/8/9/6/7/8）+ 不填地点 → 起卦", back === "ok",
      back === "ok" ? "" : String(back));

    await waitFor(() => cdp.eval(`
      return Boolean(document.querySelector("[data-gua-board]")) && document.body.innerText.includes("按这个起卦");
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
    record("浏览器 console 0 error", monitor.errors.length === 0, monitor.errors.join("、"));
  } finally {
    try { ws?.close(); } catch { /* ignore */ }
    stop();
  }

  const failed = results.filter((item) => !item.ok);
  const mockups = resolve(HERE, "_scratch", "mockups");
  mkdirSync(mockups, { recursive: true });
  writeFileSync(resolve(mockups, "p3-gua-test.json"), JSON.stringify(results, null, 2));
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
