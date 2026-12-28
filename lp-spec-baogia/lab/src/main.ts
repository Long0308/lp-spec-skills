// main.ts — điểm vào: đọc dữ liệu toàn cục (LP_LAB, LP_DU_AN, LPBaoGiaCore), dựng cảnh, nối trạng thái ↔ URL ↔ giao diện.
import './style.css';
import * as THREE from 'three';
import type { Block, LabDataset } from './data.ts';
import {
  decodeDataset, findLevel, levelFrames, levelsByElevation, matchReport, summarizeBlocks, summarizeLevels, summarizeSystems, curveBounds
} from './data.ts';
import { DEFAULT_STATE, LabStore, readStateFromSearch, writeStateToSearch, type LabState } from './state.ts';
import { createScene, Frame } from './scene.ts';
import { CameraRig } from './camera.ts';
import { CutState } from './cut.ts';
import { CurveLayer, PulseLayer } from './systems.ts';
import { LevelLayer } from './levels.ts';
import { LabUI } from './ui.ts';

/** Khung tầng nới 1 m mỗi phía (quy ước hiển thị). */
const FRAME_PAD_M = 1;

function boot(): void {
  const app = document.getElementById('app');
  if (!app) { throw new Error('Thiếu <div id="app">'); }

  const initial = readStateFromSearch(location.search, DEFAULT_STATE);
  const raw = window.LP_LAB ? window.LP_LAB[initial.project] : undefined;
  if (!raw) {
    LabUI.showFatal(app, 'Chưa có dữ liệu lab cho dự án "' + initial.project + '"', [
      'Vỏ index.html phải nạp data/<mã>-lab.js (sinh bằng node tools/xuat_du_lieu.mjs) trước bundle lab.js.',
      'Các mã đang có: ' + (window.LP_LAB ? Object.keys(window.LP_LAB).join(', ') || '(không có)' : '(LP_LAB chưa nạp)')
    ]);
    return;
  }
  const project = window.LP_DU_AN ? window.LP_DU_AN[initial.project] ?? null : null;
  const core = window.LPBaoGiaCore ?? null;

  const ds: LabDataset = decodeDataset(raw);
  const allBounds = curveBounds(ds.curves);
  if (!allBounds) {
    LabUI.showFatal(app, 'Dữ liệu không có đoạn ống nào', ['Không dựng được cảnh.']);
    return;
  }
  const levelSummaries = summarizeLevels(ds);
  const blocks = summarizeBlocks(ds);
  const systems = summarizeSystems(ds);
  const match = matchReport(ds, project ? project.tang.map((f) => f.ten) : []);
  const frames = levelFrames(ds, levelSummaries, FRAME_PAD_M);

  const reducedMotion = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (reducedMotion) { initial.showPulse = false; }
  const store = new LabStore(initial);

  // ---------------------------------------------------------------- cảnh
  const frame = new Frame(allBounds);
  const cut = new CutState();
  let rig: CameraRig | null = null;
  let levelLayer: LevelLayer | null = null;

  const ui = new LabUI({
    ds, levelSummaries, blocks, systems, match, frames, project, core, store,
    onHome: () => rig?.goHome(),
    onFlyToLevel: (levelIndex) => {
      if (!rig || !levelLayer) { return; }
      const c = levelLayer.centerOf(levelIndex);
      const sz = levelLayer.sizeOf(levelIndex);
      if (!c || !sz) { return; }
      const box = new THREE.Box3(
        new THREE.Vector3(c.x - sz.x / 2, c.y - 2, c.z - sz.y / 2),
        new THREE.Vector3(c.x + sz.x / 2, c.y + 4, c.z + sz.y / 2)
      );
      rig.fly(rig.shotForBox(box, 35, 38), 1.4);
    }
  }, app);

  const sc = createScene(ui.glHost);
  rig = new CameraRig(sc.camera, sc.renderer.domElement);
  const curveLayer = new CurveLayer(ds, frame, cut.planes);
  const pulse = new PulseLayer(ds, frame, cut.planes);
  levelLayer = new LevelLayer(frames, frame, cut.planes, ds.levels.length);
  sc.scene.add(curveLayer.root, levelLayer.root, pulse.points, cut.gizmo);

  // ---------------------------------------------------------------- áp trạng thái lên cảnh
  const ranked = levelsByElevation(ds);
  const rankOf = new Map<number, number>();
  ranked.forEach((l, i) => rankOf.set(l.index, i));

  function offsetsFor(s: Readonly<LabState>): number[] {
    const gap = s.mode === 'tach' ? s.explodeGap : 0;
    return ds.levels.map((l) => (rankOf.get(l.index) ?? 0) * gap);
  }

  function visibleBlock(s: Readonly<LabState>): Block | null {
    return s.mode === 'mot-khoi' ? s.block : null;
  }

  function sceneBox(): THREE.Box3 {
    const box = curveLayer.visibleBox();
    if (box.isEmpty()) { box.setFromCenterAndSize(new THREE.Vector3(), new THREE.Vector3(10, 10, 10)); }
    return box;
  }

  function apply(s: Readonly<LabState>, prev: Readonly<LabState> | null): void {
    const ll = levelLayer!;
    const structural = !prev || s.mode !== prev.mode || s.explodeGap !== prev.explodeGap || s.block !== prev.block;
    if (structural) {
      const offsets = offsetsFor(s);
      curveLayer.setLevelOffsets(offsets);
      ll.setLevelOffsets(offsets);
      pulse.setLevelOffsets(offsets);
      const vb = visibleBlock(s);
      curveLayer.setVisibleBlock(vb);
      ll.setVisibleLevels(vb === null ? null : new Set(ds.levels.filter((l) => l.block === vb).map((l) => l.index)));
    }
    if (!prev || s.sectionScale !== prev.sectionScale) { curveLayer.setSectionScale(s.sectionScale); }
    if (!prev || s.system !== prev.system || structural) {
      curveLayer.setFocus(s.system);
      pulse.setSystem(s.system, visibleBlock(s));
    }
    if (!prev || s.showPulse !== prev.showPulse) { pulse.setEnabled(s.showPulse); }
    if (!prev || s.showCenterlines !== prev.showCenterlines) { curveLayer.setCenterlinesVisible(s.showCenterlines); }
    if (!prev || s.showLevelPlanes !== prev.showLevelPlanes) { ll.root.visible = s.showLevelPlanes; ll.setLabelsVisible(s.showLevelPlanes); }
    const lvl = findLevel(ds, s.level);
    ll.setSelected(lvl ? lvl.index : null);
    const box = sceneBox();
    cut.update(s.mode === 'cat', s.cutAxis, s.cutVertical, s.cutHorizontal, box);
    if (structural && prev) { rig!.fitBox(box.clone().expandByScalar(FRAME_PAD_M), true); }
  }

  apply(store.get(), null);
  rig.fitBox(sceneBox().expandByScalar(FRAME_PAD_M), false);
  store.subscribe((s, prev) => {
    apply(s, prev);
    try { history.replaceState(null, '', writeStateToSearch(s)); } catch { /* file:// có thể không cho đổi URL */ }
  });

  // ---------------------------------------------------------------- chọn bằng chuột
  const raycaster = new THREE.Raycaster();
  const pointer = new THREE.Vector2();
  let downAt: { x: number; y: number } | null = null;
  const canvas = sc.renderer.domElement;
  canvas.addEventListener('pointerdown', (e) => { downAt = { x: e.clientX, y: e.clientY }; });
  canvas.addEventListener('pointerup', (e) => {
    if (!downAt) { return; }
    const moved = Math.hypot(e.clientX - downAt.x, e.clientY - downAt.y);
    downAt = null;
    if (moved > 5) { return; }
    const rect = canvas.getBoundingClientRect();
    pointer.set(((e.clientX - rect.left) / rect.width) * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1);
    raycaster.setFromCamera(pointer, sc.camera);
    const targets = [...curveLayer.pickables(), ...(levelLayer!.root.visible ? levelLayer!.pickables() : [])];
    const hits = raycaster.intersectObjects(targets, false);
    for (const h of hits) {
      const c = curveLayer.curveOfHit(h);
      if (c) {
        if (c.levelIndex >= 0) {
          store.set({ level: ds.levels[c.levelIndex].slug });
          ui.toast(`${c.category} · ${c.system || '(không ghi hệ)'} · ${c.dMm > 0 ? 'Ø' + c.dMm : c.wMm + '×' + c.hMm} mm · ${(c.lengthMm / 1000).toFixed(2)} m · ${ds.levels[c.levelIndex].name}`);
        }
        return;
      }
      const li = levelLayer!.levelIndexOfHit(h);
      if (li !== null) { store.set({ level: ds.levels[li].slug }); return; }
    }
  });
  window.addEventListener('keydown', (e) => {
    if (e.target instanceof HTMLInputElement || e.target instanceof HTMLSelectElement) { return; }
    if (e.key === 'Escape') { store.set({ level: null }); }
    if (e.key === 'h' || e.key === 'H') { rig?.goHome(); }
  });

  // ---------------------------------------------------------------- vòng vẽ
  const clock = new THREE.Clock();
  let elapsed = 0;
  function tick(): void {
    const dt = Math.min(clock.getDelta(), 0.1);
    if (!reducedMotion) { elapsed += dt; }
    rig!.update(dt);
    pulse.tick(elapsed, sc.renderer.getPixelRatio());
    sc.renderer.render(sc.scene, sc.camera);
    sc.labelRenderer.render(sc.scene, sc.camera);
    requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', boot);
} else {
  boot();
}
