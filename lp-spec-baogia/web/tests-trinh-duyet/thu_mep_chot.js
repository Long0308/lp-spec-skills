'use strict';
const __SK = (process.env.SKILL_DIR || require('node:path').resolve(__dirname, '../..')).replace(/\\/g, '/');
const __OUT = process.env.OUT_DIR || require('node:path').join(require('node:os').tmpdir(), 'lpbg-web-thu');
require('node:fs').mkdirSync(__OUT, { recursive: true });
// Dự án có MEP_CHOT (ô kiểm tổng 4 hệ): trang phải hiện ô nhập, ghi chú lệch/khớp và cảnh báo của lõi.
const path = require('node:path');
const fs = require('node:fs');
const { launch, sleep } = require('./cdp.js');

const SKILL = __SK;
const Core = require(SKILL + '/web/core/bao-gia-core.js');
const project = require(SKILL + '/web/data/da1.js');
const OUT = __OUT;
const F = (n) => Core.formatVnd(n);
const results = [];
function check(name, actual, expected) {
  const ok = JSON.stringify(actual) === JSON.stringify(expected);
  results.push({ name, ok });
  console.log((ok ? 'PASS ' : 'FAIL ') + name + (ok ? '' : '\n   thực tế : ' + JSON.stringify(actual) + '\n   mong đợi: ' + JSON.stringify(expected)));
}

(async () => {
  const dst = path.join(OUT, 'web_chot');
  fs.rmSync(dst, { recursive: true, force: true });
  fs.cpSync(SKILL + '/web', dst, { recursive: true });
  const d = JSON.parse(JSON.stringify(project));
  d.ma = 'chot';
  d.ten = 'DỰ ÁN THỬ Ô KIỂM MEP_CHOT';
  d.don_gia.P.gia_tri = 5000;
  d.don_gia.MEP_CHOT = { ten: 'Tổng 4 hệ đã chốt (chỉ dùng cho ô kiểm)', gia_tri: 13000, dvt: 'đ/m² sàn', trang_thai: 'Anh đã nêu' };
  fs.writeFileSync(path.join(dst, 'data', 'chot.js'), '(function (g) {\n  var d = ' + JSON.stringify(d, null, 2) + ';\n  g.LP_DU_AN = g.LP_DU_AN || {};\n  g.LP_DU_AN[d.ma] = d;\n})(typeof globalThis !== "undefined" ? globalThis : this);\n', 'utf8');

  const b = await launch({ port: 9344, profile: path.join(OUT, 'profile_d'), width: 1440, height: 1000 });
  try {
    await b.goto('file:///' + dst.replace(/\\/g, '/') + '/index.html?du-an=chot', 2200);
    await b.eval(`window.__m = {
      price: (code) => Array.from(document.querySelectorAll('lp-bao-gia .lpbg-prow')).find(r => { const c = r.querySelector('.lpbg-pcode'); return c && c.textContent === code; }),
      set: (el, v) => { Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, v); el.dispatchEvent(new Event('input', { bubbles: true })); }
    }; 'ok'`);
    const q = Core.computeQuote(d, {}, 1);
    check('có ô nhập MEP_CHOT và SO_LAN_SUA trong nhóm "Điều kiện và ô kiểm"', await b.eval('[!!__m.price("MEP_CHOT"), !!__m.price("SO_LAN_SUA"), __m.price("MEP_CHOT").closest(".lpbg-pgroup").querySelector(".lpbg-pgroup-title").textContent]'), [true, true, 'Điều kiện và ô kiểm — không vào tiền']);
    check('tổng 4 hệ 14.000 lệch số đã chốt 13.000: ghi chú đỏ và cảnh báo của lõi', await b.eval('(() => { const n = document.querySelector("lp-bao-gia .lpbg-pmeta.lpbg-is-bad"); return [n ? n.textContent : null, document.querySelector("lp-bao-gia .lpbg-warn").textContent]; })()'),
      ['LỆCH số đã chốt 13.000: 1.000', q.warnings.join('')]);
    const before = await b.eval('document.querySelector("lp-bao-gia .lpbg-kpi-num").textContent');
    check('KPI khớp lõi (MEP_CHOT không vào tiền)', before, F(q.subtotal));
    await b.eval('__m.set(__m.price("MEP_CHOT").querySelector("input"), "14000")');
    await sleep(800);
    check('gõ MEP_CHOT = 14.000: ghi chú đổi sang khớp, hết cảnh báo, tổng không đổi', await b.eval('[Array.from(document.querySelectorAll("lp-bao-gia .lpbg-derived .lpbg-pmeta")).map(e => e.textContent).filter(t => /số đã chốt/.test(t))[0], document.querySelector("lp-bao-gia .lpbg-warn").textContent, document.querySelector("lp-bao-gia .lpbg-kpi-num").textContent]'),
      ['Khớp số đã chốt (14.000)', '', before]);
    await b.eval('__m.set(__m.price("SO_LAN_SUA").querySelector("input"), "9")');
    await sleep(500);
    check('đổi SO_LAN_SUA không đổi tiền', await b.eval('document.querySelector("lp-bao-gia .lpbg-kpi-num").textContent'), before);
    check('không lỗi console / exception', b.errors, []);
  } finally {
    await b.close();
    fs.rmSync(dst, { recursive: true, force: true });
  }
  const bad = results.filter((r) => !r.ok);
  console.log('\nTỔNG: ' + (results.length - bad.length) + '/' + results.length + ' PASS');
  process.exit(bad.length ? 1 : 0);
})().catch((e) => { console.error('LỖI KHI CHẠY:', e); process.exit(2); });
