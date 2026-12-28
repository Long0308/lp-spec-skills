'use strict';
// Đối chiếu phần LỘ TRÌNH của web với số đo trên Excel THẬT.
//
// Nguồn số: các kịch bản tên bắt đầu "LO_TRINH" trong du_an/<mã>_kich_ban.json (đã đo trên Excel thật bằng scripts/kiem_kich_ban.py;
// bộ này KHÔNG mở Excel). Với mỗi kịch bản: đặt các ô `dat` (tên ô → ô nhập của web), tính, rồi so từng ô `mong` với số web.
// Hai đường tính cho cùng một kịch bản, kết quả phải giống nhau:
//   A) đầu vào dựng ĐỘC LẬP từ web/data/<mã>.js (lo_trinh_chung.js) rồi gọi thẳng lõi computeRoadmap;
//   B) đúng đường của trang: kho trạng thái bao-gia-store.js. Cả ba dự án (da1, mau, mau2) đi qua CẢ HAI đường: hình dạng dự án nay đọc từ dữ liệu
//      nên lõi báo giá mở được mọi dự án, kể cả ô tiền TONG1…TONGn của các kịch bản (T41).
// Kịch bản hợp lệ: mọi ô `mong` phải khớp, lệch là đỏ (phép so không được nới: số nguyên so đúng, tiền so như bộ chạy Excel, ±0,5 đồng).
// Kịch bản cố ý nhập SAI (ô Kiểm nhân lực của Excel báo LỆCH): web phải báo lỗi đúng những ô sai, không ô nào khác.
// Trang thật trên trình duyệt chạy cùng các kịch bản ở thu_lo_trinh.js.
//
// Chạy một lệnh (từ thư mục skill):   node web/tests-trinh-duyet/chong_excel_lo_trinh.js
// Biến môi trường: SKILL_DIR = thư mục chứa web/ cần thử (chay.js trỏ vào bản sao), KICH_BAN_DIR = thư mục chứa <mã>_kich_ban.json.
const fs = require('node:fs');
const C = require('./lo_trinh_chung.js');
const Store = require(C.SK + '/web/core/bao-gia-store.js');

const PROJECTS = ['da1', 'mau', 'mau2'];

/** Đường B: đúng đường của trang (kho trạng thái). */
function storeView(project, patch) {
  const store = Store.createStore(project);
  store.setRoadmapStart(patch.start);
  Object.keys(patch.holidays).forEach((i) => store.setRoadmapHoliday(Number(i), patch.holidays[i]));
  Object.keys(patch.manual).forEach((k) => store.setRoadmapManualDays(Number(k), patch.manual[k]));
  Object.keys(patch.labor).forEach((code) => Object.keys(patch.labor[code]).forEach((f) => store.setRoadmapLabor(code, f, patch.labor[code][f])));
  store.setRoadmapVerticalDays(patch.vertical);
  store.setRoadmapRepeat(patch.repeat);
  const res = store.getResult();
  const rm = res.roadmap;
  return {
    rows: rm.steps.map((s, k) => ({ daysFromLabor: s.daysFromLabor, daysEffective: s.daysEffective, source: s.daysSource, start: s.start, end: s.end, manual: store.getState().roadmap.manualDays[k] })),
    total: rm.totalDays,
    finish: rm.finishDate,
    errors: rm.errors,
    money: res.quotes.map((q) => q.subtotal)
  };
}

const rows = [];
let bad = 0;
let compared = 0;
let skipped = 0;
const notes = [];

function runScenario(code, project, sc) {
  const patch = C.parseDat(sc.dat, project.lo_trinh);
  const invalid = C.isInvalidScenario(sc);
  const paths = [['A', C.independentView(project, patch)]];
  paths.push(['B', storeView(project, patch)]);
  const mismatches = [];
  let cells = 0;
  paths.forEach(([label, view]) => {
    Object.keys(sc.mong).forEach((name) => {
      if (C.isMoney(name) && view.money === null) { skipped += 1; return; }
      const got = C.webCell(name, view);
      cells += 1;
      if (!C.matches(name, sc.mong[name], got)) { mismatches.push('[' + label + '] ' + name + ': Excel ' + JSON.stringify(sc.mong[name]) + ' | web ' + JSON.stringify(got)); }
    });
    if (invalid) {
      const want = C.expectedBadCells(patch);
      const got = C.laborErrors(view).map((e) => e.field).sort();
      cells += 1;
      if (JSON.stringify(want) !== JSON.stringify(got)) { mismatches.push('[' + label + '] ô báo lỗi: đúng phải là ' + JSON.stringify(want) + ' | web báo ' + JSON.stringify(got)); }
      else if (label === 'A') { notes.push(code + ' ' + sc.ten.split('.')[0] + ': ' + C.laborErrors(view).map((e) => e.field + ' → "' + e.message + '"').join('; ')); }
    }
  });
  const sameRows = (v) => JSON.stringify(v.rows.map((r) => Object.assign({}, r, { daysFromLabor: r.daysFromLabor || null }))); // lõi trả 0, kho đổi 0 thành trống: cùng một nghĩa
  if (paths.length === 2 && sameRows(paths[0][1]) !== sameRows(paths[1][1])) { mismatches.push('đường A (đầu vào dựng độc lập) và đường B (kho) cho bảng bước khác nhau'); }
  if (!invalid && sc.ten.indexOf('LO_TRINH k.') === 0) {
    // kịch bản k: ngày công trục đứng = 0 → Excel để trống ô số ngày, web để trống VÀ báo DAYS_ZERO (nghiêm hơn Excel)
    paths.forEach(([label, view]) => { if (!view.errors.some((e) => e.code === C.Core.ROADMAP.ERROR.DAYS_ZERO)) { mismatches.push('[' + label + '] thiếu lỗi DAYS_ZERO ở bước có số ngày tính bằng 0'); } });
  }
  compared += cells;
  if (mismatches.length) { bad += 1; }
  rows.push({ code, name: sc.ten.split(' ').slice(0, 2).join(' '), kind: invalid ? 'nhập sai' : 'hợp lệ', paths: paths.map((p) => p[0]).join('+'), cells, mismatches });
}

PROJECTS.forEach((code) => {
  const project = require(C.SK + '/web/data/' + code + '.js');
  const spec = JSON.parse(fs.readFileSync(C.KB + '/' + code + '_kich_ban.json', 'utf8'));
  const list = spec.kich_ban.filter((sc) => sc.ten.indexOf('LO_TRINH') === 0);
  if (list.length === 0) { throw new Error('Không có kịch bản LO_TRINH trong ' + code + '_kich_ban.json'); }
  list.forEach((sc) => runScenario(code, project, sc));
});

console.log('Đối chiếu lộ trình web ↔ số đo Excel thật (du_an/*_kich_ban.json)');
console.log('dự án | kịch bản        | loại     | đường | ô so | lệch');
rows.forEach((r) => {
  console.log([r.code.padEnd(5), r.name.padEnd(15), r.kind.padEnd(8), r.paths.padEnd(5), String(r.cells).padStart(4), String(r.mismatches.length).padStart(4)].join(' | '));
  r.mismatches.forEach((line) => console.log('   LỆCH ca ' + r.code + ' ' + r.name + ': ' + line));
});
console.log('\nWeb báo lỗi đúng ô ở các kịch bản nhập sai:');
notes.forEach((line) => console.log('  ' + line));
console.log('\n' + (bad === 0 ? 'ĐẠT' : 'CHƯA ĐẠT') + ': ' + rows.length + ' kịch bản LO_TRINH (' + rows.filter((r) => r.kind === 'hợp lệ').length + ' hợp lệ, ' + rows.filter((r) => r.kind === 'nhập sai').length + ' nhập sai), '
  + compared + ' ô so, ' + bad + ' kịch bản lệch; ' + skipped + ' ô tiền không có ở đường A (đầu vào dựng độc lập, chỉ tính ngày) nên chỉ so ở đường B (kho).');
process.exit(bad === 0 ? 0 : 1);
