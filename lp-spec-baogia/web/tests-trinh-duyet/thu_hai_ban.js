'use strict';
const __SK = (process.env.SKILL_DIR || require('node:path').resolve(__dirname, '../..')).replace(/\\/g, '/');
const __OUT = process.env.OUT_DIR || require('node:path').join(require('node:os').tmpdir(), 'lpbg-web-thu');
require('node:fs').mkdirSync(__OUT, { recursive: true });
// Kiểm hai bản <lp-bao-gia> trên cùng một trang phải độc lập; kiểm mount()/destroy(), thẻ tạo động,
// dự án thêm mới (data/<mã>.js + ?du-an=<mã>), dữ liệu thiếu. Edge không đầu, mọi thứ chạy trên file://.
const path = require('node:path');
const fs = require('node:fs');
const { launch, sleep } = require('./cdp.js');

const REAL = 'D:/61.SetupAgent/.claude/skills/lp-spec-baogia';
const SKILL = __SK;
const Core = require(SKILL + '/web/core/bao-gia-core.js');
const project = require(SKILL + '/web/data/da1.js');
const OUT = __OUT;
const F = (n) => Core.formatVnd(n);

const results = [];
function check(name, actual, expected) {
  const ok = JSON.stringify(actual) === JSON.stringify(expected);
  results.push({ name, ok, actual, expected });
  console.log((ok ? 'PASS ' : 'FAIL ') + name + (ok ? '' : '\n   thực tế : ' + JSON.stringify(actual) + '\n   mong đợi: ' + JSON.stringify(expected)));
}

// bản sao thư mục web + một dự án thử, để kiểm đúng đường dẫn "thêm data/<mã>.js rồi mở index.html?du-an=<mã>"
function makeCopyWithDemoProject() {
  const dst = path.join(OUT, 'web_copy');
  fs.rmSync(dst, { recursive: true, force: true });
  fs.cpSync(SKILL + '/web', dst, { recursive: true });
  const demo = JSON.parse(JSON.stringify(project));
  demo.ma = 'demo2';
  demo.ten = 'DỰ ÁN THỬ HAI TẦNG';
  demo.dia_diem = 'Địa điểm thử';
  demo.tang = [
    { ten: 'Tầng hầm 1', khoi: 'Tầng hầm', nhom: 'Hầm 1', dt_tmdv: 0, dt_can_ho: 0, dt_pccc: 0, dt_san: 1000, can_a: 0, can_b: 0 },
    { ten: 'Tầng 1', khoi: 'Khối đế', nhom: 'Tầng 1', dt_tmdv: 400, dt_can_ho: 0, dt_pccc: 0, dt_san: 800, can_a: 0, can_b: 0 },
    { ten: 'Tầng 2', khoi: 'Khối tháp', nhom: 'Tầng 2, 3', dt_tmdv: 0, dt_can_ho: 0, dt_pccc: 0, dt_san: 600, can_a: 4, can_b: 3 },
    { ten: 'Tầng 3', khoi: 'Khối tháp', nhom: 'Tầng 2, 3', dt_tmdv: 0, dt_can_ho: 0, dt_pccc: 0, dt_san: 600, can_a: 4, can_b: 3 },
    { ten: 'Mái', khoi: 'Mái', nhom: 'Mái', dt_tmdv: 0, dt_can_ho: 0, dt_pccc: 0, dt_san: 100, can_a: 0, can_b: 0 }
  ];
  delete demo.ty_le_phong_kt; // tỷ lệ phòng kỹ thuật theo khu vực của DA1 (Hầm 1–3): dự án thử chỉ có một tầng hầm
  demo.don_gia.KT.gia_tri = 4000;
  const text = '// Dữ liệu dự án thử\n(function (g) {\n  var d = ' + JSON.stringify(demo, null, 2) + ';\n  g.LP_DU_AN = g.LP_DU_AN || {};\n  g.LP_DU_AN[d.ma] = d;\n})(typeof globalThis !== "undefined" ? globalThis : this);\n';
  fs.writeFileSync(path.join(dst, 'data', 'demo2.js'), text, 'utf8');
  return { dst, demo };
}

(async () => {
  const { dst, demo } = makeCopyWithDemoProject();
  const b = await launch({ port: 9342, profile: path.join(OUT, 'profile_b'), width: 1440, height: 1000 });
  try {
    // ---------------------------------------------------------------- hai bản cạnh nhau
    let pageFile = OUT.replace(/\\/g, '/') + '/hai_ban.html';
    if (SKILL !== REAL) {
      // chạy trên bản sao đã cố ý làm hỏng: sinh trang thử trỏ vào bản sao
      const html = fs.readFileSync(path.join(__dirname, 'hai_ban.html'), 'utf8').split(REAL).join(SKILL);
      pageFile = OUT.replace(/\\/g, '/') + '/hai_ban_mut.html';
      fs.writeFileSync(path.join(OUT, 'hai_ban_mut.html'), html, 'utf8');
    }
    await b.goto('file:///' + pageFile, 2200);
    await b.eval(`
      window.__h = {
        A: document.getElementById('ban-a'), B: document.getElementById('ban-b'),
        kpi: (h) => Array.from(h.querySelectorAll('.lpbg-kpi-num')).map(e => e.textContent),
        opt: (h) => Array.from(h.querySelectorAll('.lpbg-opt')).findIndex(e => e.classList.contains('lpbg-is-active')) + 1,
        priceInput: (h, code) => Array.from(h.querySelectorAll('.lpbg-prow')).find(r => { const c = r.querySelector('.lpbg-pcode'); return c && c.textContent === code; }).querySelector('input'),
        set: (el, v) => { Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, v); el.dispatchEvent(new Event('input', { bubbles: true })); },
        events: { A: [], B: [] }
      };
      __h.A.addEventListener('lpbg-change', (e) => __h.events.A.push(e.detail.reason));
      __h.B.addEventListener('lpbg-change', (e) => __h.events.B.push(e.detail.reason));
      'ok'`);
    check('cả hai thẻ đã dựng', await b.eval('[!!__h.A.querySelector(".lpbg-app"), !!__h.B.querySelector(".lpbg-app")]'), [true, true]);
    check('hai bản khởi đầu cùng PA1', await b.eval('[__h.opt(__h.A), __h.opt(__h.B)]'), [1, 1]);
    check('hai tay cầm khác nhau', await b.eval('__h.A.api !== __h.B.api && __h.A.api.store !== __h.B.api.store'), true);

    await b.eval('__h.A.querySelectorAll(".lpbg-opt")[1].click()');
    await sleep(900);
    check('đổi phương án ở bản A: A sang PA2', await b.eval('__h.opt(__h.A)'), 2);
    check('đổi phương án ở bản A: B vẫn PA1', await b.eval('__h.opt(__h.B)'), 1);
    check('KPI A = PA2, KPI B = PA1', [(await b.eval('__h.kpi(__h.A)'))[0], (await b.eval('__h.kpi(__h.B)'))[0]], [F(1041133000), F(1695467000)]);

    await b.eval('__h.set(__h.priceInput(__h.B, "KT"), "9999")');
    await sleep(900);
    const expB = Core.computeQuote(project, { KT: 9999 }, 1);
    check('gõ giá KT ở bản B: B đổi đúng theo lõi', (await b.eval('__h.kpi(__h.B)'))[0], F(expB.subtotal));
    check('gõ giá KT ở bản B: A không đổi', (await b.eval('__h.kpi(__h.A)'))[0], F(1041133000));
    check('ô KT của A vẫn 2500', await b.eval('__h.priceInput(__h.A, "KT").value'), '2500');
    check('ô KT của B là 9999', await b.eval('__h.priceInput(__h.B, "KT").value'), '9999');

    await b.eval('__h.set(__h.A.querySelector(".lpbg-range"), "50")');
    await b.eval('__h.A.querySelectorAll(".lpbg-seg-btn")[1].click()');
    await sleep(900);
    const payA = Core.computePayment(Core.computeQuote(project, {}, 2).total, Core.padSchedule(project.lich_thanh_toan, 6), 2, 0.5, {});
    const linesA = await b.eval('Array.from(__h.A.querySelectorAll(".lpbg-lline-val")).map(e => e.textContent)');
    const linesB = await b.eval('Array.from(__h.B.querySelectorAll(".lpbg-lline-val")).map(e => e.textContent)');
    check('kéo % thực hiện ở A: dòng (2) của A đúng lõi', linesA[1], F(payA.values[2]));
    check('kéo % thực hiện ở A: B vẫn thực hiện 0', linesB[1], '0');
    check('kỳ ở A = 2, ở B = 1', await b.eval('[__h.A.getState().period, __h.B.getState().period]'), [2, 1]);

    await b.eval('Array.from(__h.B.querySelectorAll(".lpbg-floor")).find(e => e.getAttribute("aria-label").startsWith("Tầng 20")).dispatchEvent(new MouseEvent("click", { bubbles: true }))');
    await sleep(500);
    check('chọn tầng ở B: B ghim Tầng 20', await b.eval('__h.B.querySelector(".lpbg-floor-panel .lpbg-finfo-title strong").textContent'), 'Tầng 20');
    check('chọn tầng ở B: A chưa ghim tầng nào', await b.eval('!!__h.A.querySelector(".lpbg-floor-panel .lpbg-finfo")'), false);

    check('sự kiện lpbg-change chỉ phát ở đúng thẻ phát sinh', await b.eval('({ A: __h.events.A, B: __h.events.B })'),
      { A: ['option', 'progress', 'period'], B: ['price'] });
    // chặn sự kiện từ B không "tràn" sang A: A không có 'prices'
    check('không id cố định nào trong cả hai thẻ', await b.eval('[__h.A.querySelectorAll("[id]").length, __h.B.querySelectorAll("[id]").length]'), [0, 0]);
    check('mọi class trong thẻ đều có tiền tố lpbg-', await b.eval(`(() => { const bad = new Set(); document.querySelectorAll('lp-bao-gia, lp-bao-gia *').forEach(e => { if (e.namespaceURI && e.className && typeof e.className !== 'string') { Array.from(e.classList).forEach(c => { if (!c.startsWith('lpbg-')) bad.add(c); }); } else if (e.classList) { Array.from(e.classList).forEach(c => { if (!c.startsWith('lpbg-')) bad.add(c); }); } }); return Array.from(bad); })()`), []);
    check('hai thẻ có vùng chứa riêng (container) và rộng xấp xỉ nhau', await b.eval('(() => { const a = __h.A.getBoundingClientRect().width, c = __h.B.getBoundingClientRect().width; return Math.abs(a - c) < 2 && a > 600; })()'), true);
    // T08: PKT, phát sinh (VO) và "đã thanh toán thực tế" cũng độc lập giữa hai bản
    await b.eval('__h.set(__h.priceInput(__h.B, "PKT"), "12000000")');
    await b.eval(`(() => { const r = Array.from(__h.A.querySelectorAll('.lpbg-vo .lpbg-vrow'))[1]; const ins = r.querySelectorAll('input'); __h.set(ins[0], 'Phát sinh bản A'); __h.set(ins[2], '100'); __h.set(ins[3], '100000'); __h.set(ins[4], '100'); })()`);
    await b.eval(`(() => { const rows = Array.from(__h.A.querySelectorAll('.lpbg-sched .lpbg-srow')); __h.set(rows[2].querySelectorAll('input')[3], '999000'); })()`);
    await sleep(900);
    const quoteB = Core.computeQuote(project, { KT: 9999, PKT: 12000000 }, 1);
    const quoteA = Core.computeQuote(project, {}, 2);
    check('PKT gõ ở bản B: B tăng đúng 23 gói, A không đổi', [(await b.eval('__h.kpi(__h.B)'))[0], (await b.eval('__h.kpi(__h.A)'))[0]], [F(quoteB.subtotal), F(quoteA.subtotal)]);
    check('VO gõ ở bản A: dòng (1) của A = báo giá + 10.000.000; dòng (1) của B không có VO', await b.eval('[Array.from(__h.A.querySelectorAll(".lpbg-lline-val"))[0].textContent, Array.from(__h.B.querySelectorAll(".lpbg-lline-val"))[0].textContent]'), [F(quoteA.total + 10000000), F(quoteB.total)]);
    check('trạng thái hai bản độc lập: đã thanh toán thực tế, VO, PKT', await b.eval('[__h.A.getState().paidActual[1], __h.B.getState().paidActual[1], __h.A.getState().variations[0].qty, __h.B.getState().variations[0].qty, __h.A.getState().prices.PKT, __h.B.getState().prices.PKT]'), [999000, null, 100, 0, 0, 12000000]);
    check('số đã thanh toán nhập ở bản A chỉ hiện ở A', await b.eval('[Array.from(__h.A.querySelectorAll(".lpbg-sched .lpbg-srow"))[2].querySelectorAll("input")[3].value, Array.from(__h.B.querySelectorAll(".lpbg-sched .lpbg-srow"))[2].querySelectorAll("input")[3].value]'), ['999000', '0']);
    // T26: mục E, dòng (7) và VAT độc lập giữa hai bản
    await b.eval(`(() => { const row = Array.from(__h.B.querySelectorAll('.lpbg-etab .lpbg-erow')).find(r => r.children[1] && r.children[1].textContent === 'Phạt tiến độ, chất lượng'); __h.set(row.querySelector('input'), '4000000'); })()`);
    await b.eval(`(() => { const f = Array.from(__h.A.querySelectorAll('.lpbg-extras .lpbg-field')).find(x => x.textContent.indexOf('Khấu trừ khác') >= 0); __h.set(f.querySelector('input'), '1500000'); })()`);
    await b.eval('__h.set(__h.priceInput(__h.A, "VAT"), "8")');
    await sleep(900);
    check('mục E ở bản B, dòng (7) và VAT ở bản A: trạng thái độc lập', await b.eval('[__h.B.getState().sectionE.penalty, __h.A.getState().sectionE.penalty, __h.A.getState().extras.otherDeduct, __h.B.getState().extras.otherDeduct, __h.A.getState().prices.VAT, __h.B.getState().prices.VAT]'), [4000000, 0, 1500000, 0, 0.08, 0]);
    check('bản A hiện thuế 8 %, bản B vẫn "Chờ chốt"', await b.eval('[__h.A.querySelectorAll(".lpbg-kpi-sub")[1].textContent, __h.B.querySelectorAll(".lpbg-kpi-sub")[2].textContent]'), ['Thuế suất 8 %', 'Chờ chốt: thuế suất đang 0 %']);
    const lineA = await b.eval('Array.from(__h.A.querySelectorAll(".lpbg-lline-val")).map(e => e.textContent)');
    const lineB = await b.eval('Array.from(__h.B.querySelectorAll(".lpbg-lline-val")).map(e => e.textContent)');
    check('dòng (7) ở A = 1.500.000, ở B = 0; mục E −4.000.000 chỉ ở B', [lineA[6], lineB[6], await b.eval('__h.B.getResult().payment.sectionE.net'), await b.eval('__h.A.getResult().payment.sectionE.net')], [F(1500000), '0', -4000000, 0]);
    await b.shot(path.join(OUT, 'hai_ban.png'), true);

    // ---------------------------------------------------------------- thẻ tạo động, nhận sự kiện khởi tạo
    const dyn = await b.eval(`(async () => {
      const got = [];
      const el = document.createElement('lp-bao-gia');
      el.setAttribute('du-an', 'da1');
      el.addEventListener('lpbg-change', (e) => got.push(e.detail.reason));
      document.body.appendChild(el);
      await new Promise(r => setTimeout(r, 400));
      const out = { got: got.slice(), hasApp: !!el.querySelector('.lpbg-app'), state: el.getState().option };
      el.setOption(3);
      await new Promise(r => setTimeout(r, 100));
      out.after = got.slice();
      // gỡ khỏi trang rồi gắn lại: trạng thái được giữ
      el.remove();
      const emptyAfterRemove = el.children.length;
      document.body.appendChild(el);
      await new Promise(r => setTimeout(r, 300));
      out.emptyAfterRemove = emptyAfterRemove;
      out.optionAfterReattach = el.getState().option;
      el.remove();
      return out;
    })()`);
    check('thẻ tạo động: nhận sự kiện lpbg-change khởi tạo (reason=mount)', dyn.got, ['mount']);
    check('thẻ tạo động: dựng xong và đọc được getState', [dyn.hasApp, dyn.state], [true, 1]);
    check('thẻ tạo động: setOption phát thêm sự kiện option', dyn.after, ['mount', 'option']);
    check('gỡ thẻ ra khỏi trang thì dọn sạch DOM, gắn lại thì giữ phương án', [dyn.emptyAfterRemove, dyn.optionAfterReattach], [0, 3]);

    // ---------------------------------------------------------------- mount() trên thẻ div thường + destroy
    const mt = await b.eval(`(async () => {
      const div = document.createElement('div');
      document.body.appendChild(div);
      const changes = [];
      const h = LPBaoGiaApp.mount(div, { project: LP_DU_AN.da1, prices: { KT: 3000 }, option: 2, onChange: (d) => changes.push(d.reason) });
      await new Promise(r => setTimeout(r, 300));
      const out = { cls: div.className, keys: Object.keys(h).sort(), opt: h.getState().option, kt: h.getState().prices.KT };
      out.total = h.getResult().quote.total;
      h.setPrices({ P: 5000 }); h.setOption(1); h.setPeriod(2);
      await new Promise(r => setTimeout(r, 100));
      out.changes = changes.slice();
      out.optAfter = h.getState().option;
      h.destroy();
      out.childrenAfterDestroy = div.children.length;
      out.classAfterDestroy = div.className;
      out.setAfterDestroy = h.setOption(2);
      h.destroy();
      div.remove();
      return out;
    })()`);
    check('mount(): trả tay cầm có đủ hàm', ['destroy', 'getResult', 'getState', 'setOption', 'setPeriod', 'setPrices'].every((k) => mt.keys.includes(k)), true);
    check('mount(): nhận prices/option khởi tạo', [mt.opt, mt.kt], [2, 3000]);
    check('mount(): total đúng lõi', Math.abs(mt.total - Core.computeQuote(project, { KT: 3000 }, 2).total) < 1, true);
    check('mount(): onChange nhận mount, prices, option, period', mt.changes, ['mount', 'prices', 'option', 'period']);
    check('destroy(): DOM sạch, bỏ class, gọi lại không lỗi, setter vô hiệu', [mt.childrenAfterDestroy, mt.classAfterDestroy, mt.setAfterDestroy], [0, '', false]);

    // ---------------------------------------------------------------- dữ liệu thiếu / sai
    const missing = await b.eval(`(async () => {
      const el = document.createElement('lp-bao-gia');
      el.setAttribute('du-an', 'khong-co-du-an-nay');
      document.body.appendChild(el);
      await new Promise(r => setTimeout(r, 800));
      const t = el.textContent;
      el.remove();
      const bad = document.createElement('lp-bao-gia');
      bad.setAttribute('du-an', '../x');
      document.body.appendChild(bad);
      await new Promise(r => setTimeout(r, 200));
      const t2 = bad.textContent;
      bad.remove();
      return [t, t2];
    })()`);
    check('mã dự án không có dữ liệu: báo lỗi rõ, không treo', /Không nạp được dữ liệu dự án "khong-co-du-an-nay"/.test(missing[0]), true);
    check('mã dự án có ký tự lạ bị từ chối (không chèn script theo đường dẫn tùy ý)', /không hợp lệ/.test(missing[1]), true);

    // ---------------------------------------------------------------- dự án mới: data/<mã>.js + ?du-an=<mã>
    await b.goto('file:///' + dst.replace(/\\/g, '/') + '/index.html?du-an=demo2', 2200);
    const demoQ = Core.computeQuote(demo, {}, 1);
    check('?du-an=demo2: tên dự án mới hiện trên tiêu đề', await b.eval('document.querySelector("lp-bao-gia .lpbg-title").textContent'), demo.ten);
    check('?du-an=demo2: KPI khớp lõi tính trên dữ liệu mới', await b.eval('document.querySelector("lp-bao-gia .lpbg-kpi-num").textContent'), F(demoQ.subtotal));
    check('?du-an=demo2: mặt cắt có đúng 5 tầng', await b.eval('document.querySelectorAll("lp-bao-gia .lpbg-floor").length'), 5);
    check('?du-an=demo2: đơn giá KT lấy từ dữ liệu mới (4000)', await b.eval('Array.from(document.querySelectorAll("lp-bao-gia .lpbg-prow")).find(r => r.querySelector(".lpbg-pcode").textContent === "KT").querySelector("input").value'), '4000');
    await b.shot(path.join(OUT, 'du_an_moi.png'), false);

    check('không có lỗi console / exception / tải tài nguyên ngoài các ca cố ý', b.errors.filter((e) => !/khong-co-du-an-nay/.test(e)), []);
  } finally {
    await b.close();
    fs.rmSync(dst, { recursive: true, force: true });
  }
  const bad = results.filter((r) => !r.ok);
  console.log('\nTỔNG: ' + (results.length - bad.length) + '/' + results.length + ' PASS');
  fs.writeFileSync(path.join(OUT, 'ket_qua_hai_ban.json'), JSON.stringify(results, null, 2));
  process.exit(bad.length ? 1 : 0);
})().catch((e) => { console.error('LỖI KHI CHẠY:', e); process.exit(2); });
