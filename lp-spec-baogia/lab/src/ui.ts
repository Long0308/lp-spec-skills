// ui.ts — dựng DOM (thanh trên, bảng trái, bảng phải) và nối với LabStore. Không đụng three.
// Tiền tầng / tổng phương án lấy từ lõi LPBaoGiaCore (web/core/bao-gia-core.js); không viết lại công thức.
import type {
  BlockReport, LabDataset, LabLevel, LevelFrame, LevelSummary, MatchReport, SystemSummary
} from './data.ts';
import { BLOCKS, BLOCK_SLUG, fmtMeters, fmtNumber, systemDisplayName, systemMeta, countVrvIndoor, findLevel } from './data.ts';
import type { LabState, LabStore, QuoteOption, ViewMode } from './state.ts';
import { VIEW_MODES } from './state.ts';
import type { BaoGiaCore, FloorBreakdown, QuoteFloor, QuoteProject, QuoteResult } from './globals.d.ts';

export interface UIContext {
  ds: LabDataset;
  levelSummaries: LevelSummary[];
  blocks: BlockReport;
  systems: SystemSummary[];
  match: MatchReport;
  frames: LevelFrame[];
  project: QuoteProject | null;
  core: BaoGiaCore | null;
  store: LabStore;
  onHome: () => void;
  onFlyToLevel: (levelIndex: number) => void;
}

const $ = <T extends HTMLElement = HTMLElement>(root: ParentNode, sel: string): T => {
  const el = root.querySelector(sel);
  if (!el) { throw new Error('Thiếu phần tử giao diện: ' + sel); }
  return el as T;
};

function esc(s: string): string {
  return s.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c] as string);
}

export class LabUI {
  private readonly app: HTMLElement;
  readonly glHost: HTMLElement;
  private readonly toastEl: HTMLElement;
  private toastTimer = 0;
  private readonly floorByName = new Map<string, QuoteFloor>();
  private readonly levelByIndex = new Map<number, LevelSummary>();

  constructor(private ctx: UIContext, app: HTMLElement) {
    this.app = app;
    if (ctx.project) { for (const f of ctx.project.tang) { this.floorByName.set(f.ten, f); } }
    for (const s of ctx.levelSummaries) { this.levelByIndex.set(s.level.index, s); }
    app.innerHTML = this.template();
    this.glHost = $(app, '#gl-host');
    this.toastEl = $(app, '#toast');
    this.bind();
    this.renderStatic();
    this.render(ctx.store.get());
    ctx.store.subscribe((s) => this.render(s));
  }

  // ------------------------------------------------------------------ khung HTML

  private template(): string {
    const p = this.ctx.project;
    const title = p ? p.ten : 'Dự án ' + this.ctx.ds.ma.toUpperCase();
    const sub = p ? `${p.lod} · ${p.dia_diem}` : '';
    const modeButtons = VIEW_MODES.map((m) => `<button data-mode="${m.id}" title="${esc(m.hint)}">${esc(m.label)}</button>`).join('');
    const blockButtons = BLOCKS.map((b) => `<button data-block="${BLOCK_SLUG[b]}">${esc(b)}</button>`).join('');
    const optionButtons = (p ? p.phuong_an : [{ so: 1, ten: '' }, { so: 2, ten: '' }, { so: 3, ten: '' }])
      .map((o) => `<button data-option="${o.so}" title="${esc(o.ten)}">PA ${o.so}</button>`).join('');
    return `
<div id="gl-host" aria-label="Cảnh 3D mô hình cơ điện"></div>
<header class="topbar">
  <img class="logo" src="assets/logo-ngang.png" alt="LPOpenBIM">
  <div class="title"><b>${esc(title)}</b><span>${esc(sub)} · LAB mô hình cơ điện đo từ Revit</span></div>
  <div class="spacer"></div>
  <div class="seg" role="group" aria-label="Phương án báo giá" id="opt-seg">${optionButtons}</div>
  <div class="total"><div class="k" id="total-k">Tổng trước thuế</div><div class="v" id="total-v">—</div></div>
  <button class="btn" id="btn-home" title="Phím H">Góc nhìn gốc</button>
</header>

<aside class="panel panel--left" aria-label="Điều khiển">
  <section>
    <h2>Chế độ xem</h2>
    <div class="seg seg--wrap" role="group" id="mode-seg">${modeButtons}</div>
    <div class="ctl" id="ctl-tach" hidden>
      <label>Khoảng giãn thêm giữa hai tầng kề nhau <output id="gap-out"></output></label>
      <input type="range" id="gap" min="0" max="20" step="0.5" aria-label="Khoảng giãn tách tầng">
      <p class="hint">Quy ước hiển thị: mỗi tầng được nâng thêm (số bậc × khoảng giãn); cao độ thật ghi trên nhãn.</p>
    </div>
    <div class="ctl" id="ctl-cat" hidden>
      <label>Mặt cắt đứng theo trục <select id="cut-axis" aria-label="Trục mặt cắt đứng"><option value="x">X (Revit)</option><option value="y">Y (Revit)</option></select></label>
      <label>Vị trí mặt cắt đứng <output id="cutv-out"></output></label>
      <input type="range" id="cutv" min="0" max="1" step="0.01" aria-label="Vị trí mặt cắt đứng">
      <label>Cao độ mặt cắt ngang <output id="cuth-out"></output></label>
      <input type="range" id="cuth" min="0" max="1" step="0.01" aria-label="Cao độ mặt cắt ngang">
      <p class="hint">Phần bị cắt bỏ đi; ống rỗng nên không có nắp cắt.</p>
    </div>
    <div class="ctl" id="ctl-khoi" hidden>
      <div class="seg seg--wrap" role="group" id="block-seg">${blockButtons}</div>
    </div>
  </section>

  <section>
    <h2>Đi theo một hệ</h2>
    <ul class="sys-list" id="sys-list"></ul>
    <p class="hint">Chọn hệ: hệ khác mờ đi, có vệt sáng chạy dọc tuyến. Vệt sáng là hiệu ứng, <b>không</b> ngụ ý chiều dòng chảy thật. Tên tiếng Việt suy từ quy ước viết tắt HVAC thông dụng; hệ chỉ ghi viết tắt là chưa đối chiếu được chú giải bản vẽ.</p>
  </section>

  <section>
    <h2>Hiển thị</h2>
    <div class="ctl">
      <label>Phóng đại tiết diện ống <output id="sec-out"></output></label>
      <input type="range" id="sec" min="1" max="6" step="0.5" aria-label="Phóng đại tiết diện">
    </div>
    <label class="check"><input type="checkbox" id="chk-lines"> Đường tâm tuyến (luôn thấy dù ống nhỏ)</label>
    <label class="check"><input type="checkbox" id="chk-planes"> Mặt tầng và nhãn cao độ</label>
    <label class="check"><input type="checkbox" id="chk-pulse"> Vệt sáng khi đi theo hệ</label>
    <p class="hint">Tiết diện ×1 là kích thước thật theo d_mm hoặc w_mm × h_mm; lớn hơn ×1 là phóng đại hiển thị.</p>
  </section>

  <section>
    <h2>Mô hình hiện có so với phạm vi báo giá</h2>
    <div id="compare"></div>
  </section>

  <section>
    <h2>Chỗ không khớp và ghi chú dữ liệu</h2>
    <div id="mismatch"></div>
  </section>

  <section>
    <h2>Quy ước hiển thị</h2>
    <p class="note">Khung mặt tầng = phạm vi tuyến ống trong mô hình (nới 1 m), <b>không phải biên sàn kiến trúc</b>. Tầng không có ống: khung nét đứt mượn tầng gần nhất bên dưới.</p>
    <p class="note">Toạ độ, cao độ, chiều dài, tiết diện lấy từ TSV đo trong Revit; không vẽ tường, căn hộ, hành lang, lõi thang vì không có số đo. Thiết bị không có toạ độ x-y trong TSV nên chỉ đếm, không vẽ.</p>
    <p class="hint" id="source"></p>
  </section>
</aside>

<aside class="panel panel--right" aria-label="Tầng đang chọn" id="level-panel"></aside>
<div class="toast" id="toast" role="status" aria-live="polite"></div>`;
  }

  // ------------------------------------------------------------------ nối sự kiện

  private bind(): void {
    const { store } = this.ctx;
    $(this.app, '#mode-seg').addEventListener('click', (e) => {
      const b = (e.target as HTMLElement).closest('button[data-mode]') as HTMLButtonElement | null;
      if (b) { store.set({ mode: b.dataset.mode as ViewMode }); }
    });
    $(this.app, '#block-seg').addEventListener('click', (e) => {
      const b = (e.target as HTMLElement).closest('button[data-block]') as HTMLButtonElement | null;
      if (!b) { return; }
      const block = BLOCKS.find((k) => BLOCK_SLUG[k] === b.dataset.block);
      if (block) { store.set({ block, mode: 'mot-khoi' }); }
    });
    $(this.app, '#opt-seg').addEventListener('click', (e) => {
      const b = (e.target as HTMLElement).closest('button[data-option]') as HTMLButtonElement | null;
      if (b) { store.set({ option: Number(b.dataset.option) as QuoteOption }); }
    });
    $(this.app, '#btn-home').addEventListener('click', () => this.ctx.onHome());
    $(this.app, '#sys-list').addEventListener('click', (e) => {
      const b = (e.target as HTMLElement).closest('[data-system]') as HTMLElement | null;
      if (!b) { return; }
      const v = b.dataset.system as string;
      store.set({ system: v === '*' ? null : v });
    });
    $<HTMLInputElement>(this.app, '#gap').addEventListener('input', (e) => store.set({ explodeGap: Number((e.target as HTMLInputElement).value) }));
    $<HTMLSelectElement>(this.app, '#cut-axis').addEventListener('change', (e) => store.set({ cutAxis: (e.target as HTMLSelectElement).value as 'x' | 'y' }));
    $<HTMLInputElement>(this.app, '#cutv').addEventListener('input', (e) => store.set({ cutVertical: Number((e.target as HTMLInputElement).value) }));
    $<HTMLInputElement>(this.app, '#cuth').addEventListener('input', (e) => store.set({ cutHorizontal: Number((e.target as HTMLInputElement).value) }));
    $<HTMLInputElement>(this.app, '#sec').addEventListener('input', (e) => store.set({ sectionScale: Number((e.target as HTMLInputElement).value) }));
    $<HTMLInputElement>(this.app, '#chk-lines').addEventListener('change', (e) => store.set({ showCenterlines: (e.target as HTMLInputElement).checked }));
    $<HTMLInputElement>(this.app, '#chk-planes').addEventListener('change', (e) => store.set({ showLevelPlanes: (e.target as HTMLInputElement).checked }));
    $<HTMLInputElement>(this.app, '#chk-pulse').addEventListener('change', (e) => store.set({ showPulse: (e.target as HTMLInputElement).checked }));
    $(this.app, '#level-panel').addEventListener('change', (e) => {
      const sel = e.target as HTMLSelectElement;
      if (sel.id === 'level-select') { store.set({ level: sel.value || null }); }
    });
    $(this.app, '#level-panel').addEventListener('click', (e) => {
      const t = e.target as HTMLElement;
      if (t.id === 'btn-fly') {
        const lvl = findLevel(this.ctx.ds, store.get().level);
        if (lvl) { this.ctx.onFlyToLevel(lvl.index); }
      }
      if (t.id === 'btn-clear') { store.set({ level: null }); }
    });
  }

  // ------------------------------------------------------------------ phần tĩnh (không đổi theo trạng thái)

  private renderStatic(): void {
    const { ds, systems, blocks, match, project } = this.ctx;
    const total = systems.reduce((t, s) => t + s.lengthMm, 0);
    const li: string[] = [`<li><button class="row" data-system="*" aria-pressed="false"><span class="sw" style="background:linear-gradient(90deg,#0B4FD9,#6A3FD6,#3E8914)"></span><span class="nm">Tất cả hệ</span><span class="m">${fmtMeters(total, 0)}</span></button></li>`];
    for (const s of systems) {
      const meta = systemMeta(s.system);
      const key = s.system === '' ? 'trong' : s.system;
      const cats = Object.keys(s.categories).map((c) => `${c} ${s.categories[c]}`).join(', ');
      li.push(`<li><button class="row" data-system="${esc(key)}" aria-pressed="false" title="${esc(cats)}"><span class="sw" style="background:${meta.color}"></span><span class="nm">${esc(systemDisplayName(s.system))} <small>· ${s.curveCount} đoạn</small></span><span class="m">${fmtMeters(s.lengthMm, 0)}</span></button></li>`);
    }
    $(this.app, '#sys-list').innerHTML = li.join('');

    // Bảng so sánh theo khối
    const area = project && this.ctx.core ? this.safe(() => this.ctx.core!.areaSummary(project)) : null;
    const rows: string[] = [];
    let sumArea = 0;
    let sumLen = 0;
    let sumEq = 0;
    for (const b of BLOCKS) {
      const s = blocks.byBlock[b];
      const a = area && typeof area !== 'string' ? area.byKhoi[b]?.area ?? 0 : 0;
      sumArea += a; sumLen += s.lengthMm; sumEq += s.equipmentCount;
      const dens = a > 0 ? fmtNumber(s.lengthMm / 1000 / a, 2) : '—';
      rows.push(`<tr><td>${esc(b)}<br><small style="color:var(--muted)">${s.levels.map((l) => l.name).join(', ')}</small></td><td class="num">${fmtNumber(a, 0)}</td><td class="num">${fmtNumber(s.lengthMm / 1000, 0)}</td><td class="num">${s.equipmentCount}</td><td class="num">${dens}</td></tr>`);
    }
    rows.push(`<tr class="sum"><td>Tổng</td><td class="num">${fmtNumber(sumArea, 0)}</td><td class="num">${fmtNumber(sumLen / 1000, 0)}</td><td class="num">${sumEq}${blocks.unassignedEquipment ? ` <span class="tag">+${blocks.unassignedEquipment} không tầng</span>` : ''}</td><td class="num">${sumArea > 0 ? fmtNumber(sumLen / 1000 / sumArea, 2) : '—'}</td></tr>`);
    const vrvTower = countVrvIndoor(ds, 'Khối tháp');
    const towerApts = project ? project.tang.filter((f) => f.khoi === 'Khối tháp').reduce((t, f) => t + f.can_a + f.can_b, 0) : null;
    const towerFloors = project ? project.tang.filter((f) => f.khoi === 'Khối tháp').length : blocks.byBlock['Khối tháp'].levels.length;
    const sysNames = systems.map((s) => (s.system === '' ? '(trống)' : s.system)).join(', ');
    const cats = ds.categories.join(', ');
    const statement = `
      <p class="note">Mô hình đo được (tệp ${esc(Object.values(ds.sourceFiles).join(', '))}) chỉ gồm các hệ <b>${esc(sysNames)}</b> — loại phần tử ${esc(cats)}; tệp nguồn mang hậu tố <b>M</b> (ĐHKK – thông gió). Không có dữ liệu cấp thoát nước, PCCC, điện trong bộ TSV này.</p>
      <p class="note">Khối tháp (${towerFloors} tầng${towerApts !== null ? `, ${fmtNumber(towerApts, 0)} căn hộ theo báo giá` : ''}) hiện có <b>${vrvTower} dàn lạnh VRV</b> (họ IDU-VRV / 4 Way Cassette Unit-VRV) và ${fmtMeters(blocks.byBlock['Khối tháp'].lengthMm, 1)} ống; khối đế ${fmtMeters(blocks.byBlock['Khối đế'].lengthMm, 1)}, hầm ${fmtMeters(blocks.byBlock['Tầng hầm'].lengthMm, 1)}, mái ${fmtMeters(blocks.byBlock['Mái'].lengthMm, 1)}.</p>`;
    $(this.app, '#compare').innerHTML = `<table class="t"><thead><tr><th>Khối</th><th>m² sàn (báo giá)</th><th>m ống đo</th><th>Thiết bị</th><th>m/m²</th></tr></thead><tbody>${rows.join('')}</tbody></table>${statement}`;

    // Chỗ không khớp
    const mm: string[] = [];
    if (match.levelsWithoutQuote.length) {
      mm.push(`<p class="warn">Tầng Revit không có tầng báo giá: ${match.levelsWithoutQuote.map((l) => { const s = this.levelByIndex.get(l.index)!; return `<b>${esc(l.name)}</b> (${l.elevMm >= 0 ? '+' : '−'}${fmtNumber(Math.abs(l.elevMm) / 1000, 2)} m, ${s.curveCount} đoạn, ${fmtMeters(s.lengthMm, 1)}, ${s.equipmentCount} thiết bị)`; }).join('; ')}.</p>`);
    }
    if (match.levelsUnmapped.length) {
      mm.push(`<p class="warn">Tầng Revit không có trong bảng ánh xạ: ${match.levelsUnmapped.map((l) => esc(l.name)).join(', ')}.</p>`);
    }
    if (match.quoteFloorsWithoutLevel.length) {
      mm.push(`<p class="warn">Tầng báo giá không có tầng Revit: ${match.quoteFloorsWithoutLevel.map(esc).join(', ')}.</p>`);
    }
    if (match.equipmentWithoutLevel) {
      const zs = new Map<string, number>();
      for (const e of ds.equipment) { if (e.levelIndex < 0) { const k = e.zMm === null ? '?' : fmtNumber(e.zMm / 1000, 2) + ' m'; zs.set(k, (zs.get(k) || 0) + 1); } }
      mm.push(`<p class="warn">${match.equipmentWithoutLevel} thiết bị không ghi tầng trong TSV (z: ${Array.from(zs).map(([k, n]) => `${k} ×${n}`).join(', ')}) — lab không tự gán tầng, chỉ đếm vào "không tầng".</p>`);
    }
    if (match.curvesWithoutLevel) { mm.push(`<p class="warn">${match.curvesWithoutLevel} đoạn không có tầng.</p>`); }
    for (const n of match.notes) { mm.push(`<p class="note"><b>${esc(n.level.name)}</b>: ${esc(n.note)}</p>`); }
    const high = ds.curves.filter((c) => Math.max(c.z0, c.z1) > 102);
    if (high.length) {
      const lv = new Set(high.map((c) => (c.levelIndex >= 0 ? ds.levels[c.levelIndex].name : '?')));
      const zmax = Math.max(...high.map((c) => Math.max(c.z0, c.z1)));
      mm.push(`<p class="note">${high.length} đoạn (${Array.from(lv).map(esc).join(', ')}) nằm ở cao độ tới +${fmtNumber(zmax, 1)} m, cao hơn cao độ MÁI TUM +102 m — số đo trong mô hình, lab vẽ đúng vị trí, không sửa.</p>`);
    }
    for (const w of ds.warnings) { if (!/không ghi tầng/.test(w)) { mm.push(`<p class="warn">${esc(w)}</p>`); } }
    $(this.app, '#mismatch').innerHTML = mm.length ? mm.join('') : '<p class="ok">Mọi tầng đều khớp.</p>';
    $(this.app, '#source').textContent = `Nguồn: ${ds.sourceDir} (xuất ${ds.exportedOn}); báo giá: web/data/${ds.ma}.js; lõi: bao-gia-core ${this.ctx.core ? this.ctx.core.version : 'không nạp được'}.`;
  }

  // ------------------------------------------------------------------ phần động

  private safe<T>(fn: () => T): T | string {
    try { return fn(); } catch (err) { return err instanceof Error ? err.message : String(err); }
  }

  render(s: Readonly<LabState>): void {
    for (const b of this.app.querySelectorAll<HTMLButtonElement>('#mode-seg button')) { b.setAttribute('aria-pressed', String(b.dataset.mode === s.mode)); }
    for (const b of this.app.querySelectorAll<HTMLButtonElement>('#block-seg button')) { b.setAttribute('aria-pressed', String(b.dataset.block === BLOCK_SLUG[s.block])); }
    for (const b of this.app.querySelectorAll<HTMLButtonElement>('#opt-seg button')) { b.setAttribute('aria-pressed', String(Number(b.dataset.option) === s.option)); }
    for (const b of this.app.querySelectorAll<HTMLElement>('#sys-list [data-system]')) {
      const v = b.dataset.system;
      const on = s.system === null ? v === '*' : (s.system === '' ? v === 'trong' : v === s.system);
      b.setAttribute('aria-pressed', String(on));
    }
    $(this.app, '#ctl-tach').hidden = s.mode !== 'tach';
    $(this.app, '#ctl-cat').hidden = s.mode !== 'cat';
    $(this.app, '#ctl-khoi').hidden = s.mode !== 'mot-khoi';
    $<HTMLInputElement>(this.app, '#gap').value = String(s.explodeGap);
    $(this.app, '#gap-out').textContent = fmtNumber(s.explodeGap, 1) + ' m';
    $<HTMLSelectElement>(this.app, '#cut-axis').value = s.cutAxis;
    $<HTMLInputElement>(this.app, '#cutv').value = String(s.cutVertical);
    $(this.app, '#cutv-out').textContent = s.cutVertical >= 1 ? 'không cắt' : fmtNumber(s.cutVertical * 100, 0) + ' %';
    $<HTMLInputElement>(this.app, '#cuth').value = String(s.cutHorizontal);
    $(this.app, '#cuth-out').textContent = s.cutHorizontal >= 1 ? 'không cắt' : fmtNumber(s.cutHorizontal * 100, 0) + ' %';
    $<HTMLInputElement>(this.app, '#sec').value = String(s.sectionScale);
    $(this.app, '#sec-out').textContent = '×' + fmtNumber(s.sectionScale, 1) + (s.sectionScale === 1 ? ' (thật)' : ' (phóng đại)');
    $<HTMLInputElement>(this.app, '#chk-lines').checked = s.showCenterlines;
    $<HTMLInputElement>(this.app, '#chk-planes').checked = s.showLevelPlanes;
    $<HTMLInputElement>(this.app, '#chk-pulse').checked = s.showPulse;
    this.renderTotal(s.option);
    this.renderLevelPanel(s);
  }

  private quote(option: QuoteOption): QuoteResult | string | null {
    const { project, core } = this.ctx;
    if (!project || !core) { return null; }
    return this.safe(() => core.computeQuote(project, undefined, option));
  }

  private renderTotal(option: QuoteOption): void {
    const k = $(this.app, '#total-k');
    const v = $(this.app, '#total-v');
    const q = this.quote(option);
    if (q === null) { k.textContent = 'Lõi báo giá'; v.textContent = 'không nạp được'; v.className = 'v bad'; return; }
    if (typeof q === 'string') { k.textContent = 'Lõi báo giá báo lỗi'; v.textContent = q; v.className = 'v bad'; return; }
    k.textContent = `PA ${option} · ${q.optionName} · tổng trước thuế`;
    v.textContent = this.ctx.core!.formatVnd(q.subtotal) + ' đ';
    v.className = 'v';
    v.title = `Sau thuế (VAT ${this.ctx.core!.formatPercent(q.vatRate, 0)}): ${this.ctx.core!.formatVnd(q.total)} đ · bình quân ${this.ctx.core!.formatVnd(q.perM2)} đ/m²`;
  }

  private levelOptions(selected: LabLevel | null): string {
    const sorted = this.ctx.ds.levels.slice().sort((a, b) => b.elevMm - a.elevMm);
    return `<option value="">— chọn tầng —</option>` + sorted.map((l) => {
      const s = this.levelByIndex.get(l.index)!;
      const sign = l.elevMm >= 0 ? '+' : '−';
      return `<option value="${esc(l.slug)}"${selected && selected.index === l.index ? ' selected' : ''}>${esc(l.name)} · ${sign}${fmtNumber(Math.abs(l.elevMm) / 1000, 2)} m · ${s.curveCount} đoạn</option>`;
    }).join('');
  }

  private renderLevelPanel(s: Readonly<LabState>): void {
    const panel = $(this.app, '#level-panel');
    const level = findLevel(this.ctx.ds, s.level);
    const header = `<section><h2>Tầng đang chọn</h2><div class="ctl"><select id="level-select" aria-label="Chọn tầng">${this.levelOptions(level)}</select></div>`;
    if (!level) {
      panel.innerHTML = `${header}<p class="hint">Bấm một mặt tầng hoặc một đoạn ống trong cảnh, hoặc chọn ở danh sách trên.${s.level ? ` <span class="warn">Không thấy tầng "${esc(s.level)}" trên URL.</span>` : ''}</p></section>`;
      return;
    }
    const sum = this.levelByIndex.get(level.index)!;
    const floor = level.quoteFloor ? this.floorByName.get(level.quoteFloor) ?? null : null;
    const sign = level.elevMm >= 0 ? '+' : '−';
    const parts: string[] = [header];
    parts.push(`<h3>${esc(level.name)}${level.quoteFloor ? `<span class="tag">báo giá: ${esc(level.quoteFloor)}</span>` : '<span class="tag">không có tầng báo giá</span>'}</h3>`);
    parts.push(`<dl class="kv"><dt>Cao độ (project_elev)</dt><dd>${sign}${fmtNumber(Math.abs(level.elevMm) / 1000, 2)} m</dd><dt>Khối</dt><dd>${level.block ? esc(level.block) : '—'}</dd>`);
    if (floor) {
      parts.push(`<dt>Nhóm mặt bằng điển hình</dt><dd>${esc(floor.nhom)}</dd><dt>m² sàn</dt><dd>${fmtNumber(floor.dt_san, 0)} m²</dd><dt>Căn hộ tháp A / B</dt><dd>${floor.can_a} / ${floor.can_b}</dd>`);
    }
    parts.push('</dl>');
    if (level.mapNote) { parts.push(`<p class="note">${esc(level.mapNote)}</p>`); }
    parts.push(`<div style="display:flex;gap:8px;margin-top:10px"><button class="btn" id="btn-fly">Bay tới tầng</button><button class="btn" id="btn-clear">Bỏ chọn</button></div></section>`);

    // Đo từ mô hình
    const density = floor && floor.dt_san > 0 ? fmtNumber(sum.lengthMm / 1000 / floor.dt_san, 2) + ' m ống / m² sàn' : '— (không có m² sàn)';
    const sysRows = Object.keys(sum.lengthBySystem).sort((a, b) => sum.lengthBySystem[b] - sum.lengthBySystem[a])
      .map((k) => `<tr><td><span class="sw" style="background:${systemMeta(k).color}"></span>${esc(systemDisplayName(k))}</td><td class="num">${sum.countBySystem[k]}</td><td class="num">${fmtNumber(sum.lengthBySystem[k] / 1000, 1)}</td></tr>`).join('');
    const eqRows = Object.keys(sum.equipmentByFamily).sort((a, b) => sum.equipmentByFamily[b] - sum.equipmentByFamily[a])
      .map((k) => `<tr><td>${esc(k)}</td><td class="num">${sum.equipmentByFamily[k]}</td></tr>`).join('');
    parts.push(`<section><h2>Đo từ mô hình (TSV)</h2>
      <dl class="kv"><dt>Số đoạn</dt><dd>${sum.curveCount}</dd><dt>Tổng mét ống</dt><dd>${fmtMeters(sum.lengthMm, 1)}</dd><dt>Thiết bị</dt><dd>${sum.equipmentCount}</dd><dt>Mật độ</dt><dd>${density}</dd></dl>
      ${sysRows ? `<table class="t"><thead><tr><th>Hệ</th><th>Đoạn</th><th>m</th></tr></thead><tbody>${sysRows}<tr class="sum"><td>Tổng</td><td class="num">${sum.curveCount}</td><td class="num">${fmtNumber(sum.lengthMm / 1000, 1)}</td></tr></tbody></table>` : '<p class="hint">Tầng này không có đoạn ống nào trong TSV.</p>'}
      ${eqRows ? `<table class="t"><thead><tr><th>Thiết bị theo họ</th><th>SL</th></tr></thead><tbody>${eqRows}</tbody></table>` : ''}
      ${sum.bounds ? `<p class="hint">Phạm vi tuyến ống: ${fmtNumber(sum.bounds.maxX - sum.bounds.minX, 1)} × ${fmtNumber(sum.bounds.maxY - sum.bounds.minY, 1)} m (x × y), z ${fmtNumber(sum.bounds.minZ, 2)}…${fmtNumber(sum.bounds.maxZ, 2)} m.</p>` : ''}
    </section>`);

    // Tiền từ lõi
    parts.push(`<section><h2>Tiền dựng mô hình tầng này — PA ${s.option}</h2>${this.renderMoney(level, s.option)}</section>`);
    panel.innerHTML = parts.join('');
  }

  private renderMoney(level: LabLevel, option: QuoteOption): string {
    const { project, core } = this.ctx;
    if (!project || !core) { return '<p class="warn">Không nạp được lõi báo giá (LPBaoGiaCore / LP_DU_AN).</p>'; }
    if (!level.quoteFloor) { return '<p class="hint">Tầng này không có dòng trong dữ liệu báo giá nên không có tiền riêng; mét ống của nó đã gộp vào khối ' + (level.block ? esc(level.block) : '—') + '.</p>'; }
    const rows = this.safe(() => core.computeFloorBreakdown(project, undefined, option));
    if (typeof rows === 'string') { return `<p class="warn">Lõi báo giá báo lỗi: ${esc(rows)}</p>`; }
    const r: FloorBreakdown | undefined = rows.find((x) => x.name === level.quoteFloor);
    if (!r) { return `<p class="warn">Lõi không trả dòng cho "${esc(level.quoteFloor)}".</p>`; }
    const labels: Record<string, string> = { KT: 'Kiến trúc', KC: 'Kết cấu', P: 'Cấp thoát nước', F: 'PCCC', M: 'ĐHKK – thông gió', E: 'Điện, điện nhẹ', XD: 'Xử lý xung đột', CB: 'Bản vẽ combine', PKT: 'Phòng kỹ thuật' };
    const partRows = (Object.keys(r.parts) as Array<keyof FloorBreakdown['parts']>)
      .filter((k) => r.parts[k] !== 0)
      .map((k) => `<tr${k === 'M' ? ' style="font-weight:600"' : ''}><td>${labels[k]} <small style="color:var(--muted)">${k}</small></td><td class="num">${core.formatVnd(r.parts[k])}</td></tr>`).join('');
    const quote = this.quote(option);
    const ratioNote = typeof quote === 'object' && quote && option === 2 && r.khoi !== 'Tầng hầm' && r.khoi !== 'Mái'
      ? `<p class="hint">PA 2 đã trừ phần không dựng: tỷ lệ khối đế ${core.formatPercent(quote.ratios.podium, 1)}, khối tháp ${core.formatPercent(quote.ratios.tower, 1)}.</p>` : '';
    // mục tính theo gói (trục đứng, chi phí theo gói) không chia về tầng: lấy từ loại mục của dữ liệu, không gõ cứng mã mục
    const unfloored = typeof quote === 'object' && quote
      ? quote.sections.filter((s) => s.inScope && s.total > 0 && (project.muc ?? []).some((m) => m.ma === s.code && (m.loai === 'truc_dung' || m.loai === 'goi'))) : [];
    const f = unfloored.length ? `<p class="hint">Không chia về tầng, tính theo gói: ${unfloored.map((s) => `mục ${esc(s.code)} (${core.formatVnd(s.total)} đ)`).join('; ')}.</p>` : '';
    return `<div class="big">${core.formatVnd(r.total)} đ</div>
      <p class="hint">${fmtNumber(r.area, 0)} m² × đơn giá mặc định của dự án (lõi bao-gia-core ${esc(core.version)}). Phần ĐHKK (M) tương ứng mô hình này: <b>${core.formatVnd(r.parts.M)} đ</b>.</p>
      <table class="t"><tbody>${partRows}<tr class="sum"><td>Tổng tầng</td><td class="num">${core.formatVnd(r.total)}</td></tr></tbody></table>${ratioNote}${f}`;
  }

  toast(msg: string): void {
    this.toastEl.textContent = msg;
    this.toastEl.classList.add('on');
    window.clearTimeout(this.toastTimer);
    this.toastTimer = window.setTimeout(() => this.toastEl.classList.remove('on'), 2200);
  }

  static showFatal(app: HTMLElement, title: string, lines: string[]): void {
    app.innerHTML = `<div class="error-box"><h2>${esc(title)}</h2>${lines.map((l) => `<p>${esc(l)}</p>`).join('')}</div>`;
  }
}
