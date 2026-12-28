'use strict';
// Kiểm HÌNH DẠNG dự án (T41): lõi và giao diện không còn gắn cứng 3 phương án, 4 hệ P/M/F/E, 4 tên khối của dự án đầu tiên.
// Số mốc lấy từ phép tính tay viết riêng (du_an/mau.py, du_an/mau2.py) và số đo Excel thật trong du_an/*_kich_ban.json.
// Chạy: node --test web/core/*.test.js
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const Core = require('./bao-gia-core.js');
const Store = require('./bao-gia-store.js');
const { neutralizeBlockPrices, neutralizeOwnPrices, restoreCoordination, loadScenarios } = require('./test-helpers.js');
const da1 = require('../data/da1.js');
const mau = require('../data/mau.js');
const mau2 = require('../data/mau2.js');

const clone = (x) => JSON.parse(JSON.stringify(x));
const read = (rel) => fs.readFileSync(path.join(__dirname, '..', rel), 'utf8');
const subtotals = (project, prices) => Core.computeAllOptions(project, prices).map((q) => Math.round(q.subtotal));
const near = (a, b, label) => assert.ok(Math.abs(a - b) < 1e-6 * Math.max(1, Math.abs(b)), `${label || ''}: ${a} lệch ${b}`);

test('ba dự án đều hợp lệ và có tổng đúng số tính tay (cũng là số đo Excel)', () => {
  [da1, mau, mau2].forEach((p) => assert.deepEqual(Core.validateProject(p), [], p.ma));
  // số Excel đo thật của kịch bản mặc định (du_an/<mã>_kich_ban.json), không chép số vào test
  [[da1, 'da1'], [mau, 'mau'], [mau2, 'mau2']].forEach(([project, code]) => {
    const def = loadScenarios(code)[0].mong;
    assert.deepEqual(subtotals(project), project.phuong_an.map((pa) => def['TONG' + pa.so]), code);
  });
  // phép tính tay của dự án mẫu 2 (du_an/mau2.py): 1.600 × 4.900 = 7.840.000; phương án 2 cộng phối hợp, trục đứng, trừ giảm trừ
  assert.deepEqual(subtotals(mau2), [1600 * 4900, 1600 * 4900 + 1600 * 500 + 2000000 - (200000 + 150000) - 300 * 3400 * 0.5]);
});

test('mau2: hai phương án, năm hệ CT TG CC DI DN, ba khối, một tháp N, năm mục A–E', () => {
  assert.deepEqual(mau2.phuong_an.map((p) => [p.so, p.phoi_hop, p.giam_tru]), [[1, false, false], [2, true, true]]);
  assert.equal(Core.referenceOption(mau2), 1);
  assert.deepEqual(Core.systemCodes(mau2), ['CT', 'TG', 'CC', 'DI', 'DN']);
  assert.deepEqual(Core.modelPriceCodes(mau2), ['KT', 'KC', 'CT', 'TG', 'CC', 'DI', 'DN']);
  assert.deepEqual(Core.blocksOf(mau2).map((b) => [b.ten, b.vai_tro]), [['Hầm', 'ham'], ['Thương mại', 'de'], ['Văn phòng', 'thap']]);
  assert.deepEqual(Core.towersOf(mau2).map((t) => t.ten), ['N']);
  const q = Core.computeQuote(mau2, {}, 2);
  assert.deepEqual(q.sections.map((s) => s.code), ['A', 'B', 'C', 'D', 'E']);
  assert.deepEqual(q.sections.map((s) => s.inScope), [true, true, true, true, true]);
  assert.equal(Core.computeQuote(mau2, {}, 1).sections[4].inScope, false, 'mục trục đứng ngoài phạm vi phương án 1');
  const row = (code) => q.sections[2].blocks[0].rows.find((r) => r.code === code);
  assert.equal(row('DN').name, 'Layout - ELV modeling (Điện nhẹ)');
  assert.equal(q.sections[3].blocks[0].apartmentsByTower.length, 1);
  assert.equal(q.sections[3].blocks[0].apartments, 6);
  // tỷ lệ giảm trừ: đế = 1 − 300 × 0,5 ÷ 400; tháp = 1 − (1 × 200.000 + 1 × 150.000) ÷ (600 × 3.400)
  near(q.ratios.podium, 1 - (300 * 0.5) / 400, 'tỷ lệ khối đế');
  near(q.ratios.tower, 1 - 350000 / (600 * 3400), 'tỷ lệ khối tháp');
  assert.equal(q.mepRate, 3400);
});

test('quy tắc phương án đọc từ dữ liệu, không theo số phương án', () => {
  const all = { servicesByRatio: false, blocks: null, packageCodes: {} };   // phương án không khai phạm vi khối và số lượng gói riêng
  // DA1 từ 25/12/2026: cả ba có bản vẽ combine (phoi_hop), phương án 2 và 3 có trục đứng (truc_dung); phương án 1 theo khối vẫn có bản vẽ combine
  assert.deepEqual(Core.optionRule(da1, 1), { combine: true, vertical: false, deduct: false, servicesByRatio: false, blocks: ['Tầng hầm', 'Mái'], packageCodes: { SL_PCPM: 'SL_PCPM_1' } });
  assert.deepEqual(Core.optionRule(da1, 2), { combine: true, vertical: true, deduct: true, ...all, servicesByRatio: true });   // bản vẽ combine chỉ trên phần có dựng (26/12/2026)
  assert.deepEqual(Core.optionRule(da1, 3), { combine: true, vertical: true, deduct: false, ...all });
  assert.deepEqual(Core.optionRule(mau2, 1), { combine: false, vertical: false, deduct: false, ...all });
  assert.deepEqual(Core.optionRule(mau2, 2), { combine: true, vertical: true, deduct: true, ...all });
  assert.throws(() => Core.optionRule(mau2, 3), /Phương án 3 không có trong dự án mau2 \(có phương án 1, 2\)/);
  // đổi cờ trong dữ liệu thì tổng đổi đúng: phương án 1 của mau2 có phối hợp ⇒ + (300 + 200) × 1.600 + 2.000.000
  const p = clone(mau2);
  p.phuong_an[0].phoi_hop = true;
  assert.equal(Core.computeQuote(p, {}, 1).subtotal, 7840000 + 1600 * 500 + 2000000);
});

test('số phương án 1 đến 5: dự án dựng từ mau2 vẫn tính đúng từng phương án', () => {
  [1, 3, 4, 5].forEach((n) => {
    const p = clone(mau2);
    p.phuong_an = [];
    for (let k = 1; k <= n; k++) { p.phuong_an.push({ so: k, ten: 'PA ' + k, mo_ta: '', phoi_hop: k % 2 === 0, giam_tru: k === 2 }); }
    p.phuong_an_goc = n;
    assert.deepEqual(Core.validateProject(p), [], n + ' phương án');
    const totals = subtotals(p);
    assert.equal(totals.length, n);
    assert.equal(totals[0], 7840000);
    if (n >= 2) { assert.equal(totals[1], 9780000); }
    if (n >= 3) { assert.equal(totals[2], 7840000, 'PA 3 không phối hợp, không giảm trừ'); }
    if (n >= 4) { assert.equal(totals[3], 7840000 + 1600 * 500 + 2000000, 'PA 4 có phối hợp, không giảm trừ'); }
  });
});

test('mã hệ cơ điện tự đặt: đổi giá một hệ thì tổng đổi đúng theo diện tích', () => {
  // mau2: KT + KC + 5 hệ trên 1.600 m²; thêm 100 đ/m² vào hệ CT ở phương án 1 ⇒ + 160.000
  assert.equal(Core.computeQuote(mau2, { CT: 900 }, 1).subtotal, 7840000 + 160000);
  // phương án 2: đế co theo (1 − 0,75) nên CT tăng 100 đ/m² trên hầm 600 + đế 400 × 0,625... + tháp: tính bằng công thức độc lập
  const p = clone(mau2);
  const ratioPodium = 1 - (300 * 0.5) / 400;
  const mep = 3400 + 100;
  const ratioTower = 1 - 350000 / (600 * mep);
  const want = 1600 * 1500 + (600 + 400 * ratioPodium + 600 * ratioTower) * mep + 1600 * 500 + 2000000 + 3 * 0;
  near(Core.computeQuote(p, { CT: 900 }, 2).subtotal, want, 'PA2 đổi CT');
  // mã hệ cũ của dự án khác không còn nghĩa: dự án mau2 không có hệ P
  assert.throws(() => Core.computeQuote(mau2, {}, 1) && Core.computeQuote(Object.assign(clone(mau2), { he_co_dien: [{ ma: 'P', ten: 'x', nhan: 'y' }] }), {}, 1), /he_co_dien\[0\].*"P" không có trong don_gia/);
});

test('mặt cắt từng tầng: tổng các tầng + trục đứng + chi phí theo gói = tổng báo giá, ở cả ba dự án và mọi phương án', () => {
  [da1, mau, mau2].forEach((project) => {
    Core.computeAllOptions(project).forEach((q) => {
      const floors = Core.computeFloorBreakdown(project, {}, q.option);
      const sum = floors.reduce((t, f) => t + f.total, 0);
      // hai loại mục không chia về tầng: trục đứng và chi phí theo gói (loại mục đọc từ dữ liệu, không theo mã mục)
      const unfloored = q.sections.filter((s) => [Core.SECTION_KIND.VERTICAL, Core.SECTION_KIND.PACKAGE].indexOf(project.muc.find((m) => m.ma === s.code).loai) >= 0).reduce((t, s) => t + s.total, 0);
      near(sum + unfloored, q.subtotal, project.ma + ' PA' + q.option);
      Core.systemCodes(project).forEach((code) => assert.ok(code in floors[0].parts, code));
    });
  });
});

test('dữ liệu khuôn cũ (chưa có trường hình dạng): báo rõ cần xuất lại, không chạy ngầm theo hình dạng DA1', () => {
  const old = clone(da1);
  ['khoi', 'thap', 'he_co_dien', 'muc', 'phuong_an_goc'].forEach((k) => { delete old[k]; });
  old.phuong_an.forEach((p) => { delete p.phoi_hop; delete p.giam_tru; });
  const errors = Core.validateProject(old);
  assert.ok(errors.some((e) => /khuôn cũ/.test(e) && /"khoi", "thap", "he_co_dien", "muc"/.test(e) && /xuat_web\.py --du-an da1/.test(e)), errors.join(' | '));
  assert.throws(() => Core.computeQuote(old, {}, 1), (e) => e.name === 'LPBaoGiaError' && /khuôn cũ/.test(e.message));
  assert.throws(() => Store.createStore(old), /khuôn cũ/);
  // dữ liệu hình dạng khác nhưng thiếu đúng một trường vẫn gọi tên trường đó
  const partial = clone(mau2);
  delete partial.he_co_dien;
  assert.ok(Core.validateProject(partial).some((e) => /thiếu "he_co_dien"/.test(e)));
});

test('dữ liệu tự mâu thuẫn hoặc thiếu trường: báo lỗi nêu đúng tên trường, ở validateProject lẫn computeQuote', () => {
  const cases = [
    ['khoi.vai_tro lạ', (p) => { p.khoi[1].vai_tro = 'xyz'; }, /khoi\[1\].*vai_tro/],
    ['khoi tên lặp', (p) => { p.khoi[1].ten = p.khoi[0].ten; }, /khoi\[1\].*lặp/],
    ['hai khối cùng vai trò tháp', (p) => { p.khoi[0].vai_tro = 'thap'; }, /vai_tro "thap"/],
    ['khoi không phải mảng', (p) => { p.khoi = 'Hầm'; }, /"khoi" phải là mảng/],
    ['thap thiếu truong', (p) => { delete p.thap[0].truong; }, /thap\[0\]/],
    ['he_co_dien mã không có trong don_gia', (p) => { p.he_co_dien[0].ma = 'XX'; }, /he_co_dien\[0\].*"XX" không có trong don_gia/],
    ['he_co_dien mã lặp', (p) => { p.he_co_dien[1].ma = p.he_co_dien[0].ma; }, /he_co_dien\[1\].*lặp/],
    ['he_co_dien rỗng', (p) => { p.he_co_dien = []; }, /"he_co_dien" phải có ít nhất một hệ/],
    ['muc.loai lạ', (p) => { p.muc[1].loai = 'x'; }, /muc\[1\].*loai/],
    ['muc cơ điện trỏ khối không có', (p) => { p.muc[2].khoi = 'Không có'; }, /muc\[2\].*khoi/],
    ['muc mã lặp', (p) => { p.muc[1].ma = 'A'; }, /muc\[1\].*lặp/],
    ['muc thiếu tên', (p) => { delete p.muc[0].ten; }, /muc\[0\]/],
    ['muc hai mục kiến trúc', (p) => { p.muc[1].loai = 'kien_truc'; delete p.muc[1].khoi; }, /muc\[1\].*kien_truc/],
    ['phuong_an.phoi_hop không phải true/false', (p) => { p.phuong_an[0].phoi_hop = 'có'; }, /phuong_an\[0\].*phoi_hop/],
    ['phuong_an.giam_tru thiếu', (p) => { delete p.phuong_an[1].giam_tru; }, /phuong_an\[1\].*giam_tru/],
    ['phuong_an số lặp', (p) => { p.phuong_an[1].so = 1; }, /phuong_an\[1\].*lặp/],
    ['phuong_an_goc ngoài dải', (p) => { p.phuong_an_goc = 7; }, /phuong_an_goc/],
    ['phuong_an_goc thiếu', (p) => { delete p.phuong_an_goc; }, /phuong_an_goc/],
    ['giảm trừ mà không có khối đế hay tháp', (p) => { p.khoi.forEach((b) => { b.vai_tro = 'khac'; }); }, /giam_tru.*vai_tro/],
    ['tầng thuộc khối không khai', (p) => { p.tang[0].khoi = 'Khối lạ'; }, /tang\[0\].*khoi/],
    ['số căn tháp âm', (p) => { p.tang[2].can_n = -1; }, /can_n/],
    ['thiếu đơn giá xung đột của phương án có phối hợp', (p) => { delete p.don_gia.XD; }, /don_gia\.XD/],
    ['thiếu đơn giá K_THUE của khối đế', (p) => { delete p.don_gia.K_THUE; }, /don_gia\.K_THUE/],
    ['thiếu đơn giá giảm trừ của khối tháp', (p) => { delete p.don_gia.GIA_CAN; }, /don_gia\.GIA_CAN/],
    ['thiếu đơn giá của một hệ', (p) => { delete p.don_gia.DN; }, /don_gia\.DN/]
  ];
  cases.forEach(([name, mutate, re]) => {
    const p = clone(mau2);
    mutate(p);
    const errs = Core.validateProject(p);
    assert.ok(errs.some((e) => re.test(e)), name + ': validateProject không nêu đúng chỗ — ' + (errs.join(' | ') || '(không lỗi)'));
    assert.throws(() => Core.computeQuote(p, {}, 2), (e) => e.name === 'LPBaoGiaError' && re.test(e.message), name + ' (computeQuote)');
  });
});

test('đơn giá chỉ bắt buộc khi hình dạng cần: dự án không có phương án phối hợp, giảm trừ thì không đòi XD, CB, TD, LOAI_CAN…', () => {
  const p = clone(mau2);
  p.phuong_an.forEach((x) => { x.phoi_hop = false; x.giam_tru = false; });
  ['XD', 'CB', 'TD', 'SL_TD', 'LOAI_CAN', 'GIA_CAN', 'COPY_CAN', 'SL_COPY', 'K_THUE'].forEach((c) => { delete p.don_gia[c]; });
  delete p.lo_trinh; // bước trục đứng của lộ trình đọc khối lượng từ SL_TD
  assert.deepEqual(Core.validateProject(p), []);
  assert.deepEqual(subtotals(p), [7840000, 7840000]);
  assert.deepEqual(Core.requiredPriceCodes(p), ['KT', 'KC', 'CT', 'TG', 'CC', 'DI', 'DN', 'VAT']);
  assert.deepEqual(Core.requiredPriceCodes(da1).slice(0, 7), ['KT', 'KC', 'P', 'F', 'M', 'E', 'VAT']);
});

test('kho trạng thái chạy trên mau2: phương án, đơn giá, thanh toán, lộ trình; phương án gốc lấy từ dữ liệu', () => {
  const store = Store.createStore(mau2);
  assert.equal(store.getResult().referenceOption, 1);
  assert.equal(store.getResult().quotes.length, 2);
  assert.equal(store.setOption(3), false, 'dự án chỉ có hai phương án');
  assert.equal(store.setOption(2), true);
  assert.equal(Math.round(store.getResult().quote.subtotal), 9780000);
  store.setPrice('CT', 1000);
  store.setPrice('MEP_CHOT', 3600);
  assert.deepEqual(store.getResult().quotes.map((q) => Math.round(q.subtotal)), [8160000, 10070000]);
  assert.deepEqual(store.getResult().quote.warnings, []);
  assert.ok(store.getResult().roadmap.steps.length >= 6);
  assert.throws(() => store.setPrice('P', 1000), /mã đơn giá không có trong dự án "mau2"/);
});

test('tệp thông số: tệp DA1 lưu bằng mã cũ vẫn nạp được, ô thiếu dùng mặc định và được báo; tệp dự án khác bị từ chối như trước', () => {
  const saved = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'thong-so-da1-ma-cu.json'), 'utf8'));
  assert.equal(saved.schema, Store.SCHEMA);
  const store = Store.createStore(da1);
  const res = store.importParams(saved);
  assert.equal(res.ok, true);
  assert.deepEqual(res.errors, []);
  // tệp lưu trước khi dự án thêm đơn giá riêng của hầm, tỷ lệ phòng kỹ thuật, số chốt hầm: các ô đó lấy mặc định và được nêu tên
  const lacking = Object.keys(da1.don_gia).filter((c) => !(c in saved.don_gia));
  assert.ok(lacking.length >= 8, lacking.join(','));
  assert.deepEqual(res.notes, ['Tệp thiếu ' + lacking.length + ' ô đơn giá (' + lacking.join(', ') + '): các ô đó dùng giá trị mặc định của dự án.']);
  assert.equal(store.getState().option, 2);
  assert.equal(store.getState().prices.KT, 3000);
  assert.equal(store.getState().period, 2);
  lacking.forEach((code) => assert.equal(store.getState().prices[code], da1.don_gia[code].gia_tri, code));
  Object.keys(saved.don_gia).forEach((code) => assert.equal(store.getState().prices[code], saved.don_gia[code].gia_tri, code));
  // nạp rồi lưu lại: mọi phần giống hệt tệp đã nạp, trừ khối đơn giá (có thêm mã mới) và bảng tổng (tính lại theo dữ liệu hiện hành)
  const strip = (o) => { const c = clone(o); delete c.don_gia; delete c.tong_hop; return c; };
  assert.deepEqual(strip(store.exportParams({ savedAt: saved.luu_luc })), strip(saved));
  assert.deepEqual(store.exportParams({}).tong_hop.map((r) => r.phuong_an), [1, 2, 3]);
  // tệp do mã mới lưu thì đủ ô: nạp lại không có ghi chú
  const again = Store.createStore(da1);
  assert.deepEqual(again.importParams(store.exportParams({ savedAt: null })), { ok: true, errors: [] });
  // sang dự án khác
  const other = Store.createStore(mau2);
  const refused = other.importParams(saved);
  assert.equal(refused.ok, false);
  assert.deepEqual(refused.errors, ['Tệp thuộc dự án "da1", trang đang mở dự án "mau2".']);
  const back = Store.createStore(da1).importParams(other.exportParams({ savedAt: null }));
  assert.equal(back.ok, false);
  assert.match(back.errors[0], /Tệp thuộc dự án "mau2", trang đang mở dự án "da1"/);
  // tệp của chính mau2 nạp lại được
  other.setPrice('KT', 1200);
  const mine = other.exportParams({ savedAt: null });
  const again2 = Store.createStore(mau2);
  assert.equal(again2.importParams(mine).ok, true);
  assert.equal(again2.getState().prices.KT, 1200);
});

// ---------------------------------------------------------------- T46: đơn giá cơ điện riêng theo khối, phòng kỹ thuật theo tỷ lệ, Kiểm 6 mở rộng, ranh giới

test('DA1 mặc định (T46): hầm có đơn giá riêng, phòng kỹ thuật theo tỷ lệ — mục B và từng dòng tính tay từ dữ liệu; các mục khác như khi hầm dùng giá chung', () => {
  const own = da1.gia_rieng_khoi[0];
  const dg = da1.don_gia;
  const ownSum = Object.keys(own.ma_he).reduce((t, sys) => t + dg[own.ma_he[sys]].gia_tri, 0);
  const idx = da1.muc.findIndex((m) => m.loai === 'co_dien' && m.khoi === own.khoi);
  const neutral = neutralizeOwnPrices(clone(da1));   // cùng giá mô hình và gói của dữ liệu mặc định, chỉ đưa hầm về đơn giá chung và phòng kỹ thuật 0 %
  da1.phuong_an.forEach((pa) => {
    const q = Core.computeQuote(da1, {}, pa.so);
    const blocks = q.sections[idx].blocks;
    assert.equal(blocks.length, da1.ty_le_phong_kt.filter((r) => r.khoi === own.khoi).length, 'mỗi khu vực của khối một dòng phòng kỹ thuật');
    let wantB = 0;
    blocks.forEach((blk) => {
      const rate = da1.ty_le_phong_kt.find((r) => r.khoi === own.khoi && r.nhom === blk.name);
      const rowsTotal = blk.area * (ownSum + (pa.phoi_hop ? dg.XD.gia_tri + dg.CB.gia_tri : 0));
      const room = dg.PKT.gia_tri + dg[rate.ma].gia_tri * rowsTotal;
      const roomRow = blk.rows[blk.rows.length - 1];
      assert.equal(roomRow.code, 'PKT');
      near(roomRow.price, room, pa.so + ' ' + blk.name + ': giá dòng phòng kỹ thuật');
      assert.equal(roomRow.rateCode, rate.ma);
      assert.equal(roomRow.note, 'Tính thêm ' + Core.formatPercent(dg[rate.ma].gia_tri, 2) + ' giá trị các dòng cơ điện của khu vực này.');
      const sys = blk.rows.filter((r) => r.priceCode !== undefined);
      assert.deepEqual(sys.map((r) => r.priceCode), Object.keys(da1.he_co_dien).map((k) => own.ma_he[da1.he_co_dien[k].ma]), 'hệ của hầm dùng mã riêng');
      near(blk.total, rowsTotal + room, blk.name);
      wantB += rowsTotal + room;
    });
    near(q.sections[idx].total, wantB, 'PA' + pa.so + ' mục hầm');
    // các mục khác (kể cả mục gói) như khi hầm dùng đơn giá chung và phòng kỹ thuật 0 %; khối khác có tỷ lệ phòng kỹ thuật (mái) thì cộng đúng tỷ lệ × dòng cơ điện của khu vực
    const roomExtra = (sec) => (sec.blocks || []).reduce((t, blk) => {
      const r = da1.ty_le_phong_kt.find((x) => x.khoi === (da1.muc.find((m) => m.ma === sec.code) || {}).khoi && x.nhom === blk.name);
      return t + (r ? dg[r.ma].gia_tri * blk.total : 0);
    }, 0);
    const base = Core.computeQuote(neutral, {}, pa.so);
    q.sections.forEach((sec, i) => { if (i !== idx) { near(sec.total, base.sections[i].total + roomExtra(base.sections[i]), 'PA' + pa.so + ' mục ' + sec.code); } });
    // tổng các tầng + trục đứng = tổng; blockChecks khớp số chốt; không cảnh báo
    const floors = Core.computeFloorBreakdown(da1, {}, pa.so).reduce((t, f) => t + f.total, 0);
    const unfloored = q.sections.filter((sec) => [Core.SECTION_KIND.VERTICAL, Core.SECTION_KIND.PACKAGE].indexOf(da1.muc.find((m) => m.ma === sec.code).loai) >= 0).reduce((t, sec) => t + sec.total, 0);
    near(floors + unfloored, q.subtotal, 'PA' + pa.so + ' tầng + trục đứng + gói');
    assert.deepEqual(q.blockChecks.map((c) => [c.khoi, c.sum, c.locked, c.ok]), [[own.khoi, ownSum, dg[own.ma_so_chot].gia_tri, true]]);
    assert.deepEqual(q.warnings, []);
  });
});

test('kịch bản Excel chỉ đổi đơn giá: tổng từng phương án web = số đo Excel (da1 có đơn giá hầm, tỷ lệ phòng kỹ thuật; mau, mau2 không đổi)', () => {
  let checked = 0;
  [[da1, 'da1'], [mau, 'mau'], [mau2, 'mau2']].forEach(([project, code]) => {
    loadScenarios(code).forEach((sc) => {
      const names = Object.keys(sc.dat);
      const totals = Object.keys(sc.mong).filter((k) => /^TONG\d+$/.test(k));
      if (!names.length || !totals.length || !names.every((n) => n in project.don_gia)) { return; }
      let quotes;
      try { quotes = Core.computeAllOptions(project, sc.dat); } catch (e) { return; }   // đơn giá bị chặn (ví dụ tỷ lệ gõ 30): không có tổng để so
      totals.forEach((k) => { near(quotes[Number(k.slice(4)) - 1].subtotal, sc.mong[k], code + ' | ' + sc.ten.slice(0, 50) + ' | ' + k); checked += 1; });
    });
  });
  assert.ok(checked >= 20, 'phải so được nhiều ô tổng: ' + checked);
});

test('Kiểm đơn giá riêng và tỷ lệ phòng kỹ thuật: 0 hoặc trống thì báo mã, tổng hầm lệch số chốt thì báo, tỷ lệ ngoài 0–100 % bị chặn', () => {
  const own = da1.gia_rieng_khoi[0];
  const dg = da1.don_gia;
  const code0 = own.ma_he[da1.he_co_dien[0].ma];
  const others = Object.keys(own.ma_he).filter((s) => own.ma_he[s] !== code0).reduce((t, s) => t + dg[own.ma_he[s]].gia_tri, 0);
  // đơn giá riêng bằng 0 (đã sửa cả số chốt cho khớp): vẫn báo đơn giá bắt buộc bằng 0, nêu đúng mã
  const zero = Core.computeQuote(da1, { [code0]: 0, [own.ma_so_chot]: others }, 1);
  assert.equal(zero.checks.prices.ok, false);
  assert.deepEqual(zero.checks.prices.codes, [code0]);
  assert.ok(zero.warnings.some((w) => w.startsWith(Core.TEXT.PRICE_MISSING) && w.includes(code0)), zero.warnings.join(' | '));
  [NaN, '', -1, null].forEach((v) => assert.throws(() => Core.computeQuote(da1, { [code0]: v }, 1), new RegExp(code0), String(v)));
  // đổi một giá riêng mà quên số chốt: báo lệch đúng số
  const bad = Core.computeQuote(da1, { [code0]: dg[code0].gia_tri + 1000 }, 1);
  assert.equal(bad.blockChecks[0].ok, false);
  assert.equal(bad.blockChecks[0].diff, 1000);
  assert.ok(bad.warnings.some((w) => w.includes(own.ma_so_chot) && /1\.000/.test(w)), bad.warnings.join(' | '));
  assert.equal(bad.mepCheck.ok, true, 'số chốt chung không bị ảnh hưởng');
  // đổi cả hai thì hết báo và tiền đổi đúng: diện tích hầm × 1.000 (+ tỷ lệ phòng kỹ thuật trên phần tăng của khu vực có tỷ lệ)
  const both = Core.computeQuote(da1, { [code0]: dg[code0].gia_tri + 1000, [own.ma_so_chot]: dg[own.ma_so_chot].gia_tri + 1000 }, 3);
  assert.deepEqual(both.warnings, []);
  const rates = da1.ty_le_phong_kt.filter((r) => r.khoi === own.khoi).reduce((t, r) => {
    const zone = Core.groupFloors(da1, r.khoi).find((g) => g.name === r.nhom);
    return t + zone.area * 1000 * (1 + dg[r.ma].gia_tri);
  }, 0);
  near(both.subtotal - Core.computeQuote(da1, {}, 3).subtotal, rates, 'tiền tăng theo giá riêng');
  // tỷ lệ phòng kỹ thuật: ngoài [0, 1] thì lõi và kho chặn
  const rate = da1.ty_le_phong_kt[0].ma;
  [30, -0.1, 1.01, '', NaN].forEach((v) => {
    assert.throws(() => Core.computeQuote(da1, { [rate]: v }, 1), new RegExp(rate), String(v));
    assert.throws(() => Store.createStore(da1).setPrice(rate, v), new RegExp(rate), String(v));
  });
  assert.equal(Core.computeQuote(da1, { [rate]: 0 }, 1).warnings.length, 0, 'tỷ lệ 0 là hợp lệ (không tính thêm)');
  assert.equal(Core.computeQuote(da1, { [rate]: 1 }, 1).warnings.length, 0, 'tỷ lệ 100 % là biên hợp lệ');
});

test('phòng kỹ thuật theo tỷ lệ gồm cả XD và CB ở phương án có phối hợp, không gồm trục đứng, và tỷ lệ 0 thì chỉ còn PKT', () => {
  const da1 = restoreCoordination(clone(require('../data/da1.js')));   // dáng có phối hợp (phương án 1 trước 25/12/2026)
  const r0 = da1.ty_le_phong_kt[0];
  const dg = da1.don_gia;
  const price = (project, option) => {
    const blk = Core.computeQuote(project, {}, option).sections[da1.muc.findIndex((m) => m.khoi === r0.khoi)].blocks.find((b) => b.name === r0.nhom);
    return blk.rows[blk.rows.length - 1].price;
  };
  const zone = Core.groupFloors(da1, r0.khoi).find((g) => g.name === r0.nhom);
  const ownSum = Object.keys(da1.gia_rieng_khoi[0].ma_he).reduce((t, sys) => t + dg[da1.gia_rieng_khoi[0].ma_he[sys]].gia_tri, 0);
  const rate = dg[r0.ma].gia_tri;
  // phương án có phối hợp: tỷ lệ × (hệ + XD + CB); phương án không phối hợp: tỷ lệ × hệ
  const combine = da1.phuong_an.find((pa) => pa.phoi_hop).so;
  const plain = da1.phuong_an.find((pa) => !pa.phoi_hop).so;
  near(price(da1, combine), dg.PKT.gia_tri + rate * zone.area * (ownSum + dg.XD.gia_tri + dg.CB.gia_tri), 'có phối hợp');
  near(price(da1, plain), dg.PKT.gia_tri + rate * zone.area * ownSum, 'không phối hợp');
  // đổi XD thì phòng kỹ thuật của khu vực đổi theo tỷ lệ, ở phương án không phối hợp thì không đổi
  const more = clone(da1);
  more.don_gia.XD.gia_tri += 1000;
  near(price(more, combine) - price(da1, combine), rate * zone.area * 1000, 'XD đổi 1.000');
  near(price(more, plain), price(da1, plain), 'không phối hợp không đổi theo XD');
  // tỷ lệ 0 và PKT = 0: dòng chỉ còn PKT = 0 và ghi chú cũ
  const zero = clone(da1);
  zero.don_gia[r0.ma].gia_tri = 0;
  const blk0 = Core.computeQuote(zero, {}, combine).sections[da1.muc.findIndex((m) => m.khoi === r0.khoi)].blocks.find((b) => b.name === r0.nhom);
  assert.equal(blk0.rows[blk0.rows.length - 1].price, dg.PKT.gia_tri);
  assert.equal(blk0.rows[blk0.rows.length - 1].note, 'Tính gộp trong đơn giá m² của tầng, không tách riêng.');
});

test('Kiểm 6 mở rộng như Excel: hoàn trả (luỹ kế) không vượt số tạm ứng; đã trả cho phát sinh và mục E không vượt giá trị của chúng', () => {
  const schedule = Core.padSchedule(da1.lich_thanh_toan, 6);
  const advanceShare = schedule.filter((d) => d.loai === Core.PAYMENT_TYPES.ADVANCE && d.dot <= 2).reduce((t, d) => t + d.ty_le, 0);
  const base = 1000000000;
  const advance = Core.roundVnd(base * advanceShare);
  const pay = (extra) => Core.computePayment(Object.assign({ quoteValue: base, schedule, period: 2, progress: 1 }, extra)).checks.range;
  assert.equal(pay({}).text, 'Hợp lệ');
  assert.equal(pay({ advanceRepayment: advance }).ok, true, 'hoàn trả đúng bằng số đã tạm ứng');
  assert.equal(pay({ advanceRepayment: advance + 0.5 }).ok, true, 'dung sai nửa đồng như Excel');
  assert.equal(pay({ advanceRepayment: advance + 1 }).text, Core.TEXT.REPAY_OVER);
  assert.equal(pay({ voPaidBefore: 1 }).ok, true, 'dung sai một đồng như Excel');
  assert.equal(pay({ voPaidBefore: 2 }).text, Core.TEXT.VO_PAID_OVER);
  // phát sinh 10 × 1.000.000 × 1,08 = 10.800.000 đã làm: đã trả đúng bằng giá trị thì hợp lệ, hơn hai đồng thì báo
  assert.equal(pay({ voValue: 10800000, voDone: 10800000, voPaidBefore: 10800001 }).ok, true);
  assert.equal(pay({ voValue: 10800000, voDone: 10800000, voPaidBefore: 10800002 }).ok, false);
  // mục E âm làm giảm giá trị được trả cho phát sinh: giá trị phát sinh + mục E = 10.800.000 − 1.080.000
  assert.equal(pay({ voValue: 10800000, voDone: 10800000, vatRate: 0.08, sectionE: { penalty: 1000000 }, voPaidBefore: 9720000 }).ok, true);
  assert.equal(pay({ voValue: 10800000, voDone: 10800000, vatRate: 0.08, sectionE: { penalty: 1000000 }, voPaidBefore: 9720003 }).ok, false);
  // cả hai sai: nêu cả hai lý do; lý do cũ (số âm, % ngoài khoảng) vẫn đứng đúng chữ cũ khi chỉ riêng nó sai
  assert.equal(pay({ advanceRepayment: advance + 5, voPaidBefore: 5 }).text, 'LỆCH: hoàn trả vượt số tạm ứng; đã trả cho phát sinh vượt giá trị phát sinh');
  assert.equal(pay({ voValue: -1, voDone: -1 }).text, Core.TEXT.RANGE);
  // Kiểm 6 vào ô Kiểm của kho: một ô nhập vượt thì getResult báo
  const store = Store.createStore(neutralizeBlockPrices(clone(da1)));
  store.setPeriod(2);
  store.setExtra('advanceRepayment', 1e12);
  assert.equal(store.getResult().payment.checks.range.text, Core.TEXT.REPAY_OVER);
});

test('dữ liệu đơn giá riêng, tỷ lệ phòng kỹ thuật, ranh giới tự mâu thuẫn: báo lỗi nêu đúng tên trường', () => {
  const cases = [
    ['gia_rieng_khoi: khối không có', (p) => { p.gia_rieng_khoi[0].khoi = 'Khối lạ'; }, /gia_rieng_khoi\[0\].*"khoi"/],
    ['gia_rieng_khoi: khối khai hai lần', (p) => { p.gia_rieng_khoi.push(clone(p.gia_rieng_khoi[0])); }, /gia_rieng_khoi\[1\].*hai lần/],
    ['gia_rieng_khoi: thiếu mã riêng của một hệ', (p) => { delete p.gia_rieng_khoi[0].ma_he[p.he_co_dien[1].ma]; }, new RegExp('gia_rieng_khoi\\[0\\]\\.ma_he\\.' + da1.he_co_dien[1].ma)],
    ['gia_rieng_khoi: mã riêng không có trong don_gia', (p) => { p.gia_rieng_khoi[0].ma_he[p.he_co_dien[0].ma] = 'XX_KHONG_CO'; }, /ma_he\..*XX_KHONG_CO.*không có trong don_gia/],
    ['gia_rieng_khoi: mã hệ lạ', (p) => { p.gia_rieng_khoi[0].ma_he.ZZ = p.he_co_dien[0].ma; }, /ma_he\.ZZ.*không phải mã hệ/],
    ['gia_rieng_khoi: số chốt không có trong don_gia', (p) => { p.gia_rieng_khoi[0].ma_so_chot = 'CHOT_KHONG_CO'; }, /ma_so_chot.*CHOT_KHONG_CO/],
    ['gia_rieng_khoi: thiếu ma_cong', (p) => { delete p.gia_rieng_khoi[0].ma_cong; }, /ma_cong/],
    ['gia_rieng_khoi: không phải mảng', (p) => { p.gia_rieng_khoi = {}; }, /"gia_rieng_khoi" nếu có phải là mảng/],
    ['gia_rieng_khoi: đơn giá riêng của khối đế trong dự án có giảm trừ', (p) => { p.gia_rieng_khoi[0].khoi = p.khoi.find((k) => k.vai_tro === 'de').ten; }, /khối đế hoặc tháp/],
    ['ty_le_phong_kt: khối lạ', (p) => { p.ty_le_phong_kt[0].khoi = 'Khối lạ'; }, /ty_le_phong_kt\[0\].*"khoi"/],
    ['ty_le_phong_kt: khu vực không có tầng', (p) => { p.ty_le_phong_kt[1].nhom = 'Khu không có'; }, /ty_le_phong_kt\[1\].*Khu không có/],
    ['ty_le_phong_kt: khu vực khai hai lần', (p) => { p.ty_le_phong_kt[1].nhom = p.ty_le_phong_kt[0].nhom; }, /ty_le_phong_kt\[1\].*hai lần/],
    ['ty_le_phong_kt: mã không có trong don_gia', (p) => { p.ty_le_phong_kt[0].ma = 'K_KHONG_CO'; }, /ty_le_phong_kt\[0\]\.ma.*K_KHONG_CO/],
    ['ty_le_phong_kt: mã không phải tỷ lệ', (p) => { p.ty_le_phong_kt[0].ma = 'KT'; }, /ty_le_phong_kt\[0\]\.ma.*mã tỷ lệ/],
    ['ty_le_phong_kt: thiếu mã PKT', (p) => { delete p.don_gia.PKT; }, /PKT/],
    ['ranh_gioi: không phải đối tượng', (p) => { p.ranh_gioi = []; }, /"ranh_gioi"/],
    ['ranh_gioi: ghi chú không phải chuỗi', (p) => { p.ranh_gioi.ghi_chu = [5]; }, /ranh_gioi\.ghi_chu/],
    ['ranh_gioi: dòng thiếu ô', (p) => { delete p.ranh_gioi.bang[0].khong_gom; }, /ranh_gioi\.bang\[0\]/]
  ];
  cases.forEach(([name, mutate, re]) => {
    const p = clone(da1);
    mutate(p);
    const errs = Core.validateProject(p);
    assert.ok(errs.some((e) => re.test(e)), name + ': validateProject không nêu đúng chỗ — ' + (errs.join(' | ') || '(không lỗi)'));
    assert.throws(() => Core.computeQuote(p, {}, 2), (e) => e.name === 'LPBaoGiaError' && re.test(e.message), name + ' (computeQuote)');
  });
});

test('dự án không khai đơn giá riêng, tỷ lệ phòng kỹ thuật, ranh giới: dữ liệu không có khoá đó và kết quả như trước', () => {
  [mau, mau2].forEach((p) => {
    ['gia_rieng_khoi', 'ty_le_phong_kt', 'ranh_gioi'].forEach((k) => assert.equal(k in p, false, p.ma + ' không được có ' + k));
    const q = Core.computeQuote(p, {}, 1);
    assert.deepEqual(q.blockChecks, []);
    q.sections.forEach((sec) => sec.blocks.forEach((b) => b.rows.forEach((r) => { assert.equal('rate' in r, false); assert.equal('rateCode' in r, false); })));
    assert.deepEqual(Core.ownPricesOf(p), []);
    assert.deepEqual(Core.roomRatesOf(p), []);
    assert.deepEqual(Core.modelPriceCodes(p), ['KT', 'KC'].concat(Core.systemCodesInPriceOrder(p)));
    assert.deepEqual(Core.requiredPriceCodes(p).filter((c) => /_HAM|K_PKT/.test(c)), []);
  });
  assert.deepEqual(da1.ranh_gioi.ghi_chu.length > 0 && da1.ranh_gioi.bang.length > 0, true);
});

// ---- kiểm tĩnh trên mã nguồn: không còn hằng mang nghĩa hình dạng một dự án

function withoutComments(src) {
  return src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:'"])\/\/.*$/gm, '$1');
}

test('mã nguồn lõi, kho, giao diện không còn hằng 3 phương án, hệ P/M/F/E hay tên khối của dự án đầu tiên', () => {
  const sources = { 'bao-gia-core.js': read('core/bao-gia-core.js'), 'bao-gia-store.js': read('core/bao-gia-store.js'), 'app.js': read('app/app.js') };
  const forbidden = [
    ['tên khối "Tầng hầm"', /['"]Tầng hầm['"]/],
    ['tên khối "Khối đế"', /['"]Khối đế['"]/],
    ['tên khối "Khối tháp"', /['"]Khối tháp['"]/],
    ['tên khối "Mái"', /['"]Mái['"]/],
    ['bảng KHOI / SYSTEMS / OPTION_RULES / SECTIONS / REQUIRED_PRICES / MODEL_PRICE_CODES gõ cứng', /\b(KHOI|SYSTEMS|OPTION_RULES|SECTIONS|REQUIRED_PRICES|MODEL_PRICE_CODES|KHOI_HUE|PRICE_GROUPS)\b/],
    ['mã hệ cơ điện viết thẳng (p.P, p.M, p.F, p.E)', /\bp\.(P|M|F|E)\b/],
    ['danh sách mã hệ viết thẳng', /\[\s*'P'\s*,\s*'(M|F)'|\[\s*'KT'\s*,\s*'KC'\s*,\s*'P'/],
    ['số phương án gõ cứng "1, 2, 3"', /phương án 1, 2, 3|\b1\s*:\s*Object\.freeze\(\{\s*combine/],
    ['chữ "ba phương án"', /ba phương án/],
    ['chữ "4 hệ"', /\b4 hệ\b/],
    ['chữ "Tháp A" hay "Tháp B"', /Tháp [AB]\b/],
    ['trường số căn can_a / can_b', /\bcan_[ab]\b/],
    ['apartmentsA / apartmentsB', /apartments[AB]\b/],
    ['"giả định phương án 2" gõ cứng', /giả định phương án 2/],
    ['mã đơn giá riêng của một khối hay tỷ lệ phòng kỹ thuật viết thẳng (HAM, K_PKT_B1, MEP_HAM…)', /_HAM\b|\bHAM\b|K_PKT_B\d|MEP_HAM/],
    ['mã chi phí theo gói của một dự án viết thẳng (PCPM, SL_PCPM): lõi, kho, giao diện đọc mã từ chi_phi_goi', /\bSL_PCPM\b|\bPCPM\b/]
  ];
  Object.keys(sources).forEach((name) => {
    const code = withoutComments(sources[name]);
    forbidden.forEach(([label, re]) => { assert.equal(re.test(code), false, `${name} còn ${label}`); });
  });
});

test('giao diện: nhóm đơn giá, nhãn và màu khối sinh từ dữ liệu dự án', () => {
  const app = read('app/app.js');
  assert.ok(/function priceGroups\(project\)/.test(app) && /priceGroups\(project\)\.forEach/.test(app));
  assert.ok(/Core\.systemCodesInPriceOrder\(project\)\.join\(' \+ '\)/.test(app), 'nhãn cộng hệ đọc từ mã hệ của dự án');
  assert.ok(/'So sánh ' \+ countWord\(project\.phuong_an\.length\) \+ ' phương án'/.test(app));
  assert.ok(/ROLE_HUE\[Core\.ROLE\.TOWER\]/.test(app), 'màu khối theo vai trò');
});
