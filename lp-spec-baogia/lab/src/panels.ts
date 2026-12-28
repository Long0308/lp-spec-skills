// panels.ts — HTML thuần cho bảng số của lab (tầng, hệ, so sánh, chỗ không khớp, tiền từ lõi báo giá).
// Không DOM, không three: nhận dữ liệu đã gộp, trả chuỗi HTML. Dùng cho trang bọc viewer CDE (page.ts).
import type { BlockReport, LabDataset, LabLevel, LevelSummary, MatchReport, SystemSummary } from './data.ts';
import { BLOCKS, countVrvIndoor, fmtMeters, fmtNumber, systemDisplayName, systemMeta } from './data.ts';
import type { QuoteOption } from './state.ts';
import type { BaoGiaCore, FloorBreakdown, QuoteFloor, QuoteProject, QuoteResult } from './globals.d.ts';

export interface PanelContext {
  ds: LabDataset;
  levelSummaries: LevelSummary[];
  blocks: BlockReport;
  systems: SystemSummary[];
  match: MatchReport;
  project: QuoteProject | null;
  core: BaoGiaCore | null;
}

export function esc(s: string): string {
  return s.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c] as string);
}

/** Gọi lõi trong try/catch: trả kết quả hoặc chuỗi lỗi (lõi mới ném lỗi khi đầu vào sai). */
export function safe<T>(fn: () => T): T | string {
  try { return fn(); } catch (err) { return err instanceof Error ? err.message : String(err); }
}

export function summaryOf(ctx: PanelContext, level: LabLevel): LevelSummary {
  const s = ctx.levelSummaries.find((x) => x.level.index === level.index);
  if (!s) { throw new Error('Thiếu số gộp cho tầng ' + level.name); }
  return s;
}

export function floorOf(ctx: PanelContext, level: LabLevel): QuoteFloor | null {
  if (!ctx.project || !level.quoteFloor) { return null; }
  return ctx.project.tang.find((f) => f.ten === level.quoteFloor) ?? null;
}

export function quoteOf(ctx: PanelContext, option: QuoteOption): QuoteResult | string | null {
  if (!ctx.project || !ctx.core) { return null; }
  const { project, core } = ctx;
  return safe(() => core.computeQuote(project, undefined, option));
}

const signed = (mm: number): string => (mm >= 0 ? '+' : '−') + fmtNumber(Math.abs(mm) / 1000, 2) + ' m';

/** Dòng tổng trước thuế cho thanh trên: { label, value, bad }. */
export function totalLine(ctx: PanelContext, option: QuoteOption): { label: string; value: string; title: string; bad: boolean } {
  const q = quoteOf(ctx, option);
  if (q === null) { return { label: 'Lõi báo giá', value: 'không nạp được', title: '', bad: true }; }
  if (typeof q === 'string') { return { label: 'Lõi báo giá báo lỗi', value: q, title: '', bad: true }; }
  const core = ctx.core!;
  return {
    label: `PA ${option} · ${q.optionName} · tổng trước thuế`,
    value: core.formatVnd(q.subtotal) + ' đ',
    title: `Sau thuế (VAT ${core.formatPercent(q.vatRate, 0)}): ${core.formatVnd(q.total)} đ · bình quân ${core.formatVnd(q.perM2)} đ/m²`,
    bad: false
  };
}

/** Danh sách hệ (nút chọn), kèm mét và số đoạn. */
export function systemListHtml(ctx: PanelContext, active: string | null): string {
  const total = ctx.systems.reduce((t, s) => t + s.lengthMm, 0);
  const li: string[] = [`<li><button class="row" data-system="*" aria-pressed="${active === null}"><span class="sw" style="background:linear-gradient(90deg,#0B4FD9,#6A3FD6,#3E8914)"></span><span class="nm">Tất cả hệ</span><span class="m">${fmtMeters(total, 0)}</span></button></li>`];
  for (const s of ctx.systems) {
    const meta = systemMeta(s.system);
    const key = s.system === '' ? 'trong' : s.system;
    const on = active !== null && (active === '' ? s.system === '' : active === s.system);
    const cats = Object.keys(s.categories).map((c) => `${c} ${s.categories[c]}`).join(', ');
    li.push(`<li><button class="row" data-system="${esc(key)}" aria-pressed="${on}" title="${esc(cats)}"><span class="sw" style="background:${meta.color}"></span><span class="nm">${esc(systemDisplayName(s.system))} <small>· ${s.curveCount} đoạn</small></span><span class="m">${fmtMeters(s.lengthMm, 0)}</span></button></li>`);
  }
  return li.join('');
}

/** <option> cho ô chọn tầng, xếp từ cao xuống thấp. */
export function levelOptionsHtml(ctx: PanelContext, selected: LabLevel | null): string {
  const sorted = ctx.ds.levels.slice().sort((a, b) => b.elevMm - a.elevMm);
  return `<option value="">— chọn tầng —</option>` + sorted.map((l) => {
    const s = summaryOf(ctx, l);
    return `<option value="${esc(l.slug)}"${selected && selected.index === l.index ? ' selected' : ''}>${esc(l.name)} · ${signed(l.elevMm)} · ${s.curveCount} đoạn</option>`;
  }).join('');
}

/** Bảng "Mô hình hiện có so với phạm vi báo giá" + hai câu kết luận tính từ số. */
export function compareHtml(ctx: PanelContext): string {
  const { ds, systems, blocks, project, core } = ctx;
  const area = project && core ? safe(() => core.areaSummary(project)) : null;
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
  const statement = `
    <p class="note">Mô hình đo được (tệp ${esc(Object.values(ds.sourceFiles).join(', '))}) chỉ gồm các hệ <b>${esc(sysNames)}</b> — loại phần tử ${esc(ds.categories.join(', '))}; tệp nguồn mang hậu tố <b>M</b> (ĐHKK – thông gió). Bộ TSV này không có cấp thoát nước, PCCC, điện.</p>
    <p class="note">Khối tháp (${towerFloors} tầng${towerApts !== null ? `, ${fmtNumber(towerApts, 0)} căn hộ theo báo giá` : ''}) hiện có <b>${vrvTower} dàn lạnh VRV</b> (họ IDU-VRV / 4 Way Cassette Unit-VRV) và ${fmtMeters(blocks.byBlock['Khối tháp'].lengthMm, 1)} ống; khối đế ${fmtMeters(blocks.byBlock['Khối đế'].lengthMm, 1)}, hầm ${fmtMeters(blocks.byBlock['Tầng hầm'].lengthMm, 1)}, mái ${fmtMeters(blocks.byBlock['Mái'].lengthMm, 1)}.</p>`;
  return `<table class="t"><thead><tr><th>Khối</th><th>m² sàn (báo giá)</th><th>m ống đo</th><th>Thiết bị</th><th>m/m²</th></tr></thead><tbody>${rows.join('')}</tbody></table>${statement}`;
}

/** Chỗ không khớp tầng, thiết bị không tầng, ghi chú suy đoán, số đo lạ. */
export function mismatchHtml(ctx: PanelContext): string {
  const { ds, match } = ctx;
  const mm: string[] = [];
  if (match.levelsWithoutQuote.length) {
    mm.push(`<p class="warn">Tầng Revit không có tầng báo giá: ${match.levelsWithoutQuote.map((l) => { const s = summaryOf(ctx, l); return `<b>${esc(l.name)}</b> (${signed(l.elevMm)}, ${s.curveCount} đoạn, ${fmtMeters(s.lengthMm, 1)}, ${s.equipmentCount} thiết bị)`; }).join('; ')}.</p>`);
  }
  if (match.levelsUnmapped.length) { mm.push(`<p class="warn">Tầng Revit không có trong bảng ánh xạ: ${match.levelsUnmapped.map((l) => esc(l.name)).join(', ')}.</p>`); }
  if (match.quoteFloorsWithoutLevel.length) { mm.push(`<p class="warn">Tầng báo giá không có tầng Revit: ${match.quoteFloorsWithoutLevel.map(esc).join(', ')}.</p>`); }
  if (match.equipmentWithoutLevel) {
    const zs = new Map<string, number>();
    for (const e of ds.equipment) { if (e.levelIndex < 0) { const k = e.zMm === null ? '?' : fmtNumber(e.zMm / 1000, 2) + ' m'; zs.set(k, (zs.get(k) || 0) + 1); } }
    mm.push(`<p class="warn">${match.equipmentWithoutLevel} thiết bị không ghi tầng trong TSV (z: ${Array.from(zs).map(([k, n]) => `${k} ×${n}`).join(', ')}) — chỉ đếm vào "không tầng", không tự gán.</p>`);
  }
  if (match.curvesWithoutLevel) { mm.push(`<p class="warn">${match.curvesWithoutLevel} đoạn không có tầng.</p>`); }
  for (const n of match.notes) { mm.push(`<p class="note"><b>${esc(n.level.name)}</b>: ${esc(n.note)}</p>`); }
  const high = ds.curves.filter((c) => Math.max(c.z0, c.z1) > 102);
  if (high.length) {
    const lv = new Set(high.map((c) => (c.levelIndex >= 0 ? ds.levels[c.levelIndex].name : '?')));
    const zmax = Math.max(...high.map((c) => Math.max(c.z0, c.z1)));
    mm.push(`<p class="note">${high.length} đoạn (${Array.from(lv).map(esc).join(', ')}) nằm ở cao độ tới +${fmtNumber(zmax, 1)} m, cao hơn MÁI TUM +102 m — số đo trong mô hình, vẽ đúng vị trí, không sửa.</p>`);
  }
  for (const w of ds.warnings) { if (!/không ghi tầng/.test(w)) { mm.push(`<p class="warn">${esc(w)}</p>`); } }
  mm.push('<p class="note">Thiết bị không có toạ độ x, y trong TSV nên không có trong mô hình 3D, chỉ được đếm. Gói viewer chỉ có đoạn thẳng của ống: không co, tê, phụ kiện.</p>');
  return mm.join('');
}

/** Tiền dựng mô hình một tầng theo phương án, tính bằng lõi (computeFloorBreakdown). */
export function moneyHtml(ctx: PanelContext, level: LabLevel, option: QuoteOption): string {
  const { project, core } = ctx;
  if (!project || !core) { return '<p class="warn">Không nạp được lõi báo giá (LPBaoGiaCore / LP_DU_AN).</p>'; }
  if (!level.quoteFloor) { return '<p class="hint">Tầng này không có dòng trong dữ liệu báo giá nên không có tiền riêng; mét ống của nó đã gộp vào khối ' + (level.block ? esc(level.block) : '—') + '.</p>'; }
  const rows = safe(() => core.computeFloorBreakdown(project, undefined, option));
  if (typeof rows === 'string') { return `<p class="warn">Lõi báo giá báo lỗi: ${esc(rows)}</p>`; }
  const r: FloorBreakdown | undefined = rows.find((x) => x.name === level.quoteFloor);
  if (!r) { return `<p class="warn">Lõi không trả dòng cho "${esc(level.quoteFloor)}".</p>`; }
  const labels: Record<string, string> = { KT: 'Kiến trúc', KC: 'Kết cấu', P: 'Cấp thoát nước', F: 'PCCC', M: 'ĐHKK – thông gió', E: 'Điện, điện nhẹ', XD: 'Xử lý xung đột', CB: 'Bản vẽ combine', PKT: 'Phòng kỹ thuật' };
  const partRows = (Object.keys(r.parts) as Array<keyof FloorBreakdown['parts']>)
    .filter((k) => r.parts[k] !== 0)
    .map((k) => `<tr${k === 'M' ? ' style="font-weight:600"' : ''}><td>${labels[k]} <small style="color:var(--muted)">${k}</small></td><td class="num">${core.formatVnd(r.parts[k])}</td></tr>`).join('');
  const quote = quoteOf(ctx, option);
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

/** Phần "đo từ mô hình" của một tầng: số đoạn, mét theo hệ, thiết bị theo họ, phạm vi tuyến. */
export function measuredHtml(ctx: PanelContext, level: LabLevel): string {
  const sum = summaryOf(ctx, level);
  const floor = floorOf(ctx, level);
  const density = floor && floor.dt_san > 0 ? fmtNumber(sum.lengthMm / 1000 / floor.dt_san, 2) + ' m ống / m² sàn' : '— (không có m² sàn)';
  const sysRows = Object.keys(sum.lengthBySystem).sort((a, b) => sum.lengthBySystem[b] - sum.lengthBySystem[a])
    .map((k) => `<tr><td><span class="sw" style="background:${systemMeta(k).color}"></span>${esc(systemDisplayName(k))}</td><td class="num">${sum.countBySystem[k]}</td><td class="num">${fmtNumber(sum.lengthBySystem[k] / 1000, 1)}</td></tr>`).join('');
  const eqRows = Object.keys(sum.equipmentByFamily).sort((a, b) => sum.equipmentByFamily[b] - sum.equipmentByFamily[a])
    .map((k) => `<tr><td>${esc(k)}</td><td class="num">${sum.equipmentByFamily[k]}</td></tr>`).join('');
  return `<dl class="kv"><dt>Số đoạn</dt><dd>${sum.curveCount}</dd><dt>Tổng mét ống</dt><dd>${fmtMeters(sum.lengthMm, 1)}</dd><dt>Thiết bị</dt><dd>${sum.equipmentCount}</dd><dt>Mật độ</dt><dd>${density}</dd></dl>
    ${sysRows ? `<table class="t"><thead><tr><th>Hệ</th><th>Đoạn</th><th>m</th></tr></thead><tbody>${sysRows}<tr class="sum"><td>Tổng</td><td class="num">${sum.curveCount}</td><td class="num">${fmtNumber(sum.lengthMm / 1000, 1)}</td></tr></tbody></table>` : '<p class="hint">Tầng này không có đoạn ống nào trong TSV.</p>'}
    ${eqRows ? `<table class="t"><thead><tr><th>Thiết bị theo họ</th><th>SL</th></tr></thead><tbody>${eqRows}</tbody></table>` : ''}
    ${sum.bounds ? `<p class="hint">Phạm vi tuyến ống: ${fmtNumber(sum.bounds.maxX - sum.bounds.minX, 1)} × ${fmtNumber(sum.bounds.maxY - sum.bounds.minY, 1)} m (x × y), z ${fmtNumber(sum.bounds.minZ, 2)}…${fmtNumber(sum.bounds.maxZ, 2)} m.</p>` : ''}`;
}

/** Đầu bảng tầng: tên, cao độ, khối, nhóm, m², căn. */
export function levelHeadHtml(ctx: PanelContext, level: LabLevel): string {
  const floor = floorOf(ctx, level);
  const parts: string[] = [];
  parts.push(`<h3>${esc(level.name)}${level.quoteFloor ? `<span class="tag">báo giá: ${esc(level.quoteFloor)}</span>` : '<span class="tag">không có tầng báo giá</span>'}</h3>`);
  parts.push(`<dl class="kv"><dt>Cao độ (project_elev)</dt><dd>${signed(level.elevMm)}</dd><dt>Khối</dt><dd>${level.block ? esc(level.block) : '—'}</dd>`);
  if (floor) {
    parts.push(`<dt>Nhóm mặt bằng điển hình</dt><dd>${esc(floor.nhom)}</dd><dt>m² sàn</dt><dd>${fmtNumber(floor.dt_san, 0)} m²</dd><dt>Căn hộ tháp A / B</dt><dd>${floor.can_a} / ${floor.can_b}</dd>`);
  }
  parts.push('</dl>');
  if (level.mapNote) { parts.push(`<p class="note">${esc(level.mapNote)}</p>`); }
  return parts.join('');
}
