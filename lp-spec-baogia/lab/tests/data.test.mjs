// Kiểm các hàm gộp của lab bằng mốc ĐÃ ĐO TRƯỚC từ chính 3 tệp TSV (awk/node độc lập, 22/12/2026)
// và mốc của lõi báo giá. Chạy: node --test lab/tests/   (Node ≥ 22.18 / 24: tự bỏ kiểu TS khi import .ts)
import fs from 'node:fs';
import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import {
  BLOCKS, SYSTEM_META, decodeDataset, findLevel, levelFrames, matchReport, summarizeBlocks,
  summarizeLevels, summarizeSystems, systemMeta, systemDisplayName, totalLengthMm, countVrvIndoor,
  slugOfLevelName, fmtNumber, fmtMeters
} from '../src/data.ts';
import { DEFAULT_STATE, readStateFromSearch, writeStateToSearch, LabStore } from '../src/state.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);
const raw = require(path.join(here, '..', 'data', 'da1-lab.js'));
const project = require(path.join(here, '..', '..', 'web', 'data', 'da1.js'));
const Core = require(path.join(here, '..', '..', 'web', 'core', 'bao-gia-core.js'));

// ba tổng tính tay chỉ ghi ở kịch bản mặc định của dự án
const HAND = JSON.parse(fs.readFileSync(path.join(here, '..', '..', 'du_an', 'da1_kich_ban.json'), 'utf8')).kich_ban[0].mong;
const ds = decodeDataset(raw);

/** |actual − expected| < tol, báo lệch bao nhiêu khi hỏng. */
function near(actual, expected, tol, label) {
  assert.ok(Math.abs(actual - expected) < tol, `${label}: ${actual} lệch mốc ${expected} (${(actual - expected).toFixed(4)})`);
}

// ---------------------------------------------------------------- mốc đếm

test('số dòng: 7.399 đoạn · 489 thiết bị · 33 cao độ', () => {
  assert.equal(ds.curves.length, 7399);
  assert.equal(ds.equipment.length, 489);
  assert.equal(ds.levels.length, 33);
  assert.equal(raw.curves.p.length, 7399 * 6);
});

test('tổng chiều dài 14.989,7 m (sai số < 0,1 m) — giữ nguyên length_mm từ TSV', () => {
  near(totalLengthMm(ds) / 1000, 14989.7, 0.1, 'tổng');
});

test('theo khối: hầm 2.364,7 · đế 8.092,3 · tháp 4.189,3 · mái 343,4 m; không đoạn nào rơi ngoài khối', () => {
  const r = summarizeBlocks(ds);
  near(r.byBlock['Tầng hầm'].lengthMm / 1000, 2364.7, 0.1, 'hầm');
  near(r.byBlock['Khối đế'].lengthMm / 1000, 8092.3, 0.1, 'đế');
  near(r.byBlock['Khối tháp'].lengthMm / 1000, 4189.3, 0.1, 'tháp');
  near(r.byBlock['Mái'].lengthMm / 1000, 343.4, 0.1, 'mái');
  assert.equal(r.unassignedCurves, 0);
  assert.equal(r.unassignedLengthMm, 0);
  const sum = BLOCKS.reduce((t, b) => t + r.byBlock[b].lengthMm, 0);
  near(sum, totalLengthMm(ds), 1e-6, 'tổng các khối = tổng');
  assert.deepEqual(r.byBlock['Tầng hầm'].levels.map((l) => l.name), ['B1', 'B2', 'B3']);
  assert.deepEqual(r.byBlock['Mái'].levels.map((l) => l.name), ['TẦNG MÁI', 'MÁI TUM']);
});

test('thiết bị theo khối: hầm 86 · đế 313 · tháp 52 · mái 27 · không tầng 11 (tổng 489)', () => {
  const r = summarizeBlocks(ds);
  assert.equal(r.byBlock['Tầng hầm'].equipmentCount, 86);
  assert.equal(r.byBlock['Khối đế'].equipmentCount, 313);
  assert.equal(r.byBlock['Khối tháp'].equipmentCount, 52);
  assert.equal(r.byBlock['Mái'].equipmentCount, 27);
  assert.equal(r.unassignedEquipment, 11);
  assert.equal(86 + 313 + 52 + 27 + 11, 489);
});

test('khối tháp có 41 dàn lạnh VRV (IDU-VRV); báo giá có 249 căn hộ', () => {
  assert.equal(countVrvIndoor(ds, 'Khối tháp'), 41);
  const apartments = project.tang.reduce((t, f) => t + f.can_a + f.can_b, 0);
  assert.equal(apartments, 249);
  // toàn mô hình: 41 IDU-VRV khối tháp + 83 IDU-VRV tổng → phần còn lại ở hầm/đế/mái, cộng 186 cassette
  assert.equal(countVrvIndoor(ds, null), 83 + 186);
});

// ---------------------------------------------------------------- gộp theo tầng và hệ

test('gộp theo tầng: tổng các tầng = tổng; TẦNG 7 có 681 đoạn, 2.604,8 m, 22 thiết bị', () => {
  const s = summarizeLevels(ds);
  assert.equal(s.length, 33);
  const sum = s.reduce((t, x) => t + x.lengthMm, 0);
  near(sum, totalLengthMm(ds), 1e-6, 'tổng tầng');
  const t7 = s.find((x) => x.level.name === 'TẦNG 7');
  assert.ok(t7);
  assert.equal(t7.curveCount, 681);
  near(t7.lengthMm / 1000, 2604.8, 0.1, 'TẦNG 7');
  assert.equal(t7.equipmentCount, 22);
  assert.ok(t7.bounds && t7.bounds.minX < t7.bounds.maxX);
  const sanDuong = s.find((x) => x.level.name === 'SÂN ĐƯỜNG');
  assert.equal(sanDuong.curveCount, 0);
  assert.equal(sanDuong.bounds, null);
});

test('gộp theo hệ: 12 hệ (kể cả trống), CD dài nhất về số đoạn, GAS dài nhất về mét; tổng = tổng', () => {
  const s = summarizeSystems(ds);
  assert.equal(s.length, 12);
  near(s.reduce((t, x) => t + x.lengthMm, 0), totalLengthMm(ds), 1e-6, 'tổng hệ');
  assert.equal(s[0].system, 'GAS');
  near(s[0].lengthMm / 1000, 4041.7, 0.1, 'GAS');
  const cd = s.find((x) => x.system === 'CD');
  assert.equal(cd.curveCount, 2549);
  const empty = s.find((x) => x.system === '');
  assert.equal(empty.curveCount, 15);
  assert.deepEqual(empty.categories, { CableTray: 15 });
});

test('mọi hệ trong dữ liệu đều có dòng trong SYSTEM_META; màu không cam/vàng/be', () => {
  for (const abbr of ds.systems) {
    assert.ok(SYSTEM_META.some((m) => m.abbr === abbr), `thiếu meta cho hệ "${abbr}"`);
  }
  for (const m of SYSTEM_META) {
    const hex = m.color.replace('#', '');
    const r = parseInt(hex.slice(0, 2), 16) / 255;
    const g = parseInt(hex.slice(2, 4), 16) / 255;
    const b = parseInt(hex.slice(4, 6), 16) / 255;
    const max = Math.max(r, g, b);
    const min = Math.min(r, g, b);
    const d = max - min;
    let hue = 0;
    if (d > 0.08) {
      if (max === r) { hue = ((g - b) / d) % 6; }
      else if (max === g) { hue = (b - r) / d + 2; }
      else { hue = (r - g) / d + 4; }
      hue = (hue * 60 + 360) % 360;
      assert.ok(!(hue >= 20 && hue <= 70), `màu ${m.color} của ${m.abbr || '(trống)'} nằm trong dải cam/vàng (hue ${hue.toFixed(0)}°)`);
    }
  }
  assert.equal(systemDisplayName('SAD'), 'SAD · Gió cấp');
  assert.equal(systemDisplayName('OAD'), 'OAD');
  assert.equal(systemMeta('XYZ').source, 'chua-ro');
});

// ---------------------------------------------------------------- khớp tầng

test('khớp tầng: chỉ SÂN ĐƯỜNG và MÁI TUM không có tầng báo giá; 31 tầng báo giá đều có tầng Revit', () => {
  const r = matchReport(ds, project.tang.map((f) => f.ten));
  assert.deepEqual(r.levelsWithoutQuote.map((l) => l.name), ['SÂN ĐƯỜNG', 'MÁI TUM']);
  assert.deepEqual(r.levelsUnmapped, []);
  assert.deepEqual(r.quoteFloorsWithoutLevel, []);
  assert.equal(r.curvesWithoutLevel, 0);
  assert.equal(r.equipmentWithoutLevel, 11);
  assert.ok(r.notes.some((n) => n.level.name === 'TẦNG MÁI' && /SUY ĐOÁN/.test(n.note)));
  const t7 = findLevel(ds, 'tang-7');
  assert.equal(t7.quoteFloor, 'Tầng 7');
  assert.equal(findLevel(ds, 'Tầng 7'), t7);
  assert.equal(findLevel(ds, 'TẦNG 7'), t7);
  assert.equal(findLevel(ds, 'Tầng kỹ thuật mái').name, 'TẦNG MÁI');
  assert.equal(findLevel(ds, 'không có'), null);
  assert.equal(slugOfLevelName('SÂN ĐƯỜNG'), 'san-duong');
  assert.equal(slugOfLevelName('MÁI TUM'), 'mai-tum');
});

test('cao độ chép đúng: TẦNG 1 = 0 · B3 = −13.500 · TẦNG 7 = 27.700 · MÁI TUM = 102.000 mm', () => {
  assert.equal(findLevel(ds, 'TẦNG 1').elevMm, 0);
  assert.equal(findLevel(ds, 'B3').elevMm, -13500);
  assert.equal(findLevel(ds, 'TẦNG 7').elevMm, 27700);
  assert.equal(findLevel(ds, 'MÁI TUM').elevMm, 102000);
});

test('toạ độ làm tròn cm: chiều dài tính từ toạ độ lệch length_mm < 2 cm mỗi đoạn', () => {
  let maxDev = 0;
  for (const c of ds.curves) {
    const dx = c.x1 - c.x0;
    const dy = c.y1 - c.y0;
    const dz = c.z1 - c.z0;
    const l = Math.sqrt(dx * dx + dy * dy + dz * dz);
    maxDev = Math.max(maxDev, Math.abs(l - c.lengthMm / 1000));
  }
  assert.ok(maxDev < 0.02, `lệch lớn nhất ${maxDev} m`);
});

test('khung tầng: 33 khung, nới 1 m; SÂN ĐƯỜNG mượn khung B1 (tầng gần nhất bên dưới có ống)', () => {
  const frames = levelFrames(ds, summarizeLevels(ds), 1);
  assert.equal(frames.length, 33);
  const t7 = frames.find((f) => f.level.name === 'TẦNG 7');
  const s7 = summarizeLevels(ds).find((x) => x.level.name === 'TẦNG 7');
  assert.equal(t7.borrowedFrom, null);
  near(t7.minX, s7.bounds.minX - 1, 1e-9, 'minX nới 1 m');
  near(t7.maxY, s7.bounds.maxY + 1, 1e-9, 'maxY nới 1 m');
  const sd = frames.find((f) => f.level.name === 'SÂN ĐƯỜNG');
  assert.equal(sd.borrowedFrom.name, 'B1');
});

// ---------------------------------------------------------------- lõi báo giá (chỉ gọi, không viết lại công thức)

test('lõi báo giá: tổng ba phương án đúng số tính tay (bốn hệ 25.000 đ/m², hầm bằng các tầng khác + phòng kỹ thuật 30 %, gói phần cứng, phần mềm 680.000.000 đ); Tầng 7 PA3 = 1.810 m² × 35.000 đ (có bản vẽ combine 4.500) = 63.350.000 đ', () => {
  const q = Core.computeQuote(project, undefined, 3);
  near(q.subtotal, HAND.TONG3, 1, 'PA3');
  // ba phương án (số tính tay, Excel ra cùng số) và gói (2 người ở phương án 1, 4 người ở phương án 2 và 3) × 170.000.000 đ, không chia về tầng
  const goi = project.muc.find((m) => m.loai === 'goi');
  assert.ok(goi, 'dữ liệu báo giá có mục chi phí theo gói');
  [[1, HAND.TONG1, 2], [2, HAND.TONG2, 4], [3, HAND.TONG3, 4]].forEach(([option, want, nguoi]) => {
    const qo = Core.computeQuote(project, undefined, option);
    near(qo.subtotal, want, 1, 'PA' + option);
    near(qo.sections.find((sec) => sec.code === goi.ma).total, nguoi * 170000000, 1, 'mục gói PA' + option);
    const unfloored = qo.sections.filter((sec) => project.muc.some((m) => m.ma === sec.code && (m.loai === 'truc_dung' || m.loai === 'goi'))).reduce((t, sec) => t + sec.total, 0);
    near(Core.computeFloorBreakdown(project, undefined, option).reduce((t, r) => t + r.total, 0) + unfloored, want, 1, 'tầng + trục đứng + gói, PA' + option);
  });
  const rows = Core.computeFloorBreakdown(project, undefined, 3);
  const f7 = rows.find((r) => r.name === 'Tầng 7');
  assert.equal(f7.area, 1810);
  assert.deepEqual([...f7.apartmentsByTower], [7, 6]);
  near(f7.total, 1810 * (4000 + 1500 + 7500 + 7500 + 5000 + 5000 + 4500), 1, 'Tầng 7 PA3');
  near(f7.parts.M, 1810 * 7500, 1, 'Tầng 7 phần M');
  // tầng hầm: KT + KC 5.500, bốn hệ 25.000 và bản vẽ combine 4.500, phòng kỹ thuật thêm 30 % giá trị các dòng đó
  const b1 = rows.find((r) => r.name === 'Tầng hầm 1');
  near(b1.total, 5450 * 5500 + 5450 * 29500 * 1.3, 1, 'Hầm 1 PA3');
  // mọi mã phần tiền của lõi phải có nhãn ở bảng của lab (thiếu nhãn thì trang hiện "undefined")
  const panel = fs.readFileSync(new URL('../src/panels.ts', import.meta.url), 'utf8');
  for (const k of Object.keys(b1.parts)) { assert.match(panel, new RegExp(`\\b${k}: '`), `thiếu nhãn ${k}`); }
  // mọi tầng Revit có tầng báo giá đều tìm được dòng trong computeFloorBreakdown
  for (const l of ds.levels) {
    if (l.quoteFloor === null) { continue; }
    assert.ok(rows.some((r) => r.name === l.quoteFloor), `không thấy dòng báo giá cho ${l.quoteFloor}`);
  }
});

test('lõi báo giá: đổi số người 4 → 5 thì phương án 2, 3 tăng 170.000.000 đ, phương án 1 giữ nguyên (license riêng); dữ liệu lab và bản chép lõi web trùng bản gốc của web/', () => {
  const goi = project.chi_phi_goi.dong[0];
  [[1, HAND.TONG1, 0], [2, HAND.TONG2, 170000000], [3, HAND.TONG3, 170000000]].forEach(([option, want, them]) => {
    near(Core.computeQuote(project, { [goi.ma_sl]: 5 }, option).subtotal, want + them, 1, 'PA' + option + ' 5 người');
  });
  // trang bọc (lab/page) dùng bản chép của lõi và dữ liệu web: nếu đã build thì phải giống hệt bản gốc, lệch là quên build lại
  for (const [copy, original] of [['page/core/bao-gia-core.js', '../web/core/bao-gia-core.js'], ['page/data/da1.js', '../web/data/da1.js']]) {
    const built = new URL('../' + copy, import.meta.url);
    if (!fs.existsSync(built)) { continue; }
    const same = fs.readFileSync(built, 'utf8') === fs.readFileSync(new URL('../' + original, import.meta.url), 'utf8');   // so sánh logic, không in cả tệp khi lệch
    assert.ok(same, copy + ' khác bản gốc ' + original.slice(3) + ': chạy lại npx vite build -c vite.page.config.mjs rồi node tools/chep_trang.mjs');
  }
});

// ---------------------------------------------------------------- trạng thái và URL

test('URL: đọc ?tang=&he=&che-do=&khoi=, bỏ giá trị lạ, ghi rồi đọc lại ra đúng trạng thái', () => {
  const s = readStateFromSearch('?du-an=da1&tang=tang-7&he=sad&che-do=tach&phuong-an=1&gian=9');
  assert.equal(s.level, 'tang-7');
  assert.equal(s.system, 'SAD');
  assert.equal(s.mode, 'tach');
  assert.equal(s.option, 1);
  assert.equal(s.explodeGap, 9);
  const bad = readStateFromSearch('?che-do=bay&phuong-an=7&khoi=xyz&he=trong');
  assert.equal(bad.mode, DEFAULT_STATE.mode);
  assert.equal(bad.option, DEFAULT_STATE.option);
  assert.equal(bad.system, '');
  const only = readStateFromSearch('?khoi=thap');
  assert.equal(only.mode, 'mot-khoi');
  assert.equal(only.block, 'Khối tháp');
  const full = { ...DEFAULT_STATE, mode: 'cat', level: 'b3', system: '', option: 2, cutAxis: 'y', cutVertical: 0.4, cutHorizontal: 0.75, sectionScale: 3 };
  const back = readStateFromSearch(writeStateToSearch(full));
  assert.deepEqual(back, full);
});

test('LabStore: set() gộp và chỉ báo khi có thay đổi', () => {
  const store = new LabStore({ ...DEFAULT_STATE });
  let calls = 0;
  store.subscribe(() => { calls += 1; });
  store.set({ option: 3 });
  assert.equal(calls, 0);
  store.set({ option: 1, level: 'tang-7' });
  assert.equal(calls, 1);
  assert.equal(store.get().level, 'tang-7');
});

test('định dạng số kiểu Việt', () => {
  assert.equal(fmtNumber(14989.698, 1), '14.989,7');
  assert.equal(fmtMeters(2604800, 1), '2.604,8 m');
  assert.equal(fmtNumber(2000, 0), '2.000');
});
