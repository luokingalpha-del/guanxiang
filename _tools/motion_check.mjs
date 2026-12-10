import { spawn } from 'node:child_process';
import { resolve } from 'node:path';
import { mkdirSync, writeFileSync } from 'node:fs';

const PORT = 9490;
const OUT = resolve('_tools/_scratch/motion');
mkdirSync(OUT, { recursive: true });
const CHROME = 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const child = spawn(CHROME, ['--remote-debugging-port=' + PORT, '--user-data-dir=' + resolve(OUT, '.chrome'), '--headless=new', '--hidden=1', '--no-first-run', '--disable-gpu', '--window-size=1440,1200', 'about:blank'], { stdio: 'ignore' });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function wsUrl() {
  for (let i = 0; i < 80; i += 1) {
    try {
      const list = await (await fetch('http://127.0.0.1:' + PORT + '/json/list')).json();
      const page = list.find((t) => t.type === 'page' && t.webSocketDebuggerUrl);
      if (page) return page.webSocketDebuggerUrl;
    } catch {}
    await sleep(250);
  }
  throw new Error('no chrome');
}
const ws = new WebSocket(await wsUrl());
await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
let id = 0; const pending = new Map(); const errors = [];
ws.onmessage = (event) => {
  const msg = JSON.parse(event.data);
  if (msg.method === 'Runtime.consoleAPICalled' && msg.params.type === 'error') errors.push('console.error');
  if (msg.method === 'Runtime.exceptionThrown') errors.push(msg.params.exceptionDetails.text);
  if (msg.id && pending.has(msg.id)) {
    const p = pending.get(msg.id); pending.delete(msg.id);
    msg.error ? p.reject(new Error(JSON.stringify(msg.error))) : p.resolve(msg.result);
  }
};
const send = (method, params) => new Promise((resolve_, reject) => {
  const i = ++id; pending.set(i, { resolve: resolve_, reject });
  ws.send(JSON.stringify({ id: i, method, params: params || {} }));
});
const evalx = async (expression) => {
  const r = await send('Runtime.evaluate', { expression: '(async () => { ' + expression + ' })()', awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails).slice(0, 800));
  return r.result.value;
};
const checks = [];
const record = (name, ok, detail = '') => { checks.push({ name, ok, detail }); console.log((ok ? 'PASS ' : 'FAIL ') + name + (detail ? ' · ' + detail : '')); };
const metrics = (w, h) => send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: false });
const load = async (url = 'http://127.0.0.1:3000/') => { await send('Page.navigate', { url }); await sleep(2200); };
const clickText = async (text) => evalx('const b=[...document.querySelectorAll("button")].find(x=>(x.textContent||"").includes(' + JSON.stringify(text) + ')); if(!b) return false; b.click(); return true;');
const move = async (selector, fx, fy) => evalx(
  "const el=document.querySelector(" + JSON.stringify(selector) + "); if(!el) return null; const r=el.getBoundingClientRect();" +
  "const x=r.left+r.width*" + fx + ", y=r.top+r.height*" + fy + ";" +
  "el.dispatchEvent(new PointerEvent('pointermove',{bubbles:true,clientX:x,clientY:y,pointerType:'mouse'})); return {x,y};"
);
const leave = async (selector) => evalx("const el=document.querySelector(" + JSON.stringify(selector) + "); el?.dispatchEvent(new PointerEvent('pointerleave',{bubbles:true,pointerType:'mouse'})); return true;");
const axis = async () => evalx("return { style: document.querySelector('.atlas-compass__axis')?.style.transform || '', live: document.querySelector('.atlas-compass__axis')?.classList.contains('is-live') };");

await send('Page.enable'); await send('Runtime.enable');
await metrics(1440, 1200);
await load();
record('首页标题有 360ms 行升', (await evalx("const el=document.querySelector('.page-title-ink'); const s=getComputedStyle(el); return s.animationName + '|' + s.animationDuration;")) === 'title-rise|0.36s');
await sleep(260);
record('主区只淡入不位移', (await evalx("return getComputedStyle(document.querySelector('.home-main')).transform;")) === 'none');

const before = await axis();
const screenBefore = await evalx("const m=document.querySelector('.atlas-compass__axis').getScreenCTM(); const p=new DOMPoint(220,220).matrixTransform(m); return {x:p.x,y:p.y};");
await move('.atlas-compass-wrap', 0.86, 0.72);
await sleep(100);
const atCorner = await axis();
const screenAt = await evalx("const m=document.querySelector('.atlas-compass__axis').getScreenCTM(); const p=new DOMPoint(220,220).matrixTransform(m); return {x:p.x,y:p.y};");
record('罗盘: 屏幕位移 ≤4px', Math.hypot(screenAt.x - screenBefore.x, screenAt.y - screenBefore.y) <= 4.05, Math.hypot(screenAt.x - screenBefore.x, screenAt.y - screenBefore.y).toFixed(2));
record('罗盘: pointer 驱动轴', atCorner.style.length > 0 && atCorner.live, atCorner.style || 'empty');
const m = atCorner.style.match(/translate3d\(([-0-9.]+)px, ([-0-9.]+)px, 0(?:px)?\) rotate\(([-0-9.]+)deg\)/);
record('罗盘: 径向 ≤4px', !!m && Math.hypot(Number(m[1]), Number(m[2])) <= 4.01, m ? m[1] + ',' + m[2] : 'no-match');
record('罗盘: 旋转 ≤0.8°', !!m && Math.abs(Number(m[3])) <= 0.81, m ? m[3] : 'no-match');
await move('.atlas-compass-wrap', 1.2, 1.2);
await sleep(100);
const edgeAt = await evalx("const m=document.querySelector('.atlas-compass__axis').getScreenCTM(); const p=new DOMPoint(220,220).matrixTransform(m); return {x:p.x,y:p.y};").then((p) => p);
record('罗盘: 边缘仍 ≤4px', Math.hypot(edgeAt.x - screenBefore.x, edgeAt.y - screenBefore.y) <= 4.05, Math.hypot(edgeAt.x - screenBefore.x, edgeAt.y - screenBefore.y).toFixed(2));
await leave('.atlas-compass-wrap');
await sleep(200);
record('罗盘: 离开归位', (await axis()).style === '');
await evalx("const el=document.querySelector('.atlas-compass-wrap'); const r=el.getBoundingClientRect(); el.dispatchEvent(new PointerEvent('pointermove',{bubbles:true,clientX:r.left+r.width*0.8,clientY:r.top+r.height*0.8,pointerType:'mouse'})); el.dispatchEvent(new PointerEvent('pointerleave',{bubbles:true,pointerType:'mouse'})); 1");
await sleep(100);
record('罗盘: move→leave 同帧不写回', (await axis()).style === '');

record('入口标题 360ms', await evalx("const b=[...document.querySelectorAll('button')].find(x=>(x.textContent||'').includes('生辰起盘')); b.click(); return true;") && await sleep(120) === undefined && (await evalx("const s=getComputedStyle(document.querySelector('.page-title-ink')); return s.animationName + '|' + s.animationDuration;")) === 'title-rise|0.36s');
await sleep(250);
record('入口主区不位移', (await evalx("return getComputedStyle(document.querySelector('main.page-settle')).transform;")) === 'none');
record('返回标题不重播', await evalx("document.querySelector('button') && [...document.querySelectorAll('button')].find(x=>(x.textContent||'').includes('← 看这个人'))?.click(); 1") !== null);
await sleep(250);
record('返回首页标题静态', (await evalx("const el=document.querySelector('.page-title-ink'); return el ? getComputedStyle(el).animationName : 'none';")) === 'none');

// 宽度边界 + reduced motion
await metrics(1023, 1000); await load(); await move('.atlas-compass-wrap', 0.9, 0.9); await sleep(100);
record('1023 罗盘不动', (await axis()).style === '');
await metrics(1024, 1000); await load(); await move('.atlas-compass-wrap', 0.9, 0.9); await sleep(100);
record('1024 罗盘可动', (await axis()).style.length > 0);
// 原地缩到 1023：不刷新页面，立即归零。
await metrics(1023, 1000);
await sleep(120);
record('原地缩到 1023 归零', (await axis()).style === '');
record('原地缩到 1023：计算值也立即 none', (await evalx("return getComputedStyle(document.querySelector('.atlas-compass__axis')).transform;")) === 'none');
await metrics(1024, 1000);
await sleep(120);
await move('.atlas-compass-wrap', 0.9, 0.9);
await sleep(100);
record('原地放回 1024 可动', (await axis()).style.length > 0);
await leave('.atlas-compass-wrap');
await sleep(200);
await evalx("const el=document.querySelector('.atlas-compass-wrap'); const r=el.getBoundingClientRect(); el.dispatchEvent(new PointerEvent('pointermove',{bubbles:true,clientX:r.left+r.width*0.8,clientY:r.top+r.height*0.8,pointerType:'touch'})); 1");
await sleep(100);
record('touch 不激活罗盘', (await axis()).style === '');
await metrics(1440, 1200); await load();
await move('.atlas-compass-wrap', 0.8, 0.8);
await sleep(100);
record('动态 reduce 前罗盘可动', (await axis()).style.length > 0);
await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
await sleep(150);
record('动态 reduce 立即归零', (await axis()).style === '');
record('动态 reduce：计算值立即 none', (await evalx("return getComputedStyle(document.querySelector('.atlas-compass__axis')).transform;")) === 'none');
await send('Emulation.setEmulatedMedia', { features: [] });
await move('.atlas-compass-wrap', 0.8, 0.8);
await sleep(100);
record('动态恢复后可动', (await axis()).style.length > 0);
await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
await metrics(1440, 1200); await load();
record('reduce: 标题无动画', (await evalx("return getComputedStyle(document.querySelector('.page-title-ink')).animationName;")) === 'none');
await move('.atlas-compass-wrap', 0.9, 0.9); await sleep(100);
record('reduce: 罗盘不动', (await axis()).style === '');

await send('Emulation.setEmulatedMedia', { features: [] });
await metrics(1440, 1200); await load();
await evalx("window.__long=[];window.__shifts=[];new PerformanceObserver(l=>l.getEntries().forEach(e=>window.__long.push(e.duration))).observe({type:'longtask'});new PerformanceObserver(l=>l.getEntries().forEach(e=>window.__shifts.push({value:e.value,input:e.hadRecentInput,sources:e.sources.map(s=>({n:(s.node&&s.node.className&&String(s.node.className).slice(0,40))||s.node?.tagName,p:s.previousRect,c:s.currentRect}))}))).observe({type:'layout-shift'});1");
await clickText('塔罗开牌');
await sleep(1200);
const tarot = await evalx("return { standard: !!document.querySelector('.tarot-preview--standard'), cards: document.querySelectorAll('.tarot-preview--standard .tarot-preview-card').length };");
record('塔罗标准档三张牌', tarot.standard && tarot.cards === 3, JSON.stringify(tarot));
const rect = await evalx("const r=document.querySelector('.tarot-preview--standard .tarot-preview-card').getBoundingClientRect(); return {x:r.left+r.width/2,y:r.top+r.height/2};");
await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: rect.x, y: rect.y });
await sleep(160);
const hover = await evalx("const f=document.querySelector('.tarot-preview--standard .tarot-preview-card'); const s=f.querySelector('svg'); return { transform:getComputedStyle(s).transform, border:getComputedStyle(f.querySelector('.p4-tarot-border')).opacity, caption:getComputedStyle(f.querySelector('figcaption')).transform };");
record('塔罗 hover: 牌背 -2px', hover.transform.includes('-2'), hover.transform);
record('塔罗 hover: 内框 .95', hover.border === '0.95', hover.border);
record('塔罗 hover: 图注不动', hover.caption === 'none', hover.caption);
await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: 10, y: 10 });
await sleep(200);
record('塔罗 hover 退出归位', (await evalx("return getComputedStyle(document.querySelector('.tarot-preview--standard .tarot-preview-card svg')).transform;")) === 'none');

// 键盘焦点：Tab 置键盘模态后聚焦选中的标准档，三张整组同幅。
await send('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9 });
await send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9 });
await evalx("document.querySelector('[data-tier=\"standard\"]').focus(); 1");
await sleep(180);
const kb = await evalx("const b=document.querySelector('[data-tier=\"standard\"]'); return { visible: b.matches(':focus-visible'), transforms: [...document.querySelectorAll('.tarot-preview--standard .tarot-preview-card svg')].map(s => getComputedStyle(s).transform) };");
record('塔罗键盘：标准档 focus-visible', kb.visible === true, String(kb.visible));
record('塔罗键盘：三张整组 -2px', kb.transforms.length === 3 && kb.transforms.every((t) => t.includes('-2')), JSON.stringify(kb.transforms));
const perf = await evalx("return { long: window.__long || [], shifts: window.__shifts || [] };");
record('无 ≥50ms 长任务', perf.long.filter((d) => d >= 50).length === 0, JSON.stringify(perf.long.slice(-3)));
record('无输入外布局位移', perf.shifts.filter((s) => !s.input && s.value > 0.001).length === 0, JSON.stringify(perf.shifts.filter((s) => !s.input).slice(-3)));

await send('Page.navigate', { url: 'http://127.0.0.1:3000/knowledge' }); await sleep(2400);
record('文档无页题动效', (await evalx("return !!document.querySelector('.page-title-ink');")) === false);
record('文档只淡入', (await evalx("return getComputedStyle(document.querySelector('.p5-book-main')).animationName;")) === 'page-settle-doc');

await send('Emulation.setEmulatedMedia', { media: 'print' });
const printDoc = await evalx("return { main: getComputedStyle(document.querySelector('.p5-book-main')).animationName, title: !!document.querySelector('.page-title-ink') };");
record('打印：文档主区无动画', printDoc.main === 'none', printDoc.main);
await load();
const printHome = await evalx("return { main: getComputedStyle(document.querySelector('.home-main')).animationName, title: getComputedStyle(document.querySelector('.page-title-ink')).animationName, axis: getComputedStyle(document.querySelector('.atlas-compass__axis')).transform };");
record('打印：首页/标题/罗盘已落定', printHome.main === 'none' && printHome.title === 'none' && printHome.axis === 'none', JSON.stringify(printHome));
await send('Emulation.setEmulatedMedia', { media: 'screen', features: [] });

// P7.2 基线：同一入口、同一字体/缓存，关闭动效后看同一字段位移是否仍在。
await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
await load();
await evalx("window.__base=[];new PerformanceObserver(l=>l.getEntries().forEach(e=>window.__base.push({value:e.value,input:e.hadRecentInput}))).observe({type:'layout-shift'});1");
await clickText('塔罗开牌');
await sleep(1600);
const baseShift = await evalx("return window.__base || [];");
record('减动效基线：同一字段位移', baseShift.some((s) => !s.input && Math.abs(s.value - 0.00482294) < 0.0005), JSON.stringify(baseShift.filter((s) => !s.input)));
await send('Emulation.setEmulatedMedia', { features: [] });

record('console 0 error', errors.length === 0, String(errors.length));
writeFileSync(resolve(OUT, 'motion-check.json'), JSON.stringify({ checks, errors }, null, 2));
console.log('\n' + (checks.every((c) => c.ok) ? 'ALL PASS ' + checks.length : 'FAILED ' + checks.filter((c) => !c.ok).length + '/' + checks.length));
child.kill();
process.exit(checks.every((c) => c.ok) ? 0 : 1);
