// levels.ts — mặt tầng tại ĐÚNG cao độ project_elev_mm.
// Khung mỗi tấm = hộp bao x-y của tuyến ống thuộc tầng (nới 1 m) — là PHẠM VI TUYẾN ỐNG trong mô hình,
// không phải biên sàn kiến trúc. Tầng không có ống mượn khung tầng gần nhất bên dưới và vẽ nét đứt.
import * as THREE from 'three';
import { CSS2DObject } from 'three/addons/renderers/CSS2DRenderer.js';
import type { LabLevel, LevelFrame } from './data.ts';
import { fmtNumber } from './data.ts';
import { PALETTE, type Frame } from './scene.ts';

interface LevelPlane {
  level: LabLevel;
  frame: LevelFrame;
  fill: THREE.Mesh;
  outline: THREE.Line;
  label: CSS2DObject;
  labelEl: HTMLDivElement;
  /** Tâm tấm (three) chưa cộng giãn tầng. */
  center: THREE.Vector3;
}

export class LevelLayer {
  readonly root = new THREE.Group();
  private planes: LevelPlane[] = [];
  private offsets: number[] = [];
  private selected: number | null = null;
  private readonly fillMat: THREE.MeshBasicMaterial;
  private readonly fillBorrowedMat: THREE.MeshBasicMaterial;
  private readonly fillSelectedMat: THREE.MeshBasicMaterial;
  private readonly lineMat: THREE.LineBasicMaterial;
  private readonly dashMat: THREE.LineDashedMaterial;
  private readonly lineSelectedMat: THREE.LineBasicMaterial;

  constructor(frames: LevelFrame[], private frame: Frame, clipPlanes: THREE.Plane[], levelCount: number) {
    this.offsets = new Array(levelCount).fill(0);
    const common = { transparent: true, side: THREE.DoubleSide, depthWrite: false, clippingPlanes: clipPlanes };
    this.fillMat = new THREE.MeshBasicMaterial({ ...common, color: new THREE.Color(PALETTE.pipeH), opacity: 0.07 });
    this.fillBorrowedMat = new THREE.MeshBasicMaterial({ ...common, color: new THREE.Color(PALETTE.muted), opacity: 0.03 });
    this.fillSelectedMat = new THREE.MeshBasicMaterial({ ...common, color: new THREE.Color(PALETTE.accent), opacity: 0.16 });
    this.lineMat = new THREE.LineBasicMaterial({ color: new THREE.Color(PALETTE.pipeH), transparent: true, opacity: 0.9, clippingPlanes: clipPlanes });
    this.dashMat = new THREE.LineDashedMaterial({ color: new THREE.Color(PALETTE.muted), dashSize: 1.2, gapSize: 0.8, transparent: true, opacity: 0.8, clippingPlanes: clipPlanes });
    this.lineSelectedMat = new THREE.LineBasicMaterial({ color: new THREE.Color(PALETTE.accent), clippingPlanes: clipPlanes });
    for (const f of frames) { this.planes.push(this.buildPlane(f)); }
    this.refresh();
  }

  private buildPlane(f: LevelFrame): LevelPlane {
    const elevM = f.level.elevMm / 1000;
    const a = this.frame.toScene(f.minX, f.minY, elevM);
    const b = this.frame.toScene(f.maxX, f.maxY, elevM);
    const minX = Math.min(a.x, b.x);
    const maxX = Math.max(a.x, b.x);
    const minZ = Math.min(a.z, b.z);
    const maxZ = Math.max(a.z, b.z);
    const center = new THREE.Vector3((minX + maxX) / 2, a.y, (minZ + maxZ) / 2);
    const w = maxX - minX;
    const d = maxZ - minZ;

    const fill = new THREE.Mesh(new THREE.PlaneGeometry(w, d), f.borrowedFrom ? this.fillBorrowedMat : this.fillMat);
    fill.rotation.x = -Math.PI / 2;
    fill.userData.levelIndex = f.level.index;

    const corners = [
      new THREE.Vector3(-w / 2, 0, -d / 2), new THREE.Vector3(w / 2, 0, -d / 2),
      new THREE.Vector3(w / 2, 0, d / 2), new THREE.Vector3(-w / 2, 0, d / 2), new THREE.Vector3(-w / 2, 0, -d / 2)
    ];
    const outline = new THREE.Line(new THREE.BufferGeometry().setFromPoints(corners), f.borrowedFrom ? this.dashMat : this.lineMat);
    outline.computeLineDistances();

    const labelEl = document.createElement('div');
    labelEl.className = 'lvl-label' + (f.borrowedFrom ? ' lvl-label--borrowed' : '');
    const sign = elevM >= 0 ? '+' : '−';
    labelEl.textContent = `${f.level.name} · ${sign}${fmtNumber(Math.abs(elevM), 2)} m`;
    labelEl.dataset.levelIndex = String(f.level.index);
    const label = new CSS2DObject(labelEl);
    // nhãn ở góc (minX, maxZ) tức góc Tây-Nam theo three (y Revit nhỏ nhất)
    label.position.set(-w / 2, 0, d / 2);
    label.center.set(0, 0.5);

    const group = new THREE.Group();
    group.add(fill, outline, label);
    group.position.copy(center);
    this.root.add(group);
    return { level: f.level, frame: f, fill, outline, label, labelEl, center };
  }

  setLevelOffsets(offsets: number[]): void {
    this.offsets = offsets;
    this.refresh();
  }

  setSelected(levelIndex: number | null): void {
    this.selected = levelIndex;
    this.refresh();
  }

  setLabelsVisible(on: boolean): void {
    for (const p of this.planes) { p.label.visible = on; }
  }

  private refresh(): void {
    for (const p of this.planes) {
      const g = p.fill.parent as THREE.Group;
      g.position.set(p.center.x, p.center.y + (this.offsets[p.level.index] || 0), p.center.z);
      const sel = this.selected === p.level.index;
      p.fill.material = sel ? this.fillSelectedMat : (p.frame.borrowedFrom ? this.fillBorrowedMat : this.fillMat);
      p.outline.material = sel ? this.lineSelectedMat : (p.frame.borrowedFrom ? this.dashMat : this.lineMat);
      p.labelEl.classList.toggle('lvl-label--selected', sel);
    }
  }

  pickables(): THREE.Object3D[] {
    return this.planes.filter((p) => p.fill.parent?.visible !== false).map((p) => p.fill);
  }

  levelIndexOfHit(hit: THREE.Intersection): number | null {
    const v = hit.object.userData.levelIndex;
    return typeof v === 'number' ? v : null;
  }

  /** Chỉ hiện các tấm thuộc tập tầng (null = tất cả). */
  setVisibleLevels(indices: Set<number> | null): void {
    for (const p of this.planes) {
      const g = p.fill.parent as THREE.Group;
      g.visible = indices === null || indices.has(p.level.index);
    }
  }

  /** Vị trí tâm tấm (three) sau giãn tầng — để bay camera tới tầng. */
  centerOf(levelIndex: number): THREE.Vector3 | null {
    const p = this.planes.find((x) => x.level.index === levelIndex);
    if (!p) { return null; }
    return new THREE.Vector3(p.center.x, p.center.y + (this.offsets[levelIndex] || 0), p.center.z);
  }

  sizeOf(levelIndex: number): THREE.Vector2 | null {
    const p = this.planes.find((x) => x.level.index === levelIndex);
    if (!p) { return null; }
    const geo = p.fill.geometry as THREE.PlaneGeometry;
    return new THREE.Vector2(geo.parameters.width, geo.parameters.height);
  }
}
