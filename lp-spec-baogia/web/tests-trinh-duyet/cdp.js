'use strict';
// Trình điều khiển trình duyệt không đầu qua giao thức DevTools (chỉ nối 127.0.0.1), dùng để kiểm giao diện thật.
const { spawn, execFileSync } = require('node:child_process');
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';

function sleep(ms) { return new Promise((r) => setTimeout(r, ms)); }

function getJson(port, p) {
  return new Promise((resolve, reject) => {
    http.get({ host: '127.0.0.1', port, path: p }, (res) => {
      let body = '';
      res.on('data', (c) => { body += c; });
      res.on('end', () => { try { resolve(JSON.parse(body)); } catch (e) { reject(e); } });
    }).on('error', reject);
  });
}

async function launch(opts) {
  const port = opts.port || 9333;
  const profile = opts.profile;
  fs.rmSync(profile, { recursive: true, force: true });
  const child = spawn(EDGE, [
    '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
    '--remote-debugging-port=' + port, '--user-data-dir=' + profile,
    '--window-size=' + (opts.width || 1440) + ',' + (opts.height || 2400)
  ].concat(opts.lang ? ['--lang=' + opts.lang] : []).concat(['about:blank']), { stdio: 'ignore' });
  let targets = null;
  // chờ tối đa 60 giây: chay.js mở nhiều Edge cùng lúc, máy bận thì 15 giây cũ không đủ
  for (let i = 0; i < 240; i++) {
    try { targets = await getJson(port, '/json/list'); if (targets.some((t) => t.type === 'page')) break; } catch (e) { /* chưa lên */ }
    await sleep(250);
  }
  if (!targets) { throw new Error('Không nối được trình duyệt'); }
  const target = targets.find((t) => t.type === 'page');
  const ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.addEventListener('open', res); ws.addEventListener('error', rej); });
  let id = 0;
  const pending = new Map();
  const errors = [];
  const listeners = [];
  ws.addEventListener('message', (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id);
      pending.delete(msg.id);
      if (msg.error) { reject(new Error(msg.error.message)); } else { resolve(msg.result); }
      return;
    }
    if (msg.method === 'Runtime.exceptionThrown') {
      const d = msg.params.exceptionDetails;
      errors.push('exception: ' + (d.exception && d.exception.description || d.text));
    } else if (msg.method === 'Runtime.consoleAPICalled' && (msg.params.type === 'error' || msg.params.type === 'assert')) {
      errors.push('console.' + msg.params.type + ': ' + msg.params.args.map((a) => a.value || a.description).join(' '));
    } else if (msg.method === 'Log.entryAdded' && msg.params.entry.level === 'error') {
      errors.push('log: ' + msg.params.entry.text + ' ' + (msg.params.entry.url || ''));
    }
    listeners.forEach((fn) => fn(msg));
  });
  function send(method, params) {
    return new Promise((resolve, reject) => {
      const n = ++id;
      pending.set(n, { resolve, reject });
      ws.send(JSON.stringify({ id: n, method, params: params || {} }));
    });
  }
  await send('Page.enable');
  await send('Runtime.enable');
  await send('Log.enable');
  await send('Emulation.setDeviceMetricsOverride', { width: opts.width || 1440, height: opts.height || 900, deviceScaleFactor: 1, mobile: false });

  const api = {
    errors,
    send,
    async goto(url, waitMs) {
      await send('Page.navigate', { url });
      await sleep(waitMs || 1500);
    },
    async eval(expression) {
      const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
      if (r.exceptionDetails) {
        throw new Error('eval lỗi: ' + (r.exceptionDetails.exception && r.exceptionDetails.exception.description || r.exceptionDetails.text) + '\n' + expression.slice(0, 200));
      }
      return r.result.value;
    },
    async shot(file, fullPage) {
      let params = { format: 'png' };
      if (fullPage) {
        const m = await send('Page.getLayoutMetrics');
        const w = Math.ceil(m.cssContentSize.width);
        const h = Math.ceil(m.cssContentSize.height);
        params = { format: 'png', captureBeyondViewport: true, clip: { x: 0, y: 0, width: w, height: h, scale: 1 } };
      }
      const r = await send('Page.captureScreenshot', params);
      fs.writeFileSync(file, Buffer.from(r.data, 'base64'));
      return fs.statSync(file).size;
    },
    sleep,
    async close() {
      try { ws.close(); } catch (e) { /* bỏ qua */ }
      // tắt mọi tiến trình Edge dùng đúng thư mục profile này (trình khởi chạy có thể đã thoát, tiến trình thật mang PID khác)
      const needle = profile.replace(/\\/g, '\\\\');
      try {
        const out = execFileSync('powershell', ['-NoProfile', '-Command',
          "Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | Where-Object { $_.CommandLine -like '*" + profile.replace(/'/g, "''") + "*' } | ForEach-Object { $_.ProcessId }"], { encoding: 'utf8' });
        out.split(/\s+/).filter(Boolean).forEach((pid) => { try { process.kill(Number(pid)); } catch (e) { /* đã tắt */ } });
      } catch (e) { /* không tìm được */ }
      void needle;
      for (let i = 0; i < 10; i++) {
        await sleep(500);
        try { fs.rmSync(profile, { recursive: true, force: true }); break; } catch (e) { /* còn bị giữ, thử lại */ }
      }
    }
  };
  return api;
}

module.exports = { launch, sleep, path };
