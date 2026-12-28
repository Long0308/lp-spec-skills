// data.ts — kiểu dữ liệu đo từ mô hình Revit + các hàm gộp THUẦN (không three, không DOM).
// Tệp này không import gì để `node --test` nạp thẳng (Node 24 bỏ kiểu TS khi chạy).
// Mọi số ở đây là số đo chép từ TSV; thứ duy nhất do người viết quyết là BẢNG ÁNH XẠ TẦNG
// (LEVEL_MAP) và BẢNG TÊN HỆ (SYSTEM_META) — cả hai đều ghi rõ chỗ nào là suy đoán.

export type Block = 'Tầng hầm' | 'Khối đế' | 'Khối tháp' | 'Mái';

/** Thứ tự khối từ thấp lên cao, tên đúng như trường `khoi` của dữ liệu báo giá (web/data/da1.js). */
export const BLOCKS: readonly Block[] = ['Tầng hầm', 'Khối đế', 'Khối tháp', 'Mái'];

/** Mã ngắn dùng trên URL (?khoi=) cho từng khối. */
export const BLOCK_SLUG: Readonly<Record<Block, string>> = {
  'Tầng hầm': 'ham',
  'Khối đế': 'de',
  'Khối tháp': 'thap',
  'Mái': 'mai'
};

export function blockFromSlug(slug: string | null | undefined): Block | null {
  if (!slug) { return null; }
  for (const b of BLOCKS) { if (BLOCK_SLUG[b] === slug) { return b; } }
  return null;
}

// ------------------------------------------------------------------ dữ liệu thô (da1-lab.js)

export interface RawLevel { id: string; name: string; elev_mm: number }

export interface RawCurves {
  n: number;
  id: string[];
  cat: number[];
  sys: number[];
  lvl: number[];
  /** x0,y0,z0,x1,y1,z1 theo cm, 6 số một đoạn. */
  p: number[];
  len: number[];
  w: number[];
  h: number[];
  d: number[];
}

export interface RawEquipment {
  n: number;
  id: string[];
  family: number[];
  type: number[];
  lvl: number[];
  z_mm: Array<number | null>;
  sys: string[];
}

export interface RawLabData {
  ma: string;
  nguon: { thu_muc: string; tep: Record<string, string>; so_dong: Record<string, number>; ngay_xuat: string };
  canh_bao: string[];
  levels: RawLevel[];
  systems: string[];
  categories: string[];
  curves: RawCurves;
  families: string[];
  types: string[];
  equipment: RawEquipment;
}

// ------------------------------------------------------------------ ánh xạ tầng (TƯỜNG MINH)

export interface LevelMapEntry {
  block: Block | null;
  /** Tên tầng trong dữ liệu báo giá (`tang[].ten`), null nếu không có tầng báo giá tương ứng. */
  quoteFloor: string | null;
  /** Ghi chú cho chỗ nào là suy đoán hoặc không khớp. */
  note?: string;
}

/**
 * Tên tầng trong TSV (Revit) → khối + tên tầng báo giá.
 * Quy tắc đã dùng: B1..B3 là tầng hầm; TẦNG 1..6 là khối đế; TẦNG 7..27 là khối tháp (theo trường
 * `khoi` của web/data/da1.js); TẦNG MÁI và MÁI TUM gộp vào khối Mái.
 * SUY ĐOÁN: "TẦNG MÁI" ↔ "Tầng kỹ thuật mái" (tên khác nhau, chọn vì cùng là tầng mái duy nhất có
 * diện tích trong báo giá). "MÁI TUM" và "SÂN ĐƯỜNG" không có tầng báo giá; MÁI TUM vẫn được tính
 * vào khối Mái khi gộp mét ống theo khối.
 */
export const LEVEL_MAP: Readonly<Record<string, LevelMapEntry>> = {
  'B3': { block: 'Tầng hầm', quoteFloor: 'Tầng hầm 3' },
  'B2': { block: 'Tầng hầm', quoteFloor: 'Tầng hầm 2' },
  'B1': { block: 'Tầng hầm', quoteFloor: 'Tầng hầm 1' },
  'SÂN ĐƯỜNG': { block: null, quoteFloor: null, note: 'Cao độ sân đường −0,7 m: không có tầng báo giá, không có ống hay thiết bị gán vào.' },
  'TẦNG 1': { block: 'Khối đế', quoteFloor: 'Tầng 1' },
  'TẦNG 2': { block: 'Khối đế', quoteFloor: 'Tầng 2' },
  'TẦNG 3': { block: 'Khối đế', quoteFloor: 'Tầng 3' },
  'TẦNG 4': { block: 'Khối đế', quoteFloor: 'Tầng 4' },
  'TẦNG 5': { block: 'Khối đế', quoteFloor: 'Tầng 5' },
  'TẦNG 6': { block: 'Khối đế', quoteFloor: 'Tầng 6' },
  'TẦNG 7': { block: 'Khối tháp', quoteFloor: 'Tầng 7' },
  'TẦNG 8': { block: 'Khối tháp', quoteFloor: 'Tầng 8' },
  'TẦNG 9': { block: 'Khối tháp', quoteFloor: 'Tầng 9' },
  'TẦNG 10': { block: 'Khối tháp', quoteFloor: 'Tầng 10' },
  'TẦNG 11': { block: 'Khối tháp', quoteFloor: 'Tầng 11' },
  'TẦNG 12': { block: 'Khối tháp', quoteFloor: 'Tầng 12' },
  'TẦNG 13': { block: 'Khối tháp', quoteFloor: 'Tầng 13' },
  'TẦNG 14': { block: 'Khối tháp', quoteFloor: 'Tầng 14' },
  'TẦNG 15': { block: 'Khối tháp', quoteFloor: 'Tầng 15' },
  'TẦNG 16': { block: 'Khối tháp', quoteFloor: 'Tầng 16' },
  'TẦNG 17': { block: 'Khối tháp', quoteFloor: 'Tầng 17' },
  'TẦNG 18': { block: 'Khối tháp', quoteFloor: 'Tầng 18' },
  'TẦNG 19': { block: 'Khối tháp', quoteFloor: 'Tầng 19' },
  'TẦNG 20': { block: 'Khối tháp', quoteFloor: 'Tầng 20' },
  'TẦNG 21': { block: 'Khối tháp', quoteFloor: 'Tầng 21' },
  'TẦNG 22': { block: 'Khối tháp', quoteFloor: 'Tầng 22' },
  'TẦNG 23': { block: 'Khối tháp', quoteFloor: 'Tầng 23' },
  'TẦNG 24': { block: 'Khối tháp', quoteFloor: 'Tầng 24' },
  'TẦNG 25': { block: 'Khối tháp', quoteFloor: 'Tầng 25' },
  'TẦNG 26': { block: 'Khối tháp', quoteFloor: 'Tầng 26' },
  'TẦNG 27': { block: 'Khối tháp', quoteFloor: 'Tầng 27' },
  'TẦNG MÁI': { block: 'Mái', quoteFloor: 'Tầng kỹ thuật mái', note: 'SUY ĐOÁN: "TẦNG MÁI" (Revit) ↔ "Tầng kỹ thuật mái" (báo giá) — tên khác nhau.' },
  'MÁI TUM': { block: 'Mái', quoteFloor: null, note: 'Không có tầng báo giá riêng; mét ống và thiết bị ở đây được gộp vào khối Mái.' }
};

/** Mã URL cho tên tầng: "TẦNG 7" → "tang-7", "B3" → "b3", "TẦNG MÁI" → "tang-mai". */
export function slugOfLevelName(name: string): string {
  return name
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/đ/g, 'd').replace(/Đ/g, 'D')
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '');
}

// ------------------------------------------------------------------ tên và màu hệ

export interface SystemMeta {
  abbr: string;
  /** Tên tiếng Việt; null nghĩa là chưa đối chiếu được viết tắt → giao diện chỉ hiện viết tắt. */
  label: string | null;
  group: string;
  color: string;
  /** Nguồn của tên: 'quy-uoc' = suy từ quy ước viết tắt HVAC thông dụng + tên quạt trong TSV, chưa đối chiếu chú giải bản vẽ. */
  source: 'quy-uoc' | 'chua-ro' | 'du-lieu';
}

/**
 * Bảng tên hệ. Màu chỉ dùng dải lam, tím, lục, đỏ, xám (không cam, vàng, be).
 * Tên tiếng Việt là QUY ƯỚC viết tắt HVAC thông dụng, có đối chiếu với tên quạt trong TSV
 * (PAF = quạt tăng áp đi với PAD, SEAF = quạt hút khói đi với SEAD, FAF với FAD, EAF với EAD).
 * OAD, KEAD, TEAD: chưa đối chiếu được → để nguyên viết tắt.
 */
export const SYSTEM_META: readonly SystemMeta[] = [
  { abbr: 'SAD', label: 'Gió cấp', group: 'Gió cấp – hồi – tươi', color: '#0B4FD9', source: 'quy-uoc' },
  { abbr: 'RAD', label: 'Gió hồi', group: 'Gió cấp – hồi – tươi', color: '#5B9BF5', source: 'quy-uoc' },
  { abbr: 'FAD', label: 'Gió tươi', group: 'Gió cấp – hồi – tươi', color: '#3E8914', source: 'quy-uoc' },
  { abbr: 'EAD', label: 'Gió thải', group: 'Gió thải', color: '#6B7A99', source: 'quy-uoc' },
  { abbr: 'SEAD', label: 'Hút khói', group: 'Hút khói – tăng áp', color: '#D00000', source: 'quy-uoc' },
  { abbr: 'PAD', label: 'Tăng áp', group: 'Hút khói – tăng áp', color: '#9B2C6F', source: 'quy-uoc' },
  { abbr: 'GAS', label: 'Ống gas lạnh', group: 'Ống gas lạnh', color: '#6A3FD6', source: 'quy-uoc' },
  { abbr: 'CD', label: 'Nước ngưng', group: 'Nước ngưng', color: '#9D9BF5', source: 'quy-uoc' },
  { abbr: 'OAD', label: null, group: 'Hệ gió khác (viết tắt chưa đối chiếu)', color: '#2E9E6B', source: 'chua-ro' },
  { abbr: 'TEAD', label: null, group: 'Hệ gió khác (viết tắt chưa đối chiếu)', color: '#8E97B3', source: 'chua-ro' },
  { abbr: 'KEAD', label: null, group: 'Hệ gió khác (viết tắt chưa đối chiếu)', color: '#3A3F5C', source: 'chua-ro' },
  { abbr: '', label: 'Không ghi hệ (máng cáp)', group: 'Máng cáp', color: '#AEB7CC', source: 'du-lieu' }
];

/** Màu cho hệ không có trong bảng (phòng khi dữ liệu dự án khác). */
export const UNKNOWN_SYSTEM_COLOR = '#5C6795';

export function systemMeta(abbr: string): SystemMeta {
  for (const m of SYSTEM_META) { if (m.abbr === abbr) { return m; } }
  return { abbr, label: null, group: 'Hệ khác', color: UNKNOWN_SYSTEM_COLOR, source: 'chua-ro' };
}

/** Chữ hiện trên giao diện: "SAD · Gió cấp" hoặc chỉ "OAD" khi chưa rõ nghĩa. */
export function systemDisplayName(abbr: string): string {
  const m = systemMeta(abbr);
  if (abbr === '') { return m.label || '(trống)'; }
  return m.label ? `${abbr} · ${m.label}` : abbr;
}

// ------------------------------------------------------------------ dữ liệu đã giải mã

export interface LabLevel {
  index: number;
  id: string;
  name: string;
  elevMm: number;
  slug: string;
  block: Block | null;
  quoteFloor: string | null;
  mapNote: string | null;
  /** true nếu tên tầng không có trong LEVEL_MAP. */
  unmapped: boolean;
}

export interface LabCurve {
  index: number;
  id: string;
  category: string;
  system: string;
  levelIndex: number;
  /** Toạ độ theo mét (hệ Revit: x, y mặt bằng; z cao độ). */
  x0: number; y0: number; z0: number;
  x1: number; y1: number; z1: number;
  lengthMm: number;
  wMm: number;
  hMm: number;
  dMm: number;
}

export interface LabEquipment {
  index: number;
  id: string;
  family: string;
  type: string;
  levelIndex: number;
  zMm: number | null;
  system: string;
}

export interface LabDataset {
  ma: string;
  sourceDir: string;
  sourceFiles: Record<string, string>;
  exportedOn: string;
  warnings: string[];
  levels: LabLevel[];
  curves: LabCurve[];
  equipment: LabEquipment[];
  systems: string[];
  categories: string[];
}

/** Giải mã da1-lab.js (cột) thành mảng đối tượng; toạ độ cm → m. */
export function decodeDataset(raw: RawLabData): LabDataset {
  const levels: LabLevel[] = raw.levels.map((l, index) => {
    const entry = LEVEL_MAP[l.name];
    return {
      index,
      id: l.id,
      name: l.name,
      elevMm: l.elev_mm,
      slug: slugOfLevelName(l.name),
      block: entry ? entry.block : null,
      quoteFloor: entry ? entry.quoteFloor : null,
      mapNote: entry && entry.note ? entry.note : null,
      unmapped: !entry
    };
  });
  const c = raw.curves;
  const curves: LabCurve[] = new Array(c.n);
  for (let i = 0; i < c.n; i++) {
    const o = i * 6;
    curves[i] = {
      index: i,
      id: c.id[i],
      category: raw.categories[c.cat[i]],
      system: raw.systems[c.sys[i]],
      levelIndex: c.lvl[i],
      x0: c.p[o] / 100, y0: c.p[o + 1] / 100, z0: c.p[o + 2] / 100,
      x1: c.p[o + 3] / 100, y1: c.p[o + 4] / 100, z1: c.p[o + 5] / 100,
      lengthMm: c.len[i],
      wMm: c.w[i],
      hMm: c.h[i],
      dMm: c.d[i]
    };
  }
  const e = raw.equipment;
  const equipment: LabEquipment[] = new Array(e.n);
  for (let i = 0; i < e.n; i++) {
    equipment[i] = {
      index: i,
      id: e.id[i],
      family: raw.families[e.family[i]],
      type: raw.types[e.type[i]],
      levelIndex: e.lvl[i],
      zMm: e.z_mm[i],
      system: e.sys[i]
    };
  }
  return {
    ma: raw.ma,
    sourceDir: raw.nguon.thu_muc,
    sourceFiles: raw.nguon.tep,
    exportedOn: raw.nguon.ngay_xuat,
    warnings: raw.canh_bao.slice(),
    levels,
    curves,
    equipment,
    systems: raw.systems.slice(),
    categories: raw.categories.slice()
  };
}

// ------------------------------------------------------------------ tra cứu

/** Tìm tầng theo mã URL ("tang-7"), tên Revit ("TẦNG 7") hoặc tên báo giá ("Tầng 7"). */
export function findLevel(ds: LabDataset, key: string | null | undefined): LabLevel | null {
  if (!key) { return null; }
  const k = key.trim();
  const slug = slugOfLevelName(k);
  for (const l of ds.levels) {
    if (l.slug === slug || l.name === k || (l.quoteFloor !== null && l.quoteFloor === k)) { return l; }
  }
  // tên báo giá không dấu / khác hoa thường
  for (const l of ds.levels) {
    if (l.quoteFloor !== null && slugOfLevelName(l.quoteFloor) === slug) { return l; }
  }
  return null;
}

/** Các tầng xếp theo cao độ tăng dần. */
export function levelsByElevation(ds: LabDataset): LabLevel[] {
  return ds.levels.slice().sort((a, b) => a.elevMm - b.elevMm);
}

// ------------------------------------------------------------------ gộp

export interface Bounds {
  minX: number; maxX: number;
  minY: number; maxY: number;
  minZ: number; maxZ: number;
}

export function emptyBounds(): Bounds {
  return { minX: Infinity, maxX: -Infinity, minY: Infinity, maxY: -Infinity, minZ: Infinity, maxZ: -Infinity };
}

export function extendBounds(b: Bounds, x: number, y: number, z: number): void {
  if (x < b.minX) { b.minX = x; }
  if (x > b.maxX) { b.maxX = x; }
  if (y < b.minY) { b.minY = y; }
  if (y > b.maxY) { b.maxY = y; }
  if (z < b.minZ) { b.minZ = z; }
  if (z > b.maxZ) { b.maxZ = z; }
}

export function boundsValid(b: Bounds): boolean {
  return b.minX <= b.maxX && b.minY <= b.maxY && b.minZ <= b.maxZ;
}

/** Hộp bao (m) của một tập đoạn; null nếu tập rỗng. */
export function curveBounds(curves: Iterable<LabCurve>): Bounds | null {
  const b = emptyBounds();
  for (const c of curves) {
    extendBounds(b, c.x0, c.y0, c.z0);
    extendBounds(b, c.x1, c.y1, c.z1);
  }
  return boundsValid(b) ? b : null;
}

export interface LevelSummary {
  level: LabLevel;
  curveCount: number;
  lengthMm: number;
  lengthBySystem: Record<string, number>;
  countBySystem: Record<string, number>;
  equipmentCount: number;
  equipmentByFamily: Record<string, number>;
  /** Hộp bao x-y-z (m) của tuyến ống thuộc tầng; null nếu tầng không có đoạn nào. */
  bounds: Bounds | null;
}

/** Gộp theo tầng (theo thứ tự `ds.levels`). */
export function summarizeLevels(ds: LabDataset): LevelSummary[] {
  const out: LevelSummary[] = ds.levels.map((level) => ({
    level,
    curveCount: 0,
    lengthMm: 0,
    lengthBySystem: {},
    countBySystem: {},
    equipmentCount: 0,
    equipmentByFamily: {},
    bounds: null
  }));
  const boxes: Bounds[] = ds.levels.map(() => emptyBounds());
  for (const c of ds.curves) {
    if (c.levelIndex < 0) { continue; }
    const s = out[c.levelIndex];
    s.curveCount += 1;
    s.lengthMm += c.lengthMm;
    s.lengthBySystem[c.system] = (s.lengthBySystem[c.system] || 0) + c.lengthMm;
    s.countBySystem[c.system] = (s.countBySystem[c.system] || 0) + 1;
    const b = boxes[c.levelIndex];
    extendBounds(b, c.x0, c.y0, c.z0);
    extendBounds(b, c.x1, c.y1, c.z1);
  }
  for (const e of ds.equipment) {
    if (e.levelIndex < 0) { continue; }
    const s = out[e.levelIndex];
    s.equipmentCount += 1;
    s.equipmentByFamily[e.family] = (s.equipmentByFamily[e.family] || 0) + 1;
  }
  out.forEach((s, i) => { s.bounds = boundsValid(boxes[i]) ? boxes[i] : null; });
  return out;
}

export interface BlockSummary {
  block: Block;
  levels: LabLevel[];
  curveCount: number;
  lengthMm: number;
  lengthBySystem: Record<string, number>;
  equipmentCount: number;
}

export interface BlockReport {
  byBlock: Record<Block, BlockSummary>;
  /** Đoạn/thiết bị không gán được vào khối (tầng không có trong LEVEL_MAP hoặc không có tầng). */
  unassignedCurves: number;
  unassignedLengthMm: number;
  unassignedEquipment: number;
}

/** Gộp theo khối qua LEVEL_MAP. */
export function summarizeBlocks(ds: LabDataset): BlockReport {
  const byBlock = {} as Record<Block, BlockSummary>;
  for (const b of BLOCKS) {
    byBlock[b] = { block: b, levels: [], curveCount: 0, lengthMm: 0, lengthBySystem: {}, equipmentCount: 0 };
  }
  for (const l of ds.levels) { if (l.block) { byBlock[l.block].levels.push(l); } }
  let unassignedCurves = 0;
  let unassignedLengthMm = 0;
  let unassignedEquipment = 0;
  for (const c of ds.curves) {
    const block = c.levelIndex >= 0 ? ds.levels[c.levelIndex].block : null;
    if (!block) { unassignedCurves += 1; unassignedLengthMm += c.lengthMm; continue; }
    const s = byBlock[block];
    s.curveCount += 1;
    s.lengthMm += c.lengthMm;
    s.lengthBySystem[c.system] = (s.lengthBySystem[c.system] || 0) + c.lengthMm;
  }
  for (const e of ds.equipment) {
    const block = e.levelIndex >= 0 ? ds.levels[e.levelIndex].block : null;
    if (!block) { unassignedEquipment += 1; continue; }
    byBlock[block].equipmentCount += 1;
  }
  return { byBlock, unassignedCurves, unassignedLengthMm, unassignedEquipment };
}

export interface SystemSummary {
  system: string;
  curveCount: number;
  lengthMm: number;
  categories: Record<string, number>;
}

/** Gộp theo hệ, xếp theo mét giảm dần. */
export function summarizeSystems(ds: LabDataset): SystemSummary[] {
  const map = new Map<string, SystemSummary>();
  for (const c of ds.curves) {
    let s = map.get(c.system);
    if (!s) { s = { system: c.system, curveCount: 0, lengthMm: 0, categories: {} }; map.set(c.system, s); }
    s.curveCount += 1;
    s.lengthMm += c.lengthMm;
    s.categories[c.category] = (s.categories[c.category] || 0) + 1;
  }
  return Array.from(map.values()).sort((a, b) => b.lengthMm - a.lengthMm);
}

export function totalLengthMm(ds: LabDataset): number {
  let t = 0;
  for (const c of ds.curves) { t += c.lengthMm; }
  return t;
}

/** Dàn lạnh VRV: họ "IDU-VRV" hoặc "4 Way Cassette Unit-VRV" (đúng chữ trong TSV, không đoán rộng hơn). */
export function isVrvIndoorUnit(family: string): boolean {
  return family === 'IDU-VRV' || family === '4 Way Cassette Unit-VRV';
}

/** Số dàn lạnh VRV trong một khối (null = toàn mô hình). */
export function countVrvIndoor(ds: LabDataset, block: Block | null): number {
  let n = 0;
  for (const e of ds.equipment) {
    if (!isVrvIndoorUnit(e.family)) { continue; }
    if (block === null) { n += 1; continue; }
    const b = e.levelIndex >= 0 ? ds.levels[e.levelIndex].block : null;
    if (b === block) { n += 1; }
  }
  return n;
}

export interface MatchReport {
  /** Tầng Revit không có tầng báo giá tương ứng. */
  levelsWithoutQuote: LabLevel[];
  /** Tầng Revit không có trong LEVEL_MAP. */
  levelsUnmapped: LabLevel[];
  /** Tầng báo giá không có tầng Revit nào trỏ tới. */
  quoteFloorsWithoutLevel: string[];
  /** Các chỗ ánh xạ có ghi chú (suy đoán). */
  notes: Array<{ level: LabLevel; note: string }>;
  curvesWithoutLevel: number;
  equipmentWithoutLevel: number;
}

/** Đối chiếu tầng Revit ↔ tầng báo giá; mọi chỗ không khớp đều được liệt kê, không bỏ qua. */
export function matchReport(ds: LabDataset, quoteFloorNames: readonly string[]): MatchReport {
  const used = new Set<string>();
  const levelsWithoutQuote: LabLevel[] = [];
  const levelsUnmapped: LabLevel[] = [];
  const notes: Array<{ level: LabLevel; note: string }> = [];
  for (const l of ds.levels) {
    if (l.unmapped) { levelsUnmapped.push(l); }
    if (l.quoteFloor === null) { levelsWithoutQuote.push(l); } else { used.add(l.quoteFloor); }
    if (l.mapNote) { notes.push({ level: l, note: l.mapNote }); }
  }
  const quoteFloorsWithoutLevel = quoteFloorNames.filter((n) => !used.has(n));
  let curvesWithoutLevel = 0;
  for (const c of ds.curves) { if (c.levelIndex < 0) { curvesWithoutLevel += 1; } }
  let equipmentWithoutLevel = 0;
  for (const e of ds.equipment) { if (e.levelIndex < 0) { equipmentWithoutLevel += 1; } }
  return { levelsWithoutQuote, levelsUnmapped, quoteFloorsWithoutLevel, notes, curvesWithoutLevel, equipmentWithoutLevel };
}

// ------------------------------------------------------------------ khung tầng

export interface LevelFrame {
  level: LabLevel;
  /** Hình chữ nhật x-y (m) đã nới `padM`. */
  minX: number; maxX: number; minY: number; maxY: number;
  /** Tầng mà khung được mượn (tầng này không có ống); null nếu khung là của chính nó. */
  borrowedFrom: LabLevel | null;
}

/**
 * Khung mặt tầng = hộp bao x-y của tuyến ống thuộc tầng, nới `padM` mỗi phía.
 * Tầng không có ống: mượn khung của tầng gần nhất BÊN DƯỚI có ống (không có thì tầng gần nhất bên trên).
 * Khung này là phạm vi tuyến ống trong mô hình, KHÔNG phải biên sàn kiến trúc.
 */
export function levelFrames(ds: LabDataset, summaries: LevelSummary[], padM: number): LevelFrame[] {
  const byIndex = new Map<number, LevelSummary>();
  summaries.forEach((s) => byIndex.set(s.level.index, s));
  const sorted = levelsByElevation(ds);
  const frames: LevelFrame[] = [];
  for (const level of ds.levels) {
    const own = byIndex.get(level.index);
    let src: LevelSummary | null = own && own.bounds ? own : null;
    let borrowedFrom: LabLevel | null = null;
    if (!src) {
      const pos = sorted.findIndex((l) => l.index === level.index);
      for (let i = pos - 1; i >= 0 && !src; i--) {
        const s = byIndex.get(sorted[i].index);
        if (s && s.bounds) { src = s; borrowedFrom = sorted[i]; }
      }
      for (let i = pos + 1; i < sorted.length && !src; i++) {
        const s = byIndex.get(sorted[i].index);
        if (s && s.bounds) { src = s; borrowedFrom = sorted[i]; }
      }
    }
    if (!src || !src.bounds) { continue; }
    const b = src.bounds;
    frames.push({
      level,
      minX: b.minX - padM, maxX: b.maxX + padM,
      minY: b.minY - padM, maxY: b.maxY + padM,
      borrowedFrom
    });
  }
  return frames;
}

// ------------------------------------------------------------------ định dạng (tiếng Việt)

/** 14989.698 → "14.989,7" (digits chữ số thập phân). */
export function fmtNumber(n: number, digits = 1): string {
  const fixed = Math.abs(n).toFixed(digits);
  const parts = fixed.split('.');
  const intPart = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, '.');
  const frac = parts.length > 1 ? parts[1].replace(/0+$/, '') : '';
  return (n < 0 ? '−' : '') + intPart + (frac ? ',' + frac : '');
}

/** mm → "1.234,5 m". */
export function fmtMeters(mm: number, digits = 1): string {
  return fmtNumber(mm / 1000, digits) + ' m';
}
