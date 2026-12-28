'use strict';
const __SK = (process.env.SKILL_DIR || require('node:path').resolve(__dirname, '../..')).replace(/\\/g, '/');
const __OUT = process.env.OUT_DIR || require('node:path').join(require('node:os').tmpdir(), 'lpbg-web-thu');
require('node:fs').mkdirSync(__OUT, { recursive: true });
// Chạy NGUYÊN VĂN các ví dụ trong web/README.md: (a) Node require, (b) lõi bằng <script>, (c) thẻ <lp-bao-gia> HTML thuần.
const fs = require('node:fs');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
const { launch, sleep } = require('./cdp.js');

const SKILL = __SK;
const OUT = __OUT;
const Core = require(SKILL + '/web/core/bao-gia-core.js');
const project = require(SKILL + '/web/data/da1.js');
const readme = fs.readFileSync(SKILL + '/web/README.md', 'utf8');

const results = [];
function check(name, ok, detail) {
  results.push({ name, ok });
  console.log((ok ? 'PASS ' : 'FAIL ') + name + (ok ? '' : ' :: ' + detail));
}

function block(heading, lang) {
  const i = readme.indexOf(heading);
  if (i < 0) { throw new Error('Không thấy mục ' + heading); }
  const re = new RegExp('```' + lang + '\\n([\\s\\S]*?)```');
  const m = re.exec(readme.slice(i));
  if (!m) { throw new Error('Không thấy khối ' + lang + ' dưới ' + heading); }
  return m[1];
}

(async () => {
  const dst = path.join(OUT, 'web_readme');
  fs.rmSync(dst, { recursive: true, force: true });
  fs.mkdirSync(dst, { recursive: true });
  // dựng cấu trúc như skill: <dst>/web/...
  fs.cpSync(SKILL + '/web', path.join(dst, 'web'), { recursive: true });

  // (a) Node: chạy từ thư mục cha của web/ đúng như README ("./web/core/...")
  const codeA = block('### (a)', 'js');
  fs.writeFileSync(path.join(dst, 'vi_du_a.js'), codeA, 'utf8');
  const outA = execFileSync(process.execPath, ['vi_du_a.js'], { cwd: dst, encoding: 'utf8' });
  const q = Core.computeQuote(project, { KT: 3000, P: 5000, VAT: 0.08 }, 2);
  const lich = Core.padSchedule(project.lich_thanh_toan, 6);
  const tt = Core.computePayment(q.total, lich, 2, 1, { otherDeduct: 0 });
  console.log('--- đầu ra ví dụ (a) ---\n' + outA.trim());
  check('(a) in tổng trước thuế PA2 đúng lõi', outA.includes('PA2 trước thuế: ' + Core.formatVnd(q.subtotal)), outA);
  check('(a) in tổng sau thuế PA2 đúng lõi', outA.includes('PA2 sau thuế  : ' + Core.formatVnd(q.total)), outA);
  check('(a) in dòng (10) kỳ 2 đúng lõi', outA.includes(Core.formatVnd(tt.values[10])), outA);
  check('(a) in hai câu kiểm', outA.includes('Đủ 100 %') && outA.includes('Đạt điều kiện thanh toán'), outA);

  // (b) và (c): mở trong trình duyệt
  fs.writeFileSync(path.join(dst, 'web', 'vi-du-nhung-loi.html'), block('### (b)', 'html').replace('<!-- vi-du-nhung-loi.html, đặt cạnh index.html -->', ''), 'utf8');
  fs.writeFileSync(path.join(dst, 'web', 'vi-du-html-thuan.html'), '<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"><title>vi du c</title></head><body>\n' + block('### (c)', 'html') + '\n</body></html>', 'utf8');

  const b = await launch({ port: 9343, profile: path.join(OUT, 'profile_c'), width: 1440, height: 1000 });
  try {
    await b.goto('file:///' + dst.replace(/\\/g, '/') + '/web/vi-du-nhung-loi.html', 1200);
    const text = await b.eval('document.getElementById("kq").textContent');
    const q3 = Core.computeQuote(project, { VAT: 0.08 }, 3);
    console.log('--- đầu ra ví dụ (b) ---\n' + text);
    check('(b) lõi nhúng bằng <script>: tổng trước thuế PA3', text.includes('PA3 trước thuế: ' + Core.formatVnd(q3.subtotal)), text);
    check('(b) tổng sau thuế và bình quân', text.includes(Core.formatVnd(q3.total)) && text.includes(Core.formatVnd(q3.perM2)), text);

    await b.goto('file:///' + dst.replace(/\\/g, '/') + '/web/vi-du-html-thuan.html', 1800);
    const c = await b.eval(`(async () => {
      const el = document.querySelector('lp-bao-gia');
      const got = [];
      el.addEventListener('lpbg-change', (e) => got.push(e.detail.reason));
      el.setOption(2); el.setPrices({ KT: 3000 });
      await new Promise(r => setTimeout(r, 300));
      return { app: !!el.querySelector('.lpbg-app'), got, opt: el.getState().option, kpi: el.querySelector('.lpbg-kpi-num').textContent };
    })()`);
    check('(c) thẻ <lp-bao-gia> dựng xong và nhận lệnh từ ngoài', c.app && c.opt === 2 && c.got.join() === 'option,prices', JSON.stringify(c));
    check('(c) KPI sau setOption/setPrices đúng lõi', c.kpi === Core.formatVnd(Core.computeQuote(project, { KT: 3000 }, 2).subtotal), c.kpi);
    check('không lỗi console ở hai trang ví dụ', b.errors.length === 0, JSON.stringify(b.errors));
  } finally {
    await b.close();
    fs.rmSync(dst, { recursive: true, force: true });
  }
  const bad = results.filter((r) => !r.ok);
  console.log('\nTỔNG: ' + (results.length - bad.length) + '/' + results.length + ' PASS');
  process.exit(bad.length ? 1 : 0);
})().catch((e) => { console.error('LỖI KHI CHẠY:', e); process.exit(2); });
