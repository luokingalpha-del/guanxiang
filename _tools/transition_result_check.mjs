import { spawn } from 'node:child_process';
import { resolve } from 'node:path';
import { mkdirSync, writeFileSync } from 'node:fs';

const PORT = 9480;
const OUT = resolve('_tools/_scratch/transition');
mkdirSync(OUT, { recursive: true });
const CHROME = 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const child = spawn(CHROME, ['--remote-debugging-port=' + PORT, '--user-data-dir=' + resolve(OUT, '.chrome-result'), '--headless=new', '--hidden=1', '--no-first-run', '--disable-gpu', '--window-size=390,844', 'about:blank'], { stdio: 'ignore' });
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
let id = 0; const pending = new Map(); const errors = []; const requests = [];
ws.onmessage = (event) => {
  const msg = JSON.parse(event.data);
  if (msg.method === 'Runtime.consoleAPICalled' && msg.params.type === 'error') errors.push('console.error');
  if (msg.method === 'Runtime.exceptionThrown') errors.push(msg.params.exceptionDetails.text);
  if (msg.method === 'Network.requestWillBeSent' && msg.params.request.url.includes('/api/reading')) requests.push(Date.now());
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
const waitFor = async (label, expression, timeout = 30000) => {
  const started = Date.now();
  for (;;) {
    const value = await evalx(expression);
    if (value) return value;
    if (Date.now() - started > timeout) throw new Error('timeout: ' + label);
    await sleep(100);
  }
};
const clickText = async (text) => evalx('const b=[...document.querySelectorAll("button")].find(x=>(x.textContent||"").includes(' + JSON.stringify(text) + ')); if(!b) return false; b.click(); return true;');

await send('Page.enable'); await send('Runtime.enable'); await send('Network.enable');
await send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
await send('Page.navigate', { url: 'http://127.0.0.1:3000/' });
await sleep(2400);

record('390 进入生辰入口', await clickText('生辰起盘'));
await waitFor('birth form', "return !!document.querySelector('[data-entry-submit]');");
record('初始滚动在顶部', (await evalx('return window.scrollY;')) === 0);

await evalx("const set=(el,v)=>{const s=Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el),'value')?.set;s?.call(el,v);el.dispatchEvent(new Event(el.tagName==='SELECT'?'change':'input',{bubbles:true}));};const d=document.querySelector('input[placeholder=\"1990-05-20\"]');if(d)set(d,'1990-05-20');const t=document.querySelector('input[type=\"time\"]');if(t)set(t,'14:30');const m=[...document.querySelectorAll('button')].find(b=>b.textContent.trim()==='男');m?.click();return true;");
await sleep(400);
for (const pair of [['省','北京'],['市','北京'],['区县','东城']]) {
  const label = pair[0], hint = pair[1];
  await waitFor('place ' + label, 'return document.querySelector(\'select[aria-label="' + label + '"]\')?.options.length > 1;');
  await evalx("const el=document.querySelector('select[aria-label=\"" + label + "\"]');const values=[...el.options].map(i=>i.value).filter(Boolean);const value=values.find(i=>i.includes(" + JSON.stringify(hint) + "))??values[0];const s=Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set;s.call(el,value);el.dispatchEvent(new Event('change',{bubbles:true}));return true;");
}
await waitFor('submit enabled', "return document.querySelector('[data-entry-submit]')?.disabled === false;");
await evalx("document.querySelector('[data-entry-submit]')?.scrollIntoView({block:'center'});1");
await sleep(300);
const beforeScroll = await evalx('return window.scrollY;');
record('提交前确实在长表单中段', beforeScroll > 120, String(beforeScroll));
const clickAt = Date.now();
record('点起盘', await evalx("const b=document.querySelector('[data-entry-submit]');if(!b||b.disabled)return false;b.click();return true;"));

await waitFor('reading main', "return !!document.querySelector('main.p3-reading-main');", 30000);
const first = await evalx("return new Promise((resolve)=>requestAnimationFrame(()=>resolve({scrollY:window.scrollY,theme:document.documentElement.dataset.theme,active:document.activeElement?.tagName,duration:getComputedStyle(document.querySelector('main.p3-reading-main')).animationDuration,titleDuration:getComputedStyle(document.querySelector('.page-title-ink')).animationDuration})))");
record('结果首帧：回顶', first.scrollY === 0, String(first.scrollY));
record('结果首帧：chart 主题', first.theme === 'chart', first.theme);
record('结果首帧：焦点页题', first.active === 'H1', String(first.active));
record('结果首帧：150ms 落定', first.duration === '0.15s', first.duration);
record('结果页题：360ms 行升', first.titleDuration === '0.36s', first.titleDuration || 'none');
record('提交后 /api/reading 发出', requests.length > 0 && requests[0] - clickAt < 300, requests.length ? String(requests[0] - clickAt) + 'ms' : 'none');
await waitFor('stream verdict', "return (document.querySelector('[data-testid=reading-verdict]')?.textContent || '').length > 10;", 90000);
record('流式正文已出现', true);
const shot = await send('Page.captureScreenshot', { format: 'png' });
writeFileSync(resolve(OUT, 'result-390-first.png'), Buffer.from(shot.data, 'base64'));

record('点返回', await clickText('← 返回'));
await waitFor('entry restored', "return !!document.querySelector('[data-entry-submit]');", 15000);
await sleep(250);
const back = await evalx("return {scrollY:window.scrollY,activeSubmit:document.activeElement?.matches?.('[data-entry-submit]')===true,date:document.querySelector('input[placeholder=\"1990-05-20\"]')?.value,time:document.querySelector('input[type=\"time\"]')?.value,duration:getComputedStyle(document.querySelector('main.page-settle')).animationDuration}");
record('返回：恢复提交前滚动', Math.abs(back.scrollY - beforeScroll) <= 8, beforeScroll + ' -> ' + back.scrollY);
record('返回：焦点回提交按钮', back.activeSubmit === true);
record('返回：草稿日期仍在', back.date === '1990-05-20', String(back.date));
record('返回：草稿时刻仍在', back.time === '14:30', String(back.time));
record('返回：120ms 回退', back.duration === '0.12s', back.duration || 'none');

// 历史「再看一次」：不是入口提交，返回时不应恢复入口滚动，应回表单顶部。
record('回首页看历史', await clickText('← 看这个人'));
await waitFor('history item', "return !![...document.querySelectorAll('button')].find(b => (b.textContent||'').includes('再看一次'));", 10000);
await evalx("const b=[...document.querySelectorAll('button')].find(x=>(x.textContent||'').includes('再看一次')); b?.scrollIntoView({block:'center'}); 1");
await sleep(250);
record('历史区已滚离顶部', (await evalx('return window.scrollY;')) > 0, String(await evalx('return window.scrollY;')));
record('历史再看一次', await clickText('再看一次'));
await waitFor('history reading', "return !!document.querySelector('main.p3-reading-main');", 30000);
record('历史阅读返回', await clickText('← 返回'));
await waitFor('history entry', "return !!document.querySelector('[data-entry-submit]');", 15000);
await sleep(250);
const historyBack = await evalx("return {scrollY:window.scrollY,active:document.activeElement?.tagName,title:document.querySelector('main h1')?.textContent}");
record('历史返回：回表单顶部', historyBack.scrollY < 8, String(historyBack.scrollY));
record('历史返回：焦点回页题', historyBack.active === 'H1', String(historyBack.active));
record('console 0 error', errors.length === 0, String(errors.length));

writeFileSync(resolve(OUT, 'result-transition.json'), JSON.stringify({ checks, errors, requests }, null, 2));
console.log('\n' + (checks.every((c) => c.ok) ? 'ALL PASS ' + checks.length : 'FAILED ' + checks.filter((c) => !c.ok).length + '/' + checks.length));
child.kill();
process.exit(checks.every((c) => c.ok) ? 0 : 1);