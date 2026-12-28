// state.ts — trạng thái giao diện của lab + đọc/ghi URL. Thuần (không three, không DOM) để test được.
// URL: ?du-an=da1&tang=tang-7&he=SAD&che-do=tach&khoi=thap&phuong-an=3
import type { Block } from './data.ts';
import { blockFromSlug, BLOCK_SLUG } from './data.ts';

export type ViewMode = 'khoi' | 'tach' | 'cat' | 'mot-khoi';

export const VIEW_MODES: ReadonlyArray<{ id: ViewMode; label: string; hint: string }> = [
  { id: 'khoi', label: 'Nguyên khối', hint: 'Mọi tầng ở đúng cao độ project_elev_mm.' },
  { id: 'tach', label: 'Tách tầng', hint: 'Giãn khoảng cách giữa các tầng — quy ước hiển thị, không phải cao độ thật.' },
  { id: 'cat', label: 'Cắt lớp', hint: 'Mặt phẳng cắt đứng và cắt ngang, kéo được.' },
  { id: 'mot-khoi', label: 'Một khối', hint: 'Chỉ hiện hầm, đế, tháp hoặc mái.' }
];

export type CutAxis = 'x' | 'y';
export type QuoteOption = 1 | 2 | 3;

export interface LabState {
  project: string;
  mode: ViewMode;
  /** Mã tầng (slug) đang chọn, null = chưa chọn. */
  level: string | null;
  /** Viết tắt hệ đang "đi theo"; null = tất cả; '' = máng cáp không ghi hệ. */
  system: string | null;
  option: QuoteOption;
  /** Khối hiện khi mode = 'mot-khoi'. */
  block: Block;
  /** Khoảng giãn thêm giữa hai tầng kề nhau khi tách (m) — quy ước hiển thị. */
  explodeGap: number;
  cutAxis: CutAxis;
  /** Vị trí mặt cắt đứng, 0..1 dọc theo trục đã chọn (1 = không cắt). */
  cutVertical: number;
  /** Vị trí mặt cắt ngang, 0..1 theo cao độ (1 = không cắt). */
  cutHorizontal: number;
  /** Phóng đại tiết diện ống khi hiển thị (×1 = kích thước thật) — quy ước hiển thị. */
  sectionScale: number;
  showCenterlines: boolean;
  showLevelPlanes: boolean;
  showPulse: boolean;
}

export const DEFAULT_STATE: Readonly<LabState> = {
  project: 'da1',
  mode: 'khoi',
  level: null,
  system: null,
  option: 3,
  block: 'Khối tháp',
  explodeGap: 6,
  cutAxis: 'x',
  cutVertical: 1,
  cutHorizontal: 1,
  sectionScale: 1,
  showCenterlines: true,
  showLevelPlanes: true,
  showPulse: true
};

/** Mã hệ trên URL: '' (máng cáp) ghi là "trong" để không rỗng. */
const SYSTEM_EMPTY_TOKEN = 'trong';

function isViewMode(v: string | null): v is ViewMode {
  return v === 'khoi' || v === 'tach' || v === 'cat' || v === 'mot-khoi';
}

function clamp01(n: number): number {
  return Math.min(1, Math.max(0, n));
}

/** Đọc trạng thái từ chuỗi truy vấn; giá trị lạ bị bỏ qua, không ném lỗi. */
export function readStateFromSearch(search: string, base: Readonly<LabState> = DEFAULT_STATE): LabState {
  const q = new URLSearchParams(search.startsWith('?') ? search.slice(1) : search);
  const s: LabState = { ...base };
  const project = q.get('du-an');
  if (project && /^[a-z0-9_-]+$/i.test(project)) { s.project = project; }
  const mode = q.get('che-do');
  if (isViewMode(mode)) { s.mode = mode; }
  const level = q.get('tang');
  if (level !== null && level.trim() !== '') { s.level = level.trim(); }
  const system = q.get('he');
  if (system !== null) {
    if (system === SYSTEM_EMPTY_TOKEN) { s.system = ''; }
    else if (system.trim() !== '' && system !== 'tat-ca') { s.system = system.trim().toUpperCase(); }
  }
  const option = Number(q.get('phuong-an'));
  if (option === 1 || option === 2 || option === 3) { s.option = option; }
  const block = blockFromSlug(q.get('khoi'));
  if (block) { s.block = block; if (!isViewMode(mode)) { s.mode = 'mot-khoi'; } }
  const gap = Number(q.get('gian'));
  if (Number.isFinite(gap) && q.get('gian') !== null) { s.explodeGap = Math.min(30, Math.max(0, gap)); }
  const axis = q.get('truc');
  if (axis === 'x' || axis === 'y') { s.cutAxis = axis; }
  const cv = q.get('cat-dung');
  if (cv !== null && Number.isFinite(Number(cv))) { s.cutVertical = clamp01(Number(cv)); }
  const ch = q.get('cat-ngang');
  if (ch !== null && Number.isFinite(Number(ch))) { s.cutHorizontal = clamp01(Number(ch)); }
  const sc = Number(q.get('tiet-dien'));
  if (q.get('tiet-dien') !== null && Number.isFinite(sc) && sc >= 1 && sc <= 10) { s.sectionScale = sc; }
  return s;
}

/** Ghi trạng thái ra chuỗi truy vấn; chỉ ghi những gì khác mặc định (trừ du-an, che-do luôn ghi). */
export function writeStateToSearch(s: Readonly<LabState>): string {
  const q = new URLSearchParams();
  q.set('du-an', s.project);
  q.set('che-do', s.mode);
  if (s.level) { q.set('tang', s.level); }
  if (s.system !== null) { q.set('he', s.system === '' ? SYSTEM_EMPTY_TOKEN : s.system); }
  if (s.option !== DEFAULT_STATE.option) { q.set('phuong-an', String(s.option)); }
  if (s.mode === 'mot-khoi') { q.set('khoi', BLOCK_SLUG[s.block]); }
  if (s.mode === 'tach' && s.explodeGap !== DEFAULT_STATE.explodeGap) { q.set('gian', String(s.explodeGap)); }
  if (s.mode === 'cat') {
    q.set('truc', s.cutAxis);
    if (s.cutVertical !== 1) { q.set('cat-dung', s.cutVertical.toFixed(2)); }
    if (s.cutHorizontal !== 1) { q.set('cat-ngang', s.cutHorizontal.toFixed(2)); }
  }
  if (s.sectionScale !== DEFAULT_STATE.sectionScale) { q.set('tiet-dien', String(s.sectionScale)); }
  return '?' + q.toString();
}

export type Listener = (state: Readonly<LabState>, prev: Readonly<LabState>) => void;

/** Kho trạng thái nhỏ: set() gộp, báo cho người nghe, không đụng URL (main.ts lo việc đó). */
export class LabStore {
  private state: LabState;
  private listeners = new Set<Listener>();

  constructor(initial: LabState) {
    this.state = { ...initial };
  }

  get(): Readonly<LabState> {
    return this.state;
  }

  set(patch: Partial<LabState>): void {
    const prev = this.state;
    const next = { ...prev, ...patch };
    let changed = false;
    for (const k of Object.keys(next) as Array<keyof LabState>) {
      if (next[k] !== prev[k]) { changed = true; break; }
    }
    if (!changed) { return; }
    this.state = next;
    for (const fn of this.listeners) { fn(next, prev); }
  }

  subscribe(fn: Listener): () => void {
    this.listeners.add(fn);
    return () => { this.listeners.delete(fn); };
  }
}
