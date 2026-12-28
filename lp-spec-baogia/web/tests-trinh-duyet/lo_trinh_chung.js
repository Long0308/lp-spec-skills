'use strict';
// Phần dùng chung của hai bộ thử lộ trình: chong_excel_lo_trinh.js (lõi + kho ↔ số đo Excel) và thu_lo_trinh.js (trang thật trên Edge ↔ số đo Excel).
// Chứa: đọc tên ô của kịch bản Excel thành ô nhập của web, đầu vào lõi dựng ĐỘC LẬP từ dữ liệu dự án (không đi qua kho trạng thái),
// và cách đọc một ô `mong` từ "bảng kết quả" của web (view) rồi so như bộ chạy Excel (scripts/kiem_kich_ban.py).
//
// view = { rows: [{ daysFromLabor, daysEffective, source: 'manual'|'computed'|'missing', start, end, manual }], total, finish, errors: [{field, message}], money: [3 số] | null }
//   start, end, finish là 'yyyy-mm-dd' hoặc null; ô số ngày trống là null.
const path = require('node:path');

const SK = (process.env.SKILL_DIR || path.resolve(__dirname, '../..')).replace(/\\/g, '/');
const KB = (process.env.KICH_BAN_DIR || (SK + '/du_an')).replace(/\\/g, '/');
const Core = require(SK + '/web/core/bao-gia-core.js');

const SOURCE_TEXT = { manual: 'nhập tay', computed: 'tính từ nhân lực', missing: 'chưa có số ngày' }; // nhãn cột "Nguồn số ngày" của Excel
const EXCEL_EPOCH = 25569; // số thứ tự ngày Excel của 1970-01-01
const MONEY_TOLERANCE = 0.5; // như scripts/kiem_kich_ban.py: chỉ áp cho ô tiền

const isoOfSerial = (n) => new Date((n - EXCEL_EPOCH) * 86400000).toISOString().slice(0, 10);
const serialOfIso = (iso) => { const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso); return Date.UTC(+m[1], +m[2] - 1, +m[3]) / 86400000 + EXCEL_EPOCH; };

/** Tên ô nhập của kịch bản → ô nhập của web. Tên chưa biết thì ném lỗi (không bỏ qua lặng lẽ). */
function parseDat(dat, plan) {
  const codes = plan.bo_mon.map((d) => d.ma);
  const patch = { start: '', holidays: {}, manual: {}, labor: {}, vertical: '', repeat: '' };
  Object.keys(dat).forEach((name) => {
    const v = dat[name];
    let m;
    if (name === 'LT_NGAY_BAT_DAU') { patch.start = isoOfSerial(v); }
    else if ((m = /^LT_NGAY_LE_(\d+)$/.exec(name))) { patch.holidays[Number(m[1]) - 1] = isoOfSerial(v); }
    else if ((m = /^LT_NGAY_NHAP_(\d+)$/.exec(name))) { patch.manual[Number(m[1]) - 1] = v; }
    else if ((m = /^LT_(NANG_SUAT|SO_NGUOI)_([A-Z]+)$/.exec(name)) && codes.indexOf(m[2]) >= 0) {
      (patch.labor[m[2]] = patch.labor[m[2]] || {})[m[1] === 'NANG_SUAT' ? 'productivity' : 'people'] = v;
    }
    else if (name === 'LT_NGAY_CONG_TD') { patch.vertical = v; }
    else if (name === 'LT_HE_SO_LAP') { patch.repeat = v; }
    else { throw new Error('Tên ô nhập chưa có ô tương ứng trên web: ' + name); }
  });
  return patch;
}

/** Đường A: đầu vào dựng độc lập từ dữ liệu dự án (và đơn giá đè `priceOverride`, nếu có) rồi gọi thẳng lõi computeRoadmap. */
function independentView(project, patch, priceOverride) {
  const plan = project.lo_trinh;
  const prices = Object.assign(Core.defaultPrices(project), priceOverride || {});
  const labor = {};
  plan.bo_mon.forEach((d) => { labor[d.ma] = Object.assign({ productivity: null, people: null }, patch.labor[d.ma] || {}); });
  const holidays = [];
  for (let i = 0; i < plan.ngay_nghi_toi_da; i++) { holidays.push(patch.holidays[i] === undefined ? null : patch.holidays[i]); }
  const steps = plan.buoc.map((b, k) => ({
    quantity: Core.roadmapQuantity(project, prices, b.nguon_kl),
    quantityKind: b.loai_kl,
    disciplines: b.bo_mon,
    manualDays: patch.manual[k] === undefined ? null : patch.manual[k],
    predecessor: b.buoc_truoc
  }));
  const out = Core.computeRoadmap({ startDate: patch.start === '' ? null : patch.start, holidays, steps, labor, verticalDaysPerPackage: patch.vertical === '' ? null : patch.vertical });
  const repeat = Core.checkRepeatFactor(patch.repeat === '' ? null : patch.repeat);
  return {
    rows: out.steps.map((s, k) => ({ daysFromLabor: s.daysFromLabor, daysEffective: s.daysEffective, source: s.daysSource, start: s.start, end: s.end, manual: patch.manual[k] === undefined ? '' : patch.manual[k] })),
    total: out.totalDays === null ? 0 : out.totalDays,
    finish: out.finishDate,
    errors: out.errors.concat(repeat.error ? [repeat.error] : []),
    money: null
  };
}

// nhóm lỗi của ô Kiểm nhân lực của Excel: năng suất, số người, hệ số lặp, ngày công trục đứng
const LABOR_GROUP = /^(labor\.|verticalDaysPerPackage$|repeatFactor$)/;
const laborErrors = (view) => view.errors.filter((e) => LABOR_GROUP.test(e.field));

/** Các ô nhập SAI theo đúng công thức của Excel (sheets/roadmap.py staffing_check_formula), viết lại độc lập từ giá trị đặt vào. */
function expectedBadCells(patch) {
  const bad = [];
  Object.keys(patch.labor).forEach((code) => {
    const e = patch.labor[code];
    if (e.productivity !== undefined && !(typeof e.productivity === 'number' && e.productivity > 0)) { bad.push('labor.' + code + '.productivity'); }
    if (e.people !== undefined && !(typeof e.people === 'number' && e.people > 0 && Math.floor(e.people) === e.people)) { bad.push('labor.' + code + '.people'); }
  });
  if (patch.repeat !== '' && !(typeof patch.repeat === 'number' && patch.repeat >= 0 && patch.repeat <= 1)) { bad.push('repeatFactor'); }
  if (patch.vertical !== '' && !(typeof patch.vertical === 'number' && patch.vertical >= 0)) { bad.push('verticalDaysPerPackage'); }
  return bad.sort();
}

/** Một ô `mong`: tên → giá trị web ở dạng Value2 của Excel (số, hoặc chuỗi; ô trống là chuỗi rỗng). Tên chưa biết thì ném lỗi. */
function webCell(name, view) {
  let m;
  const row = (k) => { const r = view.rows[k - 1]; if (!r) { throw new Error('Không có bước ' + k + ' trên web: ' + name); } return r; };
  const date = (iso) => (iso === null ? '' : serialOfIso(iso));
  const days = (n) => (n === null || n === 0 ? '' : n); // Excel để trống ô số ngày tính khi kết quả < 1 (web: lõi báo DAYS_ZERO)
  if ((m = /^LT_NGAY_TINH_(\d+)$/.exec(name))) { return days(row(+m[1]).daysFromLabor); }
  if ((m = /^LT_NGAY_DUNG_(\d+)$/.exec(name))) { return row(+m[1]).daysEffective === null ? '' : row(+m[1]).daysEffective; }
  if ((m = /^LT_NGUON_(\d+)$/.exec(name))) { return SOURCE_TEXT[row(+m[1]).source]; }
  if ((m = /^LT_BAT_DAU_(\d+)$/.exec(name))) { return date(row(+m[1]).start); }
  if ((m = /^LT_KET_THUC_(\d+)$/.exec(name))) { return date(row(+m[1]).end); }
  if ((m = /^LT_NGAY_NHAP_(\d+)$/.exec(name))) { return row(+m[1]).manual; }
  if (name === 'LT_TONG_NGAY') { return view.total; }
  if (name === 'LT_KET_THUC_CHUNG') { return date(view.finish); }
  if (name === 'LT_KIEM_NHAN_LUC') { return laborErrors(view).length ? 'LỆCH: năng suất, số người, hệ số lặp hoặc ngày công trục đứng nhập sai' : 'Hợp lệ'; }
  if (name === 'KIEM_DAU_VAO') { return laborErrors(view).length ? 'LO_TRINH nhân lực' : 'Hợp lệ'; }
  if ((m = /^TONG(\d)$/.exec(name))) { return view.money === null ? undefined : view.money[Number(m[1]) - 1]; }
  throw new Error('Tên ô mong đợi chưa có cách đọc trên web: ' + name);
}

const isMoney = (name) => /^TONG\d$/.test(name);

/** So một ô như scripts/kiem_kich_ban.py: chuỗi bắt đầu "=" là bằng đúng, chuỗi khác là có chứa; số so đúng (tiền ±0,5). */
function matches(name, expected, got) {
  if (typeof expected === 'string') {
    const text = got === undefined || got === null ? '' : String(got);
    return expected.startsWith('=') ? text.trim() === expected.slice(1) : text.indexOf(expected) >= 0;
  }
  if (typeof got !== 'number') { return false; }
  return isMoney(name) ? Math.abs(got - expected) <= MONEY_TOLERANCE : got === expected;
}

/** Kịch bản "nhập sai" = ô Kiểm nhân lực của Excel báo LỆCH. */
function isInvalidScenario(sc) {
  const k = sc.mong.LT_KIEM_NHAN_LUC;
  return typeof k === 'string' && !k.startsWith('=') && k.indexOf('LỆCH') >= 0;
}

module.exports = { SK, KB, Core, SOURCE_TEXT, isoOfSerial, serialOfIso, parseDat, independentView, laborErrors, expectedBadCells, webCell, isMoney, matches, isInvalidScenario };
