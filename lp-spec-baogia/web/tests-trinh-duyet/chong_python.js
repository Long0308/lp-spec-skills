'use strict';
// Đối chiếu chéo: lõi JS (computePayment) so với core/lp_baogia/payment_logic.py trên nhiều kịch bản ngẫu nhiên có hạt giống cố định.
const { execFileSync } = require('node:child_process');
const path = require('node:path');
const Core = require(process.env.CORE_PATH || ((process.env.SKILL_DIR || path.resolve(__dirname, '../..')) + '/web/core/bao-gia-core.js'));

// bộ sinh số giả ngẫu nhiên có hạt giống (mulberry32) để chạy lại ra đúng kịch bản cũ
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
const R = rng(20261222);
const pick = (arr) => arr[Math.floor(R() * arr.length)];
const money = (max) => Math.round(R() * max);

const cases = [];
for (let n = 0; n < 600; n++) {
  const count = 3 + Math.floor(R() * 4);          // 3..6 đợt có tỷ lệ
  const shares = [];
  let left = 1;
  for (let i = 0; i < count; i++) {
    const s = i === count - 1 ? left : Math.round(R() * left * 100) / 100;
    shares.push(Math.max(0, Math.round(s * 1000) / 1000));
    left -= shares[i];
  }
  if (R() < 0.4) { shares[Math.floor(R() * count)] = Math.round(R() * 30) / 100; }   // có ca lịch không đủ 100 %
  const schedule = [];
  for (let i = 0; i < 6; i++) {
    schedule.push({ dot: i + 1, loai: i === 0 ? pick(['Tạm ứng', 'Thanh toán']) : pick(['Tạm ứng', 'Thanh toán', 'Thanh toán']), nguong: pick([0, 0.3, 0.5, 1]), ty_le: i < count ? Math.max(0, Math.min(1, shares[i])) : 0 });
  }
  const last = schedule.reduce((m, d) => (d.ty_le > 0 && d.dot > m ? d.dot : m), 0);
  if (last === 0) { schedule[0].ty_le = 0.3; }
  const lastDot = schedule.reduce((m, d) => (d.ty_le > 0 && d.dot > m ? d.dot : m), 0);
  const voValue = R() < 0.5 ? 0 : money(6e8);
  const paidOverride = {};
  schedule.forEach((d) => { if (R() < 0.25) { paidOverride[d.dot] = money(9e8); } });
  cases.push({
    base: money(2e9) + 1e6,
    schedule, period: 1 + Math.floor(R() * lastDot), progress: pick([0, 0.25, 0.5, 0.999, 1, Math.round(R() * 1000) / 1000]),
    voValue, voDone: Math.round(voValue * pick([0, 0.4, 1])), voPaidBefore: R() < 0.3 ? money(2e8) : 0,
    retention: pick([0, 0.05]), advanceRepayment: R() < 0.3 ? money(1e8) : 0,
    otherDeduct: R() < 0.4 ? money(5e7) : 0,
    // mục E: 6 dòng số dương chưa VAT; 25 % ca dùng số nhỏ lẻ + thuế 10 % để chạm làm tròn nửa đồng với E âm
    e: (() => {
      const small = R() < 0.25;
      const amt = () => (R() < 0.55 ? 0 : (small ? 5 + 10 * Math.floor(R() * 40) : money(4e7)));
      return { materials: amt(), ppe: amt(), bonus: amt(), penalty: amt(), support: amt(), mgmt: amt(), small };
    })(),
    vatRate: 0,
    // tên cũ (như payment_logic.py): penalties → phạt, bonuses → thưởng, supports → hỗ trợ
    legacy: R() < 0.3 ? { penalties: money(2e7), bonuses: money(1e7), supports: money(1e7) } : { penalties: 0, bonuses: 0, supports: 0 },
    paidOverride
  });
  const lastCase = cases[cases.length - 1];
  lastCase.vatRate = lastCase.e.small ? 0.1 : pick([0, 0.08, 0.1, 0.2]);
}

const py = execFileSync('py', ['-3.13', path.join(__dirname, 'chong_python.py')], { input: JSON.stringify(cases), encoding: 'utf8', maxBuffer: 1 << 26 });
const ref = JSON.parse(py);
let bad = 0;
let overpaidCases = 0;
let unreached = 0;
let eCases = 0;
let eNegVat = 0;
let halfCases = 0;
cases.forEach((c, i) => {
  const paidActual = [];
  for (let k = 0; k < 6; k++) { paidActual.push(c.paidOverride[k + 1] === undefined ? null : c.paidOverride[k + 1]); }
  const js = Core.computePayment({
    quoteValue: c.base, schedule: c.schedule.map((d) => ({ dot: d.dot, noi_dung: '', loai: d.loai, nguong_thuc_hien: d.nguong, ty_le: d.ty_le })),
    period: c.period, progress: c.progress, voValue: c.voValue, voDone: c.voDone, voPaidBefore: c.voPaidBefore, retentionRate: c.retention,
    advanceRepayment: c.advanceRepayment, otherDeduct: c.otherDeduct, paidActual,
    sectionE: { materialsDeduction: c.e.materials, ppeDeduction: c.e.ppe, bonus: c.e.bonus, penalty: c.e.penalty, support: c.e.support, managementFee: c.e.mgmt },
    vatRate: c.vatRate, penalties: c.legacy.penalties, bonuses: c.legacy.bonuses, supports: c.legacy.supports
  });
  const r = ref[i];
  const diffs = [];
  for (let n = 1; n <= 10; n++) {
    if (Math.abs(js.values[n] - r.values[String(n)]) >= 1) { diffs.push(`(${n}) js=${js.values[n]} py=${r.values[String(n)]}`); }
  }
  js.installments.forEach((d) => { if (d.ty_le > 0 && Math.abs(d.paidActual - r.paid[String(d.dot)]) >= 1) { diffs.push(`paid[${d.dot}] js=${d.paidActual} py=${r.paid[String(d.dot)]}`); } });
  if (Math.abs(js.sectionE.valueWithVat - r.eValue) >= 1e-6 * Math.max(1, Math.abs(r.eValue))) { diffs.push(`E gồm VAT js=${js.sectionE.valueWithVat} py=${r.eValue}`); }
  if (js.checks.sum.ok !== r.sumOk) { diffs.push('Kiểm 1'); }
  if (js.checks.milestone.ok !== r.milestoneOk) { diffs.push('Kiểm 2'); }
  if (Math.abs((js.checks.overpaid.ok ? 0 : js.checks.overpaid.value) - r.overpaid) >= 1) { diffs.push(`Kiểm 5 js=${js.checks.overpaid.value} py=${r.overpaid}`); }
  js.installments.forEach((d) => { if (d.ty_le > 0 && d.status !== r.statuses[String(d.dot)]) { diffs.push(`status[${d.dot}] js=${d.status} py=${r.statuses[String(d.dot)]}`); } });
  if (c.e.materials + c.e.ppe + c.e.bonus + c.e.penalty + c.e.support + c.e.mgmt + c.legacy.penalties + c.legacy.bonuses + c.legacy.supports !== 0) { eCases += 1; }
  if (js.sectionE.net < 0 && c.vatRate > 0) { eNegVat += 1; }
  if (c.e.small && Math.abs(js.sectionE.valueWithVat * 2 - Math.round(js.sectionE.valueWithVat * 2)) < 1e-9 && Math.abs(js.sectionE.valueWithVat - Math.round(js.sectionE.valueWithVat)) > 0.4) { halfCases += 1; }
  if (!js.checks.overpaid.ok) { overpaidCases += 1; }
  if (!js.checks.milestone.ok) { unreached += 1; }
  if (diffs.length) { bad += 1; if (bad <= 5) { console.log('LỆCH ca', i, diffs.join('; ')); } }
});
console.log(`Đối chiếu ${cases.length} kịch bản ngẫu nhiên JS ↔ payment_logic.py: ${cases.length - bad} khớp, ${bad} lệch.`);
console.log(`Độ phủ: ${eCases} ca có mục E hoặc tên cũ khác 0, ${eNegVat} ca E âm có thuế (làm tròn số âm), ${halfCases} ca E gồm VAT lẻ đúng nửa đồng, ${overpaidCases} ca Kiểm 5 vượt, ${unreached} ca chưa đạt mốc.`);
process.exit(bad ? 1 : 0);
