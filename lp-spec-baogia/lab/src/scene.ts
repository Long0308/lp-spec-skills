// scene.ts — renderer, ánh sáng, đổi hệ toạ độ Revit → three.
// Hệ Revit: x, y mặt bằng, z cao độ (m). Hệ three: Y hướng lên. Ánh xạ (x, y, z) → (x − cx, z, −(y − cy))
// với (cx, cy) là tâm hộp bao mặt bằng của toàn bộ tuyến ống, để mô hình đứng quanh gốc; cao độ giữ nguyên.
import * as THREE from 'three';
import { CSS2DRenderer } from 'three/addons/renderers/CSS2DRenderer.js';
import type { Bounds } from './data.ts';

export const PALETTE = Object.freeze({
  paper: '#F7FAFD',
  bg: '#FFFFFF',
  ink: '#0A2540',
  muted: '#5C6795',
  accent: '#0B4FD9',
  pipeH: '#5B9BF5',
  pipeV: '#9D9BF5',
  bad: '#D00000',
  good: '#3E8914',
  faded: '#DDE4EF'
});

export class Frame {
  readonly cx: number;
  readonly cy: number;

  constructor(bounds: Bounds) {
    this.cx = (bounds.minX + bounds.maxX) / 2;
    this.cy = (bounds.minY + bounds.maxY) / 2;
  }

  /** Điểm Revit (m) → three. */
  toScene(x: number, y: number, z: number, out: THREE.Vector3 = new THREE.Vector3()): THREE.Vector3 {
    return out.set(x - this.cx, z, -(y - this.cy));
  }

  /** Hộp bao Revit → Box3 three (chưa tính giãn tầng). */
  boxOf(b: Bounds): THREE.Box3 {
    const a = this.toScene(b.minX, b.minY, b.minZ);
    const c = this.toScene(b.maxX, b.maxY, b.maxZ);
    return new THREE.Box3().setFromPoints([a, c]);
  }
}

export interface SceneContext {
  renderer: THREE.WebGLRenderer;
  labelRenderer: CSS2DRenderer;
  scene: THREE.Scene;
  camera: THREE.PerspectiveCamera;
  host: HTMLElement;
  resize(): void;
}

/** Dựng renderer nền trắng + lớp nhãn HTML (CSS2D) chồng lên canvas. */
export function createScene(host: HTMLElement): SceneContext {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, powerPreference: 'high-performance' });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setClearColor(new THREE.Color(PALETTE.bg), 1);
  renderer.localClippingEnabled = true;
  renderer.domElement.id = 'gl';
  host.appendChild(renderer.domElement);

  const labelRenderer = new CSS2DRenderer();
  labelRenderer.domElement.id = 'labels';
  host.appendChild(labelRenderer.domElement);

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(PALETTE.bg);

  const camera = new THREE.PerspectiveCamera(38, 1, 0.5, 4000);

  const hemi = new THREE.HemisphereLight(0xffffff, 0xd9e2ee, 1.1);
  scene.add(hemi);
  const sun = new THREE.DirectionalLight(0xffffff, 1.4);
  sun.position.set(120, 220, 160);
  scene.add(sun);
  const fill = new THREE.DirectionalLight(0xffffff, 0.5);
  fill.position.set(-160, 80, -120);
  scene.add(fill);

  function resize(): void {
    const w = host.clientWidth || 1;
    const h = host.clientHeight || 1;
    renderer.setSize(w, h, false);
    labelRenderer.setSize(w, h);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }
  resize();
  window.addEventListener('resize', resize);

  return { renderer, labelRenderer, scene, camera, host, resize };
}
