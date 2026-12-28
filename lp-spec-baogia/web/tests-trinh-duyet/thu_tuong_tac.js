'use strict';
const __SK = (process.env.SKILL_DIR || require('node:path').resolve(__dirname, '../..')).replace(/\\/g, '/');
const __OUT = process.env.OUT_DIR || require('node:path').join(require('node:os').tmpdir(), 'lpbg-web-thu');
require('node:fs').mkdirSync(__OUT, { recursive: true });
// Kiểm giao diện THẬT bằng Edge không đầu: bấm, gõ, kéo rồi so chữ trên màn hình với lõi.
const path = require('node:path');
const fs = require('node:fs');
const { launch, sleep } = require('./cdp.js');

const SKILL = __SK;
const Core = require(SKILL + '/web/core/bao-gia-core.js');
const project = require(SKILL + '/web/data/da1.js');
const URL = 'file:///' + SKILL + '/web/index.html';
const OUT = __OUT;

const results = [];
function check(name, actual, expected) {
  const ok = JSON.stringify(actual) === JSON.stringify(expected);
  results.push({ name, ok, actual, expected });
  console.log((ok ? 'PASS ' : 'FAIL ') + name + (ok ? '' : '\n   thực tế : ' + JSON.stringify(actual) + '\n   mong đợi: ' + JSON.stringify(expected)));
}

const F = (n) => Core.formatVnd(n);

(async () => {
  const b = await launch({ port: 9341, profile: path.join(OUT, 'profile_a'), width: 1440, height: 1000 });
  try {
    await b.goto(URL, 2000);
    const H = `
      window.__t = {
        host: () => document.querySelector('lp-bao-gia'),
        kpi: () => Array.from(document.querySelectorAll('lp-bao-gia .lpbg-kpi-num')).map(e => e.textContent),
        cmp: () => Array.from(document.querySelectorAll('lp-bao-gia .lpbg-cmp-num')).map(e => e.textContent),
        optActive: () => Array.from(document.querySelectorAll('lp-bao-gia .lpbg-opt')).findIndex(e => e.classList.contains('lpbg-is-active')) + 1,
        setInput: (el, v) => { Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, v); el.dispatchEvent(new Event('input', { bubbles: true })); },
        price: (code) => Array.from(document.querySelectorAll('lp-bao-gia .lpbg-prow')).find(r => { const c = r.querySelector('.lpbg-pcode'); return c && c.textContent === code; }),
        lines: () => Array.from(document.querySelectorAll('lp-bao-gia .lpbg-lline-val')).map(e => e.textContent),
        checks: () => Array.from(document.querySelectorAll('lp-bao-gia .lpbg-check-text')).map(e => e.textContent),
        checkCls: () => Array.from(document.querySelectorAll('lp-bao-gia .lpbg-check')).map(e => e.className)
      };
      'ok'`;
    await b.eval(H);

    // 1. trạng thái đầu
    check('thẻ <lp-bao-gia> đã dựng', await b.eval('!!document.querySelector("lp-bao-gia .lpbg-app")'), true);
    check('logo nạp được (kích thước thật > 0)', await b.eval('(() => { const i = document.querySelector("lp-bao-gia .lpbg-logo"); return i.complete && i.naturalWidth > 0; })()'), true);
    check('KPI mặc định PA1', (await b.eval('__t.kpi()'))[0], F(1695467000));
    check('VAT 0 %: "Chờ chốt: thuế suất đang 0 %" hiện cạnh tổng sau thuế (màu cảnh báo) và ở khu thanh toán', await b.eval('(() => { const sub = document.querySelectorAll("lp-bao-gia .lpbg-kpi-sub")[2]; return [sub.textContent, sub.classList.contains("lpbg-is-pending"), document.querySelector("lp-bao-gia .lpbg-pending").textContent]; })()'), ['Chờ chốt: thuế suất đang 0 %', true, 'Chờ chốt: thuế suất đang 0 %']);
    check('mặc định không có cảnh báo LỆCH nào', await b.eval('document.querySelector("lp-bao-gia .lpbg-warn").textContent'), '');
    check('so sánh 3 phương án mặc định', await b.eval('__t.cmp()'), [F(1695467000), F(1041133000), F(1277346000)]);

    // 2. đổi phương án bằng bấm nút
    await b.eval('document.querySelectorAll("lp-bao-gia .lpbg-opt")[1].click()');
    await sleep(900);
    check('bấm PA2: nút PA2 đang chọn', await b.eval('__t.optActive()'), 2);
    check('bấm PA2: KPI trước thuế', (await b.eval('__t.kpi()'))[0], F(1041133000));
    check('bấm PA2: mô tả đổi theo', await b.eval('document.querySelector("lp-bao-gia .lpbg-opt-desc").textContent'), project.phuong_an[1].mo_ta);
    await b.shot(path.join(OUT, 'b1_pa2.png'), false);

    // 3. gõ đơn giá KT = 3000, P = 5000
    await b.eval('__t.setInput(__t.price("KT").querySelector("input"), "3000")');
    await b.eval('__t.setInput(__t.price("P").querySelector("input"), "5000")');
    await b.eval('__t.setInput(__t.price("P_HAM").querySelector("input"), "5000")'); // mốc 22/12: một đơn giá cho mọi khối, nên P và P_HAM cùng đổi
    await sleep(900);
    check('KT 3000 + P 5000: KPI PA2', (await b.eval('__t.kpi()'))[0], F(1146439000));
    check('KT 3000 + P 5000: so sánh cả ba', await b.eval('__t.cmp()'), [F(1808174000), F(1146439000), F(1390053000)]);
    check('ô KT đánh dấu đã đổi', await b.eval('__t.price("KT").classList.contains("lpbg-is-changed")'), true);
    check('cộng 4 hệ cơ điện đổi thành 14.000', await b.eval('document.querySelector("lp-bao-gia .lpbg-derived .lpbg-sumval").textContent'), '14.000');
    check('MEP_CHOT = 13.000 trong dữ liệu: P = 5.000 làm tổng 4 hệ lệch → ghi chú đỏ và cảnh báo của lõi hiện ở trang', await b.eval('[document.querySelector("lp-bao-gia .lpbg-derived .lpbg-pmeta").textContent, document.querySelector("lp-bao-gia .lpbg-derived .lpbg-pmeta").classList.contains("lpbg-is-bad"), /MEP_CHOT/.test(document.querySelector("lp-bao-gia .lpbg-warn").textContent)]'), ['LỆCH số đã chốt 13.000: 1.000', true, true]);

    // 4. VAT 8 %, đổi sang PA3
    await b.eval('__t.setInput(__t.price("VAT").querySelector("input"), "8")');
    await b.eval('document.querySelectorAll("lp-bao-gia .lpbg-opt")[2].click()');
    await sleep(900);
    const expPa3 = Core.computeQuote(project, { KT: 3000, P: 5000, P_HAM: 5000, VAT: 0.08 }, 3);
    const kpi3 = await b.eval('__t.kpi()');
    check('VAT 8 % PA3: trước thuế', kpi3[0], F(expPa3.subtotal));
    check('VAT 8 % PA3: thuế', kpi3[1], F(expPa3.vat));
    check('VAT 8 % PA3: sau thuế', kpi3[2], F(expPa3.total));
    check('VAT 8 % PA3: đ/m²', kpi3[3], F(expPa3.perM2));
    check('VAT 8 %: hết "Chờ chốt" cạnh tổng sau thuế và ở khu thanh toán', await b.eval('[document.querySelectorAll("lp-bao-gia .lpbg-kpi-sub")[2].textContent, document.querySelector("lp-bao-gia .lpbg-pending").textContent]'), ['Giá trị hợp đồng gốc để lập thanh toán', '']);
    check('VAT hiển thị trong bảng chi tiết', await b.eval('Array.from(document.querySelectorAll("lp-bao-gia .lpbg-foot .lpbg-td")).map(e=>e.textContent).filter(t=>/THUẾ GTGT/.test(t))[0]'), 'THUẾ GTGT 8 %');

    // 4b. gõ thật "1" vào ô VAT: ba nơi hiển thị thuế suất phải cùng là 1 %
    await b.eval('__t.setInput(__t.price("VAT").querySelector("input"), "1")');
    await sleep(900);
    const expOne = Core.computeQuote(project, { KT: 3000, P: 5000, P_HAM: 5000, VAT: 0.01 }, 3);
    const three = await b.eval(`({
      hint: __t.price('VAT').querySelector('.lpbg-phint').textContent,
      card: document.querySelectorAll('lp-bao-gia .lpbg-kpi-sub')[1].textContent,
      foot: Array.from(document.querySelectorAll('lp-bao-gia .lpbg-foot .lpbg-td')).map(e => e.textContent).filter(t => /THUẾ GTGT/.test(t))[0],
      stateVat: document.querySelector('lp-bao-gia').getState().prices.VAT,
      kpiVat: __t.kpi()[1], kpiTotal: __t.kpi()[2]
    })`);
    check('gõ 1 vào ô VAT: chú dưới ô = "= 1 %"', three.hint, '= 1 %');
    check('gõ 1 vào ô VAT: thẻ số = "Thuế suất 1 %"', three.card, 'Thuế suất 1 %');
    check('gõ 1 vào ô VAT: chân bảng = "THUẾ GTGT 1 %"', three.foot, 'THUẾ GTGT 1 %');
    check('gõ 1 vào ô VAT: kho lưu tỷ lệ 0,01 (không phải 1)', three.stateVat, 0.01);
    check('gõ 1 vào ô VAT: số thuế và tổng đúng lõi (1 %)', [three.kpiVat, three.kpiTotal], [F(expOne.vat), F(expOne.total)]);
    // gõ ngoài 0–VAT_MAX (20 %) / rỗng / âm: chặn, thông báo tại chỗ (chữ của lõi), số không đổi
    for (const bad of [['150', 'LỆCH: thuế suất ngoài 0–20 %'], ['25', 'LỆCH: thuế suất ngoài 0–20 %'], ['-5', 'LỆCH: thuế suất ngoài 0–20 %'], ['', 'Nhập một số.']]) {
      await b.eval('__t.setInput(__t.price("VAT").querySelector("input"), ' + JSON.stringify(bad[0]) + ')');
      await sleep(250);
      const st = await b.eval(`({
        msg: __t.price('VAT').querySelector('.lpbg-field-msg').textContent,
        invalid: __t.price('VAT').querySelector('input').getAttribute('aria-invalid'),
        cls: __t.price('VAT').querySelector('input').className.includes('lpbg-input-bad'),
        stateVat: document.querySelector('lp-bao-gia').getState().prices.VAT,
        card: document.querySelectorAll('lp-bao-gia .lpbg-kpi-sub')[1].textContent
      })`);
      check('gõ "' + bad[0] + '" vào ô VAT: thông báo tại chỗ', st.msg, bad[1]);
      check('gõ "' + bad[0] + '" vào ô VAT: ô đánh dấu sai và kho/thẻ số vẫn 1 %', [st.invalid, st.cls, st.stateVat, st.card], ['true', true, 0.01, 'Thuế suất 1 %']);
    }
    await b.eval('(() => { const i = __t.price("VAT").querySelector("input"); i.dispatchEvent(new Event("change", { bubbles: true })); })()');
    await sleep(250);
    check('rời ô VAT đang sai: ô trả về 1 và thông báo biến mất', await b.eval('[__t.price("VAT").querySelector("input").value, __t.price("VAT").querySelector(".lpbg-field-msg").textContent]'), ['1', '']);
    // K_THUE cũng nhập theo %
    await b.eval('document.querySelectorAll("lp-bao-gia .lpbg-opt")[1].click()');
    await b.eval('__t.setInput(__t.price("K_THUE").querySelector("input"), "40")');
    await sleep(900);
    const expK = Core.computeQuote(project, { KT: 3000, P: 5000, P_HAM: 5000, VAT: 0.01, K_THUE: 0.4 }, 2);
    check('K_THUE gõ 40 (%): kho lưu 0,4, ô vẫn hiện 40', await b.eval('[document.querySelector("lp-bao-gia").getState().prices.K_THUE, __t.price("K_THUE").querySelector("input").value, __t.price("K_THUE").querySelector(".lpbg-punit").textContent]'), [0.4, '40', '%']);
    check('K_THUE gõ 40 (%): tổng PA2 đúng lõi', (await b.eval('__t.kpi()'))[0], F(expK.subtotal));
    await b.eval('__t.setInput(__t.price("K_THUE").querySelector("input"), "150")');
    await sleep(200);
    check('K_THUE gõ 150: bị chặn kèm thông báo', await b.eval('[__t.price("K_THUE").querySelector(".lpbg-field-msg").textContent, document.querySelector("lp-bao-gia").getState().prices.K_THUE]'), ['Nhập từ 0 đến 100 %.', 0.4]);
    await b.eval('document.querySelectorAll("lp-bao-gia .lpbg-opt")[2].click()');
    await sleep(500);

    // 5. Về mặc định
    await b.eval('document.querySelector("lp-bao-gia .lpbg-prices .lpbg-btn").click()');
    await sleep(900);
    check('Về mặc định: PA3 trước thuế', (await b.eval('__t.kpi()'))[0], F(1277346000));
    check('Về mặc định: tổng 4 hệ khớp số đã chốt 13.000, hết cảnh báo', await b.eval('[document.querySelector("lp-bao-gia .lpbg-derived .lpbg-pmeta").textContent, document.querySelector("lp-bao-gia .lpbg-warn").textContent]'), ['Khớp số đã chốt (13.000)', '']);
    check('Về mặc định: ô KT trả về 2500', await b.eval('__t.price("KT").querySelector("input").value'), '2500');
    check('Về mặc định: ô VAT hiện 0 (không để trống)', await b.eval('__t.price("VAT").querySelector("input").value'), '0');

    // 5b. giá mặc định, PA3: gõ 8 vào ô VAT → tổng sau thuế = mốc 1.379.533.680
    await b.eval('__t.setInput(__t.price("VAT").querySelector("input"), "8")');
    await sleep(900);
    const k8 = await b.eval('__t.kpi()');
    check('gõ 8 vào ô VAT (giá mặc định, PA3): tổng sau thuế = 1.379.533.680', k8[2], '1.379.533.680');
    check('gõ 8 vào ô VAT: thuế = 102.187.680 và ba nơi hiển thị 8 %', [k8[1], await b.eval('__t.price("VAT").querySelector(".lpbg-phint").textContent'), await b.eval('document.querySelectorAll("lp-bao-gia .lpbg-kpi-sub")[1].textContent')], ['102.187.680', '= 8 %', 'Thuế suất 8 %']);
    await b.eval('document.querySelector("lp-bao-gia .lpbg-prices .lpbg-btn").click()');
    await sleep(900);
    check('Về mặc định lần nữa: VAT về 0', (await b.eval('__t.kpi()'))[1], '0');

    // 5c. Kiểm đơn giá bắt buộc: trống / 0 / âm phải hiện cảnh báo ngay cạnh tổng, không im lặng ra tổng thấp
    await b.eval('__t.setInput(__t.price("KT").querySelector("input"), "")');
    await sleep(300);
    check('KT để trống: ô báo lỗi, tổng giữ giá trị hợp lệ cuối, cảnh báo LỆCH hiện cạnh tổng', await b.eval('[__t.price("KT").querySelector(".lpbg-field-msg").textContent, __t.kpi()[0], document.querySelector("lp-bao-gia .lpbg-warn").textContent]'),
      ['Nhập một số.', F(1277346000), 'LỆCH: có đơn giá bắt buộc trống, bằng 0 hoặc âm (ô đang nhập sai; tổng bên trên vẫn tính theo giá trị hợp lệ cuối).']);
    await b.eval('__t.setInput(__t.price("KT").querySelector("input"), "-1")');
    await sleep(300);
    check('KT âm: bị chặn kèm thông báo và cảnh báo LỆCH cạnh tổng', await b.eval('[__t.price("KT").querySelector(".lpbg-field-msg").textContent, /LỆCH: có đơn giá bắt buộc trống, bằng 0 hoặc âm/.test(document.querySelector("lp-bao-gia .lpbg-warn").textContent)]'), ['Không được nhập số âm.', true]);
    await b.eval('__t.setInput(__t.price("KT").querySelector("input"), "0")');
    await sleep(900);
    const kt0 = Core.computeQuote(project, { KT: 0 }, 3);
    check('KT = 0: lõi tính, tổng tụt đúng và có cảnh báo LỆCH của lõi cạnh tổng', await b.eval('[__t.kpi()[0], document.querySelector("lp-bao-gia .lpbg-warn").textContent]'), [F(kt0.subtotal), kt0.warnings.join('')]);
    await b.eval('__t.setInput(__t.price("KT").querySelector("input"), "2500")');
    await sleep(900);
    check('KT trả về 2.500: hết cảnh báo, tổng về mặc định', await b.eval('[__t.kpi()[0], document.querySelector("lp-bao-gia .lpbg-warn").textContent]'), [F(1277346000), '']);
    await b.eval('__t.setInput(__t.price("KT").querySelector("input"), "")');
    await b.eval('__t.price("KT").querySelector("input").dispatchEvent(new Event("change", { bubbles: true }))');
    await sleep(300);
    check('rời ô KT đang trống: ô trả về 2500 và cảnh báo biến mất', await b.eval('[__t.price("KT").querySelector("input").value, document.querySelector("lp-bao-gia .lpbg-warn").textContent]'), ['2500', '']);

    // 5d. VAT_MAX là tham số: VAT luôn bị kiểm với VAT_MAX hiện hành
    check('ô VAT_MAX có trong nhóm Thuế, nhập theo %, mặc định 20', await b.eval('[!!__t.price("VAT_MAX"), __t.price("VAT_MAX").querySelector("input").value, __t.price("VAT_MAX").querySelector(".lpbg-punit").textContent, __t.price("VAT").querySelector("input").getAttribute("max")]'), [true, '20', '%', '20']);
    await b.eval('__t.setInput(__t.price("VAT").querySelector("input"), "8")');
    await b.eval('__t.setInput(__t.price("VAT_MAX").querySelector("input"), "5")');
    await sleep(300);
    check('hạ VAT_MAX xuống 5 % khi VAT đang 8 %: bị chặn, báo "LỆCH: thuế suất ngoài 0–5 %", kho giữ 20 %', await b.eval('[__t.price("VAT_MAX").querySelector(".lpbg-field-msg").textContent.indexOf("LỆCH: thuế suất ngoài 0–5 %") >= 0, document.querySelector("lp-bao-gia").getState().prices.VAT_MAX]'), [true, 0.2]);
    await b.eval('__t.setInput(__t.price("VAT_MAX").querySelector("input"), "30")');
    await b.eval('__t.setInput(__t.price("VAT").querySelector("input"), "25")');
    await sleep(900);
    check('VAT_MAX 30 %: gõ VAT 25 % được nhận, kho lưu 0,25 và ô VAT cho gõ tới 30', await b.eval('[document.querySelector("lp-bao-gia").getState().prices.VAT, document.querySelector("lp-bao-gia").getState().prices.VAT_MAX, __t.price("VAT").querySelector("input").getAttribute("max")]'), [0.25, 0.3, '30']);
    await b.eval('document.querySelector("lp-bao-gia .lpbg-prices .lpbg-btn").click()');
    await sleep(700);
    check('Về mặc định: VAT 0, VAT_MAX 20 %, hiện lại "Chờ chốt"', await b.eval('[document.querySelector("lp-bao-gia").getState().prices.VAT, document.querySelector("lp-bao-gia").getState().prices.VAT_MAX, document.querySelectorAll("lp-bao-gia .lpbg-kpi-sub")[2].textContent]'), [0, 0.2, 'Chờ chốt: thuế suất đang 0 %']);

    // 6. nhãn trạng thái
    const nGiaDinh = Object.values(project.don_gia).filter((d) => d.trang_thai === 'GIẢ ĐỊNH').length;
    check('nhãn GIẢ ĐỊNH có chữ, đủ số ô giả định trong dữ liệu', await b.eval('Array.from(document.querySelectorAll("lp-bao-gia .lpbg-badge")).filter(e => e.textContent === "GIẢ ĐỊNH").length'), nGiaDinh);
    check('nhãn Chờ chốt có chữ', await b.eval('Array.from(document.querySelectorAll("lp-bao-gia .lpbg-badge")).filter(e => e.textContent === "Chờ chốt").length'), 1);

    const badges = await b.eval(`(() => { const o = {}; document.querySelectorAll('lp-bao-gia .lpbg-prow').forEach(r => { const c = r.querySelector('.lpbg-pcode'); const g = r.querySelector('.lpbg-badge'); if (c && g) o[c.textContent] = [g.textContent, g.getAttribute('data-kind')]; }); return o; })()`);
    check('nhãn trạng thái hiện đúng chữ trong dữ liệu (KT, P, LOAI_CAN, TD, VAT)', [badges.KT[0], badges.P[0], badges.LOAI_CAN[0], badges.TD[0], badges.VAT[0]].join(' | '),
      ['KT', 'P', 'LOAI_CAN', 'TD', 'VAT'].map((c) => project.don_gia[c].trang_thai).join(' | '));
    check('màu nhãn: Suy từ… = inferred, Đo từ hồ sơ = known, GIẢ ĐỊNH = assumed, Chờ chốt = pending', [badges.P[1], badges.LOAI_CAN[1], badges.TD[1], badges.VAT[1]], ['inferred', 'known', 'assumed', 'pending']);
    check('ô VAT nhập theo %, đơn vị hiện %', await b.eval('__t.price("VAT").querySelector(".lpbg-punit").textContent'), '%');
    const secNames = await b.eval('Array.from(document.querySelectorAll("lp-bao-gia .lpbg-sec-head")).map(h => h.querySelectorAll(".lpbg-td")[1].textContent)');
    check('tên các mục (A–G) lấy từ ten_muc của dữ liệu', secNames, project.muc.map((m) => project.ten_muc[m.ma]));
    check('dữ liệu DA1 có 7 mục, mục cuối là mục gói', [project.muc.length, project.muc[project.muc.length - 1].loai], [7, 'goi']);
    check('nút kỳ 4, 5, 6 bị vô hiệu (lịch chỉ có 3 đợt), kỳ 1-3 dùng được', await b.eval('Array.from(document.querySelectorAll("lp-bao-gia .lpbg-seg-btn")).map(x => x.disabled)'), [false, false, false, true, true, true]);

    // 7. thanh toán: PA3 kỳ 1 mặc định (10) = 383.203.800
    const lines0 = await b.eval('__t.lines()');
    check('thanh toán PA3 kỳ 1: dòng (10)', lines0[9], F(383203800));
    // PA2, kỳ 2, 100 %
    await b.eval('document.querySelectorAll("lp-bao-gia .lpbg-opt")[1].click()');
    await b.eval('document.querySelectorAll("lp-bao-gia .lpbg-seg-btn")[1].click()');
    await b.eval('(() => { const r = document.querySelector("lp-bao-gia .lpbg-range"); __t.setInput(r, "100"); })()');
    await sleep(1000);
    const lines2 = await b.eval('__t.lines()');
    check('PA2 kỳ 2 100 %: (3)', lines2[2], F(624679800));
    check('PA2 kỳ 2 100 %: (5)', lines2[4], F(312339900));
    check('PA2 kỳ 2 100 %: (8)', lines2[7], F(937019700));
    check('PA2 kỳ 2 100 %: (9)', lines2[8], F(312339900));
    check('PA2 kỳ 2 100 %: (10)', lines2[9], F(624679800));
    check('Kiểm 1, 2, 4, 5, 6 đều đạt (PA2 kỳ 2, 100 %)', await b.eval('__t.checks()'), ['Đủ 100 %', 'Đạt điều kiện thanh toán', 'Khớp giá trị hợp đồng', 'Hợp lệ', 'Hợp lệ']);
    // PA3 kỳ 2, 0 %
    await b.eval('document.querySelectorAll("lp-bao-gia .lpbg-opt")[2].click()');
    await b.eval('__t.setInput(document.querySelector("lp-bao-gia .lpbg-range"), "0")');
    await sleep(1000);
    const lines3 = await b.eval('__t.lines()');
    check('PA3 kỳ 2 0 %: (3)=0', lines3[2], '0');
    check('PA3 kỳ 2 0 %: (10)=0', lines3[9], '0');
    check('PA3 kỳ 2 0 %: Kiểm 2 CHƯA ĐẠT', (await b.eval('__t.checks()'))[1], 'CHƯA ĐẠT: thực hiện thấp hơn mốc');
    check('Kiểm 2 chuyển sang màu cảnh báo (lpbg-is-bad)', (await b.eval('__t.checkCls()'))[1].includes('lpbg-is-bad'), true);
    await b.shot(path.join(OUT, 'b2_kiem2_bad.png'), false);
    // PA1, kỳ 3, 100 %, khấu trừ 5.000.000, lịch 30/60/5
    await b.eval('document.querySelectorAll("lp-bao-gia .lpbg-opt")[0].click()');
    await b.eval('document.querySelectorAll("lp-bao-gia .lpbg-seg-btn")[2].click()');
    await b.eval('__t.setInput(document.querySelector("lp-bao-gia .lpbg-range"), "100")');
    await b.eval('(() => { const inputs = document.querySelectorAll("lp-bao-gia .lpbg-extras .lpbg-input"); __t.setInput(inputs[3], "5000000"); })()');
    await b.eval('(() => { const row = document.querySelectorAll("lp-bao-gia .lpbg-sched .lpbg-srow")[3]; const ins = row.querySelectorAll("input"); __t.setInput(ins[2], "5"); })()');
    await sleep(1000);
    const lines1 = await b.eval('__t.lines()');
    check('PA1 kỳ 3 100 % khấu trừ 5 triệu, 30/60/5: (10)', lines1[9], F(79773350));
    check('Kiểm 1 CHƯA ĐỦ 100 %', (await b.eval('__t.checks()'))[0], 'CHƯA ĐỦ 100 %');
    check('dòng (10) có lớp nổi bật lpbg-is-final', await b.eval('!!document.querySelector("lp-bao-gia .lpbg-lline.lpbg-is-final")'), true);
    // trả lịch về mặc định bằng nạp lại sau
    await b.shot(path.join(OUT, 'b3_pa1_ky3.png'), false);

    // 8. mặt cắt toà nhà
    check('mặt cắt có đúng 31 tầng', await b.eval('document.querySelectorAll("lp-bao-gia .lpbg-floor").length'), 31);
    const widths = await b.eval('Array.from(document.querySelectorAll("lp-bao-gia .lpbg-bar")).map(e => parseFloat(e.getAttribute("width")))');
    const areas = await b.eval('Array.from(document.querySelectorAll("lp-bao-gia .lpbg-floor")).map(e => e.getAttribute("aria-label"))');
    check('bề rộng tỷ lệ với m²: hầm 5.450 rộng nhất, mái 234 hẹp nhất', [Math.max(...widths) === widths[widths.length - 1] || Math.max(...widths) === widths[widths.length - 2], Math.min(...widths) === widths[0]], [true, true]);
    check('nhãn tầng đầu = Tầng kỹ thuật mái', areas[0].startsWith('Tầng kỹ thuật mái'), true);
    const fills = await b.eval('(() => { const m = {}; document.querySelectorAll("lp-bao-gia .lpbg-floor").forEach(g => { m[g.getAttribute("aria-label").split(",")[0]] = g.querySelector(".lpbg-bar").getAttribute("fill"); }); return m; })()');
    check('tầng 15, 18, 19, 22 cùng một sắc độ', new Set([fills['Tầng 15'], fills['Tầng 18'], fills['Tầng 19'], fills['Tầng 22']]).size, 1);
    check('tầng 14 khác nhóm 15 thì khác sắc độ', fills['Tầng 14'] !== fills['Tầng 15'], true);

    // rê chuột -> tooltip
    await b.eval(`(() => { const g = Array.from(document.querySelectorAll('lp-bao-gia .lpbg-floor')).find(e => e.getAttribute('aria-label').startsWith('Tầng 15,')); const r = g.getBoundingClientRect(); g.dispatchEvent(new PointerEvent('pointerenter', { bubbles: false, clientX: r.left + 200, clientY: r.top + 5 })); })()`);
    await sleep(300);
    const tip = await b.eval('(() => { const t = document.querySelector("lp-bao-gia .lpbg-tip"); return { shown: t.style.display, text: t.textContent }; })()');
    check('tooltip hiện khi rê chuột', tip.shown, 'block');
    const f15 = Core.computeFloorBreakdown(project, {}, 1).find((x) => x.name === 'Tầng 15');
    check('tooltip có tên tầng, nhóm, m², số căn', [/Tầng 15/.test(tip.text), /Tầng 15, 18, 19, 22/.test(tip.text), /2\.000 m²/.test(tip.text), /Tháp A 8 · Tháp B 6/.test(tip.text)], [true, true, true, true]);
    check('tooltip có tiền Kiến trúc đúng với lõi', tip.text.includes(F(f15.parts.KT) + ' đ'), true);
    check('tooltip PA1 có dòng Xử lý xung đột', /Xử lý xung đột/.test(tip.text), true);
    await b.eval(`document.querySelector('lp-bao-gia .lpbg-floor').dispatchEvent(new PointerEvent('pointerleave'))`);
    // bấm chọn tầng
    await b.eval(`Array.from(document.querySelectorAll('lp-bao-gia .lpbg-floor')).find(e => e.getAttribute('aria-label').startsWith('Tầng 15,')).dispatchEvent(new MouseEvent('click', { bubbles: true }))`);
    await sleep(700);
    check('bấm tầng: panel ghim hiện tên tầng', await b.eval('document.querySelector("lp-bao-gia .lpbg-floor-panel .lpbg-finfo-title strong").textContent'), 'Tầng 15');
    const opac = await b.eval(`(() => { const o = {}; document.querySelectorAll('lp-bao-gia .lpbg-floor').forEach(g => { o[g.getAttribute('aria-label').split(',')[0]] = parseFloat(g.querySelector('.lpbg-bar').style.opacity || '1'); }); return o; })()`);
    check('tầng cùng nhóm sáng, tầng khác mờ đi', [opac['Tầng 15'] === 1, opac['Tầng 18'] > 0.8, opac['Tầng 9'] < 0.5], [true, true, true]);
    // đổi phương án -> tiền tầng đổi
    await b.eval('document.querySelectorAll("lp-bao-gia .lpbg-opt")[2].click()');
    await sleep(700);
    const panel3 = await b.eval('document.querySelector("lp-bao-gia .lpbg-floor-panel").textContent');
    check('đổi sang PA3: panel không còn dòng Xử lý xung đột', /Xử lý xung đột/.test(panel3), false);
    await b.shot(path.join(OUT, 'b4_tang15.png'), false);

    // 9. bảng chi tiết mở/đóng
    await b.eval('document.querySelectorAll("lp-bao-gia .lpbg-opt")[0].click()');
    await sleep(500);
    const secD = await b.eval('(() => { const h = Array.from(document.querySelectorAll("lp-bao-gia .lpbg-sec-head")).find(e => e.querySelector(".lpbg-td").textContent === "D"); h.click(); return true; })()');
    await sleep(700);
    const openState = await b.eval('(() => { const h = Array.from(document.querySelectorAll("lp-bao-gia .lpbg-sec-head")).find(e => e.querySelector(".lpbg-td").textContent === "D"); const body = h.nextElementSibling; return { exp: h.getAttribute("aria-expanded"), disp: body.style.display, blocks: body.querySelectorAll(".lpbg-blk").length }; })()');
    check('bấm mục D: mở ra 13 khối', [openState.exp, openState.disp, openState.blocks], ['true', '', 13]);
    // mở một khối tới từng dòng
    await b.eval('(() => { const h = Array.from(document.querySelectorAll("lp-bao-gia .lpbg-sec-head")).find(e => e.querySelector(".lpbg-td").textContent === "D"); h.nextElementSibling.querySelector(".lpbg-blk-head").click(); })()');
    await sleep(700);
    const rowsInfo = await b.eval(`(() => { const h = Array.from(document.querySelectorAll('lp-bao-gia .lpbg-sec-head')).find(e => e.querySelector('.lpbg-td').textContent === 'D'); const blk = h.nextElementSibling.querySelector('.lpbg-blk'); const rows = Array.from(blk.querySelectorAll('.lpbg-row')); return { n: rows.length, first: Array.from(rows[0].querySelectorAll('.lpbg-td')).map(e => e.textContent), head: Array.from(blk.querySelector('.lpbg-blk-head').querySelectorAll('.lpbg-td')).map(e => e.textContent) }; })()`);
    const q1 = Core.computeQuote(project, {}, 1);
    const blkD0 = q1.sections[3].blocks[0];
    check('khối đầu mục D mở ra 7 dòng (4 hệ + XD + CB + phòng kỹ thuật)', rowsInfo.n, 7);
    check('dòng đầu: tên, ĐVT, SL, đơn giá, %, thành tiền khớp lõi', [rowsInfo.first[1].startsWith('Layout - Plumbing modeling'), rowsInfo.first[3], rowsInfo.first[4], rowsInfo.first[5], rowsInfo.first[6], rowsInfo.first[7]],
      [true, 'm²', Core.formatNumber(blkD0.rows[0].qty, 0), F(blkD0.rows[0].price), '100 %', F(blkD0.rows[0].total)]);
    check('tiêu đề khối khớp tổng khối của lõi', rowsInfo.head[7], F(blkD0.total));
    check('tổng mục D hiển thị khớp lõi', await b.eval('(() => { const h = Array.from(document.querySelectorAll("lp-bao-gia .lpbg-sec-head")).find(e => e.querySelector(".lpbg-td").textContent === "D"); return h.querySelectorAll(".lpbg-td")[7].textContent; })()'), F(q1.sections[3].total));
    await b.eval('(() => { const h = Array.from(document.querySelectorAll("lp-bao-gia .lpbg-sec-head")).find(e => e.querySelector(".lpbg-td").textContent === "D"); h.click(); })()');
    await sleep(700);
    check('bấm lại mục D: đóng', await b.eval('(() => { const h = Array.from(document.querySelectorAll("lp-bao-gia .lpbg-sec-head")).find(e => e.querySelector(".lpbg-td").textContent === "D"); return [h.getAttribute("aria-expanded"), h.nextElementSibling.style.display]; })()'), ['false', 'none']);

    // 10. lưu thông số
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
    check('Tải thông số (.json): có tệp, đúng khuôn (/4), đúng dự án', parsed && [parsed.schema, parsed.du_an, parsed.phuong_an, parsed.thanh_toan.ky], ['lp-bao-gia/thong-so/4', 'da1', 1, 3]);
    check('tệp .json lưu VAT dạng tỷ lệ, đơn vị "tỷ lệ"', parsed && [parsed.don_gia.VAT.gia_tri, parsed.don_gia.VAT.dvt], [0, 'tỷ lệ']);
    check('tệp .json ghi lịch 30/60/5 đã sửa', parsed && parsed.thanh_toan.lich[2].ty_le, 0.05);

    // 11. sự kiện lpbg-change và tay cầm mount
    const evt = await b.eval(`(async () => {
      const host = document.querySelector('lp-bao-gia');
      const got = [];
      host.addEventListener('lpbg-change', (e) => got.push({ reason: e.detail.reason, option: e.detail.state.option, total: e.detail.result.quote.total, hasPayment: !!e.detail.result.payment }));
      host.setOption(2);
      host.setPrices({ KT: 2800 });
      host.setPeriod(2);
      await new Promise(r => setTimeout(r, 200));
      return { got, state: host.getState() };
    })()`);
    const expKt = Core.computeQuote(project, { KT: 2800 }, 2);
    check('lpbg-change phát khi đổi phương án / giá / kỳ', evt.got.map((g) => g.reason), ['option', 'prices', 'period']);
    check('lpbg-change: kết quả lõi đúng ở lần đổi giá', Math.abs(evt.got[1].total - expKt.total) < 1, true);
    check('getState phản ánh thay đổi', [evt.state.option, evt.state.prices.KT, evt.state.period], [2, 2800, 2]);
    await sleep(900);
    check('đổi bằng mã (setPrices) cũng làm giao diện đổi', (await b.eval('__t.kpi()'))[0], F(expKt.subtotal));
    check('ô KT trên giao diện đổi theo mã', await b.eval('__t.price("KT").querySelector("input").value'), '2800');

    // 12. nạp thông số: chuyển dự án sang đối tượng khác rồi nạp lại JSON đã lưu
    await b.eval('document.querySelector("lp-bao-gia").api.store.resetPrices()');
    const importOk = await b.eval(`(() => { const api = document.querySelector('lp-bao-gia').api; return api.store.importParams(${saved}).ok; })()`);
    await sleep(900);
    check('nạp lại tệp đã lưu: ok', importOk, true);
    check('nạp lại: phương án và kỳ khôi phục', await b.eval('[__t.optActive(), document.querySelector("lp-bao-gia").getState().period]'), [1, 3]);

    // 12b. nạp tệp CŨ (khuôn 1, VAT 8) qua đúng nút "Nạp thông số": báo lỗi rõ, không đổi gì
    const oldFile = JSON.parse(saved);
    oldFile.schema = 'lp-bao-gia/thong-so/1';
    oldFile.don_gia.VAT.gia_tri = 8;
    const toast = await b.eval(`(async () => {
      const host = document.querySelector('lp-bao-gia');
      const input = host.querySelector('.lpbg-file');
      const dt = new DataTransfer();
      dt.items.add(new File([${JSON.stringify(JSON.stringify(oldFile))}], 'cu.json', { type: 'application/json' }));
      input.files = dt.files;
      const before = JSON.stringify(host.getState());
      input.dispatchEvent(new Event('change', { bubbles: true }));
      await new Promise(r => setTimeout(r, 600));
      const t = host.querySelector('.lpbg-toast');
      return { text: t.textContent, cls: t.className, same: before === JSON.stringify(host.getState()) };
    })()`);
    check('nạp tệp cũ có VAT 8: toast báo lỗi, nêu VAT = 8 và cách sửa', [/VAT = 8/.test(toast.text), /sửa 8 thành 0\.08/.test(toast.text), toast.cls.includes('lpbg-is-bad')], [true, true, true]);
    check('nạp tệp cũ có VAT 8: không đổi trạng thái nào', toast.same, true);

    // 12c. khu thanh toán: ô % ngoài 0-100 bị chặn; xóa hết tỷ lệ → báo lý do thay vì ném lỗi ra giao diện
    await b.eval(`(() => { const rows = document.querySelectorAll('lp-bao-gia .lpbg-sched .lpbg-srow'); __t.setInput(rows[2].querySelectorAll('input')[2], '150'); })()`);
    await sleep(250);
    check('ô % đợt gõ 150: bị chặn, thông báo tại khu thanh toán', await b.eval('document.querySelector("lp-bao-gia .lpbg-pay .lpbg-field-msg").textContent'), 'Nhập từ 0 đến 100 %.');
    await b.eval(`(() => { const rows = document.querySelectorAll('lp-bao-gia .lpbg-sched .lpbg-srow'); const inp = rows[2].querySelectorAll('input')[2]; inp.dispatchEvent(new Event('blur', { bubbles: true })); })()`);
    await sleep(250);
    check('rời ô % đang sai: ô trả về giá trị cũ, thông báo biến mất', await b.eval(`[document.querySelectorAll('lp-bao-gia .lpbg-sched .lpbg-srow')[2].querySelectorAll('input')[2].value, document.querySelector('lp-bao-gia .lpbg-pay .lpbg-field-msg').textContent]`), ['60', '']);
    await b.eval(`(() => { const rows = document.querySelectorAll('lp-bao-gia .lpbg-sched .lpbg-srow'); [1, 2, 3].forEach(i => __t.setInput(rows[i].querySelectorAll('input')[2], '0')); })()`);
    await sleep(500);
    const noPay = await b.eval(`({
      err: document.querySelector('lp-bao-gia .lpbg-pay > .lpbg-load').textContent,
      errShown: document.querySelector('lp-bao-gia .lpbg-pay > .lpbg-load').style.display !== 'none',
      linesHidden: document.querySelector('lp-bao-gia .lpbg-lines').style.display === 'none',
      btnsDisabled: Array.from(document.querySelectorAll('lp-bao-gia .lpbg-seg-btn')).every(x => x.disabled),
      kpi: __t.kpi()[0]
    })`);
    check('lịch không còn đợt nào có tỷ lệ: hiện lý do, ẩn bảng 10 dòng, mọi nút kỳ bị vô hiệu', [/^Chưa lập được bảng thanh toán/.test(noPay.err), /chưa có đợt nào có tỷ lệ/.test(noPay.err), noPay.errShown, noPay.linesHidden, noPay.btnsDisabled], [true, true, true, true, true]);
    check('lịch rỗng không làm hỏng báo giá phía trên (PA1 mặc định vẫn 1.695.467.000)', noPay.kpi, F(1695467000));
    await b.eval(`(() => { const rows = document.querySelectorAll('lp-bao-gia .lpbg-sched .lpbg-srow'); [[1, '30'], [2, '60'], [3, '10']].forEach(([i, v]) => __t.setInput(rows[i].querySelectorAll('input')[2], v)); })()`);
    await sleep(500);
    check('nhập lại 30/60/10: bảng thanh toán trở lại, Kiểm 1 = Đủ 100 %', await b.eval('[document.querySelector("lp-bao-gia .lpbg-lines").style.display !== "none", __t.checks()[0]]'), [true, 'Đủ 100 %']);
    await b.eval('document.querySelector("lp-bao-gia").api.store.resetSchedule()');

    // 12d. T08: phòng kỹ thuật, phát sinh, đã thanh toán thực tế, phạt/thưởng/hỗ trợ, Kiểm 4 và 5
    await b.eval(`(() => {
      const a = document.querySelector('lp-bao-gia').api;
      a.store.resetSchedule(); a.store.resetPrices(); a.store.resetPaidActual();
      ['advanceRepayment', 'penalty', 'otherDeduct', 'bonus', 'support', 'voPaidBefore'].forEach(k => a.store.setExtra(k, 0));
      [0, 1, 2].forEach(i => ['qty', 'price', 'progress'].forEach(f => a.store.setVariation(i, f, 0)));
      a.setOption(3); a.setPeriod(2); a.setProgress(1);
    })()`);
    await sleep(800);
    await b.eval(`window.__u = {
      payRows: () => Array.from(document.querySelectorAll('lp-bao-gia .lpbg-sched .lpbg-srow')).slice(1, 7),
      paid: (i) => window.__u.payRows()[i].querySelectorAll('input')[3],
      vo: (i) => Array.from(document.querySelectorAll('lp-bao-gia .lpbg-vo .lpbg-vrow')).slice(1, 4)[i],
      extra: (k) => Array.from(document.querySelectorAll('lp-bao-gia .lpbg-extras .lpbg-field')).find(f => f.textContent.indexOf(k) >= 0).querySelector('input'),
      eRow: (label) => Array.from(document.querySelectorAll('lp-bao-gia .lpbg-etab .lpbg-erow')).find(r => r.children[1] && r.children[1].textContent === label),
      eInput: (label) => window.__u.eRow(label).querySelector('input'),
      eValue: (label) => { const r = window.__u.eRow(label); return r.children[4].textContent || r.children[3].textContent; },
      lineVals: () => Array.from(document.querySelectorAll('lp-bao-gia .lpbg-lline-val')).map(e => e.textContent),
      coreVals: () => { const v = document.querySelector('lp-bao-gia').getResult().payment.values; return [1,2,3,4,5,6,7,8,9,10].map(n => LPBaoGiaCore.formatVnd(v[n])); },
      checkTexts: () => Array.from(document.querySelectorAll('lp-bao-gia .lpbg-check-text')).map(e => e.textContent)
    }; 'ok'`);

    // phòng kỹ thuật: gõ PKT = 12.000.000
    await b.eval('__t.setInput(__t.price("PKT").querySelector("input"), "12000000")');
    await sleep(900);
    check('PKT 12.000.000: so sánh ba phương án = mốc (+276.000.000 mỗi phương án)', await b.eval('__t.cmp()'), [F(1971467000), F(1317133000), F(1553346000)]);
    check('PKT: chú dưới ô và số dòng Technical Room = 23', await b.eval('[__t.price("PKT").querySelector(".lpbg-phint").textContent, __t.price("PKT").closest(".lpbg-pgroup").querySelector(".lpbg-derived .lpbg-sumval").textContent]'), ['= 12.000.000 đ/gói', '23']);
    await b.eval('document.querySelector("lp-bao-gia .lpbg-head-actions .lpbg-btn").click()');
    await sleep(500);
    const tech = await b.eval(`(() => { const rows = Array.from(document.querySelectorAll('lp-bao-gia .lpbg-row')).filter(r => /Technical Room modeling/.test(r.textContent)); return { n: rows.length, cells: Array.from(rows[0].querySelectorAll('.lpbg-td')).map(e => e.textContent) }; })()`);
    check('bảng chi tiết có 23 dòng Technical Room modeling', tech.n, 23);
    check('dòng Technical Room: đvt gói, SL 1, đơn giá 12.000.000, 100 %, thành tiền 12.000.000', [tech.cells[3], tech.cells[4], tech.cells[5], tech.cells[6], tech.cells[7]], ['gói', '1', '12.000.000', '100 %', '12.000.000']);
    await b.eval('document.querySelectorAll("lp-bao-gia .lpbg-head-actions .lpbg-btn")[1].click()');
    await b.eval('__t.setInput(__t.price("PKT").querySelector("input"), "0")');
    await sleep(700);
    check('PKT về 0: ba tổng về mốc mặc định', await b.eval('__t.cmp()'), [F(1695467000), F(1041133000), F(1277346000)]);

    // phát sinh: 100 × 100.000 thực hiện 100 % (mốc e: VO 10.000.000)
    await b.eval(`(() => { const r = __u.vo(0); const ins = r.querySelectorAll('input'); __t.setInput(ins[0], 'Phát sinh thử'); __t.setInput(ins[1], 'm²'); __t.setInput(ins[2], '100'); __t.setInput(ins[3], '100000'); __t.setInput(ins[4], '100'); })()`);
    await sleep(900);
    const voTxt = await b.eval(`({ cells: Array.from(__u.vo(0).children).map(e => e.querySelector('input') ? e.querySelector('input').value : e.textContent), sum: Array.from(document.querySelectorAll('lp-bao-gia .lpbg-vo .lpbg-ssum')).map(r => Array.from(r.children).map(c => c.textContent).filter(Boolean)) })`);
    check('VO: thành tiền và giá trị thực hiện do lõi tính (10.000.000)', [voTxt.cells[5], voTxt.cells[7]], ['10.000.000', '10.000.000']);
    check('VO: dòng cộng (chưa VAT) và (gồm VAT)', voTxt.sum.map((r) => r.slice(-2)), [['10.000.000', '10.000.000'], ['10.000.000', '10.000.000']]);
    const e1 = await b.eval('__u.lineVals()');
    check('PA3 kỳ 2 100 % + VO 10.000.000 (mốc e): (1)(3)(5)(8)(9)(10)', [e1[0], e1[2], e1[4], e1[7], e1[8], e1[9]], [F(1287346000), F(776407600), F(383203800), F(1159611400), F(383203800), F(776407600)]);
    check('VO: mười dòng trên màn hình = kết quả lõi', await b.eval('__u.lineVals()'), await b.eval('__u.coreVals()'));
    // VO 500.000.000 thực hiện 0 (mốc R3)
    await b.eval(`(() => { const ins = __u.vo(0).querySelectorAll('input'); __t.setInput(ins[2], '5000'); __t.setInput(ins[4], '0'); })()`);
    await sleep(900);
    const r3 = await b.eval('__u.lineVals()');
    check('VO 500.000.000 thực hiện 0 (mốc R3): (3) (5) (10) và Kiểm 2 đạt', [r3[2], r3[4], r3[9], (await b.eval('__u.checkTexts()'))[1]], [F(766407600), F(383203800), F(766407600), 'Đạt điều kiện thanh toán']);
    check('ô VO nhập số âm bị chặn kèm thông báo', await b.eval(`(() => { const ins = __u.vo(0).querySelectorAll('input'); __t.setInput(ins[2], '-5'); return [document.querySelector('lp-bao-gia .lpbg-pay > .lpbg-field-msg').textContent, document.querySelector('lp-bao-gia').getState().variations[0].qty]; })()`), ['Không được nhập số âm.', 5000]);
    await b.eval(`(() => { const ins = __u.vo(0).querySelectorAll('input'); ins[2].dispatchEvent(new Event('blur', { bubbles: true })); __t.setInput(ins[2], '0'); })()`);
    await sleep(500);

    // đã thanh toán thực tế (mốc R4): progress 50 %, đợt 2 = 766.407.600
    await b.eval('__t.setInput(document.querySelector("lp-bao-gia .lpbg-range"), "50")');
    await b.eval('__t.setInput(__u.paid(1), "766407600")');
    await sleep(900);
    const r4 = await b.eval('__u.lineVals()');
    check('progress 50 %, đã thanh toán đợt 2 = 766.407.600 (mốc R4): (3)=0, (9), (10) âm', [r4[2], r4[8], r4[9]], ['0', F(383203800 + 766407600), '-' + F(766407600)]);
    check('Kiểm 5 báo ĐÃ THANH TOÁN VƯỢT: 766.407.600 và Kiểm 2 chưa đạt', [(await b.eval('__u.checkTexts()'))[3], (await b.eval('__u.checkTexts()'))[1]], ['ĐÃ THANH TOÁN VƯỢT: 766.407.600', 'CHƯA ĐẠT: thực hiện thấp hơn mốc']);
    check('dòng (10) âm nổi màu cảnh báo (nền đỏ #D00000)', await b.eval(`(() => { const r = document.querySelector('lp-bao-gia .lpbg-lline.lpbg-is-final'); return [r.classList.contains('lpbg-is-neg'), getComputedStyle(r).backgroundColor]; })()`), [true, 'rgb(208, 0, 0)']);
    check('ô đã nhập tay có dấu lpbg-is-changed; ô mặc định (đợt 1) hiện 383.203.800 chưa đánh dấu', await b.eval('[__u.paid(1).classList.contains("lpbg-is-changed"), __u.paid(0).value, __u.paid(0).classList.contains("lpbg-is-changed")]'), [true, '383203800', false]);
    check('mười dòng trên màn hình = kết quả lõi (kịch bản R4)', await b.eval('__u.lineVals()'), await b.eval('__u.coreVals()'));
    // xóa ô: về mặc định
    await b.eval('__t.setInput(__u.paid(1), "")');
    await sleep(700);
    check('xóa ô đợt 2: về mặc định, (10) = 0, Kiểm 5 Hợp lệ, dòng (10) hết màu cảnh báo', await b.eval('[__u.lineVals()[9], __u.checkTexts()[3], document.querySelector("lp-bao-gia .lpbg-lline.lpbg-is-final").classList.contains("lpbg-is-neg"), __u.paid(1).classList.contains("lpbg-is-changed")]'), ['0', 'Hợp lệ', false, false]);
    // nút về mặc định trả cả cột
    await b.eval('__t.setInput(__u.paid(0), "1000"); __t.setInput(__u.paid(1), "2000")');
    await sleep(400);
    check('đè hai đợt rồi bấm "về mặc định": cả cột trả về', await b.eval(`(() => { const before = [__u.paid(0).value, __u.paid(1).value]; document.querySelector('lp-bao-gia .lpbg-paid-tools .lpbg-btn').click(); return before; })()`), ['1000', '2000']);
    await sleep(500);
    check('sau "về mặc định": đợt 1 = 383.203.800, đợt 2 = 0, trạng thái kho null', await b.eval('[__u.paid(0).value, __u.paid(1).value, JSON.stringify(document.querySelector("lp-bao-gia").getState().paidActual)]'), ['383203800', '0', '[null,null,null,null,null,null]']);

    // mục E (6 dòng, số dương chưa VAT, dấu theo loại) vào (1), (2), (3); (7) là MỘT ô; đã thanh toán phát sinh + mục E kỳ trước → (9)
    await b.eval('__t.setInput(document.querySelector("lp-bao-gia .lpbg-range"), "100")');
    await b.eval(`__t.setInput(__u.eInput('Phạt tiến độ, chất lượng'), '3000000'); __t.setInput(__u.eInput('Thưởng'), '1000000'); __t.setInput(__u.eInput('Hỗ trợ'), '500000');
      __t.setInput(__u.extra('Khấu trừ khác'), '2000000'); __t.setInput(__u.extra('mục E ở các kỳ trước'), '7000000');`);
    await sleep(900);
    const ex = await b.eval('__u.lineVals()');
    check('mục E: phạt 3tr, thưởng 1tr, hỗ trợ 0,5tr → (1) giảm 1,5tr, (3) = 764.907.600; (7) = 2.000.000 chỉ từ ô (7)', [ex[0], ex[2], ex[6]], [F(1277346000 - 1500000), F(764907600), F(2000000)]);
    check('(8) = (3) + (5) − (7); (9) gồm 7tr đã trả cho phát sinh và mục E', [ex[7], ex[8]], [F(764907600 + 383203800 - 2000000), F(383203800 + 7000000)]);
    check('mục E: giá trị gồm VAT có dấu từng dòng và dòng cộng', await b.eval(`[__u.eValue('Phạt tiến độ, chất lượng'), __u.eValue('Thưởng'), __u.eValue('Hỗ trợ'), __u.eValue('Khấu trừ Vật tư phụ'), __u.eValue('Cộng mục E (chưa VAT, có dấu)'), __u.eValue('Cộng mục E (gồm VAT) — đưa vào dòng (1), (2), (3)')]`), ['-3.000.000', '1.000.000', '500.000', '0', '-1.500.000', '-1.500.000']);
    check('mục E: nhãn dòng (7) nguyên văn và mười dòng trên màn hình = kết quả lõi', await b.eval(`[Array.from(document.querySelectorAll('lp-bao-gia .lpbg-lline-label'))[6].textContent, JSON.stringify(__u.lineVals()) === JSON.stringify(__u.coreVals())]`), ['Khấu trừ khác (tiền phạt, tiện ích, …)', true]);
    // T46: Kiểm 6 mở rộng như Excel: đã trả 7 triệu cho phát sinh và mục E trong khi giá trị của chúng không dương thì LỆCH; về 0 thì hợp lệ
    check('Kiểm 6: đã trả cho phát sinh và mục E vượt giá trị của chúng → LỆCH nêu lý do', (await b.eval('__u.checkTexts()'))[4], 'LỆCH: đã trả cho phát sinh vượt giá trị phát sinh');
    await b.eval(`__t.setInput(__u.extra('mục E ở các kỳ trước'), '0')`);
    await sleep(500);
    check('Kiểm 6 hiện và đạt khi không có số âm và không trả vượt', (await b.eval('__u.checkTexts()'))[4], 'Hợp lệ');
    await b.eval(`__t.setInput(__u.extra('mục E ở các kỳ trước'), '7000000')`);
    await sleep(500);
    check('mục E nhập âm bị chặn kèm thông báo; kho giữ số cũ', await b.eval(`(() => { const i = __u.eInput('Thưởng'); __t.setInput(i, '-5'); return [document.querySelector('lp-bao-gia .lpbg-pay > .lpbg-field-msg').textContent, document.querySelector('lp-bao-gia').getState().sectionE.bonus]; })()`), ['Không được nhập số âm.', 1000000]);
    await b.eval(`(() => { const i = __u.eInput('Thưởng'); i.dispatchEvent(new Event('blur', { bubbles: true })); })()`);
    // thuế 10 % áp cho mục E: phạt 3tr → −3,3tr gồm VAT
    await b.eval('__t.setInput(__t.price("VAT").querySelector("input"), "10")');
    await sleep(900);
    check('VAT 10 %: mục E gồm VAT = 1,1 × (−1,5tr) = −1.650.000 và khớp lõi', await b.eval(`[__u.eValue('Cộng mục E (gồm VAT) — đưa vào dòng (1), (2), (3)'), JSON.stringify(__u.lineVals()) === JSON.stringify(__u.coreVals())]`), ['-1.650.000', true]);
    await b.eval('__t.setInput(__t.price("VAT").querySelector("input"), "0")');
    await b.eval(`['Phạt tiến độ, chất lượng', 'Thưởng', 'Hỗ trợ'].forEach(k => __t.setInput(__u.eInput(k), '0')); __t.setInput(__u.extra('Khấu trừ khác'), '0'); __t.setInput(__u.extra('mục E ở các kỳ trước'), '0');`);
    await sleep(500);

    // Kiểm 4: lịch 30/60/5
    await b.eval(`(() => { const rows = document.querySelectorAll('lp-bao-gia .lpbg-sched .lpbg-srow'); __t.setInput(rows[3].querySelectorAll('input')[2], '5'); })()`);
    await sleep(700);
    const k4 = await b.eval('__u.checkTexts()');
    check('lịch 30/60/5: Kiểm 1 CHƯA ĐỦ, Kiểm 4 LỆCH -63.867.300', [k4[0], k4[2]], ['CHƯA ĐỦ 100 %', 'LỆCH -63.867.300']);
    check('có đủ năm ô Kiểm (1, 2, 4, 5, 6)', await b.eval('document.querySelectorAll("lp-bao-gia .lpbg-checks .lpbg-check").length'), 5);
    await b.eval(`(() => { const rows = document.querySelectorAll('lp-bao-gia .lpbg-sched .lpbg-srow'); __t.setInput(rows[3].querySelectorAll('input')[2], '10'); })()`);
    await sleep(500);
    check('trả lịch 30/60/10: Kiểm 4 khớp', (await b.eval('__u.checkTexts()'))[2], 'Khớp giá trị hợp đồng');
    await b.eval('document.querySelector("lp-bao-gia").api.setProgress(0); document.querySelector("lp-bao-gia").api.setProgress(1)');
    await sleep(300);

    // 13. ảnh toàn trang
    await b.eval('document.querySelector("lp-bao-gia").api.store.setAllOpen(false)');
    await b.eval('document.querySelector("lp-bao-gia").api.store.resetSchedule(); document.querySelector("lp-bao-gia").api.setOption(3); document.querySelector("lp-bao-gia").api.setPeriod(2); document.querySelector("lp-bao-gia").api.setProgress(1);');
    await b.eval('(() => { const h = Array.from(document.querySelectorAll("lp-bao-gia .lpbg-sec-head")).find(e => e.querySelector(".lpbg-td").textContent === "C"); h.click(); })()');
    await sleep(1200);
    await b.eval('window.scrollTo(0, 0)');
    const size = await b.shot(path.join(OUT, 'trang.png'), true);
    console.log('trang.png bytes =', size);

    // 14. giảm chuyển động: số phải cập nhật ngay, không chạy
    await b.send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
    await b.goto(URL, 1200);
    await b.eval(H);
    check('reduced-motion: mq khớp', await b.eval('matchMedia("(prefers-reduced-motion: reduce)").matches'), true);
    await b.eval('document.querySelector("lp-bao-gia").setOption(2)');
    const instant = await b.eval('__t.kpi()[0]');
    check('reduced-motion: số cập nhật ngay lập tức (không tween)', instant, F(1041133000));
    check('reduced-motion: không còn tween GSAP nào đang chạy', await b.eval('gsap.globalTimeline.getChildren(true, true, false).length'), 0);

    // 15. lỗi trong console
    check('không có lỗi console / exception / tải tài nguyên', b.errors, []);
  } finally {
    await b.close();
  }
  const bad = results.filter((r) => !r.ok);
  console.log('\nTỔNG: ' + (results.length - bad.length) + '/' + results.length + ' PASS');
  fs.writeFileSync(path.join(OUT, 'ket_qua_tuong_tac.json'), JSON.stringify(results, null, 2));
  process.exit(bad.length ? 1 : 0);
})().catch((e) => { console.error('LỖI KHI CHẠY:', e); process.exit(2); });
