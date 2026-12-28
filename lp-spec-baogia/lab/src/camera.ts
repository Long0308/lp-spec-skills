// camera.ts — OrbitControls + "bay" tới một khung nhìn (ý tưởng CameraRig của airsup-lab, viết lại gọn).
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

export interface Shot {
  pos: THREE.Vector3;
  target: THREE.Vector3;
}

const easeInOut = (t: number): number => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

export class CameraRig {
  readonly controls: OrbitControls;
  private from: Shot | null = null;
  private to: Shot | null = null;
  private t = 1;
  private dur = 1;
  /** Khung nhìn gốc (đặt bởi fitBox lần đầu). */
  home: Shot | null = null;
  readonly reducedMotion: boolean;

  constructor(private camera: THREE.PerspectiveCamera, domElement: HTMLElement) {
    this.controls = new OrbitControls(camera, domElement);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.08;
    this.controls.screenSpacePanning = true;
    this.controls.maxPolarAngle = Math.PI * 0.95;
    this.controls.addEventListener('start', () => { this.from = null; this.to = null; this.t = 1; });
    this.reducedMotion = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
  }

  /** Khung nhìn góc 3/4 từ phía Nam-Đông, nhìn vào tâm hộp, đủ xa để thấy hết hộp. */
  shotForBox(box: THREE.Box3, azimuthDeg = 35, elevationDeg = 26): Shot {
    const size = new THREE.Vector3();
    box.getSize(size);
    const center = new THREE.Vector3();
    box.getCenter(center);
    const radius = Math.max(size.length() / 2, 1);
    const fov = THREE.MathUtils.degToRad(this.camera.fov);
    const aspect = Math.max(this.camera.aspect, 0.5);
    const hFov = 2 * Math.atan(Math.tan(fov / 2) * aspect);
    const dist = radius / Math.sin(Math.min(fov, hFov) / 2) * 1.05;
    const az = THREE.MathUtils.degToRad(azimuthDeg);
    const el = THREE.MathUtils.degToRad(elevationDeg);
    const pos = new THREE.Vector3(
      center.x + dist * Math.cos(el) * Math.sin(az),
      center.y + dist * Math.sin(el),
      center.z + dist * Math.cos(el) * Math.cos(az)
    );
    return { pos, target: center };
  }

  set(shot: Shot): void {
    this.camera.position.copy(shot.pos);
    this.controls.target.copy(shot.target);
    this.controls.update();
    this.from = null;
    this.to = null;
    this.t = 1;
  }

  fly(shot: Shot, dur = 1.2): void {
    if (this.reducedMotion || dur <= 0) { this.set(shot); return; }
    this.from = { pos: this.camera.position.clone(), target: this.controls.target.clone() };
    this.to = { pos: shot.pos.clone(), target: shot.target.clone() };
    this.t = 0;
    this.dur = dur;
  }

  /** Đặt khung nhìn gốc theo hộp bao và nhảy tới đó. */
  fitBox(box: THREE.Box3, animate = false): void {
    const shot = this.shotForBox(box);
    this.home = shot;
    this.controls.maxDistance = Math.max(box.getSize(new THREE.Vector3()).length() * 4, 50);
    if (animate) { this.fly(shot); } else { this.set(shot); }
  }

  goHome(): void {
    if (this.home) { this.fly(this.home); }
  }

  update(dt: number): void {
    if (this.from && this.to && this.t < 1) {
      this.t = Math.min(1, this.t + dt / this.dur);
      const e = easeInOut(this.t);
      this.camera.position.lerpVectors(this.from.pos, this.to.pos, e);
      this.controls.target.lerpVectors(this.from.target, this.to.target, e);
      if (this.t >= 1) { this.from = null; this.to = null; }
    }
    this.controls.update();
  }
}
