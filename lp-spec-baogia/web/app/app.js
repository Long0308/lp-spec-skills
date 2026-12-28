/*!
 * app.js — GIAO DIỆN báo giá BIM (vanilla + custom element + GSAP).
 *
 * Lộ ra hai thứ:
 *   LPBaoGiaApp.mount(rootElement, { project, prices?, onChange? })  → tay cầm điều khiển
 *   <lp-bao-gia du-an="da1"></lp-bao-gia>                           → custom element (light DOM)
 *
 * Quy ước nhúng nhiều bản: mọi truy vấn DOM đi từ rootElement, không dùng id toàn cục,
 * class CSS đều có tiền tố "lpbg-", mỗi bản có kho trạng thái riêng.
 * Mọi con số hiển thị do lõi bao-gia-core.js tính; file này không tự tính tiền.
 * Nạp sau: gsap, dữ liệu dự án, bao-gia-core.js, bao-gia-store.js.
 */
(function (global) {
  'use strict';

  var Core = global.LPBaoGiaCore;
  var Store = global.LPBaoGiaStore;
  if (!Core || !Store) {
    throw new Error('Thiếu LPBaoGiaCore hoặc LPBaoGiaStore: nạp core/bao-gia-core.js và core/bao-gia-store.js trước app/app.js.');
  }
  var doc = global.document;
  var VERSION = '1.0.0';
  var ELEMENT_NAME = 'lp-bao-gia';
  /** Đường dẫn của chính app.js, dùng để tìm data/<mã>.js khi dự án chưa được nạp sẵn. */
  var scriptBase = (doc.currentScript && doc.currentScript.src) || '';
  /** Định danh XML namespace của SVG (chuỗi định danh theo chuẩn, KHÔNG phải địa chỉ để gọi mạng). */
  var XMLNS_SVG = 'http://www.w3.org/2000/svg';
  var mqReduce = global.matchMedia ? global.matchMedia('(prefers-reduced-motion: reduce)') : null;

  /** Có chạy hiệu ứng GSAP không: cần gsap và người dùng không bật "giảm chuyển động". */
  function motionOn() {
    return !!global.gsap && !(mqReduce && mqReduce.matches);
  }

  // ------------------------------------------------------------------ dựng DOM

  function setProps(node, props) {
    if (!props) { return; }
    Object.keys(props).forEach(function (k) {
      var v = props[k];
      if (v === null || v === undefined || v === false) { return; }
      if (k === 'class') { node.className = v; }
      else if (k === 'text') { node.textContent = v; }
      else if (k === 'value' || k === 'checked' || k === 'disabled' || k === 'selected') { node[k] = v; }
      else if (k.slice(0, 2) === 'on' && typeof v === 'function') { node.addEventListener(k.slice(2), v); }
      else { node.setAttribute(k, v === true ? '' : String(v)); }
    });
  }

  function append(node, kids) {
    if (kids === undefined || kids === null) { return; }
    (Array.isArray(kids) ? kids : [kids]).forEach(function (c) {
      if (c === null || c === undefined || c === false) { return; }
      node.appendChild(typeof c === 'string' || typeof c === 'number' ? doc.createTextNode(String(c)) : c);
    });
  }

  function h(tag, props, kids) {
    var node = doc.createElement(tag);
    setProps(node, props);
    append(node, kids);
    return node;
  }

  function svg(tag, attrs, kids) {
    var node = doc.createElementNS(XMLNS_SVG, tag);
    Object.keys(attrs || {}).forEach(function (k) { node.setAttribute(k, String(attrs[k])); });
    append(node, kids);
    return node;
  }

  function clear(node) {
    while (node.firstChild) { node.removeChild(node.firstChild); }
  }

  function setText(node, s) {
    if (node.textContent !== s) { node.textContent = s; }
  }

  // ------------------------------------------------------------------ hiệu ứng

  /** Chạy số mượt tới `target`; không có GSAP hoặc bật giảm chuyển động thì đặt thẳng. */
  function tweenNumber(node, target, fmt) {
    var from = node.__lpbgVal;
    node.__lpbgVal = target;
    if (node.__lpbgTween) { node.__lpbgTween.kill(); node.__lpbgTween = null; }
    if (from === undefined || from === target || !motionOn()) {
      setText(node, fmt(target));
      return;
    }
    var proxy = { v: from };
    node.__lpbgTween = global.gsap.to(proxy, {
      v: target, duration: 0.6, ease: 'power2.out',
      onUpdate: function () { setText(node, fmt(proxy.v)); },
      onComplete: function () { setText(node, fmt(target)); node.__lpbgTween = null; }
    });
  }

  /** Mở/đóng một khối bằng cách đổi chiều cao. */
  function animateBody(body, open) {
    if (body.__lpbgTween) { body.__lpbgTween.kill(); body.__lpbgTween = null; }
    if (!motionOn()) {
      body.style.display = open ? '' : 'none';
      body.style.height = '';
      body.style.opacity = '';
      return;
    }
    var gsap = global.gsap;
    if (open) {
      body.style.display = '';
      body.__lpbgTween = gsap.fromTo(body, { height: 0, opacity: 0 }, {
        height: 'auto', opacity: 1, duration: 0.32, ease: 'power2.out',
        onComplete: function () { body.style.height = ''; body.style.opacity = ''; body.__lpbgTween = null; }
      });
    } else {
      body.__lpbgTween = gsap.to(body, {
        height: 0, opacity: 0, duration: 0.24, ease: 'power2.in',
        onComplete: function () { body.style.display = 'none'; body.style.height = ''; body.style.opacity = ''; body.__lpbgTween = null; }
      });
    }
  }

  // ------------------------------------------------------------------ màu mặt cắt

  /**
   * Gam màu từng khối (cùng họ xanh của bảng màu), tầng cùng nhóm mặt bằng cùng một sắc độ.
   * Màu theo VAI TRÒ của khối trong dữ liệu dự án (hầm, đế, tháp, mái); khối vai trò "khác" lấy lần lượt trong OTHER_HUES theo thứ tự khối.
   */
  var ROLE_HUE = {};
  ROLE_HUE[Core.ROLE.BASEMENT] = { h: 229, s: 16 };
  ROLE_HUE[Core.ROLE.PODIUM] = { h: 217, s: 88 };
  ROLE_HUE[Core.ROLE.TOWER] = { h: 243, s: 78 };
  ROLE_HUE[Core.ROLE.ROOF] = { h: 211, s: 72 };
  var OTHER_HUES = [{ h: 224, s: 52 }, { h: 236, s: 62 }, { h: 205, s: 58 }, { h: 250, s: 48 }, { h: 219, s: 30 }];

  function gcd(a, b) {
    while (b) { var t = a % b; a = b; b = t; }
    return a;
  }

  /** Bước nhảy nguyên tố cùng nhau với n để hai nhóm kề nhau có sắc độ khác hẳn nhau. */
  function shadeStride(n) {
    if (n < 3) { return 1; }
    for (var k = Math.max(2, Math.round(n * 0.38)); k < n; k++) {
      if (gcd(k, n) === 1) { return k; }
    }
    return 1;
  }

  /** Gam màu của khối `khoi`: theo vai trò; vai trò "khác" thì theo số thứ tự của khối trong các khối "khác". */
  function blockHue(project, khoi) {
    var role = Core.roleOf(project, khoi);
    if (ROLE_HUE[role]) { return ROLE_HUE[role]; }
    var others = Core.blocksOf(project).filter(function (b) { return !ROLE_HUE[b.vai_tro]; }).map(function (b) { return b.ten; });
    return OTHER_HUES[Math.max(0, others.indexOf(khoi)) % OTHER_HUES.length];
  }

  function shadeColor(project, khoi, index, count) {
    var base = blockHue(project, khoi);
    var step = count <= 1 ? 0.45 : ((index * shadeStride(count)) % count) / (count - 1);
    return 'hsl(' + base.h + ',' + base.s + '%,' + Math.round(34 + step * 46) + '%)';
  }

  // ------------------------------------------------------------------ định nghĩa nhóm đơn giá

  /** "Chỉ phương án 1", "Chỉ phương án 1 và 3", "Mọi phương án" — danh sách phương án lấy từ dữ liệu dự án. */
  function optionsLabel(list, total) {
    if (list.length >= total) { return 'Mọi phương án'; }
    if (list.length === 1) { return 'Chỉ phương án ' + list[0]; }
    return 'Chỉ phương án ' + list.slice(0, -1).join(', ') + ' và ' + list[list.length - 1];
  }

  /**
   * Các nhóm ô đơn giá trên trang. Mã từng hệ cơ điện và phương án nào có phối hợp, giảm trừ đọc từ dữ liệu dự án
   * (`he_co_dien`, `phuong_an[].phoi_hop`, `giam_tru`); nhóm của một tính chất mà không phương án nào có thì không dựng (mã còn lại rơi vào nhóm "Khác").
   */
  /** Các mã số lượng gói riêng của từng phương án ứng với một mã số lượng chung. */
  function ownQtyCodes(project, shared) {
    return project.phuong_an.map(function (pa) { return pa.ma_sl_rieng && pa.ma_sl_rieng[shared]; }).filter(function (c) { return !!c; });
  }

  function priceGroups(project) {
    var all = project.phuong_an.map(function (pa) { return pa.so; });
    var combine = project.phuong_an.filter(function (pa) { return pa.phoi_hop; }).map(function (pa) { return pa.so; });
    var vertical = project.phuong_an.filter(function (pa) { return Core.optionVertical(pa); }).map(function (pa) { return pa.so; });   // trục đứng: `truc_dung`, không khai thì theo `phoi_hop`
    var deduct = project.phuong_an.filter(function (pa) { return pa.giam_tru; }).map(function (pa) { return pa.so; });
    var groups = [{ title: 'Mô hình — mọi phương án', codes: Core.BASE_PRICE_CODES.concat(Core.systemCodesInPriceOrder(project)), options: null, mepSum: true }];
    // đơn giá cơ điện riêng của một khối: các ô thay đơn giá chung, dòng cộng, số chốt đứng ngay dưới nhóm đơn giá chung
    Core.ownPricesOf(project).forEach(function (own) {
      var codes = Core.ownPriceCodesInPriceOrder(project, own.khoi);
      groups.push({
        title: own.khoi + ' — đơn giá cơ điện riêng, thay đơn giá chung ở nhóm trên', codes: codes, afterCodes: own.ma_so_chot ? [own.ma_so_chot] : [], options: null, ownBlock: own,
        note: 'Làm đổi tiền: các ô đơn giá của ' + own.khoi.toLowerCase() + ' thay đơn giá chung ở nhóm trên cho mọi dòng cơ điện của khối này; dòng Cộng tự tính từ các ô đó.'
          + (own.ma_so_chot ? ' ' + own.ma_so_chot + ' chỉ để so với dòng Cộng (lệch thì báo), không vào tiền.' : '')
      });
    });
    var rates = Core.roomRatesOf(project);
    if (rates.length) {
      groups.push({
        title: 'Phòng kỹ thuật tính thêm theo tỷ lệ — mọi phương án', codes: rates.map(function (r) { return r.ma; }), options: null,
        note: 'Làm đổi tiền: mỗi ô là tỷ lệ tính thêm cho phòng kỹ thuật của một khu vực = tỷ lệ × tổng các dòng cơ điện của chính khu vực đó trong phương án đang xem (phương án có phối hợp thì gồm cả xử lý xung đột và bản vẽ combine), hiện ở dòng Technical Room của khu vực. Nhập theo %; 0 % là không tính thêm.'
      });
    }
    groups.push({ title: 'Phòng kỹ thuật tách gói — mọi phương án', codes: ['PKT'], options: null, techRoom: true });
    var pack = Core.packagesOf(project);
    if (pack) {
      // chi phí theo gói: mỗi dòng = số lượng × giá gói, cộng vào mục của form ở MỌI phương án như nhau (mã đọc từ dữ liệu dự án, không gõ cứng)
      var packSection = project.muc.filter(function (m) { return m.loai === Core.SECTION_KIND.PACKAGE; })[0];
      var ownQty = project.phuong_an.filter(function (pa) { return pa.ma_sl_rieng; }).map(function (pa) {
        return 'phương án ' + pa.so + ' lấy số lượng ở ô ' + Object.keys(pa.ma_sl_rieng).map(function (c) { return pa.ma_sl_rieng[c]; }).join(', ');
      });
      var packLines = pack.dong.map(function (d) { return d.ma_sl + ' × ' + d.ma_gia; }).join('; ');
      groups.push({
        title: 'Chi phí theo gói — ' + optionsLabel(all, all.length).toLowerCase(),
        codes: pack.dong.reduce(function (acc, d) { return acc.concat([d.ma_sl], ownQtyCodes(project, d.ma_sl), [d.ma_gia]); }, []).filter(function (c, i, a) { return a.indexOf(c) === i; }),
        options: null, packages: pack, packageSection: packSection ? packSection.ma : '',
        note: 'Làm đổi tiền: thành tiền = số lượng × giá gói (' + packLines + '), cộng vào mục ' + (packSection ? packSection.ma + ' ' : '') + 'của báo giá ở TẤT CẢ ' + countWord(all.length) + ' phương án' + (ownQty.length ? '; ' + ownQty.join('; ') : ' như nhau') + ', không nhân tỷ lệ diện tích. Số lượng nhập 0 thì mục này bằng 0.'
      });
    }
    if (combine.length || vertical.length) {
      // đơn giá xung đột khai bằng 0: việc đó đã gồm trong giá dựng mô hình ở mọi phương án, tiêu đề không được nói là chỉ có ở phương án phối hợp
      var clashIncluded = project.don_gia.XD && project.don_gia.XD.gia_tri === 0;
      var combineLeftOut = project.don_gia.CB && project.don_gia.CB.chua_tinh;
      // bản vẽ combine và combine trục đứng có thể thuộc hai nhóm phương án khác nhau (`truc_dung` khai riêng): tiêu đề nêu từng phần
      var sameOptions = combine.join(',') === vertical.join(',');
      var titleParts = [];
      if (combine.length) { titleParts.push(optionsLabel(combine, all.length) + (clashIncluded ? (combineLeftOut ? ' — bản vẽ combine (chưa tính)' : ' — bản vẽ combine') : ' — kiểm soát xung đột, bản vẽ combine')); }
      if (vertical.length) { titleParts.push(optionsLabel(vertical, all.length) + ' — combine trục đứng'); }
      var noteParts = [];
      if (clashIncluded) { noteParts.push('Xử lý xung đột đã gồm trong đơn giá dựng mô hình ở mọi phương án. Chỉ nhập ô XD khi muốn tách thành khoản tính riêng.' + (combineLeftOut ? ' Bản vẽ combine đệ trình chưa tính trong giá: nhập đơn giá ở ô CB thì tiền mới cộng vào.' : '')); }
      if (!sameOptions) { noteParts.push('Combine trục đứng (TD, SL_TD) chỉ vào tiền ở ' + optionsLabel(vertical, all.length).toLowerCase() + '.'); }
      groups.push({
        title: sameOptions ? optionsLabel(combine, all.length) + (clashIncluded ? (combineLeftOut ? ' — combine trục đứng (bản vẽ combine chưa tính)' : ' — combine trục đứng, bản vẽ combine') : ' — kiểm soát xung đột, combine') : titleParts.join('; '),
        codes: Core.COMBINE_PRICE_CODES.slice(), options: combine.length ? combine : vertical,
        note: noteParts.join(' ')
      });
    }
    if (deduct.length) {
      groups.push({ title: optionsLabel(deduct, all.length) + ' — giảm trừ phần không dựng', codes: Core.TOWER_DEDUCT_CODES.concat(Core.PODIUM_DEDUCT_CODES), options: deduct, ratios: true });
    }
    groups.push({ title: 'Thuế', codes: ['VAT', 'VAT_MAX'], options: null, explain: true });
    groups.push({ title: 'Điều kiện và ô kiểm — không vào tiền', codes: ['SO_LAN_SUA', 'MEP_CHOT'], options: null, explain: true });
    return groups;
  }

  /**
   * Câu nói một ô đơn giá có làm đổi tiền hay không (cho ba nhóm Thuế, Điều kiện và ô kiểm, Khác). `money` = đổi tiền; `text` = nói gì về ô đó.
   * Mã không có ở đây (mã lạ của dự án) thì nhóm ghi rõ trang không dùng mã đó để tính tiền. Mã số chốt của khối (`ma_so_chot`) cùng nghĩa với MEP_CHOT.
   */
  var CODE_EXPLAIN = {
    VAT: { money: true, text: 'tổng gồm VAT và bảng thanh toán đổi theo' },
    VAT_MAX: { money: false, text: 'là trần chặn gõ nhầm thuế suất (gõ quá trần thì báo, không vào tiền)' },
    SO_LAN_SUA: { money: false, text: 'chỉ in vào điều kiện 7 của bản báo giá, không nhân với số tiền nào' },
    MEP_CHOT: { money: false, text: 'chỉ để so với tổng đơn giá các hệ cơ điện (lệch thì báo)' },
    DT_CHOT: { money: false, text: 'chỉ để so với tổng diện tích sàn trong file Excel; trang này không dùng số đó để tính' }
  };

  function explainCodes(project, codes) {
    Core.ownPricesOf(project).forEach(function (own) { if (own.ma_so_chot && !CODE_EXPLAIN[own.ma_so_chot]) { CODE_EXPLAIN[own.ma_so_chot] = CODE_EXPLAIN.MEP_CHOT; } });
    var money = codes.filter(function (c) { return CODE_EXPLAIN[c] && CODE_EXPLAIN[c].money; });
    var parts = [money.length ? 'Chỉ ' + money.join(', ') + ' làm đổi tiền (' + money.map(function (c) { return CODE_EXPLAIN[c].text; }).join('; ') + ').' : 'Không ô nào ở nhóm này làm đổi tiền.'];
    codes.filter(function (c) { return money.indexOf(c) < 0; }).forEach(function (c) {
      parts.push(CODE_EXPLAIN[c] ? c + ' ' + CODE_EXPLAIN[c].text + '.' : c + ': trang này không dùng mã đó để tính tiền.');
    });
    return parts.join(' ');
  }

  /** Số đếm bằng chữ cho tiêu đề ("ba phương án"); quá 10 thì giữ chữ số. */
  var COUNT_WORDS = ['', 'một', 'hai', 'ba', 'bốn', 'năm', 'sáu', 'bảy', 'tám', 'chín', 'mười'];
  function countWord(n) { return COUNT_WORDS[n] || String(n); }

  /**
   * Chọn MÀU cho nhãn trạng thái đơn giá theo từ khóa. Chữ hiển thị luôn là `trang_thai` nguyên văn
   * trong dữ liệu dự án; nhãn lạ không khớp từ khóa nào thì hiện màu trung tính.
   * assumed = giả định · pending = chờ chốt · inferred = suy từ nguồn khác · known = đã có căn cứ.
   */
  function statusKind(text) {
    var t = String(text || '').toLowerCase();
    if (t.indexOf('giả định') >= 0) { return 'assumed'; }
    if (t.indexOf('chờ') >= 0) { return 'pending'; }
    if (t.indexOf('suy') >= 0) { return 'inferred'; }
    if (/đã nêu|đo từ|theo hồ sơ|đã chốt/.test(t)) { return 'known'; }
    return 'other';
  }

  function round6(x) { return Math.round(x * 1e6) / 1e6; }

  /** Tỷ lệ → chữ phần trăm. MỌI nơi hiển thị thuế suất (ô nhập, thẻ số, chân bảng) đều qua hàm này từ cùng một tỷ lệ. */
  function rateText(ratio) { return Core.formatPercent(ratio, 2); }

  /**
   * Đọc chữ người dùng gõ vào ô số.
   * Mã dạng tỷ lệ (VAT, K_THUE): gõ theo %, đổi sang tỷ lệ (8 → 0,08); ngoài 0–100 là lỗi
   * (riêng VAT: ngoài 0–VAT_MAX là "LỆCH: thuế suất ngoài 0–20 %").
   * Mã khác: số ≥ 0. Trả { ok, value, message }.
   */
  function readTyped(raw, asPercent, limit) {
    var text = String(raw).trim();
    var n = text === '' ? NaN : Number(text);
    if (!isFinite(n)) { return { ok: false, message: 'Nhập một số.' }; }
    if (asPercent) {
      // limit = { max (đơn vị %), message }: thuế suất bị giới hạn bởi VAT_MAX, các tỷ lệ khác 0–100 %
      var top = limit ? limit.max : 100;
      if (n < 0 || n > top) { return { ok: false, message: limit ? limit.message : 'Nhập từ 0 đến 100 %.' }; }
      return { ok: true, value: round6(n / 100) };
    }
    if (n < 0) { return { ok: false, message: 'Không được nhập số âm.' }; }
    return { ok: true, value: n };
  }

  /** Các khoản số tiền nhập thêm ở khu thanh toán: [khóa trong kho, nhãn]. */
  var EXTRA_FIELDS = [
    ['advanceRepayment', '(6) Hoàn trả tạm ứng, số LUỸ KẾ đến kỳ này (đ)'],
    ['otherDeduct', '(7) Khấu trừ khác (tiền phạt, tiện ích, …), số LUỸ KẾ (đ)'],
    ['voPaidBefore', 'Đã thanh toán cho phần phát sinh và mục E ở các kỳ trước, luỹ kế (đ)']
  ];

  /** Chữ cột "Nguồn số ngày" của lộ trình, đúng nhãn của sheet LO_TRINH trong file Excel. */
  var ROADMAP_SOURCE_TEXT = { manual: 'nhập tay', computed: 'tính từ nhân lực', missing: 'chưa có số ngày' };
  /** Tiêu đề cột bảng các bước của lộ trình. */
  var ROADMAP_HEAD = ['STT', 'Gói việc', 'Khối lượng', 'Số ngày tính từ nhân lực', 'Số ngày nhập tay (đè số tính)', 'Số ngày đang dùng', 'Nguồn số ngày', 'Bắt đầu sau bước số', 'Ngày bắt đầu', 'Ngày kết thúc'];

  /** Kích thước mặt cắt (đơn vị viewBox của SVG). */
  var BAR_MAX = 400;
  var CX = 330;
  var PITCH = 19;
  var BAR_H = 15;
  var VB_W = 780;

  /** Tiêu đề cột bảng chi tiết, đúng thứ tự cột của form báo giá Excel. */
  var DETAIL_HEAD = ['STT', 'PHẠM VI CÔNG VIỆC', 'ĐỐI TƯỢNG MÔ HÌNH', 'ĐƠN VỊ', 'SỐ LƯỢNG', 'ĐƠN GIÁ (VNĐ)', '% Diện Tích', 'TỔNG GIÁ (VNĐ)', 'GHI CHÚ'];

  // ================================================================== mount

  /**
   * Dựng giao diện báo giá vào `rootEl`.
   * @param {Element} rootEl phần tử chứa (nội dung cũ bị thay)
   * @param {{project?:object, code?:string, prices?:object, option?:number, period?:number, progress?:number,
   *          saved?:object, onChange?:function}} opts
   * @returns {{getState, getResult, setPrices, setOption, setPeriod, setProgress, destroy, store, element}}
   */
  function mount(rootEl, opts) {
    if (!rootEl || rootEl.nodeType !== 1) { throw new Error('LPBaoGiaApp.mount cần một phần tử DOM.'); }
    var options = opts || {};
    if (rootEl.__lpbgHandle) { rootEl.__lpbgHandle.destroy(); }
    var project = options.project || (options.code && global.LP_DU_AN && global.LP_DU_AN[options.code]);
    if (!project) { throw new Error('LPBaoGiaApp.mount: thiếu "project" (hoặc "code" có trong LP_DU_AN).'); }

    var store = Store.createStore(project, { prices: options.prices, option: options.option, period: options.period, progress: options.progress });
    if (options.saved) { store.importParams(options.saved); }

    var R = {};                 // tham chiếu tới các nút của bản này
    var disposers = [];         // việc dọn dẹp khi destroy (listener ngoài rootEl, hẹn giờ)
    var destroyed = false;
    var hoverFloor = null;
    var floorByName = {};
    project.tang.forEach(function (f) { floorByName[f.ten] = f; });

    // ---------------------------------------------------------------- khung

    rootEl.classList.add('lpbg-host');
    clear(rootEl);
    var app = h('div', { class: 'lpbg-app' });
    rootEl.appendChild(app);

    buildHeader();
    buildOptionBar();
    buildKpis();
    var grid = h('div', { class: 'lpbg-grid' });
    app.appendChild(grid);
    buildPrices(grid);
    var side = h('div', { class: 'lpbg-col' });
    grid.appendChild(side);
    buildCompare(side);
    buildBuilding(side);
    buildDetail();
    if (project.ranh_gioi) { buildBoundary(); }
    buildPayment();
    if (store.hasRoadmap()) { buildRoadmap(); }
    buildFooter();

    // ---------------------------------------------------------------- đầu trang

    function buildHeader() {
      var logoSrc = options.logo || (scriptBase ? new global.URL('logo-ngang.png', scriptBase).href : 'app/logo-ngang.png');
      R.logo = h('img', { class: 'lpbg-logo', src: logoSrc, alt: 'Logo thương hiệu' });
      var proj = h('div', { class: 'lpbg-proj' }, [
        h('h2', { class: 'lpbg-title', text: project.ten }),
        h('p', { class: 'lpbg-place', text: project.dia_diem || '' }),
        h('p', { class: 'lpbg-meta', text: [project.lod, project.nguon_dien_tich ? 'Diện tích: ' + project.nguon_dien_tich : ''].filter(Boolean).join(' · ') })
      ]);
      R.btnSave = h('button', { type: 'button', class: 'lpbg-btn', text: 'Tải thông số (.json)', onclick: saveParams });
      R.fileInput = h('input', { type: 'file', accept: '.json,application/json', class: 'lpbg-file', 'aria-label': 'Chọn tệp thông số (.json) để nạp' });
      R.fileInput.addEventListener('change', loadParams);
      R.btnLoad = h('button', { type: 'button', class: 'lpbg-btn', text: 'Nạp thông số', onclick: function () { R.fileInput.click(); } });
      R.btnPrint = h('button', { type: 'button', class: 'lpbg-btn', text: 'In', onclick: function () { global.print(); } });
      R.toast = h('p', { class: 'lpbg-toast', role: 'status', 'aria-live': 'polite' });
      var actions = h('div', { class: 'lpbg-actions lpbg-noprint' }, [R.btnSave, R.btnLoad, R.btnPrint, R.fileInput, R.toast]);
      app.appendChild(h('header', { class: 'lpbg-top' }, [h('div', { class: 'lpbg-brand' }, R.logo), proj, actions]));
    }

    function toast(msg, bad) {
      R.toast.textContent = msg;
      R.toast.className = 'lpbg-toast' + (bad ? ' lpbg-is-bad' : ' lpbg-is-ok');
      if (R.toastTimer) { global.clearTimeout(R.toastTimer); }
      R.toastTimer = global.setTimeout(function () { R.toast.textContent = ''; }, 5000);
    }

    function saveParams() {
      var data = store.exportParams({ savedAt: new Date().toISOString() });
      var blob = new global.Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      var url = global.URL.createObjectURL(blob);
      var a = h('a', { href: url, download: 'thong-so-' + project.ma + '.json' });
      app.appendChild(a);
      a.click();
      app.removeChild(a);
      global.setTimeout(function () { global.URL.revokeObjectURL(url); }, 2000);
      toast('Đã lưu thông số thành tệp thong-so-' + project.ma + '.json', false);
    }

    function loadParams() {
      var file = R.fileInput.files && R.fileInput.files[0];
      if (!file) { return; }
      var reader = new global.FileReader();
      reader.onload = function () {
        var res;
        try { res = store.importParams(JSON.parse(String(reader.result))); }
        catch (e) { res = { ok: false, errors: ['Tệp không phải JSON hợp lệ.'] }; }
        toast(res.ok ? 'Đã nạp thông số từ ' + file.name + (res.notes && res.notes.length ? '. ' + res.notes.join(' ') : '') : res.errors.join(' '), !res.ok);
        R.fileInput.value = '';
      };
      reader.readAsText(file);
    }

    // ---------------------------------------------------------------- chọn phương án

    function buildOptionBar() {
      R.optBtns = {};
      var bar = h('nav', { class: 'lpbg-options', 'aria-label': 'Chọn phương án' });
      project.phuong_an.forEach(function (pa) {
        var btn = h('button', { type: 'button', class: 'lpbg-opt', 'aria-pressed': 'false', onclick: function () { store.setOption(pa.so); } }, [
          h('span', { class: 'lpbg-opt-no', text: 'Phương án ' + pa.so }),
          h('span', { class: 'lpbg-opt-name', text: pa.ten })
        ]);
        R.optBtns[pa.so] = btn;
        bar.appendChild(btn);
      });
      R.optDesc = h('p', { class: 'lpbg-opt-desc' });
      app.appendChild(bar);
      app.appendChild(R.optDesc);
    }

    // ---------------------------------------------------------------- thẻ số chính

    function kpiCard(key, label, big) {
      var value = h('span', { class: 'lpbg-kpi-num' });
      var unit = h('span', { class: 'lpbg-kpi-unit', text: 'đ' });
      var sub = h('span', { class: 'lpbg-kpi-sub' });
      R['kpi_' + key] = value;
      R['kpiSub_' + key] = sub;
      return h('div', { class: 'lpbg-kpi' + (big ? ' lpbg-is-big' : '') }, [
        h('span', { class: 'lpbg-kpi-label', text: label }),
        h('span', { class: 'lpbg-kpi-line' }, [value, unit]),
        sub
      ]);
    }

    function buildKpis() {
      R.kpis = h('section', { class: 'lpbg-kpis', 'aria-label': 'Số chính' }, [
        kpiCard('subtotal', 'Tổng trước thuế'),
        kpiCard('vat', 'Thuế GTGT'),
        kpiCard('total', 'Tổng sau thuế', true),
        kpiCard('perM2', 'Bình quân trước thuế')
      ]);
      R.warn = h('ul', { class: 'lpbg-warn', role: 'alert' });
      app.appendChild(R.kpis);
      app.appendChild(R.warn);
    }

    // ---------------------------------------------------------------- bảng nhập đơn giá

    function buildPrices(parent) {
      var card = h('section', { class: 'lpbg-card lpbg-prices' });
      R.btnReset = h('button', { type: 'button', class: 'lpbg-btn lpbg-btn-sm lpbg-noprint', text: 'Về mặc định', onclick: function () { store.resetPrices(); } });
      card.appendChild(h('div', { class: 'lpbg-card-head' }, [h('h3', { text: 'Đơn giá và giả định' }), R.btnReset]));
      card.appendChild(h('p', { class: 'lpbg-hint', text: 'Sửa ô nào, mọi con số bên dưới đổi theo. Nhãn cho biết số đó đã chốt hay còn là giả định.' }));

      R.priceRows = {};
      var listed = {};
      priceGroups(project).forEach(function (g) {
        var codes = g.codes.filter(function (c) { return project.don_gia[c]; });
        codes.forEach(function (c) { listed[c] = true; });
        (g.afterCodes || []).forEach(function (c) { listed[c] = true; });
        if (codes.length) { card.appendChild(buildPriceGroup(g, codes)); }
      });
      var others = Object.keys(project.don_gia).filter(function (c) { return !listed[c]; });
      if (others.length) { card.appendChild(buildPriceGroup({ title: 'Khác', codes: others, options: null, explain: true }, others)); }
      parent.appendChild(card);
    }

    function buildPriceGroup(g, codes) {
      var box = h('div', { class: 'lpbg-pgroup' });
      var head = h('div', { class: 'lpbg-pgroup-title' }, [h('span', { text: g.title })]);
      box.appendChild(head);
      var note = g.note || (g.explain ? explainCodes(project, codes.concat(g.afterCodes || [])) : '');
      if (note) { box.appendChild(h('p', { class: 'lpbg-pgroup-note', text: note })); }
      box.__options = g.options;
      (R.pgroups = R.pgroups || []).push(box);
      function addRow(code) {
        var meta = project.don_gia[code];
        // mã dạng tỷ lệ (VAT, K_THUE): hiển thị và nhập theo %, kho và lõi chỉ giữ tỷ lệ
        var asPercent = Core.isRatioCode(project, code);
        var input = h('input', { type: 'number', min: '0', max: asPercent ? '100' : null, step: 'any', class: 'lpbg-input', inputmode: 'decimal', 'aria-label': meta.ten + (asPercent ? ' (%)' : '') });
        var msg = h('span', { class: 'lpbg-field-msg', role: 'alert' });
        input.addEventListener('input', function () {
          var r = readTyped(input.value, asPercent, code === 'VAT' ? vatLimit() : null);
          if (!r.ok) { markInvalid(input, msg, r.message); renderWarn(); return; }
          try {
            store.setPrice(code, r.value);
            markInvalid(input, msg, '');
          } catch (e) {
            markInvalid(input, msg, e.message);
          }
          renderWarn();
        });
        input.addEventListener('change', function () {
          // rời ô khi còn sai: trả về giá trị hợp lệ gần nhất, xóa thông báo
          if (input.getAttribute('aria-invalid') === 'true') {
            input.value = String(displayPrice(code, store.getRawState().prices[code]));
            markInvalid(input, msg, '');
            renderWarn();
          }
        });
        var badge = h('span', { class: 'lpbg-badge', 'data-kind': statusKind(meta.trang_thai), text: meta.trang_thai || '—' });
        var hint = h('span', { class: 'lpbg-phint' });
        var row = h('label', { class: 'lpbg-prow' }, [
          h('span', { class: 'lpbg-pname' }, [h('span', { class: 'lpbg-pcode', text: code }), meta.ten]),
          h('span', { class: 'lpbg-pinput' }, [input, h('span', { class: 'lpbg-punit', text: asPercent ? '%' : meta.dvt })]),
          h('span', { class: 'lpbg-pmeta' }, [badge, hint]),
          msg
        ]);
        R.priceRows[code] = { row: row, input: input, hint: hint, asPercent: asPercent };
        box.appendChild(row);
      }
      codes.forEach(addRow);
      if (g.ownBlock) {
        var ownSum = h('span', { class: 'lpbg-sumval' });
        var ownNote = h('span', { class: 'lpbg-pmeta', text: 'tính từ các ô trên' });
        (R.ownSums = R.ownSums || {})[g.ownBlock.khoi] = { sum: ownSum, note: ownNote };
        box.appendChild(h('div', { class: 'lpbg-prow lpbg-derived' }, [
          h('span', { class: 'lpbg-pname', text: 'Cộng ' + codes.length + ' hệ cơ điện ' + g.ownBlock.khoi.toLowerCase() + ' (' + codes.join(' + ') + ')' }),
          h('span', { class: 'lpbg-pinput' }, [ownSum, h('span', { class: 'lpbg-punit', text: 'đ/m² sàn' })]),
          ownNote
        ]));
      }
      (g.afterCodes || []).filter(function (c) { return project.don_gia[c]; }).forEach(addRow);
      if (g.mepSum) {
        R.mepSum = h('span', { class: 'lpbg-sumval' });
        R.mepNote = h('span', { class: 'lpbg-pmeta', text: 'tính từ ô trên' });
        box.appendChild(h('div', { class: 'lpbg-prow lpbg-derived' }, [
          h('span', { class: 'lpbg-pname', text: 'Cộng ' + Core.systemCodes(project).length + ' hệ cơ điện (' + Core.systemCodesInPriceOrder(project).join(' + ') + ')' }),
          h('span', { class: 'lpbg-pinput' }, [R.mepSum, h('span', { class: 'lpbg-punit', text: 'đ/m² sàn' })]),
          R.mepNote
        ]));
      }
      if (g.packages) {
        R.packSum = h('span', { class: 'lpbg-sumval' });
        R.packNote = h('span', { class: 'lpbg-pmeta' });
        box.appendChild(h('div', { class: 'lpbg-prow lpbg-derived' }, [
          h('span', { class: 'lpbg-pname', text: 'Thành tiền chi phí theo gói' + (g.packageSection ? ' (mục ' + g.packageSection + ')' : '') + ', phương án đang xem' }),
          h('span', { class: 'lpbg-pinput' }, [R.packSum, h('span', { class: 'lpbg-punit', text: 'đ' })]),
          R.packNote
        ]));
      }
      if (g.techRoom) {
        R.techNote = h('span', { class: 'lpbg-pmeta' });
        R.techCount = h('span', { class: 'lpbg-sumval' });
        box.appendChild(h('div', { class: 'lpbg-prow lpbg-derived' }, [
          h('span', { class: 'lpbg-pname', text: 'Số dòng Technical Room modeling (mỗi khu vực cơ điện một dòng)' }),
          h('span', { class: 'lpbg-pinput' }, [R.techCount]),
          R.techNote
        ]));
      }
      if (g.ratios) {
        // hai dòng tỷ lệ chỉ có cho khối có vai trò đế, tháp trong dữ liệu dự án; tên khối đọc từ dữ liệu
        var podiumName = Core.blockByRole(project, Core.ROLE.PODIUM);
        var towerName = Core.blockByRole(project, Core.ROLE.TOWER);
        if (podiumName !== null) {
          R.ratioPodium = h('span', { class: 'lpbg-sumval' });
          box.appendChild(h('div', { class: 'lpbg-prow lpbg-derived' }, [
            h('span', { class: 'lpbg-pname', text: 'Tỷ lệ diện tích tính giá ' + podiumName.toLowerCase() + ' (tính)' }),
            h('span', { class: 'lpbg-pinput' }, [R.ratioPodium]),
            h('span', { class: 'lpbg-pmeta', text: '1 − DT thương mại dịch vụ × tỷ lệ giảm ÷ DT sàn đế' })
          ]));
        }
        if (towerName !== null) {
          R.ratioTower = h('span', { class: 'lpbg-sumval' });
          box.appendChild(h('div', { class: 'lpbg-prow lpbg-derived' }, [
            h('span', { class: 'lpbg-pname', text: 'Tỷ lệ diện tích tính giá ' + towerName.toLowerCase() + ' (tính)' }),
            h('span', { class: 'lpbg-pinput' }, [R.ratioTower]),
            h('span', { class: 'lpbg-pmeta', text: '1 − giảm trừ trong căn ÷ (DT sàn tháp × cộng ' + Core.systemCodes(project).length + ' hệ)' })
          ]));
        }
      }
      return box;
    }

    /** Đánh dấu ô nhập sai (viền đỏ, thông báo tại chỗ) hoặc xóa dấu khi `message` rỗng. */
    function markInvalid(input, msg, message) {
      var bad = !!message;
      input.setAttribute('aria-invalid', bad ? 'true' : 'false');
      input.classList.toggle('lpbg-input-bad', bad);
      setText(msg, message || '');
    }

    /** Giới hạn gõ cho ô VAT: 0 – VAT_MAX hiện hành (đơn vị %), câu báo lấy nguyên văn từ lõi. */
    function vatLimit() {
      var max = Core.vatMaxOf(project, store.getRawState().prices);
      return { max: round6(max * 100), message: Core.TEXT.VAT_OUT_OF_RANGE_PREFIX + Core.formatPercent(max, 2) };
    }

    /** Cảnh báo cạnh các thẻ số: cảnh báo của lõi, thêm câu báo khi đang gõ sai một đơn giá bắt buộc (số trên trang giữ giá trị hợp lệ cuối). */
    function renderWarn() {
      clear(R.warn);
      var items = store.getResult().quote.warnings.slice();
      var typing = Core.modelPriceCodes(project).some(function (code) {
        return R.priceRows[code] && R.priceRows[code].input.getAttribute('aria-invalid') === 'true';
      });
      if (typing) { items.unshift(Core.TEXT.PRICE_MISSING + ' (ô đang nhập sai; tổng bên trên vẫn tính theo giá trị hợp lệ cuối).'); }
      items.forEach(function (w) { R.warn.appendChild(h('li', { text: w })); });
    }

    /** Giá trị kho → chữ trong ô nhập: mã tỷ lệ hiện theo % (0,08 → 8). */
    function displayPrice(code, v) {
      return Core.isRatioCode(project, code) ? round6(v * 100) : v;
    }

    /** Dòng chú dưới ô. Thuế VAT đọc tỷ lệ từ chính kết quả lõi, cùng giá trị với thẻ số và chân bảng. */
    function priceHint(code, meta, v, quote) {
      if (Core.isRatioCode(project, code)) { return '= ' + rateText(code === 'VAT' ? quote.vatRate : v); }
      return '= ' + Core.formatNumber(v, 2) + ' ' + meta.dvt;
    }

    function updatePrices() {
      var st = store.getRawState();
      var res = store.getResult();
      Object.keys(R.priceRows).forEach(function (code) {
        var pr = R.priceRows[code];
        var v = st.prices[code];
        var shownValue = displayPrice(code, v);
        var typingBad = pr.input.getAttribute('aria-invalid') === 'true';
        if (doc.activeElement !== pr.input && !typingBad && (pr.input.value === '' || Number(pr.input.value) !== shownValue)) { pr.input.value = String(shownValue); }
        if (code === 'VAT') { pr.input.setAttribute('max', String(vatLimit().max)); }
        pr.row.classList.toggle('lpbg-is-changed', v !== store.defaults[code]);
        setText(pr.hint, priceHint(code, project.don_gia[code], v, res.quote));
      });
      R.pgroups.forEach(function (box) {
        var rel = !box.__options || box.__options.indexOf(st.option) >= 0;
        box.classList.toggle('lpbg-is-dim', !rel);
      });
      if (R.mepSum) {
        setText(R.mepSum, Core.formatNumber(res.quote.mepRate, 0));
        var mc = res.quote.mepCheck;
        if (mc) {
          setText(R.mepNote, mc.ok ? 'Khớp số đã chốt (' + Core.formatNumber(mc.locked, 0) + ')' : 'LỆCH số đã chốt ' + Core.formatNumber(mc.locked, 0) + ': ' + Core.formatNumber(mc.diff, 0));
          R.mepNote.classList.toggle('lpbg-is-bad', !mc.ok);
        }
      }
      Object.keys(R.ownSums || {}).forEach(function (khoi) {
        var bc = res.quote.blockChecks.filter(function (c) { return c.khoi === khoi; })[0];
        var node = R.ownSums[khoi];
        if (!bc) { return; }
        setText(node.sum, Core.formatNumber(bc.sum, 0));
        if (bc.locked !== null) {
          setText(node.note, bc.ok ? 'Khớp số đã chốt (' + Core.formatNumber(bc.locked, 0) + ')' : 'LỆCH số đã chốt ' + Core.formatNumber(bc.locked, 0) + ': ' + Core.formatNumber(bc.diff, 0));
          node.note.classList.toggle('lpbg-is-bad', !bc.ok);
        }
      });
      if (R.packSum) {
        var packCode = (project.muc.filter(function (m) { return m.loai === Core.SECTION_KIND.PACKAGE; })[0] || {}).ma;
        var packTotals = res.quotes.map(function (q) { return q.sections.filter(function (sec) { return sec.code === packCode; }).reduce(function (t, sec) { return t + sec.total; }, 0); });
        var packSame = packTotals.every(function (v) { return v === packTotals[0]; });
        // phương án có số lượng riêng (ma_sl_rieng) thì các phương án khác nhau là đúng; không khai mà khác nhau mới là lệch
        var packOwn = project.phuong_an.some(function (pa) { return pa.ma_sl_rieng; });
        var packNow = res.quotes.map(function (q) { return q.option; }).indexOf(res.quote.option);
        setText(R.packSum, Core.formatVnd(packTotals[packNow] || 0));
        setText(R.packNote, packSame ? 'giống nhau ở ' + countWord(packTotals.length) + ' phương án'
          : (packOwn ? res.quotes.map(function (q, i) { return 'PA' + q.option + ' ' + Core.formatVnd(packTotals[i]); }).join(' · ') : 'LỆCH giữa các phương án: ' + packTotals.map(Core.formatVnd).join(' / ')));
        R.packNote.classList.toggle('lpbg-is-bad', !packSame && !packOwn);
      }
      if (R.techNote) {
        var rooms = 0;
        res.quote.sections.forEach(function (sec) { sec.blocks.forEach(function (b) { if (b.rows.some(function (r) { return r.code === 'PKT'; })) { rooms += 1; } }); });
        setText(R.techNote, rooms + ' dòng trong báo giá, mỗi dòng 1 gói × đơn giá này; 0 = đã gồm trong đơn giá m².'
          + (Core.roomRatesOf(project).length ? ' Khu vực có ô tỷ lệ riêng (nhóm "Phòng kỹ thuật tính thêm theo tỷ lệ") còn được cộng tỷ lệ × giá trị các dòng cơ điện của khu vực.' : ''));
        setText(R.techCount, String(rooms));
      }
      var deduct = res.quotes.filter(function (q) { return Core.optionRule(project, q.option).deduct; })[0];
      if (deduct && R.ratioPodium) { setText(R.ratioPodium, Core.formatPercent(deduct.ratios.podium, 2)); }
      if (deduct && R.ratioTower) { setText(R.ratioTower, Core.formatPercent(deduct.ratios.tower, 2)); }
    }

    // ---------------------------------------------------------------- so sánh phương án

    function buildCompare(parent) {
      var card = h('section', { class: 'lpbg-card lpbg-compare' });
      card.appendChild(h('div', { class: 'lpbg-card-head' }, h('h3', { text: 'So sánh ' + countWord(project.phuong_an.length) + ' phương án' })));
      card.appendChild(h('p', { class: 'lpbg-hint', text: 'Cùng một thang đo (tổng trước thuế). Bấm một thanh để chọn phương án.' }));
      R.cmp = {};
      var list = h('div', { class: 'lpbg-cmp-list' });
      project.phuong_an.forEach(function (pa) {
        var bar = h('span', { class: 'lpbg-cmp-bar' });
        var num = h('span', { class: 'lpbg-cmp-num' });
        var sub = h('span', { class: 'lpbg-cmp-sub' });
        var row = h('button', { type: 'button', class: 'lpbg-cmp-row', 'aria-pressed': 'false', onclick: function () { store.setOption(pa.so); } }, [
          h('span', { class: 'lpbg-cmp-label' }, [h('strong', { text: 'PA ' + pa.so }), ' ', pa.ten]),
          h('span', { class: 'lpbg-cmp-track' }, bar),
          h('span', { class: 'lpbg-cmp-value' }, [num, h('span', { class: 'lpbg-cmp-unit', text: ' đ' }), sub])
        ]);
        R.cmp[pa.so] = { row: row, bar: bar, num: num, sub: sub };
        list.appendChild(row);
      });
      card.appendChild(list);
      parent.appendChild(card);
    }

    function updateCompare() {
      var res = store.getResult();
      var max = 0;
      res.quotes.forEach(function (q) { max = Math.max(max, q.subtotal); });
      res.quotes.forEach(function (q) {
        var c = R.cmp[q.option];
        c.row.classList.toggle('lpbg-is-active', q.option === res.option);
        c.row.setAttribute('aria-pressed', String(q.option === res.option));
        var pct = max > 0 ? (q.subtotal / max) * 100 : 0;
        if (motionOn()) {
          global.gsap.to(c.bar, { width: pct + '%', duration: 0.6, ease: 'power2.out', overwrite: 'auto' });
        } else {
          c.bar.style.width = pct + '%';
        }
        tweenNumber(c.num, q.subtotal, Core.formatVnd);
        setText(c.sub, Core.formatVnd(q.perM2) + ' đ/m²');
      });
    }

    // ---------------------------------------------------------------- mặt cắt toà nhà

    function buildBuilding(parent) {
      var card = h('section', { class: 'lpbg-card lpbg-building' });
      card.appendChild(h('div', { class: 'lpbg-card-head' }, h('h3', { text: 'Mặt cắt toà nhà theo dữ liệu' })));
      card.appendChild(h('p', { class: 'lpbg-hint', text: 'Mỗi tầng một thanh, bề rộng tỷ lệ với m² sàn; tầng cùng nhóm mặt bằng điển hình cùng sắc độ. Rê chuột hoặc bấm để xem số tầng.' }));

      var floorsTop = project.tang.slice().reverse();
      var groups = {};
      Core.blocksOf(project).forEach(function (b) {
        groups[b.ten] = Core.groupFloors(project, b.ten).map(function (g) { return g.name; });
      });
      var maxArea = 0;
      project.tang.forEach(function (f) { maxArea = Math.max(maxArea, f.dt_san); });

      var y = 8;
      var rows = [];
      var groundY = null;
      floorsTop.forEach(function (f, i) {
        if (Core.roleOf(project, f.khoi) === Core.ROLE.BASEMENT && (i === 0 || Core.roleOf(project, floorsTop[i - 1].khoi) !== Core.ROLE.BASEMENT)) {
          groundY = y + 4;
          y += 18;
        }
        rows.push({ f: f, y: y });
        y += PITCH;
      });
      var height = y + 8;

      var svgEl = svg('svg', { viewBox: '0 0 ' + VB_W + ' ' + height, class: 'lpbg-svg', role: 'group', 'aria-label': 'Mặt cắt toà nhà gồm ' + project.tang.length + ' tầng' });
      R.floorNodes = {};
      if (groundY !== null) {
        svgEl.appendChild(svg('line', { x1: 112, x2: 640, y1: groundY, y2: groundY, class: 'lpbg-ground' }));
        svgEl.appendChild(svg('text', { x: 114, y: groundY + 11, class: 'lpbg-gtext' }, 'Mặt đất'));
      }
      rows.forEach(function (rw) {
        var f = rw.f;
        var list = groups[f.khoi] || [];
        var color = shadeColor(project, f.khoi, Math.max(0, list.indexOf(f.nhom)), list.length);
        var w = Math.max(6, (f.dt_san / maxArea) * BAR_MAX);
        var g = svg('g', { class: 'lpbg-floor', tabindex: '0', role: 'button', 'aria-label': f.ten + ', ' + Core.formatNumber(f.dt_san, 0) + ' m²' });
        var hit = svg('rect', { x: 0, y: rw.y - 1.5, width: 640, height: PITCH, class: 'lpbg-hit' });
        var label = svg('text', { x: 106, y: rw.y + BAR_H - 3, class: 'lpbg-flabel', 'text-anchor': 'end' }, f.ten);
        var rect = svg('rect', { x: CX - w / 2, y: rw.y, width: w, height: BAR_H, rx: 2, class: 'lpbg-bar', fill: color, 'stroke-width': 0.5 });
        var area = svg('text', { x: CX + BAR_MAX / 2 + 14, y: rw.y + BAR_H - 3, class: 'lpbg-farea' }, Core.formatNumber(f.dt_san, 0) + ' m²');
        g.appendChild(hit); g.appendChild(label); g.appendChild(rect); g.appendChild(area);
        g.addEventListener('pointerenter', function (e) { hoverFloor = f.ten; showTip(f.ten, e); });
        g.addEventListener('pointermove', function (e) { if (hoverFloor === f.ten) { placeTip(e); } });
        g.addEventListener('pointerleave', function () { hoverFloor = null; hideTip(); });
        g.addEventListener('focus', function () { if (g.matches && g.matches(':focus-visible')) { showTipAt(f.ten, g); } });
        g.addEventListener('blur', function () { hideTip(); });
        g.addEventListener('click', function () { store.selectFloor(store.getRawState().selectedFloor === f.ten ? null : f.ten); });
        g.addEventListener('keydown', function (e) {
          if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); store.selectFloor(store.getRawState().selectedFloor === f.ten ? null : f.ten); }
        });
        svgEl.appendChild(g);
        R.floorNodes[f.ten] = { g: g, rect: rect, label: label };
      });

      // dấu ngoặc từng khối ở lề phải
      Core.blocksOf(project).forEach(function (b) {
        var khoi = b.ten;
        var mine = rows.filter(function (rw) { return rw.f.khoi === khoi; });
        if (!mine.length) { return; }
        var y1 = mine[0].y;
        var y2 = mine[mine.length - 1].y + BAR_H;
        svgEl.appendChild(svg('path', { d: 'M648 ' + y1 + ' H654 V' + y2 + ' H648', class: 'lpbg-brace' }));
        var mid = (y1 + y2) / 2;
        svgEl.appendChild(svg('text', { x: 662, y: mid - 2, class: 'lpbg-ktext' }, khoi));
        svgEl.appendChild(svg('text', { x: 662, y: mid + 11, class: 'lpbg-ksub' }, mine.length + ' tầng'));
      });

      R.tip = h('div', { class: 'lpbg-tip', role: 'tooltip' });
      R.tip.style.display = 'none';
      R.bldWrap = h('div', { class: 'lpbg-bld-wrap' }, [svgEl, R.tip]);
      R.bldWrap.addEventListener('pointerleave', function () { hoverFloor = null; hideTip(); });
      card.appendChild(R.bldWrap);
      R.floorPanel = h('div', { class: 'lpbg-floor-panel', 'aria-live': 'polite' });
      card.appendChild(R.floorPanel);
      parent.appendChild(card);
    }

    function floorInfo(name) {
      var res = store.getResult();
      var f = floorByName[name];
      var data = res.floors.filter(function (x) { return x.name === name; })[0];
      var sameGroup = project.tang.filter(function (x) { return x.khoi === f.khoi && x.nhom === f.nhom; }).map(function (x) { return x.ten; });
      var meta = h('dl', { class: 'lpbg-fmeta' });
      function pair(k, v) { meta.appendChild(h('dt', { text: k })); meta.appendChild(h('dd', { text: v })); }
      pair('Khối', f.khoi);
      pair('Nhóm mặt bằng', f.nhom + (sameGroup.length > 1 ? ' (' + sameGroup.length + ' tầng: ' + sameGroup.join(', ') + ')' : ''));
      pair('Diện tích sàn', Core.formatNumber(f.dt_san, 0) + ' m²');
      if (f.dt_tmdv > 0) { pair('Trong đó thương mại dịch vụ', Core.formatNumber(f.dt_tmdv, 0) + ' m²'); }
      var perTower = Core.towersOf(project).map(function (t) { return Number(f[t.truong]) || 0; });
      var unitsTotal = perTower.reduce(function (a, b) { return a + b; }, 0);
      if (unitsTotal > 0) { pair('Số căn', Core.towersOf(project).map(function (t, i) { return 'Tháp ' + t.ten + ' ' + perTower[i]; }).join(' · ') + ' · tổng ' + unitsTotal); }

      var rules = Core.optionRule(project, res.option);
      var lines = [['KT', 'Kiến trúc'], ['KC', 'Kết cấu']];
      Core.systemsOf(project).forEach(function (s) { lines.push([s.ma, s.nhan + ' (' + s.ma + ')']); });
      if (rules.combine) { [['XD', 'Xử lý xung đột'], ['CB', 'Bản vẽ combine']].forEach(function (ln) { if (data.parts[ln[0]] !== 0) { lines.push(ln); } }); }
      if (data.parts.PKT > 0) { lines.push(['PKT', 'Phòng kỹ thuật (gói chia đều cho tầng cùng nhóm)']); }
      var tbl = h('table', { class: 'lpbg-ftable' });
      lines.forEach(function (ln) {
        tbl.appendChild(h('tr', null, [h('th', { text: ln[1] }), h('td', { text: Core.formatVnd(data.parts[ln[0]]) + ' đ' })]));
      });
      tbl.appendChild(h('tr', { class: 'lpbg-is-total' }, [h('th', { text: 'Cộng tầng' }), h('td', { text: Core.formatVnd(data.total) + ' đ' })]));
      return h('div', { class: 'lpbg-finfo' }, [
        h('div', { class: 'lpbg-finfo-title' }, [h('strong', { text: f.ten }), h('span', { text: 'Phương án ' + res.option })]),
        meta, tbl
      ]);
    }

    function showTip(name, evt) {
      clear(R.tip);
      R.tip.appendChild(floorInfo(name));
      R.tip.style.display = 'block';
      placeTip(evt);
      if (motionOn()) { global.gsap.fromTo(R.tip, { opacity: 0 }, { opacity: 1, duration: 0.14, overwrite: 'auto' }); }
      else { R.tip.style.opacity = '1'; }
    }

    function showTipAt(name, node) {
      var r = node.getBoundingClientRect();
      showTip(name, { clientX: r.left + r.width * 0.6, clientY: r.top });
    }

    function placeTip(evt) {
      var wr = R.bldWrap.getBoundingClientRect();
      var tw = R.tip.offsetWidth;
      var th = R.tip.offsetHeight;
      var x = evt.clientX - wr.left + 16;
      var y = evt.clientY - wr.top + 12;
      if (x + tw > wr.width - 4) { x = evt.clientX - wr.left - tw - 16; }
      if (x < 4) { x = 4; }
      if (y + th > wr.height - 4) { y = Math.max(4, wr.height - th - 4); }
      R.tip.style.left = x + 'px';
      R.tip.style.top = y + 'px';
    }

    function hideTip() {
      R.tip.style.display = 'none';
    }

    function updateFloorHighlight() {
      var sel = store.getRawState().selectedFloor;
      var selF = sel ? floorByName[sel] : null;
      Object.keys(R.floorNodes).forEach(function (name) {
        var n = R.floorNodes[name];
        var f = floorByName[name];
        var isSel = name === sel;
        var inGroup = !!selF && !isSel && f.khoi === selF.khoi && f.nhom === selF.nhom;
        var opacity = selF ? (isSel ? 1 : (inGroup ? 0.92 : 0.32)) : 1;
        var sw = isSel ? 3 : (inGroup ? 2 : 0.5);
        n.g.setAttribute('aria-pressed', String(isSel));
        n.label.classList.toggle('lpbg-is-sel', isSel || inGroup);
        if (motionOn()) {
          global.gsap.to(n.rect, { opacity: opacity, attr: { 'stroke-width': sw }, duration: 0.28, ease: 'power2.out', overwrite: 'auto' });
        } else {
          n.rect.style.opacity = String(opacity);
          n.rect.setAttribute('stroke-width', String(sw));
        }
      });
    }

    function updateFloorPanel() {
      var sel = store.getRawState().selectedFloor;
      clear(R.floorPanel);
      if (!sel) {
        R.floorPanel.appendChild(h('p', { class: 'lpbg-hint', text: 'Chưa chọn tầng. Bấm một thanh để ghim thông tin tầng ở đây.' }));
        return;
      }
      R.floorPanel.appendChild(floorInfo(sel));
      if (motionOn()) { global.gsap.fromTo(R.floorPanel, { opacity: 0.2, y: 6 }, { opacity: 1, y: 0, duration: 0.3, clearProps: 'opacity,transform' }); }
    }

    // ---------------------------------------------------------------- bảng chi tiết A–F

    function buildDetail() {
      var card = h('section', { class: 'lpbg-card lpbg-detail' });
      R.detailTitle = h('h3');
      R.btnOpenAll = h('button', { type: 'button', class: 'lpbg-btn lpbg-btn-sm lpbg-noprint', text: 'Mở hết', onclick: function () { store.setAllOpen(true); } });
      R.btnCloseAll = h('button', { type: 'button', class: 'lpbg-btn lpbg-btn-sm lpbg-noprint', text: 'Thu gọn', onclick: function () { store.setAllOpen(false); } });
      card.appendChild(h('div', { class: 'lpbg-card-head' }, [R.detailTitle, h('span', { class: 'lpbg-head-actions' }, [R.btnOpenAll, R.btnCloseAll])]));
      card.appendChild(h('p', { class: 'lpbg-hint', text: 'Cùng cột với form báo giá Excel. Bấm mục để mở khối, bấm khối để mở từng dòng.' }));
      R.detailBody = h('div', { class: 'lpbg-tbl', role: 'table', 'aria-label': 'Bảng báo giá chi tiết' });
      card.appendChild(h('div', { class: 'lpbg-tbl-scroll' }, R.detailBody));
      app.appendChild(card);
      R.detailCard = card;
    }

    function td(text, cls) { return h('span', { class: 'lpbg-td' + (cls ? ' ' + cls : ''), text: text }); }

    function renderDetail(animated) {
      var res = store.getResult();
      var q = res.quote;
      var st = store.getRawState();
      setText(R.detailTitle, 'Bảng báo giá chi tiết — Phương án ' + q.option);
      clear(R.detailBody);
      R.detailBody.appendChild(h('div', { class: 'lpbg-tr lpbg-th', role: 'row' }, DETAIL_HEAD.map(function (t, i) { return td(t, i === 4 || i === 5 || i === 6 || i === 7 ? 'lpbg-is-num' : ''); })));

      q.sections.forEach(function (sec) {
        var open = !!st.open[sec.code] && sec.inScope;
        var secEl = h('div', { class: 'lpbg-sec' + (sec.inScope ? '' : ' lpbg-is-out') });
        var head = h('button', { type: 'button', class: 'lpbg-tr lpbg-sec-head' + (open ? ' lpbg-is-open' : ''), 'aria-expanded': String(open), disabled: !sec.inScope }, [
          td(sec.code, 'lpbg-is-center'), td(sec.name), td(''), td(''), td(''), td(''), td(''),
          td(Core.formatVnd(sec.total), 'lpbg-is-num'),
          td(sec.inScope ? sec.blocks.length + ' khối' : 'Không thuộc phạm vi phương án này')
        ]);
        var body = h('div', { class: 'lpbg-sec-body' });
        if (!open) { body.style.display = 'none'; }
        head.addEventListener('click', function () {
          var now = store.toggleOpen(sec.code);
          head.setAttribute('aria-expanded', String(now));
          head.classList.toggle('lpbg-is-open', now);
          animateBody(body, now);
        });
        sec.blocks.forEach(function (b) {
          var key = sec.code + '|' + b.name;
          var bopen = !!st.open[key];
          var bEl = h('div', { class: 'lpbg-blk' });
          var bname = b.name + (b.floors.length > 1 ? ' · ' + b.floors.length + ' tầng' : '');
          var apt = b.apartments > 0 ? Core.towersOf(project).map(function (t, i) { return 'Tháp ' + t.ten + ' ' + b.apartmentsByTower[i]; }).join(' + ') + ' = ' + b.apartments + ' căn' : '';
          var bhead = h('button', { type: 'button', class: 'lpbg-tr lpbg-blk-head' + (bopen ? ' lpbg-is-open' : ''), 'aria-expanded': String(bopen) }, [
            td(''), td(bname), td(''), td(b.area === null ? '' : 'm²'), td(b.area === null ? '' : Core.formatNumber(b.area, 0), 'lpbg-is-num'), td(''), td(''),
            td(Core.formatVnd(b.total), 'lpbg-is-num'), td(apt)
          ]);
          if (b.floors.length > 1) { bhead.title = b.floors.join(', '); }
          var bbody = h('div', { class: 'lpbg-blk-body' });
          if (!bopen) { bbody.style.display = 'none'; }
          bhead.addEventListener('click', function () {
            var now = store.toggleOpen(key);
            bhead.setAttribute('aria-expanded', String(now));
            bhead.classList.toggle('lpbg-is-open', now);
            animateBody(bbody, now);
          });
          b.rows.forEach(function (r, i) {
            bbody.appendChild(h('div', { class: 'lpbg-tr lpbg-row', role: 'row' }, [
              td(String(i + 1), 'lpbg-is-center'), td(r.name), td(r.noModelLevel ? '–' : (r.code === 'TD' ? '' : q.lod), 'lpbg-is-center'), td(r.unit, 'lpbg-is-center'),
              td(Core.formatNumber(r.qty, 0), 'lpbg-is-num'), td(Core.formatVnd(r.price), 'lpbg-is-num'), td(Core.formatPercent(r.ratio, 1), 'lpbg-is-num'),
              td(Core.formatVnd(r.total), 'lpbg-is-num'), td(r.note, 'lpbg-is-note')
            ]));
          });
          bEl.appendChild(bhead);
          bEl.appendChild(bbody);
          body.appendChild(bEl);
        });
        secEl.appendChild(head);
        secEl.appendChild(body);
        R.detailBody.appendChild(secEl);
      });

      function foot(label, value, cls) {
        R.detailBody.appendChild(h('div', { class: 'lpbg-tr lpbg-foot ' + (cls || ''), role: 'row' }, [
          td(''), td(label), td(''), td(''), td(''), td(''), td(''), td(value, 'lpbg-is-num'), td('')
        ]));
      }
      foot('TỔNG (CHƯA BAO GỒM VAT)', Core.formatVnd(q.subtotal), 'lpbg-is-sub');
      foot('THUẾ GTGT ' + rateText(q.vatRate), Core.formatVnd(q.vat));
      foot('TỔNG (ĐÃ BAO GỒM VAT)', Core.formatVnd(q.total), 'lpbg-is-sub');
      foot('Bình quân trước thuế trên m² sàn được dựng (' + Core.formatNumber(q.modelArea, 0) + ' m²)', Core.formatVnd(q.perM2));

      if (animated && motionOn()) {
        global.gsap.fromTo(R.detailBody, { opacity: 0.25, y: 8 }, { opacity: 1, y: 0, duration: 0.35, ease: 'power2.out', clearProps: 'opacity,transform' });
      }
    }

    // ---------------------------------------------------------------- ranh giới công việc

    /** Khối gọn "Ranh giới công việc": ghi chú chung của báo giá và bảng đã gồm | không gồm. Dữ liệu dự án không khai (`ranh_gioi`) thì không dựng khối này. */
    function buildBoundary() {
      var rg = project.ranh_gioi;
      var card = h('section', { class: 'lpbg-card lpbg-boundary' });
      card.appendChild(h('div', { class: 'lpbg-card-head' }, h('h3', { text: 'Ranh giới công việc' })));
      card.appendChild(h('p', { class: 'lpbg-hint', text: 'Áp dụng cho mọi phương án; ghi cả những việc báo giá này không làm hoặc chưa gồm.' }));
      if (rg.ghi_chu && rg.ghi_chu.length) {
        card.appendChild(h('ul', { class: 'lpbg-bnd-notes' }, rg.ghi_chu.map(function (t) { return h('li', { text: t }); })));
      }
      if (rg.bang && rg.bang.length) {
        var table = h('div', { class: 'lpbg-bnd-tab', role: 'table', 'aria-label': 'Ranh giới công việc: phần đã gồm và không gồm' });
        table.appendChild(h('div', { class: 'lpbg-bnd-row lpbg-sth', role: 'row' }, ['Hạng mục', 'Đã gồm', 'Không gồm', 'Căn cứ'].map(function (t) { return h('span', { text: t }); })));
        rg.bang.forEach(function (row) {
          table.appendChild(h('div', { class: 'lpbg-bnd-row', role: 'row' }, [
            h('strong', { text: row.hang_muc }), h('span', { text: row.gom }), h('span', { class: 'lpbg-bnd-no', text: row.khong_gom }), h('span', { class: 'lpbg-bnd-basis', text: row.can_cu })
          ]));
        });
        card.appendChild(h('div', { class: 'lpbg-tbl-scroll' }, table));
      }
      app.appendChild(card);
      R.boundaryCard = card;
    }

    // ---------------------------------------------------------------- thanh toán theo đợt

    function labeled(label, control, cls) {
      return h('label', { class: 'lpbg-field' + (cls ? ' ' + cls : '') }, [h('span', { class: 'lpbg-flabel2', text: label }), control]);
    }

    /** Gõ sai ở khu thanh toán: báo ở R.payMsg, không gửi vào kho; rời ô thì ô trả về giá trị hợp lệ gần nhất. */
    function guardBlur(input) {
      input.addEventListener('blur', function () {
        if (input.getAttribute('aria-invalid') === 'true') { markInvalid(input, R.payMsg, ''); }
        updatePayment();
      });
    }

    /** Ô nhập phần trăm (0–100) của khu thanh toán: gõ %, đổi sang tỷ lệ; ngoài khoảng thì báo và không gửi vào kho. */
    function pctInput(onValue) {
      var input = h('input', { type: 'number', min: '0', max: '100', step: 'any', class: 'lpbg-input lpbg-input-sm', inputmode: 'decimal' });
      input.addEventListener('input', function () {
        var r = readTyped(input.value, true);
        if (!r.ok) { markInvalid(input, R.payMsg, r.message); return; }
        try {
          onValue(r.value);
          markInvalid(input, R.payMsg, '');
        } catch (e) {
          markInvalid(input, R.payMsg, e.message);
        }
      });
      guardBlur(input);
      return input;
    }

    /** Ô số (đồng hoặc khối lượng) ≥ 0: gõ sai thì báo và không gửi vào kho. */
    function numInput(apply, small) {
      var input = h('input', { type: 'number', min: '0', step: 'any', class: 'lpbg-input' + (small ? ' lpbg-input-sm' : ''), inputmode: 'decimal' });
      input.addEventListener('input', function () {
        var r = readTyped(input.value, false);
        if (!r.ok) { markInvalid(input, R.payMsg, r.message); return; }
        try {
          apply(r.value);
          markInvalid(input, R.payMsg, '');
        } catch (e) {
          markInvalid(input, R.payMsg, e.message);
        }
      });
      guardBlur(input);
      return input;
    }

    /** Ô chữ (diễn giải, đơn vị). */
    function textInput(label, apply) {
      var input = h('input', { type: 'text', class: 'lpbg-input lpbg-input-text', 'aria-label': label });
      input.addEventListener('input', function () { apply(input.value); });
      return input;
    }

    function buildPayment() {
      var st = store.getRawState();
      var card = h('section', { class: 'lpbg-card lpbg-pay' });
      card.appendChild(h('div', { class: 'lpbg-card-head' }, h('h3', { text: 'Thanh toán theo đợt' })));
      R.payHint = h('p', { class: 'lpbg-hint' });
      card.appendChild(R.payHint);
      R.payPending = h('p', { class: 'lpbg-pending', role: 'status' });
      card.appendChild(R.payPending);
      R.payMsg = h('p', { class: 'lpbg-field-msg', role: 'alert' });
      R.payError = h('p', { class: 'lpbg-load lpbg-is-bad', role: 'alert' });
      R.payError.style.display = 'none';

      // chọn kỳ + kéo % thực hiện của phần báo giá
      R.periodBtns = [];
      var seg = h('div', { class: 'lpbg-seg', role: 'group', 'aria-label': 'Kỳ thanh toán' });
      st.schedule.forEach(function (d, i) {
        var b = h('button', { type: 'button', class: 'lpbg-seg-btn', text: String(i + 1), 'aria-pressed': 'false', onclick: function () { store.setPeriod(i + 1); } });
        R.periodBtns.push(b);
        seg.appendChild(b);
      });
      R.range = h('input', { type: 'range', min: '0', max: '100', step: '1', value: '0', class: 'lpbg-range', 'aria-label': '% thực hiện của phần báo giá' });
      R.rangeOut = h('output', { class: 'lpbg-range-out' });
      R.range.addEventListener('input', function () { store.setProgress(Number(R.range.value) / 100); });
      var controls = h('div', { class: 'lpbg-pay-controls' }, [
        h('div', { class: 'lpbg-field' }, [h('span', { class: 'lpbg-flabel2', text: 'Kỳ đang lập' }), seg]),
        h('div', { class: 'lpbg-field lpbg-field-wide' }, [h('span', { class: 'lpbg-flabel2', text: '% thực hiện của PHẦN BÁO GIÁ (giá trị thực hiện ÷ giá trị báo giá)' }),
          h('span', { class: 'lpbg-range-line' }, [R.range, R.rangeOut])])
      ]);
      card.appendChild(controls);
      card.appendChild(R.payMsg);
      card.appendChild(R.payError);

      // công tác phát sinh (VO)
      card.appendChild(h('h4', { class: 'lpbg-sub', text: 'Công tác phát sinh (VO) — nhập khi được duyệt, đơn giá chưa VAT' }));
      R.vo = [];
      var vo = h('div', { class: 'lpbg-vo', role: 'table', 'aria-label': 'Công tác phát sinh (VO)' });
      vo.appendChild(h('div', { class: 'lpbg-vrow lpbg-sth', role: 'row' }, ['STT', 'Diễn giải', 'Đvt', 'Khối lượng', 'Đơn giá (đ)', 'Thành tiền (đ)', '% thực hiện', 'Giá trị thực hiện (đ)'].map(function (t, i) {
        return h('span', { class: i >= 3 ? 'lpbg-is-num' : '', text: t });
      })));
      st.variations.forEach(function (v, i) {
        var name = textInput('Diễn giải phát sinh ' + (i + 1), function (x) { store.setVariation(i, 'name', x); });
        var unit = textInput('Đơn vị phát sinh ' + (i + 1), function (x) { store.setVariation(i, 'unit', x); });
        var qty = numInput(function (x) { store.setVariation(i, 'qty', x); }, true);
        qty.setAttribute('aria-label', 'Khối lượng phát sinh ' + (i + 1));
        var price = numInput(function (x) { store.setVariation(i, 'price', x); }, true);
        price.setAttribute('aria-label', 'Đơn giá phát sinh ' + (i + 1));
        var pct = pctInput(function (f) { store.setVariation(i, 'progress', f); });
        pct.setAttribute('aria-label', '% thực hiện phát sinh ' + (i + 1));
        var amount = h('span', { class: 'lpbg-is-num' });
        var done = h('span', { class: 'lpbg-is-num' });
        vo.appendChild(h('div', { class: 'lpbg-vrow', role: 'row' }, [h('span', { class: 'lpbg-is-center', text: String(i + 1) }), name, unit, qty, price, amount, pct, done]));
        R.vo.push({ name: name, unit: unit, qty: qty, price: price, pct: pct, amount: amount, done: done });
      });
      R.voSum = h('span', { class: 'lpbg-is-num' });
      R.voSumDone = h('span', { class: 'lpbg-is-num' });
      R.voVat = h('span', { class: 'lpbg-is-num' });
      R.voVatDone = h('span', { class: 'lpbg-is-num' });
      vo.appendChild(h('div', { class: 'lpbg-vrow lpbg-ssum', role: 'row' }, [h('span'), h('span', { text: 'Cộng phát sinh (chưa VAT)' }), h('span'), h('span'), h('span'), R.voSum, h('span'), R.voSumDone]));
      vo.appendChild(h('div', { class: 'lpbg-vrow lpbg-ssum', role: 'row' }, [h('span'), h('span', { text: 'Cộng phát sinh (gồm VAT) — đưa vào dòng (1), (2), (3)' }), h('span'), h('span'), h('span'), R.voVat, h('span'), R.voVatDone]));
      card.appendChild(h('div', { class: 'lpbg-tbl-scroll' }, vo));

      // mục E của Bill: 6 dòng, nhập số DƯƠNG chưa VAT, dấu theo loại; vào (1), (2), (3) như phần phát sinh
      card.appendChild(h('h4', { class: 'lpbg-sub', text: 'Mục E — khấu trừ vật tư, BHLĐ, thưởng, phạt, hỗ trợ, phí quản lý (nhập số dương, chưa VAT)' }));
      R.eRows = {};
      var eTable = h('div', { class: 'lpbg-etab', role: 'table', 'aria-label': 'Mục E: khấu trừ, thưởng, phạt, hỗ trợ' });
      eTable.appendChild(h('div', { class: 'lpbg-erow lpbg-sth', role: 'row' }, ['STT', 'Diễn giải', 'Dấu', 'Số tiền (đ, chưa VAT)', 'Giá trị gồm VAT, có dấu (đ)'].map(function (t, i) {
        return h('span', { class: i >= 3 ? 'lpbg-is-num' : '', text: t });
      })));
      Core.SECTION_E_LINES.forEach(function (def, i) {
        var inp = numInput(function (x) { store.setSectionE(def.key, x); }, true);
        inp.setAttribute('aria-label', 'Mục E: ' + def.label + ' (số dương chưa VAT)');
        var val = h('span', { class: 'lpbg-is-num' });
        var sign = h('span', { class: 'lpbg-is-center lpbg-esign ' + (def.sign < 0 ? 'lpbg-is-minus' : 'lpbg-is-plus'), text: def.sign < 0 ? '−' : '+', title: def.sign < 0 ? 'bị trừ' : 'được cộng' });
        eTable.appendChild(h('div', { class: 'lpbg-erow', role: 'row' }, [h('span', { class: 'lpbg-is-center', text: String(i + 1) }), h('span', { text: def.label }), sign, inp, val]));
        R.eRows[def.key] = { input: inp, value: val };
      });
      R.eSum = h('span', { class: 'lpbg-is-num' });
      R.eSumVat = h('span', { class: 'lpbg-is-num' });
      eTable.appendChild(h('div', { class: 'lpbg-erow lpbg-ssum', role: 'row' }, [h('span'), h('span', { text: 'Cộng mục E (chưa VAT, có dấu)' }), h('span'), R.eSum, h('span')]));
      eTable.appendChild(h('div', { class: 'lpbg-erow lpbg-ssum', role: 'row' }, [h('span'), h('span', { text: 'Cộng mục E (gồm VAT) — đưa vào dòng (1), (2), (3)' }), h('span'), h('span'), R.eSumVat]));
      card.appendChild(h('div', { class: 'lpbg-tbl-scroll' }, eTable));

      // khoản nhập thêm
      card.appendChild(h('h4', { class: 'lpbg-sub', text: 'Hoàn trả tạm ứng, khấu trừ khác (7), giữ lại và số đã thanh toán các kỳ trước' }));
      R.retention = pctInput(function (f) { store.setExtra('retentionRate', f); });
      R.extraInputs = {};
      var fields = [labeled('Giữ lại (%), chỉ hiển thị ở dòng 4', R.retention)];
      EXTRA_FIELDS.forEach(function (f) {
        var inp = numInput(function (x) { store.setExtra(f[0], x); });
        R.extraInputs[f[0]] = inp;
        fields.push(labeled(f[1], inp));
      });
      card.appendChild(h('div', { class: 'lpbg-extras' }, fields));
      card.appendChild(h('p', { class: 'lpbg-hint', text: 'Dòng (6) và (7) nhập số LUỸ KẾ từ đầu hợp đồng đến kỳ này, không nhập riêng phần của kỳ. Dòng (7) là MỘT ô nhập ≥ 0; thưởng, phạt, hỗ trợ nhập ở mục E phía trên (vào (1), (2), (3), không vào (7)). Hoàn trả (6) không được vượt số đã tạm ứng (5); số đã trả cho phát sinh và mục E không được vượt giá trị của chúng: vượt thì Kiểm 6 báo LỆCH.' }));

      // lịch đợt
      card.appendChild(h('h4', { class: 'lpbg-sub', text: 'Lịch đợt — sửa tỷ lệ, mốc, loại và số đã thanh toán thực tế' }));
      R.sched = [];
      var table = h('div', { class: 'lpbg-sched', role: 'table', 'aria-label': 'Lịch thanh toán theo đợt' });
      table.appendChild(h('div', { class: 'lpbg-srow lpbg-sth', role: 'row' }, ['Đợt', 'Nội dung mốc thanh toán', 'Loại', '% thực hiện tối thiểu', '% giá trị hợp đồng', 'Giá trị đợt (đ)', 'Đã thanh toán thực tế (đ)', 'Trạng thái'].map(function (t, i) {
        return h('span', { class: i >= 3 && i <= 6 ? 'lpbg-is-num' : '', text: t });
      })));
      st.schedule.forEach(function (d, i) {
        var content = h('input', { type: 'text', class: 'lpbg-input lpbg-input-text', 'aria-label': 'Nội dung đợt ' + (i + 1), placeholder: '(đợt trống)' });
        content.addEventListener('input', function () { store.setScheduleField(i, 'noi_dung', content.value); });
        var kind = h('select', { class: 'lpbg-input lpbg-input-sm', 'aria-label': 'Loại đợt ' + (i + 1) }, [
          h('option', { value: Core.PAYMENT_TYPES.ADVANCE, text: Core.PAYMENT_TYPES.ADVANCE }),
          h('option', { value: Core.PAYMENT_TYPES.PAY, text: Core.PAYMENT_TYPES.PAY })
        ]);
        kind.addEventListener('change', function () { store.setScheduleField(i, 'loai', kind.value); });
        var need = pctInput(function (f) { store.setScheduleField(i, 'nguong_thuc_hien', round6(f)); });
        need.setAttribute('aria-label', '% thực hiện tối thiểu đợt ' + (i + 1));
        var ratio = pctInput(function (f) { store.setScheduleField(i, 'ty_le', round6(f)); });
        ratio.setAttribute('aria-label', '% giá trị hợp đồng đợt ' + (i + 1));
        var value = h('span', { class: 'lpbg-is-num' });
        // đã thanh toán thực tế: để trống = mặc định do lõi tính; nhập số = đè
        var paid = h('input', { type: 'number', min: '0', step: 'any', class: 'lpbg-input lpbg-input-sm', inputmode: 'decimal', 'aria-label': 'Đã thanh toán thực tế đợt ' + (i + 1) });
        paid.addEventListener('input', function () {
          if (paid.value.trim() === '') {
            markInvalid(paid, R.payMsg, '');
            store.setPaidActual(i, null);
            return;
          }
          var r = readTyped(paid.value, false);
          if (!r.ok) { markInvalid(paid, R.payMsg, r.message); return; }
          try {
            store.setPaidActual(i, r.value);
            markInvalid(paid, R.payMsg, '');
          } catch (e) {
            markInvalid(paid, R.payMsg, e.message);
          }
        });
        guardBlur(paid);
        var status = h('span', { class: 'lpbg-state' });
        var row = h('div', { class: 'lpbg-srow', role: 'row' }, [h('span', { class: 'lpbg-is-center', text: String(i + 1) }), content, kind, need, ratio, value, paid, status]);
        R.sched.push({ row: row, content: content, kind: kind, need: need, ratio: ratio, value: value, paid: paid, status: status });
        table.appendChild(row);
      });
      R.schedSumRatio = h('span', { class: 'lpbg-is-num' });
      R.schedSumValue = h('span', { class: 'lpbg-is-num' });
      R.schedSumPaid = h('span', { class: 'lpbg-is-num' });
      table.appendChild(h('div', { class: 'lpbg-srow lpbg-ssum', role: 'row' }, [h('span'), h('span', { text: 'Cộng các đợt' }), h('span'), h('span'), R.schedSumRatio, R.schedSumValue, R.schedSumPaid, h('span')]));
      card.appendChild(h('div', { class: 'lpbg-tbl-scroll' }, table));
      R.btnPaidReset = h('button', { type: 'button', class: 'lpbg-btn lpbg-btn-sm lpbg-noprint', text: 'Đã thanh toán thực tế: về mặc định', onclick: function () { store.resetPaidActual(); } });
      card.appendChild(h('div', { class: 'lpbg-paid-tools' }, [
        R.btnPaidReset,
        h('span', { class: 'lpbg-hint', text: 'Mặc định = giá trị đợt đã qua và đã đạt mốc; nhập đè khi số đã chi thật khác, để trống ô thì ô đó về mặc định.' })
      ]));
      card.appendChild(h('p', { class: 'lpbg-hint', text: project.ghi_chu_lich || '' }));

      // 10 dòng
      card.appendChild(h('h4', { class: 'lpbg-sub', text: 'Giá trị thanh toán theo kỳ' }));
      R.lines = {};
      var lines = h('div', { class: 'lpbg-lines', role: 'table', 'aria-label': 'Mười dòng giá trị thanh toán' });
      for (var no = 1; no <= 10; no++) {
        var lbl = h('span', { class: 'lpbg-lline-label' });
        var pct = h('span', { class: 'lpbg-lline-pct' });
        var val = h('span', { class: 'lpbg-lline-val' });
        var rowEl = h('div', { class: 'lpbg-lline' + (no === 10 ? ' lpbg-is-final' : ''), role: 'row' }, [h('span', { class: 'lpbg-lline-no', text: '(' + no + ')' }), lbl, pct, val, h('span', { class: 'lpbg-lline-unit', text: 'đ' })]);
        lines.appendChild(rowEl);
        R.lines[no] = { row: rowEl, label: lbl, pct: pct, val: val };
      }
      card.appendChild(lines);
      R.payLines = lines;

      // các ô Kiểm
      R.check1 = h('div', { class: 'lpbg-check', 'aria-live': 'polite' });
      R.check2 = h('div', { class: 'lpbg-check', 'aria-live': 'polite' });
      R.check4 = h('div', { class: 'lpbg-check', 'aria-live': 'polite' });
      R.check5 = h('div', { class: 'lpbg-check', 'aria-live': 'polite' });
      R.check6 = h('div', { class: 'lpbg-check', 'aria-live': 'polite' });
      R.payChecks = h('div', { class: 'lpbg-checks' }, [R.check1, R.check2, R.check4, R.check5, R.check6]);
      card.appendChild(R.payChecks);
      app.appendChild(card);
      R.payCard = card;
    }

    function setInput(input, value) {
      if (doc.activeElement !== input && input.getAttribute('aria-invalid') !== 'true' && input.value !== String(value)) { input.value = String(value); }
    }

    function updatePayment() {
      var res = store.getResult();
      var st = store.getRawState();
      var pay = res.payment;
      var vo = res.variations;
      var okPay = !!pay;
      var hint = 'Giá trị hợp đồng gốc (phần báo giá, gồm VAT, phương án ' + res.option + '): ' + Core.formatVnd(res.quote.total) + ' đ';
      if (vo && vo.valueWithVat > 0) { hint += '; phát sinh (gồm VAT): ' + Core.formatVnd(vo.valueWithVat) + ' đ'; }
      if (okPay && pay.sectionE.valueWithVat !== 0) { hint += '; mục E (gồm VAT, có dấu): ' + Core.formatVnd(pay.sectionE.valueWithVat) + ' đ'; }
      setText(R.payHint, hint + '. Đợt chưa đạt mốc thực hiện thì không được tính vào dòng (3).');
      setText(R.payPending, res.quote.pending.join(' '));
      setText(R.payError, okPay ? '' : 'Chưa lập được bảng thanh toán: ' + res.paymentError);
      R.payError.style.display = okPay ? 'none' : '';
      R.payLines.style.display = okPay ? '' : 'none';
      R.payChecks.style.display = okPay ? '' : 'none';
      R.periodBtns.forEach(function (b, i) {
        var on = i + 1 === st.period;
        b.setAttribute('aria-pressed', String(on));
        b.classList.toggle('lpbg-is-active', on);
        b.disabled = i + 1 > res.lastPeriod;
        b.title = b.disabled ? 'Đợt này chưa có tỷ lệ trong lịch, chưa có kỳ ' + (i + 1) : '';
      });
      var pctNow = Math.round(st.progress * 1000) / 10;
      if (doc.activeElement !== R.range) { R.range.value = String(Math.round(st.progress * 100)); }
      setText(R.rangeOut, Core.formatNumber(pctNow, 1) + ' %');
      setInput(R.retention, round6(st.extras.retentionRate * 100));
      Object.keys(R.extraInputs).forEach(function (k) { setInput(R.extraInputs[k], st.extras[k]); });

      // mục E: số nhập chưa VAT; giá trị có dấu, gồm VAT do lõi tính
      var eInfo = okPay ? pay.sectionE : null;
      Core.SECTION_E_LINES.forEach(function (def, i) {
        var r = R.eRows[def.key];
        setInput(r.input, st.sectionE[def.key]);
        setText(r.value, eInfo ? Core.formatVnd(eInfo.lines[i].valueWithVat) : '—');
      });
      setText(R.eSum, eInfo ? Core.formatVnd(eInfo.net) : '—');
      setText(R.eSumVat, eInfo ? Core.formatVnd(eInfo.valueWithVat) : '—');

      // phát sinh
      st.variations.forEach(function (v, i) {
        var r = R.vo[i];
        var row = vo ? vo.rows[i] : null;
        setInput(r.name, v.name);
        setInput(r.unit, v.unit);
        setInput(r.qty, v.qty);
        setInput(r.price, v.price);
        setInput(r.pct, round6(v.progress * 100));
        setText(r.amount, row ? Core.formatVnd(row.amount) : '—');
        setText(r.done, row ? Core.formatVnd(row.done) : '—');
      });
      setText(R.voSum, vo ? Core.formatVnd(vo.value) : '—');
      setText(R.voSumDone, vo ? Core.formatVnd(vo.done) : '—');
      setText(R.voVat, vo ? Core.formatVnd(vo.valueWithVat) : '—');
      setText(R.voVatDone, vo ? Core.formatVnd(vo.doneWithVat) : '—');

      // lịch đợt
      var sumRatio = 0;
      var sumValue = 0;
      var sumPaid = 0;
      st.schedule.forEach(function (row, i) {
        var s = R.sched[i];
        var d = okPay ? pay.installments[i] : null;
        setInput(s.content, row.noi_dung);
        if (doc.activeElement !== s.kind && s.kind.value !== row.loai) { s.kind.value = row.loai; }
        setInput(s.need, round6(row.nguong_thuc_hien * 100));
        setInput(s.ratio, round6(row.ty_le * 100));
        var overridden = st.paidActual[i] !== null;
        s.paid.classList.toggle('lpbg-is-changed', overridden);
        s.paid.title = overridden ? 'Đã nhập tay; xóa ô để về mặc định.' : 'Mặc định do lõi tính (đợt đã qua và đã đạt mốc).';
        if (d) {
          setText(s.value, Core.formatVnd(d.value));
          setInput(s.paid, d.paidActual);
          setText(s.status, d.status || '—');
          s.status.className = 'lpbg-state' + (d.status === 'Chưa đạt mốc' ? ' lpbg-is-bad' : ((d.status === 'Đã qua' || d.status === 'Kỳ này') ? ' lpbg-is-ok' : ''));
          sumValue += d.value;
          sumPaid += d.paidActual;
        } else {
          setText(s.value, '—');
          setText(s.status, '—');
          s.status.className = 'lpbg-state';
        }
        s.row.classList.toggle('lpbg-is-current', row.dot === st.period);
        s.row.classList.toggle('lpbg-is-empty', row.ty_le === 0);
        sumRatio += row.ty_le;
      });
      setText(R.schedSumRatio, Core.formatNumber(round6(sumRatio * 100), 2) + ' %');
      setText(R.schedSumValue, okPay ? Core.formatVnd(sumValue) : '—');
      setText(R.schedSumPaid, okPay ? Core.formatVnd(sumPaid) : '—');
      if (!okPay) { return; }

      pay.lines.forEach(function (l) {
        var n = R.lines[l.no];
        setText(n.label, l.label);
        setText(n.pct, l.ratio === null ? '' : Core.formatPercent(l.ratio, 1));
        tweenNumber(n.val, l.value, Core.formatVnd);
        if (l.no === 10) { n.row.classList.toggle('lpbg-is-neg', l.value < 0); }
      });

      var c = pay.checks;
      renderCheck(R.check1, 'Kiểm 1 — Tổng tỷ lệ các đợt trong lịch', Core.formatPercent(c.sum.value, 1), c.sum.text, c.sum.ok);
      renderCheck(R.check2, 'Kiểm 2 — Mốc thực hiện của kỳ ' + st.period, 'cần ' + Core.formatPercent(c.milestone.required, 0) + ', đang ' + Core.formatPercent(c.milestone.actual, 0), c.milestone.text, c.milestone.ok);
      renderCheck(R.check4, 'Kiểm 4 — Tổng giá trị các đợt trừ giá trị hợp đồng gốc', 'chênh ' + Core.formatVnd(c.installmentTotal.value) + ' đ', c.installmentTotal.text, c.installmentTotal.ok);
      renderCheck(R.check5, 'Kiểm 5 — Đã thanh toán (9) không vượt được thanh toán (8)', '(9) = ' + Core.formatVnd(pay.values[9]) + ' đ · (8) = ' + Core.formatVnd(pay.values[8]) + ' đ', c.overpaid.text, c.overpaid.ok);
      renderCheck(R.check6, 'Kiểm 6 — % thực hiện phát sinh 0–100 %; số tiền phát sinh và mục E không âm; hoàn trả không vượt số tạm ứng; đã trả phát sinh không vượt giá trị phát sinh', 'phát sinh gồm VAT ' + Core.formatVnd(pay.voValue) + ' đ · mục E gồm VAT ' + Core.formatVnd(pay.sectionE.valueWithVat) + ' đ', c.range.text, c.range.ok);
    }

    function renderCheck(node, title, detail, text, ok) {
      var wasOk = node.__ok;
      node.__ok = ok;
      node.className = 'lpbg-check ' + (ok ? 'lpbg-is-ok' : 'lpbg-is-bad');
      clear(node);
      node.appendChild(h('span', { class: 'lpbg-check-title', text: title }));
      node.appendChild(h('span', { class: 'lpbg-check-detail', text: detail }));
      node.appendChild(h('strong', { class: 'lpbg-check-text', text: text }));
      if (wasOk !== undefined && wasOk !== ok && motionOn()) {
        global.gsap.fromTo(node, { scale: 0.97 }, { scale: 1, duration: 0.35, ease: 'back.out(2.2)', clearProps: 'transform' });
      }
    }

    // ---------------------------------------------------------------- lộ trình
    // Mọi ngày và số ngày do computeRoadmap của lõi tính (qua kho); file này chỉ dựng ô nhập, đặt chữ và vẽ thanh thời gian.

    /** Ô nhập của lộ trình: chữ thập phân (gõ sai vẫn giữ nguyên để lõi báo đúng ô) hoặc ngày (type = 'date'). */
    function rmInput(label, field, onValue, type) {
      var input = h('input', { type: type || 'text', class: 'lpbg-input lpbg-input-sm', 'aria-label': label, 'data-field': field });
      if (!type) { input.setAttribute('inputmode', 'decimal'); input.setAttribute('autocomplete', 'off'); }
      input.addEventListener('input', function () { onValue(input.value); });
      return input;
    }

    function rmMsg() { return h('p', { class: 'lpbg-field-msg lpbg-rm-msg', role: 'alert' }); }

    function rmField(label, input, msg, cls) {
      return h('label', { class: 'lpbg-field' + (cls ? ' ' + cls : '') }, [h('span', { class: 'lpbg-flabel2', text: label }), input, msg]);
    }

    function buildRoadmap() {
      var plan = project.lo_trinh;
      var rm = (R.rm = { labor: {}, holidays: [], steps: [] });
      var card = h('section', { class: 'lpbg-card lpbg-roadmap' });
      rm.btnReset = h('button', { type: 'button', class: 'lpbg-btn lpbg-btn-sm lpbg-noprint', text: 'Về mặc định', 'aria-label': 'Về mặc định: xoá mọi ô của lộ trình', onclick: function () { store.resetRoadmap(); } });
      card.appendChild(h('div', { class: 'lpbg-card-head' }, [h('h3', { text: 'Lộ trình thực hiện' }), rm.btnReset]));
      card.appendChild(h('p', { class: 'lpbg-hint', text: 'Nhập ngày bắt đầu, năng suất và số người từng bộ môn (hoặc số ngày từng bước) thì ngày các bước nhảy theo. Các ô này để trống tới khi có số đo của nhóm thực hiện, không ô nào được điền sẵn. Ngày làm việc là thứ hai đến thứ sáu, trừ ngày nghỉ đã nhập; số thập phân dùng dấu chấm.' }));
      rm.note = h('p', { class: 'lpbg-rm-note', role: 'status' });
      card.appendChild(rm.note);

      // ngày bắt đầu, ngày công trục đứng, hệ số lặp
      rm.start = rmInput('Ngày bắt đầu lộ trình', 'startDate', function (v) { store.setRoadmapStart(v); }, 'date');
      rm.startMsg = rmMsg();
      rm.vertical = rmInput('Ngày công một gói trục đứng', 'verticalDaysPerPackage', function (v) { store.setRoadmapVerticalDays(v); });
      rm.verticalMsg = rmMsg();
      rm.repeat = rmInput('Hệ số lặp tầng điển hình', 'repeatFactor', function (v) { store.setRoadmapRepeat(v); });
      rm.repeatMsg = rmMsg();
      card.appendChild(h('div', { class: 'lpbg-rm-fields' }, [
        rmField('Ngày bắt đầu lộ trình', rm.start, rm.startMsg),
        rmField('Ngày công một gói trục đứng (cho bước tính theo gói)', rm.vertical, rm.verticalMsg),
        rmField('Hệ số lặp tầng điển hình, 0–1 (chỉ dùng cho lịch chi tiết, không đổi ngày ở bảng này)', rm.repeat, rm.repeatMsg)
      ]));

      // bảng nhân lực
      card.appendChild(h('h4', { class: 'lpbg-sub', text: 'Nhân lực từng bộ môn — nhập năng suất và số người' }));
      var onlyPackage = {};
      plan.bo_mon.forEach(function (d) {
        var used = plan.buoc.filter(function (b) { return b.bo_mon.indexOf(d.ma) >= 0; });
        onlyPackage[d.ma] = used.length > 0 && used.every(function (b) { return b.loai_kl === 'package'; });
      });
      var lab = h('div', { class: 'lpbg-rm-lab', role: 'table', 'aria-label': 'Bảng nhân lực' });
      lab.appendChild(h('div', { class: 'lpbg-rm-labrow lpbg-sth', role: 'row' }, ['Bộ môn', 'Mã', 'Năng suất (m² sàn mỗi người mỗi ngày)', 'Số người (nguyên)'].map(function (t, i) { return h('span', { class: i >= 2 ? 'lpbg-is-num' : '', text: t }); })));
      plan.bo_mon.forEach(function (d) {
        var prod = rmInput('Năng suất ' + d.ten + ' (m² sàn mỗi người mỗi ngày)', 'labor.' + d.ma + '.productivity', function (v) { store.setRoadmapLabor(d.ma, 'productivity', v); });
        var people = rmInput('Số người ' + d.ten, 'labor.' + d.ma + '.people', function (v) { store.setRoadmapLabor(d.ma, 'people', v); });
        if (onlyPackage[d.ma]) { prod.setAttribute('placeholder', 'không dùng'); prod.title = 'Bộ môn này chỉ làm bước tính theo gói: ngày tính từ số người và ngày công một gói, không cần năng suất.'; }
        var msg = rmMsg();
        var row = h('div', { class: 'lpbg-rm-labrow', role: 'row', 'data-code': d.ma }, [h('span', { text: d.ten }), h('span', { class: 'lpbg-rm-code', text: d.ma }), prod, people, msg]);
        rm.labor[d.ma] = { row: row, prod: prod, people: people, msg: msg };
        lab.appendChild(row);
      });
      card.appendChild(h('div', { class: 'lpbg-tbl-scroll' }, lab));

      // ngày nghỉ
      card.appendChild(h('h4', { class: 'lpbg-sub', text: 'Ngày nghỉ lễ, Tết (tối đa ' + plan.ngay_nghi_toi_da + ' ngày)' }));
      card.appendChild(h('p', { class: 'lpbg-hint', text: 'Ngày nghỉ rơi vào thứ bảy, chủ nhật không có tác dụng thêm; nhập trùng một ngày chỉ tính một lần.' }));
      var hol = h('div', { class: 'lpbg-rm-hol' });
      Array.apply(null, new Array(plan.ngay_nghi_toi_da)).forEach(function (unused, i) {
        var input = rmInput('Ngày nghỉ ' + (i + 1), 'holidays[' + i + ']', function (v) { store.setRoadmapHoliday(i, v); }, 'date');
        var msg = rmMsg();
        hol.appendChild(h('label', { class: 'lpbg-rm-hol-item' }, [h('span', { class: 'lpbg-rm-hol-no', text: String(i + 1) }), input, msg]));
        rm.holidays.push({ input: input, msg: msg });
      });
      card.appendChild(hol);

      // các bước
      card.appendChild(h('h4', { class: 'lpbg-sub', text: 'Các bước — số ngày, bước đứng trước, ngày bắt đầu và kết thúc' }));
      var table = h('div', { class: 'lpbg-rm-tab', role: 'table', 'aria-label': 'Các bước của lộ trình' });
      table.appendChild(h('div', { class: 'lpbg-rm-row lpbg-sth', role: 'row' }, ROADMAP_HEAD.map(function (t, i) { return h('span', { class: i === 0 ? 'lpbg-is-center' : (i >= 2 && i <= 5 ? 'lpbg-is-num' : ''), text: t }); })));
      plan.buoc.forEach(function (b, k) {
        var pay = h('span', { class: 'lpbg-rm-pay' });
        var name = h('span', { class: 'lpbg-rm-name' }, [
          h('strong', { text: b.ten }),
          h('span', { class: 'lpbg-rm-basis', text: b.can_cu + (b.bo_mon.length ? ' · Bộ môn: ' + b.bo_mon.join(' + ') : '') }),
          pay
        ]);
        var qtyNum = h('span', { class: 'lpbg-rm-qty' });
        var qty = h('span', { class: 'lpbg-is-num lpbg-rm-qtybox' }, [qtyNum, h('span', { class: 'lpbg-rm-unit', text: b.dvt || '' })]);
        var fromLabor = h('span', { class: 'lpbg-is-num lpbg-rm-cell lpbg-rm-labor' });
        var manual = rmInput('Số ngày nhập tay, bước ' + (k + 1), 'steps[' + k + '].manualDays', function (v) { store.setRoadmapManualDays(k, v); });
        var used = h('span', { class: 'lpbg-is-num lpbg-rm-cell lpbg-rm-used' });
        var source = h('span', { class: 'lpbg-rm-cell lpbg-rm-source' });
        var pred = rmInput('Bắt đầu sau bước số, bước ' + (k + 1), 'steps[' + k + '].predecessor', function (v) { store.setRoadmapPredecessor(k, v); });
        var begin = h('span', { class: 'lpbg-is-center lpbg-rm-cell lpbg-rm-begin' });
        var end = h('span', { class: 'lpbg-is-center lpbg-rm-cell lpbg-rm-end' });
        var msg = rmMsg();
        var row = h('div', { class: 'lpbg-rm-row', role: 'row', 'data-step': String(k + 1) }, [h('span', { class: 'lpbg-is-center', text: String(k + 1) }), name, qty, fromLabor, manual, used, source, pred, begin, end, msg]);
        rm.steps.push({ row: row, pay: pay, qty: qtyNum, fromLabor: fromLabor, manual: manual, used: used, source: source, pred: pred, begin: begin, end: end, msg: msg });
        table.appendChild(row);
      });
      rm.sumDays = h('strong', { class: 'lpbg-rm-sumval', 'data-rm': 'total' });
      rm.sumFinish = h('strong', { class: 'lpbg-rm-sumval', 'data-rm': 'finish' });
      rm.sumSpan = h('strong', { class: 'lpbg-rm-sumval', 'data-rm': 'span' });
      table.appendChild(h('div', { class: 'lpbg-rm-sum', role: 'row' }, [
        h('span', { class: 'lpbg-rm-sumitem' }, ['Tổng số ngày đang dùng (cộng các bước, các bước chạy song song nên không phải thời gian thực hiện): ', rm.sumDays]),
        h('span', { class: 'lpbg-rm-sumitem' }, ['Ngày hoàn thành: ', rm.sumFinish]),
        h('span', { class: 'lpbg-rm-sumitem' }, ['Số ngày lịch từ ngày bắt đầu đến ngày hoàn thành: ', rm.sumSpan])
      ]));
      card.appendChild(h('div', { class: 'lpbg-tbl-scroll' }, table));

      // thanh thời gian
      card.appendChild(h('h4', { class: 'lpbg-sub', text: 'Thanh thời gian' }));
      rm.gantt = h('div', { class: 'lpbg-rm-gantt', role: 'group', 'aria-label': 'Thanh thời gian các bước của lộ trình' });
      card.appendChild(rm.gantt);
      app.appendChild(card);
      R.rmCard = card;
    }

    /** Đặt giá trị vào ô khi người dùng không đang gõ trong ô đó. */
    function rmPut(input, value) {
      var text = String(value);
      if (doc.activeElement !== input && input.value !== text) { input.value = text; }
    }

    function updateRoadmapGantt(res) {
      var gantt = R.rm.gantt;
      clear(gantt);
      var dated = res.steps.filter(function (s) { return s.start !== null && s.end !== null; });
      if (!dated.length) { gantt.appendChild(h('p', { class: 'lpbg-hint', text: 'Chưa có bước nào đủ ngày bắt đầu và kết thúc để vẽ.' })); return; }
      var first = dated.map(function (s) { return s.start; }).sort()[0];
      var last = dated.map(function (s) { return s.end; }).sort().pop();
      var span = Core.calendarDaysBetween(first, last) + 1;
      dated.forEach(function (s) {
        var left = Core.calendarDaysBetween(first, s.start);
        var length = Core.calendarDaysBetween(s.start, s.end) + 1;
        var bar = h('span', { class: 'lpbg-rm-bar', 'data-step': String(s.no), 'data-start': s.start, 'data-end': s.end, title: Core.formatDate(s.start) + ' – ' + Core.formatDate(s.end) + ' (' + length + ' ngày lịch)' });
        bar.style.left = (left / span * 100) + '%';
        bar.style.width = (length / span * 100) + '%';
        gantt.appendChild(h('div', { class: 'lpbg-rm-grow' }, [h('span', { class: 'lpbg-rm-glabel', text: s.no + '. ' + s.name }), h('span', { class: 'lpbg-rm-track' }, bar)]));
      });
      gantt.appendChild(h('div', { class: 'lpbg-rm-gaxis' }, [h('span', { text: Core.formatDate(first) }), h('span', { text: Core.formatDate(last) })]));
    }

    function updateRoadmap() {
      var rm = R.rm;
      if (!rm) { return; }
      var res = store.getResult().roadmap;
      var st = store.getRawState().roadmap;
      var schedule = store.getRawState().schedule;
      var errs = {};
      res.errors.forEach(function (e) { (errs[e.field] = errs[e.field] || []).push(e.message); });
      /** Đánh dấu ô theo lỗi của lõi; trả câu báo (rỗng khi ô đúng). */
      function mark(input, field) {
        var bad = !!errs[field];
        input.setAttribute('aria-invalid', bad ? 'true' : 'false');
        input.classList.toggle('lpbg-input-bad', bad);
        return bad ? errs[field].join(' ') : '';
      }
      function said(parts) { return parts.filter(Boolean).join(' · '); }

      var blank = st.startDate === '';
      setText(rm.note, blank ? 'Chưa nhập ngày bắt đầu nên chưa có ngày nào; số ngày vẫn tính được từ nhân lực hoặc nhập tay.' : '');
      rmPut(rm.start, st.startDate);
      setText(rm.startMsg, mark(rm.start, 'startDate'));
      rmPut(rm.vertical, st.verticalDays);
      setText(rm.verticalMsg, mark(rm.vertical, 'verticalDaysPerPackage'));
      rmPut(rm.repeat, st.repeatFactor);
      setText(rm.repeatMsg, mark(rm.repeat, 'repeatFactor'));
      st.holidays.forEach(function (v, i) {
        rmPut(rm.holidays[i].input, v);
        setText(rm.holidays[i].msg, mark(rm.holidays[i].input, 'holidays[' + i + ']'));
      });
      Object.keys(rm.labor).forEach(function (code) {
        var c = rm.labor[code];
        rmPut(c.prod, st.labor[code].productivity);
        rmPut(c.people, st.labor[code].people);
        var a = mark(c.prod, 'labor.' + code + '.productivity');
        var b = mark(c.people, 'labor.' + code + '.people');
        setText(c.msg, said([a && 'Năng suất: ' + a, b && 'Số người: ' + b]));
      });

      res.steps.forEach(function (s, k) {
        var c = rm.steps[k];
        var round = s.paymentRound ? schedule[s.paymentRound - 1] : null;
        setText(c.pay, round ? 'Mốc thanh toán: đợt ' + s.paymentRound + (round.noi_dung ? ' — ' + round.noi_dung : '') : '');
        setText(c.qty, s.quantity === null ? '' : Core.formatNumber(s.quantity, 2));
        setText(c.fromLabor, s.daysFromLabor === null ? '' : Core.formatNumber(s.daysFromLabor, 0));
        rmPut(c.manual, st.manualDays[k]);
        setText(c.used, s.daysEffective === null ? '' : Core.formatNumber(s.daysEffective, 0));
        setText(c.source, ROADMAP_SOURCE_TEXT[s.daysSource]);
        c.source.setAttribute('data-source', s.daysSource);
        rmPut(c.pred, st.predecessors[k]);
        setText(c.begin, Core.formatDate(s.start));
        setText(c.end, Core.formatDate(s.end));
        var base = 'steps[' + k + ']';
        var m1 = mark(c.manual, base + '.manualDays');
        var m2 = mark(c.pred, base + '.predecessor');
        var m3 = (errs[base + '.quantity'] || []).concat(errs[base + '.quantityKind'] || []).join(' ');
        var m4 = (errs[base] || []).join(' ');
        c.fromLabor.classList.toggle('lpbg-is-bad', !!m3);
        var line = said([m1 && 'Số ngày nhập tay: ' + m1, m2 && 'Bắt đầu sau bước số: ' + m2, m3 && 'Số ngày tính từ nhân lực: ' + m3, m4 && 'Ngày: ' + m4]);
        setText(c.msg, line);
        c.row.classList.toggle('lpbg-is-bad', !!line);
      });
      setText(rm.sumDays, Core.formatNumber(res.totalDays, 0));
      setText(rm.sumFinish, Core.formatDate(res.finishDate));
      setText(rm.sumSpan, res.spanCalendarDays === null ? '' : Core.formatNumber(res.spanCalendarDays, 0));
      updateRoadmapGantt(res);
    }

    // ---------------------------------------------------------------- chân trang

    function buildFooter() {
      app.appendChild(h('footer', { class: 'lpbg-foot-notes' }, [
        h('p', { text: 'Mọi số trên trang do lõi bao-gia-core.js tính từ dữ liệu dự án và các ô đơn giá ở trên; không có số nào gõ cứng vào giao diện.' }),
        h('p', { text: 'Nhãn trạng thái cạnh mỗi đơn giá cho biết số đó đã có căn cứ hay còn là giả định, đang chờ chốt: nhập lại khi có số chính thức. Diện tích hành lang và lõi từng tầng chưa đo trên bản vẽ nên không dùng và không hiển thị.' }),
        h('p', { text: 'Bản nháp nội bộ, chưa gửi chủ đầu tư.' })
      ]));
    }

    // ---------------------------------------------------------------- cập nhật

    function updateOptionBar(animatedOption) {
      var res = store.getResult();
      project.phuong_an.forEach(function (pa) {
        var on = pa.so === res.option;
        var btn = R.optBtns[pa.so];
        btn.classList.toggle('lpbg-is-active', on);
        btn.setAttribute('aria-pressed', String(on));
        if (on && animatedOption && motionOn()) {
          global.gsap.fromTo(btn, { scale: 0.96 }, { scale: 1, duration: 0.4, ease: 'back.out(2.4)', clearProps: 'transform' });
        }
      });
      var info = project.phuong_an.filter(function (pa) { return pa.so === res.option; })[0];
      if (R.optDesc.textContent !== info.mo_ta) {
        setText(R.optDesc, info.mo_ta);
        if (animatedOption && motionOn()) { global.gsap.fromTo(R.optDesc, { opacity: 0, y: -4 }, { opacity: 1, y: 0, duration: 0.3, clearProps: 'opacity,transform' }); }
      }
    }

    function updateKpis() {
      var q = store.getResult().quote;
      tweenNumber(R.kpi_subtotal, q.subtotal, Core.formatVnd);
      tweenNumber(R.kpi_vat, q.vat, Core.formatVnd);
      tweenNumber(R.kpi_total, q.total, Core.formatVnd);
      tweenNumber(R.kpi_perM2, q.perM2, Core.formatVnd);
      setText(R.kpiSub_subtotal, 'Phương án ' + q.option + ' · S = ' + Core.formatNumber(q.modelArea, 0) + ' m²');
      setText(R.kpiSub_vat, 'Thuế suất ' + rateText(q.vatRate));
      // thuế suất chưa chốt (0 %): chữ của lõi hiện ngay cạnh tổng sau thuế, không chặn tính
      var pending = q.pending.length ? q.pending.join(' ') : '';
      setText(R.kpiSub_total, pending || 'Giá trị hợp đồng gốc để lập thanh toán');
      R.kpiSub_total.classList.toggle('lpbg-is-pending', !!pending);
      setText(R.kpiSub_perM2, 'đ trên mỗi m² sàn được dựng');
      renderWarn();
    }

    function emitChange(reason) {
      var detail = { reason: reason ? reason.type : 'mount', state: store.getState(), result: store.getResult() };
      rootEl.dispatchEvent(new global.CustomEvent('lpbg-change', { bubbles: true, composed: true, detail: detail }));
      if (typeof options.onChange === 'function') { options.onChange(detail); }
    }

    var QUOTE_REASONS = { mount: 1, price: 1, prices: 1, 'prices-reset': 1, option: 1, import: 1 };
    var UI_ONLY = { open: 1, 'open-all': 1, floor: 1 };

    function refresh(reason) {
      if (destroyed) { return; }
      var type = reason ? reason.type : 'mount';
      if (type === 'open') { return; }
      if (type === 'floor') { updateFloorHighlight(); updateFloorPanel(); return; }
      if (type === 'open-all') { renderDetail(false); return; }
      if (QUOTE_REASONS[type]) {
        updateOptionBar(type === 'option');
        updateKpis();
        updatePrices();
        updateCompare();
        updateFloorPanel();
        updateFloorHighlight();
        renderDetail(type === 'option');
      }
      updatePayment();
      updateRoadmap();
      if (type === 'mount') {
        // hẹn giờ để nơi nhúng kịp gắn listener sau khi tạo thẻ
        R.mountTimer = global.setTimeout(function () { if (!destroyed) { emitChange(reason); } }, 0);
      } else if (!UI_ONLY[type]) {
        emitChange(reason);
      }
    }

    var unsubscribe = store.subscribe(refresh);

    // in: mở hết các bảng trong lúc in
    function onBeforePrint() { rootEl.classList.add('lpbg-printing'); }
    function onAfterPrint() { rootEl.classList.remove('lpbg-printing'); }
    global.addEventListener('beforeprint', onBeforePrint);
    global.addEventListener('afterprint', onAfterPrint);
    disposers.push(function () {
      global.removeEventListener('beforeprint', onBeforePrint);
      global.removeEventListener('afterprint', onAfterPrint);
    });

    // vào trang: hiện lần lượt các thẻ
    refresh({ type: 'mount' });
    if (motionOn()) {
      global.gsap.from(Array.prototype.slice.call(app.children), { opacity: 0, y: 14, duration: 0.45, stagger: 0.05, ease: 'power2.out', clearProps: 'opacity,transform' });
    }

    // ---------------------------------------------------------------- tay cầm

    var handle = {
      element: rootEl,
      store: store,
      project: project,
      /** Trạng thái đầu vào hiện tại (bản sao). */
      getState: function () { return store.getState(); },
      /** Kết quả lõi hiện tại: { option, quote, quotes, floors, payment }. Chỉ đọc. */
      getResult: function () { return store.getResult(); },
      /** Đặt đơn giá theo mã, ví dụ { KT: 3000, VAT: 8 }. Trả true nếu có đổi. */
      setPrices: function (obj) { return destroyed ? false : store.setPrices(obj); },
      setOption: function (n) { return destroyed ? false : store.setOption(n); },
      setPeriod: function (n) { return destroyed ? false : store.setPeriod(n); },
      /** % thực hiện chung dạng tỷ lệ 0..1. */
      setProgress: function (f) { return destroyed ? false : store.setProgress(f); },
      destroy: function () {
        if (destroyed) { return; }
        destroyed = true;
        unsubscribe();
        disposers.forEach(function (fn) { fn(); });
        if (R.toastTimer) { global.clearTimeout(R.toastTimer); }
        if (R.mountTimer) { global.clearTimeout(R.mountTimer); }
        if (global.gsap) {
          var nodes = Array.prototype.slice.call(rootEl.querySelectorAll('*'));
          nodes.forEach(function (n) {
            if (n.__lpbgTween) { n.__lpbgTween.kill(); }
          });
          global.gsap.killTweensOf(nodes);
        }
        clear(rootEl);
        rootEl.classList.remove('lpbg-host', 'lpbg-printing');
        if (rootEl.__lpbgHandle === handle) { rootEl.__lpbgHandle = null; }
      }
    };
    rootEl.__lpbgHandle = handle;
    return handle;
  }

  // ================================================================== nạp dữ liệu dự án

  var pendingLoads = {};

  /** Lấy dữ liệu dự án: có sẵn trong LP_DU_AN thì dùng ngay, chưa có thì chèn <script> data/<mã>.js. */
  function resolveProject(code, src, done) {
    var reg = global.LP_DU_AN || {};
    if (reg[code]) { done(null, reg[code]); return; }
    var url = src || (scriptBase ? new global.URL('../data/' + code + '.js', scriptBase).href : 'data/' + code + '.js');
    if (pendingLoads[url]) { pendingLoads[url].push(done); return; }
    pendingLoads[url] = [done];
    var tag = doc.createElement('script');
    tag.src = url;
    tag.onload = function () {
      var list = pendingLoads[url]; delete pendingLoads[url];
      var found = (global.LP_DU_AN || {})[code];
      list.forEach(function (fn) { fn(found ? null : new Error('Tệp ' + url + ' đã nạp nhưng không có LP_DU_AN["' + code + '"].'), found); });
    };
    tag.onerror = function () {
      var list = pendingLoads[url]; delete pendingLoads[url];
      list.forEach(function (fn) { fn(new Error('Không nạp được dữ liệu dự án "' + code + '" từ ' + url + '.')); });
    };
    doc.head.appendChild(tag);
  }

  function firstProjectCode() {
    var keys = Object.keys(global.LP_DU_AN || {});
    return keys.length ? keys[0] : '';
  }

  // ================================================================== custom element

  function defineElement() {
    if (typeof global.customElements === 'undefined' || global.customElements.get(ELEMENT_NAME)) { return; }

    /** <lp-bao-gia du-an="da1" [nguon="đường dẫn tệp dữ liệu"]> — light DOM, phát sự kiện lpbg-change. */
    class LpBaoGia extends global.HTMLElement {
      static get observedAttributes() { return ['du-an', 'nguon']; }

      connectedCallback() {
        this._connected = true;
        this._boot();
      }

      disconnectedCallback() {
        this._connected = false;
        this._token = (this._token || 0) + 1;
        this._teardown();
      }

      attributeChangedCallback(name, oldVal, newVal) {
        if (this._connected && oldVal !== newVal) {
          this._saved = null;
          this._boot();
        }
      }

      _teardown() {
        if (this._api) {
          this._saved = this._api.store.exportParams({});
          this._api.destroy();
          this._api = null;
        }
      }

      _message(text, bad) {
        clear(this);
        this.classList.add('lpbg-host');
        this.appendChild(h('p', { class: 'lpbg-load' + (bad ? ' lpbg-is-bad' : ''), role: bad ? 'alert' : 'status', text: text }));
      }

      _boot() {
        var self = this;
        this._teardown();
        var token = (this._token = (this._token || 0) + 1);
        var code = (this.getAttribute('du-an') || '').trim() || firstProjectCode();
        if (!code) { this._message('Chưa có dữ liệu dự án: nạp data/<mã>.js hoặc đặt thuộc tính du-an.', true); return; }
        if (!/^[A-Za-z0-9_-]+$/.test(code)) { this._message('Mã dự án "' + code + '" không hợp lệ (chỉ chữ, số, gạch nối, gạch dưới).', true); return; }
        this._message('Đang nạp dữ liệu dự án ' + code + '…', false);
        resolveProject(code, this.getAttribute('nguon'), function (err, project) {
          if (token !== self._token || !self._connected) { return; }
          if (err) { self._message(err.message, true); return; }
          var problems = Core.validateProject(project);
          if (problems.length) { self._message('Dữ liệu dự án "' + code + '" không hợp lệ: ' + problems.join(' '), true); return; }
          try {
            self._api = mount(self, { project: project, saved: self._saved });
          } catch (e) {
            self._api = null;
            self._message('Không dựng được báo giá dự án "' + code + '": ' + e.message, true);
          }
        });
      }

      /** Tay cầm điều khiển (null khi chưa nạp xong dữ liệu). */
      get api() { return this._api || null; }
      getState() { return this._api ? this._api.getState() : null; }
      getResult() { return this._api ? this._api.getResult() : null; }
      setPrices(obj) { return this._api ? this._api.setPrices(obj) : false; }
      setOption(n) { return this._api ? this._api.setOption(n) : false; }
      setPeriod(n) { return this._api ? this._api.setPeriod(n) : false; }
    }
    global.customElements.define(ELEMENT_NAME, LpBaoGia);
  }

  global.LPBaoGiaApp = { version: VERSION, mount: mount, defineElement: defineElement, elementName: ELEMENT_NAME };
  defineElement();
}(typeof globalThis !== 'undefined' ? globalThis : this));
