'use strict';
// Đối chiếu chéo phần lộ trình: lõi JS (computeRoadmap) so với core/lp_baogia/roadmap_logic.py (compute_roadmap)
// trên nhiều kịch bản sinh có hạt giống: ngày bắt đầu rơi mọi thứ trong tuần, ngày nghỉ trùng cuối tuần, chuỗi và nhánh,
// bước trống, nhập tay đè số tính, đầu vào sai (kể cả vòng đứng-trước). So từng trường của kết quả, kể cả danh sách lỗi.
//
// Chạy một lệnh (từ thư mục skill):   node web/tests-trinh-duyet/chong_python_lo_trinh.js [hạt giống] [số kịch bản]
// Mặc định: hạt giống 20261222, 600 kịch bản. Tái hiện đúng một lần chạy: truyền lại cùng hạt giống và số kịch bản.
// Biến môi trường (như chong_python.js): CORE_PATH = lõi JS cần thử, SKILL_DIR = thư mục skill chứa core/lp_baogia/roadmap_logic.py.
const { execFileSync } = require('node:child_process');
const path = require('node:path');
const Core = require(process.env.CORE_PATH || ((process.env.SKILL_DIR || path.resolve(__dirname, '../..')) + '/web/core/bao-gia-core.js'));

const SEED = Number(process.argv[2] || 20261222);
const COUNT = Number(process.argv[3] || 600);
if (!Number.isInteger(SEED) || !Number.isInteger(COUNT) || COUNT < 1) {
  console.error('Cách dùng: node chong_python_lo_trinh.js [hạt giống nguyên] [số kịch bản ≥ 1]');
  process.exit(2);
}

// bộ sinh số giả ngẫu nhiên có hạt giống (mulberry32), cùng bộ với chong_python.js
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

// ngày lịch thuần qua Date.UTC (không phụ thuộc múi giờ) chỉ để SINH kịch bản; kết quả do hai lõi tự tính
const dayOf = (iso) => { const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso); return Date.UTC(+m[1], +m[2] - 1, +m[3]) / 86400000; };
const isoOf = (n) => new Date(n * 86400000).toISOString().slice(0, 10);

const DISCIPLINES = ['arch', 'struct', 'mep'];
const SPECIAL_STARTS = ['2028-02-24', '2028-02-25', '2028-02-26', '2028-02-27', '2028-02-28', '2028-02-29', '2028-03-01', '2026-12-31', '2027-01-01',
  '2027-01-02', '2027-01-03', '2027-02-04', '2027-02-05', '2027-02-06', '2027-02-07', '2027-12-30', '2029-12-31', '2026-06-06', '2026-06-07'];

function genStart() {
  if (chance(0.3)) { return pick(SPECIAL_STARTS); }
  return isoOf(dayOf('2026-06-01') + between(0, 1300)); // mọi thứ trong tuần, kể cả thứ bảy, chủ nhật
}

function genHolidays(start) {
  const base = dayOf(start);
  const list = [];
  for (let i = between(0, 10); i > 0; i--) { list.push(isoOf(base + between(-3, 150))); }
  if (chance(0.3)) { // khối nghỉ liền kiểu Tết, 3–9 ngày lịch, có thể gối cuối tuần
    const from = base + between(0, 60);
    for (let i = between(3, 9); i > 0; i--) { list.push(isoOf(from + i)); }
  }
  if (chance(0.25)) { list.push(start); } // trùng ngày bắt đầu
  if (chance(0.25) && list.length) { list.push(list[0]); } // trùng nhau
  return list;
}

function genLabor() {
  const labor = {};
  DISCIPLINES.concat(['vert']).forEach((d) => {
    labor[d] = { productivity: d === 'vert' ? pick([null, 50]) : pick([50, 80, 100, 120, 12.5, 0.7, 0.3, 33.3, 7.7]), people: between(1, 8) };
  });
  return labor;
}

function genStep(predecessor) {
  const roll = R();
  const step = { predecessor: predecessor };
  if (roll < 0.3) { step.manualDays = between(1, 40); return step; }
  if (roll < 0.9) {
    const package_ = roll >= 0.65 && roll < 0.8;
    step.quantity = package_ ? pick([1, 2, 12, 14, 24, 0.5]) : pick([21, 9, 150, 600, 2500, 6000, 8250.5, 13400, 40810, 75138, 90, 0, 6000.00000012, 6000.00000018, 18, 2.1]);
    step.quantityKind = package_ ? 'package' : 'area';
    step.disciplines = package_ ? ['vert'] : DISCIPLINES.filter(() => chance(0.45)).concat(chance(0.2) ? ['ghost'] : []);
    if (!package_ && step.disciplines.length === 0 && chance(0.85)) { step.disciplines = [pick(DISCIPLINES)]; }
    if (chance(0.25)) { step.manualDays = between(1, 40); } // nhập tay đè số tính
  }
  return step; // roll ≥ 0.9: bước trống
}

function genClean() {
  const start = genStart();
  const n = between(1, 14);
  const order = [];
  for (let i = 0; i < n; i++) { order.push(i); }
  for (let i = n - 1; i > 0; i--) { const j = between(0, i); [order[i], order[j]] = [order[j], order[i]]; }
  const preds = new Array(n).fill(null);
  order.forEach((k, pos) => { if (pos && chance(0.65)) { preds[k] = order[between(0, pos - 1)] + 1; } });
  return {
    startDate: start, holidays: genHolidays(start), labor: genLabor(), verticalDaysPerPackage: pick([0.5, 1, 2.5, 3, 1.5]),
    steps: preds.map((p) => genStep(p))
  };
}

// các cách làm hỏng đầu vào; mỗi cách sửa MỘT chỗ của kịch bản đang sạch
const laborOf = (s, d) => (s.labor[d] = s.labor[d] || {}); // bộ môn có thể đã bị xoá bởi một lỗi khác
const BAD_NUMBERS = [0, -2, 2.5, 'abc', '7', ' 12 ', 40000, true, [], {}, null, '', '3.0', '1e3', 36500, 36501];
const FAULTS = [
  (s) => { s.startDate = pick(['2027-02-30', 'abc', '27/02/2027', '2027-2-3', 20270301, '1899-12-31', '2027-02-29', '2028-02-29', ' 2027-03-01 ', '', null, '9999-12-20']); },
  (s) => { s.holidays.push(pick(['2027-02-30', 'x', 123, null, '', ' ', '2028-02-29'])); },
  (s) => { laborOf(s, pick(DISCIPLINES)).productivity = pick([0, -3, 'abc', null, '100', ' 80 ', 1e30, 1e-300]); },
  (s) => { laborOf(s, pick(DISCIPLINES)).people = pick([0, 2.5, -1, 'x', '3', null, 1e6, '2.0']); },
  (s) => { delete s.labor[pick(DISCIPLINES)]; },
  (s) => { s.verticalDaysPerPackage = pick([-1, 'abc', null, 0, '2.5', 1e9]); },
  (s) => { s.steps[between(0, s.steps.length - 1)].manualDays = pick(BAD_NUMBERS); },
  (s) => { s.steps[between(0, s.steps.length - 1)].quantity = pick([-5, 'abc', '600', ' ', null, 1e30, 0, 1e12, 1e300]); },
  (s) => { s.steps[between(0, s.steps.length - 1)].quantityKind = pick(['bogus', null, 'AREA', 'package']); },
  (s) => { s.steps[between(0, s.steps.length - 1)].disciplines = pick([[], ['zz'], ['arch', 'zz'], ['vert']]); },
  (s) => { const k = between(0, s.steps.length - 1); s.steps[k].predecessor = pick([0, k + 1, s.steps.length + 3, 1.5, 'x', '2', null, -1, true]); },
  (s) => { // vòng đứng-trước: hai bước trỏ vào nhau hoặc một vòng ba
    const n = s.steps.length;
    const a = between(0, n - 1);
    const b = (a + between(1, Math.max(1, n - 1))) % n;
    s.steps[a].predecessor = b + 1;
    s.steps[b].predecessor = a + 1;
    if (n >= 3 && chance(0.5)) { const c = (b + 1) % n; if (c !== a && c !== b) { s.steps[c].predecessor = a + 1; s.steps[b].predecessor = c + 1; } }
  },
  (s) => { s.startDate = '9999-12-2' + between(0, 9); s.steps[0].manualDays = between(3, 40); }
];

function genScenario() {
  const s = genClean();
  if (chance(0.5)) { for (let i = between(1, 3); i > 0; i--) { pick(FAULTS)(s); } }
  return JSON.parse(JSON.stringify(s)); // đúng những gì cả hai bên nhận được: cùng một chuỗi JSON
}

const cases = [];
for (let i = 0; i < COUNT; i++) { cases.push(genScenario()); }

const py = execFileSync('py', ['-3.13', path.join(__dirname, 'chong_python_lo_trinh.py')], {
  input: JSON.stringify(cases), encoding: 'utf8', maxBuffer: 1 << 28, env: Object.assign({}, process.env, { PYTHONIOENCODING: 'utf-8', PYTHONDONTWRITEBYTECODE: '1' })
});
const ref = JSON.parse(py);

/** Trường đầu tiên khác nhau giữa hai giá trị JSON, hoặc null. */
function firstDiff(a, b, where) {
  if (a === b) { return null; }
  if (a === null || b === null || typeof a !== 'object' || typeof b !== 'object') { return `${where}: js=${JSON.stringify(a)} py=${JSON.stringify(b)}`; }
  if (Array.isArray(a) !== Array.isArray(b)) { return `${where}: kiểu khác nhau`; }
  const keys = Array.from(new Set(Object.keys(a).concat(Object.keys(b))));
  for (const k of keys) {
    const d = firstDiff(a[k], b[k], `${where}.${k}`);
    if (d) { return d; }
  }
  return null;
}

let bad = 0;
const cover = {
  withErrors: 0, errorFree: 0, startOnWeekend: 0, startBlankOrBad: 0, holidayOnWeekend: 0, holidayOnStart: 0, hasBranch: 0, hasChain: 0, blankStep: 0,
  manualOverComputed: 0, computedUsed: 0, cycle: 0, leapDayInSpan: 0, noFinish: 0, finishSet: 0, datesAfterBlockedStep: 0
};
const byCode = {};
cases.forEach((c, i) => {
  const js = JSON.parse(JSON.stringify(Core.computeRoadmap(c)));
  const diff = firstDiff(js, ref[i], 'kết quả');
  if (diff) { bad += 1; if (bad <= 5) { console.log(`LỆCH ca ${i}: ${diff}`); if (bad === 1) { console.log('  kịch bản: ' + JSON.stringify(c).slice(0, 1500)); } } }
  if (js.errors.length) { cover.withErrors += 1; } else { cover.errorFree += 1; }
  js.errors.forEach((e) => { byCode[e.code] = (byCode[e.code] || 0) + 1; });
  const startDay = typeof c.startDate === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(c.startDate.trim()) ? c.startDate.trim() : null;
  if (startDay && js.errors.every((e) => e.code !== 'START_DATE_INVALID') && [0, 6].includes(new Date(dayOf(startDay) * 86400000).getUTCDay())) { cover.startOnWeekend += 1; }
  if (!js.steps.some((s) => s.start)) { cover.startBlankOrBad += 1; }
  if (c.holidays.some((h) => typeof h === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(h) && [0, 6].includes(new Date(dayOf(h) * 86400000).getUTCDay()))) { cover.holidayOnWeekend += 1; }
  if (c.holidays.includes(c.startDate)) { cover.holidayOnStart += 1; }
  const preds = c.steps.map((s) => s.predecessor).filter((p) => typeof p === 'number');
  if (new Set(preds).size < preds.length) { cover.hasBranch += 1; }
  if (preds.length >= 2) { cover.hasChain += 1; }
  if (c.steps.some((s) => s.quantity === undefined && s.manualDays === undefined)) { cover.blankStep += 1; }
  if (js.steps.some((s) => s.daysSource === 'manual' && s.daysFromLabor !== null)) { cover.manualOverComputed += 1; }
  if (js.steps.some((s) => s.daysSource === 'computed')) { cover.computedUsed += 1; }
  if (js.errors.some((e) => e.code === 'PREDECESSOR_CYCLE')) { cover.cycle += 1; }
  if (js.steps.some((s) => s.start && s.end && s.start <= '2028-02-29' && s.end >= '2028-02-29')) { cover.leapDayInSpan += 1; }
  if (js.finishDate === null) { cover.noFinish += 1; } else { cover.finishSet += 1; }
  if (js.steps.some((s) => s.start === null && s.daysEffective !== null)) { cover.datesAfterBlockedStep += 1; }
});

console.log(`Đối chiếu ${cases.length} kịch bản lộ trình JS ↔ roadmap_logic.py: ${cases.length - bad} khớp, ${bad} lệch.`);
console.log(`Độ phủ: ${cover.errorFree} ca sạch, ${cover.withErrors} ca có lỗi đầu vào; ${cover.finishSet} ca có ngày hoàn thành, ${cover.noFinish} ca không có; ` +
  `ngày bắt đầu rơi T7/CN ${cover.startOnWeekend}; ngày nghỉ trùng cuối tuần ${cover.holidayOnWeekend}; ngày nghỉ trùng ngày bắt đầu ${cover.holidayOnStart}; ` +
  `ca có chuỗi ${cover.hasChain}, có nhánh ${cover.hasBranch}; ca có bước trống ${cover.blankStep}; nhập tay đè số tính ${cover.manualOverComputed}; ` +
  `dùng số tính từ nhân lực ${cover.computedUsed}; ca có vòng ${cover.cycle}; ca bước chắn qua 29/02/2028 ${cover.leapDayInSpan}; bước có số ngày mà không có ngày bắt đầu ${cover.datesAfterBlockedStep}.`);
console.log('Lỗi theo mã: ' + Object.keys(byCode).sort().map((k) => `${k}=${byCode[k]}`).join(', '));
console.log(`Tái hiện: node web/tests-trinh-duyet/chong_python_lo_trinh.js ${SEED} ${COUNT}`);
process.exit(bad ? 1 : 0);
