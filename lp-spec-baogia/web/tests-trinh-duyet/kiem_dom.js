'use strict';
const __SK = (process.env.SKILL_DIR || require('node:path').resolve(__dirname, '../..')).replace(/\\/g, '/');
const __OUT = process.env.OUT_DIR || require('node:path').join(require('node:os').tmpdir(), 'lpbg-web-thu');
require('node:fs').mkdirSync(__OUT, { recursive: true });
// Kiểm tương tác KHÔNG cần trình duyệt: nạp lõi + kho + dữ liệu trong Node, chạy chuỗi thao tác
// (đổi giá, đổi phương án, đổi kỳ, kéo %, sửa lịch) qua ĐÚNG các hàm kho mà app.js gọi, rồi đối chiếu lõi.
// Thêm hai kiểm tĩnh trên app.js: (1) mọi hàm store.* / Core.* / Store.* mà app.js gọi đều tồn tại;
// (2) không có số tiền gõ cứng trong app.js, app.css, index.html.
const fs = require('node:fs');
const SKILL = __SK + '/web';
const Core = require(SKILL + '/core/bao-gia-core.js');
const Store = require(SKILL + '/core/bao-gia-store.js');
const project = require(SKILL + '/data/da1.js');

let fail = 0;
function check(name, ok, detail) {
  if (!ok) { fail += 1; }
  console.log((ok ? 'PASS ' : 'FAIL ') + name + (ok ? '' : ' :: ' + detail));
}
const near = (a, b) => Math.abs(a - b) < 1;

// ---- (1) kiểm tĩnh: app.js chỉ gọi hàm có thật
const appSrc = fs.readFileSync(SKILL + '/app/app.js', 'utf8');
const store = Store.createStore(project);
const used = (re) => Array.from(new Set(Array.from(appSrc.matchAll(re)).map((m) => m[1])));
const storeCalls = used(/\bstore\.(\w+)\(/g);
const coreCalls = used(/\bCore\.(\w+)/g);
const StoreCalls = used(/\bStore\.(\w+)/g);
check('app.js gọi ' + storeCalls.length + ' hàm store.*, tất cả có trong kho: ' + storeCalls.join(', '),
  storeCalls.every((n) => typeof store[n] === 'function'), storeCalls.filter((n) => typeof store[n] !== 'function').join(','));
check('app.js dùng ' + coreCalls.length + ' thành viên Core.*, tất cả có trong lõi',
  coreCalls.every((n) => n in Core), coreCalls.filter((n) => !(n in Core)).join(','));
check('app.js dùng Store.* có thật: ' + StoreCalls.join(', '), StoreCalls.every((n) => n in Store), '');

// ---- (2) cấm số gõ cứng
['app/app.js', 'app/app.css', 'index.html'].forEach((f) => {
  const src = fs.readFileSync(SKILL + '/' + f, 'utf8');
  const money = src.match(/\d{1,3}(\.\d{3}){1,}/g) || [];
  const big = (src.match(/(?<![\w.#-])\d{5,}(?![\w-])/g) || []);
  check(f + ': không có số tiền dạng 1.234.567 hay số nguyên ≥ 5 chữ số gõ cứng', money.length === 0 && big.length === 0, JSON.stringify({ money, big }));
});
check('app.js không tự nhân đơn giá (không có phép nhân qty*price, area*price)', !/qty\s*\*\s*price|area\s*\*\s*\w*price|\.price\s*\*/.test(appSrc), '');

// ---- (3) chuỗi thao tác qua kho
const log = [];
store.subscribe((r) => log.push(r.type));
const quote = (o, pr) => Core.computeQuote(project, pr, o);

store.setPrice('KT', '3000');
store.setPrice('P', '5000');
store.setPrice('P_HAM', '5000'); // mốc 22/12: một đơn giá cho mọi khối (bản sao thử đặt đơn giá hầm = đơn giá chung)
check('đổi KT, P: PA1 khớp mốc 1.808.174.000', near(store.getResult().quote.subtotal, 1808174000), store.getResult().quote.subtotal);
store.setOption(2);
check('đổi sang PA2: khớp mốc 1.146.439.000', near(store.getResult().quote.subtotal, 1146439000), store.getResult().quote.subtotal);
store.setOption(3);
check('đổi sang PA3: khớp mốc 1.390.053.000', near(store.getResult().quote.subtotal, 1390053000), store.getResult().quote.subtotal);
store.setPrice('VAT', '0.08');
check('VAT 8 %: sau thuế PA3 = trước thuế × 1,08', near(store.getResult().quote.total, 1390053000 * 1.08), store.getResult().quote.total);
check('cả ba phương án trong kết quả cùng đổi theo (so sánh)', near(store.getResult().quotes[0].subtotal, 1808174000) && near(store.getResult().quotes[1].subtotal, 1146439000), '');
store.resetPrices();
store.setPrice('VAT', 0);
check('Về mặc định: PA3 = 1.277.346.000', near(store.getResult().quote.subtotal, 1277346000), store.getResult().quote.subtotal);

store.setPeriod(1);
check('PA3 kỳ 1: (10) = 383.203.800', store.getResult().payment.values[10] === 383203800, store.getResult().payment.values[10]);
store.setOption(2); store.setPeriod(2); store.setProgress(1);
const p2 = store.getResult().payment;
check('PA2 kỳ 2 100 %: (3)(5)(8)(9)(10)', near(p2.values[3], 624679800) && near(p2.values[5], 312339900) && near(p2.values[8], 937019700) && near(p2.values[9], 312339900) && near(p2.values[10], 624679800), JSON.stringify(p2.values));
store.setOption(3); store.setProgress(0);
const p3 = store.getResult().payment;
check('PA3 kỳ 2 0 %: (3)=0, (10)=0, Kiểm 2 CHƯA ĐẠT', p3.values[3] === 0 && p3.values[10] === 0 && /^CHƯA ĐẠT/.test(p3.checks.milestone.text), JSON.stringify(p3.checks));
store.setOption(1); store.setPeriod(3); store.setProgress(1);
store.setScheduleField(2, 'ty_le', 0.05); store.setExtra('otherDeduction', 5000000);
const p1 = store.getResult().payment;
check('PA1 kỳ 3 100 %, khấu trừ 5 triệu, lịch 30/60/5: (10) = 79.773.350 và Kiểm 1 CHƯA ĐỦ', near(p1.values[10], 79773350) && p1.checks.sum.text === 'CHƯA ĐỦ 100 %', JSON.stringify(p1.values));
check('mỗi thao tác phát đúng loại sự kiện cho giao diện vẽ lại', ['price', 'option', 'prices-reset', 'period', 'progress', 'schedule', 'extra'].every((t) => log.includes(t)), log.join(','));

const t0 = Date.now();
for (let i = 0; i < 200; i++) { store.setPrice('KT', 2000 + i); store.getResult(); }
const ms = Date.now() - t0;
check('200 lần gõ giá + tính lại ba phương án và 31 tầng mất ' + ms + ' ms (ngưỡng 1000 ms)', ms < 1000, ms);

console.log('\nTỔNG: ' + (fail === 0 ? 'ĐẠT' : fail + ' lỗi'));
process.exit(fail ? 1 : 0);
