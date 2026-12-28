'use strict';
// Kiểm phần lộ trình của kho trạng thái (bao-gia-store.js): ô nhập, kết quả do lõi tính, lưu/nạp .json, về mặc định.
// Số đối chứng với Excel thật nằm ở web/tests-trinh-duyet/chong_excel_lo_trinh.js (đọc du_an/*_kich_ban.json).
// Chạy: node --test web/core/bao-gia-store-roadmap.test.js
const test = require('node:test');
const assert = require('node:assert/strict');

const Core = require('./bao-gia-core.js');
const Store = require('./bao-gia-store.js');
const { loadScenarios } = require('./test-helpers.js');
const project = require('../data/da1.js');

const NAMES = { KT: 'Kiến trúc', KC: 'Kết cấu' };
function fresh() { return Store.createStore(project); }
function fill(store, table) {
  Object.keys(table).forEach((code) => {
    store.setRoadmapLabor(code, 'productivity', table[code][0]);
    store.setRoadmapLabor(code, 'people', table[code][1]);
  });
}
// nhân lực của kịch bản c trong du_an/da1_kich_ban.json (số do người dùng gõ vào trang, không có trong dữ liệu dự án)
const SCENARIO_C = { KT: [500, 3], KC: [800, 2], P: [300, 2], M: [250, 2], F: [400, 1], E: [350, 2] };
function scenarioC(store) {
  store.setRoadmapStart('2027-01-04');
  store.setRoadmapManualDays(0, 2);
  fill(store, SCENARIO_C);
}
const errorsOf = (store) => store.getResult().roadmap.errors.map((e) => e.field + ':' + e.code);

test('mặc định: mọi ô trống (chỉ bước đứng trước lấy từ dữ liệu), chưa có ngày nào, tổng 0, không lỗi', () => {
  const store = fresh();
  assert.equal(store.hasRoadmap(), true);
  const rm = store.getState().roadmap;
  assert.equal(rm.startDate, '');
  assert.deepEqual(rm.holidays, new Array(20).fill(''));
  Object.keys(rm.labor).forEach((code) => assert.deepEqual(rm.labor[code], { productivity: '', people: '' }, code));
  assert.deepEqual(Object.keys(rm.labor), ['KT', 'KC', 'P', 'M', 'F', 'E', 'XD']);
  assert.equal(rm.verticalDays, '');
  assert.equal(rm.repeatFactor, '');
  assert.deepEqual(rm.manualDays, new Array(9).fill(''));
  assert.deepEqual(rm.predecessors, ['', 1, 2, 3, 4, 5, 6, 7, 8]);
  const r = store.getResult().roadmap;
  assert.deepEqual(r.errors, []);
  assert.equal(r.finishDate, null);
  assert.equal(r.totalDays, 0);
  assert.equal(r.spanCalendarDays, null);
  assert.deepEqual(r.steps.map((s) => s.quantity), [null, 75138, 16350, 17744, 40810, 234, 2, null, null]);
  r.steps.forEach((s) => {
    assert.equal(s.daysFromLabor, null);
    assert.equal(s.daysEffective, null);
    assert.equal(s.daysSource, 'missing');
    assert.equal(s.start, null);
    assert.equal(s.end, null);
  });
  assert.deepEqual(r.steps[1].disciplines, ['KT', 'KC']);
  assert.equal(r.steps[0].paymentRound, 1);
});

test('nhập ngày bắt đầu, số ngày tay, nhân lực: số ngày tính và ngày các bước nhảy theo (kịch bản c của Excel)', () => {
  const store = fresh();
  scenarioC(store);
  const r = store.getResult().roadmap;
  assert.deepEqual(r.errors, []);
  assert.deepEqual(r.steps.map((s) => s.daysFromLabor), [null, 51, 41, 45, 103, 1, null, null, null]);
  assert.equal(r.steps[0].daysSource, 'manual');
  assert.equal(r.steps[1].daysSource, 'computed');
  assert.equal(r.steps[0].start, '2027-01-04');
  assert.equal(r.steps[0].end, '2027-01-05');
  assert.equal(r.steps[1].start, '2027-01-06');
  assert.equal(r.steps[1].end, '2027-03-17');
  assert.equal(r.steps[5].end, '2027-12-08');
  assert.equal(r.finishDate, '2027-12-08');
  assert.equal(r.totalDays, 243);
  assert.equal(r.steps[6].daysSource, 'missing'); // bước trục đứng thiếu số người XD và ngày công
  // dời ngày bắt đầu +7 ngày: mọi mốc dời đúng 7 ngày
  store.setRoadmapStart('2027-01-11');
  const r2 = store.getResult().roadmap;
  assert.equal(r2.steps[1].end, '2027-03-24');
  assert.equal(r2.finishDate, '2027-12-15');
});

test('nhập tay đè số tính; xoá ô thì trở về số tính; ngày nghỉ làm bước dài thêm', () => {
  const store = fresh();
  scenarioC(store);
  store.setRoadmapManualDays(1, 3);
  let r = store.getResult().roadmap;
  assert.equal(r.steps[1].daysEffective, 3);
  assert.equal(r.steps[1].daysSource, 'manual');
  assert.equal(r.steps[1].daysFromLabor, 51); // số tính vẫn hiện
  assert.equal(r.totalDays, 195);
  assert.equal(r.steps[2].start, '2027-01-11');
  store.setRoadmapManualDays(1, '');
  assert.equal(store.getResult().roadmap.steps[1].daysSource, 'computed');
  store.setRoadmapHoliday(0, '2027-01-11');
  r = store.getResult().roadmap;
  assert.equal(r.steps[1].end, '2027-03-18');
  assert.equal(store.setRoadmapHoliday(20, '2027-01-12'), false, 'chỉ có 20 ô ngày nghỉ');
  assert.equal(store.setRoadmapHoliday(-1, '2027-01-12'), false);
});

test('khối lượng bước đổi theo đơn giá đang nhập: số gói trục đứng SL_TD', () => {
  const store = fresh();
  store.setRoadmapLabor('XD', 'people', 2);
  store.setRoadmapVerticalDays(3);
  assert.equal(store.getResult().roadmap.steps[6].daysFromLabor, 3); // 2 gói × 3 ngày công ÷ 2 người
  store.setPrice('SL_TD', 4);
  const r = store.getResult().roadmap;
  assert.equal(r.steps[6].quantity, 4);
  assert.equal(r.steps[6].daysFromLabor, 6); // 4 × 3 ÷ 2
  assert.equal(r.steps[6].daysSource, 'computed');
});

test('ô sai: giữ nguyên chữ đã gõ và lõi báo lỗi đúng ô, không lặng lẽ sửa', () => {
  const store = fresh();
  scenarioC(store);
  store.setRoadmapLabor('KT', 'people', 0);
  assert.deepEqual(errorsOf(store), ['labor.KT.people:PEOPLE_INVALID']);
  assert.equal(store.getState().roadmap.labor.KT.people, 0, 'giá trị sai vẫn nằm đó');
  assert.equal(store.getResult().roadmap.steps[1].daysFromLabor, null, 'ô sai thì bước đó không có số ngày');
  store.setRoadmapLabor('KT', 'people', 3);
  store.setRoadmapLabor('KC', 'productivity', -5);
  store.setRoadmapLabor('KC', 'people', 2.5);
  store.setRoadmapVerticalDays(-1);
  assert.deepEqual(errorsOf(store).sort(), ['labor.KC.people:PEOPLE_INVALID', 'labor.KC.productivity:PRODUCTIVITY_INVALID', 'verticalDaysPerPackage:VERTICAL_DAYS_INVALID'].sort());
  store.setRoadmapLabor('KC', 'productivity', 800);
  store.setRoadmapLabor('KC', 'people', 2);
  store.setRoadmapVerticalDays('');
  store.setRoadmapStart('2027-02-30');
  assert.deepEqual(errorsOf(store), ['startDate:START_DATE_INVALID']);
  assert.equal(store.getState().roadmap.startDate, '2027-02-30');
  store.setRoadmapStart('2027-01-04');
  store.setRoadmapHoliday(3, 'mai');
  assert.deepEqual(errorsOf(store), ['holidays[3]:HOLIDAY_INVALID']);
  store.setRoadmapHoliday(3, '');
  store.setRoadmapManualDays(2, 0);
  store.setRoadmapPredecessor(4, 99);
  store.setRoadmapPredecessor(5, 6);
  assert.deepEqual(errorsOf(store).sort(), ['steps[2].manualDays:MANUAL_DAYS_INVALID', 'steps[4].predecessor:PREDECESSOR_MISSING', 'steps[5].predecessor:PREDECESSOR_SELF'].sort());
  store.setRoadmapRepeat(1.5);
  assert.ok(errorsOf(store).indexOf('repeatFactor:REPEAT_FACTOR_INVALID') >= 0);
  store.setRoadmapRepeat(1);
  assert.equal(errorsOf(store).indexOf('repeatFactor:REPEAT_FACTOR_INVALID'), -1);
  // chữ: giữ nguyên để báo lỗi đúng ô
  store.setRoadmapLabor('KT', 'productivity', 'abc');
  assert.equal(store.getState().roadmap.labor.KT.productivity, 'abc');
  assert.ok(errorsOf(store).indexOf('labor.KT.productivity:PRODUCTIVITY_INVALID') >= 0);
});

test('ô nhập: số thập phân thành số, chữ giữ nguyên, kiểu lạ ném lỗi, mã bộ môn lạ ném lỗi', () => {
  const store = fresh();
  store.setRoadmapLabor('KT', 'productivity', ' 500.50 ');
  assert.equal(store.getState().roadmap.labor.KT.productivity, 500.5);
  store.setRoadmapLabor('KT', 'people', '-0');
  assert.equal(Object.is(store.getState().roadmap.labor.KT.people, 0), true);
  store.setRoadmapLabor('KT', 'people', '1e3');
  assert.equal(store.getState().roadmap.labor.KT.people, '1e3');
  assert.equal(store.setRoadmapLabor('KT', 'people', '1e3'), false, 'không đổi thì không báo thay đổi');
  assert.throws(() => store.setRoadmapLabor('KT', 'people', true), (e) => e.name === 'LPBaoGiaError');
  assert.throws(() => store.setRoadmapStart({}), (e) => e.name === 'LPBaoGiaError');
  assert.throws(() => store.setRoadmapLabor('ZZ', 'people', 1), (e) => e.name === 'LPBaoGiaError');
  assert.throws(() => store.setRoadmapLabor('KT', 'speed', 1), (e) => e.name === 'LPBaoGiaError');
  assert.equal(store.setRoadmapManualDays(99, 1), false);
  assert.equal(store.setRoadmapPredecessor(-1, 1), false);
  assert.equal(store.setRoadmapManualDays(1.5, 1), false);
});

test('mỗi thao tác lộ trình phát đúng sự kiện cho giao diện vẽ lại', () => {
  const store = fresh();
  const log = [];
  store.subscribe((r) => log.push(r.type + (r.field ? ':' + r.field : '')));
  store.setRoadmapStart('2027-01-04');
  store.setRoadmapStart('2027-01-04'); // không đổi
  store.setRoadmapLabor('KT', 'people', 3);
  store.setRoadmapManualDays(0, 2);
  store.resetRoadmap();
  store.resetRoadmap(); // đã trống
  assert.deepEqual(log, ['roadmap:startDate', 'roadmap:labor.KT.people', 'roadmap:manualDays[0]', 'roadmap-reset']);
});

test('lưu rồi nạp lại: trạng thái lộ trình y nguyên, kể cả ô đang sai chữ và ô trống', () => {
  const a = fresh();
  scenarioC(a);
  a.setRoadmapHoliday(0, '2027-01-11');
  a.setRoadmapHoliday(19, '2027-12-31');
  a.setRoadmapManualDays(1, 3);
  a.setRoadmapPredecessor(3, 2);
  a.setRoadmapPredecessor(8, '');
  a.setRoadmapLabor('XD', 'people', 2);
  a.setRoadmapVerticalDays(3);
  a.setRoadmapRepeat(0.5);
  a.setRoadmapLabor('P', 'productivity', 'abc'); // ô sai vẫn phải về nguyên trạng
  const json = JSON.parse(JSON.stringify(a.exportParams({ savedAt: '2026-12-23T00:00:00.000Z' })));
  assert.equal(json.schema, 'lp-bao-gia/thong-so/4');
  assert.equal(json.lo_trinh.ngay_bat_dau, '2027-01-04');
  assert.equal(json.lo_trinh.nhan_luc.KT.nang_suat, 500);
  assert.equal(json.lo_trinh.nhan_luc.XD.nang_suat, null);
  assert.equal(json.lo_trinh.nhan_luc.P.nang_suat, 'abc');
  assert.equal(json.lo_trinh.ngay_nghi.length, 20);
  assert.equal(json.lo_trinh.buoc_truoc[8], null);
  const b = fresh();
  const res = b.importParams(json);
  assert.deepEqual(res, { ok: true, errors: [] });
  assert.equal(JSON.stringify(b.getState().roadmap), JSON.stringify(a.getState().roadmap));
  assert.equal(JSON.stringify(b.getResult().roadmap), JSON.stringify(a.getResult().roadmap));
  assert.equal(JSON.stringify(b.exportParams({ savedAt: 'x' }).lo_trinh), JSON.stringify(json.lo_trinh));
});

test('nạp tệp .json cũ (không có khối lo_trinh) vẫn chạy: các phần khác nạp, lộ trình về trống', () => {
  const a = fresh();
  scenarioC(a);
  a.setPrice('KT', 3000);
  const old = JSON.parse(JSON.stringify(a.exportParams({ savedAt: 'x' })));
  delete old.lo_trinh;
  const b = fresh();
  scenarioC(b);
  b.setRoadmapHoliday(0, '2027-01-11');
  const res = b.importParams(old);
  assert.deepEqual(res, { ok: true, errors: [] });
  assert.equal(b.getState().prices.KT, 3000);
  assert.equal(JSON.stringify(b.getState().roadmap), JSON.stringify(fresh().getState().roadmap));
  // tệp khuôn 1 cũ nhất
  const v1 = { schema: 'lp-bao-gia/thong-so/1', du_an: 'da1', don_gia: { KT: { gia_tri: 2600 } } };
  assert.equal(fresh().importParams(v1).ok, true);
});

test('nạp tệp có khối lộ trình sai khuôn: báo hết lỗi một lượt và KHÔNG đổi gì', () => {
  const store = fresh();
  scenarioC(store);
  const before = JSON.stringify(store.getState());
  const base = store.exportParams({ savedAt: 'x' });
  const broken = (edit) => { const j = JSON.parse(JSON.stringify(base)); edit(j.lo_trinh); return store.importParams(Object.assign(JSON.parse(JSON.stringify(base)), { lo_trinh: (() => { const x = JSON.parse(JSON.stringify(base.lo_trinh)); edit(x); return x; })() })); };
  const cases = [
    [(l) => { l.ngay_nghi = new Array(21).fill(null); }, /ngay_nghi.*tối đa 20/],
    [(l) => { l.so_ngay_nhap_tay = [1, 2]; }, /so_ngay_nhap_tay.*đúng 9 bước/],
    [(l) => { l.buoc_truoc = 'x'; }, /buoc_truoc phải là mảng/],
    [(l) => { l.nhan_luc.ZZ = { nang_suat: 1, so_nguoi: 1 }; }, /nhan_luc\.ZZ.*không có trong bảng nhân lực/],
    [(l) => { l.nhan_luc.KT = 5; }, /nhan_luc\.KT phải là đối tượng/],
    [(l) => { l.nhan_luc.KT.so_nguoi = true; }, /nhan_luc\.KT\.so_nguoi.*chỉ nhận số/],
    [(l) => { l.ngay_bat_dau = 20270104; }, /ngay_bat_dau phải là chuỗi/],
    [(l) => { l.he_so_lap = {}; }, /he_so_lap.*chỉ nhận số/]
  ];
  cases.forEach(([edit, pattern]) => {
    const res = broken(edit);
    assert.equal(res.ok, false, String(pattern));
    assert.ok(res.errors.some((m) => pattern.test(m)), String(pattern) + ' :: ' + res.errors.join(' | '));
    assert.equal(JSON.stringify(store.getState()), before, 'nạp lỗi thì không đổi gì');
  });
  const notObject = store.importParams(Object.assign(JSON.parse(JSON.stringify(base)), { lo_trinh: 7 }));
  assert.equal(notObject.ok, false);
  assert.equal(JSON.stringify(store.getState()), before);
});

test('về mặc định: mọi ô trống, bước đứng trước trở về mặc định; không phải việc làm đổi giá', () => {
  const store = fresh();
  scenarioC(store);
  store.setRoadmapPredecessor(3, 1);
  store.setPrice('KT', 3000);
  assert.equal(store.resetRoadmap(), true);
  assert.equal(JSON.stringify(store.getState().roadmap), JSON.stringify(fresh().getState().roadmap));
  assert.equal(store.getState().prices.KT, 3000, 'đơn giá giữ nguyên');
  assert.equal(store.resetRoadmap(), false);
  // nút "Về mặc định" của đơn giá không đụng lộ trình
  scenarioC(store);
  store.resetPrices();
  assert.equal(store.getState().roadmap.startDate, '2027-01-04');
});

test('đổi giá, phương án, thanh toán không làm đổi ngày; ba tổng tiền không đổi khi nhập lộ trình', () => {
  const store = fresh();
  const money = () => store.getResult().quotes.map((q) => Math.round(q.subtotal));
  const before = money();
  scenarioC(store);
  assert.deepEqual(money(), before);
  const def = loadScenarios('da1')[0].mong; // DA1 mặc định từ 23/12 (hầm 17.000 đ/m², phòng kỹ thuật hầm thêm 30 %): số đo Excel của kịch bản mặc định
  assert.deepEqual(before, [def.TONG1, def.TONG2, def.TONG3]);
  const dates = JSON.stringify(store.getResult().roadmap.steps.map((s) => [s.start, s.end]));
  store.setOption(2);
  store.setPeriod(2);
  store.setProgress(0.5);
  assert.equal(JSON.stringify(store.getResult().roadmap.steps.map((s) => [s.start, s.end])), dates);
});

test('dữ liệu dự án cũ (không có khối lo_trinh): kho chạy bình thường, không có phần lộ trình', () => {
  const old = JSON.parse(JSON.stringify(project));
  delete old.lo_trinh;
  const store = Store.createStore(old);
  assert.equal(store.hasRoadmap(), false);
  assert.equal(store.getResult().roadmap, null);
  assert.equal(store.getState().roadmap, null);
  assert.equal('lo_trinh' in store.exportParams({ savedAt: 'x' }), false);
  assert.throws(() => store.setRoadmapStart('2027-01-04'), (e) => e.name === 'LPBaoGiaError');
  assert.equal(store.resetRoadmap(), false);
  // nạp tệp có khối lộ trình vào dự án không có: bỏ qua phần đó, các phần khác vẫn nạp
  const fromNew = fresh();
  scenarioC(fromNew);
  assert.equal(store.importParams(fromNew.exportParams({ savedAt: 'x' })).ok, true);
});

test('hai kho không dùng chung trạng thái lộ trình', () => {
  const a = fresh();
  const b = fresh();
  a.setRoadmapStart('2027-01-04');
  a.setRoadmapLabor('KT', 'people', 3);
  assert.equal(b.getState().roadmap.startDate, '');
  assert.equal(b.getState().roadmap.labor.KT.people, '');
  void NAMES;
  void Core;
});
