'use strict';
// Đối chiếu TIỀN của web với số đo trên Excel THẬT, cho cả ba dự án (da1, mau, mau2): tổng chưa thuế, tổng gồm thuế, mười dòng thanh toán,
// các ô Kiểm của thanh toán. Nguồn số: các kịch bản KHÔNG phải "LO_TRINH" trong du_an/<mã>_kich_ban.json (đã đo trên Excel thật bằng
// scripts/kiem_kich_ban.py; bộ này KHÔNG mở Excel). Mỗi kịch bản đi đúng đường của trang: kho trạng thái bao-gia-store.js
// (đặt giá, phương án, kỳ, % thực hiện, lịch đợt, phát sinh, mục E, đã thanh toán) rồi đọc getResult().
// Ô của Excel mà web KHÔNG có ô tương ứng không bị bỏ qua lặng lẽ: bộ này in danh sách từng ô kèm lý do và đếm.
// Kịch bản LO_TRINH của ba dự án chạy ở chong_excel_lo_trinh.js (cũng qua kho trạng thái).
//
//   node web/tests-trinh-duyet/chong_excel_tien.js        (biến SKILL_DIR, KICH_BAN_DIR như các bộ khác)
const fs = require('node:fs');
const path = require('node:path');
const SK = (process.env.SKILL_DIR || path.resolve(__dirname, '../..')).replace(/\\/g, '/');
const KB = (process.env.KICH_BAN_DIR || (SK + '/du_an')).replace(/\\/g, '/');
const Core = require(SK + '/web/core/bao-gia-core.js');
const Store = require(SK + '/web/core/bao-gia-store.js');

const PROJECTS = ['da1', 'mau', 'mau2'];
const MONEY_TOLERANCE = 0.5; // như scripts/kiem_kich_ban.py: chỉ áp cho ô tiền
// ô nhập của Excel mà web không có (chưa có cột "khối lượng thực tế"): kịch bản có ô này không so được, liệt kê từng ô mong đợi
const UNSUPPORTED_INPUT = /^(KL_TT_\d+|VO\d+_KL_TT)$/;
const E_ROWS = { E_THUONG: 'bonus', E_PHAT: 'penalty', E_HO_TRO: 'support', E_KHAU_TRU_VT: 'materialsDeduction', E_KHAU_TRU_BHLD: 'ppeDeduction', E_PHI_QUAN_LY: 'managementFee' };
const VO_FIELDS = { KL: 'qty', DG: 'price', PCT: 'progress' };

/** Đặt các ô `dat` của một kịch bản vào kho, theo thứ tự giá → lịch → phương án → kỳ → % → các khoản. Trả { store, thrown } (thrown = lỗi kho ném ra). */
function applyDat(project, dat) {
  const names = Object.keys(dat);
  const floorEdit = names.filter((n) => /^DT_TANG\d+$/.test(n));
  let proj = project;
  if (floorEdit.length) {
    proj = JSON.parse(JSON.stringify(project));
    floorEdit.forEach((n) => { proj.tang[Number(n.slice(7)) - 1].dt_san = dat[n]; });
  }
  const store = Store.createStore(proj);
  const thrown = [];
  const run = (fn) => { try { fn(); } catch (e) { thrown.push(e.message); } };
  const isPrice = (n) => Object.prototype.hasOwnProperty.call(project.don_gia, n);
  const done = {};
  const step = (filter, apply) => names.filter(filter).forEach((n) => { done[n] = true; run(() => apply(n, dat[n])); });
  step(isPrice, (n, v) => store.setPrice(n, v));
  step((n) => /^DOT\d+_TY_LE$/.test(n), (n, v) => store.setScheduleField(Number(/\d+/.exec(n)[0]) - 1, 'ty_le', v));
  step((n) => n === 'PA', (n, v) => { if (!store.setOption(v) && store.getRawState().option !== v) { throw new Error('PA = ' + v + ' không chọn được'); } });
  step((n) => n === 'KY', (n, v) => { if (!store.setPeriod(v) && store.getRawState().period !== v) { throw new Error('KY = ' + v + ' không chọn được'); } });
  step((n) => n === 'PCT', (n, v) => store.setProgress(v));
  step((n) => n === 'L7', (n, v) => store.setExtra('otherDeduct', v));
  step((n) => n === 'L6', (n, v) => store.setExtra('advanceRepayment', v));
  step((n) => n === 'DA_TRA_PS', (n, v) => store.setExtra('voPaidBefore', v));
  step((n) => /^DOT\d+_DA_TRA$/.test(n), (n, v) => store.setPaidActual(Number(/\d+/.exec(n)[0]) - 1, v));
  step((n) => Object.prototype.hasOwnProperty.call(E_ROWS, n), (n, v) => store.setSectionE(E_ROWS[n], v));
  step((n) => /^VO\d+_(KL|DG|PCT)$/.test(n), (n, v) => {
    const m = /^VO(\d+)_(KL|DG|PCT)$/.exec(n);
    store.setVariation(Number(m[1]) - 1, VO_FIELDS[m[2]], m[2] === 'PCT' ? v : v);
  });
  step((n) => /^DT_TANG\d+$/.test(n), () => {});
  names.forEach((n) => { if (!done[n]) { throw new Error('Tên ô nhập chưa có ô tương ứng trên web: ' + n); } });
  return { store, thrown };
}

const text = (v) => (v === undefined || v === null ? '' : String(v));

/** Chữ của ô "KIỂM ĐẦU VÀO" trên web: Hợp lệ, hay LỆCH kèm lý do (cảnh báo của lõi, ô Kiểm thanh toán sai, lỗi kho ném ra). */
function kiemDauVao(result, thrown) {
  const reasons = thrown.slice();
  if (result) {
    result.quote.warnings.forEach((w) => reasons.push(w));
    const p = result.payment;
    if (p) {
      ['sum', 'installmentTotal', 'overpaid'].forEach((k) => { if (!p.checks[k].ok) { reasons.push(p.checks[k].text); } });
      if (!p.checks.range.ok) { reasons.push('THANH_TOAN đầu vào — ' + p.checks.range.text); }   // Excel gọi ô Kiểm 6 là "THANH_TOAN đầu vào" ở dòng KIỂM ĐẦU VÀO
    }
  }
  return reasons.length ? 'LỆCH: ' + reasons.join(' | ') : 'Hợp lệ';
}

/** Giá trị web của một ô `mong`; { value } hoặc { none: 'lý do không có ô tương ứng' }. Tên lạ thì ném lỗi (không đoán). */
function webCell(name, ctx) {
  const { store, thrown } = ctx;
  const res = store.getResult();
  const pay = res.payment;
  let m;
  if ((m = /^TONG(\d+)$/.exec(name))) { return res.quotes[Number(m[1]) - 1] ? { value: res.quotes[Number(m[1]) - 1].subtotal, money: true } : { none: 'dự án không có phương án ' + m[1] }; }
  if ((m = /^GOMVAT(\d+)$/.exec(name))) { return res.quotes[Number(m[1]) - 1] ? { value: res.quotes[Number(m[1]) - 1].total, money: true } : { none: 'dự án không có phương án ' + m[1] }; }
  if ((m = /^L(\d+)$/.exec(name))) { return pay ? { value: pay.values[Number(m[1])], money: true } : { value: 'KHÔNG LẬP ĐƯỢC BẢNG THANH TOÁN: ' + res.paymentError }; }
  const checks = { K1: 'sum', K2: 'milestone', K5: 'overpaid', K6: 'range' };
  if (Object.prototype.hasOwnProperty.call(checks, name)) { return pay ? { value: pay.checks[checks[name]].text } : { value: '' }; }
  if (name === 'KIEM_DAU_VAO') { return { value: kiemDauVao(res, thrown), partial: true }; }
  if (name === 'DA_DOI') {
    const changed = store.changedPrices();
    return { value: changed.length ? changed.map((c) => c + ' ' + store.defaults[c] + ' → ' + store.getRawState().prices[c]).join('; ') : 'Chưa đổi', near: true };
  }
  if (name === 'K7') { return { none: 'web chưa có cột "khối lượng thực tế" nên không có Kiểm 7' }; }
  if (name === 'GHI_CHU') { return { none: 'ô Ghi chú gom chữ của Excel; web hiện từng cảnh báo và từng ô Kiểm ở chỗ riêng, không có ô gom' }; }
  throw new Error('Tên ô mong đợi chưa có cách đọc trên web: ' + name);
}

/** So như scripts/kiem_kich_ban.py: chữ bắt đầu "=" là bằng đúng, chữ khác là có chứa; số so đúng, ô tiền ±0,5. */
function matches(expected, got, money) {
  if (typeof expected === 'string') {
    const t = text(got);
    return expected.startsWith('=') ? t.trim() === expected.slice(1) : t.indexOf(expected) >= 0;
  }
  if (typeof got !== 'number') { return false; }
  return money ? Math.abs(got - expected) <= MONEY_TOLERANCE : got === expected;
}

const rows = [];
const noCounterpart = [];
let cells = 0;
let bad = 0;
const mismatchLines = [];

PROJECTS.forEach((code) => {
  const project = require(SK + '/web/data/' + code + '.js');
  const spec = JSON.parse(fs.readFileSync(KB + '/' + code + '_kich_ban.json', 'utf8'));
  const list = spec.kich_ban.filter((sc) => sc.ten.indexOf('LO_TRINH') !== 0);
  if (list.length === 0) { throw new Error('Không có kịch bản tiền trong ' + code + '_kich_ban.json'); }
  list.forEach((sc) => {
    const label = code + ' | ' + sc.ten.split(':')[0].slice(0, 60);
    const unsupported = Object.keys(sc.dat).filter((n) => UNSUPPORTED_INPUT.test(n));
    if (unsupported.length) {
      Object.keys(sc.mong).forEach((cell) => noCounterpart.push({ project: code, scenario: sc.ten.slice(0, 70), cell, reason: 'kịch bản đặt ô ' + unsupported.join(', ') + ' mà web chưa có (cột khối lượng thực tế)' }));
      rows.push({ label, kind: 'không tương ứng', cells: 0, bad: 0 });
      return;
    }
    let ctx;
    try { ctx = applyDat(project, sc.dat); } catch (e) {
      bad += 1;
      mismatchLines.push('LỆCH ca ' + label + ': ' + e.message);
      rows.push({ label, kind: 'LỆCH', cells: 0, bad: 1 });
      return;
    }
    let n = 0;
    let badHere = 0;
    Object.keys(sc.mong).forEach((cell) => {
      const w = webCell(cell, ctx);
      if (w.none) { noCounterpart.push({ project: code, scenario: sc.ten.slice(0, 70), cell, reason: w.none }); return; }
      if (cell === 'KIEM_DAU_VAO' && /^(Kiểm diện tích|LO_TRINH)/.test(text(sc.mong[cell]))) {
        noCounterpart.push({ project: code, scenario: sc.ten.slice(0, 70), cell: cell + ' = ' + JSON.stringify(sc.mong[cell]), reason: 'web không có số chốt diện tích (DT_CHOT) nên không có phép Kiểm diện tích' });
        return;
      }
      n += 1;
      if (!matches(sc.mong[cell], w.value, w.money)) {
        badHere += 1;
        mismatchLines.push('LỆCH ca ' + label + ' ô ' + cell + ': Excel ' + JSON.stringify(sc.mong[cell]) + ' | web ' + JSON.stringify(w.value));
      }
    });
    cells += n;
    bad += badHere;
    rows.push({ label, kind: badHere ? 'LỆCH' : 'khớp', cells: n, bad: badHere });
  });
});

console.log('Đối chiếu tiền và ô Kiểm thanh toán của web (qua kho trạng thái) ↔ số đo Excel thật (du_an/*_kich_ban.json)');
rows.forEach((r) => console.log(['  ', r.label.padEnd(72), r.kind.padEnd(16), String(r.cells).padStart(3) + ' ô'].join(' ')));
mismatchLines.forEach((l) => console.log(l));
const byReason = {};
noCounterpart.forEach((x) => { byReason[x.reason] = (byReason[x.reason] || 0) + 1; });
console.log('\nÔ Excel mà web KHÔNG có ô tương ứng (' + noCounterpart.length + ' ô):');
Object.keys(byReason).forEach((reason) => console.log('  ' + String(byReason[reason]).padStart(3) + ' ô: ' + reason));
noCounterpart.forEach((x) => console.log('    - ' + x.project + ' | ' + x.scenario + ' | ' + x.cell));
const kinds = (k) => rows.filter((r) => r.kind === k).length;
console.log('\n' + (bad === 0 ? 'ĐẠT' : 'CHƯA ĐẠT') + ': ' + rows.length + ' kịch bản tiền của ' + PROJECTS.join(', ') + ' (' + kinds('khớp') + ' khớp, ' + kinds('LỆCH') + ' lệch, ' + kinds('không tương ứng') + ' không so được vì web thiếu ô nhập), '
  + cells + ' ô so, ' + bad + ' ô lệch; ' + noCounterpart.length + ' ô Excel không có ô tương ứng trên web (liệt kê ở trên).');
process.exit(bad === 0 ? 0 : 1);
