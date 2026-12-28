'use strict';
// Kiểm các hàm lõi thêm cho trang web (T39b): checkRepeatFactor, formatDate, calendarDaysBetween, roadmapQuantity
// và phần kiểm khối `lo_trinh` của validateProject. Bản Python cùng ca nằm cuối tests/test_roadmap_logic.py.
// Chạy: node --test web/core/bao-gia-roadmap-web.test.js
const test = require('node:test');
const assert = require('node:assert/strict');

const Core = require('./bao-gia-core.js');
const da1 = require('../data/da1.js');
const mau = require('../data/mau.js');

test('hệ số lặp: trống hợp lệ, số trong [0, 1] hợp lệ, còn lại báo lỗi tại ô repeatFactor', () => {
  [null, undefined, '', '  ', 0, 1, 0.5, '0.25', '1', ' 0 '].forEach((raw) => {
    const r = Core.checkRepeatFactor(raw);
    assert.equal(r.error, null, String(raw));
    assert.equal(r.state, (raw === null || raw === undefined || String(raw).trim() === '') ? 'blank' : 'ok', String(raw));
  });
  [1.5, 1.01, -0.01, -1, 'abc', '1,5', true, NaN, Infinity, [], {}].forEach((raw) => {
    const r = Core.checkRepeatFactor(raw);
    assert.equal(r.state, 'bad', String(raw));
    assert.equal(r.value, null);
    assert.equal(r.error.code, Core.ROADMAP.REPEAT_CODE);
    assert.equal(r.error.field, 'repeatFactor');
    assert.equal(r.error.step, null);
  });
  assert.equal(Core.checkRepeatFactor(0.75).value, 0.75);
});

test('formatDate và calendarDaysBetween', () => {
  assert.equal(Core.formatDate('2027-01-04'), '04/01/2027');
  assert.equal(Core.formatDate(' 2028-02-29 '), '29/02/2028');
  [null, undefined, '', '2027-02-30', '04/01/2027', 5, '1899-12-31', {}].forEach((x) => assert.equal(Core.formatDate(x), '', String(x)));
  assert.equal(Core.calendarDaysBetween('2027-01-04', '2027-01-04'), 0);
  assert.equal(Core.calendarDaysBetween('2027-01-04', '2027-03-17'), 72);
  assert.equal(Core.calendarDaysBetween('2027-03-17', '2027-01-04'), -72);
  assert.equal(Core.calendarDaysBetween('2028-02-28', '2028-03-01'), 2);
  assert.equal(Core.calendarDaysBetween(null, '2027-01-04'), null);
  assert.equal(Core.calendarDaysBetween('2027-01-04', 'x'), null);
});

test('khối lượng bước: tổng diện tích, diện tích khối, đơn giá; nguồn lạ báo lỗi, không đoán', () => {
  const prices = Core.defaultPrices(da1);
  const q = (source) => Core.roadmapQuantity(da1, prices, source);
  assert.equal(q(null), null);
  assert.equal(q({ loai: 'tong_dt' }), 75138);
  assert.equal(q({ loai: 'dt_khoi', khoi: 'Tầng hầm' }), 16350);
  assert.equal(q({ loai: 'don_gia', ma: 'SL_TD' }), 2);
  assert.equal(Core.roadmapQuantity(da1, Object.assign({}, prices, { SL_TD: 4 }), { loai: 'don_gia', ma: 'SL_TD' }), 4);
  // bốn khối cộng lại bằng tổng
  const blocks = ['Tầng hầm', 'Khối đế', 'Khối tháp', 'Mái'];
  assert.equal(blocks.reduce((s, k) => s + q({ loai: 'dt_khoi', khoi: k }), 0), 75138);
  // dự án có tên khối riêng vẫn tính được (không qua validateProject)
  const own = Core.defaultPrices(mau);
  assert.equal(Core.roadmapQuantity(mau, own, { loai: 'tong_dt' }), 4000);
  assert.equal(Core.roadmapQuantity(mau, own, { loai: 'dt_khoi', khoi: 'Hầm' }), 1000);
  [{ loai: 'dt_khoi', khoi: 'Không có' }, { loai: 'dt_khoi', khoi: 'constructor' }, { loai: 'don_gia', ma: 'KHONG_CO' }, { loai: 'don_gia' }, { loai: 'la' }, {}].forEach((bad) => {
    assert.throws(() => q(bad), (e) => e.name === 'LPBaoGiaError', JSON.stringify(bad));
  });
});

test('khối lượng bước đổi theo đơn giá và theo diện tích đang dùng', () => {
  const clone = JSON.parse(JSON.stringify(da1));
  clone.tang[0].dt_san += 100; // tầng hầm đầu tiên
  const prices = Core.defaultPrices(clone);
  assert.equal(Core.roadmapQuantity(clone, prices, { loai: 'tong_dt' }), 75238);
  assert.equal(Core.roadmapQuantity(clone, prices, { loai: 'dt_khoi', khoi: 'Tầng hầm' }), 16450);
  assert.equal(Core.roadmapQuantity(clone, prices, { loai: 'dt_khoi', khoi: 'Khối đế' }), 17744);
});

test('validateProject: dữ liệu da1 có khối lo_trinh hợp lệ; dữ liệu cũ không có khối này vẫn hợp lệ; khối sai bị liệt kê', () => {
  assert.deepEqual(Core.validateProject(da1), []);
  const old = JSON.parse(JSON.stringify(da1));
  delete old.lo_trinh;
  assert.deepEqual(Core.validateProject(old), []);
  const bad = (edit) => {
    const p = JSON.parse(JSON.stringify(da1));
    edit(p.lo_trinh);
    return Core.validateProject(p).filter((e) => e.indexOf('lo_trinh') >= 0);
  };
  assert.equal(bad(() => {}).length, 0);
  assert.ok(bad((l) => { l.buoc[1].bo_mon = ['ZZ']; }).some((e) => /bộ môn "ZZ" chưa khai/.test(e)));
  assert.ok(bad((l) => { l.buoc[2].nguon_kl.khoi = 'Không có'; }).some((e) => /khối "Không có" không có tầng nào/.test(e)));
  assert.ok(bad((l) => { l.buoc[6].nguon_kl.ma = 'KHONG_CO'; }).some((e) => /mã đơn giá "KHONG_CO"/.test(e)));
  assert.ok(bad((l) => { l.buoc[1].loai_kl = null; }).some((e) => /loai_kl/.test(e)));
  assert.ok(bad((l) => { l.buoc[0].bo_mon = ['KT']; }).some((e) => /gắn bộ môn thì phải có nguon_kl/.test(e)));
  assert.ok(bad((l) => { l.buoc[2].buoc_truoc = 3; }).some((e) => /buoc_truoc/.test(e)));
  assert.ok(bad((l) => { l.buoc[2].buoc_truoc = 99; }).some((e) => /buoc_truoc/.test(e)));
  assert.ok(bad((l) => { l.bo_mon.push({ ma: 'KT', ten: 'trùng' }); }).some((e) => /bị lặp/.test(e)));
  assert.ok(bad((l) => { l.buoc = []; }).some((e) => /ít nhất một bước/.test(e)));
  assert.ok(bad((l) => { l.ngay_nghi_toi_da = -1; }).some((e) => /ngay_nghi_toi_da/.test(e)));
  const notObject = JSON.parse(JSON.stringify(da1));
  notObject.lo_trinh = 5;
  assert.ok(Core.validateProject(notObject).some((e) => /"lo_trinh" nếu có phải là đối tượng/.test(e)));
});

test('dữ liệu da1 không mang sẵn năng suất, số người, ngày (các ô đó phải trống)', () => {
  const text = JSON.stringify(da1.lo_trinh);
  ['productivity', 'people', 'startDate', 'holidays', 'nang_suat', 'so_nguoi', 'ngay_bat_dau'].forEach((k) => assert.equal(text.indexOf(k), -1, k));
  assert.equal(da1.lo_trinh.ngay_nghi_toi_da, 20);
  assert.deepEqual(da1.lo_trinh.bo_mon.map((d) => d.ma), ['KT', 'KC', 'P', 'M', 'F', 'E', 'XD']);
  assert.equal(da1.lo_trinh.buoc.length, 9);
});
