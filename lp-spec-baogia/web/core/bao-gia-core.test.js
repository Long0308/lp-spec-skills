'use strict';
// Kiểm lõi tính giá bằng các số mốc ĐO TỪ FILE EXCEL báo giá DA1.
// Chạy: node --test web/core/
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const Core = require('./bao-gia-core.js');
const { neutralizeBlockPrices, restoreCoordination, loadScenarios } = require('./test-helpers.js');
const project = structuredClone(require('../data/da1.js'));
project.don_gia.VAT.gia_tri = 0; // mốc của bộ test tính ở thuế 0 %; mặc định thật (8 %) có test riêng
neutralizeBlockPrices(project); // và ở đơn giá hầm = đơn giá chung, phòng kỹ thuật 0 % (mốc Excel 22/12); mặc định thật mới có test riêng

/** Mốc 22/12: một đơn giá cho mọi khối, nên đổi giá một hệ chung thì đổi cả mã riêng của khối (P → P_HAM…). */
function mirror(overrides) {
  const out = Object.assign({}, overrides);
  (project.gia_rieng_khoi || []).forEach((own) => Object.keys(own.ma_he).forEach((sys) => { if (sys in overrides) { out[own.ma_he[sys]] = overrides[sys]; } }));
  return out;
}

/** Lệch tối đa 1 đồng (phép chia tỷ lệ của phương án 2 sinh số lẻ). */
function near(actual, expected, label) {
  assert.ok(Math.abs(actual - expected) < 1, `${label || ''}: ${actual} lệch ${expected} (${actual - expected})`);
}

function quote(option, overrides) {
  return Core.computeQuote(project, overrides, option);
}

function sectionTotals(q) {
  const out = {};
  q.sections.forEach((s) => { out[s.code] = s.total; });
  return out;
}

test('dữ liệu da1 hợp lệ và có 31 tầng, 13 nhóm tháp', () => {
  assert.deepEqual(Core.validateProject(project), []);
  assert.equal(project.tang.length, 31);
  const s = Core.areaSummary(project);
  assert.equal(s.total, 75138);
  assert.equal(s.byKhoi['Tầng hầm'].area, 16350);
  assert.equal(s.byKhoi['Khối đế'].area, 17744);
  assert.equal(s.byKhoi['Khối tháp'].area, 40810);
  assert.equal(s.byKhoi['Mái'].area, 234);
  assert.equal(s.byKhoi['Khối đế'].tmdv, 14802);
  const groups = Core.groupTowerFloors(project);
  assert.equal(groups.length, 13);
  assert.equal(groups.reduce((t, g) => t + g.floors.length, 0), 21);
  assert.equal(groups.reduce((t, g) => t + g.area, 0), 40810);
  const g15 = groups.find((g) => g.name === 'Tầng 15, 18, 19, 22');
  assert.deepEqual(g15.floors, ['Tầng 15', 'Tầng 18', 'Tầng 19', 'Tầng 22']);
  assert.equal(g15.area, 8000);
});

test('mặc định: tổng trước thuế ba phương án', () => {
  near(quote(1).subtotal, 1695467000, 'PA1');
  near(quote(2).subtotal, 1041133000, 'PA2');
  near(quote(3).subtotal, 1277346000, 'PA3');
});

test('mặc định: tổng theo mục A–F', () => {
  const a1 = sectionTotals(quote(1));
  near(a1.A, 300552000, 'PA1 A');
  near(a1.B, 286125000, 'PA1 B');
  near(a1.C, 310520000, 'PA1 C');
  near(a1.D, 714175000, 'PA1 D');
  near(a1.E, 4095000, 'PA1 E');
  near(a1.F, 80000000, 'PA1 F');

  const a2 = sectionTotals(quote(2));
  near(a2.A, 300552000, 'PA2 A');
  near(a2.B, 212550000, 'PA2 B');
  near(a2.C, 134459000, 'PA2 C');
  near(a2.D, 390530000, 'PA2 D');
  near(a2.E, 3042000, 'PA2 E');
  near(a2.F, 0, 'PA2 F');

  const a3 = sectionTotals(quote(3));
  near(a3.C, 230672000, 'PA3 C');
  near(a3.D, 530530000, 'PA3 D');
  near(a3.F, 0, 'PA3 F');
});

test('đổi giá KT = 3.000 và P = 5.000', () => {
  const o = mirror({ KT: 3000, P: 5000 });
  near(quote(1, o).subtotal, 1808174000, 'PA1');
  near(quote(2, o).subtotal, 1146439000, 'PA2');
  near(quote(3, o).subtotal, 1390053000, 'PA3');
});

test('VAT 8 % (nhập đúng quy ước: tỷ lệ 0,08): tổng sau thuế', () => {
  const o = { VAT: 0.08 };
  near(quote(1, o).total, 1831104360, 'PA1');
  near(quote(2, o).total, 1124423640, 'PA2');
  near(quote(3, o).total, 1379533680, 'PA3');
  const q = quote(1, o);
  assert.equal(q.vatRate, 0.08);
  near(q.vat, 1695467000 * 0.08, 'thuế PA1');
  near(q.perM2, 1695467000 / 75138, 'bình quân dựa trên tổng TRƯỚC thuế');
});

test('VAT chỉ nhận tỷ lệ trong [0, VAT_MAX]: 0,01 là 1 % (PA3 thuế 12.773.460); VAT 1, số 8, 0,21 hay âm thì ném "LỆCH: thuế suất ngoài 0–20 %"', () => {
  const one = quote(3, { VAT: 0.01 });
  near(one.vat, 12773460, 'thuế PA3 ở 1 %');
  near(one.total, 1290119460, 'tổng PA3 ở 1 %');
  assert.equal(one.vatRate, 0.01);
  assert.equal(project.don_gia.VAT_MAX.gia_tri, 0.2);
  // ranh giới: 0 và VAT_MAX hợp lệ
  assert.equal(quote(3, { VAT: 0 }).vat, 0);
  near(quote(3, { VAT: 0.2 }).vat, 1277346000 * 0.2, 'VAT = VAT_MAX');
  [1, 8, 10, 1.5, 0.2000001, 0.21, -0.01, 100].forEach((v) => {
    assert.throws(() => quote(3, { VAT: v }), (e) => e.name === 'LPBaoGiaError' && e.message.includes('LỆCH: thuế suất ngoài 0–20 %') && e.message.includes('VAT = ' + v) && e.priceCode === 'VAT', 'VAT=' + v);
  });
  ['', 'abc', NaN, null, undefined, Infinity].forEach((v) => {
    assert.throws(() => quote(3, { VAT: v }), /VAT/, 'VAT=' + String(v));
  });
  // VAT_MAX là tham số: đổi được, và VAT luôn bị kiểm với VAT_MAX của chính bộ giá đó
  near(quote(3, { VAT: 0.25, VAT_MAX: 0.3 }).vat, 1277346000 * 0.25, 'VAT_MAX 30 %');
  assert.throws(() => quote(3, { VAT: 0.08, VAT_MAX: 0.05 }), /LỆCH: thuế suất ngoài 0–5 %/);
  assert.throws(() => quote(3, { VAT_MAX: 0 }), /VAT_MAX = 0/);
  assert.throws(() => quote(3, { VAT_MAX: 2 }), /VAT_MAX = 2/);
  // dữ liệu thiếu khóa VAT_MAX thì dùng 0,2
  const noMax = JSON.parse(JSON.stringify(project));
  delete noMax.don_gia.VAT_MAX;
  assert.throws(() => Core.computeQuote(noMax, { VAT: 0.25 }, 3), /LỆCH: thuế suất ngoài 0–20 %/);
  assert.equal(Core.computeQuote(noMax, { VAT: 0.2 }, 3).vatRate, 0.2);
  assert.equal(Core.vatMaxOf(noMax), 0.2);
  // dữ liệu có VAT mặc định ngoài khoảng là dữ liệu sai khuôn
  const badVat = JSON.parse(JSON.stringify(project));
  badVat.don_gia.VAT.gia_tri = 0.5;
  assert.throws(() => Core.computeQuote(badVat, {}, 3), /don_gia\.VAT/);
  assert.throws(() => Core.vatToRate(8), /VAT = 8/);
  assert.throws(() => Core.vatToRate(1), /LỆCH: thuế suất ngoài 0–20 %/);
  assert.equal(Core.vatToRate(0.08), 0.08);
  assert.equal(Core.vatToRate('0.08'), 0.08);
  assert.equal(Core.vatToRate(0.25, 0.3), 0.25);
});

test('Kiểm thuế suất và Kiểm đơn giá hiện ngay cạnh tổng, không im lặng ra tổng thấp', () => {
  // VAT = 0: chờ chốt, không chặn tính, không phải cảnh báo lỗi
  const d = quote(3);
  assert.deepEqual(d.pending, ['Chờ chốt: thuế suất đang 0 %']);
  assert.equal(d.checks.vat.pending, true);
  assert.equal(d.checks.vat.text, Core.TEXT.VAT_UNSET);
  assert.deepEqual(d.warnings, []);
  near(d.total, 1277346000, 'vẫn tính');
  const ok = quote(3, { VAT: 0.08 });
  assert.deepEqual(ok.pending, []);
  assert.equal(ok.checks.vat.text, 'Hợp lệ');
  assert.equal(ok.checks.prices.text, 'Hợp lệ');
  // đơn giá bắt buộc bằng 0: LỆCH
  Core.modelPriceCodes(project).forEach((code) => {
    const q = quote(3, { [code]: 0 });
    assert.ok(q.warnings.some((w) => w.startsWith('LỆCH: có đơn giá bắt buộc trống, bằng 0 hoặc âm') && w.includes(code)), code + ': ' + q.warnings.join(' | '));
    assert.equal(q.checks.prices.ok, false);
    assert.deepEqual(q.checks.prices.codes, [code]);
    assert.equal(q.checks.prices.text, Core.TEXT.PRICE_MISSING);
  });
  // trống hoặc âm thì lõi chặn bằng lỗi (không tính ra tổng thấp)
  Core.modelPriceCodes(project).forEach((code) => {
    assert.throws(() => quote(3, { [code]: '' }), new RegExp(code));
    assert.throws(() => quote(3, { [code]: -1 }), new RegExp(code));
  });
  // PKT, XD... bằng 0 là bình thường
  assert.deepEqual(quote(1, { PKT: 0, XD: 0 }).warnings, []);
  assert.equal(Core.TEXT.PRICE_MISSING, 'LỆCH: có đơn giá bắt buộc trống, bằng 0 hoặc âm');
  assert.equal(Core.TEXT.VAT_OUT_OF_RANGE_PREFIX + '20 %', 'LỆCH: thuế suất ngoài 0–20 %');
});

test('K_THUE cũng là tỷ lệ: ngoài [0, 1] thì ném lỗi', () => {
  assert.throws(() => quote(2, { K_THUE: 50 }), /K_THUE = 50/);
  near(quote(2, { K_THUE: 0.5 }).subtotal, 1041133000, 'K_THUE 0,5');
});

test('mặc định VAT = 0: sau thuế bằng trước thuế', () => {
  const q = quote(3);
  assert.equal(q.vat, 0);
  assert.equal(q.total, q.subtotal);
});

function paymentFor(option, period, progress, extras, schedule) {
  const gt = quote(option).total;
  const lich = schedule || Core.padSchedule(project.lich_thanh_toan, 6);
  return Core.computePayment(gt, lich, period, progress, extras);
}

test('thanh toán: PA3 kỳ 1 → (10) = 383.203.800', () => {
  const pay = paymentFor(3, 1, 0);
  assert.equal(pay.values[10], 383203800);
  assert.equal(pay.values[3], 0);
  assert.equal(pay.values[5], 383203800);
  assert.equal(pay.checks.milestone.ok, true);
});

test('thanh toán: PA2 kỳ 2, thực hiện 100 %', () => {
  const pay = paymentFor(2, 2, 1);
  near(pay.values[3], 624679800, '(3)');
  near(pay.values[5], 312339900, '(5)');
  near(pay.values[8], 937019700, '(8)');
  near(pay.values[9], 312339900, '(9)');
  near(pay.values[10], 624679800, '(10)');
  assert.equal(pay.checks.sum.text, 'Đủ 100 %');
  assert.equal(pay.checks.milestone.text, 'Đạt điều kiện thanh toán');
});

test('thanh toán: PA3 kỳ 2, thực hiện 0 % → (3) = 0, (10) = 0, Kiểm 2 báo CHƯA ĐẠT', () => {
  const pay = paymentFor(3, 2, 0);
  assert.equal(pay.values[3], 0);
  assert.equal(pay.values[10], 0);
  assert.equal(pay.checks.milestone.ok, false);
  assert.match(pay.checks.milestone.text, /^CHƯA ĐẠT: thực hiện thấp hơn mốc/);
});

test('thanh toán: PA1 kỳ 3, 100 %, khấu trừ 5.000.000, lịch 30/60/5 → (10) = 79.773.350, Kiểm 1 CHƯA ĐỦ', () => {
  const lich = Core.padSchedule(project.lich_thanh_toan, 6);
  lich[2].ty_le = 0.05;
  const pay = paymentFor(1, 3, 1, { otherDeduction: 5000000 }, lich);
  near(pay.values[10], 79773350, '(10)');
  near(pay.values[8], 1605693650, '(8)');
  near(pay.values[9], 1525920300, '(9)');
  assert.equal(pay.checks.sum.ok, false);
  assert.equal(pay.checks.sum.text, 'CHƯA ĐỦ 100 %');
});

test('thanh toán: dòng (4) chỉ hiển thị, không trừ vào (8)', () => {
  const base = paymentFor(2, 2, 1);
  const kept = paymentFor(2, 2, 1, { retentionRate: 0.05 });
  assert.equal(kept.values[8], base.values[8]);
  near(kept.values[4], base.values[2] * 0.05, '(4)');
  assert.equal(base.values[4], 0);
});

test('thanh toán: đợt chưa đạt mốc KHÔNG được tính vào (3) và (9)', () => {
  // kỳ 3 với thực hiện 50 %: đợt 2 và 3 cần 100 % nên (3) = 0; (9) chỉ lấy đợt 1 (mốc 0)
  const pay = paymentFor(3, 3, 0.5);
  assert.equal(pay.values[3], 0);
  near(pay.values[9], quote(3).total * 0.3, '(9)');
  const d2 = pay.installments.find((d) => d.dot === 2);
  assert.equal(d2.reached, false);
  assert.equal(d2.counted, false);
});

test('thanh toán: tổng ba đợt 30/60/10 cho ra đúng 100 % dù số nhị phân lệch', () => {
  const pay = paymentFor(1, 3, 1);
  assert.equal(pay.checks.sum.ok, true);
  near(pay.values[3], Core.roundVnd(quote(1).total * 0.7), '(3)');
});

test('thanh toán: kỳ ngoài lịch, progress ngoài [0, 1], giá trị sai thì ném lỗi nêu tên tham số và giá trị', () => {
  const lich = Core.padSchedule(project.lich_thanh_toan, 6);
  const GT = quote(3).total;
  const run = (period, progress, extras, sched) => Core.computePayment(GT, sched || lich, period, progress, extras);
  // kỳ: lịch DA1 có 3 đợt có tỷ lệ → kỳ hợp lệ là 1, 2, 3
  [0, -1, 4, 6, 7, 1.5, NaN, '', 'x', null, undefined].forEach((k) => {
    assert.throws(() => run(k, 0.5), (e) => e.name === 'LPBaoGiaError' && /^period = /.test(e.message) && e.param === 'period', 'kỳ ' + String(k));
  });
  assert.throws(() => run(4, 0.5), /\[1, 3\]/);
  [1, 2, 3].forEach((k) => assert.doesNotThrow(() => run(k, 0.5), 'kỳ ' + k));
  // lịch không có đợt nào có tỷ lệ: không có kỳ nào để lập
  const trong = Core.padSchedule([], 6);
  assert.throws(() => run(1, 0.5, {}, trong), /chưa có đợt nào có tỷ lệ/);
  // progress: lõi không tự kẹp
  [-0.01, 1.01, 5, 100, NaN, '', 'abc', null, undefined].forEach((g) => {
    assert.throws(() => run(2, g), (e) => /^progress = /.test(e.message) && e.param === 'progress', 'progress ' + String(g));
  });
  assert.doesNotThrow(() => run(2, 0));
  assert.doesNotThrow(() => run(2, 1));
  // giá trị hợp đồng
  [-1, NaN, '', 'abc', null, undefined].forEach((v) => {
    assert.throws(() => Core.computePayment(v, lich, 1, 0), /contractValue/, 'GT ' + String(v));
  });
  // extras
  assert.throws(() => run(2, 1, { retentionRate: 5 }), /retentionRate = 5/);
  assert.throws(() => run(2, 1, { advanceRepayment: -1 }), /advanceRepayment = -1/);
  assert.throws(() => run(2, 1, { otherDeduction: 'abc' }), /otherDeduct = "abc"/);
  assert.throws(() => run(2, 1, 'x'), /extras/);
  // lịch đợt: tỷ lệ ngoài [0, 1], loại sai, đợt không phải đối tượng
  const sai = JSON.parse(JSON.stringify(lich));
  sai[1].ty_le = 60;
  assert.throws(() => run(2, 1, {}, sai), /schedule\[1\]\.ty_le = 60/);
  const sai2 = JSON.parse(JSON.stringify(lich));
  sai2[0].loai = 'Khác';
  assert.throws(() => run(2, 1, {}, sai2), /schedule\[0\]\.loai = "Khác"/);
  const sai3 = JSON.parse(JSON.stringify(lich));
  sai3[2].nguong_thuc_hien = -0.1;
  assert.throws(() => run(2, 1, {}, sai3), /schedule\[2\]\.nguong_thuc_hien/);
  assert.throws(() => Core.padSchedule([null], 6), /schedule\[0\]/);
  assert.throws(() => Core.padSchedule('abc', 6), /schedule/);
});

test('PA2 = PA3 trừ đúng phần không dựng (kiểm chéo bằng công thức độc lập)', () => {
  const p2 = quote(2).subtotal;
  const p3 = quote(3).subtotal;
  const mep = 4000 + 3000 + 4000 + 2000;
  const khauTru = 14802 * 0.5 * mep + (13 * 8000000 + 2 * 18000000);
  near(p3 - p2, khauTru, 'PA3 − PA2');
  // mỗi 10 điểm % của K_THUE đổi 19.242.600 đ; mỗi 1.000.000 đ/loại căn đổi 13.000.000 đ (ghi chú trong báo giá)
  near(p2 - quote(2, { K_THUE: 0.6 }).subtotal, 19242600, 'K_THUE 0,6');
  near(p2 - quote(2, { GIA_CAN: 9000000 }).subtotal, 13000000, 'GIA_CAN +1 triệu');
});

test('phương án 1 = phương án 3 + XD + CB trên toàn bộ tầng cơ điện + trục đứng', () => {
  const sMep = 75138;
  const p1 = quote(1).subtotal;
  const p3 = quote(3).subtotal;
  near(p1 - p3, sMep * (2500 + 2000) + 2 * 40000000, 'PA1 − PA3');
});

test('tiền từng tầng cộng lại + mục F = tổng của computeQuote', () => {
  [1, 2, 3].forEach((opt) => {
    const o = mirror({ KT: 2750, E: 2300, XD: 2600 });
    const q = quote(opt, o);
    const floors = Core.computeFloorBreakdown(project, o, opt);
    assert.equal(floors.length, 31);
    const sumFloors = floors.reduce((t, f) => t + f.total, 0);
    const f = q.sections.find((s) => s.code === 'F').total;
    near(sumFloors + f, q.subtotal, 'PA' + opt);
  });
});

test('tỷ lệ khối của phương án 2 và cảnh báo khi giảm trừ vượt giá trị', () => {
  const q = quote(2);
  near(q.ratios.podium, 1 - (14802 * 0.5) / 17744, 'tỷ lệ đế');
  near(q.ratios.tower, 1 - (13 * 8000000 + 2 * 18000000) / (40810 * 13000), 'tỷ lệ tháp');
  assert.deepEqual(q.warnings, []);
  const bad = quote(2, { GIA_CAN: 900000000 });
  assert.ok(bad.ratios.tower < 0);
  assert.ok(bad.warnings.length >= 1);
  assert.equal(quote(1).ratios.podium, 1);
  assert.equal(quote(3).ratios.tower, 1);
});

test('cấu trúc kết quả: 7 mục, hàng có đủ cột, mục F rỗng ở phương án 2 và 3, mục G (gói) có ở cả ba', () => {
  const q1 = quote(1);
  assert.deepEqual(q1.sections.map((s) => s.code), ['A', 'B', 'C', 'D', 'E', 'F', 'G']);
  [1, 2, 3].forEach((n) => {
    const g = quote(n).sections[6];
    assert.equal(g.inScope, true, 'PA' + n);
    assert.equal(g.blocks.length, 1);
    assert.equal(g.blocks[0].rows.length, project.chi_phi_goi.dong.length);
  });
  assert.equal(q1.sections[3].blocks.length, 13);
  const row = q1.sections[0].blocks[0].rows[0];
  ['code', 'name', 'unit', 'qty', 'price', 'ratio', 'total'].forEach((k) => assert.ok(k in row, k));
  assert.equal(row.total, row.qty * row.price * row.ratio);
  // phương án 1 có 7 dòng cơ điện mỗi khu vực (4 hệ + XD + CB + phòng kỹ thuật), phương án 3 có 5 (4 hệ + phòng kỹ thuật)
  assert.equal(q1.sections[1].blocks[0].rows.length, 7);
  assert.equal(quote(3).sections[1].blocks[0].rows.length, 5);
  assert.equal(quote(2).sections[5].inScope, false);
  assert.equal(quote(2).sections[5].blocks.length, 0);
  assert.equal(q1.sections[5].inScope, true);
  assert.equal(Core.computeAllOptions(project).length, 3);
});

test('đơn giá không hợp lệ (NaN, rỗng, chữ, âm, null, vô cực) thì ném lỗi nêu MÃ và GIÁ TRỊ, không im lặng ra số sai', () => {
  const bad = [NaN, '', '   ', 'abc', '12abc', -1, -0.5, null, undefined, Infinity, {}, []];
  ['KT', 'KC', 'P', 'XD', 'TD', 'SL_TD', 'GIA_CAN'].forEach((code) => {
    bad.forEach((v) => {
      assert.throws(() => Core.resolvePrices(project, { [code]: v }), (e) => e.name === 'LPBaoGiaError' && e.message.includes(code) && e.priceCode === code,
        `${code} = ${String(v)} phải ném lỗi nêu mã`);
      assert.throws(() => Core.computeQuote(project, { [code]: v }, 3), new RegExp(code));
    });
  });
  // thông báo có cả giá trị
  assert.throws(() => Core.resolvePrices(project, { KT: 'abc' }), /Đơn giá KT = "abc"/);
  assert.throws(() => Core.resolvePrices(project, { KT: -5 }), /Đơn giá KT = -5: không được âm/);
  assert.throws(() => Core.resolvePrices(project, { KT: NaN }), /Đơn giá KT = NaN/);
  assert.throws(() => Core.resolvePrices(project, 'KT=1'), /prices/);
  // chuỗi số hợp lệ vẫn được nhận
  near(Core.computeQuote(project, mirror({ KT: '3000', P: ' 5000 ' }), 3).subtotal, 1390053000, 'chuỗi số');
});

test('mã đơn giá lạ không đổi số nào nhưng được cảnh báo (không im lặng)', () => {
  const q = Core.computeQuote(project, { ZZZ: 5 }, 3);
  near(q.subtotal, 1277346000, 'PA3');
  assert.ok(q.warnings.some((w) => /ZZZ/.test(w)));
  assert.ok(Number.isFinite(q.total));
});

test('phương án không có trong dự án thì báo lỗi rõ', () => {
  assert.throws(() => Core.computeQuote(project, {}, 9), /Phương án 9/);
  assert.throws(() => Core.computeQuote(project, {}, 9), (e) => e.param === 'option' && e.value === 9);
});

test('dữ liệu dự án sai khuôn: computeQuote / computeFloorBreakdown / computeAllOptions tự kiểm và ném lỗi', () => {
  const copy = () => JSON.parse(JSON.stringify(project));
  const cases = [
    ['thiếu tang', (p) => { delete p.tang; }, /tang/],
    ['tang rỗng', (p) => { p.tang = []; }, /tang/],
    ['thiếu don_gia', (p) => { delete p.don_gia; }, /don_gia/],
    ['thiếu mã KT', (p) => { delete p.don_gia.KT; }, /don_gia\.KT/],
    ['dt_san là chuỗi số', (p) => { p.tang[3].dt_san = '3270'; }, /dt_san/],
    ['dt_san là NaN', (p) => { p.tang[3].dt_san = NaN; }, /dt_san/],
    ['dt_san âm', (p) => { p.tang[3].dt_san = -1; }, /dt_san/],
    ['dt_san thiếu', (p) => { delete p.tang[3].dt_san; }, /dt_san/],
    ['khoi lạ', (p) => { p.tang[0].khoi = 'Khối lạ'; }, /khoi/],
    ['gia_tri là chuỗi', (p) => { p.don_gia.KT.gia_tri = '2500'; }, /don_gia\.KT/],
    ['VAT mặc định 8 (không phải tỷ lệ)', (p) => { p.don_gia.VAT.gia_tri = 8; }, /don_gia\.VAT/],
    ['thiếu phuong_an', (p) => { delete p.phuong_an; }, /phuong_an/],
    ['lịch có ty_le > 1', (p) => { p.lich_thanh_toan[0].ty_le = 30; }, /lich_thanh_toan\[0\]/]
  ];
  cases.forEach(([name, mutate, re]) => {
    const p = copy();
    mutate(p);
    assert.throws(() => Core.computeQuote(p, {}, 3), (e) => e.name === 'LPBaoGiaError' && re.test(e.message), name + ' (computeQuote)');
    assert.throws(() => Core.computeFloorBreakdown(p, {}, 3), re, name + ' (computeFloorBreakdown)');
    assert.throws(() => Core.computeAllOptions(p, {}), re, name + ' (computeAllOptions)');
  });
  [null, undefined, 5, 'da1', {}].forEach((p) => assert.throws(() => Core.computeQuote(p, {}, 3), /dự án/));
});

test('tên 7 mục lấy từ project.ten_muc; không có thì dùng tên của chính mục trong project.muc', () => {
  const q = quote(1);
  assert.deepEqual(q.sections.map((s) => s.name), ['A', 'B', 'C', 'D', 'E', 'F', 'G'].map((k) => project.ten_muc[k]));
  assert.equal(q.sections[2].name, 'MÔ HÌNH HỆ THỐNG CƠ ĐIỆN PHẦN KHỐI ĐẾ (TẦNG 1 - 6)');
  const p = JSON.parse(JSON.stringify(project));
  delete p.ten_muc;
  const d = Core.computeQuote(p, {}, 1);
  assert.equal(d.sections[0].name, project.muc[0].ten);
  assert.equal(d.sections[5].name, 'COMBINE TRỤC ĐỨNG');
  p.ten_muc = { C: 'MỤC C ĐỔI TÊN' };
  const m = Core.computeQuote(p, {}, 1);
  assert.deepEqual([m.sections[1].name, m.sections[2].name], [project.muc[1].ten, 'MỤC C ĐỔI TÊN']);
  p.ten_muc = { C: 5 };
  assert.throws(() => Core.computeQuote(p, {}, 1), /ten_muc/);
});

test('định dạng số kiểu Việt', () => {
  assert.equal(Core.formatVnd(1695467000), '1.695.467.000');
  assert.equal(Core.formatVnd(-1234.6), '-1.235');
  assert.equal(Core.formatVnd(0), '0');
  assert.equal(Core.formatVnd(NaN), '0');
  assert.equal(Core.formatNumber(1234.5, 1), '1.234,5');
  assert.equal(Core.formatNumber(75138), '75.138');
  assert.equal(Core.formatPercent(0.5824, 1), '58,2 %');
});

test('lõi không đọc biến của trình duyệt', () => {
  const src = fs.readFileSync(path.join(__dirname, 'bao-gia-core.js'), 'utf8');
  assert.equal(/\bwindow\b|\bdocument\b|\blocalStorage\b|\bnavigator\b|\bfetch\s*\(|XMLHttpRequest/.test(src), false);
});

test('UMD: nạp bằng <script> (không có module) gắn LPBaoGiaCore vào biến toàn cục', () => {
  const src = fs.readFileSync(path.join(__dirname, 'bao-gia-core.js'), 'utf8');
  const sandbox = {};
  sandbox.globalThis = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(src, sandbox);
  assert.equal(typeof sandbox.LPBaoGiaCore.computeQuote, 'function');
  const q = sandbox.LPBaoGiaCore.computeQuote(project, {}, 3);
  near(q.subtotal, 1277346000, 'PA3 qua UMD toàn cục');
});

// ======================================================================== T08: phòng kỹ thuật, ô kiểm, thanh toán logic mới

function countRows(q, code) {
  let n = 0;
  q.sections.forEach((s) => s.blocks.forEach((b) => b.rows.forEach((r) => { if (r.code === code) { n += 1; } })));
  return n;
}

test('PKT = 0 (mặc định): có 23 dòng Technical Room mỗi phương án nhưng không đổi một đồng nào', () => {
  [1, 2, 3].forEach((o) => {
    const q = quote(o);
    assert.equal(countRows(q, 'PKT'), 23, 'PA' + o);
    assert.deepEqual(['B', 'C', 'D', 'E'].map((c) => q.sections.find((s) => s.code === c).blocks.length), [3, 6, 13, 1]);
  });
  near(quote(1).subtotal, 1695467000, 'PA1');
  near(quote(2).subtotal, 1041133000, 'PA2');
  near(quote(3).subtotal, 1277346000, 'PA3');
});

test('PKT = 12.000.000: mỗi phương án tăng 23 × 12.000.000 = 276.000.000, không nhân tỷ lệ khối', () => {
  const o = { PKT: 12000000 };
  near(quote(1, o).subtotal, 1971467000, 'PA1');
  near(quote(2, o).subtotal, 1317133000, 'PA2');
  near(quote(3, o).subtotal, 1553346000, 'PA3');
  [1, 2, 3].forEach((n) => {
    const q = quote(n, o);
    assert.equal(countRows(q, 'PKT'), 23);
    q.sections.forEach((s) => s.blocks.forEach((b) => b.rows.filter((r) => r.code === 'PKT').forEach((r) => {
      assert.equal(r.unit, 'gói');
      assert.equal(r.qty, 1);
      assert.equal(r.price, 12000000);
      assert.equal(r.ratio, 1, 'phòng kỹ thuật không nhân tỷ lệ khối (kể cả khối đế/tháp của PA2)');
      assert.equal(r.total, 12000000);
    })));
  });
  // PA2: tỷ lệ khối đế và tháp vẫn như cũ, chỉ riêng dòng phòng kỹ thuật là 1
  assert.ok(quote(2, o).ratios.podium < 1 && quote(2, o).ratios.tower < 1);
});

test('PKT: tổng từng tầng + mục F + mục G vẫn khớp báo giá (gói chia đều cho tầng cùng nhóm)', () => {
  [1, 2, 3].forEach((n) => {
    const o = { PKT: 12000000, KT: 2750 };
    const q = quote(n, o);
    const floors = Core.computeFloorBreakdown(project, o, n);
    near(floors.reduce((t, f) => t + f.total, 0) + q.sections.find((s) => s.code === 'F').total + q.sections.find((s) => s.code === 'G').total, q.subtotal, 'PA' + n);
    const t15 = floors.filter((f) => f.nhom === 'Tầng 15, 18, 19, 22');
    assert.equal(t15.length, 4);
    near(t15.reduce((t, f) => t + f.parts.PKT, 0), 12000000, 'một gói cho cả nhóm');
  });
});

test('dữ liệu không khai báo PKT: không có dòng phòng kỹ thuật (giữ cấu trúc cũ)', () => {
  const p = JSON.parse(JSON.stringify(project));
  delete p.don_gia.PKT;
  delete p.ty_le_phong_kt; // tỷ lệ phòng kỹ thuật cần mã PKT (validateProject đòi), nên bỏ cùng
  const q = Core.computeQuote(p, {}, 1);
  assert.equal(countRows(q, 'PKT'), 0);
  assert.equal(q.sections[1].blocks[0].rows.length, 6);
  near(q.subtotal, 1695467000, 'PA1');
});

test('SO_LAN_SUA không vào tiền; MEP_CHOT chỉ là ô kiểm: lệch thì cảnh báo, khớp thì không', () => {
  assert.equal(project.don_gia.SO_LAN_SUA.gia_tri, 3);
  near(quote(1, { SO_LAN_SUA: 10 }).subtotal, 1695467000, 'SO_LAN_SUA 10');
  const p = JSON.parse(JSON.stringify(project));
  p.don_gia.MEP_CHOT = { ten: 'Tổng 4 hệ đã chốt', gia_tri: 13000, dvt: 'đ/m² sàn', trang_thai: 'Anh đã nêu' };
  const ok = Core.computeQuote(p, {}, 3);
  assert.equal(ok.mepCheck.ok, true);
  assert.equal(ok.warnings.some((w) => /MEP_CHOT/.test(w)), false);
  near(ok.subtotal, 1277346000, 'MEP_CHOT không đổi tiền');
  const bad = Core.computeQuote(p, { P: 5000 }, 3);
  assert.equal(bad.mepCheck.ok, false);
  assert.equal(bad.mepCheck.diff, 1000);
  assert.ok(bad.warnings.some((w) => /MEP_CHOT/.test(w) && /1\.000/.test(w)), bad.warnings.join(' | '));
  near(Core.computeQuote(p, { P: 5000, MEP_CHOT: 14000 }, 3).subtotal, Core.computeQuote(p, { P: 5000 }, 3).subtotal, 'đổi MEP_CHOT không đổi tiền');
  // dữ liệu thật của DA1 khai báo MEP_CHOT = 13.000: khớp tổng 4 hệ mặc định, không cảnh báo
  const real = Core.computeQuote(project, {}, 3);
  assert.equal(project.don_gia.MEP_CHOT.gia_tri, 13000);
  assert.equal(real.mepCheck.ok, true);
  assert.deepEqual(real.warnings, []);
  // dữ liệu không có MEP_CHOT thì không có ô kiểm
  const noChot = JSON.parse(JSON.stringify(project));
  delete noChot.don_gia.MEP_CHOT;
  assert.equal(Core.computeQuote(noChot, {}, 3).mepCheck, null);
});

function pay3(period, progress, extras, quoteValue) {
  const lich = Core.padSchedule(project.lich_thanh_toan, 6);
  return Core.computePayment(quoteValue === undefined ? quote(3).total : quoteValue, lich, period, progress, extras);
}

test('thanh toán mới: PA3 kỳ 2, 100 %, VO 10.000.000 đã thực hiện 100 % (mốc e)', () => {
  const p = pay3(2, 1, { voValue: 10000000, voDone: 10000000 });
  near(p.values[1], 1287346000, '(1)');
  near(p.values[2], 1277346000 + 10000000, '(2)');
  near(p.values[3], 776407600, '(3)');
  near(p.values[5], 383203800, '(5)');
  near(p.values[8], 1159611400, '(8)');
  near(p.values[9], 383203800, '(9)');
  near(p.values[10], 776407600, '(10)');
  assert.equal(p.checks.overpaid.text, 'Hợp lệ');
  assert.equal(p.checks.milestone.ok, true);
});

test('thanh toán mới: VO 500.000.000 thực hiện 0 → (3) chỉ có phần báo giá, Kiểm 2 theo progress của phần báo giá (mốc R3)', () => {
  const p = pay3(2, 1, { voValue: 500000000, voDone: 0 });
  near(p.values[1], 1777346000, '(1)');
  near(p.values[3], 766407600, '(3)');
  near(p.values[5], 383203800, '(5)');
  near(p.values[10], 766407600, '(10)');
  assert.equal(p.checks.milestone.ok, true);
  assert.equal(p.checks.milestone.text, 'Đạt điều kiện thanh toán');
});

test('thanh toán mới: progress 0,5 và đã thanh toán thực tế đợt 2 = 766.407.600 → (10) âm, Kiểm 5 báo vượt (mốc R4)', () => {
  const p = pay3(2, 0.5, { paidActual: [null, 766407600] });
  assert.equal(p.values[3], 0);
  near(p.values[8], 383203800, '(8)');
  near(p.values[9], 383203800 + 766407600, '(9)');
  near(p.values[10], -766407600, '(10)');
  assert.equal(p.checks.overpaid.ok, false);
  assert.equal(p.checks.overpaid.text, 'ĐÃ THANH TOÁN VƯỢT: 766.407.600');
  assert.equal(p.checks.milestone.ok, false);
  assert.equal(p.installments[1].paidIsDefault, false);
  assert.equal(p.installments[0].paidIsDefault, true);
  assert.equal(p.installments[0].paidActual, 383203800, 'đợt 1 mặc định = giá trị đợt đã qua và đạt mốc');
});

test('thanh toán mới: mặc định (9) chỉ lấy đợt đã qua VÀ đạt mốc; null thì dùng mặc định; số nhập đè thay thế', () => {
  // kỳ 3, progress 0,5: đợt 1 đạt (mốc 0) → mặc định 30 %; đợt 2 (mốc 100 %) không đạt → mặc định 0
  const a = pay3(3, 0.5, {});
  near(a.values[9], 383203800, '(9) mặc định');
  assert.deepEqual(a.installments.map((d) => d.paidActual), [383203800, 0, 0, 0, 0, 0]);
  const b = pay3(3, 0.5, { paidActual: [null, 100000000, undefined, 0] });
  near(b.values[9], 383203800 + 100000000, '(9) đè đợt 2');
  const c = pay3(3, 0.5, { paidActual: [0, 0, 0, 0, 0, 0], voPaidBefore: 7000000 });
  near(c.values[9], 7000000, '(9) = phần phát sinh đã trả');
  assert.throws(() => pay3(2, 1, { paidActual: [null, -1] }), /paidActual\[1\] = -1/);
  assert.throws(() => pay3(2, 1, { paidActual: [null, 'abc'] }), /paidActual\[1\] = "abc"/);
  assert.throws(() => pay3(2, 1, { paidActual: 5 }), /paidActual = 5/);
});

test('mục E: 6 dòng nhập số dương chưa VAT, dấu theo loại, vào (1), (2), (3), KHÔNG vào (7) (số Excel đo thật)', () => {
  const base = pay3(2, 1, {});
  near(base.values[3], 766407600, '(3) nền');
  near(base.values[10], 766407600, '(10) nền');
  assert.equal(base.values[7], 0);
  assert.equal(base.sectionE.net, 0);
  // thưởng 1.000.000 → (7) = 0, (3) = 767.407.600, (10) = 767.407.600
  const b = pay3(2, 1, { sectionE: { bonus: 1000000 } });
  assert.equal(b.values[7], 0);
  near(b.values[3], 767407600, '(3) thưởng');
  near(b.values[10], 767407600, '(10) thưởng');
  near(b.values[1], base.values[1] + 1000000, '(1) gồm mục E');
  near(b.values[2], base.values[2] + 1000000, '(2) gồm mục E');
  // phạt 3.000.000 → (3) = 763.407.600
  const f = pay3(2, 1, { sectionE: { penalty: 3000000 } });
  near(f.values[3], 763407600, '(3) phạt');
  near(f.values[1], base.values[1] - 3000000, '(1) phạt');
  // đủ sáu dòng + thuế: dấu theo loại, giá trị gồm VAT có dấu
  const six = { materialsDeduction: 1000000, ppeDeduction: 200000, bonus: 500000, penalty: 3000000, support: 400000, managementFee: 100000 };
  const e = pay3(2, 1, { sectionE: six, vatRate: 0.08 });
  assert.deepEqual(e.sectionE.lines.map((l) => [l.label, l.sign]), [['Khấu trừ Vật tư phụ', -1], ['Khấu trừ BHLĐ', -1], ['Thưởng', 1], ['Phạt tiến độ, chất lượng', -1], ['Hỗ trợ', 1], ['Phí quản lý', -1]]);
  near(e.sectionE.net, (500000 + 400000) - (1000000 + 200000 + 3000000 + 100000), 'E chưa VAT');
  near(e.sectionE.valueWithVat, -3400000 * 1.08, 'E gồm VAT');
  near(e.values[3], 766407600 + Core.roundVnd(-3400000 * 1.08), '(3) có mục E gồm VAT');
  near(e.values[1], base.values[1] - 3400000 * 1.08, '(1)');
  assert.equal(e.values[7], 0, 'mục E không vào (7)');
  // tên cũ ánh xạ như payment_logic.py: penalties → phạt, bonuses → thưởng, supports → hỗ trợ (cộng dồn với sectionE)
  const old = pay3(2, 1, { penalties: 3000000, bonuses: 1000000, supports: 500000 });
  const neu = pay3(2, 1, { sectionE: { penalty: 3000000, bonus: 1000000, support: 500000 } });
  assert.deepEqual(old.values, neu.values);
  const flat = pay3(2, 1, { penalty: 3000000, bonus: 1000000, support: 500000 });
  assert.deepEqual(flat.values, neu.values);
  const sum = pay3(2, 1, { sectionE: { penalty: 1000000 }, penalties: 2000000 });
  near(sum.values[3], 766407600 - 3000000, 'cộng dồn hai nguồn');
  // làm tròn nửa ra xa số 0 như ROUND của Excel (E âm lẻ nửa đồng)
  const half = pay3(2, 1, { sectionE: { penalty: 5 }, vatRate: 0.1 });
  assert.equal(half.values[3], 766407600 - 6, '−5,5 làm tròn thành −6');
  assert.equal(Core.roundVnd(-2.5), -3);
  assert.equal(Core.roundVnd(2.5), 3);
});

test('dòng (7) là MỘT ô nhập ≥ 0 (nhãn "Khấu trừ khác (tiền phạt, tiện ích, …)"), tên cũ otherDeduction vẫn nhận', () => {
  const p = pay3(2, 1, { otherDeduct: 5000000 });
  assert.equal(p.values[7], 5000000);
  near(p.values[8], 766407600 + 383203800 - 5000000, '(8)');
  assert.equal(p.lines.find((l) => l.no === 7).label, 'Khấu trừ khác (tiền phạt, tiện ích, …)');
  const old = pay3(2, 1, { otherDeduction: 5000000 });
  assert.deepEqual(old.values, p.values);
  assert.deepEqual(pay3(2, 1, { otherDeductions: 5000000 }).values, p.values);
  // (7) không bị thưởng/hỗ trợ trừ bớt
  assert.equal(pay3(2, 1, { otherDeduct: 5000000, sectionE: { bonus: 9000000 } }).values[7], 5000000);
  [['otherDeduct', -1], ['otherDeduct', NaN], ['advanceRepayment', -1], ['voPaidBefore', -1], ['sectionE', 'x'], ['vatRate', 8], ['bonus', 'x'], ['materialsDeduction', 'abc'], ['voValue', 'x']].forEach(([k, v]) => {
    assert.throws(() => pay3(2, 1, { [k]: v }), new RegExp(k), k + ' = ' + String(v));
  });
});

test('Kiểm 6: phát sinh hoặc mục E nhập âm, hoặc % thực hiện phát sinh > 100 % → "LỆCH…" (lõi vẫn tính theo số nhận được)', () => {
  assert.equal(pay3(2, 1, {}).checks.range.text, 'Hợp lệ');
  assert.equal(pay3(2, 1, { voValue: 100, voDone: 100, sectionE: { bonus: 5 } }).checks.range.ok, true);
  const cases = [
    { sectionE: { bonus: -5 } }, { sectionE: { materialsDeduction: -1 } }, { sectionE: { managementFee: -1 } }, { penalties: -3 },
    { voValue: -100 }, { voValue: 100, voDone: -1 }, { voValue: 100, voDone: 200 }
  ];
  cases.forEach((c) => {
    const p = pay3(2, 1, c);
    assert.equal(p.checks.range.ok, false, JSON.stringify(c));
    assert.equal(p.checks.range.text, 'LỆCH: có % thực hiện ngoài 0–100 % hoặc khối lượng, đơn giá, số tiền âm', JSON.stringify(c));
    assert.ok(Number.isFinite(p.values[10]));
  });
  // tính theo đúng số nhận được: thưởng −5 thì giảm (3) 5 đồng
  near(pay3(2, 1, { sectionE: { bonus: -5 } }).values[3], 766407600 - 5, '(3)');
  assert.equal(pay3(2, 1, {}).checks.list.some((c) => c.no === 6), true);
});

test('thanh toán mới: Kiểm 4 (tổng giá trị các đợt − giá trị hợp đồng gốc) và Kiểm 5', () => {
  const ok = pay3(2, 1, {});
  assert.equal(ok.checks.installmentTotal.ok, true);
  assert.equal(ok.checks.installmentTotal.value, 0);
  assert.equal(ok.checks.installmentTotal.text, 'Khớp giá trị hợp đồng');
  const lich = Core.padSchedule(project.lich_thanh_toan, 6);
  lich[2].ty_le = 0.05;
  const GT = quote(3).total;
  const lech = Core.computePayment(GT, lich, 2, 1, {});
  assert.equal(lech.checks.installmentTotal.ok, false);
  near(lech.checks.installmentTotal.value, -GT * 0.05, 'chênh');
  assert.match(lech.checks.installmentTotal.text, /^LỆCH -63\.867\.300/);
  // VO không làm lệch Kiểm 4 (so với phần báo giá, không so với phần phát sinh)
  assert.equal(pay3(2, 1, { voValue: 5e8, voDone: 1e8 }).checks.installmentTotal.ok, true);
  // Kiểm 5: (9) bằng (8) đúng từng đồng thì hợp lệ; vượt 1 đồng thì báo đúng số vượt
  const eq = pay3(2, 0, {});
  assert.equal(eq.values[8], eq.values[9]);
  assert.equal(eq.values[10], 0);
  assert.equal(eq.checks.overpaid.text, 'Hợp lệ');
  const over = pay3(2, 0, { paidActual: [383203801] });
  assert.equal(over.values[10], -1);
  assert.equal(over.checks.overpaid.ok, false);
  assert.equal(over.checks.overpaid.text, 'ĐÃ THANH TOÁN VƯỢT: 1');
  assert.equal(over.checks.list.length, 5);
  assert.deepEqual(over.checks.list.map((c) => c.no), [1, 2, 4, 5, 6]);
});

test('thanh toán: gọi kiểu đối tượng cho cùng kết quả với kiểu tham số; gọi kiểu cũ (không VO) giữ đúng mốc cũ', () => {
  const lich = Core.padSchedule(project.lich_thanh_toan, 6);
  const GT = quote(3).total;
  const extras = { voValue: 10000000, voDone: 4000000, penalty: 1000000, paidActual: [null, 5000000], voPaidBefore: 2000000, retentionRate: 0.05 };
  const a = Core.computePayment(GT, lich, 2, 0.75, extras);
  const b = Core.computePayment(Object.assign({ quoteValue: GT, schedule: lich, period: 2, progress: 0.75 }, extras));
  assert.deepEqual(a.values, b.values);
  assert.deepEqual(a.checks.overpaid, b.checks.overpaid);
  // kiểu cũ
  assert.equal(pay3(1, 0, undefined).values[10], 383203800);
  const x = pay3(2, 1, undefined);
  near(x.values[3], 766407600, '(3)');
  assert.equal(x.voValue, 0);
  assert.equal(x.contractValue, GT);
  near(x.values[2], GT, '(2) khi progress = 100 %');
});

test('công tác phát sinh: computeVariations nhân thuế một lần, kiểm đầu vào chặt', () => {
  const v = Core.computeVariations([
    { name: 'Thêm tầng kỹ thuật', unit: 'm²', qty: 100, price: 100000, progress: 1 },
    { qty: 10, price: 1000000, progress: 0.5 },
    {}
  ], 0.1);
  assert.equal(v.rows.length, 3);
  near(v.value, 20000000, 'chưa VAT');
  near(v.done, 15000000, 'thực hiện chưa VAT');
  near(v.valueWithVat, 22000000, 'gồm VAT');
  near(v.doneWithVat, 16500000, 'thực hiện gồm VAT');
  assert.equal(v.rows[2].amount, 0);
  // đưa thẳng vào thanh toán
  const p = pay3(2, 1, { voValue: v.valueWithVat, voDone: v.doneWithVat });
  near(p.values[3], 766407600 + 16500000, '(3)');
  assert.throws(() => Core.computeVariations([{ qty: -1, price: 1 }], 0.1), /items\[0\]\.qty = -1/);
  assert.throws(() => Core.computeVariations([{ qty: 1, price: 'abc' }], 0.1), /items\[0\]\.price = "abc"/);
  assert.throws(() => Core.computeVariations([{ qty: 1, price: 1, progress: 50 }], 0.1), /items\[0\]\.progress = 50/);
  assert.throws(() => Core.computeVariations([{ qty: 1, price: 1 }], 8), /vatRate = 8/);
  assert.throws(() => Core.computeVariations('x', 0.1), /items/);
  assert.equal(Core.computeVariations([], 0).value, 0);
  assert.equal(Core.computeVariations(undefined, 0).rows.length, 0);
});

test('trạng thái đợt đúng cột Trạng thái của Excel: Chưa đạt mốc / Đã qua / Kỳ này / Chưa đến / rỗng khi đợt trống', () => {
  // kỳ 2, progress 0,5: đợt 1 (mốc 0) đã qua; đợt 2 (mốc 100 %) tới kỳ mà chưa đạt; đợt 3 chưa đến; đợt 4–6 trống
  const a = pay3(2, 0.5, {});
  assert.deepEqual(a.installments.map((d) => d.status), ['Đã qua', 'Chưa đạt mốc', 'Chưa đến', '', '', '']);
  // kỳ 2, progress 100 %: đợt 2 là "Kỳ này"
  const b = pay3(2, 1, {});
  assert.deepEqual(b.installments.map((d) => d.status), ['Đã qua', 'Kỳ này', 'Chưa đến', '', '', '']);
  // kỳ 3, progress 50 %: đợt 2 và 3 đều đã tới kỳ mà chưa đạt mốc
  const c = pay3(3, 0.5, {});
  assert.deepEqual(c.installments.map((d) => d.status), ['Đã qua', 'Chưa đạt mốc', 'Chưa đạt mốc', '', '', '']);
});

test('mặc định thật của dữ liệu: VAT 8 % (đổi được) → ba tổng gồm thuế như Excel', () => {
  const real = require('../data/da1.js');
  assert.equal(real.don_gia.VAT.gia_tri, 0.08);
  const totals = [1, 2, 3].map((k) => Math.round(Core.computeQuote(real, {}, k).total));
  const def = loadScenarios('da1')[0].mong;   // kịch bản mặc định đo trên Excel thật: GOMVAT1..3 (số mới từ 23/12, hầm 17.000 đ/m² và phòng kỹ thuật 30 %)
  assert.deepEqual(totals, [def.GOMVAT1, def.GOMVAT2, def.GOMVAT3]);
  assert.equal(Math.round(Core.computeQuote(real, { VAT: 0.1 }, 3).total), Math.round(def.TONG3 * 1.1));
});

// ---------------------------------------------------------------- chi phí theo gói (mọi phương án): số mặc định thật, đổi số người, nhập sai
// Mặc định thật của dữ liệu DA1 (không qua neutralizeBlockPrices): KT 4.000, KC 1.500, bốn hệ 7.500/7.500/5.000/5.000 = 25.000 đ/m², hầm bằng các tầng khác,
// phòng kỹ thuật hầm +30 %, xử lý xung đột XD và bản vẽ combine CB đã gồm trong giá dựng mô hình (0 đ), gói 4 người × 170.000.000 đ. Số TÍNH TAY (và Excel đã ra cùng số), chưa VAT:
// phương án 1 (25/12/2026) chỉ hầm 16.350 m² và mái 234 m²: 16.584 × (5.500 + 25.000) + 16.584 × 25.000 × 30 % + 2 người × 170.000.000 = 970.192.000
// ba tổng tính tay ghi ở MỘT nơi: kịch bản mặc định du_an/da1_kich_ban.json (công thức tay ở tests/test_calibration.py)
const HAND = loadScenarios('da1')[0].mong;
const HAND_SUBTOTAL = { 1: HAND.TONG1, 2: HAND.TONG2, 3: HAND.TONG3 };
const HAND_WITH_VAT = { 1: HAND.GOMVAT1, 2: HAND.GOMVAT2, 3: HAND.GOMVAT3 };   // × 1,08
const real = structuredClone(require('../data/da1.js'));
const pack = real.chi_phi_goi;
const packSection = (q) => q.sections.find((s) => real.muc.find((m) => m.ma === s.code).loai === Core.SECTION_KIND.PACKAGE);
const realQuote = (option, overrides) => Core.computeQuote(real, overrides, option);
const coordinated = restoreCoordination(structuredClone(real));   // dáng cũ của phương án 1: làm toàn bộ, có phối hợp và trục đứng
const coordinatedQuote = (option, overrides) => Core.computeQuote(coordinated, overrides, option);
const people = (n) => (n === 1 ? 2 : 4);   // số license của phương án

test('phương án chỉ dựng một số khối: hầm và mái có tiền, khối đế và khối tháp ngoài phạm vi, bình quân chia cho diện tích được dựng', () => {
  const q = realQuote(1);
  // B = 16.350 × (25.000 + 4.500) × 1,3; E = 234 × (25.000 + 4.500) × 1,3: bản vẽ combine có ở hầm và mái (25/12/2026), không có mục F trục đứng
  assert.deepEqual(q.sections.filter((s) => s.total > 0).map((s) => [s.code, Math.round(s.total)]), [['A', 91212000], ['B', 627022500], ['E', 8973900], ['G', 340000000]]);
  assert.deepEqual(q.sections.filter((s) => !s.inScope).map((s) => s.code), ['C', 'D', 'F']);
  assert.deepEqual(q.sections[0].blocks.map((b) => b.name), ['Tầng hầm', 'Mái']);
  assert.equal(q.modelArea, 16584);
  assert.ok(Math.abs(q.perM2 - HAND_SUBTOTAL[1] / 16584) < 1e-6);
  const floors = Core.computeFloorBreakdown(real, undefined, 1);
  assert.equal(Math.round(floors.reduce((t, f) => t + f.total, 0)), HAND_SUBTOTAL[1] - 340000000);
  assert.ok(floors.filter((f) => f.khoi === 'Khối đế' || f.khoi === 'Khối tháp').every((f) => f.total === 0));
  // dáng cũ của phương án 1 (làm toàn bộ, có bản vẽ combine và trục đứng) nay chính là phương án 3; bỏ phối hợp thì bớt 4.500 × 80.113,2 + 80.000.000
  assert.equal(Math.round(coordinatedQuote(1).subtotal), HAND_SUBTOTAL[3]);
  assert.equal(Math.round(coordinatedQuote(3).subtotal), HAND_SUBTOTAL[3] - 440509400);
});

test('phương án chỉ dựng một số khối: khối lạ, mảng rỗng, kèm giảm trừ, mã số lượng lạ đều bị nêu', () => {
  const broken = (edit) => { const p = structuredClone(real); edit(p.phuong_an[0]); return Core.validateProject(p).join(' '); };
  assert.match(broken((pa) => { pa.khoi = ['Hầm lạ']; }), /khối "Hầm lạ" không có/);
  assert.match(broken((pa) => { pa.khoi = []; }), /ít nhất một khối/);
  assert.match(broken((pa) => { pa.giam_tru = true; }), /chưa hỗ trợ kèm giảm trừ/);
  assert.match(broken((pa) => { pa.ma_sl_rieng = { XYZ: 'SL_PCPM_1' }; }), /"XYZ" không phải mã số lượng gói/);
});

test('gói: dữ liệu khai đúng một mục loại "goi" và dòng gói đọc mã từ dữ liệu; lõi mở được và không báo lỗi', () => {
  assert.deepEqual(Core.validateProject(real), []);
  assert.equal(real.muc.filter((m) => m.loai === Core.SECTION_KIND.PACKAGE).length, 1);
  assert.equal(pack.dong.length, 1);
  assert.deepEqual(Object.keys(pack.dong[0]), ['ten', 'dvt', 'ma_sl', 'ma_gia']);
  assert.equal(pack.dong[0].dvt, 'người');
  assert.deepEqual(Core.packageCodes(real), [pack.dong[0].ma_sl, pack.dong[0].ma_gia]);
  assert.ok(Core.requiredPriceCodes(real).includes(pack.dong[0].ma_sl) && Core.requiredPriceCodes(real).includes(pack.dong[0].ma_gia));
  assert.equal(real.don_gia[pack.dong[0].ma_sl].gia_tri, 4);
  assert.equal(real.don_gia[pack.dong[0].ma_gia].gia_tri, 170000000);
});

test('gói: mặc định thật ra đúng số tính tay ở ba phương án, chưa VAT và gồm VAT 8 %', () => {
  [1, 2, 3].forEach((n) => {
    const q = realQuote(n);
    assert.equal(Math.round(q.subtotal), HAND_SUBTOTAL[n], 'PA' + n + ' chưa VAT');
    assert.equal(Math.round(q.total), HAND_WITH_VAT[n], 'PA' + n + ' gồm VAT');
    assert.deepEqual(q.warnings, [], 'PA' + n);
  });
  const def = loadScenarios('da1')[0].mong;   // và đúng số đo Excel của kịch bản mặc định
  assert.deepEqual([1, 2, 3].map((n) => Math.round(realQuote(n).subtotal)), [def.TONG1, def.TONG2, def.TONG3]);
});

test('đơn giá XD, CB bằng 0: dòng vẫn hiện ở phương án có phối hợp, 0 đ, XD ghi "đã gồm", CB ghi "chưa tính"; nhập giá > 0 thì hết ghi chú và cộng tiền', () => {
  const rowsOf = (q) => q.sections[1].blocks[0].rows.filter((r) => r.code === 'XD' || r.code === 'CB');
  const leftOut = structuredClone(real);   // dự án chưa tính bản vẽ combine: CB = 0 và mang cờ chua_tinh
  Object.assign(leftOut.don_gia.CB, { gia_tri: 0, chua_tinh: true });
  rowsOf(Core.computeQuote(leftOut, {}, 3)).forEach((r) => assert.deepEqual([r.total, r.note], [0, r.code === 'XD' ? 'Đã gồm trong đơn giá dựng mô hình.' : 'Chưa tính trong giá, báo riêng khi có yêu cầu.']));
  assert.equal(rowsOf(realQuote(3)).length, 2);
  rowsOf(realQuote(3, { XD: 1000, CB: 2000 })).forEach((r) => assert.ok(r.total > 0 && r.note === ''));
  assert.equal(Math.round(realQuote(3, { XD: 1000 }).subtotal), HAND_SUBTOTAL[3] + 80113200);   // 75.138 × 1.000 + 16.584 × 1.000 × 30 %
  // từ 25/12/2026 cả ba phương án có phối hợp (bản vẽ combine): XD > 0 cũng vào phương án 2 (chỉ phần có dựng: 80.113,2 − 7.401 − 5.600 = 67.112,2 m²) và phương án 1 (chỉ hầm, mái: 16.584 × 1,3)
  assert.equal(Math.round(realQuote(2, { XD: 1000 }).subtotal), HAND_SUBTOTAL[2] + 67112200);
  assert.equal(Math.round(realQuote(1, { XD: 1000 }).subtotal), HAND_SUBTOTAL[1] + 21559200);
});

test('truc_dung tách khỏi phoi_hop: phương án 1 có bản vẽ combine trên hầm và mái mà không có trục đứng; phương án 2, 3 có cả hai; không khai truc_dung thì theo phoi_hop', () => {
  assert.deepEqual(real.phuong_an.map((pa) => [pa.phoi_hop, pa.truc_dung]), [[true, false], [true, true], [true, true]]);
  assert.deepEqual([1, 2, 3].map((n) => Core.optionRule(real, n).vertical), [false, true, true]);
  const q1 = realQuote(1);
  q1.sections[1].blocks.forEach((b) => assert.ok(b.rows.some((r) => r.code === 'CB' && r.total === b.area * 4500), b.name));   // mục hầm: dòng CB có tiền
  assert.equal(q1.sections[5].inScope, false, 'mục trục đứng ngoài phạm vi phương án 1');
  assert.equal(realQuote(2).sections[5].total, 80000000);
  assert.equal(realQuote(3).sections[5].total, 80000000);
  // mặt cắt tầng: bản vẽ combine chỉ ở tầng của khối trong phạm vi (b)
  const floors = Core.computeFloorBreakdown(real, undefined, 1);
  assert.ok(floors.filter((f) => f.khoi === 'Khối đế' || f.khoi === 'Khối tháp').every((f) => f.parts.CB === 0 && f.parts.XD === 0));
  assert.equal(Math.round(floors.filter((f) => f.khoi === 'Tầng hầm' || f.khoi === 'Mái').reduce((t, f) => t + f.parts.CB, 0)), 16584 * 4500);
  assert.equal(Math.round(floors.reduce((t, f) => t + f.total, 0) + 340000000), HAND_SUBTOTAL[1]);
  // không khai truc_dung: trục đứng đi cùng phoi_hop; phương án theo khối mà có trục đứng thì bị chặn, nêu đúng lý do
  const implied = structuredClone(real);
  implied.phuong_an.forEach((pa) => { delete pa.truc_dung; });
  assert.throws(() => Core.computeQuote(implied, {}, 1), (e) => e.name === 'LPBaoGiaError' && /phuong_an\[0\].*combine trục đứng/.test(e.message));
  delete implied.phuong_an[0].khoi;
  delete implied.phuong_an[0].ma_sl_rieng;
  assert.deepEqual([1, 2, 3].map((n) => Core.optionRule(implied, n).vertical), [true, true, true]);
  assert.equal(Math.round(Core.computeQuote(implied, {}, 2).subtotal), HAND_SUBTOTAL[2]);
  // truc_dung không phải true/false thì báo đúng trường; mã TD, SL_TD chỉ bắt buộc khi có phương án có trục đứng
  const bad = structuredClone(real);
  bad.phuong_an[2].truc_dung = 'có';
  assert.match(Core.validateProject(bad).join(' '), /phuong_an\[2\].*truc_dung/);
  const noRiser = structuredClone(real);
  noRiser.phuong_an.forEach((pa) => { pa.truc_dung = false; });
  delete noRiser.don_gia.TD;
  delete noRiser.don_gia.SL_TD;
  delete noRiser.lo_trinh;
  assert.deepEqual(Core.validateProject(noRiser), []);
  assert.ok(Core.requiredPriceCodes(noRiser).includes('CB') && !Core.requiredPriceCodes(noRiser).includes('TD'));
});

test('phoi_hop_theo_ty_le: bản vẽ combine của phương án 2 chỉ tính trên phần có dựng, cùng tỷ lệ với cơ điện; phương án 3 tính đủ', () => {
  const drawing = (q) => q.sections.flatMap((s) => s.blocks).flatMap((b) => b.rows).filter((r) => r.code === 'CB').reduce((t, r) => t + r.total, 0);
  assert.equal(Math.round(drawing(realQuote(3))), 75138 * 4500);
  assert.equal(Math.round(drawing(realQuote(3)) - drawing(realQuote(2))), 14802 * 4500 / 2 + 5600 * 4500);   // 33.304.500 + 25.200.000
  assert.equal(Math.round(realQuote(3).subtotal - realQuote(2).subtotal), 325025000 + 58504500);
  const floors = Core.computeFloorBreakdown(real, undefined, 2);
  assert.equal(Math.round(floors.reduce((t, f) => t + f.total, 0) + 80000000 + 680000000), HAND_SUBTOTAL[2]);
  const full = structuredClone(real);
  delete full.phuong_an[1].phoi_hop_theo_ty_le;   // không khai thì tính trên mọi m² như trước
  assert.equal(Math.round(Core.computeQuote(full, {}, 2).subtotal), HAND_SUBTOTAL[2] + 58504500);
  const bad = structuredClone(real);
  bad.phuong_an[2].phoi_hop_theo_ty_le = true;   // phương án không giảm trừ: cờ không đổi gì
  assert.equal(Math.round(Core.computeQuote(bad, {}, 3).subtotal), HAND_SUBTOTAL[3]);
  bad.phuong_an[2].phoi_hop_theo_ty_le = 'có';
  assert.match(Core.validateProject(bad).join(' '), /phuong_an\[2\].*phoi_hop_theo_ty_le/);
});

test('gói: mục gói có ở MỌI phương án (2 license ở phương án 1, 4 ở phương án 2 và 3) × 170.000.000, một dòng không nhân tỷ lệ diện tích, không có mức LOD', () => {
  [1, 2, 3].forEach((n) => {
    const sec = packSection(realQuote(n));
    assert.equal(sec.inScope, true, 'PA' + n);
    const want = people(n) * 170000000;
    assert.equal(sec.total, want, 'PA' + n);
    assert.equal(sec.blocks.length, 1);
    assert.equal(sec.blocks[0].name, pack.ten);
    assert.equal(sec.blocks[0].area, null);
    assert.equal(sec.blocks[0].total, want);
    const row = sec.blocks[0].rows[0];
    assert.deepEqual([row.code, row.name, row.unit, row.qty, row.price, row.ratio, row.total, row.noModelLevel], [pack.dong[0].ma_gia, pack.dong[0].ten, 'người', people(n), 170000000, 1, want, true]);
    assert.equal(row.qtyCode, n === 1 ? 'SL_PCPM_1' : pack.dong[0].ma_sl);
    assert.equal(row.priceCode, pack.dong[0].ma_gia);
  });
  // PA2 giảm trừ phần không dựng nhưng gói không bị nhân tỷ lệ: tổng PA2 − tổng PA3 chỉ khác phần cơ điện, không khác phần gói
  const pa2 = realQuote(2);
  assert.equal(pa2.sections.filter((s) => s.code !== packSection(pa2).code).reduce((t, s) => t + s.total, 0) + 680000000, pa2.subtotal);
});

test('gói: đổi số người chung 4 → 5 thì phương án 2, 3 tăng 170.000.000, phương án 1 đổi theo mã riêng; đổi giá gói thì mọi phương án đổi', () => {
  const sl = pack.dong[0].ma_sl;
  const price = pack.dong[0].ma_gia;
  assert.equal(realQuote(1, { [sl]: 9 }).subtotal, realQuote(1).subtotal);
  assert.equal(Math.round(realQuote(1, { SL_PCPM_1: 3 }).subtotal), HAND_SUBTOTAL[1] + 170000000);
  assert.equal(Math.round(realQuote(1, { [price]: 200000000 }).subtotal), HAND_SUBTOTAL[1] + 2 * 30000000);
  [2, 3].forEach((n) => {
    assert.equal(Math.round(realQuote(n, { [sl]: 5 }).subtotal), HAND_SUBTOTAL[n] + 170000000, 'PA' + n + ' 5 người');
    assert.equal(Math.round(realQuote(n, { [sl]: 0 }).subtotal), HAND_SUBTOTAL[n] - 680000000, 'PA' + n + ' 0 người');
    assert.equal(Math.round(realQuote(n, { [price]: 200000000 }).subtotal), HAND_SUBTOTAL[n] + 4 * 30000000, 'PA' + n + ' giá gói 200 triệu');
    assert.equal(Math.round(realQuote(n, { [sl]: 5 }).total), Math.round((HAND_SUBTOTAL[n] + 170000000) * 1.08), 'PA' + n + ' gồm VAT');
  });
  // số lượng thập phân (2,5 người) vẫn tính: số lượng chỉ cần ≥ 0
  assert.equal(Math.round(realQuote(3, { [sl]: 2.5 }).subtotal), HAND_SUBTOTAL[3] - 1.5 * 170000000);
  // kịch bản Excel đã đo đúng hai ca này: web phải ra cùng số
  const scenarios = loadScenarios('da1').filter((sc) => Object.keys(sc.dat).includes(sl));
  assert.ok(scenarios.length >= 2, 'kịch bản Excel đổi số người');
  scenarios.forEach((sc) => {
    [1, 2, 3].forEach((n) => assert.equal(Math.round(realQuote(n, sc.dat).subtotal), sc.mong['TONG' + n], sc.ten.slice(0, 40) + ' PA' + n));
  });
});

test('gói: số lượng và giá gói sai (âm, chữ, trống, NaN, null, vô cực) thì ném lỗi nêu MÃ và giá trị; số lượng 0 hợp lệ và không cảnh báo', () => {
  [pack.dong[0].ma_sl, pack.dong[0].ma_gia].forEach((code) => {
    [NaN, '', '   ', 'abc', '5 người', -1, -0.5, null, undefined, Infinity, {}, []].forEach((v) => {
      assert.throws(() => realQuote(3, { [code]: v }), (e) => e.name === 'LPBaoGiaError' && e.priceCode === code && e.message.includes(code), code + ' = ' + String(v));
    });
    assert.deepEqual(realQuote(3, { [code]: 0 }).warnings, [], code + ' = 0 không cảnh báo');
    assert.equal(realQuote(3, { [code]: '4' }).subtotal >= 0, true, 'số dạng chuỗi nhận được');
  });
  // hai mã đã có trong don_gia nên KHÔNG bị coi là "mã lạ"
  assert.deepEqual(realQuote(3, { [pack.dong[0].ma_sl]: 5 }).warnings, []);
});

test('gói: dự án không khai (mau, mau2) không có mục gói và cho đúng số như trước', () => {
  [['mau', require('../data/mau.js')], ['mau2', require('../data/mau2.js')]].forEach(([code, p]) => {
    assert.equal(p.chi_phi_goi, undefined, code);
    assert.equal(Core.packagesOf(p), null);
    assert.deepEqual(Core.packageCodes(p), []);
    Core.computeAllOptions(p).forEach((q) => {
      assert.equal(q.sections.some((s) => p.muc.find((m) => m.ma === s.code).loai === Core.SECTION_KIND.PACKAGE), false, code);
    });
  });
  assert.deepEqual(Core.computeAllOptions(require('../data/mau2.js')).map((q) => q.subtotal), [7840000, 9780000]);
});

test('gói: dữ liệu khai sai khuôn thì validateProject nêu đúng chỗ (thiếu mục, thiếu khối, mã không có, mã tỷ lệ, không có dòng)', () => {
  const messages = (mutate) => { const p = JSON.parse(JSON.stringify(real)); mutate(p); return Core.validateProject(p).join(' | '); };
  assert.match(messages((p) => { delete p.chi_phi_goi; }), /muc G loại "goi" nhưng thiếu "chi_phi_goi"/);
  assert.match(messages((p) => { p.muc = p.muc.filter((m) => m.loai !== 'goi'); }), /chi_phi_goi: dữ liệu không có mục loại "goi"/);
  assert.match(messages((p) => { p.muc.push({ ma: 'H', loai: 'goi', ten: 'Mục gói thứ hai' }); }), /chỉ được một mục loại "goi"/);
  assert.match(messages((p) => { p.chi_phi_goi.dong[0].ma_sl = 'KHONG_CO'; }), /chi_phi_goi\.dong\[0\]\.ma_sl: mã đơn giá "KHONG_CO" không có trong don_gia/);
  assert.match(messages((p) => { p.chi_phi_goi.dong[0].ma_gia = 'VAT'; }), /ma_gia: "VAT" là mã tỷ lệ/);
  assert.match(messages((p) => { p.chi_phi_goi.dong = []; }), /chi_phi_goi\.dong phải là mảng có ít nhất một dòng/);
  assert.match(messages((p) => { p.chi_phi_goi.dong[0].dvt = 5; }), /chi_phi_goi\.dong\[0\]: cần \{ten, dvt, ma_sl, ma_gia\}/);
  assert.match(messages((p) => { p.chi_phi_goi.ten = ''; }), /chi_phi_goi: thiếu "ten"/);
  assert.match(messages((p) => { p.chi_phi_goi = []; }), /"chi_phi_goi" nếu có phải là đối tượng/);
  assert.throws(() => Core.computeQuote(Object.assign(JSON.parse(JSON.stringify(real)), { chi_phi_goi: { ten: 'x', dong: [] } }), {}, 1), /chi_phi_goi/);
});
