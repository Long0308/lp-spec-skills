'use strict';
// Kiểm kho trạng thái: chuỗi thao tác đổi giá, đổi phương án, đổi kỳ... đúng như giao diện gọi.
// Chạy: node --test web/core/
const test = require('node:test');
const assert = require('node:assert/strict');

const Core = require('./bao-gia-core.js');
const Store = require('./bao-gia-store.js');
const { neutralizeBlockPrices, loadScenarios } = require('./test-helpers.js');
const project = structuredClone(require('../data/da1.js'));
project.don_gia.VAT.gia_tri = 0; // mốc của bộ test tính ở thuế 0 %; mặc định thật (8 %) có test riêng
neutralizeBlockPrices(project); // và ở đơn giá hầm = đơn giá chung, phòng kỹ thuật 0 % (mốc Excel 22/12); mặc định thật mới có test riêng

function near(actual, expected, label) {
  assert.ok(Math.abs(actual - expected) < 1, `${label || ''}: ${actual} lệch ${expected}`);
}

test('kho mới: phương án 1, kỳ 1, thực hiện 0 %, đơn giá = mặc định, lịch 6 đợt', () => {
  const s = Store.createStore(project);
  const st = s.getState();
  assert.equal(st.option, 1);
  assert.equal(st.period, 1);
  assert.equal(st.progress, 0);
  assert.equal(st.schedule.length, 6);
  assert.deepEqual(st.prices, Core.defaultPrices(project));
  assert.deepEqual(s.changedPrices(), []);
  near(s.getResult().quote.subtotal, 1695467000, 'PA1');
  assert.equal(s.getResult().lastPeriod, 3);
  assert.equal(s.getResult().paymentError, '');
});

test('chuỗi thao tác: đổi giá → đổi phương án → đổi kỳ → kéo % thực hiện', () => {
  const s = Store.createStore(project);
  const seen = [];
  s.subscribe((r) => seen.push(r.type));

  assert.equal(s.setPrice('KT', 3000), true);
  assert.equal(s.setPrice('P', '5000'), true);
  assert.equal(s.setPrice('P_HAM', '5000'), true); // mốc 22/12: một đơn giá cho mọi khối, nên đổi P thì đổi cả P_HAM
  near(s.getResult().quote.subtotal, 1808174000, 'PA1 sau đổi giá');
  assert.deepEqual(s.changedPrices().sort(), ['KT', 'P', 'P_HAM']);

  assert.equal(s.setOption(2), true);
  near(s.getResult().quote.subtotal, 1146439000, 'PA2');
  assert.equal(s.setOption(3), true);
  near(s.getResult().quote.subtotal, 1390053000, 'PA3');

  assert.equal(s.setPrice('VAT', 0.08), true, 'kho nhận VAT dạng tỷ lệ');
  near(s.getResult().quote.total, 1390053000 * 1.08, 'PA3 sau thuế');
  assert.equal(s.getResult().quote.vatRate, 0.08);

  s.setPrice('VAT', 0);
  s.resetPrices();
  near(s.getResult().quote.subtotal, 1277346000, 'PA3 sau Về mặc định');

  assert.equal(s.setPeriod(2), true);
  assert.equal(s.setProgress(0), false, 'mặc định đã là 0 %, không đổi thì không báo');
  let pay = s.getResult().payment;
  assert.equal(pay.values[3], 0);
  assert.equal(pay.values[10], 0);
  assert.equal(pay.checks.milestone.ok, false);

  s.setProgress(1);
  pay = s.getResult().payment;
  near(pay.values[3], 1277346000 * 0.6, '(3) kỳ 2 thực hiện 100 %');
  assert.equal(pay.checks.milestone.text, 'Đạt điều kiện thanh toán');
  assert.ok(seen.includes('price') && seen.includes('option') && seen.includes('period') && seen.includes('progress'));
});

test('VAT: kho chỉ nhận tỷ lệ; 0,01 là 1 % (PA3 thuế 12.773.460), số 8 bị từ chối và không đổi gì', () => {
  const s = Store.createStore(project);
  s.setOption(3);
  assert.equal(s.setPrice('VAT', 0.01), true);
  near(s.getResult().quote.vat, 12773460, 'thuế PA3');
  assert.equal(s.getResult().quote.vatRate, 0.01);
  assert.throws(() => s.setPrice('VAT', 8), (e) => e.name === 'LPBaoGiaError' && /VAT = 8/.test(e.message));
  assert.equal(s.getState().prices.VAT, 0.01, 'giữ nguyên giá trị hợp lệ cuối');
  assert.throws(() => s.setPrices({ KT: 3500, VAT: 8 }), /VAT = 8/);
  assert.equal(s.getState().prices.KT, 2500, 'setPrices nguyên tử: một giá sai thì không đổi giá nào');
  assert.throws(() => s.setPrice('K_THUE', 50), /K_THUE = 50/);
});

test('sửa lịch đợt: tỷ lệ, mốc, loại → hai phép kiểm đổi theo', () => {
  const s = Store.createStore(project);
  s.setOption(1);
  s.setPeriod(3);
  s.setProgress(1);
  assert.equal(s.getResult().payment.checks.sum.text, 'Đủ 100 %');
  s.setScheduleField(2, 'ty_le', 0.05);
  s.setExtra('otherDeduction', 5000000);
  const pay = s.getResult().payment;
  near(pay.values[10], 79773350, '(10)');
  assert.equal(pay.checks.sum.text, 'CHƯA ĐỦ 100 %');
  s.setScheduleField(2, 'nguong_thuc_hien', 1);
  s.setProgress(0.9);
  assert.equal(s.getResult().payment.checks.milestone.ok, false);
  assert.throws(() => s.setScheduleField(0, 'loai', 'Sai loại'), /schedule\[0\]\.loai = "Sai loại"/);
  assert.throws(() => s.setScheduleField(0, 'ty_le', 30), /schedule\[0\]\.ty_le = 30/);
  assert.throws(() => s.setScheduleField(0, 'ty_le', 'abc'), /schedule\[0\]\.ty_le/);
  assert.throws(() => s.setScheduleField(0, 'khong_co', 1), /khong_co/);
  assert.equal(s.setScheduleField(0, 'loai', 'Thanh toán'), true);
  assert.equal(s.resetSchedule(), true);
  assert.equal(s.getResult().payment.checks.sum.text, 'Đủ 100 %');
});

test('kỳ chỉ nhận trong lịch có tỷ lệ; sửa lịch làm kỳ vượt đợt cuối thì kỳ được kéo về; lịch rỗng thì thanh toán null + lý do', () => {
  const s = Store.createStore(project);
  assert.equal(s.setPeriod(4), false, 'đợt 4 chưa có tỷ lệ');
  assert.equal(s.setPeriod(3), true);
  assert.equal(s.setScheduleField(3, 'ty_le', 0.1), true);
  assert.equal(s.getResult().lastPeriod, 4);
  assert.equal(s.setPeriod(4), true);
  // đưa đợt 4 về 0: kỳ 4 không còn hợp lệ, kho kéo về kỳ 3
  s.setScheduleField(3, 'ty_le', 0);
  assert.equal(s.getState().period, 3);
  assert.ok(s.getResult().payment);
  // xóa hết tỷ lệ: không lập được thanh toán nhưng báo giá vẫn tính, và không ném lỗi ra giao diện
  [0, 1, 2].forEach((i) => s.setScheduleField(i, 'ty_le', 0));
  const r = s.getResult();
  assert.equal(r.payment, null);
  assert.match(r.paymentError, /chưa có đợt nào có tỷ lệ/);
  assert.equal(r.lastPeriod, 0);
  near(r.quote.subtotal, 1695467000, 'báo giá vẫn tính');
});

test('đầu vào sai: đơn giá ném lỗi nêu mã, phần còn lại bị từ chối (false), trạng thái giữ nguyên', () => {
  const s = Store.createStore(project);
  assert.equal(s.setOption(7), false);
  assert.throws(() => s.setPrice('KHONG_CO', 5), /KHONG_CO = 5/);
  assert.throws(() => s.setPrice('KT', 'abc'), /Đơn giá KT = "abc"/);
  assert.throws(() => s.setPrice('KT', ''), /Đơn giá KT = ""/);
  assert.throws(() => s.setPrice('KT', -50), /Đơn giá KT = -50: không được âm/);
  assert.throws(() => s.setPrice('KT', NaN), /Đơn giá KT = NaN/);
  assert.equal(s.setPeriod(0), false);
  assert.equal(s.setPeriod(7), false);
  assert.equal(s.setProgress('x'), false);
  assert.equal(s.setExtra('khong_co', 1), false);
  assert.equal(s.selectFloor('Tầng 99'), false);
  assert.equal(s.getState().option, 1);
  assert.equal(s.getState().prices.KT, 2500);
  s.setProgress(5);
  assert.equal(s.getState().progress, 1, 'kho kẹp % thực hiện ở 100 % (thanh kéo); lõi thì ném lỗi');
  assert.throws(() => Core.computePayment(1e9, s.getState().schedule, 1, 5), /progress = 5/);
});

test('hai kho độc lập: đổi bản này không đổi bản kia', () => {
  const a = Store.createStore(project);
  const b = Store.createStore(project);
  a.setOption(2);
  a.setPrice('KT', 9999);
  assert.equal(b.getState().option, 1);
  assert.equal(b.getState().prices.KT, 2500);
  near(b.getResult().quote.subtotal, 1695467000, 'bản B');
  assert.notEqual(a.getResult().quote.subtotal, b.getResult().quote.subtotal);
});

test('chọn tầng và mở/đóng bảng', () => {
  const s = Store.createStore(project);
  assert.equal(s.selectFloor('Tầng 8'), true);
  assert.equal(s.getState().selectedFloor, 'Tầng 8');
  assert.equal(s.selectFloor(null), true);
  assert.equal(s.toggleOpen('A'), true);
  assert.equal(s.toggleOpen('A'), false);
  assert.equal(s.setAllOpen(true), true);
  assert.equal(s.getRawState().open['D|Tầng 15, 18, 19, 22'], true);
  assert.equal(s.setAllOpen(false), true);
});

test('lưu rồi nạp lại bộ thông số cho ra đúng kết quả cũ; VAT lưu dạng tỷ lệ', () => {
  const a = Store.createStore(project);
  a.setOption(2);
  a.setPrice('KT', 3000);
  a.setPrice('K_THUE', 0.4);
  a.setPrice('VAT', 0.08);
  a.setPeriod(2);
  a.setProgress(0.75);
  a.setScheduleField(1, 'ty_le', 0.55);
  a.setExtra('retentionRate', 0.05);
  const json = JSON.parse(JSON.stringify(a.exportParams({ savedAt: '2026-12-22T00:00:00.000Z' })));
  assert.equal(json.schema, 'lp-bao-gia/thong-so/4');
  assert.equal(json.schema, Store.SCHEMA);
  assert.equal(json.du_an, 'da1');
  assert.equal(json.don_gia.VAT.gia_tri, 0.08, 'tệp lưu tỷ lệ, không lưu 8');
  assert.equal(json.don_gia.KT.da_doi, true);
  assert.equal(json.don_gia.KC.da_doi, false);
  assert.equal(json.tong_hop.length, 3);

  const b = Store.createStore(project);
  const r = b.importParams(json);
  assert.equal(r.ok, true);
  assert.deepEqual(b.getState(), a.getState());
  near(b.getResult().quote.total, a.getResult().quote.total, 'tổng sau nạp');
  near(b.getResult().payment.values[10], a.getResult().payment.values[10], '(10) sau nạp');

  assert.equal(b.importParams({ schema: 'x' }).ok, false);
  assert.equal(b.importParams({ schema: Store.SCHEMA, du_an: 'khac' }).ok, false);
  assert.equal(b.importParams(null).ok, false);
});

test('nạp tệp cũ có VAT > 1 (lưu theo %): báo lỗi rõ kèm cách sửa, không đoán, không đổi gì', () => {
  const a = Store.createStore(project);
  a.setPrice('KT', 2800);
  const old = JSON.parse(JSON.stringify(a.exportParams({})));
  old.schema = Store.SCHEMA_V1;
  old.don_gia.VAT.gia_tri = 8;
  const b = Store.createStore(project);
  const before = JSON.stringify(b.getState());
  const r = b.importParams(old);
  assert.equal(r.ok, false);
  assert.equal(r.errors.length, 1);
  assert.match(r.errors[0], /Đơn giá VAT = 8/);
  assert.match(r.errors[0], /sửa 8 thành 0\.08/);
  assert.equal(JSON.stringify(b.getState()), before, 'không đổi gì khi tệp có lỗi (kể cả KT 2800 trong cùng tệp)');
  // tệp khuôn cũ nhưng VAT hợp lệ (0 hoặc tỷ lệ) vẫn nạp được
  old.don_gia.VAT.gia_tri = 0.08;
  assert.equal(b.importParams(old).ok, true);
  assert.equal(b.getState().prices.VAT, 0.08);
  assert.equal(b.getState().prices.KT, 2800);
});

test('nạp tệp có nhiều lỗi: trả đủ mọi lỗi một lượt', () => {
  const b = Store.createStore(project);
  const bad = b.exportParams({});
  bad.don_gia.KT.gia_tri = -3;
  bad.don_gia.VAT.gia_tri = 1.5;
  bad.thanh_toan.thuc_hien = 2;
  bad.thanh_toan.ky = 9;
  bad.thanh_toan.lich[0].loai = 'Khác';
  const r = b.importParams(bad);
  assert.equal(r.ok, false);
  assert.ok(r.errors.length >= 4, r.errors.join(' | '));
  assert.ok(r.errors.some((e) => /Đơn giá KT = -3/.test(e)));
  assert.ok(r.errors.some((e) => /Đơn giá VAT = 1\.5/.test(e)));
  assert.ok(r.errors.some((e) => /thuc_hien/.test(e)));
  assert.ok(r.errors.some((e) => /schedule\[0\]\.loai/.test(e)));
});

test('setPrices báo thay đổi đúng một lần; mã lạ hoặc giá sai thì ném lỗi, không đổi gì', () => {
  const s = Store.createStore(project);
  let n = 0;
  s.subscribe(() => { n += 1; });
  assert.equal(s.setPrices({ KT: 3100, KC: 1600 }), true);
  assert.equal(n, 1);
  assert.equal(s.setPrices({ KT: 3100 }), false);
  assert.equal(n, 1);
  assert.throws(() => s.setPrices({ KT: 3200, ZZZ: 1 }), /ZZZ/);
  assert.equal(s.getState().prices.KT, 3100);
  assert.equal(n, 1);
});

test('kho từ chối dự án sai khuôn', () => {
  assert.throws(() => Store.createStore({ ma: 'x' }), /không hợp lệ/);
});

test('giá trị khởi tạo do nơi nhúng truyền vào: đơn giá sai thì ném lỗi, phương án/kỳ/% sai thì giữ mặc định', () => {
  const s = Store.createStore(project, { prices: { KT: 3000, VAT: 0.08 }, option: 2, period: 2, progress: 0.5 });
  const st = s.getState();
  assert.equal(st.prices.KT, 3000);
  assert.equal(st.prices.KC, 1500);
  assert.equal(st.prices.VAT, 0.08);
  assert.equal(st.option, 2);
  assert.equal(st.period, 2);
  assert.equal(st.progress, 0.5);
  assert.throws(() => Store.createStore(project, { prices: { KT: 'abc' } }), /Đơn giá KT/);
  assert.throws(() => Store.createStore(project, { prices: { VAT: 8 } }), /VAT = 8/);
  assert.throws(() => Store.createStore(project, { prices: { ZZZ: 1 } }), /ZZZ/);
  const bad = Store.createStore(project, { option: 9, period: 99, progress: 'x' });
  assert.equal(bad.getState().option, 1);
  assert.equal(bad.getState().period, 1);
  assert.equal(bad.getState().progress, 0);
});

// ======================================================================== T08

test('PKT qua kho: gõ 12.000.000 → mỗi phương án +276.000.000 và có 23 dòng phòng kỹ thuật', () => {
  const s = Store.createStore(project);
  assert.equal(s.setPrice('PKT', 12000000), true);
  const r = s.getResult();
  near(r.quotes[0].subtotal, 1971467000, 'PA1');
  near(r.quotes[1].subtotal, 1317133000, 'PA2');
  near(r.quotes[2].subtotal, 1553346000, 'PA3');
  assert.deepEqual(s.changedPrices(), ['PKT']);
  assert.throws(() => s.setPrice('PKT', -1), /Đơn giá PKT = -1/);
  assert.throws(() => s.setPrice('PKT', 'abc'), /Đơn giá PKT = "abc"/);
});

test('phát sinh (VO): nhập chưa VAT, kho đưa vào thanh toán đã nhân thuế một lần', () => {
  const s = Store.createStore(project);
  s.setOption(3);
  s.setPeriod(2);
  s.setProgress(1);
  s.setPrice('VAT', 0.1);
  s.setVariation(0, 'name', 'Mô hình thêm hầm B4');
  s.setVariation(0, 'unit', 'm²');
  s.setVariation(0, 'qty', 100);
  s.setVariation(0, 'price', 100000);
  s.setVariation(0, 'progress', 1);
  s.setVariation(1, 'qty', 10);
  s.setVariation(1, 'price', 1000000);
  s.setVariation(1, 'progress', 0.5);
  const r = s.getResult();
  near(r.variations.value, 20000000, 'VO chưa VAT');
  near(r.variations.valueWithVat, 22000000, 'VO gồm VAT');
  near(r.variations.doneWithVat, 16500000, 'VO đã thực hiện gồm VAT');
  const gt = r.quote.total;
  near(r.payment.values[1], gt + 22000000, '(1)');
  near(r.payment.values[3], Core.roundVnd(gt * 0.6) + 16500000, '(3)');
  assert.equal(r.payment.voValue, r.variations.valueWithVat);
  assert.equal(s.getState().variations[0].name, 'Mô hình thêm hầm B4');
  // đầu vào sai ném lỗi nêu ô và giá trị, không đổi gì
  assert.throws(() => s.setVariation(0, 'qty', -5), /variations\[0\]\.qty = -5/);
  assert.throws(() => s.setVariation(0, 'price', 'abc'), /variations\[0\]\.price = "abc"/);
  assert.throws(() => s.setVariation(2, 'progress', 50), /variations\[2\]\.progress = 50/);
  assert.throws(() => s.setVariation(0, 'khong_co', 1), /khong_co/);
  assert.equal(s.setVariation(9, 'qty', 1), false);
  assert.equal(s.getState().variations[0].qty, 100);
});

test('đã thanh toán thực tế: đè từng đợt, null/rỗng trả về mặc định, nút về mặc định trả hết (mốc R4)', () => {
  const s = Store.createStore(project);
  s.setOption(3);
  s.setPeriod(2);
  s.setProgress(0.5);
  assert.equal(s.setPaidActual(1, 766407600), true);
  let p = s.getResult().payment;
  near(p.values[10], -766407600, '(10)');
  assert.equal(p.checks.overpaid.text, 'ĐÃ THANH TOÁN VƯỢT: 766.407.600');
  assert.deepEqual(s.getState().paidActual, [null, 766407600, null, null, null, null]);
  assert.equal(s.setPaidActual(1, ''), true, 'rỗng = về mặc định');
  assert.equal(s.getState().paidActual[1], null);
  assert.equal(s.setPaidActual(1, null), false);
  s.setPaidActual(0, 0);
  s.setPaidActual(1, 123);
  assert.equal(s.resetPaidActual(), true);
  assert.deepEqual(s.getState().paidActual, [null, null, null, null, null, null]);
  assert.equal(s.resetPaidActual(), false);
  p = s.getResult().payment;
  near(p.values[9], 383203800, '(9) mặc định');
  assert.throws(() => s.setPaidActual(0, -5), /paidActual\[0\] = -5/);
  assert.throws(() => s.setPaidActual(0, 'abc'), /paidActual\[0\] = "abc"/);
  assert.equal(s.setPaidActual(9, 1), false);
});

test('mục E (6 dòng) và các khoản nhập thêm: vào (1), (2), (3); (7) là MỘT ô; tên cũ ánh xạ vào mục E', () => {
  const s = Store.createStore(project);
  s.setOption(3);
  s.setPeriod(2);
  s.setProgress(1);
  const base = s.getResult().payment.values;
  assert.equal(s.setSectionE('bonus', 1000000), true);
  let p = s.getResult().payment;
  near(p.values[3], 767407600, '(3) thưởng 1 triệu');
  near(p.values[10], 767407600, '(10)');
  assert.equal(p.values[7], 0, 'thưởng không vào (7)');
  s.setSectionE('bonus', 0);
  s.setSectionE('penalty', 3000000);
  near(s.getResult().payment.values[3], 763407600, '(3) phạt 3 triệu');
  s.setSectionE('penalty', 0);
  // tên cũ → dòng mục E
  assert.equal(s.setExtra('penalty', 3000000), true);
  assert.equal(s.getState().sectionE.penalty, 3000000);
  assert.equal(s.setExtra('bonuses', 1000000), true);
  assert.equal(s.getState().sectionE.bonus, 1000000);
  assert.equal(s.setExtra('supports', 500000), true);
  assert.equal(s.getState().sectionE.support, 500000);
  assert.equal(s.setExtra('penalties', 0), true);
  s.setExtra('bonus', 0);
  s.setExtra('support', 0);
  assert.deepEqual(s.getState().sectionE, { materialsDeduction: 0, ppeDeduction: 0, bonus: 0, penalty: 0, support: 0, managementFee: 0 });
  // (7) MỘT ô, tên cũ otherDeduction vẫn nhận
  assert.equal(s.setExtra('otherDeduct', 2000000), true);
  assert.equal(s.setExtra('otherDeduction', 4000000), true);
  assert.equal(s.getState().extras.otherDeduct, 4000000);
  p = s.getResult().payment;
  assert.equal(p.values[7], 4000000);
  near(p.values[8], base[8] - 4000000, '(8)');
  s.setExtra('voPaidBefore', 7000000);
  near(s.getResult().payment.values[9], 383203800 + 7000000, '(9) gồm phát sinh và mục E đã trả');
  assert.equal(s.setExtra('khong_co', 1), false);
  s.setSectionE('penalty', 7);
  assert.equal(s.setExtra('penalty', -5), true, 'ô nhập cũ kẹp số âm về 0');
  assert.equal(s.getState().sectionE.penalty, 0);
  // mục E nhập sai: ném lỗi nêu dòng và giá trị (Kiểm 6)
  assert.throws(() => s.setSectionE('bonus', -5), /sectionE\.bonus = -5/);
  assert.throws(() => s.setSectionE('bonus', 'abc'), /sectionE\.bonus = "abc"/);
  assert.throws(() => s.setSectionE('khong_co', 5), /sectionE = "khong_co"/);
  // VAT của báo giá áp cho mục E
  s.setPrice('VAT', 0.1);
  s.setSectionE('penalty', 1000000);
  const q = s.getResult();
  near(q.payment.sectionE.valueWithVat, -1100000, 'E gồm VAT');
  // T46: Kiểm 6 mở rộng như Excel — đã trả 7 triệu cho phát sinh và mục E trong khi giá trị của chúng không dương thì báo LỆCH
  assert.equal(q.payment.checks.range.ok, false);
  assert.match(q.payment.checks.range.text, /đã trả cho phát sinh vượt giá trị phát sinh/);
  s.setExtra('voPaidBefore', 0);
  assert.equal(s.getResult().payment.checks.range.ok, true);
});

test('lưu/nạp: phát sinh, mục E, (7), đã thanh toán thực tế khôi phục đúng; tệp khuôn 3 và 2 vẫn nạp được', () => {
  const a = Store.createStore(project);
  a.setOption(3);
  a.setPeriod(2);
  a.setProgress(0.5);
  a.setPrice('PKT', 12000000);
  a.setVariation(0, 'name', 'Phát sinh 1');
  a.setVariation(0, 'qty', 5);
  a.setVariation(0, 'price', 2000000);
  a.setVariation(0, 'progress', 0.4);
  a.setPaidActual(1, 100000000);
  a.setSectionE('penalty', 1000000);
  a.setSectionE('bonus', 250000);
  a.setSectionE('managementFee', 80000);
  a.setSectionE('materialsDeduction', 120000);
  a.setExtra('otherDeduct', 330000);
  a.setExtra('voPaidBefore', 3000000);
  const json = JSON.parse(JSON.stringify(a.exportParams({ savedAt: '2026-12-22T00:00:00.000Z' })));
  assert.equal(json.schema, 'lp-bao-gia/thong-so/4');
  assert.deepEqual(json.thanh_toan.da_thanh_toan_thuc_te, [null, 100000000, null, null, null, null]);
  assert.equal(json.thanh_toan.phat_sinh[0].dien_giai, 'Phát sinh 1');
  assert.deepEqual(json.thanh_toan.muc_e, { khau_tru_vat_tu_phu: 120000, khau_tru_bhld: 0, thuong: 250000, phat: 1000000, ho_tro: 0, phi_quan_ly: 80000 });
  assert.equal(json.thanh_toan.khau_tru_khac, 330000);
  assert.equal('phat' in json.thanh_toan, false, 'khuôn 4 không còn ba ô phạt/thưởng/hỗ trợ riêng');
  const b = Store.createStore(project);
  const r = b.importParams(json);
  assert.deepEqual(r, { ok: true, errors: [] });
  assert.deepEqual(b.getState(), a.getState());
  assert.deepEqual(b.getResult().payment.values, a.getResult().payment.values);
  // tệp khuôn 3: phạt, thưởng, hỗ trợ là ba ô riêng → ánh xạ vào mục E; khau_tru_khac vẫn là (7)
  const v3 = JSON.parse(JSON.stringify(json));
  v3.schema = Store.SCHEMA_V3;
  delete v3.thanh_toan.muc_e;
  Object.assign(v3.thanh_toan, { phat: 1000000, thuong: 250000, ho_tro: 40000 });
  const c3 = Store.createStore(project);
  assert.equal(c3.importParams(v3).ok, true);
  assert.deepEqual(c3.getState().sectionE, { materialsDeduction: 0, ppeDeduction: 0, bonus: 250000, penalty: 1000000, support: 40000, managementFee: 0 });
  assert.equal(c3.getState().extras.otherDeduct, 330000);
  // tệp khuôn 2: không có các trường mới thì dùng mặc định
  const old = JSON.parse(JSON.stringify(json));
  old.schema = Store.SCHEMA_V2;
  ['muc_e', 'da_tt_phat_sinh_ky_truoc', 'da_thanh_toan_thuc_te', 'phat_sinh'].forEach((k) => { delete old.thanh_toan[k]; });
  const c = Store.createStore(project);
  assert.equal(c.importParams(old).ok, true);
  assert.deepEqual(c.getState().paidActual, [null, null, null, null, null, null]);
  assert.equal(c.getState().variations[0].qty, 0);
  assert.equal(c.getState().sectionE.penalty, 0);
  // tệp sai: báo đủ lỗi, không đổi gì
  const bad = JSON.parse(JSON.stringify(json));
  bad.thanh_toan.da_thanh_toan_thuc_te = [null, -5];
  bad.thanh_toan.phat_sinh[0].thuc_hien = 3;
  bad.thanh_toan.muc_e.thuong = -1;
  bad.thanh_toan.khau_tru_khac = 'x';
  const d = Store.createStore(project);
  const before = JSON.stringify(d.getState());
  const res = d.importParams(bad);
  assert.equal(res.ok, false);
  assert.ok(res.errors.length >= 4, res.errors.join(' | '));
  assert.ok(res.errors.some((x) => /muc_e\.thuong = -1/.test(x)));
  assert.equal(JSON.stringify(d.getState()), before);
});

// ---------------------------------------------------------------- chi phí theo gói qua kho (mặc định thật của dữ liệu, không qua neutralizeBlockPrices)
test('gói qua kho: đổi số người 4 → 5 thì phương án 2, 3 +170.000.000 (phương án 1 có số license riêng); nhập sai bị chặn và không đổi gì; lưu rồi nạp lại giữ số người', () => {
  const real = structuredClone(require('../data/da1.js'));
  const sl = real.chi_phi_goi.dong[0].ma_sl;
  const price = real.chi_phi_goi.dong[0].ma_gia;
  const s = Store.createStore(real);
  const before = s.getResult().quotes.map((q) => Math.round(q.subtotal));
  const hand = loadScenarios('da1')[0].mong;
  assert.deepEqual(before, [hand.TONG1, hand.TONG2, hand.TONG3]);
  const plusOne = before.map((v, i) => v + (i === 0 ? 0 : 170000000));
  assert.equal(s.setPrice(sl, 5), true);
  assert.deepEqual(s.getResult().quotes.map((q) => Math.round(q.subtotal)), plusOne);
  assert.deepEqual(s.changedPrices(), [sl]);
  // gõ sai (âm, chữ, trống, NaN): kho ném lỗi nêu mã và giữ số cũ
  [-1, 'abc', '', NaN, null].forEach((v) => {
    [sl, price].forEach((code) => {
      const was = s.getRawState().prices[code];
      assert.throws(() => s.setPrice(code, v), new RegExp(code), code + ' = ' + String(v));
      assert.equal(s.getRawState().prices[code], was);
    });
  });
  assert.throws(() => s.setPrices({ [sl]: 6, [price]: -1 }), new RegExp(price));
  assert.equal(s.getRawState().prices[sl], 5, 'setPrices kiểm hết rồi mới ghi');
  // lưu rồi nạp lại
  const saved = s.exportParams({ savedAt: null });
  assert.equal(saved.don_gia[sl].gia_tri, 5);
  assert.equal(saved.don_gia[sl].da_doi, true);
  const again = Store.createStore(real);
  assert.equal(again.importParams(saved).ok, true);
  assert.equal(again.getRawState().prices[sl], 5);
  assert.deepEqual(again.getResult().quotes.map((q) => Math.round(q.subtotal)), plusOne);
  // về mặc định
  s.resetPrices();
  assert.deepEqual(s.getResult().quotes.map((q) => Math.round(q.subtotal)), before);
});
