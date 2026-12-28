/*!
 * bao-gia-core.js — LÕI TÍNH GIÁ BÁO GIÁ BIM (hàm thuần, không đụng giao diện)
 *
 * Kiểu UMD: mở bằng <script> trên file:// thì gắn vào biến toàn cục LPBaoGiaCore;
 * trong Node thì require('./bao-gia-core.js'). Không đọc biến nào của trình duyệt,
 * không gọi mạng, không ghi đĩa: cùng đầu vào luôn ra cùng kết quả.
 *
 * Công thức khớp file Excel báo giá, xem web/README.md:
 *   S = tổng dt_san; S_k = tổng dt_san của khối k; MEP = tổng đơn giá các hệ cơ điện của dự án.
 *   Mục kiến trúc: S_k × (KT + KC) cho từng khối, mọi phương án.
 *   Mục cơ điện của một khối: dt_san × đơn_giá_hệ × tỷ_lệ_khối, cho từng hệ của dự án (`he_co_dien`).
 *   Phương án có giảm trừ (`phuong_an[].giam_tru`): tỷ_lệ_đế = 1 − (TMDV_đế × K_THUE) / S_đế
 *                                                    tỷ_lệ_tháp = 1 − (LOAI_CAN × GIA_CAN + SL_COPY × COPY_CAN) / (S_tháp × MEP)
 *   Phương án có phối hợp (`phuong_an[].phoi_hop`): thêm XD, CB cho mọi khu vực cơ điện trong phạm vi; mục trục đứng = SL_TD × TD khi
 *   `phuong_an[].truc_dung` (không khai thì đi cùng `phoi_hop`).
 *   Chi phí theo gói (`chi_phi_goi`, chỉ khi dự án khai): mỗi dòng = số lượng × giá gói, có ở MỌI phương án; mã số lượng và mã giá đọc từ dữ liệu.
 * HÌNH DẠNG dự án (số phương án, hệ cơ điện, khối và vai trò, mục A.., số tháp) đọc từ dữ liệu `data/<mã>.js` do
 * scripts/xuat_web.py xuất từ du_an/<mã>.py; lõi không giữ tên khối hay mã hệ nào của một dự án cụ thể.
 */
(function (root, factory) {
  'use strict';
  if (typeof module === 'object' && module && module.exports) {
    module.exports = factory();
  } else {
    root.LPBaoGiaCore = factory();
  }
}(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  var VERSION = '1.0.0';
  /** Sai số khi so sánh tỷ lệ (giống Excel: 0,000001). */
  var EPS = 1e-6;

  /** Vai trò của một khối (trường `khoi[].vai_tro` trong dữ liệu dự án); chỉ đế và tháp quyết định công thức giảm trừ. */
  var ROLE = Object.freeze({ BASEMENT: 'ham', PODIUM: 'de', TOWER: 'thap', ROOF: 'mai', OTHER: 'khac' });

  /** Loại mục của form báo giá (trường `muc[].loai`). */
  var SECTION_KIND = Object.freeze({ ARCH: 'kien_truc', MEP: 'co_dien', VERTICAL: 'truc_dung', PACKAGE: 'goi' });

  /** Mã đơn giá theo QUY ƯỚC FORM (không theo hình dạng dự án): xây dựng, phối hợp, giảm trừ. Mã từng hệ cơ điện do dự án đặt (`he_co_dien`). */
  var BASE_PRICE_CODES = Object.freeze(['KT', 'KC']);
  var CLASH_PRICE_CODES = Object.freeze(['XD', 'CB']);   // phương án có phối hợp (phoi_hop)
  var VERTICAL_PRICE_CODES = Object.freeze(['TD', 'SL_TD']);   // phương án có combine trục đứng (truc_dung, mặc định = phoi_hop)
  var COMBINE_PRICE_CODES = Object.freeze(CLASH_PRICE_CODES.concat(VERTICAL_PRICE_CODES));
  var TOWER_DEDUCT_CODES = Object.freeze(['LOAI_CAN', 'GIA_CAN', 'COPY_CAN', 'SL_COPY']);
  var PODIUM_DEDUCT_CODES = Object.freeze(['K_THUE']);

  var PAYMENT_TYPES = Object.freeze({ ADVANCE: 'Tạm ứng', PAY: 'Thanh toán' });

  /** Mục E của Bill: 6 dòng, nhập số dương chưa VAT; dấu theo loại (−: khấu trừ, phạt, phí; +: thưởng, hỗ trợ). */
  var SECTION_E_LINES = Object.freeze([
    Object.freeze({ key: 'materialsDeduction', label: 'Khấu trừ Vật tư phụ', sign: -1 }),
    Object.freeze({ key: 'ppeDeduction', label: 'Khấu trừ BHLĐ', sign: -1 }),
    Object.freeze({ key: 'bonus', label: 'Thưởng', sign: 1 }),
    Object.freeze({ key: 'penalty', label: 'Phạt tiến độ, chất lượng', sign: -1 }),
    Object.freeze({ key: 'support', label: 'Hỗ trợ', sign: 1 }),
    Object.freeze({ key: 'managementFee', label: 'Phí quản lý', sign: -1 })
  ]);

  // ------------------------------------------------------------------ tiện ích

  /** Ép về số hữu hạn; không phải số thì trả `fallback`. */
  function num(x, fallback) {
    var n = (typeof x === 'number') ? x : (typeof x === 'string' && x.trim() !== '' ? Number(x) : NaN);
    return isFinite(n) ? n : (fallback === undefined ? 0 : fallback);
  }

  /** Làm tròn tới đồng, có chặn sai số nhị phân (x.4999999 do cộng dồn). */
  function roundVnd(x) {
    var v = Math.round(num(x) * 1e4) / 1e4;
    return v < 0 ? -Math.round(-v) : Math.round(v);   // nửa làm tròn ra xa số 0, như ROUND(x, 0) của Excel
  }

  /** Hiển thị giá trị gây lỗi: số in nguyên (kể cả NaN), chuỗi đặt trong nháy kép. */
  function shown(value) {
    if (typeof value === 'number') { return String(value); }
    if (typeof value === 'string') { return JSON.stringify(value); }
    if (value === undefined) { return 'undefined'; }
    try { return JSON.stringify(value); } catch (e) { return String(value); }
  }

  /**
   * Ném lỗi của lõi. Thông báo luôn nêu tên tham số và giá trị: "<tên> = <giá trị>: <lý do>".
   * Lỗi mang thêm `param` và `value` để nơi gọi bắt theo tên.
   */
  function fail(param, value, reason) {
    var err = new Error(param + ' = ' + shown(value) + ': ' + reason);
    err.name = 'LPBaoGiaError';
    err.param = param;
    err.value = value;
    throw err;
  }

  /** Số hữu hạn từ số hoặc chuỗi số; mọi thứ khác (rỗng, chữ, NaN, Infinity, null) là lỗi. */
  function strictNumber(param, value) {
    var n = (typeof value === 'number') ? value
      : ((typeof value === 'string' && value.trim() !== '') ? Number(value) : NaN);
    if (!isFinite(n)) { fail(param, value, 'không phải số hợp lệ.'); }
    return n;
  }

  /** Tỷ lệ trong [0, 1] (0,08 = 8 %). */
  function strictRatio(param, value) {
    var n = strictNumber(param, value);
    if (n < 0 || n > 1) {
      fail(param, value, 'phải là tỷ lệ trong [0, 1] (0,08 = 8 %); không nhận số phần trăm như 8.');
    }
    return n;
  }

  /**
   * Thuế suất VAT dưới dạng tỷ lệ. Chỉ nhận tỷ lệ trong [0, VAT_MAX] (mặc định 0,2; 0,08 = 8 %);
   * ngoài khoảng đó, hoặc không phải số, thì ném lỗi "LỆCH: thuế suất ngoài 0–20 %" (không đoán "lớn hơn 1 là phần trăm").
   */
  function vatToRate(v, max, shownMax, label) {
    var name = label || 'VAT';
    var n = strictNumber(name, v);
    var top = max === undefined ? VAT_MAX_DEFAULT : max;
    if (n < 0 || n > top) {
      fail(name, v, vatOutOfRangeText(shownMax === undefined ? top : shownMax) + (n > 1 ? ' (nhập tỷ lệ: 0,08 = 8 %, không nhập 8)' : '') + '.');
    }
    return n;
  }

  // ------------------------------------------------------------------ định dạng

  /** Số tiền đồng, ngăn nghìn bằng dấu chấm, làm tròn tới đồng: 1695467000 → "1.695.467.000". */
  function formatVnd(n) {
    var v = num(n);
    var r = Math.round(v);
    var s = String(Math.abs(r)).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
    return (r < 0 ? '-' : '') + s;
  }

  /** Số có phần thập phân kiểu Việt (dấu phẩy), bỏ số 0 thừa: (1234.5, 1) → "1.234,5". */
  function formatNumber(n, digits) {
    var d = digits === undefined ? 0 : digits;
    var v = num(n);
    var neg = v < 0;
    var fixed = Math.abs(v).toFixed(d);
    var parts = fixed.split('.');
    var intPart = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, '.');
    var out = intPart;
    if (parts.length > 1) {
      var frac = parts[1].replace(/0+$/, '');
      if (frac) { out += ',' + frac; }
    }
    if (out === '0') { neg = false; }
    return (neg ? '-' : '') + out;
  }

  /** Tỷ lệ → phần trăm: (0.5824, 1) → "58,2 %". */
  function formatPercent(ratio, digits) {
    return formatNumber(num(ratio) * 100, digits === undefined ? 1 : digits) + ' %';
  }

  // ------------------------------------------------------------------ dữ liệu dự án

  /** Bảng đơn giá mặc định: mã → giá trị, lấy từ `project.don_gia[mã].gia_tri`. */
  function defaultPrices(project) {
    var out = {};
    var dg = (project && project.don_gia) || {};
    Object.keys(dg).forEach(function (code) { out[code] = num(dg[code] && dg[code].gia_tri); });
    return out;
  }

  /** Mã đơn giá luôn là TỶ LỆ trong [0, 1]; ngoài ra mọi mã có `dvt` là "tỷ lệ" trong dữ liệu dự án. */
  var RATIO_CODES = Object.freeze(['VAT', 'VAT_MAX', 'K_THUE']);

  /** Thuế suất tối đa hợp lệ khi dữ liệu không khai báo `VAT_MAX` (0,2 = 20 %). */
  var VAT_MAX_DEFAULT = 0.2;
  /** Chữ báo của các ô Kiểm, đúng nguyên văn bản Excel (sheet DON_GIA, THANH_TOAN). */
  var VAT_OUT_OF_RANGE_PREFIX = 'LỆCH: thuế suất ngoài 0–';
  var VAT_UNSET_TEXT = 'Chờ chốt: thuế suất đang 0 %';
  var PRICE_MISSING_TEXT = 'LỆCH: có đơn giá bắt buộc trống, bằng 0 hoặc âm';
  var RANGE_REASON = 'có % thực hiện ngoài 0–100 % hoặc khối lượng, đơn giá, số tiền âm';
  var REPAY_REASON = 'hoàn trả vượt số tạm ứng';
  var VO_PAID_REASON = 'đã trả cho phát sinh vượt giá trị phát sinh';
  var RANGE_TEXT = 'LỆCH: ' + RANGE_REASON;
  /** Đơn giá mô hình bắt buộc phải > 0 (KT, KC và từng hệ cơ điện của dự án, xem modelPriceCodes): thiếu một cái là tổng tụt im lặng. */

  /** Thuế suất tối đa: `prices.VAT_MAX` nếu có, không thì `don_gia.VAT_MAX` của dự án, không thì 0,2. */
  function vatMaxOf(project, prices) {
    if (prices && Object.prototype.hasOwnProperty.call(prices, 'VAT_MAX')) { return num(prices.VAT_MAX, VAT_MAX_DEFAULT); }
    var meta = project && project.don_gia && project.don_gia.VAT_MAX;
    return meta && isFinite(meta.gia_tri) ? Number(meta.gia_tri) : VAT_MAX_DEFAULT;
  }

  /** Câu báo thuế suất ngoài khoảng, ví dụ "LỆCH: thuế suất ngoài 0–20 %". */
  function vatOutOfRangeText(max) {
    return VAT_OUT_OF_RANGE_PREFIX + formatPercent(max, 2);
  }

  /** Mã này có phải là tỷ lệ (0,08 = 8 %) không. */
  function isRatioCode(project, code) {
    if (RATIO_CODES.indexOf(code) >= 0) { return true; }
    var meta = project && project.don_gia && project.don_gia[code];
    return !!meta && meta.dvt === 'tỷ lệ';
  }

  /**
   * Kiểm một đơn giá và trả số đã chuẩn hóa. Ném lỗi nêu mã và giá trị khi:
   * không phải số (NaN, rỗng, chữ, null), số âm, mã tỷ lệ (K_THUE) ngoài [0, 1], hoặc VAT ngoài [0, VAT_MAX].
   */
  function checkPrice(project, code, value) {
    var label = 'Đơn giá ' + code;
    try {
      if (code === 'VAT') {
        // ngoài [0, 1] thì chắc chắn sai; khoảng (VAT_MAX, 1] do assertVatRange xét sau khi gộp với VAT_MAX người dùng đổi
        return vatToRate(value, 1, vatMaxOf(project), label);
      }
      if (code === 'VAT_MAX') {
        var m = strictNumber(label, value);
        if (!(m > 0 && m <= 1)) { fail(label, value, 'thuế suất tối đa phải là tỷ lệ trong (0, 1] (0,2 = 20 %).'); }
        return m;
      }
      if (isRatioCode(project, code)) { return strictRatio(label, value); }
      var n = strictNumber(label, value);
      if (n < 0) { fail(label, value, 'không được âm.'); }
      return n;
    } catch (e) {
      e.priceCode = code;
      throw e;
    }
  }

  /**
   * Gộp đơn giá người dùng đè lên mặc định, kèm danh sách mã lạ.
   * Giá không hợp lệ thì ném lỗi (xem checkPrice); mã không có trong dự án không làm đổi số nào,
   * được trả ở `unknown` để nơi gọi cảnh báo.
   */
  function resolvePricesDetailed(project, prices) {
    var out = defaultPrices(project);
    var unknown = [];
    if (prices !== undefined && prices !== null) {
      if (typeof prices !== 'object') { fail('prices', prices, 'phải là đối tượng {mã: giá trị}.'); }
      Object.keys(prices).forEach(function (code) {
        if (!Object.prototype.hasOwnProperty.call(out, code)) { unknown.push(code); return; }
        out[code] = checkPrice(project, code, prices[code]);
      });
    }
    assertVatRange(project, out);
    return { prices: out, unknown: unknown };
  }

  /**
   * Kiểm chéo thuế suất với VAT_MAX của chính bộ giá này (người dùng có thể đổi cả hai):
   * VAT < 0 hoặc > VAT_MAX thì ném lỗi "LỆCH: thuế suất ngoài 0–20 %".
   */
  function assertVatRange(project, p) {
    if (!p || !Object.prototype.hasOwnProperty.call(p, 'VAT')) { return; }
    var max = vatMaxOf(project, p);
    if (p.VAT < 0 || p.VAT > max) {
      try { fail('Đơn giá VAT', p.VAT, vatOutOfRangeText(max) + '.'); } catch (e) { e.priceCode = 'VAT'; throw e; }
    }
  }

  /** Gộp đơn giá người dùng đè lên mặc định; giá không hợp lệ thì ném lỗi nêu mã đơn giá. */
  function resolvePrices(project, prices) {
    return resolvePricesDetailed(project, prices).prices;
  }

  // ------------------------------------------------------------------ hình dạng dự án (đọc từ dữ liệu, không gõ cứng)

  function floorsOf(project) {
    return (project && Array.isArray(project.tang)) ? project.tang : [];
  }

  /** Các khối theo thứ tự của dữ liệu: [{ten, vai_tro}]. */
  function blocksOf(project) {
    return (project && Array.isArray(project.khoi)) ? project.khoi : [];
  }

  /** Tên khối đầu tiên có vai trò `role` (ROLE.*); null nếu dự án không có khối nào như vậy. */
  function blockByRole(project, role) {
    var list = blocksOf(project);
    for (var i = 0; i < list.length; i++) {
      if (list[i].vai_tro === role) { return list[i].ten; }
    }
    return null;
  }

  /** Vai trò của khối tên `name` (ROLE.OTHER nếu không có trong danh sách khối). */
  function roleOf(project, name) {
    var list = blocksOf(project);
    for (var i = 0; i < list.length; i++) {
      if (list[i].ten === name) { return list[i].vai_tro; }
    }
    return ROLE.OTHER;
  }

  /** Các hệ cơ điện theo thứ tự dòng trên form báo giá: [{ma, ten, nhan}]. */
  function systemsOf(project) {
    return (project && Array.isArray(project.he_co_dien)) ? project.he_co_dien : [];
  }

  function systemCodes(project) {
    return systemsOf(project).map(function (s) { return s.ma; });
  }

  /** Mã các hệ cơ điện theo thứ tự dòng ở bảng đơn giá (thứ tự khoá của `don_gia`): dùng để cộng đơn giá hệ và để ghi nhãn "P + M + F + E". */
  function systemCodesInPriceOrder(project) {
    var codes = systemCodes(project);
    var dg = (project && project.don_gia) || {};
    return Object.keys(dg).filter(function (c) { return codes.indexOf(c) >= 0; });
  }

  /** Đơn giá cơ điện riêng theo khối (`gia_rieng_khoi`): [{khoi, ma_he:{mã hệ: mã riêng}, ma_cong, ma_so_chot}]; dự án không khai thì rỗng. */
  function ownPricesOf(project) {
    return (project && Array.isArray(project.gia_rieng_khoi)) ? project.gia_rieng_khoi : [];
  }

  /** Đơn giá riêng của khối `khoi` (null nếu khối dùng đơn giá chung). */
  function ownPriceOf(project, khoi) {
    var list = ownPricesOf(project);
    for (var i = 0; i < list.length; i++) {
      if (list[i].khoi === khoi) { return list[i]; }
    }
    return null;
  }

  /** Mã đơn giá của hệ `systemCode` ở khối `khoi`: mã riêng nếu khối có đơn giá riêng và khai mã cho hệ đó, không thì mã chung. */
  function systemPriceCode(project, khoi, systemCode) {
    var own = ownPriceOf(project, khoi);
    return (own && own.ma_he && own.ma_he[systemCode]) ? own.ma_he[systemCode] : systemCode;
  }

  /** Mọi mã đơn giá riêng theo khối, theo thứ tự dòng ở bảng đơn giá (thứ tự khoá của `don_gia`). */
  function ownPriceCodesInPriceOrder(project, khoi) {
    var wanted = [];
    ownPricesOf(project).forEach(function (own) {
      if (khoi !== undefined && own.khoi !== khoi) { return; }
      Object.keys(own.ma_he || {}).forEach(function (s) { wanted.push(own.ma_he[s]); });
    });
    var dg = (project && project.don_gia) || {};
    return Object.keys(dg).filter(function (c) { return wanted.indexOf(c) >= 0; });
  }

  /** Tỷ lệ phòng kỹ thuật theo khu vực (`ty_le_phong_kt`): [{khoi, nhom, ma}]; dự án không khai thì rỗng. */
  function roomRatesOf(project) {
    return (project && Array.isArray(project.ty_le_phong_kt)) ? project.ty_le_phong_kt : [];
  }

  /** Mã tỷ lệ phòng kỹ thuật của khu vực (khối, nhóm mặt bằng); null nếu khu vực không có tỷ lệ riêng. */
  function roomRateCodeOf(project, khoi, nhom) {
    var list = roomRatesOf(project);
    for (var i = 0; i < list.length; i++) {
      if (list[i].khoi === khoi && list[i].nhom === nhom) { return list[i].ma; }
    }
    return null;
  }

  /** Chi phí theo gói (`chi_phi_goi`): { ten (tên khối trên form), dong[{ten, dvt, ma_sl, ma_gia}] }; null nếu dự án không khai. */
  function packagesOf(project) {
    var pk = project && project.chi_phi_goi;
    return (pk && typeof pk === 'object' && !Array.isArray(pk) && Array.isArray(pk.dong)) ? pk : null;
  }

  /** Mọi mã đơn giá của chi phí theo gói (mã số lượng rồi mã giá của từng dòng, không lặp); rỗng nếu dự án không khai. */
  function packageCodes(project) {
    var pk = packagesOf(project);
    var out = [];
    (pk ? pk.dong : []).forEach(function (d) {
      [d && d.ma_sl, d && d.ma_gia].forEach(function (c) { if (typeof c === 'string' && out.indexOf(c) < 0) { out.push(c); } });
    });
    return out;
  }

  /** Đơn giá mô hình bắt buộc phải > 0: kiến trúc, kết cấu, từng hệ cơ điện của dự án và đơn giá cơ điện riêng của từng khối. */
  function modelPriceCodes(project) {
    return BASE_PRICE_CODES.concat(systemCodesInPriceOrder(project), ownPriceCodesInPriceOrder(project));
  }

  /** Các tháp theo thứ tự của dữ liệu: [{ten, truong}]; `truong` là khoá số căn trong từng tầng. */
  function towersOf(project) {
    return (project && Array.isArray(project.thap)) ? project.thap : [];
  }

  function optionsOf(project) {
    return (project && Array.isArray(project.phuong_an)) ? project.phuong_an : [];
  }

  function optionInfo(project, option) {
    var list = optionsOf(project);
    for (var i = 0; i < list.length; i++) {
      if (list[i].so === option) { return list[i]; }
    }
    return null;
  }

  /** Phương án có combine trục đứng không: `truc_dung` nếu dữ liệu khai, không thì đi cùng `phoi_hop`. */
  function optionVertical(info) {
    return typeof info.truc_dung === 'boolean' ? info.truc_dung : !!info.phoi_hop;
  }

  /**
   * Quy tắc của một phương án, đọc từ dữ liệu dự án (`phuong_an[].phoi_hop`, `truc_dung`, `giam_tru`):
   *  combine  — có xử lý xung đột (XD) và bản vẽ combine (CB) ở mọi khu vực cơ điện trong phạm vi;
   *  vertical — có mục trục đứng (SL_TD × TD): `truc_dung`, không khai thì bằng `phoi_hop`;
   *  deduct   — giảm trừ phần không dựng bằng tỷ lệ khối đế và khối tháp;
   *  servicesByRatio — xung đột, bản vẽ combine nhân cùng tỷ lệ khối với cơ điện (`phoi_hop_theo_ty_le`): chỉ tính trên phần có dựng.
   *  blocks   — các khối phương án dựng mô hình (`khoi`); null = mọi khối;
   *  packageCodes — mã số lượng gói riêng của phương án (`ma_sl_rieng`: mã chung → mã riêng).
   * Phương án không có trong dự án thì ném lỗi.
   */
  function optionRule(project, option) {
    var info = optionInfo(project, option);
    if (!info) {
      var have = optionsOf(project).map(function (pa) { return pa.so; });
      fail('option', option, 'Phương án ' + option + ' không có trong dự án ' + (project && project.ma) + ' (có phương án ' + have.join(', ') + ').');
    }
    return { combine: !!info.phoi_hop, vertical: optionVertical(info), deduct: !!info.giam_tru, servicesByRatio: info.phoi_hop_theo_ty_le === true, blocks: Array.isArray(info.khoi) ? info.khoi.slice() : null, packageCodes: info.ma_sl_rieng || {} };
  }

  /** Khối có thuộc phạm vi dựng mô hình của phương án không. */
  function coversBlock(rules, khoi) { return rules.blocks === null || rules.blocks.indexOf(khoi) >= 0; }

  /** Số phương án gốc để tính chênh (`phuong_an_goc` của dữ liệu dự án). */
  function referenceOption(project) {
    return project.phuong_an_goc;
  }

  /** Mã đơn giá phải có trong `don_gia`: tuỳ hình dạng dự án (hệ cơ điện, phương án có phối hợp, phương án có giảm trừ và vai trò khối đế, tháp). */
  function requiredPriceCodes(project) {
    var codes = BASE_PRICE_CODES.concat(systemCodes(project), ['VAT']);
    ownPricesOf(project).forEach(function (own) { Object.keys(own.ma_he || {}).forEach(function (s) { codes.push(own.ma_he[s]); }); });
    roomRatesOf(project).forEach(function (r, i) { codes.push(r.ma); if (i === 0) { codes.push('PKT'); } });
    codes = codes.concat(packageCodes(project));
    var list = optionsOf(project);
    list.forEach(function (pa) { var own = (pa && pa.ma_sl_rieng) || {}; Object.keys(own).forEach(function (c) { codes.push(own[c]); }); });
    if (list.some(function (pa) { return pa && pa.phoi_hop; })) { codes = codes.concat(CLASH_PRICE_CODES); }
    if (list.some(function (pa) { return pa && optionVertical(pa); })) { codes = codes.concat(VERTICAL_PRICE_CODES); }
    if (list.some(function (pa) { return pa && pa.giam_tru; })) {
      if (blockByRole(project, ROLE.TOWER) !== null) { codes = codes.concat(TOWER_DEDUCT_CODES); }
      if (blockByRole(project, ROLE.PODIUM) !== null) { codes = codes.concat(PODIUM_DEDUCT_CODES); }
    }
    return codes;
  }

  function zeros(n) {
    var out = [];
    for (var i = 0; i < n; i++) { out.push(0); }
    return out;
  }

  function sumList(list) {
    var t = 0;
    for (var i = 0; i < list.length; i++) { t += list[i]; }
    return t;
  }

  /**
   * Tổng diện tích và số liệu theo từng khối:
   * { total, byKhoi: { [khối]: { area, tmdv, floors, apartmentsByTower[], apartments } } }.
   * `apartmentsByTower` có một phần tử cho mỗi tháp của `project.thap`, cùng thứ tự.
   */
  function areaSummary(project) {
    var byKhoi = {};
    var towers = towersOf(project);
    function blank() { return { area: 0, tmdv: 0, floors: 0, apartmentsByTower: zeros(towers.length), apartments: 0 }; }
    blocksOf(project).forEach(function (b) { byKhoi[b.ten] = blank(); });
    var total = 0;
    floorsOf(project).forEach(function (f) {
      var b = byKhoi[f.khoi] || (byKhoi[f.khoi] = blank());
      var a = num(f.dt_san);
      b.area += a;
      b.tmdv += num(f.dt_tmdv);
      b.floors += 1;
      towers.forEach(function (t, i) { b.apartmentsByTower[i] += num(f[t.truong]); });
      b.apartments = sumList(b.apartmentsByTower);
      total += a;
    });
    return { total: total, byKhoi: byKhoi };
  }

  /**
   * Gom các tầng của một khối theo nhóm mặt bằng điển hình (`nhom`), giữ thứ tự xuất hiện.
   * Khối không truyền (null) thì gom mọi tầng.
   * @returns {Array<{name, khoi, floors:string[], area, tmdv, apartmentsByTower:number[], apartments}>}
   */
  function groupFloors(project, khoi) {
    var order = [];
    var map = {};
    var towers = towersOf(project);
    floorsOf(project).forEach(function (f) {
      if (khoi && f.khoi !== khoi) { return; }
      var key = f.khoi + '|' + f.nhom;
      var g = map[key];
      if (!g) {
        g = map[key] = { name: f.nhom, khoi: f.khoi, floors: [], area: 0, tmdv: 0, apartmentsByTower: zeros(towers.length), apartments: 0 };
        order.push(g);
      }
      g.floors.push(f.ten);
      g.area += num(f.dt_san);
      g.tmdv += num(f.dt_tmdv);
      towers.forEach(function (t, i) { g.apartmentsByTower[i] += num(f[t.truong]); });
      g.apartments = sumList(g.apartmentsByTower);
    });
    return order;
  }

  /** Các nhóm mặt bằng điển hình của khối có vai trò tháp (13 nhóm ở dự án DA1); rỗng nếu dự án không có khối tháp. */
  function groupTowerFloors(project) {
    var name = blockByRole(project, ROLE.TOWER);
    return name === null ? [] : groupFloors(project, name);
  }

  /** Tên của các trường hình dạng mà dữ liệu khuôn cũ (trước khi tách hình dạng ra khỏi lõi) chưa có. */
  var SHAPE_FIELDS = Object.freeze(['khoi', 'thap', 'he_co_dien', 'muc']);

  /** Lỗi của các trường hình dạng (khoi, thap, he_co_dien, muc, phuong_an[].phoi_hop/giam_tru/truc_dung, phuong_an_goc); ghi vào `errs`. */
  function validateShape(project, errs, isNum) {
    function isStr(x) { return typeof x === 'string' && x !== ''; }
    function isArr(key) {
      if (!Array.isArray(project[key])) { errs.push('"' + key + '" phải là mảng.'); return false; }
      return true;
    }
    var names = [];
    var roles = Object.keys(ROLE).map(function (k) { return ROLE[k]; });
    if (isArr('khoi')) {
      if (project.khoi.length === 0) { errs.push('"khoi" phải có ít nhất một khối.'); }
      project.khoi.forEach(function (b, i) {
        var tag = 'khoi[' + i + ']';
        if (!b || !isStr(b.ten)) { errs.push(tag + ': thiếu "ten" (tên khối, chuỗi không rỗng).'); return; }
        if (names.indexOf(b.ten) >= 0) { errs.push(tag + ': tên khối "' + b.ten + '" bị lặp.'); }
        if (roles.indexOf(b.vai_tro) < 0) { errs.push(tag + ' (' + b.ten + '): "vai_tro" phải là một trong ' + roles.join(' | ') + ' (nhận ' + shown(b.vai_tro) + ').'); }
        names.push(b.ten);
      });
      [ROLE.PODIUM, ROLE.TOWER].forEach(function (role) {
        if (project.khoi.filter(function (b) { return b && b.vai_tro === role; }).length > 1) { errs.push('khoi: chỉ được một khối có vai_tro "' + role + '".'); }
      });
    }
    var towerFields = [];
    if (isArr('thap')) {
      project.thap.forEach(function (t, i) {
        var tag = 'thap[' + i + ']';
        if (!t || !isStr(t.ten) || !isStr(t.truong)) { errs.push(tag + ': cần {ten, truong} là chuỗi không rỗng.'); return; }
        if (towerFields.indexOf(t.truong) >= 0) { errs.push(tag + ': trường số căn "' + t.truong + '" bị lặp.'); }
        towerFields.push(t.truong);
      });
    }
    if (isArr('he_co_dien')) {
      var codes = [];
      if (project.he_co_dien.length === 0) { errs.push('"he_co_dien" phải có ít nhất một hệ cơ điện.'); }
      project.he_co_dien.forEach(function (s, i) {
        var tag = 'he_co_dien[' + i + ']';
        if (!s || !isStr(s.ma) || !isStr(s.ten) || typeof s.nhan !== 'string') { errs.push(tag + ': cần {ma, ten, nhan} là chuỗi (ma, ten không rỗng).'); return; }
        if (codes.indexOf(s.ma) >= 0) { errs.push(tag + ': mã hệ "' + s.ma + '" bị lặp.'); }
        if (project.don_gia && typeof project.don_gia === 'object' && !project.don_gia[s.ma]) { errs.push(tag + ': mã hệ "' + s.ma + '" không có trong don_gia.'); }
        codes.push(s.ma);
      });
    }
    if (isArr('muc')) {
      var seen = {};
      if (project.muc.length === 0) { errs.push('"muc" phải có ít nhất một mục.'); }
      var kinds = Object.keys(SECTION_KIND).map(function (k) { return SECTION_KIND[k]; });
      project.muc.forEach(function (m, i) {
        var tag = 'muc[' + i + ']';
        if (!m || !isStr(m.ma) || !isStr(m.ten)) { errs.push(tag + ': cần {ma, loai, ten} là chuỗi (ma, ten không rỗng).'); return; }
        if (seen['ma|' + m.ma]) { errs.push(tag + ': mã mục "' + m.ma + '" bị lặp.'); }
        seen['ma|' + m.ma] = true;
        if (kinds.indexOf(m.loai) < 0) { errs.push(tag + ' (' + m.ma + '): "loai" phải là một trong ' + kinds.join(' | ') + ' (nhận ' + shown(m.loai) + ').'); return; }
        if (m.loai === SECTION_KIND.MEP) {
          if (!isStr(m.khoi) || names.indexOf(m.khoi) < 0) { errs.push(tag + ' (' + m.ma + '): "khoi" phải là một khối có trong "khoi" (nhận ' + shown(m.khoi) + ').'); }
          else if (seen['khoi|' + m.khoi]) { errs.push(tag + ' (' + m.ma + '): khối "' + m.khoi + '" đã có mục cơ điện khác.'); }
          seen['khoi|' + m.khoi] = true;
        } else if (seen['loai|' + m.loai]) {
          errs.push(tag + ' (' + m.ma + '): chỉ được một mục loại "' + m.loai + '".');
        }
        seen['loai|' + m.loai] = true;
      });
    }
    var soList = [];
    if (Array.isArray(project.phuong_an)) {
      project.phuong_an.forEach(function (pa, i) {
        var tag = 'phuong_an[' + i + ']';
        if (!pa || typeof pa !== 'object') { errs.push(tag + ': không phải đối tượng.'); return; }
        if (!isNum(pa.so) || pa.so < 1 || Math.floor(pa.so) !== pa.so) { errs.push(tag + ': "so" phải là số nguyên ≥ 1 (nhận ' + shown(pa.so) + ').'); }
        else if (soList.indexOf(pa.so) >= 0) { errs.push(tag + ': số phương án ' + pa.so + ' bị lặp.'); }
        else { soList.push(pa.so); }
        if (typeof pa.phoi_hop !== 'boolean') { errs.push(tag + ': "phoi_hop" phải là true hoặc false (nhận ' + shown(pa.phoi_hop) + ').'); }
        if (typeof pa.giam_tru !== 'boolean') { errs.push(tag + ': "giam_tru" phải là true hoặc false (nhận ' + shown(pa.giam_tru) + ').'); }
        if (pa.truc_dung !== undefined && typeof pa.truc_dung !== 'boolean') { errs.push(tag + ': "truc_dung" nếu có phải là true hoặc false (nhận ' + shown(pa.truc_dung) + ').'); }
        if (pa.phoi_hop_theo_ty_le !== undefined && typeof pa.phoi_hop_theo_ty_le !== 'boolean') { errs.push(tag + ': "phoi_hop_theo_ty_le" nếu có phải là true hoặc false (nhận ' + shown(pa.phoi_hop_theo_ty_le) + ').'); }
        if (pa.giam_tru === true && blockByRole(project, ROLE.PODIUM) === null && blockByRole(project, ROLE.TOWER) === null) {
          errs.push(tag + ': "giam_tru" là true nhưng "khoi" không có khối nào vai_tro "' + ROLE.PODIUM + '" hoặc "' + ROLE.TOWER + '".');
        }
        if (pa.khoi !== undefined) {
          if (!Array.isArray(pa.khoi) || pa.khoi.length === 0) { errs.push(tag + ': "khoi" nếu có phải là mảng tên khối, ít nhất một khối.'); }
          else { pa.khoi.forEach(function (k) { if (names.indexOf(k) < 0) { errs.push(tag + ': khối "' + k + '" không có trong "khoi" của dự án.'); } }); }
          if (pa.giam_tru === true || optionVertical(pa)) { errs.push(tag + ': phương án chỉ dựng một số khối chưa hỗ trợ kèm giảm trừ hay combine trục đứng (bản vẽ combine thì được).'); }
        }
        if (pa.ma_sl_rieng !== undefined) {
          var shared = packageCodes(project);
          if (!pa.ma_sl_rieng || typeof pa.ma_sl_rieng !== 'object' || Array.isArray(pa.ma_sl_rieng)) { errs.push(tag + ': "ma_sl_rieng" nếu có phải là đối tượng {mã số lượng chung: mã riêng}.'); }
          else { Object.keys(pa.ma_sl_rieng).forEach(function (c) { if (shared.indexOf(c) < 0) { errs.push(tag + '.ma_sl_rieng: "' + c + '" không phải mã số lượng gói của dự án.'); } }); }
        }
      });
    }
    if (soList.indexOf(project.phuong_an_goc) < 0) {
      errs.push('"phuong_an_goc" phải là số của một phương án có trong "phuong_an" (nhận ' + shown(project.phuong_an_goc) + '; có ' + soList.join(', ') + ').');
    }
    return { khoi: names, towerFields: towerFields };
  }

  /** Lỗi của các trường tuỳ chọn gia_rieng_khoi, ty_le_phong_kt, chi_phi_goi, ranh_gioi (có thì phải đúng khuôn); ghi vào `errs`. */
  function validateOptionalShape(project, errs, shape) {
    function isStr(x) { return typeof x === 'string' && x !== ''; }
    var dg = (project.don_gia && typeof project.don_gia === 'object') ? project.don_gia : {};
    var hasCode = function (c) { return isStr(c) && !!dg[c]; };
    var deduct = optionsOf(project).some(function (pa) { return pa && pa.giam_tru; });
    function roleBad(khoi, tag) {
      var role = roleOf(project, khoi);
      if (deduct && (role === ROLE.PODIUM || role === ROLE.TOWER)) { errs.push(tag + ': khối "' + khoi + '" là khối đế hoặc tháp của phương án giảm trừ, web chưa mô hình hoá đơn giá riêng hay phòng kỹ thuật theo tỷ lệ ở khối này.'); }
    }
    if (project.gia_rieng_khoi !== undefined) {
      if (!Array.isArray(project.gia_rieng_khoi)) { errs.push('"gia_rieng_khoi" nếu có phải là mảng.'); }
      else {
        var seen = {};
        var sys = systemCodes(project);
        project.gia_rieng_khoi.forEach(function (own, i) {
          var tag = 'gia_rieng_khoi[' + i + ']';
          if (!own || typeof own !== 'object' || !isStr(own.khoi) || shape.khoi.indexOf(own.khoi) < 0) { errs.push(tag + ': "khoi" phải là một khối có trong "khoi" (nhận ' + shown(own && own.khoi) + ').'); return; }
          if (seen[own.khoi]) { errs.push(tag + ': khối "' + own.khoi + '" khai hai lần.'); }
          seen[own.khoi] = true;
          roleBad(own.khoi, tag);
          if (!own.ma_he || typeof own.ma_he !== 'object') { errs.push(tag + ': thiếu "ma_he" {mã hệ: mã đơn giá riêng}.'); }
          else {
            sys.forEach(function (c) { if (!hasCode(own.ma_he[c])) { errs.push(tag + '.ma_he.' + c + ': mã đơn giá riêng "' + own.ma_he[c] + '" không có trong don_gia.'); } });
            Object.keys(own.ma_he).forEach(function (c) { if (sys.indexOf(c) < 0) { errs.push(tag + '.ma_he.' + c + ': "' + c + '" không phải mã hệ cơ điện của dự án.'); } });
          }
          if (!isStr(own.ma_cong)) { errs.push(tag + ': thiếu "ma_cong" (mã dòng cộng các hệ của khối).'); }
          if (own.ma_so_chot !== null && own.ma_so_chot !== undefined && !hasCode(own.ma_so_chot)) { errs.push(tag + '.ma_so_chot: mã "' + own.ma_so_chot + '" không có trong don_gia.'); }
        });
      }
    }
    if (project.ty_le_phong_kt !== undefined) {
      if (!Array.isArray(project.ty_le_phong_kt)) { errs.push('"ty_le_phong_kt" nếu có phải là mảng.'); }
      else {
        var pairs = {};
        var muc = Array.isArray(project.muc) ? project.muc : [];
        project.ty_le_phong_kt.forEach(function (r, i) {
          var tag = 'ty_le_phong_kt[' + i + ']';
          if (!r || typeof r !== 'object' || !isStr(r.khoi) || shape.khoi.indexOf(r.khoi) < 0) { errs.push(tag + ': "khoi" phải là một khối có trong "khoi" (nhận ' + shown(r && r.khoi) + ').'); return; }
          if (!muc.some(function (m) { return m && m.loai === SECTION_KIND.MEP && m.khoi === r.khoi; })) { errs.push(tag + ': khối "' + r.khoi + '" không có mục cơ điện trong "muc".'); }
          if (!floorsOf(project).some(function (f) { return f.khoi === r.khoi && f.nhom === r.nhom; })) { errs.push(tag + ': khu vực "' + r.nhom + '" không có tầng nào ở khối "' + r.khoi + '".'); }
          var key = r.khoi + '|' + r.nhom;
          if (pairs[key]) { errs.push(tag + ': khu vực "' + r.nhom + '" của khối "' + r.khoi + '" khai hai lần.'); }
          pairs[key] = true;
          if (!hasCode(r.ma)) { errs.push(tag + '.ma: mã tỷ lệ "' + r.ma + '" không có trong don_gia.'); }
          else if (!isRatioCode(project, r.ma)) { errs.push(tag + '.ma: "' + r.ma + '" phải là mã tỷ lệ (dvt "tỷ lệ").'); }
          roleBad(r.khoi, tag);
        });
        if (project.ty_le_phong_kt.length && !dg.PKT) { errs.push('ty_le_phong_kt: thiếu mã đơn giá PKT (giá gói phòng kỹ thuật) ở don_gia.'); }
      }
    }
    var goiSections = (Array.isArray(project.muc) ? project.muc : []).filter(function (m) { return m && m.loai === SECTION_KIND.PACKAGE; });
    if (project.chi_phi_goi === undefined) {
      if (goiSections.length) { errs.push('muc ' + goiSections[0].ma + ' loại "' + SECTION_KIND.PACKAGE + '" nhưng thiếu "chi_phi_goi" (các dòng chi phí theo gói).'); }
    } else {
      var pk = project.chi_phi_goi;
      if (!pk || typeof pk !== 'object' || Array.isArray(pk)) { errs.push('"chi_phi_goi" nếu có phải là đối tượng {ten, dong[]}.'); }
      else {
        if (!goiSections.length) { errs.push('chi_phi_goi: dữ liệu không có mục loại "' + SECTION_KIND.PACKAGE + '" trong "muc" để đặt các dòng này.'); }
        if (!isStr(pk.ten)) { errs.push('chi_phi_goi: thiếu "ten" (tên khối trên form, chuỗi không rỗng).'); }
        if (!Array.isArray(pk.dong) || pk.dong.length === 0) { errs.push('chi_phi_goi.dong phải là mảng có ít nhất một dòng {ten, dvt, ma_sl, ma_gia}.'); }
        else {
          pk.dong.forEach(function (d, i) {
            var tag = 'chi_phi_goi.dong[' + i + ']';
            if (!d || typeof d !== 'object' || !isStr(d.ten) || typeof d.dvt !== 'string') { errs.push(tag + ': cần {ten, dvt, ma_sl, ma_gia}, ten không rỗng, dvt là chuỗi.'); return; }
            ['ma_sl', 'ma_gia'].forEach(function (k) {
              if (!hasCode(d[k])) { errs.push(tag + '.' + k + ': mã đơn giá "' + d[k] + '" không có trong don_gia.'); }
              else if (isRatioCode(project, d[k])) { errs.push(tag + '.' + k + ': "' + d[k] + '" là mã tỷ lệ, không dùng làm số lượng hay giá gói.'); }
            });
          });
        }
      }
    }
    if (project.ranh_gioi !== undefined) {
      var rg = project.ranh_gioi;
      if (!rg || typeof rg !== 'object' || Array.isArray(rg)) { errs.push('"ranh_gioi" nếu có phải là đối tượng {ghi_chu[], bang[]}.'); return; }
      if (rg.ghi_chu !== undefined && (!Array.isArray(rg.ghi_chu) || rg.ghi_chu.some(function (t) { return typeof t !== 'string'; }))) { errs.push('ranh_gioi.ghi_chu phải là mảng chuỗi.'); }
      if (rg.bang !== undefined) {
        if (!Array.isArray(rg.bang)) { errs.push('ranh_gioi.bang phải là mảng.'); }
        else {
          rg.bang.forEach(function (row, i) {
            var tag = 'ranh_gioi.bang[' + i + ']';
            if (!row || typeof row !== 'object' || ['hang_muc', 'gom', 'khong_gom', 'can_cu'].some(function (k) { return typeof row[k] !== 'string'; })) { errs.push(tag + ': cần {hang_muc, gom, khong_gom, can_cu} là chuỗi.'); }
          });
        }
      }
    }
  }

  /**
   * Kiểm tra dữ liệu dự án. Trả về danh sách lỗi (chuỗi tiếng Việt); rỗng nghĩa là hợp lệ.
   * Dữ liệu KHUÔN CŨ (chưa có khoi, thap, he_co_dien, muc) không được chạy ngầm theo hình dạng DA1: báo một câu nêu cách xuất lại.
   */
  function validateProject(project) {
    var errs = [];
    if (!project || typeof project !== 'object') { return ['Dữ liệu dự án không phải đối tượng.']; }
    function isNum(x) { return typeof x === 'number' && isFinite(x); }
    if (!project.ma) { errs.push('Thiếu "ma" (mã dự án).'); }
    if (!project.ten) { errs.push('Thiếu "ten" (tên dự án).'); }
    var missing = SHAPE_FIELDS.filter(function (k) { return project[k] === undefined; });
    var shape = null;
    if (missing.length) {
      errs.push('Dữ liệu dự án khuôn cũ: thiếu ' + missing.map(function (k) { return '"' + k + '"'; }).join(', ')
        + ' (hình dạng dự án nay đọc từ dữ liệu, không còn gắn cứng). Xuất lại bằng: py -3.13 scripts/xuat_web.py --du-an ' + (project.ma || '<mã>') + '.');
    }
    if (!Array.isArray(project.tang) || project.tang.length === 0) {
      errs.push('Thiếu danh sách "tang".');
    }
    var dg = project.don_gia;
    if (!dg || typeof dg !== 'object') {
      errs.push('Thiếu "don_gia".');
    }
    if (!Array.isArray(project.phuong_an) || project.phuong_an.length === 0) {
      errs.push('Thiếu "phuong_an".');
    }
    if (!missing.length) { shape = validateShape(project, errs, isNum); validateOptionalShape(project, errs, shape); }
    if (Array.isArray(project.tang) && project.tang.length > 0) {
      project.tang.forEach(function (f, i) {
        var tag = 'tang[' + i + ']' + (f && f.ten ? ' (' + f.ten + ')' : '');
        if (!f || typeof f !== 'object') { errs.push(tag + ': không phải đối tượng.'); return; }
        if (!f.ten) { errs.push(tag + ': thiếu "ten".'); }
        if (shape && shape.khoi.indexOf(f.khoi) < 0) { errs.push(tag + ': "khoi" phải là một trong ' + shape.khoi.join(' | ') + ' (nhận ' + shown(f.khoi) + ').'); }
        if (!f.nhom) { errs.push(tag + ': thiếu "nhom".'); }
        if (!isNum(f.dt_san) || f.dt_san < 0) { errs.push(tag + ': "dt_san" phải là số ≥ 0 (nhận ' + shown(f.dt_san) + ').'); }
        ['dt_tmdv'].concat(shape ? shape.towerFields : []).forEach(function (k) {
          if (f[k] !== undefined && (!isNum(f[k]) || f[k] < 0)) { errs.push(tag + ': "' + k + '" nếu có phải là số ≥ 0 (nhận ' + shown(f[k]) + ').'); }
        });
      });
    }
    if (dg && typeof dg === 'object') {
      (shape ? requiredPriceCodes(project) : BASE_PRICE_CODES.concat(['VAT'])).forEach(function (code) {
        if (!dg[code]) { errs.push('don_gia.' + code + ': thiếu mã đơn giá.'); }
      });
      Object.keys(dg).forEach(function (code) {
        var meta = dg[code];
        if (!meta) { return; }
        var v = meta.gia_tri;
        if (!isNum(v) || v < 0) { errs.push('don_gia.' + code + ': "gia_tri" phải là số ≥ 0 (nhận ' + shown(v) + ').'); }
        else if (isRatioCode(project, code) && v > 1) { errs.push('don_gia.' + code + ': "gia_tri" là tỷ lệ, phải trong [0, 1] (nhận ' + shown(v) + '; 0,08 = 8 %).'); }
        else if (code === 'VAT_MAX' && !(v > 0)) { errs.push('don_gia.VAT_MAX: thuế suất tối đa phải > 0 (nhận ' + shown(v) + ').'); }
        else if (code === 'VAT' && v > vatMaxOf(project)) { errs.push('don_gia.VAT: ' + vatOutOfRangeText(vatMaxOf(project)) + ' (nhận ' + shown(v) + ').'); }
      });
    }
    if (project.ten_muc !== undefined) {
      if (!project.ten_muc || typeof project.ten_muc !== 'object') { errs.push('"ten_muc" nếu có phải là đối tượng {mã mục: tên mục}.'); }
      else {
        Object.keys(project.ten_muc).forEach(function (k) {
          if (typeof project.ten_muc[k] !== 'string') { errs.push('ten_muc.' + k + ': phải là chuỗi.'); }
        });
      }
    }
    if (!Array.isArray(project.lich_thanh_toan)) {
      errs.push('Thiếu "lich_thanh_toan".');
    } else {
      project.lich_thanh_toan.forEach(function (d, i) {
        var tag = 'lich_thanh_toan[' + i + ']';
        if (!d || typeof d !== 'object') { errs.push(tag + ': không phải đối tượng.'); return; }
        if (d.dot !== undefined && (!isNum(d.dot) || d.dot < 1 || Math.floor(d.dot) !== d.dot)) { errs.push(tag + ': "dot" phải là số nguyên ≥ 1 (nhận ' + shown(d.dot) + ').'); }
        if (!isNum(d.ty_le) || d.ty_le < 0 || d.ty_le > 1) { errs.push(tag + ': "ty_le" phải là tỷ lệ trong [0, 1] (nhận ' + shown(d.ty_le) + ').'); }
        if (d.nguong_thuc_hien !== undefined && (!isNum(d.nguong_thuc_hien) || d.nguong_thuc_hien < 0 || d.nguong_thuc_hien > 1)) { errs.push(tag + ': "nguong_thuc_hien" phải là tỷ lệ trong [0, 1] (nhận ' + shown(d.nguong_thuc_hien) + ').'); }
        if (d.loai !== PAYMENT_TYPES.ADVANCE && d.loai !== PAYMENT_TYPES.PAY) { errs.push(tag + ': "loai" phải là "' + PAYMENT_TYPES.ADVANCE + '" hoặc "' + PAYMENT_TYPES.PAY + '" (nhận ' + shown(d.loai) + ').'); }
      });
    }
    if (project.lo_trinh !== undefined) { validateRoadmapPlan(project, errs); }
    return errs;
  }

  /** Ném lỗi nếu dữ liệu dự án sai khuôn; thông báo liệt kê từng lỗi của validateProject. */
  function assertProject(project) {
    var errs = validateProject(project);
    if (errs.length) {
      var err = new Error('project = "' + (project && project.ma) + '": dữ liệu dự án không hợp lệ: ' + errs.join(' '));
      err.name = 'LPBaoGiaError';
      err.param = 'project';
      err.value = project && project.ma;
      err.problems = errs;
      throw err;
    }
  }

  // ------------------------------------------------------------------ tính báo giá

  /**
   * Tỷ lệ diện tích tính giá cơ điện của khối đế và khối tháp (phương án có giảm trừ); các phương án khác = 1.
   * Khối đế và khối tháp là khối có vai trò tương ứng trong dữ liệu; dự án không có khối vai trò đó thì tỷ lệ của nó giữ 1.
   */
  function computeRatios(project, p, rules) {
    var ratios = { podium: 1, tower: 1 };
    if (!rules.deduct) { return ratios; }
    var sum = areaSummary(project);
    var podiumName = blockByRole(project, ROLE.PODIUM);
    var towerName = blockByRole(project, ROLE.TOWER);
    var mep = 0;
    systemCodesInPriceOrder(project).forEach(function (code) { mep += num(p[code]); });
    if (podiumName !== null && sum.byKhoi[podiumName].area > 0) {
      var podium = sum.byKhoi[podiumName];
      ratios.podium = 1 - (podium.tmdv * num(p.K_THUE)) / podium.area;
    }
    if (towerName !== null) {
      var tower = sum.byKhoi[towerName];
      var denom = tower.area * mep;
      if (denom > 0) {
        ratios.tower = 1 - (num(p.LOAI_CAN) * num(p.GIA_CAN) + num(p.SL_COPY) * num(p.COPY_CAN)) / denom;
      }
    }
    return ratios;
  }

  /** Tỷ lệ áp cho từng khối: khối đế, khối tháp theo `ratios`, các khối khác 1. */
  function ratioByBlock(project, ratios) {
    var out = {};
    blocksOf(project).forEach(function (b) {
      out[b.ten] = b.vai_tro === ROLE.PODIUM ? ratios.podium : (b.vai_tro === ROLE.TOWER ? ratios.tower : 1);
    });
    return out;
  }

  /** Tên mục: `project.ten_muc[mã]` (đúng như file Excel) nếu có, không thì tên của chính mục trong `project.muc`. */
  function sectionName(project, sec) {
    var custom = project && project.ten_muc && project.ten_muc[sec.ma];
    return (typeof custom === 'string' && custom) ? custom : sec.ten;
  }

  function makeRow(code, name, unit, qty, price, ratio, note) {
    return { code: code, name: name, unit: unit, qty: qty, price: price, ratio: ratio, total: qty * price * ratio, note: note || '' };
  }

  /** Ghi chú của dòng XD, CB có đơn giá 0: chưa tính trong giá, hay đã gồm trong giá dựng mô hình (cùng câu với form Excel). */
  function includedNote(project, code, price) {
    if (price !== 0) { return ''; }
    return project.don_gia[code].chua_tinh ? 'Chưa tính trong giá, báo riêng khi có yêu cầu.' : 'Đã gồm trong đơn giá dựng mô hình.';
  }

  function sumTotals(list) {
    var t = 0;
    for (var i = 0; i < list.length; i++) { t += list[i].total; }
    return t;
  }

  /**
   * Tính báo giá một phương án.
   * @param {object} project  dữ liệu dự án (LP_DU_AN.<mã>)
   * @param {object} [prices] mã → giá trị; mã nào thiếu lấy mặc định của dự án. VAT và K_THUE là TỶ LỆ trong
   *                          [0, 1] (0,08 = 8 %). Giá không hợp lệ thì ném lỗi nêu mã và giá trị.
   * @param {number} option   số phương án (một trong `project.phuong_an[].so`)
   * @throws {Error} dữ liệu dự án sai khuôn (thiếu tang, don_gia, dt_san không phải số, khuôn cũ chưa có khoi...), đơn giá không hợp lệ,
   *                 hoặc phương án không có trong dự án
   * @returns {{option, optionName, lod, area, ratios, mepRate, sections, subtotal, vatRate, vat, total, perM2, warnings}}
   *  sections[{code, name, inScope, total, blocks[{name, floors, area, apartments, apartmentsByTower, total,
   *            rows[{code, name, unit, qty, price, ratio, total, note}]}]}]
   */
  function computeQuote(project, prices, option) {
    assertProject(project);
    var rules = optionRule(project, option);
    var info = optionInfo(project, option);
    var resolved = resolvePricesDetailed(project, prices);
    var p = resolved.prices;
    var area = areaSummary(project);
    var ratios = computeRatios(project, p, rules);
    var ratioByKhoi = ratioByBlock(project, ratios);
    var systems = systemsOf(project);
    var warnings = [];
    // dòng phòng kỹ thuật chỉ có khi dự án khai báo đơn giá PKT (dữ liệu cũ không có thì giữ nguyên cấu trúc cũ)
    var hasTechRoom = Object.prototype.hasOwnProperty.call(p, 'PKT');

    var sections = project.muc.map(function (sec) {
      var blocks = [];
      var inScope = true;
      if (sec.loai === SECTION_KIND.ARCH) {
        blocksOf(project).forEach(function (blk) {
          var khoi = blk.ten;
          var s = area.byKhoi[khoi];
          if (!s || s.floors === 0 || !coversBlock(rules, khoi)) { return; }
          blocks.push({
            name: khoi,
            floors: floorsOf(project).filter(function (f) { return f.khoi === khoi; }).map(function (f) { return f.ten; }),
            area: s.area,
            apartmentsByTower: s.apartmentsByTower.slice(),
            apartments: s.apartments,
            rows: [
              makeRow('KT', 'Architecture modeling (mô hình Kiến trúc)', 'm²', s.area, p.KT, 1),
              makeRow('KC', 'Structure modeling (mô hình Kết cấu)', 'm²', s.area, p.KC, 1)
            ]
          });
        });
      } else if (sec.loai === SECTION_KIND.MEP) {
        var ratio = ratioByKhoi[sec.khoi];
        inScope = coversBlock(rules, sec.khoi);
        (inScope ? groupFloors(project, sec.khoi) : []).forEach(function (g) {
          var note = ratio === 1 ? '' : 'Đã trừ phần không dựng (giả định phương án ' + option + ')';
          var rows = systems.map(function (s) {
            var priceCode = systemPriceCode(project, sec.khoi, s.ma);   // khối có đơn giá riêng thì dùng mã riêng của khối, không thì mã chung
            var row = makeRow(s.ma, s.ten + ' (' + s.nhan + ')', 'm²', g.area, p[priceCode], ratio, note);
            row.priceCode = priceCode;
            return row;
          });
          if (rules.combine) {
            var servicesRatio = rules.servicesByRatio ? ratio : 1;
            rows.push(makeRow('XD', 'MEPF clash detection, report and fixing (xử lý xung đột)', 'm²', g.area, p.XD, servicesRatio, includedNote(project, 'XD', p.XD)));
            rows.push(makeRow('CB', 'MEPF combine drawing submission (bản vẽ combine)', 'm²', g.area, p.CB, servicesRatio, includedNote(project, 'CB', p.CB)));
          } else if (p.XD === 0 && !project.don_gia.XD.chua_tinh) {
            // xung đột đã gồm trong đơn giá dựng mô hình: dòng 0 đ hiện ở mọi phương án, như sheet báo giá
            rows.push(makeRow('XD', 'MEPF clash detection, report and fixing (xử lý xung đột)', 'm²', g.area, 0, ratio, includedNote(project, 'XD', 0)));
          }
          if (hasTechRoom) {
            // phòng kỹ thuật: 1 gói × (PKT + tỷ lệ của khu vực × tổng mọi dòng cơ điện của khu vực này trong phương án đang xem, gồm XD, CB nếu có),
            // không nhân tỷ lệ khối, có ở mọi phương án; khu vực không có tỷ lệ riêng thì chỉ PKT
            var rateCode = roomRateCodeOf(project, sec.khoi, g.name);
            var rate = rateCode === null ? 0 : num(p[rateCode]);
            var roomPrice = rateCode === null ? p.PKT : p.PKT + rate * sumTotals(rows);
            var roomRow = makeRow('PKT', 'Technical Room modeling (phòng kỹ thuật)', 'gói', 1, roomPrice, 1,
              rate > 0 ? 'Tính thêm ' + formatPercent(rate, 2) + ' giá trị các dòng cơ điện của khu vực này.'
                : (p.PKT === 0 ? 'Tính gộp trong đơn giá m² của tầng, không tách riêng.' : 'Tách gói riêng theo đơn giá phòng kỹ thuật (PKT).'));
            if (rateCode !== null) { roomRow.rateCode = rateCode; roomRow.rate = rate; }
            rows.push(roomRow);
          }
          blocks.push({
            name: g.name, floors: g.floors, area: g.area,
            apartmentsByTower: g.apartmentsByTower.slice(), apartments: g.apartments,
            rows: rows
          });
        });
      } else if (sec.loai === SECTION_KIND.PACKAGE) {
        // chi phí theo gói: số lượng × giá gói, có ở mọi phương án (không nhân tỷ lệ diện tích); dòng không phải mô hình nên không có mức LOD
        var pk = packagesOf(project);
        if (pk) {
          blocks.push({
            name: pk.ten, floors: [], area: null, apartmentsByTower: zeros(towersOf(project).length), apartments: 0,
            rows: pk.dong.map(function (d) {
              var qtyCode = rules.packageCodes[d.ma_sl] || d.ma_sl;   // phương án có số lượng riêng thì dùng mã riêng
              var row = makeRow(d.ma_gia, d.ten, d.dvt, p[qtyCode], p[d.ma_gia], 1);
              row.qtyCode = qtyCode;
              row.priceCode = d.ma_gia;
              row.noModelLevel = true;
              return row;
            })
          });
        }
      } else {
        inScope = rules.vertical;
        if (rules.vertical) {
          blocks.push({
            name: 'Trục kỹ thuật', floors: [], area: null, apartmentsByTower: zeros(towersOf(project).length), apartments: 0,
            rows: [makeRow('TD', 'Combine trục đứng (mỗi tháp một gói)', 'gói', p.SL_TD, p.TD, 1)]
          });
        }
      }
      blocks.forEach(function (b) { b.total = sumTotals(b.rows); });
      return { code: sec.ma, name: sectionName(project, sec), inScope: inScope, total: sumTotals(blocks), blocks: blocks };
    });

    var subtotal = sumTotals(sections);
    var vatRate = vatToRate(p.VAT, vatMaxOf(project, p));
    var vat = subtotal * vatRate;
    // bình quân chia cho diện tích sàn phương án dựng mô hình (phương án chỉ dựng một số khối thì chỉ các khối đó)
    var modelArea = 0;
    blocksOf(project).forEach(function (b) { if (coversBlock(rules, b.ten) && area.byKhoi[b.ten]) { modelArea += area.byKhoi[b.ten].area; } });
    var perM2 = modelArea > 0 ? subtotal / modelArea : 0;

    if (ratios.podium < 0 || ratios.tower < 0) {
      warnings.push('Tỷ lệ diện tích tính giá cơ điện bị âm: phần giảm trừ lớn hơn giá trị cơ điện của khối. Kiểm lại các giả định của phương án ' + option + '.');
    }
    if (resolved.unknown.length) {
      warnings.push('Mã đơn giá không có trong dự án nên bị bỏ qua: ' + resolved.unknown.join(', ') + '.');
    }
    // Kiểm đơn giá (DON_GIA): đơn giá mô hình bắt buộc bằng 0 thì tổng tụt im lặng, nên báo ngay cạnh tổng.
    // (đơn giá trống hoặc âm đã bị chặn bằng lỗi ở resolvePrices)
    var priceMissing = modelPriceCodes(project).filter(function (c) { return Object.prototype.hasOwnProperty.call(p, c) && !(p[c] > 0); });
    if (priceMissing.length) { warnings.push(PRICE_MISSING_TEXT + ' (' + priceMissing.join(', ') + ').'); }
    // Kiểm thuế suất: ngoài 0–VAT_MAX đã bị chặn bằng lỗi; bằng 0 là "chờ chốt" (không chặn, không phải lỗi)
    var pending = [];
    if (num(p.VAT) === 0) { pending.push(VAT_UNSET_TEXT); }
    var checks = {
      vat: { ok: true, pending: num(p.VAT) === 0, text: num(p.VAT) === 0 ? VAT_UNSET_TEXT : 'Hợp lệ' },
      prices: { ok: priceMissing.length === 0, text: priceMissing.length ? PRICE_MISSING_TEXT : 'Hợp lệ', codes: priceMissing }
    };
    // ô kiểm: tổng các hệ cơ điện so với số đã chốt (MEP_CHOT, nếu dữ liệu có); không vào tiền
    var mepRate = 0;
    systemCodesInPriceOrder(project).forEach(function (code) { mepRate += num(p[code]); });
    var blockChecks = ownPricesOf(project).map(function (own) {
      var codes = ownPriceCodesInPriceOrder(project, own.khoi);
      var sum = 0;
      codes.forEach(function (code) { sum += num(p[code]); });
      var lockCode = own.ma_so_chot || null;
      var locked = lockCode !== null && Object.prototype.hasOwnProperty.call(p, lockCode) ? p[lockCode] : null;
      var diff = locked === null ? 0 : sum - locked;
      var check = { khoi: own.khoi, totalCode: own.ma_cong, lockCode: lockCode, codes: codes, sum: sum, locked: locked, diff: diff, ok: locked === null || Math.abs(diff) < EPS };
      if (!check.ok) {
        warnings.push('Tổng ' + systems.length + ' hệ cơ điện của ' + own.khoi.toLowerCase() + ' (' + formatNumber(sum, 0) + ' đ/m²) lệch số đã chốt ' + lockCode + ' (' + formatNumber(locked, 0) + ' đ/m²): ' + formatNumber(diff, 0) + ' đ/m².');
      }
      return check;
    });
    var mepCheck = null;
    if (Object.prototype.hasOwnProperty.call(p, 'MEP_CHOT')) {
      var gap = mepRate - p.MEP_CHOT;
      mepCheck = { sum: mepRate, locked: p.MEP_CHOT, diff: gap, ok: Math.abs(gap) < EPS };
      if (!mepCheck.ok) {
        warnings.push('Tổng ' + systems.length + ' hệ cơ điện (' + formatNumber(mepRate, 0) + ' đ/m²) lệch số đã chốt MEP_CHOT (' + formatNumber(p.MEP_CHOT, 0) + ' đ/m²): ' + formatNumber(gap, 0) + ' đ/m².');
      }
    }

    return {
      option: option,
      optionName: info.ten,
      lod: project.lod || '',
      area: area,
      modelArea: modelArea,
      ratios: ratios,
      mepRate: mepRate,
      mepCheck: mepCheck,
      blockChecks: blockChecks,
      vatMax: vatMaxOf(project, p),
      pending: pending,
      checks: checks,
      sections: sections,
      subtotal: subtotal,
      vatRate: vatRate,
      vat: vat,
      total: subtotal + vat,
      perM2: perM2,
      warnings: warnings
    };
  }

  /** Tính mọi phương án của dự án (theo thứ tự `project.phuong_an`). */
  function computeAllOptions(project, prices) {
    assertProject(project);
    return project.phuong_an.map(function (pa) {
      return computeQuote(project, prices, pa.so);
    });
  }

  /**
   * Tiền từng tầng, từng hệ, theo phương án đang chọn (dùng cho mặt cắt toà nhà).
   * Tổng các tầng + mục trục đứng + mục chi phí theo gói (hai mục này không chia về tầng) = subtotal của computeQuote.
   * @returns {Array<{name, khoi, nhom, area, tmdv, apartmentsByTower, apartments, parts:{KT,KC,<mã từng hệ>,XD,CB,PKT}, mep, total}>}
   */
  function computeFloorBreakdown(project, prices, option) {
    assertProject(project);
    var rules = optionRule(project, option);
    var p = resolvePrices(project, prices);
    var ratios = computeRatios(project, p, rules);
    var ratioByKhoi = ratioByBlock(project, ratios);
    var systems = systemsOf(project);
    var towers = towersOf(project);
    // gói phòng kỹ thuật tính theo KHU VỰC (nhóm mặt bằng); chia đều cho các tầng cùng nhóm để tổng các tầng vẫn khớp báo giá.
    // Khu vực có tỷ lệ riêng: gói = PKT + tỷ lệ × tổng các dòng cơ điện (hệ, XD, CB) của cả khu vực.
    var hasTechRoom = Object.prototype.hasOwnProperty.call(p, 'PKT');
    var groupSize = {};
    var groupBase = {};
    floorsOf(project).forEach(function (f) { var k = f.khoi + '|' + f.nhom; groupSize[k] = (groupSize[k] || 0) + 1; });
    var floors = floorsOf(project).map(function (f) {
      var a = num(f.dt_san);
      var covered = coversBlock(rules, f.khoi);
      var r = !covered ? 0 : (ratioByKhoi[f.khoi] === undefined ? 1 : ratioByKhoi[f.khoi]);
      var parts = { KT: covered ? a * p.KT : 0, KC: covered ? a * p.KC : 0 };
      var mep = 0;
      systems.forEach(function (s) {
        parts[s.ma] = a * p[systemPriceCode(project, f.khoi, s.ma)] * r;
        mep += parts[s.ma];
      });
      var rs = rules.servicesByRatio ? r : 1;
      parts.XD = covered && rules.combine ? a * p.XD * rs : 0;   // khối ngoài phạm vi phương án: không có bản vẽ combine
      parts.CB = covered && rules.combine ? a * p.CB * rs : 0;
      var key = f.khoi + '|' + f.nhom;
      groupBase[key] = (groupBase[key] || 0) + mep + parts.XD + parts.CB;
      var byTower = towers.map(function (t) { return num(f[t.truong]); });
      return {
        name: f.ten, khoi: f.khoi, nhom: f.nhom, area: a, tmdv: num(f.dt_tmdv),
        apartmentsByTower: byTower, apartments: sumList(byTower),
        parts: parts, mep: mep
      };
    });
    floors.forEach(function (fl) {
      var key = fl.khoi + '|' + fl.nhom;
      var rateCode = roomRateCodeOf(project, fl.khoi, fl.nhom);
      var groupPrice = rateCode === null ? p.PKT : p.PKT + num(p[rateCode]) * groupBase[key];
      fl.parts.PKT = hasTechRoom && coversBlock(rules, fl.khoi) ? groupPrice / groupSize[key] : 0;
      fl.total = fl.parts.KT + fl.parts.KC + fl.mep + fl.parts.XD + fl.parts.CB + fl.parts.PKT;
    });
    return floors;
  }

  // ------------------------------------------------------------------ lịch thanh toán

  /**
   * Chuẩn hóa lịch đợt và bù cho đủ `size` dòng (đợt trống: loại "Thanh toán", mốc 0, tỷ lệ 0).
   * Không sửa mảng gốc. ty_le và nguong_thuc_hien là tỷ lệ (0,3 = 30 %).
   */
  function padSchedule(schedule, size) {
    if (schedule !== undefined && schedule !== null && !Array.isArray(schedule)) {
      fail('schedule', schedule, 'phải là mảng các đợt.');
    }
    var out = (schedule || []).map(function (d, i) {
      var at = 'schedule[' + i + ']';
      if (!d || typeof d !== 'object') { fail(at, d, 'mỗi đợt phải là đối tượng.'); }
      var dot = d.dot === undefined ? i + 1 : strictNumber(at + '.dot', d.dot);
      if (dot < 1 || Math.floor(dot) !== dot) { fail(at + '.dot', d.dot, 'số đợt phải là số nguyên ≥ 1.'); }
      if (d.loai !== PAYMENT_TYPES.ADVANCE && d.loai !== PAYMENT_TYPES.PAY) {
        fail(at + '.loai', d.loai, 'loại đợt phải là "' + PAYMENT_TYPES.ADVANCE + '" hoặc "' + PAYMENT_TYPES.PAY + '".');
      }
      return {
        dot: dot,
        noi_dung: d.noi_dung ? String(d.noi_dung) : '',
        loai: d.loai,
        nguong_thuc_hien: d.nguong_thuc_hien === undefined ? 0 : strictRatio(at + '.nguong_thuc_hien', d.nguong_thuc_hien),
        ty_le: strictRatio(at + '.ty_le', d.ty_le)
      };
    });
    var n = size || out.length;
    for (var k = out.length; k < n; k++) {
      out.push({ dot: k + 1, noi_dung: '', loai: PAYMENT_TYPES.PAY, nguong_thuc_hien: 0, ty_le: 0 });
    }
    return out;
  }

  /**
   * Công tác phát sinh (VO): từng dòng khối lượng × đơn giá (chưa VAT), phần đã thực hiện theo %, rồi nhân (1 + VAT).
   * @param {Array<{name?:string, unit?:string, qty:number, price:number, progress:number}>} items
   *        mỗi dòng: qty ≥ 0, price ≥ 0, progress là TỶ LỆ trong [0, 1]; dòng trống (qty và price đều 0) được phép
   * @param {number} vatRate thuế suất dạng tỷ lệ trong [0, 1]
   * @returns {{rows:Array, value:number, done:number, valueWithVat:number, doneWithVat:number}}
   *          valueWithVat và doneWithVat là hai số đưa vào computePayment (voValue, voDone)
   */
  function computeVariations(items, vatRate) {
    if (items !== undefined && items !== null && !Array.isArray(items)) { fail('items', items, 'phải là mảng các dòng phát sinh.'); }
    var rate = strictRatio('vatRate', vatRate);
    var rows = (items || []).map(function (it, i) {
      var at = 'items[' + i + ']';
      if (!it || typeof it !== 'object') { fail(at, it, 'mỗi dòng phát sinh phải là đối tượng.'); }
      var qty = strictNumber(at + '.qty', it.qty === undefined ? 0 : it.qty);
      var price = strictNumber(at + '.price', it.price === undefined ? 0 : it.price);
      var pct = it.progress === undefined ? 0 : strictRatio(at + '.progress', it.progress);
      if (qty < 0) { fail(at + '.qty', it.qty, 'khối lượng không được âm.'); }
      if (price < 0) { fail(at + '.price', it.price, 'đơn giá không được âm.'); }
      var amount = qty * price;
      return { name: it.name ? String(it.name) : '', unit: it.unit ? String(it.unit) : '', qty: qty, price: price, progress: pct, amount: amount, done: amount * pct };
    });
    var value = 0;
    var done = 0;
    rows.forEach(function (r) { value += r.amount; done += r.done; });
    return { rows: rows, value: value, done: done, valueWithVat: value * (1 + rate), doneWithVat: done * (1 + rate) };
  }

  /**
   * Bảng giá trị thanh toán theo kỳ (10 dòng) và các phép kiểm.
   *
   * Dùng được theo hai cách:
   *  - kiểu cũ: computePayment(contractValue, schedule, period, progress, extras);
   *  - kiểu một đối tượng: computePayment({ quoteValue, schedule, period, progress, voValue, voDone, … }).
   *
   * @param {number} contractValue  giá trị hợp đồng gốc GỒM VAT = phần báo giá (quoteValue)
   * @param {Array}  schedule       lịch đợt: {dot, noi_dung, loai, nguong_thuc_hien, ty_le}
   * @param {number} period         kỳ đang lập KY: số nguyên trong [1, N], N = đợt cuối có tỷ lệ > 0
   * @param {number} progress       % thực hiện của PHẦN BÁO GIÁ, tỷ lệ trong [0, 1]; lõi không tự kẹp
   * @param {object} [extras]       các khoản tuỳ chọn (đồng, gồm VAT trừ mục E; ≥ 0 trừ khi ghi khác):
   *   voValue          giá trị mục phát sinh (VO) gồm VAT           (mặc định 0)
   *   voDone           giá trị đã thực hiện của VO gồm VAT           (mặc định 0)
   *   sectionE         mục E của Bill, 6 dòng NHẬP SỐ DƯƠNG CHƯA VAT, dấu theo loại:
   *                    materialsDeduction (−), ppeDeduction (−), bonus (+), penalty (−), support (+), managementFee (−)
   *   vatRate          thuế suất áp cho mục E, tỷ lệ [0, 1]            (mặc định 0)
   *   otherDeduct      dòng (7) "Khấu trừ khác (tiền phạt, tiện ích, …)": MỘT ô ≥ 0 (tên cũ otherDeduction vẫn nhận)
   *   paidActual       mảng số đã thanh toán thực tế theo đợt; phần tử null/undefined/thiếu thì dùng mặc định =
   *                    round(quoteValue × tỷ lệ đợt) nếu đợt < kỳ và đã đạt mốc, ngược lại 0
   *   voPaidBefore     đã thanh toán cho phần phát sinh và mục E ở các kỳ trước (mặc định 0)
   *   advanceRepayment (6) hoàn trả tạm ứng                          (mặc định 0)
   *   retentionRate    tỷ lệ giữ lại [0, 1], chỉ hiển thị ở dòng (4)
   *   Tên cũ (như payment_logic.py): penalties/penalty → mục E dòng Phạt; bonuses/bonus → dòng Thưởng; supports/support → dòng Hỗ trợ.
   *
   * Eg = Σ dòng mục E có dấu (chưa VAT);  E = Eg × (1 + vatRate)  (có dấu).
   * (1) = quoteValue + voValue + E;  (2) = quoteValue × progress + voDone + E;
   * (3) = round(quoteValue × Σ tỷ lệ đợt "Thanh toán" có đợt ≤ kỳ và progress ≥ mốc) + round(voDone) + round(E);
   * (5) = round(quoteValue × Σ tỷ lệ đợt "Tạm ứng" có đợt ≤ kỳ);  (6) nhập;  (7) = otherDeduct;
   * (8) = (3) + (5) − (6) − (7);  (9) = Σ paidActual + voPaidBefore;  (10) = (8) − (9).
   * Kiểm 1: Σ tỷ lệ = 100 %.  Kiểm 2: progress ≥ mốc của đợt đang lập.
   * Kiểm 4: Σ giá trị các đợt − quoteValue = 0.  Kiểm 5: (9) ≤ (8), ngược lại "ĐÃ THANH TOÁN VƯỢT: <số>".
   * Kiểm 6: voDone ≤ voValue (% thực hiện phát sinh ≤ 100 %), voValue, voDone và các dòng mục E không âm; hoàn trả tạm ứng (số LUỸ KẾ) ≤ (5) + 0,5;
   *         voPaidBefore ≤ max(0, voValue + giá trị mục E) + 1 (như Excel); sai thì "LỆCH: …" nêu từng lý do
   *         (lõi vẫn tính theo số nhận được, không im lặng).
   *
   * @throws {Error} quoteValue âm hoặc không phải số; lịch đợt sai; kỳ ngoài lịch; progress ngoài [0, 1];
   *                 các khoản không phải số, (7), (6), voPaidBefore, paidActual âm. Thông báo nêu tên tham số và giá trị.
   * @returns {{lines, values, installments, checks, sectionE, period, progress, contractValue, quoteValue, voValue, voDone}}
   *          checks: { sum (Kiểm 1), milestone (Kiểm 2), installmentTotal (Kiểm 4), overpaid (Kiểm 5), range (Kiểm 6), list[] }
   */
  function computePayment(contractValue, schedule, period, progress, extras) {
    var gtName = 'contractValue';
    if (contractValue !== null && typeof contractValue === 'object' && !Array.isArray(contractValue)) {
      var o = contractValue;
      gtName = 'quoteValue';
      contractValue = o.quoteValue !== undefined ? o.quoteValue : o.contractValue;
      schedule = o.schedule;
      period = o.period;
      progress = o.progress;
      extras = o;
    }
    var GT = strictNumber(gtName, contractValue);
    if (GT < 0) { fail(gtName, contractValue, 'giá trị hợp đồng không được âm.'); }
    var rows = padSchedule(schedule);
    var lastDot = 0;
    rows.forEach(function (d) { if (d.ty_le > 0 && d.dot > lastDot) { lastDot = d.dot; } });
    var ky = strictNumber('period', period);
    if (Math.floor(ky) !== ky || ky < 1 || ky > lastDot) {
      fail('period', period, lastDot === 0
        ? 'lịch thanh toán chưa có đợt nào có tỷ lệ, không có kỳ nào để lập.'
        : 'kỳ phải là số nguyên trong [1, ' + lastDot + '] (lịch có ' + lastDot + ' đợt có tỷ lệ).');
    }
    var pct = strictNumber('progress', progress);
    if (pct < 0 || pct > 1) { fail('progress', progress, '% thực hiện phải là tỷ lệ trong [0, 1] (0,5 = 50 %).'); }
    if (extras !== undefined && extras !== null && typeof extras !== 'object') { fail('extras', extras, 'phải là đối tượng.'); }
    var ex = extras || {};
    function amount(name, value) {
      if (value === undefined || value === null) { return 0; }
      var n = strictNumber(name, value);
      if (n < 0) { fail(name, value, 'không được âm.'); }
      return n;
    }
    var retention = ex.retentionRate === undefined ? 0 : strictRatio('retentionRate', ex.retentionRate);
    var voPaidBefore = amount('voPaidBefore', ex.voPaidBefore);
    var repay = amount('advanceRepayment', ex.advanceRepayment);
    // dòng (7): MỘT ô nhập ≥ 0; tên cũ otherDeduction / otherDeductions vẫn nhận
    var otherDeduct = amount('otherDeduct', ex.otherDeduct !== undefined ? ex.otherDeduct
      : (ex.otherDeduction !== undefined ? ex.otherDeduction : ex.otherDeductions));
    // các số dưới đây có thể âm: lõi tính theo đúng giá trị nhận được và để Kiểm 6 báo LỆCH, không im lặng
    function signed(name, value) {
      if (value === undefined || value === null) { return 0; }
      return strictNumber(name, value);
    }
    var voValue = signed('voValue', ex.voValue);
    var voDone = signed('voDone', ex.voDone);
    // mục E: 6 dòng, số dương chưa VAT, dấu theo loại. Tên cũ (penalty/penalties, bonus/bonuses, support/supports) ánh xạ như payment_logic.py
    if (ex.sectionE !== undefined && ex.sectionE !== null && typeof ex.sectionE !== 'object') { fail('sectionE', ex.sectionE, 'phải là đối tượng {materialsDeduction, ppeDeduction, bonus, penalty, support, managementFee}.'); }
    var se = ex.sectionE || {};
    var vatRate = ex.vatRate === undefined || ex.vatRate === null ? 0 : strictRatio('vatRate', ex.vatRate);
    var eAmounts = {
      materialsDeduction: signed('sectionE.materialsDeduction', se.materialsDeduction) + signed('materialsDeduction', ex.materialsDeduction),
      ppeDeduction: signed('sectionE.ppeDeduction', se.ppeDeduction) + signed('ppeDeduction', ex.ppeDeduction),
      bonus: signed('sectionE.bonus', se.bonus) + signed('bonus', ex.bonus) + signed('bonuses', ex.bonuses),
      penalty: signed('sectionE.penalty', se.penalty) + signed('penalty', ex.penalty) + signed('penalties', ex.penalties),
      support: signed('sectionE.support', se.support) + signed('support', ex.support) + signed('supports', ex.supports),
      managementFee: signed('sectionE.managementFee', se.managementFee) + signed('managementFee', ex.managementFee)
    };
    var eLines = SECTION_E_LINES.map(function (def, i) {
      var amountIn = eAmounts[def.key];
      var signedValue = def.sign * amountIn;
      return { no: i + 1, key: def.key, label: def.label, sign: def.sign, amount: amountIn, value: signedValue, valueWithVat: signedValue * (1 + vatRate) };
    });
    var eNet = 0;
    eLines.forEach(function (l) { eNet += l.value; });
    var eValue = eNet * (1 + vatRate);
    if (ex.paidActual !== undefined && ex.paidActual !== null && !Array.isArray(ex.paidActual)) {
      fail('paidActual', ex.paidActual, 'phải là mảng số theo thứ tự đợt (phần tử null = dùng mặc định).');
    }
    var advance = PAYMENT_TYPES.ADVANCE;
    var pay = PAYMENT_TYPES.PAY;

    function reached(d) { return pct + EPS >= d.nguong_thuc_hien; }
    function ratioOf(filter) {
      var s = 0;
      rows.forEach(function (d) { if (filter(d)) { s += d.ty_le; } });
      return s;
    }

    var r3 = ratioOf(function (d) { return d.loai === pay && d.dot <= ky && reached(d); });
    var r5 = ratioOf(function (d) { return d.loai === advance && d.dot <= ky; });

    var v1 = GT + voValue + eValue;
    var v2 = GT * pct + voDone + eValue;
    var v3 = roundVnd(GT * r3) + roundVnd(voDone) + roundVnd(eValue);
    var v4 = v2 * retention;
    var v5 = roundVnd(GT * r5);
    var v6 = repay;
    var v7 = otherDeduct;
    var v8 = v3 + v5 - v6 - v7;

    // đã thanh toán thực tế theo từng đợt: nhập tay thì lấy số nhập, không thì mặc định theo đợt đã qua và đã đạt mốc
    var installments = rows.map(function (d, i) {
      var ok = reached(d);
      // trạng thái đúng như cột Trạng thái của sheet THANH_TOAN: Chưa đạt mốc / Đã qua / Kỳ này / Chưa đến ('' nếu đợt trống)
      var status = d.ty_le === 0 ? '' : ((d.dot <= ky && !ok) ? 'Chưa đạt mốc' : (d.dot < ky ? 'Đã qua' : (d.dot === ky ? 'Kỳ này' : 'Chưa đến')));
      var value = roundVnd(GT * d.ty_le);
      var given = ex.paidActual ? ex.paidActual[i] : undefined;
      var isDefault = given === undefined || given === null;
      var paidDefault = (d.dot < ky && ok) ? value : 0;
      var paid = isDefault ? paidDefault : amount('paidActual[' + i + ']', given);
      return {
        dot: d.dot, noi_dung: d.noi_dung, loai: d.loai,
        nguong_thuc_hien: d.nguong_thuc_hien, ty_le: d.ty_le,
        value: value,
        status: status, reached: ok, counted: d.dot <= ky && (d.loai === advance || ok),
        paidActual: paid, paidDefault: paidDefault, paidIsDefault: isDefault
      };
    });
    var paidTotal = 0;
    installments.forEach(function (d) { paidTotal += d.paidActual; });
    var v9 = paidTotal + voPaidBefore;
    var v10 = v8 - v9;

    var lines = [
      { no: 1, label: 'Tổng giá trị gói thầu (bao gồm VAT): báo giá + phát sinh + mục E', value: v1, ratio: null },
      { no: 2, label: 'Giá trị thực hiện đến kỳ này (phần báo giá + phát sinh đã làm + mục E)', value: v2, ratio: v1 > 0 ? v2 / v1 : 0 },
      { no: 3, label: 'Giá trị được thanh toán đến kỳ này (đợt đạt mốc + phát sinh đã làm + mục E)', value: v3, ratio: r3 },
      { no: 4, label: 'Giá trị giữ lại kỳ này (chỉ hiển thị, không trừ vào dòng 8)', value: v4, ratio: retention },
      { no: 5, label: 'Tạm ứng giá trị hợp đồng (bao gồm VAT)', value: v5, ratio: r5 },
      { no: 6, label: 'Hoàn trả tạm ứng', value: v6, ratio: null },
      { no: 7, label: 'Khấu trừ khác (tiền phạt, tiện ích, …)', value: v7, ratio: null },
      { no: 8, label: 'Tổng giá trị được thanh toán đến kỳ này (8) = (3) + (5) − (6) − (7)', value: v8, ratio: v1 > 0 ? v8 / v1 : 0 },
      { no: 9, label: 'Tổng giá trị thanh toán đến các kỳ trước (gồm tạm ứng) = tổng cột Đã thanh toán thực tế + đã thanh toán phát sinh và mục E', value: v9, ratio: null },
      { no: 10, label: 'Đề nghị thanh toán kỳ này (10) = (8) − (9)', value: v10, ratio: null }
    ];
    var values = {};
    lines.forEach(function (l) { values[l.no] = l.value; });

    var sumRatio = ratioOf(function () { return true; });
    var sumOk = Math.abs(sumRatio - 1) < EPS;
    var current = null;
    for (var i = 0; i < rows.length; i++) {
      if (rows[i].dot === ky) { current = rows[i]; break; }
    }
    var required = current ? current.nguong_thuc_hien : 0;
    var milestoneOk = pct + EPS >= required;
    var installmentSum = 0;
    installments.forEach(function (d) { installmentSum += d.value; });
    var gap4 = roundVnd(installmentSum - GT);
    var over = roundVnd(v9 - v8);
    var overOk = v9 <= v8 + 0.5;
    var checks = {
      sum: { ok: sumOk, value: sumRatio, text: sumOk ? 'Đủ 100 %' : 'CHƯA ĐỦ 100 %' },
      milestone: {
        ok: milestoneOk, required: required, actual: pct,
        text: milestoneOk ? 'Đạt điều kiện thanh toán' : 'CHƯA ĐẠT: thực hiện thấp hơn mốc'
      },
      installmentTotal: { ok: gap4 === 0, value: gap4, text: gap4 === 0 ? 'Khớp giá trị hợp đồng' : 'LỆCH ' + formatVnd(gap4) },
      overpaid: { ok: overOk, value: overOk ? 0 : over, text: overOk ? 'Hợp lệ' : 'ĐÃ THANH TOÁN VƯỢT: ' + formatVnd(over) }
    };
    // Kiểm 6: % thực hiện của phát sinh trong 0–100 % (voDone ≤ voValue), giá trị phát sinh và số tiền mục E không âm
    var rangeBad = voValue < 0 || voDone < 0 || voDone > voValue + 0.5 || eLines.some(function (l) { return l.amount < 0; });
    // hai điều kiện thêm của Kiểm 6 ở Excel (T45): hoàn trả (số LUỸ KẾ) không vượt số đã tạm ứng; đã trả cho phát sinh và mục E (luỹ kế) không vượt giá trị của chúng
    var repayBad = v6 > v5 + 0.5;
    var voPaidBad = voPaidBefore > Math.max(0, voValue + eValue) + 1;
    var reasons = [];
    if (rangeBad) { reasons.push(RANGE_REASON); }
    if (repayBad) { reasons.push(REPAY_REASON); }
    if (voPaidBad) { reasons.push(VO_PAID_REASON); }
    checks.range = { ok: reasons.length === 0, text: reasons.length ? 'LỆCH: ' + reasons.join('; ') : 'Hợp lệ', reasons: reasons };
    checks.list = [
      { no: 1, label: 'Tổng tỷ lệ các đợt trong lịch', check: checks.sum },
      { no: 2, label: 'Mốc thực hiện của kỳ này', check: checks.milestone },
      { no: 4, label: 'Tổng giá trị các đợt trừ giá trị hợp đồng', check: checks.installmentTotal },
      { no: 5, label: 'Đã thanh toán (9) không vượt được thanh toán (8)', check: checks.overpaid },
      { no: 6, label: '% thực hiện phát sinh 0–100 %; số tiền phát sinh và mục E không âm; hoàn trả không vượt số tạm ứng; đã trả phát sinh không vượt giá trị phát sinh', check: checks.range }
    ];

    return {
      contractValue: v1, quoteValue: GT, voValue: voValue, voDone: voDone, period: ky, progress: pct,
      sectionE: { lines: eLines, net: eNet, valueWithVat: eValue, vatRate: vatRate },
      lines: lines, values: values, installments: installments, checks: checks
    };
  }

  // ------------------------------------------------------------------ lộ trình
  //
  // Bản JavaScript của core/lp_baogia/roadmap_logic.py: HAI BẢN PHẢI TRÙNG NHAU (đối chiếu bằng
  // web/tests-trinh-duyet/chong_python_lo_trinh.js). Ngày là chuỗi yyyy-mm-dd; mọi phép tính ngày dùng số thứ tự ngày
  // lịch thuần (không dùng đối tượng ngày của trình duyệt) nên kết quả không phụ thuộc múi giờ của máy.
  // Quy tắc ngày như công thức sheet LO_TRINH và hàm WORKDAY của Excel: bước không có bước đứng trước bắt đầu ĐÚNG ngày
  // bắt đầu (kể cả thứ bảy, chủ nhật); bước sau bắt đầu ở ngày làm việc kế tiếp sau ngày kết thúc bước đứng trước;
  // kết thúc = WORKDAY(bắt đầu, số ngày − 1, ngày nghỉ).

  var ROADMAP_KIND = Object.freeze({ AREA: 'area', PACKAGE: 'package' });
  var ROADMAP_SOURCE = Object.freeze({ MANUAL: 'manual', COMPUTED: 'computed', MISSING: 'missing' });
  var ROADMAP_ERROR = Object.freeze({
    START_DATE: 'START_DATE_INVALID',
    HOLIDAY: 'HOLIDAY_INVALID',
    PRODUCTIVITY: 'PRODUCTIVITY_INVALID',
    PEOPLE: 'PEOPLE_INVALID',
    VERTICAL_DAYS: 'VERTICAL_DAYS_INVALID',
    MANUAL_DAYS: 'MANUAL_DAYS_INVALID',
    QUANTITY: 'QUANTITY_INVALID',
    QUANTITY_KIND: 'QUANTITY_KIND_INVALID',
    DAYS_ZERO: 'DAYS_ZERO',
    DAYS_TOO_LARGE: 'DAYS_TOO_LARGE',
    PREDECESSOR_MISSING: 'PREDECESSOR_MISSING',
    PREDECESSOR_SELF: 'PREDECESSOR_SELF',
    PREDECESSOR_CYCLE: 'PREDECESSOR_CYCLE',
    DATE_RANGE: 'DATE_OUT_OF_RANGE'
  });
  /** Số ngày tối đa của một bước; chặn vòng lặp và tràn lịch. */
  var ROADMAP_MAX_DAYS = 36500;
  var ROADMAP_TOO_LARGE = ROADMAP_MAX_DAYS + 1;
  /** Làm tròn 9 chữ số thập phân trước khi lên, như ROUND(x, 9) trong công thức Excel. */
  var CEIL_SCALE = 1e9;
  var NUMBER_PATTERN = /^[+-]?[0-9]+(\.[0-9]+)?$/;
  var ISO_DATE_PATTERN = /^([0-9]{4})-([0-9]{2})-([0-9]{2})$/;
  var ROADMAP_FIRST_YEAR = 1900;
  var ROADMAP_BLANK = 'blank';
  var ROADMAP_VALID = 'ok';
  var ROADMAP_BAD = 'bad';

  /** Số ngày kể từ 1970-01-01 của ngày dương lịch (thuật toán days_from_civil, năm ≥ 1). */
  function daysFromCivil(y, m, d) {
    var yy = m <= 2 ? y - 1 : y;
    var era = Math.floor(yy / 400);
    var yoe = yy - era * 400;
    var mp = (m + 9) % 12;
    var doy = Math.floor((153 * mp + 2) / 5) + d - 1;
    var doe = yoe * 365 + Math.floor(yoe / 4) - Math.floor(yoe / 100) + doy;
    return era * 146097 + doe - 719468;
  }

  /** Ngược của daysFromCivil: [năm, tháng, ngày]. */
  function civilFromDays(z) {
    var zz = z + 719468;
    var era = Math.floor(zz / 146097);
    var doe = zz - era * 146097;
    var yoe = Math.floor((doe - Math.floor(doe / 1460) + Math.floor(doe / 36524) - Math.floor(doe / 146096)) / 365);
    var doy = doe - (365 * yoe + Math.floor(yoe / 4) - Math.floor(yoe / 100));
    var mp = Math.floor((5 * doy + 2) / 153);
    var d = doy - Math.floor((153 * mp + 2) / 5) + 1;
    var m = mp < 10 ? mp + 3 : mp - 9;
    return [yoe + era * 400 + (m <= 2 ? 1 : 0), m, d];
  }

  var ROADMAP_LAST_DAY = daysFromCivil(9999, 12, 31);

  function padDigits(n, width) {
    var s = String(n);
    while (s.length < width) { s = '0' + s; }
    return s;
  }

  function roadmapIso(day) {
    var c = civilFromDays(day);
    return padDigits(c[0], 4) + '-' + padDigits(c[1], 2) + '-' + padDigits(c[2], 2);
  }

  /** Đọc một ô số: { state: blank | ok | bad, value }. Chấp nhận số hữu hạn và chuỗi số thập phân; mọi thứ khác là bad. */
  function roadmapNumber(raw) {
    if (raw === null || raw === undefined) { return { state: ROADMAP_BLANK, value: 0 }; }
    var n = NaN;
    if (typeof raw === 'number') {
      n = raw;
    } else if (typeof raw === 'string') {
      var text = raw.trim();
      if (text === '') { return { state: ROADMAP_BLANK, value: 0 }; }
      n = NUMBER_PATTERN.test(text) ? Number(text) : NaN;
    }
    return isFinite(n) ? { state: ROADMAP_VALID, value: n } : { state: ROADMAP_BAD, value: 0 };
  }

  /** Đọc ngày yyyy-mm-dd (từ năm 1900, phải có thật trên lịch): { state, day } với day là số ngày từ 1970-01-01. */
  function roadmapDay(raw) {
    if (raw === null || raw === undefined) { return { state: ROADMAP_BLANK, day: 0 }; }
    if (typeof raw !== 'string') { return { state: ROADMAP_BAD, day: 0 }; }
    var text = raw.trim();
    if (text === '') { return { state: ROADMAP_BLANK, day: 0 }; }
    var found = ISO_DATE_PATTERN.exec(text);
    if (!found) { return { state: ROADMAP_BAD, day: 0 }; }
    var y = Number(found[1]);
    var m = Number(found[2]);
    var d = Number(found[3]);
    if (y < ROADMAP_FIRST_YEAR || m < 1 || m > 12 || d < 1 || d > 31) { return { state: ROADMAP_BAD, day: 0 }; }
    var z = daysFromCivil(y, m, d);
    var back = civilFromDays(z);
    return (back[0] === y && back[1] === m && back[2] === d) ? { state: ROADMAP_VALID, day: z } : { state: ROADMAP_BAD, day: 0 };
  }

  /** Thứ trong tuần của số ngày từ 1970-01-01 (1970-01-01 là thứ năm): thứ hai = 0 … chủ nhật = 6. */
  function weekdayOf(day) {
    return (((day + 3) % 7) + 7) % 7;
  }

  /** Tiến count (≥ 1) ngày thứ hai–thứ sáu kể từ day; thứ bảy, chủ nhật đếm như sát sau thứ sáu. */
  function addWeekdays(day, count) {
    var weekday = weekdayOf(day);
    var total = Math.min(weekday, 4) + count;
    return day - weekday + 7 * Math.floor(total / 5) + (total % 5);
  }

  /** WORKDAY(day, count, holidays) với count ≥ 0; holidays tăng dần, chỉ gồm ngày thứ hai–thứ sáu. */
  function roadmapWorkday(day, count, holidays) {
    if (count === 0) { return day; }
    var target = addWeekdays(day, count);
    for (var i = 0; i < holidays.length; i++) {
      if (holidays[i] <= day) { continue; }
      if (holidays[i] > target) { break; }
      target = addWeekdays(target, 1);
    }
    return target;
  }

  /**
   * Làm tròn lên bền với sai số dấu phẩy động, như ROUNDUP(ROUND(x, 9), 0) của Excel (x ≥ 0):
   * 21 / (0,7 × 1) = 30,000000000000004 ra 30 chứ không ra 31.
   */
  function ceilRobust(x) {
    var scaled = x * CEIL_SCALE;
    if (!isFinite(scaled)) { return Math.ceil(x); }
    return Math.ceil(Math.floor(scaled + 0.5) / CEIL_SCALE);
  }

  function roadmapError(code, where, message, step) {
    return { code: code, field: where, message: message, step: step === undefined ? null : step };
  }

  function roadmapStartDay(raw, errors) {
    var r = roadmapDay(raw);
    if (r.state === ROADMAP_BAD) {
      errors.push(roadmapError(ROADMAP_ERROR.START_DATE, 'startDate', 'ngày bắt đầu phải là ngày có thật dạng yyyy-mm-dd, từ năm 1900'));
    }
    return r.state === ROADMAP_VALID ? r.day : null;
  }

  /** Ngày nghỉ hợp lệ rơi vào thứ hai–thứ sáu, bỏ trùng, tăng dần; ngày sai báo lỗi và bị bỏ. */
  function roadmapHolidays(list, errors) {
    var seen = {};
    var days = [];
    list.forEach(function (item, index) {
      var r = roadmapDay(item);
      if (r.state === ROADMAP_BAD) {
        errors.push(roadmapError(ROADMAP_ERROR.HOLIDAY, 'holidays[' + index + ']', 'ngày nghỉ phải là ngày có thật dạng yyyy-mm-dd, từ năm 1900'));
      } else if (r.state === ROADMAP_VALID && weekdayOf(r.day) < 5 && !seen[r.day]) {
        seen[r.day] = true;
        days.push(r.day);
      }
    });
    return days.sort(function (a, b) { return a - b; });
  }

  /** Bộ môn -> { productivity, people }; ô trống hoặc sai thành null (ô sai còn báo lỗi). Bộ môn xếp theo tên. */
  function roadmapLaborTable(labor, errors) {
    var table = Object.create(null);
    Object.keys(labor).sort().forEach(function (code) {
      var entry = labor[code] || {};
      var p = roadmapNumber(entry.productivity);
      if (p.state === ROADMAP_BAD || (p.state === ROADMAP_VALID && p.value <= 0)) {
        errors.push(roadmapError(ROADMAP_ERROR.PRODUCTIVITY, 'labor.' + code + '.productivity', 'năng suất phải là số lớn hơn 0'));
        p = { state: ROADMAP_BAD, value: 0 };
      }
      var n = roadmapNumber(entry.people);
      if (n.state === ROADMAP_BAD || (n.state === ROADMAP_VALID && (n.value <= 0 || Math.floor(n.value) !== n.value))) {
        errors.push(roadmapError(ROADMAP_ERROR.PEOPLE, 'labor.' + code + '.people', 'số người phải là số nguyên lớn hơn 0'));
        n = { state: ROADMAP_BAD, value: 0 };
      }
      table[code] = {
        productivity: p.state === ROADMAP_VALID ? p.value : null,
        people: n.state === ROADMAP_VALID ? n.value : null
      };
    });
    return table;
  }

  function roadmapVerticalDays(raw, errors) {
    var r = roadmapNumber(raw);
    if (r.state === ROADMAP_BAD || (r.state === ROADMAP_VALID && r.value < 0)) {
      errors.push(roadmapError(ROADMAP_ERROR.VERTICAL_DAYS, 'verticalDaysPerPackage', 'ngày công một gói trục đứng phải là số không âm'));
      return null;
    }
    return r.state === ROADMAP_VALID ? r.value : null;
  }

  /** Làm tròn lên số ngày; số quá lớn hoặc không hữu hạn trả ROADMAP_TOO_LARGE để không tràn. */
  function roadmapCeilDays(x) {
    if (!isFinite(x) || x > ROADMAP_TOO_LARGE) { return ROADMAP_TOO_LARGE; }
    return Math.min(ceilRobust(x), ROADMAP_TOO_LARGE);
  }

  /** Số ngày tính từ nhân lực của bước thứ k (từ 0); null khi thiếu bất kỳ số nào cần dùng. */
  function roadmapLaborDays(step, k, table, vertical, errors) {
    var q = roadmapNumber(step.quantity);
    if (q.state === ROADMAP_BLANK) { return null; }
    if (q.state === ROADMAP_BAD || q.value < 0) {
      errors.push(roadmapError(ROADMAP_ERROR.QUANTITY, 'steps[' + k + '].quantity', 'khối lượng phải là số không âm', k + 1));
      return null;
    }
    var kind = step.quantityKind;
    if (kind !== ROADMAP_KIND.AREA && kind !== ROADMAP_KIND.PACKAGE) {
      errors.push(roadmapError(ROADMAP_ERROR.QUANTITY_KIND, 'steps[' + k + '].quantityKind', 'loại khối lượng phải là area (m²) hoặc package (gói)', k + 1));
      return null;
    }
    var parts = [];
    var disciplines = step.disciplines || [];
    for (var i = 0; i < disciplines.length; i++) {
      var entry = table[disciplines[i]];
      if (!entry || entry.people === null) { return null; }
      if (kind === ROADMAP_KIND.AREA) {
        if (entry.productivity === null) { return null; }
        parts.push(roadmapCeilDays(q.value / (entry.productivity * entry.people)));
      } else {
        if (vertical === null) { return null; }
        parts.push(roadmapCeilDays(q.value * vertical / entry.people));
      }
    }
    return parts.length ? Math.max.apply(null, parts) : null;
  }

  /** Số ngày hiệu lực và nguồn: nhập tay đè số tính; nhập tay sai thì bước không có số ngày (không lùi về số tính). */
  function roadmapEffectiveDays(step, laborDays, k, errors) {
    var m = roadmapNumber(step.manualDays);
    var at = 'steps[' + k + ']';
    if (m.state !== ROADMAP_BLANK) {
      if (m.state === ROADMAP_VALID && Math.floor(m.value) === m.value && m.value >= 1 && m.value <= ROADMAP_MAX_DAYS) {
        return { days: m.value, source: ROADMAP_SOURCE.MANUAL };
      }
      errors.push(roadmapError(ROADMAP_ERROR.MANUAL_DAYS, at + '.manualDays', 'số ngày nhập tay phải là số nguyên từ 1 đến ' + ROADMAP_MAX_DAYS, k + 1));
      return { days: null, source: ROADMAP_SOURCE.MISSING };
    }
    if (laborDays === null) { return { days: null, source: ROADMAP_SOURCE.MISSING }; }
    if (laborDays === 0) {
      errors.push(roadmapError(ROADMAP_ERROR.DAYS_ZERO, at + '.quantity', 'số ngày tính từ nhân lực bằng 0 (khối lượng hoặc ngày công bằng 0): nhập tay số ngày từ 1', k + 1));
      return { days: null, source: ROADMAP_SOURCE.MISSING };
    }
    if (laborDays > ROADMAP_MAX_DAYS) {
      errors.push(roadmapError(ROADMAP_ERROR.DAYS_TOO_LARGE, at + '.quantity', 'số ngày tính từ nhân lực vượt ' + ROADMAP_MAX_DAYS + ': kiểm khối lượng, năng suất, số người', k + 1));
      return { days: null, source: ROADMAP_SOURCE.MISSING };
    }
    return { days: laborDays, source: ROADMAP_SOURCE.COMPUTED };
  }

  /** Bước đứng trước dùng được (chỉ số từ 0) và cờ blocked = có nhập bước đứng trước nhưng không dùng được. */
  function roadmapReadPredecessors(steps, errors) {
    var parent = [];
    var blocked = [];
    steps.forEach(function (step, k) {
      parent.push(null);
      blocked.push(false);
      var p = roadmapNumber(step.predecessor);
      if (p.state === ROADMAP_BLANK) { return; }
      var at = 'steps[' + k + '].predecessor';
      if (p.state === ROADMAP_BAD || Math.floor(p.value) !== p.value || p.value < 1 || p.value > steps.length) {
        errors.push(roadmapError(ROADMAP_ERROR.PREDECESSOR_MISSING, at, 'bước đứng trước phải là số thứ tự của một bước có trong bảng', k + 1));
        blocked[k] = true;
      } else if (p.value === k + 1) {
        errors.push(roadmapError(ROADMAP_ERROR.PREDECESSOR_SELF, at, 'bước không thể đứng sau chính nó', k + 1));
        blocked[k] = true;
      } else {
        parent[k] = p.value - 1;
      }
    });
    return { parent: parent, blocked: blocked };
  }

  /** Tìm các bước nằm trên vòng đứng-trước, báo lỗi mỗi bước một lần, rồi cắt vòng để các bước còn lại xếp được. */
  function roadmapCutCycles(link, errors) {
    var n = link.parent.length;
    var state = [];
    var onCycle = [];
    for (var i = 0; i < n; i++) { state.push(0); onCycle.push(false); }
    for (var first = 0; first < n; first++) {
      if (state[first]) { continue; }
      var path = [];
      var k = first;
      while (k !== null && state[k] === 0) {
        state[k] = 1;
        path.push(k);
        k = link.parent[k];
      }
      if (k !== null && state[k] === 1) {
        path.slice(path.indexOf(k)).forEach(function (member) { onCycle[member] = true; });
      }
      path.forEach(function (visited) { state[visited] = 2; });
    }
    onCycle.forEach(function (flag, idx) {
      if (!flag) { return; }
      errors.push(roadmapError(ROADMAP_ERROR.PREDECESSOR_CYCLE, 'steps[' + idx + '].predecessor', 'các bước đứng trước nhau tạo thành vòng', idx + 1));
      link.blocked[idx] = true;
      link.parent[idx] = null;
    });
  }

  /** Xếp một bước, biết bước đứng trước đã xếp. Công thức ô I và J của LO_TRINH. */
  function roadmapPlaceOne(k, ctx) {
    var p = ctx.parent[k];
    var first;
    if (ctx.blocked[k] || ctx.start === null) {
      first = null;
    } else if (p === null) {
      first = ctx.start;
    } else {
      first = ctx.finish[p] === null ? null : roadmapWorkday(ctx.finish[p], 1, ctx.holidays);
    }
    var last = null;
    if (first !== null && first > ROADMAP_LAST_DAY) { first = null; ctx.overflow[k] = true; }
    if (first !== null && ctx.days[k] !== null) {
      last = roadmapWorkday(first, ctx.days[k] - 1, ctx.holidays);
      if (last > ROADMAP_LAST_DAY) { last = null; ctx.overflow[k] = true; }
    }
    ctx.begin[k] = first;
    ctx.finish[k] = last;
  }

  /** Xếp mọi bước theo thứ tự phụ thuộc (không đệ quy; vòng đã bị cắt). */
  function roadmapPlace(ctx) {
    var n = ctx.parent.length;
    var done = [];
    for (var i = 0; i < n; i++) {
      done.push(false);
      ctx.begin.push(null);
      ctx.finish.push(null);
      ctx.overflow.push(false);
    }
    for (var first = 0; first < n; first++) {
      var stack = [first];
      while (stack.length) {
        var k = stack[stack.length - 1];
        var p = ctx.parent[k];
        if (done[k]) {
          stack.pop();
        } else if (p !== null && !done[p]) {
          stack.push(p);
        } else {
          roadmapPlaceOne(k, ctx);
          done[k] = true;
          stack.pop();
        }
      }
    }
  }

  /** Ném lỗi (theo khuôn fail) khi đầu vào sai KIỂU: đó là lỗi của nơi gọi, không phải ô nhập sai. */
  function roadmapAssertShape(input) {
    if (!input || typeof input !== 'object' || Array.isArray(input)) { fail('input', input, 'phải là đối tượng {startDate, holidays, steps, labor, verticalDaysPerPackage}.'); }
    if (input.steps !== undefined && input.steps !== null && !Array.isArray(input.steps)) { fail('steps', input.steps, 'phải là mảng các bước.'); }
    if (input.holidays !== undefined && input.holidays !== null && !Array.isArray(input.holidays)) { fail('holidays', input.holidays, 'phải là mảng ngày yyyy-mm-dd.'); }
    if (input.labor !== undefined && input.labor !== null && (typeof input.labor !== 'object' || Array.isArray(input.labor))) { fail('labor', input.labor, 'phải là đối tượng {bộ môn: {productivity, people}}.'); }
    (input.steps || []).forEach(function (s, i) {
      if (!s || typeof s !== 'object' || Array.isArray(s)) { fail('steps[' + i + ']', s, 'mỗi bước phải là đối tượng.'); }
      if (s.disciplines !== undefined && s.disciplines !== null && !Array.isArray(s.disciplines)) { fail('steps[' + i + '].disciplines', s.disciplines, 'phải là mảng tên bộ môn.'); }
    });
  }

  /**
   * Tính lộ trình: số ngày từ nhân lực, ngày bắt đầu/kết thúc từng bước, ngày hoàn thành cả lộ trình.
   * @param {object} input
   *   startDate  'yyyy-mm-dd' hoặc trống (trống thì mọi ngày trống)
   *   holidays   mảng 'yyyy-mm-dd' (ngày sai báo lỗi và bị bỏ; ngày rơi vào thứ bảy, chủ nhật không có tác dụng)
   *   steps      mảng bước: { quantity, quantityKind: 'area'|'package', disciplines: [tên bộ môn], manualDays, predecessor }
   *              quantity trống = không có khối lượng; manualDays trống = dùng số tính; predecessor là số thứ tự (từ 1) của bước
   *              đứng trước, trống = bắt đầu đúng ngày bắt đầu lộ trình
   *   labor      { bộ môn: { productivity: m²/người/ngày, people: số người nguyên } }
   *   verticalDaysPerPackage  ngày công một gói trục đứng (≥ 0)
   * Ô số nhận số hoặc chuỗi số thập phân; trống là null, undefined hoặc chuỗi rỗng.
   * @throws {Error} chỉ khi đầu vào sai KIỂU (steps không phải mảng, bước không phải đối tượng...). Ô nhập sai không ném lỗi.
   * @returns {{steps: Array<{no, daysFromLabor, daysEffective, daysSource, start, end}>, finishDate, totalDays,
   *            spanCalendarDays, errors: Array<{code, field, message, step}>}}
   *   daysFromLabor: số ngày tính từ nhân lực (null nếu thiếu số); daysEffective: số ngày dùng để xếp (nhập tay đè số tính);
   *   daysSource: 'manual' | 'computed' | 'missing'; start, end: 'yyyy-mm-dd' hoặc null;
   *   finishDate: ngày kết thúc muộn nhất; totalDays: tổng số ngày hiệu lực các bước (như ô Cộng của cột G);
   *   spanCalendarDays: số ngày lịch từ ngày bắt đầu đến ngày hoàn thành, gồm cả hai đầu.
   */
  function computeRoadmap(input) {
    roadmapAssertShape(input);
    var errors = [];
    var steps = input.steps || [];
    var start = roadmapStartDay(input.startDate, errors);
    var holidays = roadmapHolidays(input.holidays || [], errors);
    var table = roadmapLaborTable(input.labor || {}, errors);
    var vertical = roadmapVerticalDays(input.verticalDaysPerPackage, errors);
    var laborDays = [];
    var days = [];
    var sources = [];
    steps.forEach(function (step, k) {
      var computed = roadmapLaborDays(step, k, table, vertical, errors);
      var eff = roadmapEffectiveDays(step, computed, k, errors);
      laborDays.push(computed !== null && computed <= ROADMAP_MAX_DAYS ? computed : null);
      days.push(eff.days);
      sources.push(eff.source);
    });
    var link = roadmapReadPredecessors(steps, errors);
    roadmapCutCycles(link, errors);
    var ctx = { parent: link.parent, blocked: link.blocked, days: days, start: start, holidays: holidays, begin: [], finish: [], overflow: [] };
    roadmapPlace(ctx);
    ctx.overflow.forEach(function (flag, k) {
      if (flag) { errors.push(roadmapError(ROADMAP_ERROR.DATE_RANGE, 'steps[' + k + ']', 'ngày tính ra vượt năm 9999', k + 1)); }
    });
    var rows = steps.map(function (step, k) {
      return {
        no: k + 1, daysFromLabor: laborDays[k], daysEffective: days[k], daysSource: sources[k],
        start: ctx.begin[k] === null ? null : roadmapIso(ctx.begin[k]),
        end: ctx.finish[k] === null ? null : roadmapIso(ctx.finish[k])
      };
    });
    var ends = ctx.finish.filter(function (e) { return e !== null; });
    var given = days.filter(function (d) { return d !== null; });
    var lastDay = ends.length ? Math.max.apply(null, ends) : null;
    var total = null;
    given.forEach(function (d) { total = (total === null ? 0 : total) + d; });
    return {
      steps: rows,
      finishDate: lastDay === null ? null : roadmapIso(lastDay),
      totalDays: total,
      spanCalendarDays: (lastDay !== null && start !== null) ? lastDay - start + 1 : null,
      errors: errors
    };
  }

  /**
   * WORKDAY(startDate, count, holidays) trên chuỗi yyyy-mm-dd (count nguyên ≥ 0). startDate sai thì null; ngày nghỉ sai bị bỏ.
   * Ngày kết quả vượt năm 9999 cũng là null.
   */
  function addWorkdays(startDate, count, holidays) {
    if (typeof count !== 'number' || !isFinite(count) || Math.floor(count) !== count || count < 0) {
      fail('count', count, 'số ngày làm việc phải là số nguyên ≥ 0.');
    }
    var s = roadmapDay(startDate);
    if (s.state !== ROADMAP_VALID) { return null; }
    var result = roadmapWorkday(s.day, count, roadmapHolidays(holidays || [], []));
    return result <= ROADMAP_LAST_DAY ? roadmapIso(result) : null;
  }

  // ------------------------------------------------------------------ lộ trình trên trang web (T39b)
  //
  // Phần thêm cho giao diện; bản Python của cùng các hàm nằm cuối core/lp_baogia/roadmap_logic.py (hai bản phải trùng nhau).

  var ROADMAP_REPEAT_CODE = 'REPEAT_FACTOR_INVALID';
  /** Nguồn khối lượng của một bước, đúng khuôn `lo_trinh.buoc[].nguon_kl` trong dữ liệu dự án. */
  var ROADMAP_SOURCE_KIND = Object.freeze({ TOTAL: 'tong_dt', BLOCK: 'dt_khoi', PRICE: 'don_gia' });

  /**
   * Hệ số lặp của lịch chi tiết (không dùng để tính ngày ở lộ trình này): trống là hợp lệ, số thì phải trong [0, 1].
   * @returns {{state: 'blank'|'ok'|'bad', value: number|null, error: {code, field, message, step}|null}}
   */
  function checkRepeatFactor(raw) {
    var r = roadmapNumber(raw);
    if (r.state === ROADMAP_BAD || (r.state === ROADMAP_VALID && (r.value < 0 || r.value > 1))) {
      return { state: ROADMAP_BAD, value: null, error: roadmapError(ROADMAP_REPEAT_CODE, 'repeatFactor', 'hệ số lặp phải là số từ 0 đến 1') };
    }
    return { state: r.state, value: r.state === ROADMAP_VALID ? r.value : null, error: null };
  }

  /** '2027-01-04' → '04/01/2027'; ngày trống hoặc sai trả chuỗi rỗng. */
  function formatDate(iso) {
    var r = roadmapDay(iso);
    if (r.state !== ROADMAP_VALID) { return ''; }
    var c = civilFromDays(r.day);
    return padDigits(c[2], 2) + '/' + padDigits(c[1], 2) + '/' + padDigits(c[0], 4);
  }

  /** Số ngày lịch từ `from` đến `to` (cùng ngày = 0, `to` trước `from` là số âm); một trong hai ngày sai thì null. */
  function calendarDaysBetween(from, to) {
    var a = roadmapDay(from);
    var b = roadmapDay(to);
    if (a.state !== ROADMAP_VALID || b.state !== ROADMAP_VALID) { return null; }
    return b.day - a.day;
  }

  /**
   * Khối lượng một bước theo nguồn khai trong dữ liệu dự án (`lo_trinh.buoc[k].nguon_kl`) và đơn giá hiện hành `prices`
   * (đủ mọi mã, như `defaultPrices` hoặc đơn giá trong kho). null thì bước không có khối lượng.
   * { loai: 'tong_dt' } tổng dt_san mọi tầng; { loai: 'dt_khoi', khoi } tổng dt_san các tầng của khối; { loai: 'don_gia', ma } giá trị mã đơn giá.
   * Nguồn lạ, khối không có tầng nào, mã đơn giá không có là lỗi (không đoán).
   */
  function roadmapQuantity(project, prices, source) {
    if (source === null || source === undefined) { return null; }
    var kind = source.loai;
    if (kind === ROADMAP_SOURCE_KIND.TOTAL) { return areaSummary(project).total; }
    if (kind === ROADMAP_SOURCE_KIND.BLOCK) {
      var blocks = areaSummary(project).byKhoi;
      var block = Object.prototype.hasOwnProperty.call(blocks, source.khoi) ? blocks[source.khoi] : null;
      if (!block || block.floors === 0) { fail('nguon_kl.khoi', source.khoi, 'dự án không có tầng nào thuộc khối này.'); }
      return block.area;
    }
    if (kind === ROADMAP_SOURCE_KIND.PRICE) {
      var table = prices || {};
      if (typeof source.ma !== 'string' || !Object.prototype.hasOwnProperty.call(table, source.ma)) { fail('nguon_kl.ma', source.ma, 'dự án không có mã đơn giá này.'); }
      return table[source.ma];
    }
    return fail('nguon_kl.loai', kind, 'chỉ nhận ' + ROADMAP_SOURCE_KIND.TOTAL + ', ' + ROADMAP_SOURCE_KIND.BLOCK + ', ' + ROADMAP_SOURCE_KIND.PRICE + '.');
  }

  /** Kiểm khối `lo_trinh` của dữ liệu dự án (có thì phải đúng khuôn); lỗi cộng vào `errs`. */
  function validateRoadmapPlan(project, errs) {
    var plan = project.lo_trinh;
    if (!plan || typeof plan !== 'object' || Array.isArray(plan)) { errs.push('"lo_trinh" nếu có phải là đối tượng {bo_mon, buoc, ngay_nghi_toi_da}.'); return; }
    function isInt(x, lo) { return typeof x === 'number' && isFinite(x) && Math.floor(x) === x && x >= lo; }
    var codes = [];
    if (!Array.isArray(plan.bo_mon)) { errs.push('lo_trinh.bo_mon phải là mảng {ma, ten}.'); }
    else {
      plan.bo_mon.forEach(function (d, i) {
        var tag = 'lo_trinh.bo_mon[' + i + ']';
        if (!d || typeof d.ma !== 'string' || d.ma === '' || typeof d.ten !== 'string') { errs.push(tag + ': cần {ma, ten} là chuỗi, ma không rỗng.'); }
        else if (codes.indexOf(d.ma) >= 0) { errs.push(tag + ': mã bộ môn "' + d.ma + '" bị lặp.'); }
        else { codes.push(d.ma); }
      });
    }
    if (!isInt(plan.ngay_nghi_toi_da, 0)) { errs.push('lo_trinh.ngay_nghi_toi_da phải là số nguyên ≥ 0 (nhận ' + shown(plan.ngay_nghi_toi_da) + ').'); }
    if (!Array.isArray(plan.buoc) || plan.buoc.length === 0) { errs.push('lo_trinh.buoc phải là mảng có ít nhất một bước.'); return; }
    var floors = floorsOf(project);
    plan.buoc.forEach(function (b, i) {
      var tag = 'lo_trinh.buoc[' + i + ']';
      if (!b || typeof b !== 'object') { errs.push(tag + ': không phải đối tượng.'); return; }
      if (typeof b.ten !== 'string' || b.ten === '') { errs.push(tag + ': thiếu "ten".'); }
      var s = b.nguon_kl;
      if (s !== null && s !== undefined) {
        if (typeof s !== 'object') { errs.push(tag + '.nguon_kl: phải là null hoặc đối tượng.'); }
        else if (s.loai === ROADMAP_SOURCE_KIND.BLOCK && !floors.some(function (f) { return f.khoi === s.khoi; })) { errs.push(tag + '.nguon_kl: khối "' + s.khoi + '" không có tầng nào.'); }
        else if (s.loai === ROADMAP_SOURCE_KIND.PRICE && !(project.don_gia && Object.prototype.hasOwnProperty.call(project.don_gia, s.ma))) { errs.push(tag + '.nguon_kl: mã đơn giá "' + s.ma + '" không có trong don_gia.'); }
        else if (s.loai !== ROADMAP_SOURCE_KIND.TOTAL && s.loai !== ROADMAP_SOURCE_KIND.BLOCK && s.loai !== ROADMAP_SOURCE_KIND.PRICE) { errs.push(tag + '.nguon_kl.loai phải là tong_dt, dt_khoi hoặc don_gia (nhận ' + shown(s.loai) + ').'); }
      }
      var hasSource = s !== null && s !== undefined;
      if (hasSource && b.loai_kl !== ROADMAP_KIND.AREA && b.loai_kl !== ROADMAP_KIND.PACKAGE) { errs.push(tag + ': có nguon_kl thì "loai_kl" phải là area hoặc package.'); }
      if (!hasSource && b.loai_kl !== null && b.loai_kl !== undefined) { errs.push(tag + ': không có nguon_kl thì "loai_kl" phải là null.'); }
      var members = b.bo_mon === undefined ? [] : b.bo_mon;
      if (!Array.isArray(members)) { errs.push(tag + '.bo_mon phải là mảng mã bộ môn.'); }
      else {
        members.forEach(function (c) { if (codes.indexOf(c) < 0) { errs.push(tag + '.bo_mon: bộ môn "' + c + '" chưa khai ở lo_trinh.bo_mon.'); } });
        if (members.length && !hasSource) { errs.push(tag + ': gắn bộ môn thì phải có nguon_kl.'); }
      }
      if (b.buoc_truoc !== null && b.buoc_truoc !== undefined && (!isInt(b.buoc_truoc, 1) || b.buoc_truoc > plan.buoc.length || b.buoc_truoc === i + 1)) {
        errs.push(tag + '.buoc_truoc phải là số thứ tự của một bước khác trong bảng (nhận ' + shown(b.buoc_truoc) + ').');
      }
      if (b.dot_thanh_toan !== null && b.dot_thanh_toan !== undefined && !isInt(b.dot_thanh_toan, 1)) { errs.push(tag + '.dot_thanh_toan phải là số nguyên ≥ 1 hoặc null.'); }
    });
  }

  return {
    version: VERSION,
    ROLE: ROLE,
    SECTION_KIND: SECTION_KIND,
    BASE_PRICE_CODES: BASE_PRICE_CODES,
    COMBINE_PRICE_CODES: COMBINE_PRICE_CODES,
    CLASH_PRICE_CODES: CLASH_PRICE_CODES,
    VERTICAL_PRICE_CODES: VERTICAL_PRICE_CODES,
    TOWER_DEDUCT_CODES: TOWER_DEDUCT_CODES,
    PODIUM_DEDUCT_CODES: PODIUM_DEDUCT_CODES,
    PAYMENT_TYPES: PAYMENT_TYPES,
    SECTION_E_LINES: SECTION_E_LINES,
    RATIO_CODES: RATIO_CODES,
    fail: fail,
    defaultPrices: defaultPrices,
    resolvePrices: resolvePrices,
    checkPrice: checkPrice,
    isRatioCode: isRatioCode,
    assertProject: assertProject,
    assertVatRange: assertVatRange,
    vatMaxOf: vatMaxOf,
    TEXT: Object.freeze({ VAT_UNSET: VAT_UNSET_TEXT, VAT_OUT_OF_RANGE_PREFIX: VAT_OUT_OF_RANGE_PREFIX, PRICE_MISSING: PRICE_MISSING_TEXT, RANGE: RANGE_TEXT, REPAY_OVER: 'LỆCH: ' + REPAY_REASON, VO_PAID_OVER: 'LỆCH: ' + VO_PAID_REASON }),
    modelPriceCodes: modelPriceCodes,
    packagesOf: packagesOf,
    packageCodes: packageCodes,
    ownPricesOf: ownPricesOf,
    ownPriceOf: ownPriceOf,
    systemPriceCode: systemPriceCode,
    ownPriceCodesInPriceOrder: ownPriceCodesInPriceOrder,
    roomRatesOf: roomRatesOf,
    roomRateCodeOf: roomRateCodeOf,
    requiredPriceCodes: requiredPriceCodes,
    blocksOf: blocksOf,
    blockByRole: blockByRole,
    roleOf: roleOf,
    systemsOf: systemsOf,
    systemCodes: systemCodes,
    systemCodesInPriceOrder: systemCodesInPriceOrder,
    towersOf: towersOf,
    optionRule: optionRule,
    optionVertical: optionVertical,
    referenceOption: referenceOption,
    areaSummary: areaSummary,
    groupFloors: groupFloors,
    groupTowerFloors: groupTowerFloors,
    validateProject: validateProject,
    computeQuote: computeQuote,
    computeAllOptions: computeAllOptions,
    computeFloorBreakdown: computeFloorBreakdown,
    computePayment: computePayment,
    computeVariations: computeVariations,
    computeRoadmap: computeRoadmap,
    addWorkdays: addWorkdays,
    ceilRobust: ceilRobust,
    checkRepeatFactor: checkRepeatFactor,
    formatDate: formatDate,
    calendarDaysBetween: calendarDaysBetween,
    roadmapQuantity: roadmapQuantity,
    ROADMAP: Object.freeze({ KIND: ROADMAP_KIND, SOURCE: ROADMAP_SOURCE, ERROR: ROADMAP_ERROR, MAX_DAYS: ROADMAP_MAX_DAYS, QUANTITY: ROADMAP_SOURCE_KIND, REPEAT_CODE: ROADMAP_REPEAT_CODE }),
    padSchedule: padSchedule,
    vatToRate: vatToRate,
    roundVnd: roundVnd,
    formatVnd: formatVnd,
    formatNumber: formatNumber,
    formatPercent: formatPercent
  };
}));
