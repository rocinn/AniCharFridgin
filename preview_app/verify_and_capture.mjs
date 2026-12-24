// 使用 Chrome DevTools Protocol 对真实 HTML 预览做交互检查并截图（临时本地运行）
import fs from 'node:fs';
import path from 'node:path';

const debugPort = Number(process.env.CDP_PORT || 9333);
const baseUrl = process.env.PREVIEW_URL || 'http://127.0.0.1:4173/';
const outDir = path.resolve('黑暗初代光之巨人_还原版/previews');
fs.mkdirSync(outDir, { recursive: true });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

let targets = null;
for (let i = 0; i < 50; i++) {
  try {
    targets = await (await fetch(`http://127.0.0.1:${debugPort}/json`)).json();
    if (targets.some((t) => t.type === 'page')) break;
  } catch {}
  await sleep(200);
}
const pageTarget = targets?.find((t) => t.type === 'page');
if (!pageTarget) throw new Error('找不到 Chrome 页面目标');

const ws = new WebSocket(pageTarget.webSocketDebuggerUrl);
await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject; });

let nextId = 1;
const pending = new Map();
const runtimeErrors = [];
ws.onmessage = (ev) => {
  const msg = JSON.parse(ev.data);
  if (msg.id && pending.has(msg.id)) {
    const { resolve, reject } = pending.get(msg.id);
    pending.delete(msg.id);
    if (msg.error) reject(new Error(JSON.stringify(msg.error)));
    else resolve(msg.result);
  } else if (msg.method === 'Runtime.exceptionThrown') {
    runtimeErrors.push(msg.params.exceptionDetails?.text || 'Runtime exception');
  } else if (msg.method === 'Runtime.consoleAPICalled' && msg.params.type === 'error') {
    runtimeErrors.push(msg.params.args.map((a) => a.value || a.description).join(' '));
  }
};

function send(method, params = {}) {
  const id = nextId++;
  return new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject });
    ws.send(JSON.stringify({ id, method, params }));
  });
}

async function evaluate(expression) {
  const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.text);
  return r.result.value;
}

async function viewport(width, height) {
  await send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: false });
  await sleep(150);
}

async function shot(filename) {
  await sleep(350);
  const r = await send('Page.captureScreenshot', { format: 'png', fromSurface: true });
  fs.writeFileSync(path.join(outDir, filename), Buffer.from(r.data, 'base64'));
  console.log('截图:', filename);
}

await send('Page.enable');
await send('Runtime.enable');
await evaluate(`location.href = ${JSON.stringify(baseUrl)}`);

let ready = false;
for (let i = 0; i < 80; i++) {
  await sleep(250);
  try { ready = await evaluate('window.__PREVIEW_READY === true'); } catch {}
  if (ready) break;
}
if (!ready) throw new Error('3D 预览未在限定时间内加载完成');

await viewport(1500, 1000);
await evaluate(`document.body.classList.remove('capture-mode'); document.querySelector('[data-view="hero"]').click();`);
await shot('00_html_interface.png');

// 交互验证：倍率滑块、分件显隐、单色/彩色切换
const checks = await evaluate(`(() => {
  const slider = document.getElementById('relief-scale');
  slider.value = '1.25';
  slider.dispatchEvent(new Event('input', { bubbles: true }));
  const thickText = document.getElementById('thick-value').textContent;
  const hideBtn = document.querySelector('.filament-row button');
  hideBtn.click();
  const hiddenWorks = !window.__previewDebug().partVisible[0];
  hideBtn.click();
  const restored = window.__previewDebug().partVisible[0];
  document.getElementById('mode-mono').click();
  const monoOk = window.__previewDebug().mode === 'mono' && window.__previewDebug().singleVisible;
  document.getElementById('mode-color').click();
  document.querySelector('[data-theme="silver"]').click();
  document.querySelector('[data-theme="gunmetal"]').click();
  slider.value = '1';
  slider.dispatchEvent(new Event('input', { bubbles: true }));
  return { thickText, hiddenWorks, restored, monoOk, afterReset: window.__previewDebug(), partCountMeta: window.__partCountMeta };
})()`);
const meta = await (await fetch(`${baseUrl}model_meta.json`)).json();
const expectedThick = `${(3.9 + meta.basePeakRise * 1.25).toFixed(2)} mm`;
console.log('交互检查:', JSON.stringify(checks), '期望总厚:', expectedThick);
if (checks.thickText !== expectedThick || !checks.hiddenWorks || !checks.restored || !checks.monoOk || checks.afterReset.partCount !== meta.parts.length) {
  throw new Error('HTML 交互检查未通过');
}

// 清版展示截图（隐藏右侧面板）
await viewport(1400, 1100);
await evaluate(`document.body.classList.add('capture-mode'); document.getElementById('toggle-cutaway').checked = false; document.getElementById('toggle-cutaway').dispatchEvent(new Event('change')); document.querySelector('[data-view="hero"]').click();`);
await shot('01_front_perspective.png');

await evaluate(`document.querySelector('[data-view="front"]').click();`);
await shot('02_front_ortho.png');

await evaluate(`document.querySelector('[data-view="side"]').click();`);
await shot('03_side_relief.png');

await evaluate(`document.querySelector('[data-view="back"]').click();`);
await shot('04_back_magnet.png');

await evaluate(`document.getElementById('toggle-cutaway').checked = true; document.getElementById('toggle-cutaway').dispatchEvent(new Event('change'));`);
await shot('05_cutaway.png');

await evaluate(`document.getElementById('toggle-cutaway').checked = false; document.getElementById('toggle-cutaway').dispatchEvent(new Event('change')); document.getElementById('mode-mono').click(); document.querySelector('[data-view="hero"]').click();`);
await shot('06_mono_print.png');

if (runtimeErrors.length) throw new Error(`浏览器运行报错: ${runtimeErrors.join('; ')}`);
console.log('HTML 预览验证完成，0 运行错误。');

try { ws.send(JSON.stringify({ id: nextId++, method: 'Browser.close', params: {} })); } catch {}
ws.close();
