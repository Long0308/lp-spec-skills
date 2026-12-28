// systems.ts — vẽ 7.399 đoạn ống / ống gió / máng cáp đúng toạ độ và tiết diện từ TSV.
// - Mỗi khối (hầm, đế, tháp, mái) có 1 InstancedMesh trụ (ống tròn, d_mm) + 1 InstancedMesh hộp (w_mm × h_mm)
//   + 1 LineSegments đường tâm (luôn thấy được dù tiết diện nhỏ hơn 1 px ở góc nhìn toàn nhà).
// - Màu theo system_abbr (SYSTEM_META). "Đi theo" một hệ: hệ khác chuyển sang màu mờ.
// - Vệt sáng (PulseLayer): điểm chạy dọc từng đoạn của hệ đang chọn — QUY ƯỚC hiển thị, không phải chiều dòng chảy.
import * as THREE from 'three';
import type { Block, LabCurve, LabDataset } from './data.ts';
import { BLOCKS, systemMeta } from './data.ts';
import { PALETTE, type Frame } from './scene.ts';

/** Số liệu đã tính sẵn cho một đoạn để dựng lại ma trận nhanh khi giãn tầng / đổi phóng đại tiết diện. */
interface InstanceRecord {
  curve: LabCurve;
  mesh: 'pipe' | 'box';
  slot: number;
  /** Trung điểm đoạn (three), chưa cộng giãn tầng. */
  mid: THREE.Vector3;
  quat: THREE.Quaternion;
  lengthM: number;
  /** Tiết diện thật (m): ống tròn → (r, r); hộp → (w, h). */
  sx: number;
  sz: number;
}

interface BlockGroup {
  block: Block;
  group: THREE.Group;
  pipes: THREE.InstancedMesh;
  boxes: THREE.InstancedMesh;
  pipeRecords: InstanceRecord[];
  boxRecords: InstanceRecord[];
  lines: THREE.LineSegments;
  lineCurves: LabCurve[];
}

const UP = new THREE.Vector3(0, 1, 0);
const tmpM = new THREE.Matrix4();
const tmpP = new THREE.Vector3();
const tmpS = new THREE.Vector3();
const tmpColor = new THREE.Color();

/** Ma trận xoay sao cho trục Y cục bộ trùng hướng đoạn và trục Z cục bộ (chiều cao hộp) thẳng đứng nhất có thể. */
function orientation(dir: THREE.Vector3, out: THREE.Quaternion): THREE.Quaternion {
  const ref = Math.abs(dir.y) > 0.98 ? new THREE.Vector3(1, 0, 0) : UP;
  const right = new THREE.Vector3().crossVectors(ref, dir).normalize();
  const up = new THREE.Vector3().crossVectors(dir, right).normalize();
  const m = new THREE.Matrix4().makeBasis(right, dir, up);
  return out.setFromRotationMatrix(m);
}

export class CurveLayer {
  readonly root = new THREE.Group();
  private groups: BlockGroup[] = [];
  /** Đoạn không gán được khối (không có trong DA1 nhưng giữ đường dẫn để không âm thầm bỏ). */
  readonly unassigned: LabCurve[] = [];
  private offsets: number[];
  private sectionScale = 1;
  private focus: string | null = null;
  private readonly pipeMat: THREE.MeshStandardMaterial;
  private readonly boxMat: THREE.MeshStandardMaterial;
  private readonly lineMat: THREE.LineBasicMaterial;

  constructor(private ds: LabDataset, private frame: Frame, clipPlanes: THREE.Plane[]) {
    this.offsets = ds.levels.map(() => 0);
    this.pipeMat = new THREE.MeshStandardMaterial({ roughness: 0.55, metalness: 0.05, clippingPlanes: clipPlanes });
    this.boxMat = new THREE.MeshStandardMaterial({ roughness: 0.7, metalness: 0.0, clippingPlanes: clipPlanes });
    this.lineMat = new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, opacity: 0.85, clippingPlanes: clipPlanes });
    this.build();
  }

  private build(): void {
    const byBlock = new Map<Block, LabCurve[]>();
    for (const b of BLOCKS) { byBlock.set(b, []); }
    for (const c of this.ds.curves) {
      const block = c.levelIndex >= 0 ? this.ds.levels[c.levelIndex].block : null;
      if (!block) { this.unassigned.push(c); continue; }
      byBlock.get(block)!.push(c);
    }
    const cyl = new THREE.CylinderGeometry(0.5, 0.5, 1, 10, 1, false);
    const box = new THREE.BoxGeometry(1, 1, 1);
    for (const block of BLOCKS) {
      const curves = byBlock.get(block)!;
      const pipeCurves = curves.filter((c) => c.dMm > 0);
      const boxCurves = curves.filter((c) => !(c.dMm > 0));
      const pipes = new THREE.InstancedMesh(cyl, this.pipeMat, Math.max(pipeCurves.length, 1));
      const boxes = new THREE.InstancedMesh(box, this.boxMat, Math.max(boxCurves.length, 1));
      pipes.count = pipeCurves.length;
      boxes.count = boxCurves.length;
      pipes.frustumCulled = false;
      boxes.frustumCulled = false;
      const pipeRecords = pipeCurves.map((c, i) => this.record(c, 'pipe', i));
      const boxRecords = boxCurves.map((c, i) => this.record(c, 'box', i));
      const lines = this.buildLines(curves);
      const group = new THREE.Group();
      group.name = block;
      group.add(pipes, boxes, lines);
      pipes.userData.block = block;
      boxes.userData.block = block;
      this.root.add(group);
      this.groups.push({ block, group, pipes, boxes, pipeRecords, boxRecords, lines, lineCurves: curves });
    }
    this.refreshMatrices();
    this.refreshColors();
  }

  private record(c: LabCurve, mesh: 'pipe' | 'box', slot: number): InstanceRecord {
    const a = this.frame.toScene(c.x0, c.y0, c.z0);
    const b = this.frame.toScene(c.x1, c.y1, c.z1);
    const dir = new THREE.Vector3().subVectors(b, a);
    const lengthM = Math.max(dir.length(), 0.001);
    dir.normalize();
    const quat = orientation(dir, new THREE.Quaternion());
    const mid = new THREE.Vector3().addVectors(a, b).multiplyScalar(0.5);
    let sx: number;
    let sz: number;
    if (mesh === 'pipe') {
      sx = c.dMm / 1000;
      sz = sx;
    } else {
      // Hộp: w ngang, h đứng; kích thước 0 (không có trong TSV) thì dùng 0,05 m để còn nhìn thấy.
      sx = c.wMm > 0 ? c.wMm / 1000 : 0.05;
      sz = c.hMm > 0 ? c.hMm / 1000 : 0.05;
    }
    return { curve: c, mesh, slot, mid, quat, lengthM, sx, sz };
  }

  private buildLines(curves: LabCurve[]): THREE.LineSegments {
    const pos = new Float32Array(curves.length * 6);
    const col = new Float32Array(curves.length * 6);
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    geo.setAttribute('color', new THREE.BufferAttribute(col, 3));
    const lines = new THREE.LineSegments(geo, this.lineMat);
    lines.frustumCulled = false;
    return lines;
  }

  /** Cộng giãn tầng (m) cho từng tầng theo index trong ds.levels. */
  setLevelOffsets(offsets: number[]): void {
    this.offsets = offsets;
    this.refreshMatrices();
  }

  /** Phóng đại tiết diện khi hiển thị (×1 = thật). */
  setSectionScale(k: number): void {
    this.sectionScale = Math.max(0.1, k);
    this.refreshMatrices();
  }

  /** Hệ đang đi theo (null = tất cả). */
  setFocus(system: string | null): void {
    this.focus = system;
    this.refreshColors();
  }

  /** Chỉ hiện một khối (null = tất cả). */
  setVisibleBlock(block: Block | null): void {
    for (const g of this.groups) { g.group.visible = block === null || g.block === block; }
  }

  setCenterlinesVisible(on: boolean): void {
    for (const g of this.groups) { g.lines.visible = on; }
  }

  private offsetOf(c: LabCurve): number {
    return c.levelIndex >= 0 ? this.offsets[c.levelIndex] || 0 : 0;
  }

  private refreshMatrices(): void {
    for (const g of this.groups) {
      for (const r of g.pipeRecords) { this.writeMatrix(g.pipes, r); }
      for (const r of g.boxRecords) { this.writeMatrix(g.boxes, r); }
      g.pipes.instanceMatrix.needsUpdate = true;
      g.boxes.instanceMatrix.needsUpdate = true;
      g.pipes.computeBoundingSphere();
      g.boxes.computeBoundingSphere();
      const pos = g.lines.geometry.getAttribute('position') as THREE.BufferAttribute;
      const arr = pos.array as Float32Array;
      g.lineCurves.forEach((c, i) => {
        const dy = this.offsetOf(c);
        this.frame.toScene(c.x0, c.y0, c.z0, tmpP);
        arr[i * 6] = tmpP.x; arr[i * 6 + 1] = tmpP.y + dy; arr[i * 6 + 2] = tmpP.z;
        this.frame.toScene(c.x1, c.y1, c.z1, tmpP);
        arr[i * 6 + 3] = tmpP.x; arr[i * 6 + 4] = tmpP.y + dy; arr[i * 6 + 5] = tmpP.z;
      });
      pos.needsUpdate = true;
      g.lines.geometry.computeBoundingSphere();
    }
  }

  private writeMatrix(mesh: THREE.InstancedMesh, r: InstanceRecord): void {
    tmpP.copy(r.mid);
    tmpP.y += this.offsetOf(r.curve);
    tmpS.set(r.sx * this.sectionScale, r.lengthM, r.sz * this.sectionScale);
    tmpM.compose(tmpP, r.quat, tmpS);
    mesh.setMatrixAt(r.slot, tmpM);
  }

  private colorFor(system: string): THREE.Color {
    if (this.focus !== null && system !== this.focus) { return tmpColor.set(PALETTE.faded); }
    return tmpColor.set(systemMeta(system).color);
  }

  private refreshColors(): void {
    for (const g of this.groups) {
      for (const r of g.pipeRecords) { g.pipes.setColorAt(r.slot, this.colorFor(r.curve.system)); }
      for (const r of g.boxRecords) { g.boxes.setColorAt(r.slot, this.colorFor(r.curve.system)); }
      if (g.pipes.instanceColor) { g.pipes.instanceColor.needsUpdate = true; }
      if (g.boxes.instanceColor) { g.boxes.instanceColor.needsUpdate = true; }
      const col = g.lines.geometry.getAttribute('color') as THREE.BufferAttribute;
      const arr = col.array as Float32Array;
      g.lineCurves.forEach((c, i) => {
        const k = this.colorFor(c.system);
        arr[i * 6] = k.r; arr[i * 6 + 1] = k.g; arr[i * 6 + 2] = k.b;
        arr[i * 6 + 3] = k.r; arr[i * 6 + 4] = k.g; arr[i * 6 + 5] = k.b;
      });
      col.needsUpdate = true;
    }
  }

  /** Các mesh để raycast (chỉ khối đang hiện). */
  pickables(): THREE.Object3D[] {
    const out: THREE.Object3D[] = [];
    for (const g of this.groups) {
      if (!g.group.visible) { continue; }
      if (g.pipes.count > 0) { out.push(g.pipes); }
      if (g.boxes.count > 0) { out.push(g.boxes); }
    }
    return out;
  }

  /** Đoạn ứng với một kết quả raycast trên InstancedMesh. */
  curveOfHit(hit: THREE.Intersection): LabCurve | null {
    if (hit.instanceId === undefined) { return null; }
    for (const g of this.groups) {
      if (hit.object === g.pipes) { return g.pipeRecords[hit.instanceId]?.curve ?? null; }
      if (hit.object === g.boxes) { return g.boxRecords[hit.instanceId]?.curve ?? null; }
    }
    return null;
  }

  /** Hộp bao three của mọi đoạn đang hiện, đã tính giãn tầng. */
  visibleBox(): THREE.Box3 {
    const box = new THREE.Box3();
    for (const g of this.groups) {
      if (!g.group.visible) { continue; }
      g.lines.geometry.computeBoundingBox();
      if (g.lines.geometry.boundingBox) { box.union(g.lines.geometry.boundingBox); }
    }
    return box;
  }
}

// ------------------------------------------------------------------ vệt sáng

const PULSE_VERT = /* glsl */ `
attribute vec3 aStart;
attribute vec3 aEnd;
attribute float aPhase;
attribute float aOffset;
uniform float uTime;
uniform float uSpeed;
uniform float uSize;
#include <clipping_planes_pars_vertex>
void main() {
  vec3 d = aEnd - aStart;
  float len = max(length(d), 0.05);
  float t = fract(aPhase + uTime * uSpeed / len);
  vec3 p = aStart + d * t;
  p.y += aOffset;
  vec4 mvPosition = modelViewMatrix * vec4(p, 1.0);
  gl_Position = projectionMatrix * mvPosition;
  gl_PointSize = uSize;
  #include <clipping_planes_vertex>
}
`;

const PULSE_FRAG = /* glsl */ `
uniform vec3 uColor;
#include <clipping_planes_pars_fragment>
void main() {
  #include <clipping_planes_fragment>
  vec2 c = gl_PointCoord - 0.5;
  float r = length(c);
  if (r > 0.5) discard;
  float a = smoothstep(0.5, 0.12, r);
  gl_FragColor = vec4(mix(uColor, vec3(1.0), 0.35 * (1.0 - r * 2.0)), a);
}
`;

/** Điểm sáng chạy dọc từng đoạn của hệ đang chọn. Chỉ là hiệu ứng; không ngụ ý chiều dòng chảy thật. */
export class PulseLayer {
  readonly points: THREE.Points;
  private readonly material: THREE.ShaderMaterial;
  private curves: LabCurve[] = [];
  private offsets: number[] = [];
  enabled = true;

  constructor(private ds: LabDataset, private frame: Frame, clipPlanes: THREE.Plane[]) {
    this.material = new THREE.ShaderMaterial({
      vertexShader: PULSE_VERT,
      fragmentShader: PULSE_FRAG,
      uniforms: {
        uTime: { value: 0 },
        uSpeed: { value: 2.5 },
        uSize: { value: 7 },
        uColor: { value: new THREE.Color(PALETTE.accent) }
      },
      transparent: true,
      depthWrite: false,
      clipping: true,
      clippingPlanes: clipPlanes
    });
    this.points = new THREE.Points(new THREE.BufferGeometry(), this.material);
    this.points.frustumCulled = false;
    this.points.visible = false;
    this.offsets = ds.levels.map(() => 0);
  }

  /** Dựng lại điểm cho hệ `system` (null = tắt). */
  setSystem(system: string | null, visibleBlock: Block | null): void {
    if (system === null) {
      this.curves = [];
      this.points.visible = false;
      return;
    }
    this.curves = this.ds.curves.filter((c) => {
      if (c.system !== system) { return false; }
      if (visibleBlock === null) { return true; }
      return c.levelIndex >= 0 && this.ds.levels[c.levelIndex].block === visibleBlock;
    });
    const n = this.curves.length;
    const start = new Float32Array(n * 3);
    const end = new Float32Array(n * 3);
    const phase = new Float32Array(n);
    const p = new THREE.Vector3();
    this.curves.forEach((c, i) => {
      this.frame.toScene(c.x0, c.y0, c.z0, p);
      start[i * 3] = p.x; start[i * 3 + 1] = p.y; start[i * 3 + 2] = p.z;
      this.frame.toScene(c.x1, c.y1, c.z1, p);
      end[i * 3] = p.x; end[i * 3 + 1] = p.y; end[i * 3 + 2] = p.z;
      // pha tất định theo chỉ số để cùng dữ liệu luôn cho cùng hình
      phase[i] = ((i * 0.6180339887) % 1);
    });
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(start.slice(), 3));
    geo.setAttribute('aStart', new THREE.BufferAttribute(start, 3));
    geo.setAttribute('aEnd', new THREE.BufferAttribute(end, 3));
    geo.setAttribute('aPhase', new THREE.BufferAttribute(phase, 1));
    geo.setAttribute('aOffset', new THREE.BufferAttribute(new Float32Array(n), 1));
    this.points.geometry.dispose();
    this.points.geometry = geo;
    this.applyOffsets();
    this.material.uniforms.uColor.value.set(systemMeta(system).color);
    this.points.visible = this.enabled && n > 0;
  }

  setLevelOffsets(offsets: number[]): void {
    this.offsets = offsets;
    this.applyOffsets();
  }

  private applyOffsets(): void {
    const attr = this.points.geometry.getAttribute('aOffset') as THREE.BufferAttribute | undefined;
    if (!attr) { return; }
    const arr = attr.array as Float32Array;
    this.curves.forEach((c, i) => { arr[i] = c.levelIndex >= 0 ? this.offsets[c.levelIndex] || 0 : 0; });
    attr.needsUpdate = true;
  }

  setEnabled(on: boolean): void {
    this.enabled = on;
    this.points.visible = on && this.curves.length > 0;
  }

  tick(timeSec: number, pixelRatio: number): void {
    this.material.uniforms.uTime.value = timeSec;
    this.material.uniforms.uSize.value = 7 * pixelRatio;
  }
}
