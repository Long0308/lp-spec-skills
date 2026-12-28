/*!
 * bao-gia-store.js — TRẠNG THÁI ĐẦU VÀO của báo giá, tách khỏi giao diện để kiểm bằng máy.
 *
 * Kiểu UMD, phụ thuộc bao-gia-core.js (trong Node tự require; trên trang thì nạp core trước,
 * biến toàn cục LPBaoGiaCore). Không đọc biến nào của trình duyệt, không gọi mạng.
 *
 * Mỗi lần gọi createStore() ra một kho độc lập: nhúng nhiều bản trên cùng một trang
 * không dùng chung trạng thái nào.
 */
(function (root, factory) {
  'use strict';
  if (typeof module === 'object' && module && module.exports) {
    module.exports = factory(require('./bao-gia-core.js'));
  } else {
    root.LPBaoGiaStore = factory(root.LPBaoGiaCore);
  }
}(typeof globalThis !== 'undefined' ? globalThis : this, function (Core) {
  'use strict';

  if (!Core) { throw new Error('Thiếu LPBaoGiaCore: nạp bao-gia-core.js trước bao-gia-store.js.'); }

  /**
   * Khuôn tệp thông số hiện tại: VAT, VAT_MAX, K_THUE lưu dạng TỶ LỆ (0,08 = 8 %); có phát sinh, đã thanh toán thực tế, mục E (6 dòng, số dương chưa VAT).
   * Khối `lo_trinh` (ngày bắt đầu, ngày nghỉ, nhân lực, số ngày nhập tay, bước đứng trước) là phần THÊM TUỲ CHỌN của khuôn này: tệp cũ không có khối
   * này vẫn nạp được và đưa lộ trình về mặc định (trống).
   */
  var SCHEMA = 'lp-bao-gia/thong-so/4';
  /** Khuôn 3: phạt, thưởng, hỗ trợ là ba ô riêng; nay ánh xạ vào mục E (phạt, thưởng, hỗ trợ) như payment_logic.py. */
  var SCHEMA_V3 = 'lp-bao-gia/thong-so/3';
  /** Khuôn 2 (chưa có phần phát sinh và đã thanh toán thực tế): vẫn đọc được, phần thiếu lấy mặc định. */
  var SCHEMA_V2 = 'lp-bao-gia/thong-so/2';
  /** Khuôn cũ (bản 1): vẫn đọc được, nhưng VAT lớn hơn 1 bị từ chối chứ không đoán là phần trăm. */
  var SCHEMA_V1 = 'lp-bao-gia/thong-so/1';
  /** Số dòng công tác phát sinh (VO) nhập được, khớp 3 dòng của sheet THANH_TOAN. */
  var VARIATION_ROWS = 3;
  /** Các khoản nhập thêm ở khu thanh toán; retentionRate là tỷ lệ [0, 1], còn lại là số tiền ≥ 0. */
  var EXTRA_NAMES = ['retentionRate', 'advanceRepayment', 'otherDeduct', 'voPaidBefore'];
  /** Sáu dòng mục E (số dương chưa VAT): khóa trong kho ↔ khóa trong tệp .json. Dấu theo loại do lõi áp. */
  var E_KEYS = [['materialsDeduction', 'khau_tru_vat_tu_phu'], ['ppeDeduction', 'khau_tru_bhld'], ['bonus', 'thuong'],
    ['penalty', 'phat'], ['support', 'ho_tro'], ['managementFee', 'phi_quan_ly']];
  /** Tên cũ của ô nhập → dòng mục E (như payment_logic.py: penalties → phạt, bonuses → thưởng, supports → hỗ trợ). */
  var E_ALIASES = { penalties: 'penalty', bonuses: 'bonus', supports: 'support' };
  /** Số đợt tối đa của lịch thanh toán (khớp 6 dòng của sheet THANH_TOAN). */
  var SCHEDULE_SIZE = 6;

  function clone(x) { return JSON.parse(JSON.stringify(x)); }

  /** Hai ô nhân lực của một bộ môn trong lộ trình: khóa trong kho ↔ khóa trong tệp .json. */
  var LABOR_FIELDS = [['productivity', 'nang_suat'], ['people', 'so_nguoi']];
  var DECIMAL_PATTERN = /^[+-]?[0-9]+(\.[0-9]+)?$/;

  /**
   * Một ô nhập của lộ trình ở dạng chuẩn để lưu: trống là '', số thập phân (số hay chuỗi số) là số, mọi chữ khác giữ nguyên chữ
   * để lõi báo lỗi đúng ô (không đoán, không sửa). Kiểu khác số/chuỗi/trống là lỗi của nơi gọi.
   */
  function roadmapCell(where, v) {
    if (v === null || v === undefined) { return ''; }
    if (typeof v === 'number') { return isFinite(v) ? (v === 0 ? 0 : v) : String(v); }
    if (typeof v !== 'string') { Core.fail(where, v, 'ô lộ trình chỉ nhận số, chữ hoặc để trống.'); }
    var text = v.trim();
    if (text === '') { return ''; }
    if (!DECIMAL_PATTERN.test(text)) { return text; }
    var n = Number(text);
    return n === 0 ? 0 : n;
  }

  /** Ô → giá trị trong tệp .json (trống là null). */
  function cellOut(v) { return v === '' ? null : v; }

  function emptyE() {
    var o = {};
    E_KEYS.forEach(function (k) { o[k[0]] = 0; });
    return o;
  }

  function emptyVariations() {
    var out = [];
    for (var i = 0; i < VARIATION_ROWS; i++) { out.push({ name: '', unit: '', qty: 0, price: 0, progress: 0 }); }
    return out;
  }

  /** Đã thanh toán thực tế theo đợt: null = dùng mặc định do lõi tính. */
  function emptyPaid() {
    var out = [];
    for (var i = 0; i < SCHEDULE_SIZE; i++) { out.push(null); }
    return out;
  }

  function toNumber(v) {
    var n = typeof v === 'number' ? v : (typeof v === 'string' && v.trim() !== '' ? Number(v.replace(',', '.')) : NaN);
    return isFinite(n) ? n : null;
  }

  /**
   * Tạo kho trạng thái cho một dự án.
   * @param {object} project dữ liệu dự án (LP_DU_AN.<mã>); phải qua Core.validateProject
   * @param {{prices?:object, option?:number, period?:number, progress?:number}} [initial]
   */
  function createStore(project, initial) {
    var errs = Core.validateProject(project);
    if (errs.length) { throw new Error('Dữ liệu dự án không hợp lệ: ' + errs.join(' ')); }
    var init = initial || {};
    var defaults = Core.defaultPrices(project);
    var defaultSchedule = Core.padSchedule(project.lich_thanh_toan, SCHEDULE_SIZE);
    var listeners = [];
    var cache = null;
    /** Khối lộ trình của dữ liệu dự án; dữ liệu cũ không có thì trang không có phần lộ trình (state.roadmap là null). */
    var plan = project.lo_trinh || null;

    /** Lộ trình trống: năng suất, số người, ngày, số ngày nhập tay đều để trống; chỉ bước đứng trước lấy mặc định của dự án. */
    function emptyRoadmap() {
      var labor = {};
      plan.bo_mon.forEach(function (d) { labor[d.ma] = { productivity: '', people: '' }; });
      var holidays = [];
      for (var i = 0; i < plan.ngay_nghi_toi_da; i++) { holidays.push(''); }
      return {
        startDate: '',
        holidays: holidays,
        labor: labor,
        verticalDays: '',
        repeatFactor: '',
        manualDays: plan.buoc.map(function () { return ''; }),
        predecessors: plan.buoc.map(function (b) { return b.buoc_truoc === null || b.buoc_truoc === undefined ? '' : b.buoc_truoc; })
      };
    }

    var state = {
      option: project.phuong_an[0].so,
      prices: Object.assign({}, defaults),
      period: 1,
      progress: 0,
      schedule: clone(defaultSchedule),
      extras: { retentionRate: 0, advanceRepayment: 0, otherDeduct: 0, voPaidBefore: 0 },
      sectionE: emptyE(),
      variations: emptyVariations(),
      paidActual: emptyPaid(),
      roadmap: plan ? emptyRoadmap() : null,
      selectedFloor: null,
      open: {}
    };

    function hasOption(n) {
      return project.phuong_an.some(function (pa) { return pa.so === n; });
    }

    /** Kiểm một đơn giá theo lõi; mã không có trong dự án cũng là lỗi (gõ nhầm mã thì phải biết ngay). */
    function checkedPrice(code, value) {
      if (!Object.prototype.hasOwnProperty.call(defaults, code)) {
        Core.fail('Đơn giá ' + code, value, 'mã đơn giá không có trong dự án "' + project.ma + '".');
      }
      return Core.checkPrice(project, code, value);
    }

    // Giá trị khởi tạo do nơi nhúng truyền vào. Đơn giá sai thì ném lỗi; phương án, kỳ, % sai thì giữ mặc định.
    function applyInitial() {
      var p = init.prices || {};
      Object.keys(p).forEach(function (code) { state.prices[code] = checkedPrice(code, p[code]); });
      Core.assertVatRange(project, state.prices);
      var o = Math.floor(Number(init.option));
      if (hasOption(o)) { state.option = o; }
      var k = Math.floor(Number(init.period));
      if (k >= 1 && k <= lastPeriod()) { state.period = k; }
      var g = toNumber(init.progress);
      if (g !== null) { state.progress = Math.min(1, Math.max(0, g)); }
    }

    /** Kỳ lớn nhất lập được: số đợt cuối có tỷ lệ > 0 (0 nếu lịch chưa có đợt nào). */
    function lastPeriod() {
      var last = 0;
      state.schedule.forEach(function (d) { if (d.ty_le > 0 && d.dot > last) { last = d.dot; } });
      return last;
    }

    /** Sau khi sửa lịch: kéo kỳ về trong phạm vi lập được. */
    function fixPeriod() {
      var last = lastPeriod();
      if (last >= 1 && state.period > last) { state.period = last; }
    }
    applyInitial();

    function notify(reason) {
      cache = null;
      listeners.slice().forEach(function (fn) { fn(reason); });
    }

    // ---- thao tác nhập (mỗi hàm trả true nếu có thay đổi)

    function setOption(n) {
      var v = Math.floor(Number(n));
      if (!hasOption(v) || v === state.option) { return false; }
      state.option = v;
      notify({ type: 'option', option: v });
      return true;
    }

    /**
     * Đặt một đơn giá. Giá không hợp lệ (không phải số, âm, hoặc VAT/K_THUE ngoài [0, 1]) hay mã lạ thì
     * ném lỗi nêu mã và giá trị, trạng thái giữ nguyên. Trả true nếu có đổi.
     */
    function setPrice(code, value) {
      var v = checkedPrice(code, value);
      if (state.prices[code] === v) { return false; }
      Core.assertVatRange(project, Object.assign({}, state.prices, (function () { var o = {}; o[code] = v; return o; })()));
      state.prices[code] = v;
      notify({ type: 'price', code: code });
      return true;
    }

    /** Đặt nhiều đơn giá một lượt: kiểm hết trước, có lỗi thì không đổi gì; chỉ báo thay đổi một lần. */
    function setPrices(map) {
      var next = {};
      Object.keys(map || {}).forEach(function (code) { next[code] = checkedPrice(code, map[code]); });
      var changed = Object.keys(next).filter(function (code) { return state.prices[code] !== next[code]; });
      if (!changed.length) { return false; }
      Core.assertVatRange(project, Object.assign({}, state.prices, next));
      changed.forEach(function (code) { state.prices[code] = next[code]; });
      notify({ type: 'prices', codes: changed });
      return true;
    }

    function resetPrices() {
      var same = Object.keys(defaults).every(function (c) { return state.prices[c] === defaults[c]; });
      if (same) { return false; }
      state.prices = Object.assign({}, defaults);
      notify({ type: 'prices-reset' });
      return true;
    }

    /** Chỉ nhận kỳ trong [1, kỳ lớn nhất có tỷ lệ]; kỳ ngoài lịch bị từ chối (trả false), không đổi gì. */
    function setPeriod(k) {
      var v = Math.floor(Number(k));
      if (!(v >= 1 && v <= lastPeriod()) || v === state.period) { return false; }
      state.period = v;
      notify({ type: 'period', period: v });
      return true;
    }

    /** % thực hiện chung, dạng tỷ lệ 0..1. */
    function setProgress(f) {
      var v = toNumber(f);
      if (v === null) { return false; }
      v = Math.min(1, Math.max(0, v));
      if (v === state.progress) { return false; }
      state.progress = v;
      notify({ type: 'progress', progress: v });
      return true;
    }

    /**
     * field ∈ ty_le | nguong_thuc_hien (TỶ LỆ trong [0, 1]), loai (Tạm ứng | Thanh toán), noi_dung (chuỗi).
     * Giá trị sai thì ném lỗi nêu tên ô và giá trị. Sửa lịch làm kỳ hiện tại vượt đợt cuối thì kỳ được kéo về đợt cuối.
     */
    function setScheduleField(index, field, value) {
      var row = state.schedule[index];
      if (!row) { return false; }
      var at = 'schedule[' + index + '].' + field;
      if (field === 'ty_le' || field === 'nguong_thuc_hien') {
        var v = toNumber(value);
        if (v === null || v < 0 || v > 1) { Core.fail(at, value, 'phải là tỷ lệ trong [0, 1] (0,3 = 30 %).'); }
        if (row[field] === v) { return false; }
        row[field] = v;
      } else if (field === 'loai') {
        if (value !== Core.PAYMENT_TYPES.ADVANCE && value !== Core.PAYMENT_TYPES.PAY) {
          Core.fail(at, value, 'loại đợt phải là "' + Core.PAYMENT_TYPES.ADVANCE + '" hoặc "' + Core.PAYMENT_TYPES.PAY + '".');
        }
        if (row.loai === value) { return false; }
        row.loai = value;
      } else if (field === 'noi_dung') {
        var s = String(value === undefined || value === null ? '' : value);
        if (row.noi_dung === s) { return false; }
        row.noi_dung = s;
      } else {
        Core.fail('field', field, 'trường lịch đợt không có thật (ty_le | nguong_thuc_hien | loai | noi_dung).');
      }
      fixPeriod();
      notify({ type: 'schedule', index: index, field: field });
      return true;
    }

    function resetSchedule() {
      if (JSON.stringify(state.schedule) === JSON.stringify(defaultSchedule)) { return false; }
      state.schedule = clone(defaultSchedule);
      fixPeriod();
      notify({ type: 'schedule-reset' });
      return true;
    }

    /**
     * name ∈ retentionRate (tỷ lệ 0..1) | advanceRepayment | otherDeduct (dòng (7), đồng ≥ 0) | voPaidBefore.
     * Tên cũ: otherDeduction → otherDeduct; penalty/penalties, bonus/bonuses, support/supports → dòng tương ứng của mục E.
     */
    function setExtra(name, value) {
      var key = name === 'otherDeduction' || name === 'otherDeductions' ? 'otherDeduct' : name;
      var eKey = E_ALIASES[key] || key;
      if (E_KEYS.some(function (k) { return k[0] === eKey; })) {
        var v0 = toNumber(value);
        if (v0 === null) { return false; }
        return setSectionE(eKey, Math.max(0, v0));   // ô nhập cũ chặn số âm bằng cách kẹp về 0
      }
      if (!Object.prototype.hasOwnProperty.call(state.extras, key)) { return false; }
      var v = toNumber(value);
      if (v === null) { return false; }
      v = Math.max(0, v);
      if (key === 'retentionRate') { v = Math.min(1, v); }
      if (state.extras[key] === v) { return false; }
      state.extras[key] = v;
      notify({ type: 'extra', name: key });
      return true;
    }

    /**
     * Một dòng mục E (số DƯƠNG chưa VAT, dấu theo loại do lõi áp): materialsDeduction | ppeDeduction | bonus |
     * penalty | support | managementFee. Số âm hoặc không phải số thì ném lỗi (Kiểm 6 báo LỆCH).
     */
    function setSectionE(key, value) {
      if (!E_KEYS.some(function (k) { return k[0] === key; })) { Core.fail('sectionE', key, 'dòng mục E không có thật (' + E_KEYS.map(function (k) { return k[0]; }).join(' | ') + ').'); }
      var v = toNumber(value);
      if (v === null || v < 0) { Core.fail('sectionE.' + key, value, 'phải là số tiền dương chưa VAT (≥ 0); dấu theo loại do hệ thống áp.'); }
      if (state.sectionE[key] === v) { return false; }
      state.sectionE[key] = v;
      notify({ type: 'sectionE', name: key });
      return true;
    }

    /**
     * Một dòng công tác phát sinh (VO), index 0..2. field ∈ name | unit (chuỗi), qty | price (số ≥ 0),
     * progress (TỶ LỆ [0, 1]). Giá trị sai thì ném lỗi nêu ô và giá trị.
     */
    function setVariation(index, field, value) {
      var row = state.variations[index];
      if (!row) { return false; }
      var at = 'variations[' + index + '].' + field;
      if (field === 'name' || field === 'unit') {
        var s = String(value === undefined || value === null ? '' : value);
        if (row[field] === s) { return false; }
        row[field] = s;
      } else if (field === 'qty' || field === 'price' || field === 'progress') {
        var v = toNumber(value);
        if (v === null || v < 0 || (field === 'progress' && v > 1)) {
          Core.fail(at, value, field === 'progress' ? 'phải là tỷ lệ trong [0, 1] (0,5 = 50 %).' : 'phải là số ≥ 0.');
        }
        if (row[field] === v) { return false; }
        row[field] = v;
      } else {
        Core.fail('field', field, 'trường phát sinh không có thật (name | unit | qty | price | progress).');
      }
      notify({ type: 'variation', index: index, field: field });
      return true;
    }

    /**
     * Số đã thanh toán thực tế của đợt `index` (đồng, gồm VAT, ≥ 0); null hoặc '' trả đợt đó về mặc định do lõi tính.
     * Số sai thì ném lỗi.
     */
    function setPaidActual(index, value) {
      if (index < 0 || index >= state.paidActual.length || Math.floor(index) !== index) { return false; }
      var v = null;
      if (value !== null && value !== undefined && !(typeof value === 'string' && value.trim() === '')) {
        v = toNumber(value);
        if (v === null || v < 0) { Core.fail('paidActual[' + index + ']', value, 'phải là số tiền ≥ 0 (hoặc null để dùng mặc định).'); }
      }
      if (state.paidActual[index] === v) { return false; }
      state.paidActual[index] = v;
      notify({ type: 'paid', index: index });
      return true;
    }

    /** Trả mọi đợt về số đã thanh toán mặc định. */
    function resetPaidActual() {
      if (state.paidActual.every(function (x) { return x === null; })) { return false; }
      state.paidActual = emptyPaid();
      notify({ type: 'paid-reset' });
      return true;
    }

    // ---- lộ trình (mọi ô nhập đều nhận ô sai và giữ nguyên chữ: lõi computeRoadmap báo lỗi đúng ô, không lặng lẽ sửa)

    function roadmapOrFail() {
      if (!state.roadmap) { Core.fail('lo_trinh', project.ma, 'dự án không có khối lộ trình.'); }
      return state.roadmap;
    }

    /** Ghi một ô nếu khác giá trị cũ rồi báo thay đổi; trả true nếu có đổi. */
    function putRoadmap(holder, key, raw, where, field) {
      var v = roadmapCell(where, raw);
      if (holder[key] === v) { return false; }
      holder[key] = v;
      notify({ type: 'roadmap', field: field });
      return true;
    }

    /** Ngày bắt đầu lộ trình: chuỗi yyyy-mm-dd hoặc trống. */
    function setRoadmapStart(value) { return putRoadmap(roadmapOrFail(), 'startDate', value, 'roadmap.startDate', 'startDate'); }

    /** Ô ngày nghỉ thứ `index` (từ 0, tối đa lo_trinh.ngay_nghi_toi_da ô). */
    function setRoadmapHoliday(index, value) {
      var rm = roadmapOrFail();
      if (!(index >= 0 && index < rm.holidays.length) || Math.floor(index) !== index) { return false; }
      return putRoadmap(rm.holidays, index, value, 'roadmap.holidays[' + index + ']', 'holidays[' + index + ']');
    }

    /** field ∈ productivity (m² sàn mỗi người mỗi ngày) | people (số người); mã bộ môn lạ hay ô lạ thì ném lỗi. */
    function setRoadmapLabor(code, field, value) {
      var rm = roadmapOrFail();
      if (!Object.prototype.hasOwnProperty.call(rm.labor, code)) { Core.fail('roadmap.labor', code, 'bộ môn không có trong bảng nhân lực.'); }
      if (field !== 'productivity' && field !== 'people') { Core.fail('roadmap.labor.' + code, field, 'ô nhân lực chỉ có productivity | people.'); }
      return putRoadmap(rm.labor[code], field, value, 'roadmap.labor.' + code + '.' + field, 'labor.' + code + '.' + field);
    }

    function setRoadmapVerticalDays(value) { return putRoadmap(roadmapOrFail(), 'verticalDays', value, 'roadmap.verticalDays', 'verticalDays'); }

    /** Hệ số lặp của lịch chi tiết (0–1); lõi chỉ kiểm, không dùng để tính ngày ở đây. */
    function setRoadmapRepeat(value) { return putRoadmap(roadmapOrFail(), 'repeatFactor', value, 'roadmap.repeatFactor', 'repeatFactor'); }

    /** Số ngày nhập tay của bước thứ `index` (từ 0); đè số tính từ nhân lực. */
    function setRoadmapManualDays(index, value) {
      var rm = roadmapOrFail();
      if (!(index >= 0 && index < rm.manualDays.length) || Math.floor(index) !== index) { return false; }
      return putRoadmap(rm.manualDays, index, value, 'roadmap.manualDays[' + index + ']', 'manualDays[' + index + ']');
    }

    /** Bước đứng trước của bước thứ `index` (số thứ tự từ 1; trống = bắt đầu đúng ngày bắt đầu lộ trình). */
    function setRoadmapPredecessor(index, value) {
      var rm = roadmapOrFail();
      if (!(index >= 0 && index < rm.predecessors.length) || Math.floor(index) !== index) { return false; }
      return putRoadmap(rm.predecessors, index, value, 'roadmap.predecessors[' + index + ']', 'predecessors[' + index + ']');
    }

    /** Về mặc định: mọi ô trống, bước đứng trước trở về mặc định của dự án. */
    function resetRoadmap() {
      if (!state.roadmap) { return false; }
      var fresh = emptyRoadmap();
      if (JSON.stringify(fresh) === JSON.stringify(state.roadmap)) { return false; }
      state.roadmap = fresh;
      notify({ type: 'roadmap-reset' });
      return true;
    }

    /** Đầu vào của computeRoadmap dựng từ ô nhập, dữ liệu dự án và đơn giá hiện hành (khối lượng bước đổi theo diện tích, đơn giá). */
    function roadmapInput() {
      var rm = state.roadmap;
      return {
        startDate: rm.startDate,
        holidays: rm.holidays.slice(),
        steps: plan.buoc.map(function (b, k) {
          return {
            quantity: Core.roadmapQuantity(project, state.prices, b.nguon_kl),
            quantityKind: b.loai_kl,
            disciplines: b.bo_mon.slice(),
            manualDays: rm.manualDays[k],
            predecessor: rm.predecessors[k]
          };
        }),
        labor: clone(rm.labor),
        verticalDaysPerPackage: rm.verticalDays
      };
    }

    /**
     * Kết quả lộ trình để vẽ: từng bước (khối lượng, số ngày tính, số ngày dùng, nguồn, ngày bắt đầu và kết thúc) do computeRoadmap tính,
     * `errors` của lõi cộng lỗi hệ số lặp (field theo khuôn của lõi: startDate, holidays[i], labor.<mã>.<ô>, verticalDaysPerPackage,
     * steps[k].manualDays | quantity | predecessor, repeatFactor). Số ngày tính từ nhân lực bằng 0 hiện như trống (Excel để trống ô này),
     * lõi vẫn báo DAYS_ZERO. Chưa có số ngày nào thì tổng là 0 (ô Cộng của Excel).
     */
    function roadmapResult() {
      var input = roadmapInput();
      var out = Core.computeRoadmap(input);
      var repeat = Core.checkRepeatFactor(state.roadmap.repeatFactor);
      return {
        steps: plan.buoc.map(function (b, k) {
          var r = out.steps[k];
          return {
            no: k + 1, name: b.ten, basis: b.can_cu, unit: b.dvt, kind: b.loai_kl, disciplines: b.bo_mon.slice(), paymentRound: b.dot_thanh_toan,
            quantity: input.steps[k].quantity,
            daysFromLabor: r.daysFromLabor > 0 ? r.daysFromLabor : null,
            daysEffective: r.daysEffective, daysSource: r.daysSource, start: r.start, end: r.end
          };
        }),
        finishDate: out.finishDate,
        totalDays: out.totalDays === null ? 0 : out.totalDays,
        spanCalendarDays: out.spanCalendarDays,
        errors: repeat.error ? out.errors.concat([repeat.error]) : out.errors
      };
    }

    // ---- trạng thái giao diện (chọn tầng, mở/đóng bảng)

    function selectFloor(name) {
      var v = name || null;
      if (v !== null && !project.tang.some(function (f) { return f.ten === v; })) { return false; }
      if (state.selectedFloor === v) { return false; }
      state.selectedFloor = v;
      notify({ type: 'floor', name: v });
      return true;
    }

    function setOpen(key, open) {
      var v = !!open;
      if (!!state.open[key] === v) { return false; }
      state.open[key] = v;
      notify({ type: 'open', key: key, open: v });
      return true;
    }

    function toggleOpen(key) {
      setOpen(key, !state.open[key]);
      return !!state.open[key];
    }

    function setAllOpen(open) {
      var q = result().quote;
      var changed = false;
      q.sections.forEach(function (s) {
        if (!!state.open[s.code] !== !!open) { state.open[s.code] = !!open; changed = true; }
        s.blocks.forEach(function (b) {
          var key = s.code + '|' + b.name;
          if (!!state.open[key] !== !!open) { state.open[key] = !!open; changed = true; }
        });
      });
      if (changed) { notify({ type: 'open-all', open: !!open }); }
      return changed;
    }

    // ---- kết quả (tính lại bằng lõi, nhớ tạm tới lần đổi sau)

    /**
     * { option, referenceOption (phương án gốc tính chênh, theo dữ liệu dự án), quote, quotes, floors, payment, paymentError, lastPeriod, roadmap }. `roadmap` là null khi dữ liệu dự án không có khối lộ trình. Báo giá luôn tính được (đơn giá đã
     * kiểm khi nhập). Thanh toán có thể không lập được (lịch chưa có đợt nào có tỷ lệ): khi đó `payment` là null
     * và `paymentError` nêu lý do do lõi ném ra.
     */
    function result() {
      if (cache) { return cache; }
      var quotes = Core.computeAllOptions(project, state.prices);
      var quote = quotes.filter(function (q) { return q.option === state.option; })[0];
      var floors = Core.computeFloorBreakdown(project, state.prices, state.option);
      var payment = null;
      var paymentError = '';
      var variations = null;
      try {
        // phát sinh nhập chưa gồm VAT; lõi đổi sang giá trị gồm VAT theo đúng thuế suất của báo giá
        variations = Core.computeVariations(state.variations, quote.vatRate);
        payment = Core.computePayment({
          quoteValue: quote.total,
          schedule: state.schedule,
          period: state.period,
          progress: state.progress,
          voValue: variations.valueWithVat,
          voDone: variations.doneWithVat,
          paidActual: state.paidActual,
          voPaidBefore: state.extras.voPaidBefore,
          advanceRepayment: state.extras.advanceRepayment,
          otherDeduct: state.extras.otherDeduct,
          sectionE: state.sectionE,
          vatRate: quote.vatRate,
          retentionRate: state.extras.retentionRate
        });
      } catch (e) {
        paymentError = e.message;
      }
      cache = { option: state.option, referenceOption: Core.referenceOption(project), quote: quote, quotes: quotes, floors: floors, variations: variations, payment: payment, paymentError: paymentError, lastPeriod: lastPeriod(), roadmap: plan ? roadmapResult() : null };
      return cache;
    }

    function changedPrices() {
      return Object.keys(defaults).filter(function (c) { return state.prices[c] !== defaults[c]; });
    }

    function snapshot() {
      return {
        project: project.ma,
        option: state.option,
        prices: Object.assign({}, state.prices),
        period: state.period,
        progress: state.progress,
        schedule: clone(state.schedule),
        extras: Object.assign({}, state.extras),
        sectionE: Object.assign({}, state.sectionE),
        variations: clone(state.variations),
        paidActual: state.paidActual.slice(),
        roadmap: state.roadmap ? clone(state.roadmap) : null,
        selectedFloor: state.selectedFloor
      };
    }

    // ---- lưu / nạp bộ thông số

    /** Bộ đầu vào hiện tại ở dạng JSON thuần; `meta.savedAt` (chuỗi ISO) do nơi gọi truyền vào. */
    function exportParams(meta) {
      var r = result();
      var don_gia = {};
      Object.keys(state.prices).forEach(function (code) {
        var src = project.don_gia[code] || {};
        don_gia[code] = {
          ten: src.ten || code,
          gia_tri: state.prices[code],
          dvt: src.dvt || '',
          trang_thai: src.trang_thai || '',
          da_doi: state.prices[code] !== defaults[code]
        };
      });
      var out = {
        schema: SCHEMA,
        du_an: project.ma,
        ten_du_an: project.ten,
        luu_luc: (meta && meta.savedAt) || null,
        phuong_an: state.option,
        don_gia: don_gia,
        thanh_toan: {
          ky: state.period,
          thuc_hien: state.progress,
          giu_lai: state.extras.retentionRate,
          hoan_tra_tam_ung: state.extras.advanceRepayment,
          khau_tru_khac: state.extras.otherDeduct,
          muc_e: (function () { var o = {}; E_KEYS.forEach(function (k) { o[k[1]] = state.sectionE[k[0]]; }); return o; })(),
          da_tt_phat_sinh_ky_truoc: state.extras.voPaidBefore,
          da_thanh_toan_thuc_te: state.paidActual.slice(),
          phat_sinh: state.variations.map(function (v) {
            return { dien_giai: v.name, dvt: v.unit, khoi_luong: v.qty, don_gia: v.price, thuc_hien: v.progress };
          }),
          lich: clone(state.schedule)
        },
        tong_hop: r.quotes.map(function (q) {
          return { phuong_an: q.option, truoc_thue: Core.roundVnd(q.subtotal), thue: Core.roundVnd(q.vat), sau_thue: Core.roundVnd(q.total), dong_tren_m2: Core.roundVnd(q.perM2) };
        })
      };
      if (state.roadmap) { out.lo_trinh = roadmapParams(); }
      return out;
    }

    /** Khối `lo_trinh` của tệp thông số (ô trống là null; mọi ô đúng như đang nhập, kể cả ô sai chữ để nạp lại đúng nguyên trạng). */
    function roadmapParams() {
      var rm = state.roadmap;
      var labor = {};
      Object.keys(rm.labor).forEach(function (code) {
        labor[code] = {};
        LABOR_FIELDS.forEach(function (f) { labor[code][f[1]] = cellOut(rm.labor[code][f[0]]); });
      });
      return {
        ngay_bat_dau: cellOut(rm.startDate),
        ngay_nghi: rm.holidays.map(cellOut),
        nhan_luc: labor,
        ngay_cong_truc_dung: cellOut(rm.verticalDays),
        he_so_lap: cellOut(rm.repeatFactor),
        so_ngay_nhap_tay: rm.manualDays.map(cellOut),
        buoc_truoc: rm.predecessors.map(cellOut)
      };
    }

    /** Đọc khối `lo_trinh` của tệp: kiểm KHUÔN (kiểu ô, độ dài mảng, mã bộ môn); ô có chữ sai vẫn nạp để lõi báo đúng ô. */
    function readRoadmapParams(raw, errors) {
      var rm = emptyRoadmap();
      if (raw === undefined) { return rm; }
      if (!raw || typeof raw !== 'object' || Array.isArray(raw)) { errors.push('"lo_trinh" phải là đối tượng.'); return rm; }
      function cellOf(where, v) {
        if (v !== null && typeof v !== 'number' && typeof v !== 'string') { errors.push(where + ' = ' + JSON.stringify(v) + ': ô lộ trình chỉ nhận số, chữ hoặc null.'); return ''; }
        return roadmapCell(where, v);
      }
      function listOf(key, size, exact, assign) {
        var list = raw[key];
        if (list === undefined) { return; }
        var at = 'lo_trinh.' + key;
        if (!Array.isArray(list)) { errors.push(at + ' phải là mảng.'); return; }
        if (exact ? list.length !== size : list.length > size) {
          errors.push(at + ' có ' + list.length + ' phần tử, ' + (exact ? 'dự án có đúng ' + size + ' bước (tệp thuộc bản dữ liệu khác).' : 'tối đa ' + size + '.'));
          return;
        }
        list.forEach(function (v, i) { assign(i, cellOf(at + '[' + i + ']', v)); });
      }
      if (raw.ngay_bat_dau !== undefined) {
        if (raw.ngay_bat_dau !== null && typeof raw.ngay_bat_dau !== 'string') { errors.push('lo_trinh.ngay_bat_dau phải là chuỗi yyyy-mm-dd hoặc null.'); }
        else { rm.startDate = roadmapCell('lo_trinh.ngay_bat_dau', raw.ngay_bat_dau); }
      }
      listOf('ngay_nghi', rm.holidays.length, false, function (i, v) { rm.holidays[i] = v; });
      if (raw.nhan_luc !== undefined) {
        if (!raw.nhan_luc || typeof raw.nhan_luc !== 'object' || Array.isArray(raw.nhan_luc)) { errors.push('lo_trinh.nhan_luc phải là đối tượng {mã bộ môn: {nang_suat, so_nguoi}}.'); }
        else {
          Object.keys(raw.nhan_luc).forEach(function (code) {
            var entry = raw.nhan_luc[code];
            var at = 'lo_trinh.nhan_luc.' + code;
            if (!Object.prototype.hasOwnProperty.call(rm.labor, code)) { errors.push(at + ': bộ môn không có trong bảng nhân lực của dự án.'); return; }
            if (!entry || typeof entry !== 'object' || Array.isArray(entry)) { errors.push(at + ' phải là đối tượng {nang_suat, so_nguoi}.'); return; }
            LABOR_FIELDS.forEach(function (f) { if (entry[f[1]] !== undefined) { rm.labor[code][f[0]] = cellOf(at + '.' + f[1], entry[f[1]]); } });
          });
        }
      }
      if (raw.ngay_cong_truc_dung !== undefined) { rm.verticalDays = cellOf('lo_trinh.ngay_cong_truc_dung', raw.ngay_cong_truc_dung); }
      if (raw.he_so_lap !== undefined) { rm.repeatFactor = cellOf('lo_trinh.he_so_lap', raw.he_so_lap); }
      listOf('so_ngay_nhap_tay', rm.manualDays.length, true, function (i, v) { rm.manualDays[i] = v; });
      listOf('buoc_truoc', rm.predecessors.length, true, function (i, v) { rm.predecessors[i] = v; });
      return rm;
    }

    /**
     * Nạp lại bộ thông số đã lưu. Kiểm HẾT trước: có một lỗi thì không đổi gì và trả mọi lỗi (không đoán, không bỏ qua).
     * VAT và K_THUE trong tệp là TỶ LỆ trong [0, 1]; tệp cũ lưu VAT theo % (vd 8) bị báo lỗi kèm cách sửa.
     * Ô đơn giá mà tệp không có (tệp lưu trước khi dự án thêm ô mới) lấy giá trị mặc định của dự án và được nêu ở `notes` (chỉ có khi có ghi chú).
     * @returns {{ok:boolean, errors:string[], notes?:string[]}}
     */
    function importParams(obj) {
      var errors = [];
      if (!obj || typeof obj !== 'object') { return { ok: false, errors: ['Tệp thông số không phải đối tượng JSON.'] }; }
      if (obj.schema !== SCHEMA && obj.schema !== SCHEMA_V3 && obj.schema !== SCHEMA_V2 && obj.schema !== SCHEMA_V1) { errors.push('Sai khuôn tệp (cần schema ' + SCHEMA + ').'); }
      if (obj.du_an !== project.ma) { errors.push('Tệp thuộc dự án "' + obj.du_an + '", trang đang mở dự án "' + project.ma + '".'); }
      if (errors.length) { return { ok: false, errors: errors }; }

      var prices = Object.assign({}, defaults);
      var notes = [];
      if (obj.don_gia !== undefined) {
        if (!obj.don_gia || typeof obj.don_gia !== 'object') {
          errors.push('"don_gia" phải là đối tượng {mã: {gia_tri}}.');
        } else {
          var absent = Object.keys(defaults).filter(function (c) { return !Object.prototype.hasOwnProperty.call(obj.don_gia, c); });
          if (absent.length) { notes.push('Tệp thiếu ' + absent.length + ' ô đơn giá (' + absent.join(', ') + '): các ô đó dùng giá trị mặc định của dự án.'); }
          Object.keys(obj.don_gia).forEach(function (code) {
            var e = obj.don_gia[code];
            var raw = e && typeof e === 'object' ? e.gia_tri : e;
            try {
              prices[code] = checkedPrice(code, raw);
            } catch (err) {
              var hint = (Core.isRatioCode(project, code) && typeof raw === 'number' && raw > 1)
                ? ' Tệp lưu theo % (khuôn cũ): sửa ' + raw + ' thành ' + (raw / 100) + ' rồi nạp lại.' : '';
              errors.push(err.message + hint);
            }
          });
        }
      }

      var option = state.option;
      if (obj.phuong_an !== undefined) {
        if (hasOption(obj.phuong_an)) { option = obj.phuong_an; }
        else { errors.push('phuong_an = ' + JSON.stringify(obj.phuong_an) + ': không có trong dự án "' + project.ma + '".'); }
      }

      var tt = obj.thanh_toan === undefined ? {} : obj.thanh_toan;
      var schedule = state.schedule;
      var period = state.period;
      var progress = state.progress;
      var extras = Object.assign({}, state.extras);
      var sectionE = Object.assign({}, state.sectionE);
      var variations = clone(state.variations);
      var paidActual = state.paidActual.slice();
      var roadmap = plan ? readRoadmapParams(obj.lo_trinh, errors) : null;
      if (!tt || typeof tt !== 'object') {
        errors.push('"thanh_toan" phải là đối tượng.');
      } else {
        if (tt.lich !== undefined) {
          try { schedule = Core.padSchedule(tt.lich, SCHEDULE_SIZE).slice(0, SCHEDULE_SIZE); }
          catch (err) { errors.push(err.message); }
        }
        var last = 0;
        schedule.forEach(function (d) { if (d.ty_le > 0 && d.dot > last) { last = d.dot; } });
        var maxKy = last === 0 ? SCHEDULE_SIZE : last;
        if (tt.ky !== undefined) {
          if (typeof tt.ky === 'number' && Math.floor(tt.ky) === tt.ky && tt.ky >= 1 && tt.ky <= maxKy) { period = tt.ky; }
          else { errors.push('thanh_toan.ky = ' + JSON.stringify(tt.ky) + ': kỳ phải là số nguyên trong [1, ' + maxKy + '] theo lịch đã lưu.'); }
        } else if (last >= 1 && period > last) {
          period = last;
        }
        if (tt.thuc_hien !== undefined) {
          if (typeof tt.thuc_hien === 'number' && tt.thuc_hien >= 0 && tt.thuc_hien <= 1) { progress = tt.thuc_hien; }
          else { errors.push('thanh_toan.thuc_hien = ' + JSON.stringify(tt.thuc_hien) + ': phải là tỷ lệ trong [0, 1].'); }
        }
        [['giu_lai', 'retentionRate', 1], ['hoan_tra_tam_ung', 'advanceRepayment', Infinity],
          ['khau_tru_khac', 'otherDeduct', Infinity], ['da_tt_phat_sinh_ky_truoc', 'voPaidBefore', Infinity]].forEach(function (m) {
          var v = tt[m[0]];
          if (v === undefined) { return; }
          if (typeof v === 'number' && isFinite(v) && v >= 0 && v <= m[2]) { extras[m[1]] = v; }
          else { errors.push('thanh_toan.' + m[0] + ' = ' + JSON.stringify(v) + ': ' + (m[2] === 1 ? 'phải là tỷ lệ trong [0, 1].' : 'phải là số ≥ 0.')); }
        });
        // mục E: khuôn 4 ghi `muc_e` (6 dòng); khuôn 3 trở về trước ghi phạt, thưởng, hỗ trợ thành ba ô riêng → ánh xạ vào dòng tương ứng của mục E
        var eFrom = tt.muc_e;
        if (eFrom !== undefined && (!eFrom || typeof eFrom !== 'object')) {
          errors.push('thanh_toan.muc_e phải là đối tượng 6 dòng ' + E_KEYS.map(function (k) { return k[1]; }).join(', ') + '.');
        } else {
          sectionE = emptyE();
          E_KEYS.forEach(function (k) {
            var x = eFrom ? eFrom[k[1]] : undefined;
            if (x === undefined) { return; }
            if (typeof x === 'number' && isFinite(x) && x >= 0) { sectionE[k[0]] += x; }
            else { errors.push('thanh_toan.muc_e.' + k[1] + ' = ' + JSON.stringify(x) + ': phải là số tiền ≥ 0 (dương chưa VAT, dấu theo loại).'); }
          });
          [['phat', 'penalty'], ['thuong', 'bonus'], ['ho_tro', 'support']].forEach(function (m) {
            var x = tt[m[0]];
            if (x === undefined) { return; }
            if (typeof x === 'number' && isFinite(x) && x >= 0) { sectionE[m[1]] += x; }
            else { errors.push('thanh_toan.' + m[0] + ' = ' + JSON.stringify(x) + ': phải là số ≥ 0.'); }
          });
        }
        if (tt.da_thanh_toan_thuc_te !== undefined) {
          if (!Array.isArray(tt.da_thanh_toan_thuc_te)) {
            errors.push('thanh_toan.da_thanh_toan_thuc_te phải là mảng số theo đợt (null = mặc định).');
          } else {
            paidActual = emptyPaid();
            tt.da_thanh_toan_thuc_te.slice(0, SCHEDULE_SIZE).forEach(function (v, i) {
              if (v === null || v === undefined) { return; }
              if (typeof v === 'number' && isFinite(v) && v >= 0) { paidActual[i] = v; }
              else { errors.push('thanh_toan.da_thanh_toan_thuc_te[' + i + '] = ' + JSON.stringify(v) + ': phải là số ≥ 0 hoặc null.'); }
            });
          }
        }
        if (tt.phat_sinh !== undefined) {
          if (!Array.isArray(tt.phat_sinh)) {
            errors.push('thanh_toan.phat_sinh phải là mảng các dòng phát sinh.');
          } else {
            variations = emptyVariations();
            tt.phat_sinh.slice(0, VARIATION_ROWS).forEach(function (v, i) {
              var at = 'thanh_toan.phat_sinh[' + i + ']';
              if (!v || typeof v !== 'object') { errors.push(at + ' phải là đối tượng.'); return; }
              variations[i].name = v.dien_giai ? String(v.dien_giai) : '';
              variations[i].unit = v.dvt ? String(v.dvt) : '';
              [['khoi_luong', 'qty', Infinity], ['don_gia', 'price', Infinity], ['thuc_hien', 'progress', 1]].forEach(function (m) {
                var x = v[m[0]];
                if (x === undefined) { return; }
                if (typeof x === 'number' && isFinite(x) && x >= 0 && x <= m[2]) { variations[i][m[1]] = x; }
                else { errors.push(at + '.' + m[0] + ' = ' + JSON.stringify(x) + ': ' + (m[2] === 1 ? 'phải là tỷ lệ trong [0, 1].' : 'phải là số ≥ 0.')); }
              });
            });
          }
        }
      }
      if (!errors.length) {
        try { Core.assertVatRange(project, prices); } catch (err) { errors.push(err.message); }
      }
      if (errors.length) { return { ok: false, errors: errors }; }

      state.roadmap = roadmap;
      state.variations = variations;
      state.sectionE = sectionE;
      state.paidActual = paidActual;
      state.prices = prices;
      state.option = option;
      state.schedule = schedule;
      state.period = period;
      state.progress = progress;
      state.extras = extras;
      notify({ type: 'import' });
      return notes.length ? { ok: true, errors: [], notes: notes } : { ok: true, errors: [] };
    }

    function subscribe(fn) {
      listeners.push(fn);
      return function unsubscribe() {
        var i = listeners.indexOf(fn);
        if (i >= 0) { listeners.splice(i, 1); }
      };
    }

    return {
      project: project,
      defaults: defaults,
      defaultSchedule: defaultSchedule,
      getState: snapshot,
      getResult: result,
      getRawState: function () { return state; },
      changedPrices: changedPrices,
      setOption: setOption,
      setPrice: setPrice,
      setPrices: setPrices,
      resetPrices: resetPrices,
      setPeriod: setPeriod,
      setProgress: setProgress,
      setScheduleField: setScheduleField,
      resetSchedule: resetSchedule,
      setExtra: setExtra,
      setSectionE: setSectionE,
      setVariation: setVariation,
      setPaidActual: setPaidActual,
      resetPaidActual: resetPaidActual,
      hasRoadmap: function () { return !!plan; },
      setRoadmapStart: setRoadmapStart,
      setRoadmapHoliday: setRoadmapHoliday,
      setRoadmapLabor: setRoadmapLabor,
      setRoadmapVerticalDays: setRoadmapVerticalDays,
      setRoadmapRepeat: setRoadmapRepeat,
      setRoadmapManualDays: setRoadmapManualDays,
      setRoadmapPredecessor: setRoadmapPredecessor,
      resetRoadmap: resetRoadmap,
      selectFloor: selectFloor,
      setOpen: setOpen,
      toggleOpen: toggleOpen,
      setAllOpen: setAllOpen,
      exportParams: exportParams,
      importParams: importParams,
      subscribe: subscribe
    };
  }

  return { SCHEMA: SCHEMA, SCHEMA_V3: SCHEMA_V3, SCHEMA_V2: SCHEMA_V2, SCHEMA_V1: SCHEMA_V1, VARIATION_ROWS: VARIATION_ROWS, SCHEDULE_SIZE: SCHEDULE_SIZE, createStore: createStore };
}));
