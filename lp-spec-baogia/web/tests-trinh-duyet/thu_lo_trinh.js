'use strict';
const __SK = (process.env.SKILL_DIR || require('node:path').resolve(__dirname, '../..')).replace(/\\/g, '/');
const __OUT = process.env.OUT_DIR || require('node:path').join(require('node:os').tmpdir(), 'lpbg-web-thu');
require('node:fs').mkdirSync(__OUT, { recursive: true });
// Thử phần LỘ TRÌNH trên TRANG THẬT (Edge không đầu): gõ ngày bắt đầu, nhân lực, số ngày tay, bước đứng trước, ngày nghỉ rồi đọc CHỮ trên màn hình
// và so với (a) số lõi computeRoadmap tính độc lập, (b) số đo Excel thật trong du_an/da1_kich_ban.json.
//
// 1. Mọi kịch bản "LO_TRINH" của da1 được gõ vào trang (qua ô nhập thật, sau khi bấm "Về mặc định") rồi đọc lại bảng trên DOM.
// 2. Các thao tác riêng: gõ ngày → ngày hiện; gõ nhân lực → số ngày và ngày dời; gõ số ngày tay → nguồn đổi; đổi đơn giá SL_TD và diện tích → khối lượng đổi;
//    gõ sai → chữ báo lỗi ngay cạnh ô sai; tải rồi nạp lại .json; tệp .json cũ; gỡ thẻ rồi gắn lại; "Về mặc định" → trống.
// Chạy: node web/tests-trinh-duyet/thu_lo_trinh.js   (biến SKILL_DIR, OUT_DIR, KICH_BAN_DIR như các bộ thử khác)
const path = require('node:path');
const fs = require('node:fs');
const { launch, sleep } = require('./cdp.js');
const C = require('./lo_trinh_chung.js');

const SKILL = __SK;
const Core = C.Core;
const project = require(SKILL + '/web/data/da1.js');
const URL = 'file:///' + SKILL + '/web/index.html';
const OUT = __OUT;

const results = [];
function check(name, actual, expected) {
  const ok = JSON.stringify(actual) === JSON.stringify(expected);
  results.push({ name, ok, actual, expected });
  console.log((ok ? 'PASS ' : 'FAIL ') + name + (ok ? '' : '\n   thực tế : ' + JSON.stringify(actual) + '\n   mong đợi: ' + JSON.stringify(expected)));
}

// ---- mã chạy TRONG trang (được chép nguyên văn sang trình duyệt)
function installHelpers() {
  const num = (t) => { const s = t.trim(); return s === '' ? null : Number(s.replace(/\./g, '').replace(',', '.')); };
  const iso = (t) => {
    const s = t.trim();
    if (s === '') { return null; }
    const m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(s);
    return m ? m[3] + '-' + m[2] + '-' + m[1] : 'KHÔNG ĐỌC ĐƯỢC: ' + s;
  };
  const type = (el, v) => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, v);
    el.dispatchEvent(new Event('input', { bubbles: true }));
  };
  window.__rm = {
    of(host) {
      const root = () => host.querySelector('.lpbg-roadmap');
      const field = (f) => root().querySelector('[data-field="' + f + '"]');
      const api = {
        field,
        typeField(f, v) { type(field(f), String(v)); },
        reset() { root().querySelector('.lpbg-card-head .lpbg-btn').click(); },
        price(code) {
          const row = Array.from(host.querySelectorAll('.lpbg-prow')).find((r) => { const c = r.querySelector('.lpbg-pcode'); return c && c.textContent === code; });
          return row.querySelector('input');
        },
        apply(patch) {
          if (patch.start !== '') { api.typeField('startDate', patch.start); }
          Object.keys(patch.holidays).forEach((i) => api.typeField('holidays[' + i + ']', patch.holidays[i]));
          Object.keys(patch.manual).forEach((k) => api.typeField('steps[' + k + '].manualDays', patch.manual[k]));
          Object.keys(patch.labor).forEach((code) => Object.keys(patch.labor[code]).forEach((f) => api.typeField('labor.' + code + '.' + f, patch.labor[code][f])));
          if (patch.vertical !== '') { api.typeField('verticalDaysPerPackage', patch.vertical); }
          if (patch.repeat !== '') { api.typeField('repeatFactor', patch.repeat); }
        },
        read() {
          const rows = Array.from(root().querySelectorAll('.lpbg-rm-row[data-step]')).map((row) => ({
            qty: num(row.querySelector('.lpbg-rm-qty').textContent),
            unit: row.querySelector('.lpbg-rm-unit').textContent,
            daysFromLabor: num(row.querySelector('.lpbg-rm-labor').textContent),
            daysEffective: num(row.querySelector('.lpbg-rm-used').textContent),
            source: row.querySelector('.lpbg-rm-source').getAttribute('data-source'),
            sourceText: row.querySelector('.lpbg-rm-source').textContent,
            start: iso(row.querySelector('.lpbg-rm-begin').textContent),
            end: iso(row.querySelector('.lpbg-rm-end').textContent),
            manual: (() => { const v = row.querySelector('[data-field$=".manualDays"]').value.trim(); return v === '' ? '' : Number(v); })(),
            pred: row.querySelector('[data-field$=".predecessor"]').value,
            pay: row.querySelector('.lpbg-rm-pay').textContent,
            msg: row.querySelector('.lpbg-rm-msg').textContent,
            bad: row.classList.contains('lpbg-is-bad')
          }));
          const messages = {};
          root().querySelectorAll('[data-field]').forEach((inp) => {
            const box = inp.closest('label, .lpbg-rm-labrow, .lpbg-rm-row');
            messages[inp.getAttribute('data-field')] = box.querySelector('.lpbg-rm-msg').textContent;
          });
          const errors = Array.from(root().querySelectorAll('[data-field][aria-invalid="true"]')).map((inp) => ({ field: inp.getAttribute('data-field'), value: inp.value, message: messages[inp.getAttribute('data-field')], cls: inp.classList.contains('lpbg-input-bad') }));
          return {
            rows, messages, errors,
            total: num(root().querySelector('[data-rm="total"]').textContent),
            finish: iso(root().querySelector('[data-rm="finish"]').textContent),
            span: num(root().querySelector('[data-rm="span"]').textContent),
            note: root().querySelector('.lpbg-rm-note').textContent,
            money: Array.from(host.querySelectorAll('.lpbg-cmp-num')).map((e) => num(e.textContent)),
            bars: Array.from(root().querySelectorAll('.lpbg-rm-bar')).map((b) => ({ step: Number(b.dataset.step), start: b.dataset.start, end: b.dataset.end, left: parseFloat(b.style.left), width: parseFloat(b.style.width) })),
            ganttText: root().querySelector('.lpbg-rm-gantt').textContent
          };
        },
        /** Mọi ô nhập của lộ trình: ô trống phải trống, bước đứng trước phải là mặc định của dự án. */
        inputs() {
          const out = {};
          root().querySelectorAll('[data-field]').forEach((inp) => { out[inp.getAttribute('data-field')] = inp.value; });
          return out;
        }
      };
      return api;
    }
  };
  return true;
}

const HOST = 'document.querySelector("lp-bao-gia")';

(async () => {
  const b = await launch({ port: 9351, profile: path.join(OUT, 'profile_lt'), width: 1440, height: 1000, lang: 'vi-VN' });
  const R = (expr) => b.eval('(() => { const r = __rm.of(' + HOST + '); return ' + expr + '; })()');
  const read = () => R('r.read()');
  try {
    await b.goto(URL, 2000);
    await b.eval('(' + installHelpers.toString() + ')()');
    const plan = project.lo_trinh;
    const defaultPreds = plan.buoc.map((s) => (s.buoc_truoc === null ? '' : String(s.buoc_truoc)));

    // dựng cột "view" của lõi để so với DOM
    const norm0 = (n) => (n === 0 ? null : n);
    function diffViews(dom, ex) {
      const out = [];
      ex.rows.forEach((r, k) => {
        const d = dom.rows[k];
        const pairs = [['số ngày tính', d.daysFromLabor, norm0(r.daysFromLabor)], ['số ngày dùng', d.daysEffective, r.daysEffective], ['nguồn', d.source, r.source], ['bắt đầu', d.start, r.start], ['kết thúc', d.end, r.end]];
        pairs.forEach(([what, got, want]) => { if (got !== want) { out.push('bước ' + (k + 1) + ' ' + what + ': DOM ' + JSON.stringify(got) + ' | lõi ' + JSON.stringify(want)); } });
      });
      if (dom.total !== ex.total) { out.push('tổng ngày: DOM ' + dom.total + ' | lõi ' + ex.total); }
      if (dom.finish !== ex.finish) { out.push('ngày hoàn thành: DOM ' + dom.finish + ' | lõi ' + ex.finish); }
      return out;
    }
    /** Mỗi lỗi của lõi phải hiện thành chữ ở đúng nơi: ô nhập tương ứng (nếu có) hoặc dòng của bước. */
    function missingMessages(dom, ex) {
      const out = [];
      ex.errors.forEach((e) => {
        const where = Object.prototype.hasOwnProperty.call(dom.messages, e.field) ? dom.messages[e.field] : (e.step ? dom.rows[e.step - 1].msg : '');
        if (where.indexOf(e.message) < 0) { out.push(e.field + ' [' + e.code + ']: thiếu câu "' + e.message + '" trên trang (đang hiện "' + where + '")'); }
      });
      return out;
    }
    const boundFields = (list) => list.filter((e) => /^(startDate|holidays\[|labor\.|verticalDaysPerPackage|repeatFactor|steps\[\d+\]\.(manualDays|predecessor))/.test(e.field)).map((e) => e.field).sort();

    // ================================================================ 0. trạng thái đầu
    check('thẻ Lộ trình có trên trang', await b.eval('!!document.querySelector("lp-bao-gia .lpbg-roadmap")'), true);
    check('đủ ô: 7 bộ môn × 2, 20 ngày nghỉ, 9 bước', await R('[r.field("startDate") !== null, Object.keys(r.inputs()).filter(k => /^labor\\./.test(k)).length, Object.keys(r.inputs()).filter(k => /^holidays\\[/.test(k)).length, Object.keys(r.inputs()).filter(k => /manualDays$/.test(k)).length]'), [true, 14, 20, 9]);
    const inputs0 = await R('r.inputs()');
    const expectBlank = {};
    Object.keys(inputs0).forEach((f) => { const m = /^steps\[(\d+)\]\.predecessor$/.exec(f); expectBlank[f] = m ? defaultPreds[Number(m[1])] : ''; });
    check('lúc mở trang MỌI ô trống (không điền sẵn năng suất, số người, ngày); chỉ bước đứng trước lấy mặc định của dự án', inputs0, expectBlank);
    const dom0 = await read();
    check('lúc mở: chưa có ngày nào, mọi bước "chưa có số ngày", tổng 0, không lỗi', [dom0.rows.map((r) => [r.start, r.end, r.daysEffective, r.source]), dom0.total, dom0.finish, dom0.errors.length], [dom0.rows.map(() => [null, null, null, 'missing']), 0, null, 0]);
    check('lúc mở: nhãn nguồn số ngày đúng chữ của Excel', dom0.rows[0].sourceText, 'chưa có số ngày');
    check('lúc mở: có lời nhắc chưa nhập ngày bắt đầu; thanh thời gian chưa vẽ gì', [/Chưa nhập ngày bắt đầu/.test(dom0.note), dom0.bars.length, /Chưa có bước nào/.test(dom0.ganttText)], [true, 0, true]);
    check('khối lượng từng bước lấy từ dữ liệu (tổng diện tích, diện tích khối, số gói) và đơn vị', dom0.rows.map((r) => [r.qty, r.unit]), [[null, ''], [75138, 'm²'], [16350, 'm²'], [17744, 'm²'], [40810, 'm²'], [234, 'm²'], [2, 'gói'], [null, ''], [null, '']]);
    check('mốc thanh toán liên quan hiện theo lịch đợt đang có', dom0.rows.map((r) => r.pay.slice(0, 21)), ['Mốc thanh toán: đợt 1', '', '', '', '', '', '', 'Mốc thanh toán: đợt 2', 'Mốc thanh toán: đợt 3']);
    const kpi0 = await b.eval('Array.from(document.querySelectorAll("lp-bao-gia .lpbg-kpi-num")).map(e => e.textContent)');

    // ================================================================ 1. mọi kịch bản LO_TRINH của da1, gõ vào trang thật
    const spec = JSON.parse(fs.readFileSync(C.KB + '/da1_kich_ban.json', 'utf8'));
    const scenarios = spec.kich_ban.filter((sc) => sc.ten.indexOf('LO_TRINH') === 0);
    check('có đủ 15 kịch bản LO_TRINH của da1', scenarios.length, 15);
    let screenshotDone = false;
    for (const sc of scenarios) {
      const tag = sc.ten.split(' ').slice(0, 2).join(' ');
      const patch = C.parseDat(sc.dat, plan);
      await R('r.reset()');
      const blank = await R('r.inputs()');
      await R('r.apply(' + JSON.stringify(patch) + ')');
      await sleep(40);
      const dom = await read();
      const ex = C.independentView(project, patch);
      // DOM ↔ số đo Excel
      const view = { rows: dom.rows, total: dom.total, finish: dom.finish, errors: dom.errors, money: dom.money };
      const bad = [];
      Object.keys(sc.mong).forEach((name) => {
        const got = C.webCell(name, view);
        if (!C.matches(name, sc.mong[name], got)) { bad.push(name + ': Excel ' + JSON.stringify(sc.mong[name]) + ' | trang ' + JSON.stringify(got)); }
      });
      if (C.isInvalidScenario(sc)) {
        const want = C.expectedBadCells(patch);
        const got = C.laborErrors(view).map((e) => e.field).sort();
        if (JSON.stringify(want) !== JSON.stringify(got)) { bad.push('ô báo lỗi: đúng phải là ' + JSON.stringify(want) + ' | trang ' + JSON.stringify(got)); }
        C.laborErrors(view).forEach((e) => { if (!e.message || !e.cls) { bad.push('ô ' + e.field + ' sai nhưng thiếu chữ báo hoặc viền đỏ'); } });
      }
      check('Excel ↔ trang, ' + tag + ' (' + Object.keys(sc.mong).length + ' ô mong đợi)', bad, []);
      check('trang ↔ lõi độc lập, ' + tag + ': mọi bước, tổng, ngày hoàn thành', diffViews(dom, ex), []);
      check('lỗi của lõi hiện thành chữ đúng nơi, ' + tag + ' (và ô sai trùng ô lõi báo)', [missingMessages(dom, ex), JSON.stringify(boundFields(dom.errors)) === JSON.stringify(boundFields(ex.errors))], [[], true]);
      check('Về mặc định trước kịch bản ' + tag + ' trả mọi ô về trống', blank, expectBlank);
      if (!screenshotDone && /LO_TRINH c\./.test(sc.ten)) {
        // ảnh chụp trang ở trạng thái đã nhập kịch bản c (xem bộ cuối)
        screenshotDone = true;
        await b.eval('document.querySelector("lp-bao-gia .lpbg-roadmap").scrollIntoView()');
        await sleep(300);
        const full = await b.shot(path.join(OUT, 'lo_trinh_kich_ban_c_trang.png'), true);
        const card = await b.shot(path.join(OUT, 'lo_trinh_kich_ban_c_the.png'), false);
        check('chụp ảnh trang ở kịch bản c (có tệp, kích thước > 0)', [full > 10000, card > 10000], [true, true]);
        const bars = dom.bars;
        const dated = dom.rows.map((r, k) => ({ step: k + 1, start: r.start, end: r.end })).filter((r) => r.start && r.end);
        check('thanh thời gian: mỗi bước có đủ ngày một thanh, đúng ngày của bảng', bars.map((x) => [x.step, x.start, x.end]), dated.map((x) => [x.step, x.start, x.end]));
        const first = dated.map((x) => x.start).sort()[0];
        const last = dated.map((x) => x.end).sort().pop();
        const span = Core.calendarDaysBetween(first, last) + 1;
        check('thanh thời gian: vị trí và độ dài theo số ngày lịch (lõi tính)', bars.map((x) => [Math.round(x.left * 1000), Math.round(x.width * 1000)]), dated.map((x) => [Math.round(Core.calendarDaysBetween(first, x.start) / span * 100000), Math.round((Core.calendarDaysBetween(x.start, x.end) + 1) / span * 100000)]));
        check('ba tổng tiền không đổi khi nhập lộ trình (KPI và so sánh ba phương án)', [await b.eval('Array.from(document.querySelectorAll("lp-bao-gia .lpbg-kpi-num")).map(e => e.textContent)'), dom.money], [kpi0, [spec.kich_ban[0].mong.TONG1, spec.kich_ban[0].mong.TONG2, spec.kich_ban[0].mong.TONG3]]);   // số đo Excel của kịch bản mặc định
      }
    }

    // ================================================================ 2. thao tác từng bước (mỗi bước so DOM với lõi)
    await R('r.reset()');
    // gõ thật từng ô theo thứ tự người dùng làm (không reset giữa các lần): kiểm các chuyển động nhỏ
    await R('r.typeField("startDate", "2027-01-04")');
    let s = await read();
    check('gõ ngày bắt đầu: bước 1 bắt đầu đúng ngày đó, chưa có ngày kết thúc; lời nhắc biến mất', [s.rows[0].start, s.rows[0].end, s.rows[1].start, s.note], ['2027-01-04', null, null, '']);
    await R('r.typeField("steps[0].manualDays", "2")');
    s = await read();
    check('gõ 2 ngày cho bước khởi động: kết thúc 05/01/2027, nguồn "nhập tay", bước sau bắt đầu 06/01/2027 (bỏ thứ bảy, chủ nhật)', [s.rows[0].end, s.rows[0].sourceText, s.rows[0].daysEffective, s.rows[1].start], ['2027-01-05', 'nhập tay', 2, '2027-01-06']);
    check('số ngày tính từ nhân lực của bước 1 vẫn trống (bước không gắn bộ môn)', s.rows[0].daysFromLabor, null);
    for (const [code, prod, ppl] of [['KT', 500, 3], ['KC', 800, 2], ['P', 300, 2], ['M', 250, 2], ['F', 400, 1], ['E', 350, 2]]) {
      await R('r.typeField("labor.' + code + '.productivity", "' + prod + '")');
      await R('r.typeField("labor.' + code + '.people", "' + ppl + '")');
    }
    s = await read();
    const exC = C.independentView(project, { start: '2027-01-04', holidays: {}, manual: { 0: 2 }, labor: { KT: { productivity: 500, people: 3 }, KC: { productivity: 800, people: 2 }, P: { productivity: 300, people: 2 }, M: { productivity: 250, people: 2 }, F: { productivity: 400, people: 1 }, E: { productivity: 350, people: 2 } }, vertical: '', repeat: '' });
    check('gõ nhân lực: số ngày tính hiện (51, 41, 45, 103, 1) và ngày các bước dời theo', [s.rows.map((r) => r.daysFromLabor), s.rows[1].start, s.rows[1].end, s.rows[5].end, s.total, s.finish], [[null, 51, 41, 45, 103, 1, null, null, null], '2027-01-06', '2027-03-17', '2027-12-08', 243, '2027-12-08']);
    check('gõ nhân lực: DOM = lõi độc lập', diffViews(s, exC), []);
    check('thanh thời gian vẽ đủ 6 bước có ngày', s.bars.length, 6);
    // đổi ngày bắt đầu +7: mọi mốc sau dời 7 ngày
    await R('r.typeField("startDate", "2027-01-11")');
    s = await read();
    check('dời ngày bắt đầu +7 ngày: mọi mốc dời đúng 7 ngày (bước 2 kết thúc 24/03/2027, hoàn thành 15/12/2027)', [s.rows[1].end, s.finish, s.rows[0].start], ['2027-03-24', '2027-12-15', '2027-01-11']);
    await R('r.typeField("startDate", "2027-01-04")');
    // số ngày tay đè số tính
    await R('r.typeField("steps[1].manualDays", "3")');
    s = await read();
    check('gõ 3 ngày tay đè số tính 51: số dùng 3, nguồn "nhập tay", số tính vẫn 51, bước B dời theo, tổng 195', [s.rows[1].daysEffective, s.rows[1].source, s.rows[1].daysFromLabor, s.rows[2].start, s.total], [3, 'manual', 51, '2027-01-11', 195]);
    await R('r.typeField("steps[1].manualDays", "")');
    s = await read();
    check('xoá số ngày tay: nguồn trở về "tính từ nhân lực", số dùng 51', [s.rows[1].source, s.rows[1].daysEffective, s.total], ['computed', 51, 243]);
    // ngày nghỉ
    await R('r.typeField("holidays[0]", "2027-01-11")');
    s = await read();
    check('gõ ngày nghỉ 11/01/2027: bước A kết thúc 18/03/2027 (thay vì 17/03), hoàn thành 09/12/2027', [s.rows[1].end, s.finish], ['2027-03-18', '2027-12-09']);
    await R('r.typeField("holidays[0]", "")');
    // bước đứng trước: cho bước C chạy song song với B (sau bước A)
    await R('r.typeField("steps[3].predecessor", "2")');
    s = await read();
    check('đổi bước đứng trước của bước C thành A (chạy song song với B): C bắt đầu cùng ngày với B', [s.rows[3].start, s.rows[2].start], [s.rows[2].start, '2027-03-18']);
    await R('r.typeField("steps[3].predecessor", "3")');
    // khối lượng đổi theo đơn giá: SL_TD
    await R('r.typeField("labor.XD.people", "2")');
    await R('r.typeField("verticalDaysPerPackage", "3")');
    s = await read();
    check('gõ 2 người XD và 3 ngày công/gói: bước trục đứng 2 gói → 3 ngày, bắt đầu sau bước E', [s.rows[6].qty, s.rows[6].daysFromLabor, s.rows[6].source, s.rows[6].start], [2, 3, 'computed', '2027-12-09']);
    await b.eval(`(() => { const r = __rm.of(${HOST}); const inp = r.price('SL_TD'); Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(inp, '4'); inp.dispatchEvent(new Event('input', { bubbles: true })); })()`);
    await sleep(700);
    s = await read();
    check('đổi đơn giá SL_TD 2 → 4 trên bảng đơn giá: khối lượng bước F đổi 4 gói, số ngày tính 6 (làm tròn lên 4×3÷2)', [s.rows[6].qty, s.rows[6].daysFromLabor, s.rows[6].daysEffective], [4, 6, 6]);
    const exF = C.independentView(project, { start: '2027-01-04', holidays: {}, manual: { 0: 2 }, labor: { KT: { productivity: 500, people: 3 }, KC: { productivity: 800, people: 2 }, P: { productivity: 300, people: 2 }, M: { productivity: 250, people: 2 }, F: { productivity: 400, people: 1 }, E: { productivity: 350, people: 2 }, XD: { people: 2 } }, vertical: 3, repeat: '' }, { SL_TD: 4 });
    check('đổi SL_TD: toàn bảng DOM = lõi tính với đơn giá mới', diffViews(s, exF), []);
    await b.eval(`(() => { const r = __rm.of(${HOST}); const inp = r.price('SL_TD'); Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(inp, '2'); inp.dispatchEvent(new Event('input', { bubbles: true })); })()`);
    await sleep(500);
    check('trả SL_TD về 2: khối lượng và số ngày trả về', await R('[r.read().rows[6].qty, r.read().rows[6].daysFromLabor]'), [2, 3]);

    // ---- khối lượng đổi theo DIỆN TÍCH: bản thứ hai của trang trên dữ liệu đã sửa diện tích một tầng hầm (+100 m²)
    await b.eval(`(() => {
      const clone = JSON.parse(JSON.stringify(LP_DU_AN.da1));
      clone.tang[0].dt_san += 100;
      const div = document.createElement('div');
      div.id = 'ban-hai';
      document.body.appendChild(div);
      window.__ban2 = LPBaoGiaApp.mount(div, { project: clone });
      return clone.tang[0].khoi;
    })()`);
    await sleep(500);
    const patchC = { start: '2027-01-04', holidays: {}, manual: { 0: 2 }, labor: { KT: { productivity: 500, people: 3 }, KC: { productivity: 800, people: 2 }, P: { productivity: 300, people: 2 }, M: { productivity: 250, people: 2 }, F: { productivity: 400, people: 1 }, E: { productivity: 350, people: 2 } }, vertical: '', repeat: '' };
    await b.eval('(() => { const r = __rm.of(document.getElementById("ban-hai")); r.apply(' + JSON.stringify(patchC) + '); })()');
    await sleep(60);
    const dom2 = await b.eval('__rm.of(document.getElementById("ban-hai")).read()');
    const clone = JSON.parse(JSON.stringify(project));
    clone.tang[0].dt_san += 100;
    const ex2 = C.independentView(clone, patchC);
    check('diện tích tầng hầm +100 m²: khối lượng bước A = 75.238, bước B = 16.450, bước C không đổi 17.744', dom2.rows.slice(1, 4).map((r) => r.qty), [75238, 16450, 17744]);
    check('diện tích +100 m²: số ngày và ngày của toàn bảng = lõi tính trên dữ liệu đã sửa', diffViews(dom2, ex2), []);
    check('diện tích +100 m²: số ngày tính của bước B đổi so với bản gốc (41 → 42)', [s.rows[2].daysFromLabor, dom2.rows[2].daysFromLabor], [41, 42]);
    await b.eval('(() => { window.__ban2.destroy(); document.getElementById("ban-hai").remove(); })()');

    // ================================================================ 3. gõ sai: chữ báo lỗi ngay cạnh ô sai, không lặng lẽ sửa
    await R('r.reset()');
    const wrong = [
      ['số người KT = 0', 'labor.KT.people', '0', { labor: { KT: { productivity: 500, people: 0 } } }],
      ['số người KC = 2,5', 'labor.KC.people', '2.5', { labor: { KC: { productivity: 800, people: 2.5 } } }],
      ['năng suất KT = -5', 'labor.KT.productivity', '-5', { labor: { KT: { productivity: -5, people: 3 } } }],
      ['năng suất P = chữ "abc"', 'labor.P.productivity', 'abc', { labor: { P: { productivity: 'abc', people: 2 } } }],
      ['số người E dùng dấu phẩy "1,5"', 'labor.E.people', '1,5', { labor: { E: { productivity: 350, people: '1,5' } } }],
      ['ngày công trục đứng = -1', 'verticalDaysPerPackage', '-1', { vertical: -1 }],
      ['hệ số lặp = 1,5', 'repeatFactor', '1.5', { repeat: 1.5 }],
      ['ngày bắt đầu trước 1900', 'startDate', '1899-12-31', { start: '1899-12-31' }],
      ['ngày nghỉ trước 1900', 'holidays[3]', '1899-01-01', { holidays: { 3: '1899-01-01' } }],
      ['số ngày tay = 2,5', 'steps[2].manualDays', '2.5', { manual: { 2: '2.5' } }],
      ['số ngày tay = 0', 'steps[4].manualDays', '0', { manual: { 4: '0' } }],
      ['bước đứng trước = 99', 'steps[4].predecessor', '99', { pred: { 4: '99' } }],
      ['bước đứng trước là chính nó', 'steps[5].predecessor', '6', { pred: { 5: '6' } }]
    ];
    for (const [name, field, typed, extra] of wrong) {
      await R('r.reset()');
      const p = Object.assign({ start: '', holidays: {}, manual: {}, labor: {}, vertical: '', repeat: '' }, extra);
      await R('r.apply(' + JSON.stringify(Object.assign({}, p, { pred: undefined })) + ')');
      if (extra.pred) { for (const k of Object.keys(extra.pred)) { await R('r.typeField("steps[' + k + '].predecessor", "' + extra.pred[k] + '")'); } }
      await sleep(40);
      const dom = await read();
      const hit = dom.errors.find((e) => e.field === field);
      // câu báo của lõi cho đúng đầu vào này
      const input = Core.computeRoadmap({
        startDate: p.start === '' ? null : p.start,
        holidays: Array.from({ length: 20 }, (x, i) => (p.holidays[i] === undefined ? null : p.holidays[i])),
        steps: plan.buoc.map((st, k) => ({ quantity: Core.roadmapQuantity(project, Core.defaultPrices(project), st.nguon_kl), quantityKind: st.loai_kl, disciplines: st.bo_mon, manualDays: p.manual[k] === undefined ? null : p.manual[k], predecessor: extra.pred && extra.pred[k] !== undefined ? extra.pred[k] : st.buoc_truoc })),
        labor: Object.assign({}, ...plan.bo_mon.map((d) => ({ [d.ma]: Object.assign({ productivity: null, people: null }, p.labor[d.ma] || {}) }))),
        verticalDaysPerPackage: p.vertical === '' ? null : p.vertical
      });
      const rep = Core.checkRepeatFactor(p.repeat === '' ? null : p.repeat);
      const coreMsgs = input.errors.concat(rep.error ? [rep.error] : []).filter((e) => e.field === field).map((e) => e.message);
      check('gõ sai (' + name + '): ô ' + field + ' bị đánh dấu (aria-invalid + viền đỏ) và vẫn giữ nguyên chữ đã gõ', hit ? [hit.value, hit.cls] : null, [typed, true]);
      check('gõ sai (' + name + '): chữ báo lỗi tiếng Việt của lõi hiện ngay cạnh ô', hit && coreMsgs.length > 0 && coreMsgs.every((m) => hit.message.indexOf(m) >= 0) && /[a-zà-ỹ]/i.test(hit.message), true);
    }
    // vòng đứng-trước: hai bước trỏ vào nhau → cả hai hàng báo lỗi
    await R('r.reset()');
    await R('r.typeField("steps[1].predecessor", "3")');
    await R('r.typeField("steps[2].predecessor", "2")');
    s = await read();
    check('hai bước trỏ vào nhau (2 sau 3, 3 sau 2): cả hai hàng báo "tạo thành vòng", hai ô viền đỏ', [s.rows[1].msg.indexOf('tạo thành vòng') >= 0, s.rows[2].msg.indexOf('tạo thành vòng') >= 0, s.rows[1].bad, s.rows[2].bad, boundFields(s.errors)], [true, true, true, true, ['steps[1].predecessor', 'steps[2].predecessor']]);
    // ô số ngày tính từ nhân lực bằng 0 (ngày công trục đứng = 0): chữ báo ở dòng của bước
    await R('r.reset()');
    await R('r.typeField("labor.XD.people", "2")');
    await R('r.typeField("verticalDaysPerPackage", "0")');
    s = await read();
    check('ngày công trục đứng = 0: ô số ngày tính trống, dòng bước F báo "bằng 0: nhập tay số ngày từ 1", không có ô nhập nào sai', [s.rows[6].daysFromLabor, /bằng 0/.test(s.rows[6].msg), s.rows[6].bad, s.errors.length], [null, true, true, 0]);
    await R('r.typeField("steps[6].manualDays", "5")');
    s = await read();
    check('nhập tay 5 ngày cho bước F: hết báo lỗi, nguồn "nhập tay"', [s.rows[6].msg, s.rows[6].daysEffective, s.rows[6].source], ['', 5, 'manual']);
    // sửa lại ô sai: hết báo
    await R('r.reset()');
    await R('r.typeField("labor.KT.people", "0")');
    check('trước khi sửa: ô số người KT báo lỗi', (await read()).errors.map((e) => e.field), ['labor.KT.people']);
    await R('r.typeField("labor.KT.people", "3")');
    s = await read();
    check('sửa lại 3: ô hết viền đỏ, chữ báo biến mất', [s.errors.length, s.messages['labor.KT.people']], [0, '']);

    // ================================================================ 4. sự kiện lpbg-change và mốc thanh toán
    await R('r.reset()');
    const evt = await b.eval(`(async () => {
      const host = ${HOST};
      const got = [];
      host.addEventListener('lpbg-change', (e) => got.push({ reason: e.detail.reason, steps: e.detail.result.roadmap ? e.detail.result.roadmap.steps.length : null, startState: e.detail.state.roadmap ? e.detail.state.roadmap.startDate : null }));
      __rm.of(host).typeField('startDate', '2027-02-01');
      await new Promise(r => setTimeout(r, 120));
      return got;
    })()`);
    check('gõ ngày bắt đầu phát lpbg-change (reason "roadmap") kèm kết quả lộ trình trong result và state', evt, [{ reason: 'roadmap', steps: 9, startState: '2027-02-01' }]);
    await b.eval(`(() => { const inp = document.querySelector('lp-bao-gia .lpbg-sched input[aria-label="Nội dung đợt 1"]'); Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(inp, 'Ký hợp đồng và tạm ứng'); inp.dispatchEvent(new Event('input', { bubbles: true })); })()`);
    await sleep(200);
    check('sửa nội dung đợt 1 trong lịch thanh toán: mốc ở bước khởi động đổi theo', (await read()).rows[0].pay, 'Mốc thanh toán: đợt 1 — Ký hợp đồng và tạm ứng');

    // ================================================================ 5. tải rồi nạp lại .json, tệp cũ, gỡ thẻ rồi gắn lại
    await R('r.reset()');
    const patchS = { start: '2027-01-04', holidays: { 0: '2027-01-11', 19: '2027-12-31' }, manual: { 0: 2, 1: 3 }, labor: { KT: { productivity: 500, people: 3 }, KC: { productivity: 800, people: 2 }, P: { productivity: 300, people: 2 }, M: { productivity: 250, people: 2 }, F: { productivity: 400, people: 1 }, E: { productivity: 350, people: 2 }, XD: { people: 2 } }, vertical: 3, repeat: 0.5 };
    await R('r.apply(' + JSON.stringify(patchS) + ')');
    await R('r.typeField("steps[3].predecessor", "2")');
    await R('r.typeField("labor.P.productivity", "abc")'); // một ô đang sai: phải về nguyên trạng sau khi nạp
    await sleep(100);
    const before = await read();
    const beforeInputs = await R('r.inputs()');
    const beforeState = await b.eval(`JSON.stringify(${HOST}.getState().roadmap)`);
    check('chuẩn bị: có lỗi ở ô năng suất P (chữ) và ngày đã tính', [before.errors.map((e) => e.field), before.rows[1].start], [['labor.P.productivity'], '2027-01-06']);
    const saved = await b.eval(`(async () => {
      let captured = null;
      const orig = URL.createObjectURL;
      URL.createObjectURL = (blob) => { captured = blob; return orig.call(URL, blob); };
      Array.from(document.querySelectorAll('lp-bao-gia .lpbg-actions .lpbg-btn')).find(e => /Tải thông số/.test(e.textContent)).click();
      await new Promise(r => setTimeout(r, 300));
      URL.createObjectURL = orig;
      return captured ? await captured.text() : null;
    })()`);
    const parsed = saved ? JSON.parse(saved) : null;
    check('Tải thông số (.json): có khối lo_trinh với ngày bắt đầu, 20 ô ngày nghỉ, nhân lực, số ngày tay, bước đứng trước', parsed && parsed.lo_trinh && [parsed.schema, parsed.lo_trinh.ngay_bat_dau, parsed.lo_trinh.ngay_nghi.length, parsed.lo_trinh.ngay_nghi[0], parsed.lo_trinh.nhan_luc.KT, parsed.lo_trinh.nhan_luc.P.nang_suat, parsed.lo_trinh.ngay_cong_truc_dung, parsed.lo_trinh.he_so_lap, parsed.lo_trinh.so_ngay_nhap_tay.slice(0, 3), parsed.lo_trinh.buoc_truoc[3]],
      ['lp-bao-gia/thong-so/4', '2027-01-04', 20, '2027-01-11', { nang_suat: 500, so_nguoi: 3 }, 'abc', 3, 0.5, [2, 3, null], 2]);
    await R('r.reset()');
    check('giữa chừng bấm Về mặc định: lộ trình trống', (await R('r.inputs()')), expectBlank);
    const loadFile = (text, name) => b.eval(`(async () => {
      const host = ${HOST};
      const input = host.querySelector('.lpbg-file');
      const dt = new DataTransfer();
      dt.items.add(new File([${JSON.stringify(text)}], ${JSON.stringify(name)}, { type: 'application/json' }));
      input.files = dt.files;
      input.dispatchEvent(new Event('change', { bubbles: true }));
      await new Promise(r => setTimeout(r, 600));
      const t = host.querySelector('.lpbg-toast');
      return { text: t.textContent, bad: t.className.includes('lpbg-is-bad') };
    })()`);
    const loaded = await loadFile(saved, 'thong-so-da1.json');
    await sleep(200);
    const after = await read();
    check('Nạp thông số: báo đã nạp', [/Đã nạp thông số/.test(loaded.text), loaded.bad], [true, false]);
    check('tải rồi nạp lại: mọi ô lộ trình y nguyên (kể cả ô đang sai chữ và ô trống)', await R('r.inputs()'), beforeInputs);
    check('tải rồi nạp lại: trạng thái trong kho y nguyên', await b.eval(`JSON.stringify(${HOST}.getState().roadmap)`), beforeState);
    check('tải rồi nạp lại: bảng ngày trên trang y nguyên (số ngày, ngày bắt đầu, kết thúc, tổng, lỗi)', [after.rows.map((r) => [r.daysFromLabor, r.daysEffective, r.source, r.start, r.end]), after.total, after.finish, after.errors.map((e) => e.field)], [before.rows.map((r) => [r.daysFromLabor, r.daysEffective, r.source, r.start, r.end]), before.total, before.finish, before.errors.map((e) => e.field)]);

    // tệp .json CŨ (chưa có phần lộ trình) vẫn nạp được; lộ trình về mặc định (trống)
    const oldFile = JSON.parse(saved);
    delete oldFile.lo_trinh;
    const loadedOld = await loadFile(JSON.stringify(oldFile), 'cu-khong-lo-trinh.json');
    check('nạp tệp .json cũ (không có lo_trinh): báo đã nạp, không lỗi', [/Đã nạp thông số/.test(loadedOld.text), loadedOld.bad], [true, false]);
    check('nạp tệp cũ: lộ trình về mặc định (mọi ô trống, bước đứng trước mặc định)', await R('r.inputs()'), expectBlank);
    const oldV1 = { schema: 'lp-bao-gia/thong-so/1', du_an: 'da1', phuong_an: 2 };
    const loadedV1 = await loadFile(JSON.stringify(oldV1), 'khuon-1.json');
    check('nạp tệp khuôn 1 cũ nhất: vẫn chạy', [/Đã nạp thông số/.test(loadedV1.text), loadedV1.bad], [true, false]);
    // tệp có khối lộ trình sai khuôn: báo lỗi, không đổi gì
    await R('r.apply(' + JSON.stringify(patchS) + ')');
    await sleep(100);
    const stateNow = await b.eval(`JSON.stringify(${HOST}.getState())`);
    const broken = JSON.parse(saved);
    broken.lo_trinh.so_ngay_nhap_tay = [1, 2];
    const loadedBad = await loadFile(JSON.stringify(broken), 'sai-khuon.json');
    check('nạp tệp có lo_trinh.so_ngay_nhap_tay sai độ dài: toast báo lỗi nêu đúng khoá', [/so_ngay_nhap_tay/.test(loadedBad.text), loadedBad.bad], [true, true]);
    check('nạp tệp sai khuôn: không đổi trạng thái nào', await b.eval(`JSON.stringify(${HOST}.getState())`), stateNow);

    // gỡ thẻ rồi gắn lại: trạng thái lộ trình được giữ (đường exportParams / importParams của thẻ)
    const keep = await R('r.inputs()');
    await b.eval(`(() => { const host = ${HOST}; const parent = host.parentNode; const next = host.nextSibling; parent.removeChild(host); parent.insertBefore(host, next); return true; })()`);
    await sleep(900);
    check('gỡ thẻ <lp-bao-gia> rồi gắn lại: mọi ô lộ trình còn nguyên', await R('r.inputs()'), keep);

    // ================================================================ 6. Về mặc định
    await b.eval(`(() => { const inp = __rm.of(${HOST}).price('KT'); Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(inp, '3000'); inp.dispatchEvent(new Event('input', { bubbles: true })); })()`);
    await sleep(500);
    await R('r.reset()');
    await sleep(200);
    s = await read();
    check('bấm Về mặc định của lộ trình: mọi ô trống, bước đứng trước mặc định, không còn ngày, tổng 0, không lỗi', [await R('r.inputs()'), s.rows.every((r) => r.start === null && r.end === null && r.daysEffective === null), s.total, s.finish, s.errors.length], [expectBlank, true, 0, null, 0]);
    check('Về mặc định của lộ trình không đụng đơn giá (KT vẫn 3000)', await R('r.price("KT").value'), '3000');
    await R('r.apply(' + JSON.stringify(patchS) + ')');
    await sleep(100);
    await b.eval('document.querySelector("lp-bao-gia .lpbg-prices .lpbg-btn").click()');
    await sleep(500);
    check('Về mặc định của bảng đơn giá không xoá lộ trình', (await R('r.inputs()'))['startDate'], '2027-01-04');

    // ================================================================ 7. không có lỗi chạy trên trang
    check('không có lỗi console / ngoại lệ trong suốt phiên thử', b.errors, []);
  } finally {
    await b.close();
  }
  const fails = results.filter((r) => !r.ok);
  console.log('\nTỔNG: ' + (fails.length === 0 ? results.length + '/' + results.length + ' PASS' : fails.length + ' FAIL / ' + results.length));
  console.log('ẢNH: ' + path.join(OUT, 'lo_trinh_kich_ban_c_trang.png').replace(/\\/g, '/'));
  process.exit(fails.length ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
