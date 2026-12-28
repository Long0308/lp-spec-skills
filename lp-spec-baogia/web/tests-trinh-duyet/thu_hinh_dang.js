'use strict';
const __SK = (process.env.SKILL_DIR || require('node:path').resolve(__dirname, '../..')).replace(/\\/g, '/');
const __OUT = process.env.OUT_DIR || require('node:path').join(require('node:os').tmpdir(), 'lpbg-web-thu');
require('node:fs').mkdirSync(__OUT, { recursive: true });
// Thử HÌNH DẠNG dự án trên TRANG THẬT (Edge không đầu): mở index.html?du-an=<mã> cho da1, mau (3 phương án, khối tên khác) và mau2 (2 phương án,
// 5 hệ CT TG CC DI DN, 3 khối, 1 tháp) rồi đọc DOM:
//   1. số thẻ phương án, tên phương án, tiêu đề so sánh, tên và số hệ cơ điện (ô đơn giá, dòng bảng chi tiết), tên khối và số tầng, mục A.. của bảng chi tiết;
//   2. tổng từng phương án = số đo Excel thật (du_an/<mã>_kich_ban.json, kịch bản mặc định), tổng gồm VAT từng phương án khi bấm chọn;
//   3. gõ đổi giá MỘT hệ (cùng ô chốt MEP_CHOT) thì ba/hai tổng đổi đúng số Excel; chỉ đổi giá hệ thì hiện cảnh báo lệch số chốt;
//   4. mọi kịch bản tiền gõ được trên trang (phương án, kỳ, %, giá, lịch, phát sinh, mục E, đã thanh toán): mười dòng thanh toán, ô Kiểm, tổng so với Excel;
//   5. mọi kịch bản LO_TRINH gõ vào ô của thẻ Lộ trình, đọc bảng bước so với Excel;
//   6. không lỗi console, không thông báo lỗi dữ liệu.
// Chạy: node web/tests-trinh-duyet/thu_hinh_dang.js   (biến SKILL_DIR, OUT_DIR, KICH_BAN_DIR như các bộ thử khác)
const path = require('node:path');
const fs = require('node:fs');
const { launch } = require('./cdp.js');
const C = require('./lo_trinh_chung.js');

const SKILL = __SK;
const Core = C.Core;
const OUT = __OUT;
const PROJECTS = ['da1', 'mau', 'mau2'];
const UNSUPPORTED_INPUT = /^(KL_TT_\d+|VO\d+_KL_TT|DT_TANG\d+)$/; // web không có cột khối lượng thực tế; diện tích tầng không gõ được trên trang
const UNREADABLE_CELLS = /^(GHI_CHU|DA_DOI|K7)$/; // ô gom chữ của Excel mà trang không có ô riêng (chong_excel_tien.js liệt kê và so ở mức kho)

const results = [];
function check(name, actual, expected) {
  const ok = JSON.stringify(actual) === JSON.stringify(expected);
  results.push({ name, ok, actual, expected });
  console.log((ok ? 'PASS ' : 'FAIL ') + name + (ok ? '' : '\n   thực tế : ' + JSON.stringify(actual) + '\n   mong đợi: ' + JSON.stringify(expected)));
}

// ---- mã chạy TRONG trang (được chép nguyên văn sang trình duyệt)
function installHelpers() {
  const type = (el, v) => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, v);
    el.dispatchEvent(new Event('input', { bubbles: true }));
  };
  const num = (t) => { const s = t.trim(); return s === '' ? null : Number(s.replace(/\./g, '').replace(',', '.')); };
  const iso = (t) => {
    const s = t.trim();
    if (s === '') { return null; }
    const m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(s);
    return m ? m[3] + '-' + m[2] + '-' + m[1] : 'KHÔNG ĐỌC ĐƯỢC: ' + s;
  };
  const S = (window.__s = {});
  S.fresh = (code) => {
    const old = document.getElementById('thu'); if (old) { if (old.__lpbgHandle) { old.__lpbgHandle.destroy(); } old.remove(); }
    const div = document.createElement('div'); div.id = 'thu'; document.body.appendChild(div);
    window.LPBaoGiaApp.mount(div, { project: window.LP_DU_AN[code] });
    return !!div.querySelector('.lpbg-app');
  };
  S.root = () => document.getElementById('thu') || document.querySelector('lp-bao-gia');
  S.type = type;
  S.priceInput = (code) => {
    const row = Array.from(S.root().querySelectorAll('.lpbg-prow')).find((r) => { const c = r.querySelector('.lpbg-pcode'); return c && c.textContent === code; });
    return row ? row.querySelector('input') : null;
  };
  S.priceRatio = (code) => { const i = S.priceInput(code); return i && i.getAttribute('max') !== null; }; // ô theo % có thuộc tính max
  /** Gõ các ô `dat` của một kịch bản tiền vào trang theo thứ tự giá → lịch → phương án → kỳ → % → các khoản; trả danh sách ô không gõ được. */
  S.typeMoney = (dat) => {
    const R = S.root();
    const problems = [];
    const names = Object.keys(dat);
    const price = names.filter((n) => S.priceInput(n));
    price.forEach((n) => { const i = S.priceInput(n); type(i, String(S.priceRatio(n) ? Math.round(dat[n] * 1e8) / 1e6 : dat[n])); });
    const sched = Array.from(R.querySelectorAll('.lpbg-sched .lpbg-srow')).filter((r) => r.querySelectorAll('input').length >= 4);
    names.filter((n) => /^DOT\d+_TY_LE$/.test(n)).forEach((n) => { type(sched[Number(/\d+/.exec(n)[0]) - 1].querySelectorAll('input')[2], String(Math.round(dat[n] * 1e8) / 1e6)); });
    if (dat.PA !== undefined) { R.querySelectorAll('.lpbg-opt')[dat.PA - 1].click(); }
    if (dat.KY !== undefined) { const b = R.querySelectorAll('.lpbg-seg-btn')[dat.KY - 1]; if (b.disabled) { problems.push('KY = ' + dat.KY + ' bị khoá'); } else { b.click(); } }
    if (dat.PCT !== undefined) { type(R.querySelector('.lpbg-range'), String(Math.round(dat.PCT * 100))); }
    const extras = R.querySelectorAll('.lpbg-extras input'); // giữ lại (0), hoàn trả tạm ứng (1), khấu trừ khác (2), đã trả phát sinh và mục E kỳ trước (3)
    if (dat.L6 !== undefined) { type(extras[1], String(dat.L6)); }
    if (dat.L7 !== undefined) { type(extras[2], String(dat.L7)); }
    if (dat.DA_TRA_PS !== undefined) { type(extras[3], String(dat.DA_TRA_PS)); }
    names.filter((n) => /^DOT\d+_DA_TRA$/.test(n)).forEach((n) => { type(sched[Number(/\d+/.exec(n)[0]) - 1].querySelectorAll('input')[3], String(dat[n])); });
    const eRows = Array.from(R.querySelectorAll('.lpbg-etab .lpbg-erow')).slice(1);
    if (dat.E_THUONG !== undefined) { type(eRows[2].querySelector('input'), String(dat.E_THUONG)); }
    if (dat.E_PHAT !== undefined) { type(eRows[3].querySelector('input'), String(dat.E_PHAT)); }
    const vo = Array.from(R.querySelectorAll('.lpbg-vo .lpbg-vrow')).slice(1);
    names.filter((n) => /^VO\d+_/.test(n)).forEach((n) => {
      const m = /^VO(\d+)_(KL|DG|PCT)$/.exec(n);
      if (!m) { problems.push(n); return; }
      const ins = vo[Number(m[1]) - 1].querySelectorAll('input');
      type(ins[m[2] === 'KL' ? 2 : (m[2] === 'DG' ? 3 : 4)], String(m[2] === 'PCT' ? Math.round(dat[n] * 1e8) / 1e6 : dat[n]));
    });
    const known = /^(PA|KY|PCT|L6|L7|DA_TRA_PS|E_THUONG|E_PHAT|DOT\d+_TY_LE|DOT\d+_DA_TRA|VO\d+_(KL|DG|PCT))$/;
    names.forEach((n) => { if (!S.priceInput(n) && !known.test(n)) { problems.push('ô nhập chưa gõ được: ' + n); } });
    return problems;
  };
  S.readMoney = () => {
    const R = S.root();
    const warns = Array.from(R.querySelectorAll('.lpbg-warn li')).map((e) => e.textContent);
    const bad = Array.from(R.querySelectorAll('[aria-invalid="true"]')).length;
    const checkNodes = Array.from(R.querySelectorAll('.lpbg-check'));
    return {
      cmp: Array.from(R.querySelectorAll('.lpbg-cmp-num')).map((e) => num(e.textContent)),
      lines: Array.from(R.querySelectorAll('.lpbg-lline-val')).map((e) => num(e.textContent)),
      checkText: Array.from(R.querySelectorAll('.lpbg-check-text')).map((e) => e.textContent), // Kiểm 1, 2, 4, 5, 6
      checkOk: checkNodes.map((e) => e.classList.contains('lpbg-is-ok')),
      warns, invalidInputs: bad,
      kpi: Array.from(R.querySelectorAll('.lpbg-kpi-num')).map((e) => num(e.textContent)),
      total: (() => { const e = R.querySelectorAll('.lpbg-kpi-num')[2]; return e ? num(e.textContent) : null; })()
    };
  };
  S.totalAfterVat = (option) => { const R = S.root(); R.querySelectorAll('.lpbg-opt')[option - 1].click(); return num(R.querySelectorAll('.lpbg-kpi-num')[2].textContent); };
  // ---- lộ trình
  S.lo = () => S.root().querySelector('.lpbg-roadmap');
  S.field = (f) => S.lo().querySelector('[data-field="' + f + '"]');
  S.typeLo = (patch) => {
    if (patch.start !== '') { type(S.field('startDate'), patch.start); }
    Object.keys(patch.holidays).forEach((i) => type(S.field('holidays[' + i + ']'), patch.holidays[i]));
    Object.keys(patch.manual).forEach((k) => type(S.field('steps[' + k + '].manualDays'), String(patch.manual[k])));
    Object.keys(patch.labor).forEach((code) => Object.keys(patch.labor[code]).forEach((f) => type(S.field('labor.' + code + '.' + f), String(patch.labor[code][f]))));
    if (patch.vertical !== '') { type(S.field('verticalDaysPerPackage'), String(patch.vertical)); }
    if (patch.repeat !== '') { type(S.field('repeatFactor'), String(patch.repeat)); }
  };
  S.readLo = () => {
    const lo = S.lo();
    const rows = Array.from(lo.querySelectorAll('.lpbg-rm-row[data-step]')).map((row) => ({
      daysFromLabor: num(row.querySelector('.lpbg-rm-labor').textContent),
      daysEffective: num(row.querySelector('.lpbg-rm-used').textContent),
      source: row.querySelector('.lpbg-rm-source').getAttribute('data-source'),
      start: iso(row.querySelector('.lpbg-rm-begin').textContent),
      end: iso(row.querySelector('.lpbg-rm-end').textContent),
      manual: (() => { const v = row.querySelector('[data-field$=".manualDays"]').value.trim(); return v === '' ? '' : Number(v); })()
    }));
    const errors = Array.from(lo.querySelectorAll('[data-field][aria-invalid="true"]')).map((inp) => ({ field: inp.getAttribute('data-field'), message: '' }));
    return {
      rows, errors,
      total: num(lo.querySelector('[data-rm="total"]').textContent),
      finish: iso(lo.querySelector('[data-rm="finish"]').textContent),
      money: Array.from(S.root().querySelectorAll('.lpbg-cmp-num')).map((e) => num(e.textContent))
    };
  };
  return true;
}

const F = (n) => Core.formatVnd(n);
const wordOf = { 1: 'một', 2: 'hai', 3: 'ba', 4: 'bốn', 5: 'năm' };

(async () => {
  const b = await launch({ port: 9361, profile: path.join(OUT, 'profile_hd'), width: 1440, height: 1000, lang: 'vi-VN' });
  const ev = (expr) => b.eval(expr);
  try {
    await b.send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] }); // số hiện ngay, không chờ hiệu ứng
    for (const code of PROJECTS) {
      const project = require(SKILL + '/web/data/' + code + '.js');
      const spec = JSON.parse(fs.readFileSync(C.KB + '/' + code + '_kich_ban.json', 'utf8'));
      const defaults = spec.kich_ban[0].mong;
      const tag = code + ': ';
      console.log('\n==== ' + code + ' ====');

      // ---------------------------------------------------------------- 1. mở trang theo mã
      await b.goto('file:///' + SKILL + '/web/index.html?du-an=' + code, 2200);
      await ev('(' + installHelpers.toString() + ')()');
      check(tag + 'trang dựng được, không có thông báo lỗi dữ liệu', await ev('[!!document.querySelector("lp-bao-gia .lpbg-app"), !document.querySelector("lp-bao-gia > .lpbg-load.lpbg-is-bad")]'), [true, true]);
      check(tag + 'tiêu đề là tên dự án', await ev('document.querySelector("lp-bao-gia .lpbg-title").textContent'), project.ten);

      // số thẻ phương án và tên
      check(tag + 'số thẻ phương án = ' + project.phuong_an.length, await ev('document.querySelectorAll("lp-bao-gia .lpbg-opt").length'), project.phuong_an.length);
      check(tag + 'chữ trên từng thẻ phương án', await ev('Array.from(document.querySelectorAll("lp-bao-gia .lpbg-opt")).map(e => e.textContent)'), project.phuong_an.map((p) => 'Phương án ' + p.so + p.ten));
      check(tag + 'tiêu đề thẻ so sánh và số thanh', await ev('[document.querySelector("lp-bao-gia .lpbg-compare h3").textContent, document.querySelectorAll("lp-bao-gia .lpbg-cmp-row").length]'),
        ['So sánh ' + wordOf[project.phuong_an.length] + ' phương án', project.phuong_an.length]);

      // hệ cơ điện: ô đơn giá, nhãn cộng, dòng bảng chi tiết
      const sysCodes = project.he_co_dien.map((s) => s.ma);
      const priceOrder = Object.keys(project.don_gia).filter((c) => sysCodes.indexOf(c) >= 0);
      check(tag + 'nhóm "Mô hình" có ô đơn giá KT, KC và từng hệ (theo thứ tự bảng đơn giá)',
        await ev('Array.from(document.querySelector("lp-bao-gia .lpbg-pgroup").querySelectorAll(".lpbg-pcode")).map(e => e.textContent)'), ['KT', 'KC'].concat(priceOrder));
      check(tag + 'nhãn cộng các hệ', await ev('document.querySelector("lp-bao-gia .lpbg-derived .lpbg-pname").textContent'), 'Cộng ' + sysCodes.length + ' hệ cơ điện (' + priceOrder.join(' + ') + ')');
      const combine = project.phuong_an.filter((p) => p.phoi_hop).map((p) => p.so);
      const vertical = project.phuong_an.filter((p) => Core.optionVertical(p)).map((p) => p.so);   // trục đứng có thể khác phối hợp (truc_dung khai riêng)
      const deduct = project.phuong_an.filter((p) => p.giam_tru).map((p) => p.so);
      const label = (list) => (list.length >= project.phuong_an.length ? 'Mọi phương án' : 'Chỉ phương án ' + (list.length === 1 ? list[0] : list.slice(0, -1).join(', ') + ' và ' + list[list.length - 1]));   // cùng chữ với optionsLabel của app.js
      const clashIncluded0 = project.don_gia.XD.gia_tri === 0;
      const drawingLeftOut0 = !!project.don_gia.CB.chua_tinh;
      const combineTitle = combine.join(',') === vertical.join(',')
        ? label(combine) + (clashIncluded0 ? (drawingLeftOut0 ? ' — combine trục đứng (bản vẽ combine chưa tính)' : ' — combine trục đứng, bản vẽ combine') : ' — kiểm soát xung đột, combine')
        : [combine.length ? label(combine) + (clashIncluded0 ? (drawingLeftOut0 ? ' — bản vẽ combine (chưa tính)' : ' — bản vẽ combine') : ' — kiểm soát xung đột, bản vẽ combine') : '', vertical.length ? label(vertical) + ' — combine trục đứng' : ''].filter(Boolean).join('; ');
      const titles = await ev('Array.from(document.querySelectorAll("lp-bao-gia .lpbg-pgroup-title span")).map(e => e.textContent)');
      check(tag + 'nhóm đơn giá theo phương án có phối hợp (bản vẽ combine), có trục đứng và có giảm trừ',
        titles.filter((t) => /kiểm soát xung đột|bản vẽ combine|combine trục đứng|giảm trừ/.test(t)),
        (combine.length || vertical.length ? [combineTitle] : []).concat([label(deduct) + ' — giảm trừ phần không dựng']));

      // tên khối và số tầng trên mặt cắt
      const blocksWithFloors = project.khoi.filter((k) => project.tang.some((f) => f.khoi === k.ten));
      check(tag + 'mặt cắt có đủ ' + project.tang.length + ' tầng', await ev('document.querySelectorAll("lp-bao-gia .lpbg-floor").length'), project.tang.length);
      check(tag + 'tên khối ở lề mặt cắt, theo thứ tự khối của dữ liệu', await ev('Array.from(document.querySelectorAll("lp-bao-gia .lpbg-ktext")).map(e => e.textContent)'), blocksWithFloors.map((k) => k.ten));
      check(tag + 'số tầng từng khối', await ev('Array.from(document.querySelectorAll("lp-bao-gia .lpbg-ksub")).map(e => e.textContent)'), blocksWithFloors.map((k) => project.tang.filter((f) => f.khoi === k.ten).length + ' tầng'));
      check(tag + 'đường "Mặt đất" chỉ khi có khối vai trò hầm', await ev('document.querySelectorAll("lp-bao-gia .lpbg-ground").length'), blocksWithFloors.some((k) => k.vai_tro === 'ham') ? 1 : 0);
      const HUES = { ham: [229], de: [217], thap: [243], mai: [211], khac: [224, 236, 205, 250, 219] };
      const fills = await ev('(() => { const m = {}; document.querySelectorAll("lp-bao-gia .lpbg-floor").forEach(g => { m[g.getAttribute("aria-label").split(",")[0]] = g.querySelector(".lpbg-bar").getAttribute("fill"); }); return m; })()');
      const roleOf = {};
      project.khoi.forEach((k) => { roleOf[k.ten] = k.vai_tro; });
      const badFill = project.tang.filter((f) => {
        const m = /^hsl\((\d+),/.exec(fills[f.ten] || '');
        return !m || HUES[roleOf[f.khoi]].indexOf(Number(m[1])) < 0;
      }).map((f) => f.ten + ' ' + fills[f.ten]);
      check(tag + 'màu từng tầng theo vai trò khối (hsl, họ xanh, không cam vàng be)', badFill, []);

      // bảng chi tiết A..: mục theo dữ liệu, dòng từng hệ theo dữ liệu
      await ev('Array.from(document.querySelectorAll("lp-bao-gia button")).find(e => e.textContent === "Mở hết").click()');
      const secHeads = await ev('Array.from(document.querySelectorAll("lp-bao-gia .lpbg-sec-head")).map(h => { const t = h.querySelectorAll(".lpbg-td"); return [t[0].textContent, t[1].textContent]; })');
      check(tag + 'mục của bảng chi tiết: mã và tên theo dữ liệu', secHeads, project.muc.map((m) => [m.ma, (project.ten_muc && project.ten_muc[m.ma]) || m.ten]));
      const firstMep = project.muc.findIndex((m) => m.loai === 'co_dien');
      const isOut = (m, opt) => (m.loai === 'truc_dung' && !Core.optionVertical(opt)) || (m.loai === 'co_dien' && !!opt.khoi && opt.khoi.indexOf(m.khoi) < 0);   // khối ngoài phạm vi phương án; trục đứng theo truc_dung (mặc định = phoi_hop)
      for (const opt of project.phuong_an) {
        await ev('document.querySelectorAll("lp-bao-gia .lpbg-opt")[' + (opt.so - 1) + '].click()');
        const names = await ev('(() => { const sec = document.querySelectorAll("lp-bao-gia .lpbg-sec")[' + firstMep + ']; const blk = sec.querySelector(".lpbg-blk"); return Array.from(blk.querySelectorAll(".lpbg-row")).map(r => r.querySelectorAll(".lpbg-td")[1].textContent); })()');
        const want = project.he_co_dien.map((s) => s.ten + ' (' + s.nhan + ')');
        const clashIncluded = project.don_gia.XD && project.don_gia.XD.gia_tri === 0 && !project.don_gia.XD.chua_tinh;   // xung đột đã gồm trong đơn giá: dòng 0 đ hiện ở mọi phương án
        if (opt.phoi_hop) { want.push('MEPF clash detection, report and fixing (xử lý xung đột)', 'MEPF combine drawing submission (bản vẽ combine)'); } else if (clashIncluded) { want.push('MEPF clash detection, report and fixing (xử lý xung đột)'); }
        if (project.don_gia.PKT) { want.push('Technical Room modeling (phòng kỹ thuật)'); }
        check(tag + 'PA' + opt.so + ': dòng của khối cơ điện đầu tiên = từng hệ' + (opt.phoi_hop ? ' + xung đột + combine' : '') + (project.don_gia.PKT ? ' + phòng kỹ thuật' : ''), names, want);
        const outOfScope = await ev('Array.from(document.querySelectorAll("lp-bao-gia .lpbg-sec")).map(s => s.classList.contains("lpbg-is-out"))');
        check(tag + 'PA' + opt.so + ': mục ngoài phạm vi = mục trục đứng khi không có phối hợp và mục cơ điện của khối phương án không dựng', outOfScope, project.muc.map((m) => isOut(m, opt)));
        const bracket = await ev('Array.from(document.querySelectorAll("lp-bao-gia .lpbg-sec-head .lpbg-td")).filter(t => /phạm vi phương án này/.test(t.textContent)).length');
        check(tag + 'PA' + opt.so + ': số mục báo "Không thuộc phạm vi phương án này"', bracket, project.muc.filter((m) => isOut(m, opt)).length);
      }

      // ---------------------------------------------------------------- 1b. đơn giá riêng theo khối, tỷ lệ phòng kỹ thuật, câu "đổi tiền hay không", ranh giới công việc
      const groupTitles = await ev('Array.from(document.querySelectorAll("lp-bao-gia .lpbg-pgroup-title span")).map(e => e.textContent)');
      const groupCodes = await ev('Array.from(document.querySelectorAll("lp-bao-gia .lpbg-pgroup")).map(g => Array.from(g.querySelectorAll(".lpbg-pcode")).map(e => e.textContent))');
      const groupNotes = await ev('Array.from(document.querySelectorAll("lp-bao-gia .lpbg-pgroup")).map(g => { const n = g.querySelector(".lpbg-pgroup-note"); return n ? n.textContent : null; })');
      const ownBlocks = project.gia_rieng_khoi || [];
      const rates = project.ty_le_phong_kt || [];
      check(tag + 'số nhóm đơn giá riêng theo khối và nhóm tỷ lệ phòng kỹ thuật = số khối và 1 nếu có tỷ lệ',
        [groupTitles.filter((t) => / — đơn giá cơ điện riêng/.test(t)).length, groupTitles.filter((t) => /^Phòng kỹ thuật tính thêm theo tỷ lệ/.test(t)).length], [ownBlocks.length, rates.length ? 1 : 0]);
      for (const own of ownBlocks) {
        const i = groupTitles.findIndex((t) => t === own.khoi + ' — đơn giá cơ điện riêng, thay đơn giá chung ở nhóm trên');
        const ownCodes = Object.keys(project.don_gia).filter((c) => Object.keys(own.ma_he).some((sys) => own.ma_he[sys] === c));
        check(tag + 'nhóm "' + own.khoi + '": ô giá riêng từng hệ rồi số chốt riêng, đứng ngay sau nhóm "Mô hình"', [i, i >= 0 ? groupCodes[i] : null], [1, ownCodes.concat(own.ma_so_chot ? [own.ma_so_chot] : [])]);
        check(tag + 'nhóm "' + own.khoi + '": dòng cộng các hệ đọc từ dữ liệu và khớp số chốt', await ev(`(() => { const g = document.querySelectorAll('lp-bao-gia .lpbg-pgroup')[${i}]; const r = g.querySelector('.lpbg-derived'); return [r.querySelector('.lpbg-pname').textContent, r.querySelector('.lpbg-sumval').textContent, r.querySelector('.lpbg-pmeta').textContent]; })()`),
          ['Cộng ' + ownCodes.length + ' hệ cơ điện ' + own.khoi.toLowerCase() + ' (' + ownCodes.join(' + ') + ')', Core.formatNumber(ownCodes.reduce((t, c) => t + project.don_gia[c].gia_tri, 0), 0),
            own.ma_so_chot ? 'Khớp số đã chốt (' + Core.formatNumber(project.don_gia[own.ma_so_chot].gia_tri, 0) + ')' : 'tính từ các ô trên']);
        check(tag + 'nhóm "' + own.khoi + '": có câu "Làm đổi tiền" và nêu số chốt chỉ để so', [/^Làm đổi tiền/.test(groupNotes[i]), own.ma_so_chot ? groupNotes[i].indexOf(own.ma_so_chot + ' chỉ để so') >= 0 : true], [true, true]);
      }
      if (rates.length) {
        const i = groupTitles.findIndex((t) => /^Phòng kỹ thuật tính thêm theo tỷ lệ/.test(t));
        check(tag + 'nhóm tỷ lệ phòng kỹ thuật: mỗi khu vực một ô, nhập theo %, giá trị = dữ liệu', await ev(`(() => { const g = document.querySelectorAll('lp-bao-gia .lpbg-pgroup')[${i}]; return Array.from(g.querySelectorAll('.lpbg-prow')).map(r => [r.querySelector('.lpbg-pcode').textContent, r.querySelector('input').value, r.querySelector('.lpbg-punit').textContent]); })()`),
          rates.map((r) => [r.ma, String(Math.round(project.don_gia[r.ma].gia_tri * 1e8) / 1e6), '%']));
        check(tag + 'nhóm tỷ lệ phòng kỹ thuật nằm cạnh nhóm đơn giá chung (trước nhóm "Phòng kỹ thuật tách gói")', i < groupTitles.indexOf('Phòng kỹ thuật tách gói — mọi phương án'), true);
        // dòng phòng kỹ thuật trong bảng chi tiết: giá và chữ ghi chú
        await ev('Array.from(document.querySelectorAll("lp-bao-gia button")).find(e => e.textContent === "Mở hết").click()');
        const rows = await ev(`(() => { const out = []; document.querySelectorAll('lp-bao-gia .lpbg-row').forEach((r) => { const t = r.querySelectorAll('.lpbg-td'); if (/Technical Room/.test(t[1].textContent)) { out.push([t[5].textContent, t[8].textContent]); } }); return out; })()`);
        const withRate = rows.filter((r) => /^Tính thêm/.test(r[1]));
        const wantNotes = rates.filter((r) => project.don_gia[r.ma].gia_tri > 0).map((r) => 'Tính thêm ' + Core.formatPercent(project.don_gia[r.ma].gia_tri, 2) + ' giá trị các dòng cơ điện của khu vực này.');
        check(tag + 'bảng chi tiết: dòng phòng kỹ thuật của khu vực có tỷ lệ ghi "Tính thêm N % giá trị các dòng cơ điện của khu vực này."', withRate.map((r) => r[1]), wantNotes);
        check(tag + 'bảng chi tiết: giá dòng phòng kỹ thuật có tỷ lệ > 0 (PA đang chọn) khác 0 và là số đúng lõi', withRate.map((r) => r[0]), await (async () => {
          const active = (await ev('Array.from(document.querySelectorAll("lp-bao-gia .lpbg-opt")).findIndex(e => e.classList.contains("lpbg-is-active")) + 1'));   // phương án đang chọn trên trang
          const q = Core.computeQuote(project, {}, project.phuong_an[active - 1].so);
          const out = [];
          q.sections.forEach((sec) => sec.blocks.forEach((b) => b.rows.forEach((r) => { if (r.code === 'PKT' && r.rate > 0) { out.push(Core.formatVnd(r.price)); } })));
          return out;
        })());
      }
      // ba nhóm Thuế, Điều kiện và ô kiểm, Khác: mỗi nhóm một câu nói ô nào làm đổi tiền
      const noteOf = (title) => { const k = groupTitles.indexOf(title); return k < 0 ? null : groupNotes[k]; };
      const taxNote = noteOf('Thuế');
      check(tag + 'nhóm Thuế: chỉ VAT đổi tiền; VAT_MAX là trần chặn gõ nhầm, không vào tiền', [/^Chỉ VAT làm đổi tiền/.test(taxNote), /VAT_MAX là trần chặn gõ nhầm thuế suất/.test(taxNote), /không vào tiền/.test(taxNote)], [true, true, true]);
      const condNote = noteOf('Điều kiện và ô kiểm — không vào tiền');
      const chotCodes = ['MEP_CHOT'].concat(ownBlocks.map((o) => o.ma_so_chot).filter(Boolean));
      check(tag + 'nhóm Điều kiện và ô kiểm: không ô nào đổi tiền; SO_LAN_SUA chỉ in vào điều kiện 7; MEP_CHOT chỉ để so', [/^Không ô nào ở nhóm này làm đổi tiền/.test(condNote), /SO_LAN_SUA chỉ in vào điều kiện 7/.test(condNote), /MEP_CHOT chỉ để so/.test(condNote)], [true, true, true]);
      chotCodes.filter((c) => groupCodes.some((g) => g.indexOf(c) >= 0 && c !== 'MEP_CHOT')).forEach((c) => {
        const k = groupCodes.findIndex((g) => g.indexOf(c) >= 0);
        check(tag + c + ': ô số chốt riêng nằm ở nhóm của khối, không lẫn vào nhóm Điều kiện', [k >= 0, groupCodes[groupTitles.indexOf('Điều kiện và ô kiểm — không vào tiền')].indexOf(c) < 0], [true, true]);
      });
      const otherIdx = groupTitles.indexOf('Khác');
      if (otherIdx >= 0) {
        check(tag + 'nhóm Khác: không ô nào đổi tiền; DT_CHOT chỉ để so và trang không dùng', [/^Không ô nào ở nhóm này làm đổi tiền/.test(groupNotes[otherIdx]), groupCodes[otherIdx].indexOf('DT_CHOT') < 0 || /DT_CHOT chỉ để so[^.]*trang này không dùng/.test(groupNotes[otherIdx])], [true, true]);
      }
      // ranh giới công việc: hiện khi dữ liệu có, ẩn khi không
      const boundary = await ev(`(() => { const c = document.querySelector('lp-bao-gia .lpbg-boundary'); if (!c) { return null; } return { head: c.querySelector('h3').textContent, notes: Array.from(c.querySelectorAll('.lpbg-bnd-notes li')).map(e => e.textContent), rows: Array.from(c.querySelectorAll('.lpbg-bnd-row')).slice(1).map(r => Array.from(r.children).map(e => e.textContent)) }; })()`);
      if (project.ranh_gioi) {
        check(tag + 'khối "Ranh giới công việc": ghi chú chung và bảng đã gồm | không gồm đúng dữ liệu', boundary && [boundary.head, boundary.notes, boundary.rows],
          ['Ranh giới công việc', project.ranh_gioi.ghi_chu || [], (project.ranh_gioi.bang || []).map((r) => [r.hang_muc, r.gom, r.khong_gom, r.can_cu])]);
      } else {
        check(tag + 'dự án không khai ranh giới công việc: không có khối đó', boundary, null);
      }

      // chi phí theo gói (mọi phương án): nhóm ô nhập số lượng và giá gói, dòng thành tiền, mục của bảng chi tiết; dự án không khai thì không có gì của gói
      const pack = project.chi_phi_goi;
      const packIdx = groupTitles.findIndex((t) => /^Chi phí theo gói/.test(t));
      const packLabels = await ev('Array.from(document.querySelectorAll("lp-bao-gia .lpbg-pname")).map(e => e.textContent).filter(t => /chi phí theo gói/i.test(t))');
      if (!pack) {
        check(tag + 'dự án không khai chi phí theo gói: không có nhóm ô nhập, không có dòng thành tiền gói, không có mục gói', [packIdx, packLabels, project.muc.some((m) => m.loai === 'goi')], [-1, [], false]);
      } else {
        const wordN = wordOf[project.phuong_an.length];
        const packCodes = [];
        const ownQty = (opt, d) => (opt.ma_sl_rieng && opt.ma_sl_rieng[d.ma_sl]) || d.ma_sl;   // mã số lượng gói của phương án
        pack.dong.forEach((d) => { [d.ma_sl].concat(project.phuong_an.map((p) => ownQty(p, d)), [d.ma_gia]).forEach((c) => { if (packCodes.indexOf(c) < 0) { packCodes.push(c); } }); });
        const packSec = project.muc.find((m) => m.loai === 'goi');
        const packPrices = project.don_gia;
        const handOf = (opt) => pack.dong.reduce((t, d) => t + packPrices[ownQty(opt, d)].gia_tri * packPrices[d.ma_gia].gia_tri, 0);
        const hasOwnQty = project.phuong_an.some((p) => p.ma_sl_rieng);
        check(tag + 'nhóm "Chi phí theo gói": đúng một nhóm, đứng ngay sau nhóm "Phòng kỹ thuật tách gói", ô số lượng rồi giá gói theo dữ liệu, tiêu đề nói mọi phương án',
          [groupTitles.filter((t) => /^Chi phí theo gói/.test(t)).length, packIdx === groupTitles.indexOf('Phòng kỹ thuật tách gói — mọi phương án') + 1, groupCodes[packIdx], groupTitles[packIdx]],
          [1, true, packCodes, 'Chi phí theo gói — mọi phương án']);
        const note = groupNotes[packIdx] || '';
        check(tag + 'nhóm gói: câu giải thích nói làm đổi tiền, thành tiền = số lượng × giá gói, áp cho TẤT CẢ phương án như nhau, nêu mục của form',
          [/^Làm đổi tiền/.test(note), note.indexOf(pack.dong.map((d) => d.ma_sl + ' × ' + d.ma_gia).join('; ')) >= 0, note.indexOf('TẤT CẢ ' + wordN + ' phương án' + (hasOwnQty ? '; phương án ' : ' như nhau')) >= 0, note.indexOf('mục ' + packSec.ma + ' ') >= 0], [true, true, true, true]);
        const units = await ev(`(() => { const g = document.querySelectorAll('lp-bao-gia .lpbg-pgroup')[${packIdx}]; return Array.from(g.querySelectorAll('.lpbg-prow:not(.lpbg-derived)')).map(r => [r.querySelector('.lpbg-pcode').textContent, r.querySelector('input').value, r.querySelector('.lpbg-punit').textContent, r.querySelector('input').getAttribute('max')]); })()`);
        check(tag + 'nhóm gói: giá trị ô và đơn vị đúng dữ liệu, không phải ô theo % (không có thuộc tính max)', units, packCodes.map((c) => [c, String(packPrices[c].gia_tri), packPrices[c].dvt, null]));
        const activeSo = await ev('Array.from(document.querySelectorAll("lp-bao-gia .lpbg-opt")).findIndex(e => e.classList.contains("lpbg-is-active")) + 1');
        const viewed = project.phuong_an.find((p) => p.so === activeSo);
        const derived = await ev(`(() => { const r = document.querySelectorAll('lp-bao-gia .lpbg-pgroup')[${packIdx}].querySelector('.lpbg-derived'); return [r.querySelector('.lpbg-pname').textContent, r.querySelector('.lpbg-sumval').textContent, r.querySelector('.lpbg-pmeta').textContent, r.querySelector('.lpbg-pmeta').classList.contains('lpbg-is-bad')]; })()`);
        check(tag + 'dòng "Thành tiền chi phí theo gói" = ' + F(handOf(viewed)) + ' đ ở phương án đang xem, không báo lệch', derived,
          ['Thành tiền chi phí theo gói (mục ' + packSec.ma + '), phương án đang xem', F(handOf(viewed)),
            hasOwnQty ? project.phuong_an.map((p) => 'PA' + p.so + ' ' + F(handOf(p))).join(' · ') : 'giống nhau ở ' + wordN + ' phương án', false]);
        // bảng chi tiết: mục gói có ở MỌI phương án, dòng không có mức LOD ("–"), tổng mục = thành tiền, khối đứng tên khối của dữ liệu
        for (const opt of project.phuong_an) {
          await ev('document.querySelectorAll("lp-bao-gia .lpbg-opt")[' + (opt.so - 1) + '].click()');
          const sec = await ev(`(() => { const s = Array.from(document.querySelectorAll('lp-bao-gia .lpbg-sec')).find(e => e.querySelector('.lpbg-sec-head .lpbg-td').textContent === ${JSON.stringify(packSec.ma)}); const head = Array.from(s.querySelectorAll('.lpbg-sec-head .lpbg-td')).map(t => t.textContent); const blk = Array.from(s.querySelectorAll('.lpbg-blk-head .lpbg-td')).map(t => t.textContent); return { out: s.classList.contains('lpbg-is-out'), head, blk, rows: Array.from(s.querySelectorAll('.lpbg-row')).map(r => Array.from(r.querySelectorAll('.lpbg-td')).map(t => t.textContent)) }; })()`);
          check(tag + 'PA' + opt.so + ': mục ' + packSec.ma + ' trong phạm vi, tổng ' + F(handOf(opt)) + ', khối "' + pack.ten + '", dòng gói đủ cột và LOD là "–"',
            [sec.out, sec.head[7], sec.blk[1], sec.rows],
            [false, F(handOf(opt)), pack.ten, pack.dong.map((d, k) => [String(k + 1), d.ten, '–', d.dvt, Core.formatNumber(packPrices[ownQty(opt, d)].gia_tri, 0), F(packPrices[d.ma_gia].gia_tri), '100 %', F(packPrices[ownQty(opt, d)].gia_tri * packPrices[d.ma_gia].gia_tri), ''])]);
        }
        // đổi số lượng 4 → 5 (dòng đầu): mọi phương án tăng đúng một giá gói; nhập sai bị chặn tại ô, kèm thông báo, số trên trang giữ giá trị hợp lệ cuối
        await ev('window.__s.fresh(' + JSON.stringify(code) + ')');
        const before = await ev('window.__s.readMoney().cmp');
        const first = pack.dong[0];
        const step = (opt) => (ownQty(opt, first) === first.ma_sl ? packPrices[first.ma_gia].gia_tri : 0);   // tiền tăng khi số lượng chung thêm 1
        await ev('window.__s.type(window.__s.priceInput(' + JSON.stringify(first.ma_sl) + '), ' + JSON.stringify(String(packPrices[first.ma_sl].gia_tri + 1)) + ')');
        const after = await ev('window.__s.readMoney()');
        check(tag + 'gõ ' + first.ma_sl + ' = ' + (packPrices[first.ma_sl].gia_tri + 1) + ': phương án dùng số lượng chung tăng đúng ' + F(packPrices[first.ma_gia].gia_tri) + ' đ, phương án có số lượng riêng giữ nguyên, dòng thành tiền và hết cảnh báo đổi theo',
          [after.cmp, after.warns, await ev(`window.__s.root().querySelectorAll('.lpbg-pgroup')[${packIdx}].querySelector('.lpbg-derived .lpbg-sumval').textContent`)],
          [before.map((v, i) => v + step(project.phuong_an[i])), [], F(handOf(project.phuong_an[0]) + step(project.phuong_an[0]))]);
        const messageOf = (code) => ev(`(() => { const i = window.__s.priceInput(${JSON.stringify(code)}); return [i.getAttribute('aria-invalid'), i.closest('.lpbg-prow').querySelector('.lpbg-field-msg').textContent]; })()`);
        for (const code of [first.ma_sl, first.ma_gia]) {
          const stable = await ev('window.__s.readMoney().cmp');
          await ev('window.__s.type(window.__s.priceInput(' + JSON.stringify(code) + '), "-1")');
          check(tag + code + ' gõ -1: ô báo "Không được nhập số âm.", tổng giữ giá trị hợp lệ cuối', [await messageOf(code), await ev('window.__s.readMoney().cmp')], [['true', 'Không được nhập số âm.'], stable]);
          await ev('window.__s.type(window.__s.priceInput(' + JSON.stringify(code) + '), "")');
          check(tag + code + ' để trống: ô báo "Nhập một số.", tổng giữ giá trị hợp lệ cuối', [await messageOf(code), await ev('window.__s.readMoney().cmp')], [['true', 'Nhập một số.'], stable]);
          await ev('window.__s.type(window.__s.priceInput(' + JSON.stringify(code) + '), ' + JSON.stringify(String(packPrices[code].gia_tri)) + ')');
          check(tag + code + ' gõ lại đúng giá trị mặc định: hết báo lỗi', await messageOf(code), ['false', '']);
        }
      }

      // ---------------------------------------------------------------- 2. tổng từng phương án = số đo Excel
      await ev('window.__s.fresh(' + JSON.stringify(code) + ')');
      const read0 = await ev('window.__s.readMoney()');
      const excelNet = project.phuong_an.map((p) => defaults['TONG' + p.so]);
      const excelGross = project.phuong_an.map((p) => defaults['GOMVAT' + p.so]);
      check(tag + 'tổng chưa thuế từng phương án (thanh so sánh) = Excel ' + excelNet.join(' / '), read0.cmp, excelNet);
      const gross = [];
      for (const p of project.phuong_an) { gross.push(await ev('window.__s.totalAfterVat(' + p.so + ')')); }
      check(tag + 'tổng gồm VAT từng phương án (thẻ số) = Excel ' + excelGross.join(' / '), gross, excelGross);

      // ---------------------------------------------------------------- 3. đổi giá MỘT hệ
      const sysScenario = spec.kich_ban.find((sc) => { const k = Object.keys(sc.dat); return k.length === 2 && k.indexOf('MEP_CHOT') >= 0 && sysCodes.indexOf(k.filter((x) => x !== 'MEP_CHOT')[0]) >= 0; });
      const sysCode = Object.keys(sysScenario.dat).filter((x) => x !== 'MEP_CHOT')[0];
      await ev('window.__s.fresh(' + JSON.stringify(code) + ')');
      await ev('window.__s.type(window.__s.priceInput(' + JSON.stringify(sysCode) + '), ' + JSON.stringify(String(sysScenario.dat[sysCode])) + ')');
      const onlyPrice = await ev('window.__s.readMoney()');
      check(tag + 'đổi giá ' + sysCode + ' mà quên số chốt: hiện cảnh báo lệch MEP_CHOT', onlyPrice.warns.length === 1 && /^Tổng \d+ hệ cơ điện .* lệch số đã chốt MEP_CHOT/.test(onlyPrice.warns[0]), true);
      await ev('window.__s.type(window.__s.priceInput("MEP_CHOT"), ' + JSON.stringify(String(sysScenario.dat.MEP_CHOT)) + ')');
      const both = await ev('window.__s.readMoney()');
      // mau, mau2: số tổng đo trên Excel thật trong kịch bản; da1: kịch bản chỉ ghi ô Kiểm, nên tổng lấy từ lõi (đã đối chiếu Excel ở các bộ khác)
      const fromExcel = sysScenario.mong.TONG1 !== undefined;
      const wantTotals = fromExcel ? project.phuong_an.map((p) => Math.round(sysScenario.mong['TONG' + p.so]))
        : Core.computeAllOptions(project, sysScenario.dat).map((q) => Math.round(q.subtotal));
      check(tag + 'đổi giá ' + sysCode + ' và số chốt: các tổng đổi đúng ' + (fromExcel ? 'số Excel ' : 'số lõi ') + wantTotals.join(' / ') + ', hết cảnh báo', [both.cmp, both.warns], [wantTotals, []]);
      check(tag + 'các tổng sau khi đổi giá khác tổng mặc định (phép đổi có tác dụng)', both.cmp.every((v, i) => v !== excelNet[i]), true);

      // ---------------------------------------------------------------- 4. kịch bản tiền gõ vào trang
      let moneyCases = 0;
      let moneyCells = 0;
      const moneyBad = [];
      const skippedScen = [];
      for (const sc of spec.kich_ban.filter((x) => x.ten.indexOf('LO_TRINH') !== 0)) {
        if (Object.keys(sc.dat).some((n) => UNSUPPORTED_INPUT.test(n))) { skippedScen.push(sc.ten.slice(0, 40)); continue; }
        await ev('window.__s.fresh(' + JSON.stringify(code) + ')');
        const problems = await ev('window.__s.typeMoney(' + JSON.stringify(sc.dat) + ')');
        const r = await ev('window.__s.readMoney()');
        const lineOf = (n) => r.lines[n - 1];
        const checkIdx = { K1: 0, K2: 1, K5: 3, K6: 4 };
        const diffs = problems.map((x) => 'không gõ được: ' + x);
        for (const cell of Object.keys(sc.mong)) {
          if (UNREADABLE_CELLS.test(cell) || (cell === 'KIEM_DAU_VAO' && /^(Kiểm diện tích|LO_TRINH)/.test(String(sc.mong[cell])))) { continue; }
          let got;
          let money = false;
          let m;
          if ((m = /^TONG(\d+)$/.exec(cell))) { got = r.cmp[Number(m[1]) - 1]; money = true; }
          else if ((m = /^GOMVAT(\d+)$/.exec(cell))) { got = await ev('window.__s.totalAfterVat(' + Number(m[1]) + ')'); money = true; }
          else if ((m = /^L(\d+)$/.exec(cell))) { got = lineOf(Number(m[1])); money = true; }
          else if (Object.prototype.hasOwnProperty.call(checkIdx, cell)) { got = r.checkText[checkIdx[cell]]; }
          else if (cell === 'KIEM_DAU_VAO') {
            const failing = r.checkOk.map((ok, i) => (!ok && i !== 1 ? i : -1)).filter((i) => i >= 0); // Kiểm 2 (mốc thực hiện) không phải lỗi đầu vào
            got = r.warns.length || failing.length || r.invalidInputs ? 'LỆCH' + (r.checkOk[4] === false ? ' THANH_TOAN đầu vào' : '') : 'Hợp lệ';   // Excel gọi ô Kiểm 6 là "THANH_TOAN đầu vào"
          } else { diffs.push('ô ' + cell + ' chưa có cách đọc trên trang'); continue; }
          moneyCells += 1;
          const exp = sc.mong[cell];
          const ok = typeof exp === 'string' ? (exp.startsWith('=') ? String(got).trim() === exp.slice(1) : String(got).indexOf(exp) >= 0)
            : (typeof got === 'number' && (money ? Math.abs(got - exp) <= 0.5 : got === exp));
          if (!ok) { diffs.push(cell + ': Excel ' + JSON.stringify(exp) + ' | trang ' + JSON.stringify(got)); }
        }
        moneyCases += 1;
        if (diffs.length) { moneyBad.push(sc.ten.slice(0, 50) + ' → ' + diffs.join('; ')); }
      }
      check(tag + moneyCases + ' kịch bản tiền gõ vào trang, ' + moneyCells + ' ô so với Excel (bỏ ' + skippedScen.length + ' kịch bản cần cột khối lượng thực tế / diện tích tầng)', moneyBad, []);

      // ---------------------------------------------------------------- 5. kịch bản LO_TRINH gõ vào trang
      const plan = project.lo_trinh;
      let loCases = 0;
      let loCells = 0;
      const loBad = [];
      for (const sc of spec.kich_ban.filter((x) => x.ten.indexOf('LO_TRINH') === 0)) {
        await ev('window.__s.fresh(' + JSON.stringify(code) + ')');
        const patch = C.parseDat(sc.dat, plan);
        await ev('window.__s.typeLo(' + JSON.stringify(patch) + ')');
        const view = await ev('window.__s.readLo()');
        const diffs = [];
        Object.keys(sc.mong).forEach((name) => {
          const got = C.webCell(name, view);
          loCells += 1;
          if (!C.matches(name, sc.mong[name], got)) { diffs.push(name + ': Excel ' + JSON.stringify(sc.mong[name]) + ' | trang ' + JSON.stringify(got)); }
        });
        if (C.isInvalidScenario(sc)) {
          const want = C.expectedBadCells(patch);
          const got = C.laborErrors(view).map((e) => e.field).sort();
          if (JSON.stringify(want) !== JSON.stringify(got)) { diffs.push('ô báo lỗi: đúng phải là ' + JSON.stringify(want) + ' | trang ' + JSON.stringify(got)); }
        }
        loCases += 1;
        if (diffs.length) { loBad.push(sc.ten.slice(0, 40) + ' → ' + diffs.join('; ')); }
      }
      check(tag + loCases + ' kịch bản LO_TRINH gõ vào thẻ Lộ trình, ' + loCells + ' ô so với Excel (kho trạng thái + DOM)', loBad, []);
    }

    // ---------------------------------------------------------------- 6. dữ liệu khuôn cũ và tệp thông số trên trang
    await b.goto('file:///' + SKILL + '/web/index.html?du-an=mau2', 2000);
    await ev('(' + installHelpers.toString() + ')()');
    const oldShape = await ev(`(async () => {
      const old = JSON.parse(JSON.stringify(window.LP_DU_AN.da1));
      ['khoi', 'thap', 'he_co_dien', 'muc', 'phuong_an_goc'].forEach((k) => { delete old[k]; });
      old.ma = 'cu'; window.LP_DU_AN.cu = old;
      const host = document.createElement('lp-bao-gia'); host.setAttribute('du-an', 'cu'); document.body.appendChild(host);
      await new Promise((r) => setTimeout(r, 400));
      const msg = host.querySelector('.lpbg-load');
      return { text: msg ? msg.textContent : '', bad: !!msg && msg.classList.contains('lpbg-is-bad'), built: !!host.querySelector('.lpbg-app') };
    })()`);
    check('dữ liệu khuôn cũ trên trang: báo lỗi nêu "khuôn cũ" và lệnh xuất lại, không dựng trang', [oldShape.bad, oldShape.built, /khuôn cũ/.test(oldShape.text), /xuat_web\.py --du-an cu/.test(oldShape.text)], [true, false, true, true]);
    const fixture = fs.readFileSync(SKILL + '/web/core/fixtures/thong-so-da1-ma-cu.json', 'utf8');
    const project0 = require(SKILL + '/web/data/da1.js');
    const loadFile = (text, name) => ev(`(async () => {
      const host = window.__s.root();
      const input = host.querySelector('.lpbg-file');
      const dt = new DataTransfer();
      dt.items.add(new File([${JSON.stringify(text)}], ${JSON.stringify(name)}, { type: 'application/json' }));
      input.files = dt.files;
      input.dispatchEvent(new Event('change', { bubbles: true }));
      await new Promise((r) => setTimeout(r, 600));
      const t = host.querySelector('.lpbg-toast');
      return { text: t.textContent, bad: t.className.includes('lpbg-is-bad'), active: Array.from(host.querySelectorAll('.lpbg-opt')).findIndex((e) => e.classList.contains('lpbg-is-active')) + 1,
        kt: window.__s.priceInput('KT').value };
    })()`);
    await ev('window.__s.fresh("da1")');
    const intoDa1 = await loadFile(fixture, 'thong-so-da1-ma-cu.json');
    // tệp do mã cũ lưu thiếu các ô đơn giá riêng của hầm, tỷ lệ phòng kỹ thuật, số chốt hầm: nạp được, ô thiếu lấy mặc định và trang nói rõ
    const fileCodes = Object.keys(JSON.parse(fixture).don_gia);
    const lacking = Object.keys(project0.don_gia).filter((c) => fileCodes.indexOf(c) < 0);
    check('tệp thông số DA1 do mã cũ lưu: nạp vào trang DA1 được (phương án 2, KT 3000), ô thiếu dùng mặc định và được báo tên', [intoDa1.bad, intoDa1.text, intoDa1.active, intoDa1.kt],
      [false, 'Đã nạp thông số từ thong-so-da1-ma-cu.json. Tệp thiếu ' + lacking.length + ' ô đơn giá (' + lacking.join(', ') + '): các ô đó dùng giá trị mặc định của dự án.', 2, '3000']);
    const newCodes = [];
    (project0.gia_rieng_khoi || []).forEach((own) => { Object.keys(own.ma_he).forEach((sys) => newCodes.push(own.ma_he[sys])); if (own.ma_so_chot) { newCodes.push(own.ma_so_chot); } });
    (project0.ty_le_phong_kt || []).forEach((r) => newCodes.push(r.ma));
    ((project0.chi_phi_goi || { dong: [] }).dong).forEach((d) => newCodes.push(d.ma_sl, d.ma_gia));
    project0.phuong_an.forEach((p) => { newCodes.push(...Object.values(p.ma_sl_rieng || {})); });
    check('các ô thiếu đúng là các mã mới của dữ liệu: đơn giá riêng của khối, số chốt riêng, tỷ lệ phòng kỹ thuật, số lượng và giá chi phí theo gói', lacking, Object.keys(project0.don_gia).filter((c) => newCodes.indexOf(c) >= 0));
    await ev('window.__s.fresh("mau2")');
    const intoMau2 = await loadFile(fixture, 'thong-so-da1-ma-cu.json');
    check('tệp thông số của DA1 nạp vào trang mau2: báo lỗi như trước, trang giữ nguyên', [intoMau2.bad, intoMau2.text, intoMau2.active, intoMau2.kt], [true, 'Tệp thuộc dự án "da1", trang đang mở dự án "mau2".', 1, '1000']);

    // khối vai trò "khác" và dự án không có khối đế, tháp: màu lấy trong họ xanh theo thứ tự khối, trang vẫn dựng, không có dòng tỷ lệ giảm trừ
    const khac = await ev(`(() => {
      const p = JSON.parse(JSON.stringify(window.LP_DU_AN.mau2));
      p.ma = 'khac'; p.khoi.forEach((k) => { k.vai_tro = 'khac'; }); p.phuong_an.forEach((x) => { x.giam_tru = false; });
      p.don_gia.LOAI_CAN && ['LOAI_CAN', 'GIA_CAN', 'COPY_CAN', 'SL_COPY', 'K_THUE'].forEach((c) => { delete p.don_gia[c]; });
      window.LP_DU_AN.khac = p;
      const div = document.createElement('div'); div.id = 'thu2'; document.body.appendChild(div);
      window.LPBaoGiaApp.mount(div, { project: p });
      const fills = {};
      div.querySelectorAll('.lpbg-floor').forEach((g) => { fills[g.getAttribute('aria-label').split(',')[0]] = g.querySelector('.lpbg-bar').getAttribute('fill'); });
      return { built: !!div.querySelector('.lpbg-app'), fills, ratioRows: div.querySelectorAll('.lpbg-derived').length, ground: div.querySelectorAll('.lpbg-ground').length };
    })()`);
    const khacHues = Array.from(new Set(Object.keys(khac.fills).map((n) => Number(/^hsl\((\d+),/.exec(khac.fills[n])[1]))));
    check('khối vai trò "khác" (không có khối đế, tháp, hầm): dựng được, màu theo thứ tự trong họ xanh, không dòng tỷ lệ giảm trừ, không đường Mặt đất',
      [khac.built, khacHues.every((h) => [224, 236, 205, 250, 219].indexOf(h) >= 0), khacHues.length, khac.ground], [true, true, 3, 0]);

    // ---------------------------------------------------------------- 7. console
    check('không lỗi console, không ngoại lệ trong cả ba dự án', b.errors, []);
  } finally {
    await b.close();
  }
  const failed = results.filter((r) => !r.ok).length;
  console.log('\nTỔNG: ' + (failed === 0 ? results.length + '/' + results.length + ' PASS' : failed + ' lỗi trên ' + results.length + ' phép'));
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.error('Error', e); process.exit(1); });
