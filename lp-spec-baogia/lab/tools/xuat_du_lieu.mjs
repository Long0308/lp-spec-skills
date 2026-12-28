// Xuất dữ liệu đo từ mô hình Revit (3 tệp TSV, CHỈ ĐỌC) thành lab/data/da1-lab.js.
// Chạy: node lab/tools/xuat_du_lieu.mjs [--tsv <thư mục TSV>] [--ra <tệp .js>]
//
// Kết quả là script cổ điển (không module), gán globalThis.LP_LAB.da1, đồng thời module.exports cho Node.
// Toạ độ làm tròn tới cm (số nguyên) để gọn tệp; chiều dài giữ nguyên mm như TSV để tổng không trôi.
// Không suy diễn gì: tầng, hệ, kích thước đều chép nguyên; dòng nào không khớp được tầng thì ghi -1 và
// liệt kê trong `canh_bao`.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const args = process.argv.slice(2);
function arg(name, fallback) {
  const i = args.indexOf(name);
  return i >= 0 && args[i + 1] ? args[i + 1] : fallback;
}

const TSV_DIR = arg('--tsv', 'D:/65.BIM-DAUTHAU-2026/outputs/claude-20261222');
const OUT = arg('--ra', path.join(here, '..', 'data', 'da1-lab.js'));
const FILES = {
  levels: 'levels-M-20261222.tsv',
  curves: 'mep-curve-facts-M-20261222.tsv',
  equipment: 'mech-equipment-facts-M-20261222.tsv'
};

/** Đọc TSV thành mảng đối tượng theo dòng tiêu đề. Giữ nguyên chuỗi; không tự ép kiểu. */
function readTsv(file) {
  const text = fs.readFileSync(file, 'utf8');
  const lines = text.split(/\r?\n/).filter((l) => l.length > 0);
  if (lines.length === 0) { throw new Error('Tệp rỗng: ' + file); }
  const head = lines[0].split('\t');
  return lines.slice(1).map((line, i) => {
    const cells = line.split('\t');
    const row = {};
    head.forEach((h, k) => { row[h] = cells[k] === undefined ? '' : cells[k]; });
    row.__line = i + 2;
    return row;
  });
}

function num(s, label, line) {
  const n = Number(s);
  if (!Number.isFinite(n)) { throw new Error(`Dòng ${line}: ${label} không phải số: "${s}"`); }
  return n;
}

function indexer(list) {
  const map = new Map();
  list.forEach((v, i) => map.set(v, i));
  return {
    list,
    of(v) {
      if (!map.has(v)) { map.set(v, list.length); list.push(v); }
      return map.get(v);
    },
    has(v) { return map.has(v); }
  };
}

const warnings = [];

// ---------------------------------------------------------------- cao độ
const levelRows = readTsv(path.join(TSV_DIR, FILES.levels));
const levels = levelRows.map((r) => ({
  id: r.level_id,
  name: r.name,
  elev_mm: num(r.project_elev_mm, 'project_elev_mm', r.__line)
}));
const levelIndex = new Map(levels.map((l, i) => [l.name, i]));

// ---------------------------------------------------------------- ống, ống gió, máng cáp
const curveRows = readTsv(path.join(TSV_DIR, FILES.curves));
const systems = indexer([]);
const categories = indexer([]);
const curves = { n: curveRows.length, id: [], cat: [], sys: [], lvl: [], p: [], len: [], w: [], h: [], d: [] };
const missingLevelCurves = new Map();
for (const r of curveRows) {
  curves.id.push(r.id);
  curves.cat.push(categories.of(r.category));
  curves.sys.push(systems.of(r.system_abbr));
  const li = levelIndex.has(r.ref_level) ? levelIndex.get(r.ref_level) : -1;
  if (li < 0) { missingLevelCurves.set(r.ref_level, (missingLevelCurves.get(r.ref_level) || 0) + 1); }
  curves.lvl.push(li);
  for (const k of ['x0', 'y0', 'z0', 'x1', 'y1', 'z1']) {
    curves.p.push(Math.round(num(r[k], k, r.__line) / 10)); // mm → cm, số nguyên
  }
  curves.len.push(num(r.length_mm, 'length_mm', r.__line));
  curves.w.push(num(r.w_mm, 'w_mm', r.__line));
  curves.h.push(num(r.h_mm, 'h_mm', r.__line));
  curves.d.push(num(r.d_mm, 'd_mm', r.__line));
}
for (const [name, count] of missingLevelCurves) {
  warnings.push(`${count} đoạn có ref_level "${name}" không có trong bảng cao độ`);
}

// ---------------------------------------------------------------- thiết bị (không có x, y trong TSV)
const equipRows = readTsv(path.join(TSV_DIR, FILES.equipment));
const families = indexer([]);
const types = indexer([]);
const equipment = { n: equipRows.length, id: [], family: [], type: [], lvl: [], z_mm: [], sys: [] };
let equipNoLevel = 0;
const equipUnknownLevel = new Map();
for (const r of equipRows) {
  equipment.id.push(r.id);
  equipment.family.push(families.of(r.family));
  equipment.type.push(types.of(r.type));
  let li = -1;
  if (r.level === '') {
    equipNoLevel += 1;
  } else if (levelIndex.has(r.level)) {
    li = levelIndex.get(r.level);
  } else {
    equipUnknownLevel.set(r.level, (equipUnknownLevel.get(r.level) || 0) + 1);
  }
  equipment.lvl.push(li);
  equipment.z_mm.push(r.z_mm === '' ? null : num(r.z_mm, 'z_mm', r.__line));
  equipment.sys.push(r.system_abbr);
}
if (equipNoLevel > 0) { warnings.push(`${equipNoLevel} thiết bị không ghi tầng trong TSV (cột level trống)`); }
for (const [name, count] of equipUnknownLevel) {
  warnings.push(`${count} thiết bị có level "${name}" không có trong bảng cao độ`);
}

// ---------------------------------------------------------------- ghi tệp
const data = {
  ma: 'da1',
  nguon: {
    thu_muc: TSV_DIR,
    tep: FILES,
    so_dong: { levels: levels.length, curves: curves.n, equipment: equipment.n },
    ngay_xuat: new Date().toISOString().slice(0, 10),
    don_vi: { toa_do: 'cm (làm tròn từ mm)', chieu_dai: 'mm (giữ nguyên)', kich_thuoc: 'mm' },
    cot_p: ['x0', 'y0', 'z0', 'x1', 'y1', 'z1']
  },
  canh_bao: warnings,
  levels,
  systems: systems.list,
  categories: categories.list,
  curves,
  families: families.list,
  types: types.list,
  equipment
};

const body = JSON.stringify(data);
const out = [
  '// Dữ liệu đo từ mô hình Revit cơ điện DA1 cho LAB 3D. Sinh tự động bởi lab/tools/xuat_du_lieu.mjs — không sửa tay.',
  '// Nguồn: ' + Object.values(FILES).join(', ') + ' trong ' + TSV_DIR,
  '(function (g) {',
  '  var d = ' + body + ';',
  "  if (typeof module !== 'undefined' && module.exports) { module.exports = d; }",
  '  g.LP_LAB = g.LP_LAB || {};',
  '  g.LP_LAB[d.ma] = d;',
  "})(typeof globalThis !== 'undefined' ? globalThis : this);",
  ''
].join('\n');

fs.mkdirSync(path.dirname(OUT), { recursive: true });
fs.writeFileSync(OUT, out, 'utf8');

const totalM = curves.len.reduce((a, b) => a + b, 0) / 1000;
console.log(`Đã ghi ${OUT} (${(Buffer.byteLength(out) / 1024).toFixed(0)} KB)`);
console.log(`cao độ: ${levels.length} · đoạn: ${curves.n} (tổng ${totalM.toFixed(3)} m) · thiết bị: ${equipment.n}`);
console.log(`hệ: ${systems.list.map((s) => (s === '' ? '(trống)' : s)).join(', ')}`);
if (warnings.length) { console.log('Cảnh báo:\n  - ' + warnings.join('\n  - ')); }
