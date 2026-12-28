'use strict';
// Đối chiếu chéo bốn hàm lõi thêm cho trang web (T39b): lõi JS ↔ core/lp_baogia/roadmap_logic.py, trên nhiều ca sinh có hạt giống
// (kể cả đầu vào rác): checkRepeatFactor, formatDate, calendarDaysBetween, roadmapQuantity.
// Chạy:   node web/tests-trinh-duyet/chong_python_ham_web.js [hạt giống] [số ca mỗi hàm]    (mặc định 20261223, 400)
// Biến môi trường: SKILL_DIR = thư mục skill chứa web/ và core/lp_baogia/roadmap_logic.py (cần py -3.13).
const { execFileSync } = require('node:child_process');
const path = require('node:path');
const SK = (process.env.SKILL_DIR || path.resolve(__dirname, '../..')).replace(/\\/g, '/');
const Core = require(SK + '/web/core/bao-gia-core.js');

const SEED = Number(process.argv[2] || 20261223);
const COUNT = Number(process.argv[3] || 400);
function rng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6D2B79F5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const R = rng(SEED);
const pick = (arr) => arr[Math.floor(R() * arr.length)];
const between = (lo, hi) => lo + Math.floor(R() * (hi - lo + 1));
const chance = (p) => R() < p;
const pad = (n, w) => String(n).padStart(w, '0');

function genScalar() {
  return pick([null, '', ' ', '  0.5 ', 0, 1, 0.5, 0.25, 1.5, 1.01, -0.01, -1, 'abc', '1,5', '0.3', ' 1 ', '1e3', '+0.7', '-0.2', true, false, [], {}, 7, 1e-9, 0.999999999, '00.5', '.5', '5.']);
}
function genDate() {
  const roll = R();
  if (roll < 0.55) { return pad(between(1900, 2100), 4) + '-' + pad(between(1, 12), 2) + '-' + pad(between(1, 31), 2); }
  if (roll < 0.75) { return pick(['2028-02-29', '2027-02-29', '2000-02-29', '1900-02-29', '1900-01-01', '1899-12-31', '9999-12-31', '2027-04-31', '2027-13-01', '2027-00-10', '0000-01-01']); }
  return pick([null, '', ' 2027-01-04 ', '04/01/2027', '2027-1-4', '2027-01-04T00:00', 20270104, true, [], {}, '2027-01-04\n']);
}
function genFloors() {
  const khoi = ['A', 'B', 'C'];
  const floors = [];
  for (let i = between(0, 8); i > 0; i--) {
    floors.push({ khoi: pick(khoi), dt_san: chance(0.4) ? between(0, 5000) : Math.round(R() * 1e5) / 100 + (chance(0.2) ? 0.1 : 0) });
  }
  return floors;
}
function genSource(floors) {
  const roll = R();
  if (roll < 0.15) { return null; }
  if (roll < 0.4) { return { loai: 'tong_dt' }; }
  if (roll < 0.7) { return { loai: 'dt_khoi', khoi: pick(['A', 'B', 'C', 'D', 'constructor']) }; }
  if (roll < 0.9) { return { loai: 'don_gia', ma: pick(['SL_TD', 'KT', 'KHONG_CO', 'toString']) }; }
  return pick([{ loai: 'la' }, {}, { loai: 'don_gia' }, { loai: 'dt_khoi' }]);
}

const cases = [];
for (let i = 0; i < COUNT; i++) { cases.push({ fn: 'check_repeat_factor', args: [genScalar()] }); }
for (let i = 0; i < COUNT; i++) { cases.push({ fn: 'format_date', args: [genDate()] }); }
for (let i = 0; i < COUNT; i++) { cases.push({ fn: 'calendar_days_between', args: [genDate(), genDate()] }); }
for (let i = 0; i < COUNT; i++) {
  const floors = genFloors();
  cases.push({ fn: 'roadmap_quantity', args: [genSource(floors), floors, { SL_TD: pick([0, 2, 4, 2.5]), KT: 2500 }] });
}
const wire = JSON.parse(JSON.stringify(cases)); // đúng những gì cả hai bên nhận được

const out = JSON.parse(execFileSync('py', ['-3.13', path.join(__dirname, 'chong_python_ham_web.py')], {
  input: JSON.stringify(wire), encoding: 'utf8', maxBuffer: 1 << 28, env: Object.assign({}, process.env, { SKILL_DIR: SK, PYTHONIOENCODING: 'utf-8', PYTHONDONTWRITEBYTECODE: '1' })
}));

function jsResult(c) {
  const a = c.args;
  if (c.fn === 'check_repeat_factor') { return Core.checkRepeatFactor(a[0]); }
  if (c.fn === 'format_date') { return Core.formatDate(a[0]); }
  if (c.fn === 'calendar_days_between') { return Core.calendarDaysBetween(a[0], a[1]); }
  try { return { value: Core.roadmapQuantity({ tang: a[1] }, a[2], a[0]) }; } catch (e) { return { error: true }; }
}

let bad = 0;
const seen = { ok: 0, bad: 0, blank: 0, dates: 0, empty: 0, quantities: 0, errors: 0 };
wire.forEach((c, i) => {
  const js = JSON.parse(JSON.stringify(jsResult(c)));
  const same = JSON.stringify(js) === JSON.stringify(out[i]);
  if (!same) { bad += 1; if (bad <= 5) { console.log('LỆCH ca ' + i + ' ' + c.fn + ' ' + JSON.stringify(c.args) + ': js=' + JSON.stringify(js) + ' py=' + JSON.stringify(out[i])); } }
  if (c.fn === 'check_repeat_factor') { seen[js.state === 'ok' ? 'ok' : (js.state === 'bad' ? 'bad' : 'blank')] += 1; }
  if (c.fn === 'format_date') { seen[js === '' ? 'empty' : 'dates'] += 1; }
  if (c.fn === 'roadmap_quantity') { seen[js.error ? 'errors' : 'quantities'] += 1; }
});
console.log('Đối chiếu ' + wire.length + ' ca bốn hàm lõi thêm cho web JS ↔ roadmap_logic.py: ' + (wire.length - bad) + ' khớp, ' + bad + ' lệch.');
console.log('Độ phủ: hệ số lặp ' + seen.ok + ' hợp lệ, ' + seen.blank + ' trống, ' + seen.bad + ' sai; ngày ' + seen.dates + ' đọc được, ' + seen.empty + ' trống/sai; khối lượng ' + seen.quantities + ' tính được, ' + seen.errors + ' báo lỗi.');
console.log('Tái hiện: node web/tests-trinh-duyet/chong_python_ham_web.js ' + SEED + ' ' + COUNT);
process.exit(bad ? 1 : 0);
