// tao_goi_viewer.mjs — sinh GÓI VIEWER v1 (đặc tả Model Coordination/docs/VIEWER-BUNDLE.md, nhánh claude/v199-viewer-bundle-spec)
// từ số đo ống trong data/da1-lab.js, để lõi viewer CDE (skill lp-glb-viewer) mở được.
//
//   node lab/tools/tao_goi_viewer.mjs [--ra lab/models/da1-m] [--id da1-m] [--canh 10]
//
// Mỗi đoạn ống tròn (d_mm > 0) → một trụ `--canh` cạnh; mỗi đoạn ống gió / máng cáp (w_mm × h_mm) → một hộp; đặt đúng
// hai đầu đo được. KHÔNG dựng co, tê, phụ kiện, thiết bị (TSV thiết bị không có x, y) — gói chỉ có 7.399 đoạn.
// Hệ toạ độ: Revit (x, y, z) mét → glTF (x, z, −y) rồi trừ offset_m = [tâm X, Y thấp nhất, tâm Z] (glb.rs:376-394).
// Đọc tiếp "KHÁC BIỆT SO VỚI GÓI DO ADD-IN XUẤT" ở cuối tệp.
import fs from 'node:fs';
import path from 'node:path';
import { createHash } from 'node:crypto';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { decodeDataset, levelsByElevation, systemMeta, systemDisplayName, BLOCKS } from '../src/data.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);
const args = process.argv.slice(2);
const arg = (k, d) => { const i = args.indexOf(k); return i >= 0 && args[i + 1] ? args[i + 1] : d; };

const MODEL_ID = arg('--id', 'da1-m');
const OUT = path.resolve(arg('--ra', path.join(here, '..', 'models', MODEL_ID)));
const SIDES = Math.max(6, Math.min(32, Number(arg('--canh', '10')) | 0));
const PACK = 500;
const SLOT = 1;
const LINK_NAME = 'DA1-M (ĐHKK – thông gió)';
const INDEX_FILE = `${MODEL_ID}.elements.tsv`;
const GENERATOR = 'lp-spec-baogia lab/tools/tao_goi_viewer.mjs';

const raw = require(path.join(here, '..', 'data', 'da1-lab.js'));
const ds = decodeDataset(raw);
const N = ds.curves.length;
if (N === 0) { throw new Error('Không có đoạn ống nào trong dữ liệu.'); }

// ---------------------------------------------------------------- bảng tra
const categories = ds.categories.slice();                     // thứ tự = manifest.table
const CAT_LABEL = { PipeCurves: 'Ống tròn', DuctCurves: 'Ống gió', CableTray: 'Máng cáp' };
const catIndex = new Map(categories.map((c, i) => [c, i]));
const levelsSorted = levelsByElevation(ds);                   // thứ tự = levels.json
const levelPos = new Map(levelsSorted.map((l, i) => [l.index, i]));
const systems = ds.systems.filter((s) => s !== '');           // '' (máng cáp không ghi hệ) → 0xFFFF
const sysIndex = new Map(systems.map((s, i) => [s, i]));
const CLS_OF_CAT = { PipeCurves: 'Piping', DuctCurves: 'Duct', CableTray: 'CableTray' };

// ---------------------------------------------------------------- hình học
const toGl = (x, y, z) => [x, z, -y];
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const mul = (a, k) => [a[0] * k, a[1] * k, a[2] * k];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const len = (a) => Math.hypot(a[0], a[1], a[2]);
const norm = (a) => { const l = len(a) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };

/** Cơ sở trực giao (u ngang, v đứng nhất có thể) vuông góc với hướng d. */
function basis(d) {
  const ref = Math.abs(d[1]) > 0.98 ? [1, 0, 0] : [0, 1, 0];
  const u = norm(cross(ref, d));          // ngang (vuông góc với "lên" và d)
  const v = norm(cross(d, u));            // "lên" theo tiết diện
  return [u, v];
}

/** Sinh đỉnh + tam giác của một đoạn. Trả { verts: number[][], tris: number[][] } (chỉ số cục bộ). */
function segmentMesh(c) {
  const a = toGl(c.x0, c.y0, c.z0);
  const b = toGl(c.x1, c.y1, c.z1);
  const d = norm(sub(b, a));
  const [u, v] = basis(d);
  const verts = [];
  const tris = [];
  if (c.dMm > 0) {
    const r = c.dMm / 2000;
    for (let i = 0; i < SIDES; i++) {
      const t = (i / SIDES) * Math.PI * 2;
      const off = add(mul(u, Math.cos(t) * r), mul(v, Math.sin(t) * r));
      verts.push(add(a, off));
    }
    for (let i = 0; i < SIDES; i++) { verts.push(add(b, sub(verts[i], a))); }
    const ca = verts.length; verts.push(a);
    const cb = verts.length; verts.push(b);
    for (let i = 0; i < SIDES; i++) {
      const j = (i + 1) % SIDES;
      tris.push([i, SIDES + i, SIDES + j], [i, SIDES + j, j]);
      tris.push([ca, j, i], [cb, SIDES + i, SIDES + j]);
    }
  } else {
    const hw = (c.wMm > 0 ? c.wMm : 50) / 2000;
    const hh = (c.hMm > 0 ? c.hMm : 50) / 2000;
    const corners = [[-hw, -hh], [hw, -hh], [hw, hh], [-hw, hh]];
    for (const [cu, cv] of corners) { verts.push(add(a, add(mul(u, cu), mul(v, cv)))); }
    for (const [cu, cv] of corners) { verts.push(add(b, add(mul(u, cu), mul(v, cv)))); }
    // 4 mặt bên + 2 đầu
    for (let i = 0; i < 4; i++) {
      const j = (i + 1) % 4;
      tris.push([i, 4 + i, 4 + j], [i, 4 + j, j]);
    }
    tris.push([0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7]);
  }
  return { verts, tris };
}

// ---------------------------------------------------------------- lượt 1: hộp bao toàn mô hình → offset_m
const gmin = [Infinity, Infinity, Infinity];
const gmax = [-Infinity, -Infinity, -Infinity];
for (const c of ds.curves) {
  for (const p of [toGl(c.x0, c.y0, c.z0), toGl(c.x1, c.y1, c.z1)]) {
    for (let k = 0; k < 3; k++) { if (p[k] < gmin[k]) gmin[k] = p[k]; if (p[k] > gmax[k]) gmax[k] = p[k]; }
  }
}
const round6 = (x) => Math.round(x * 1e6) / 1e6;
const offset_m = [round6((gmin[0] + gmax[0]) / 2), round6(gmin[1]), round6((gmin[2] + gmax[2]) / 2)];

// ---------------------------------------------------------------- vật liệu (một danh sách cho mọi tile; mục cuối = xám mặc định)
const srgbToLinear = (c) => (c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4));
function materialOf(hex, name) {
  const r = parseInt(hex.slice(1, 3), 16) / 255, g = parseInt(hex.slice(3, 5), 16) / 255, b = parseInt(hex.slice(5, 7), 16) / 255;
  return { name, pbrMetallicRoughness: { baseColorFactor: [round6(srgbToLinear(r)), round6(srgbToLinear(g)), round6(srgbToLinear(b)), 1], metallicFactor: 0, roughnessFactor: 0.85 }, doubleSided: true };
}
const materials = [...systems.map((s) => materialOf(systemMeta(s).color, systemDisplayName(s))), materialOf(systemMeta('').color, 'Không ghi hệ'), materialOf('#9AA3B5', 'mặc định')];
const materialIndexOf = (sys) => (sys === '' ? systems.length : sysIndex.get(sys));

// ---------------------------------------------------------------- lượt 2: gom theo tầng (tile) và hệ (primitive)
const byLevel = new Map();                                     // levelPos → curves[]
for (const c of ds.curves) {
  if (c.levelIndex < 0) { throw new Error(`Đoạn ${c.id} không có tầng — gói v1 cần tầng cho tile; dừng.`); }
  const lp = levelPos.get(c.levelIndex);
  if (!byLevel.has(lp)) byLevel.set(lp, []);
  byLevel.get(lp).push(c);
}

const groups = [];
const tileOfElement = new Int32Array(N).fill(-1);
let totalTriangles = 0;
fs.mkdirSync(path.join(OUT, 'viewer', 'props'), { recursive: true });
fs.mkdirSync(path.join(OUT, 'viewer', 'table'), { recursive: true });

function writeGlb(file, groupIndex, curvesInTile) {
  // một primitive mỗi hệ; phần tử xếp liền nhau theo hệ rồi theo chỉ số để runsOf() của engine gọn
  const bySys = new Map();
  for (const c of curvesInTile) { const k = c.system; if (!bySys.has(k)) bySys.set(k, []); bySys.get(k).push(c); }
  const bufParts = [];
  let byteOffset = 0;
  const bufferViews = [];
  const accessors = [];
  const meshes = [];
  const nodes = [];
  const bmin = [Infinity, Infinity, Infinity];
  const bmax = [-Infinity, -Infinity, -Infinity];
  let tileTris = 0;
  const pad4 = (n) => (4 - (n % 4)) % 4;
  function pushView(buf, target) {
    const idx = bufferViews.length;
    bufferViews.push({ buffer: 0, byteOffset, byteLength: buf.byteLength, ...(target ? { target } : {}) });
    bufParts.push(buf);
    byteOffset += buf.byteLength;
    const p = pad4(buf.byteLength);
    if (p) { bufParts.push(Buffer.alloc(p)); byteOffset += p; }
    return idx;
  }
  for (const [sys, list] of [...bySys.entries()].sort((a, b) => materialIndexOf(a[0]) - materialIndexOf(b[0]))) {
    list.sort((a, b) => a.index - b.index);
    const positions = [];
    const ids = [];
    const indices = [];
    const pmin = [Infinity, Infinity, Infinity];
    const pmax = [-Infinity, -Infinity, -Infinity];
    for (const c of list) {
      const { verts, tris } = segmentMesh(c);
      const base = positions.length / 3;
      for (const v of verts) {
        const p = [v[0] - offset_m[0], v[1] - offset_m[1], v[2] - offset_m[2]];
        positions.push(p[0], p[1], p[2]);
        ids.push(c.index);
        for (let k = 0; k < 3; k++) { if (p[k] < pmin[k]) pmin[k] = p[k]; if (p[k] > pmax[k]) pmax[k] = p[k]; }
      }
      for (const t of tris) { indices.push(base + t[0], base + t[1], base + t[2]); }
      tileOfElement[c.index] = groupIndex;
    }
    const pos = new Float32Array(positions);
    const idArr = new Float32Array(ids);
    const useU32 = pos.length / 3 > 65535;
    const idx = useU32 ? new Uint32Array(indices) : new Uint16Array(indices);
    // min/max tính trên float32 đã ghi để không lệch
    const fmin = [Infinity, Infinity, Infinity], fmax = [-Infinity, -Infinity, -Infinity];
    for (let i = 0; i < pos.length; i += 3) { for (let k = 0; k < 3; k++) { const v = pos[i + k]; if (v < fmin[k]) fmin[k] = v; if (v > fmax[k]) fmax[k] = v; } }
    for (let k = 0; k < 3; k++) { if (fmin[k] < bmin[k]) bmin[k] = fmin[k]; if (fmax[k] > bmax[k]) bmax[k] = fmax[k]; }
    const vPos = pushView(Buffer.from(pos.buffer), 34962);
    const vId = pushView(Buffer.from(idArr.buffer), 34962);
    const vIdx = pushView(Buffer.from(idx.buffer), 34963);
    const aPos = accessors.length; accessors.push({ bufferView: vPos, componentType: 5126, count: pos.length / 3, type: 'VEC3', min: fmin, max: fmax });
    const aId = accessors.length; accessors.push({ bufferView: vId, componentType: 5126, count: idArr.length, type: 'SCALAR' });
    const aIdx = accessors.length; accessors.push({ bufferView: vIdx, componentType: useU32 ? 5125 : 5123, count: idx.length, type: 'SCALAR' });
    const m = meshes.length;
    meshes.push({ name: sys === '' ? 'khong-ghi-he' : sys, primitives: [{ attributes: { POSITION: aPos, _ID: aId }, indices: aIdx, material: materialIndexOf(sys), mode: 4 }] });
    nodes.push({ mesh: m, name: sys === '' ? 'khong-ghi-he' : sys });
    tileTris += idx.length / 3;
  }
  const bin = Buffer.concat(bufParts);
  const doc = {
    asset: { version: '2.0', generator: GENERATOR, extras: { group: groupIndex, offset_m, index: '../' + INDEX_FILE } },
    buffers: [{ byteLength: bin.byteLength }],
    bufferViews, accessors, materials, meshes, nodes,
    scenes: [{ nodes: nodes.map((_, i) => i) }],
    scene: 0
  };
  let jsonBuf = Buffer.from(JSON.stringify(doc), 'utf8');
  const jp = pad4(jsonBuf.byteLength);
  if (jp) jsonBuf = Buffer.concat([jsonBuf, Buffer.alloc(jp, 0x20)]);
  const header = Buffer.alloc(12);
  const total = 12 + 8 + jsonBuf.byteLength + 8 + bin.byteLength;
  header.write('glTF', 0, 'ascii'); header.writeUInt32LE(2, 4); header.writeUInt32LE(total, 8);
  const ch0 = Buffer.alloc(8); ch0.writeUInt32LE(jsonBuf.byteLength, 0); ch0.write('JSON', 4, 'ascii');
  const ch1 = Buffer.alloc(8); ch1.writeUInt32LE(bin.byteLength, 0); ch1.write('BIN\0', 4, 'latin1');
  const out = Buffer.concat([header, ch0, jsonBuf, ch1, bin]);
  fs.writeFileSync(file, out);
  return { bytes: out.byteLength, triangles: tileTris, bounds: [...bmin, ...bmax] };
}

for (const [lp, list] of [...byLevel.entries()].sort((a, b) => a[0] - b[0])) {
  const level = levelsSorted[lp];
  const file = `t${SLOT}_${level.id}.glb`;
  const gi = groups.length;
  const r = writeGlb(path.join(OUT, 'viewer', file), gi, list);
  totalTriangles += r.triangles;
  groups.push({ slot: SLOT, name: `${LINK_NAME} · ${level.name}`, storey: level.name, elev: level.elevMm, file, elements: list.length, triangles: r.triangles, instances: 0, bytes: r.bytes, bounds: r.bounds.map(round6) });
}

// ---------------------------------------------------------------- tệp phụ theo phần tử
const elcat = new Uint32Array(N);
const ellevel = new Uint16Array(N);
const elsys = new Uint16Array(N);
const eldisc = new Uint8Array(N).fill(2);                      // 2 = MEPF
const levelCount = new Array(levelsSorted.length).fill(0);
const sysCount = new Array(systems.length).fill(0);
const catCount = new Array(categories.length).fill(0);
for (const c of ds.curves) {
  const ci = catIndex.get(c.category);
  elcat[c.index] = (ci & 0xffff) | ((0 & 0xffff) << 16);     // link 0 (16 bit cao)
  catCount[ci] += 1;
  const lp = levelPos.get(c.levelIndex);
  ellevel[c.index] = lp; levelCount[lp] += 1;
  if (c.system === '') { elsys[c.index] = 0xffff; } else { const si = sysIndex.get(c.system); elsys[c.index] = si; sysCount[si] += 1; }
}
const V = (f) => path.join(OUT, 'viewer', f);
fs.writeFileSync(V('elcat.bin'), Buffer.from(elcat.buffer));
fs.writeFileSync(V('ellevel.bin'), Buffer.from(ellevel.buffer));
fs.writeFileSync(V('elsys.bin'), Buffer.from(elsys.buffer));
fs.writeFileSync(V('eldisc.bin'), Buffer.from(eldisc.buffer));
const levelsJson = levelsSorted.map((l, i) => ({ name: l.name, elev: l.elevMm, n: levelCount[i] }));
fs.writeFileSync(V('levels.json'), JSON.stringify(levelsJson));
const systemsJson = systems.map((s, i) => {
  const cats = new Set(ds.curves.filter((c) => c.system === s).map((c) => c.category));
  const cls = cats.size === 1 ? CLS_OF_CAT[[...cats][0]] || [...cats][0] : 'Mixed';
  const meta = systemMeta(s);
  return { cls, type: meta.label || s, name: s, abbr: s, n: sysCount[i] };
});
fs.writeFileSync(V('systems.json'), JSON.stringify(systemsJson));

// ---------------------------------------------------------------- thuộc tính (props/<n>.json, types.json) và elements.tsv
/** GlobalId 22 ký tự kiểu IFC, TỔNG HỢP từ ElementId (không phải GUID IFC thật — TSV không có). */
const B64 = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$';
function syntheticGuid(elementId) {
  const h = createHash('sha1').update(`${MODEL_ID}:${elementId}`).digest();
  let bits = 0n;
  for (let i = 0; i < 16; i++) { bits = (bits << 8n) | BigInt(h[i]); }
  let out = '';
  for (let i = 0; i < 22; i++) { out = B64[Number(bits & 63n)] + out; bits >>= 6n; }
  return out;
}
const sizeOf = (c) => (c.dMm > 0 ? `Ø${c.dMm}` : `${c.wMm}×${c.hMm}`);
const typeOf = (c) => CAT_LABEL[c.category] || c.category;
const blockOf = (c) => ds.levels[c.levelIndex].block || '';
const props = [];
const tsvRows = [];
const tableRows = categories.map(() => []);
for (const c of ds.curves) {
  const level = ds.levels[c.levelIndex];
  const name = `${c.system || '(không ghi hệ)'} ${sizeOf(c)}`;
  const guid = syntheticGuid(c.id);
  props.push({
    g: guid, id: Number(c.id), n: name, t: typeOf(c), c: c.category, ty: null,
    ps: {
      'Đo từ Revit (TSV)': {
        'Hệ': c.system || '(không ghi hệ)',
        'Tên hệ (quy ước)': systemDisplayName(c.system),
        'Tầng (ref_level)': level.name,
        'Cao độ tầng': `${level.elevMm} mm`,
        'Khối': blockOf(c),
        'Chiều dài': `${c.lengthMm} mm`,
        'Kích thước': sizeOf(c) + ' mm',
        'Loại': typeOf(c),
        'Điểm đầu (x, y, z)': `${c.x0}, ${c.y0}, ${c.z0} m`,
        'Điểm cuối (x, y, z)': `${c.x1}, ${c.y1}, ${c.z1} m`
      },
      'Ghi chú': { 'Nguồn': 'mep-curve-facts-M-20261222.tsv', 'GlobalId': 'tổng hợp từ ElementId, không phải GUID IFC' }
    }
  });
  tsvRows.push([guid, String(c.id), '', c.category, name, '1', '1', ''].join('\t'));
  tableRows[catIndex.get(c.category)].push([c.index, tileOfElement[c.index], c.id, name, `${typeOf(c)} : ${sizeOf(c)}`, c.system || '', level.name, c.lengthMm, sizeOf(c), blockOf(c)].join('\t'));
}
for (let n = 0; n * PACK < N; n++) {
  fs.writeFileSync(V(`props/${n}.json`), JSON.stringify(props.slice(n * PACK, (n + 1) * PACK)));
}
fs.writeFileSync(V('props/types.json'), '{}');
const TABLE_HEAD = ['#', 'tile', 'ElementId', 'Tên', 'Family : Type', 'Hệ', 'Tầng', 'Chiều dài (mm)', 'Kích thước (mm)', 'Khối'];
const table = categories.map((name, k) => {
  fs.writeFileSync(V(`table/${k}.tsv`), TABLE_HEAD.join('\t') + '\n' + tableRows[k].join('\n') + '\n');
  return { name, n: catCount[k], file: `table/${k}.tsv`, cols: TABLE_HEAD.length - 5 };
});
fs.writeFileSync(path.join(OUT, INDEX_FILE), 'guid\trevit_id\ttag\tcategory\tname\tgeom\tprops\tunique_id\n' + tsvRows.join('\n') + '\n');

// ---------------------------------------------------------------- manifest
const manifest = {
  offset_m,
  index: '../' + INDEX_FILE,
  props: 'props/',
  pack: PACK,
  table,
  levels: levelsJson.length,
  systems: systemsJson.length,
  disciplines: [{ key: 'ARC', name: 'Kiến trúc', n: 0 }, { key: 'STR', name: 'Kết cấu', n: 0 }, { key: 'MEPF', name: 'Cơ điện', n: N }],
  links: [{ slot: SLOT, name: LINK_NAME, discipline: 'MEPF' }],
  groups,
  coords: null,
  lp_lab: {
    generator: GENERATOR,
    source: raw.nguon,
    note: 'Gói sinh từ số đo ống (hai đầu + tiết diện), không có co/tê/phụ kiện/thiết bị; GlobalId tổng hợp từ ElementId.',
    sides: SIDES,
    blocks: Object.fromEntries(BLOCKS.map((b) => [b, ds.levels.filter((l) => l.block === b).map((l) => l.name)]))
  }
};
fs.writeFileSync(V('manifest.json'), JSON.stringify(manifest, null, 1));

const bytes = groups.reduce((t, g) => t + g.bytes, 0);
const totalLenM = ds.curves.reduce((t, c) => t + c.lengthMm, 0) / 1000;
console.log(JSON.stringify({
  out: OUT, elements: N, triangles: totalTriangles, tiles: groups.length, glb_bytes: bytes,
  levels: levelsJson.length, systems: systemsJson.length, categories: table.map((t) => `${t.name}:${t.n}`),
  total_length_m: Math.round(totalLenM * 1000) / 1000, offset_m
}));

// KHÁC BIỆT SO VỚI GÓI DO ADD-IN XUẤT (glb::write_viewer):
// - Không meshopt / không lượng tử hoá (extensionsRequired rỗng) — bộ đọc và bộ kiểm đều chấp nhận.
// - Không node instanced; mọi phần tử là mesh gộp theo (tầng × hệ) có _ID.
// - Không co, tê, giảm, phụ kiện, không thiết bị cơ khí (TSV thiết bị không có toạ độ x, y): 7.399 đoạn thẳng.
// - GlobalId tổng hợp; unique_id trống; không có coords.json; elaxis/eltype/pindex/markers không ghi (đều tuỳ chọn).
// - slot = 1 cố định; tầng theo ref_level của Revit (33 cao độ), không gán lại theo z.
