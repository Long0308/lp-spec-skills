// page.ts — trang bọc: bảng số của lab (data.ts + lõi báo giá) đứng cạnh LÕI VIEWER CDE (skill lp-glb-viewer) trong iframe,
// nối bằng hợp đồng lệnh v1 (contracts/viewer/commands.v1.json): chọn tầng → filter/isolate + section level; chọn hệ → filter system.
// Cùng origin (serve.mjs, 127.0.0.1) nên gọi thẳng iframe.contentWindow.viewerTest.runAgentCommands([...]).
import './style.css';
import './page.css';
import type { LabDataset, LabLevel } from './data.ts';
import { decodeDataset, findLevel, levelFrames, matchReport, summarizeBlocks, summarizeLevels, summarizeSystems } from './data.ts';
import { DEFAULT_STATE, readStateFromSearch, writeStateToSearch, type QuoteOption } from './state.ts';
import { compareHtml, esc, levelHeadHtml, levelOptionsHtml, measuredHtml, mismatchHtml, moneyHtml, systemListHtml, totalLine, type PanelContext } from './panels.ts';

/** Kết quả một lệnh theo hợp đồng v1 (agent_commands.js: { ok, cmd, affected, message, error? }). */
interface AgentResult { ok: boolean; cmd: string | null; affected: number; message?: string; error?: string }
interface ViewerTest { runAgentCommands?: (list: unknown[]) => Promise<AgentResult[]> }
type ViewerWindow = Window & { viewerTest?: ViewerTest };

const VIEWER_JOB = 'da1-m';
const VIEWER_URL = `/app/glb.html?job=${encodeURIComponent(VIEWER_JOB)}`;

function $<T extends HTMLElement = HTMLElement>(sel: string): T {
  const el = document.querySelector(sel);
  if (!el) { throw new Error('Thiếu phần tử ' + sel); }
  return el as T;
}

function boot(): void {
  const app = document.getElementById('app');
  if (!app) { throw new Error('Thiếu <div id="app">'); }
  const state0 = readStateFromSearch(location.search, DEFAULT_STATE);
  const raw = window.LP_LAB ? window.LP_LAB[state0.project] : undefined;
  if (!raw) {
    app.innerHTML = `<div class="error-box"><h2>Chưa có dữ liệu lab cho dự án "${esc(state0.project)}"</h2><p>Trang cần data/&lt;mã&gt;-lab.js nạp trước lab-page.js.</p></div>`;
    return;
  }
  const project = window.LP_DU_AN ? window.LP_DU_AN[state0.project] ?? null : null;
  const core = window.LPBaoGiaCore ?? null;
  const ds: LabDataset = decodeDataset(raw);
  const ctx: PanelContext = {
    ds,
    levelSummaries: summarizeLevels(ds),
    blocks: summarizeBlocks(ds),
    systems: summarizeSystems(ds),
    match: matchReport(ds, project ? project.tang.map((f) => f.ten) : []),
    project,
    core
  };
  levelFrames(ds, ctx.levelSummaries, 1); // chỉ để chắc hàm gộp không ném; khung tầng là việc của viewer

  let option: QuoteOption = state0.option;
  let level: LabLevel | null = findLevel(ds, state0.level);
  let system: string | null = state0.system;

  const title = project ? project.ten : 'Dự án ' + ds.ma.toUpperCase();
  const sub = project ? `${project.lod} · ${project.dia_diem}` : '';
  const optionButtons = (project ? project.phuong_an : [{ so: 1, ten: '' }, { so: 2, ten: '' }, { so: 3, ten: '' }])
    .map((o) => `<button data-option="${o.so}" title="${esc(o.ten)}">PA ${o.so}</button>`).join('');
  app.innerHTML = `
<header class="topbar">
  <img class="logo" src="assets/logo-ngang.png" alt="LPOpenBIM">
  <div class="title"><b>${esc(title)}</b><span>${esc(sub)} · LAB: số đo Revit + lõi viewer CDE</span></div>
  <div class="spacer"></div>
  <div class="seg" role="group" aria-label="Phương án báo giá" id="opt-seg">${optionButtons}</div>
  <div class="total"><div class="k" id="total-k"></div><div class="v" id="total-v"></div></div>
  <button class="btn" id="btn-all" title="show_all + clear_section">Hiện tất cả</button>
</header>
<aside class="panel page-left" aria-label="Bảng số">
  <section>
    <h2>Tầng</h2>
    <div class="ctl"><select id="level-select" aria-label="Chọn tầng"></select></div>
    <p class="hint">Chọn tầng ⇒ viewer nhận <code>filter · isolate · level</code> và <code>section · level</code>. Tên tầng gửi đi khớp <code>levels.json</code> của gói.</p>
    <div id="viewer-status" class="status" aria-live="polite">Đang chờ viewer nạp mô hình…</div>
    <div id="level-body"></div>
  </section>
  <section>
    <h2>Đi theo một hệ</h2>
    <ul class="sys-list" id="sys-list"></ul>
    <p class="hint">Chọn hệ ⇒ <code>filter · isolate · system</code>. Tên tiếng Việt suy từ quy ước viết tắt HVAC thông dụng; hệ chỉ ghi viết tắt là chưa đối chiếu được chú giải bản vẽ.</p>
  </section>
  <section><h2>Mô hình hiện có so với phạm vi báo giá</h2>${compareHtml(ctx)}</section>
  <section><h2>Chỗ không khớp và ghi chú dữ liệu</h2>${mismatchHtml(ctx)}</section>
  <section><h2>Nguồn</h2><p class="hint">${esc(ds.sourceDir)} (xuất ${esc(ds.exportedOn)}) · báo giá: web/data/${esc(ds.ma)}.js · lõi: bao-gia-core ${core ? esc(core.version) : 'không nạp được'} · viewer: lõi CDE (lp-glb-viewer), gói sinh bởi tools/tao_goi_viewer.mjs.</p></section>
</aside>
<main class="page-viewer">
  <iframe id="viewer" src="${VIEWER_URL}" title="Viewer CDE" allow="fullscreen"></iframe>
</main>`;

  const iframe = $<HTMLIFrameElement>('#viewer');
  const statusEl = $('#viewer-status');
  const levelSelect = $<HTMLSelectElement>('#level-select');
  let viewerReady = false;

  function viewerTest(): ViewerTest | null {
    try {
      const w = iframe.contentWindow as ViewerWindow | null;
      return w && w.viewerTest ? w.viewerTest : null;
    } catch { return null; }
  }
  function viewerStat(): string {
    try { return iframe.contentDocument?.querySelector('#stat')?.textContent ?? ''; } catch { return ''; }
  }
  function setStatus(html: string, kind: 'ok' | 'bad' | ''): void {
    statusEl.innerHTML = html;
    statusEl.className = 'status' + (kind ? ' status--' + kind : '');
  }

  async function send(cmds: unknown[]): Promise<AgentResult[]> {
    const t = viewerTest();
    if (!t || !t.runAgentCommands) { setStatus('Viewer chưa sẵn sàng (chưa có runAgentCommands).', 'bad'); return []; }
    const res = await t.runAgentCommands(cmds);
    const line = res.map((r) => `${r.cmd ?? '?'}: ${r.ok ? 'ok' : 'LỖI'}${r.affected ? ` · ${r.affected} phần tử` : ''}${r.error ? ` · ${r.error}` : ''}`).join(' | ');
    setStatus(esc(line), res.every((r) => r.ok) ? 'ok' : 'bad');
    return res;
  }

  function applySelection(): void {
    if (!viewerReady) { return; }
    const cmds: unknown[] = [{ v: 1, cmd: 'show_all' }, { v: 1, cmd: 'clear_section' }];
    if (level && system !== null) {
      // hợp đồng v1: các tiêu chí trong một lệnh filter là AND
      cmds.push({ v: 1, cmd: 'filter', then: 'isolate', level: level.name, system: system === '' ? '(không ghi hệ)' : system });
      cmds.push({ v: 1, cmd: 'section', mode: 'level', level: level.name });
    } else if (level) {
      cmds.push({ v: 1, cmd: 'filter', then: 'isolate', level: level.name });
      cmds.push({ v: 1, cmd: 'section', mode: 'level', level: level.name });
    } else if (system !== null) {
      if (system === '') { setStatus('Máng cáp không ghi hệ (elsys = không) nên không lọc được bằng system; hiện tất cả.', 'bad'); }
      else { cmds.push({ v: 1, cmd: 'filter', then: 'isolate', system }); }
    }
    void send(cmds);
  }

  function render(): void {
    for (const b of app!.querySelectorAll<HTMLButtonElement>('#opt-seg button')) { b.setAttribute('aria-pressed', String(Number(b.dataset.option) === option)); }
    const t = totalLine(ctx, option);
    $('#total-k').textContent = t.label;
    const v = $('#total-v');
    v.textContent = t.value; v.title = t.title; v.className = 'v' + (t.bad ? ' bad' : '');
    levelSelect.innerHTML = levelOptionsHtml(ctx, level);
    $('#sys-list').innerHTML = systemListHtml(ctx, system);
    const body = $('#level-body');
    if (!level) {
      body.innerHTML = `<p class="hint">Chọn một tầng ở trên để xem m², số căn, mét ống từng hệ, thiết bị và tiền dựng mô hình theo phương án.${state0.level && !level ? ` <span class="warn">Không thấy tầng "${esc(state0.level)}" trên URL.</span>` : ''}</p>`;
    } else {
      body.innerHTML = `${levelHeadHtml(ctx, level)}
        <h2 style="margin-top:12px">Đo từ mô hình (TSV)</h2>${measuredHtml(ctx, level)}
        <h2 style="margin-top:12px">Tiền dựng mô hình tầng này — PA ${option}</h2>${moneyHtml(ctx, level, option)}`;
    }
    try { history.replaceState(null, '', writeStateToSearch({ ...state0, option, level: level ? level.slug : null, system })); } catch { /* bỏ qua */ }
  }

  $('#opt-seg').addEventListener('click', (e) => {
    const b = (e.target as HTMLElement).closest('button[data-option]') as HTMLButtonElement | null;
    if (!b) { return; }
    option = Number(b.dataset.option) as QuoteOption;
    render();
  });
  levelSelect.addEventListener('change', () => { level = findLevel(ds, levelSelect.value || null); render(); applySelection(); });
  $('#sys-list').addEventListener('click', (e) => {
    const b = (e.target as HTMLElement).closest('[data-system]') as HTMLElement | null;
    if (!b) { return; }
    const v = b.dataset.system as string;
    system = v === '*' ? null : (v === 'trong' ? '' : v);
    render();
    applySelection();
  });
  $('#btn-all').addEventListener('click', () => { level = null; system = null; render(); void send([{ v: 1, cmd: 'show_all' }, { v: 1, cmd: 'clear_section' }]); });

  render();

  // Chờ viewer nạp xong (dòng #stat có "tam giác") rồi mới gửi lệnh từ URL (?tang=, ?he=).
  const started = Date.now();
  const timer = window.setInterval(() => {
    const t = viewerTest();
    const stat = viewerStat();
    if (t && t.runAgentCommands && /tam giác/.test(stat)) {
      window.clearInterval(timer);
      viewerReady = true;
      setStatus('Viewer sẵn sàng: ' + esc(stat.replace(/\s+/g, ' ').trim()), 'ok');
      applySelection();
    } else if (Date.now() - started > 180000) {
      window.clearInterval(timer);
      setStatus('Viewer không báo nạp xong sau 180 s' + (t ? '' : ' (không thấy window.viewerTest — lõi dựng từ commit không có hợp đồng lệnh?)'), 'bad');
    }
  }, 500);
}

if (document.readyState === 'loading') { document.addEventListener('DOMContentLoaded', boot); } else { boot(); }
