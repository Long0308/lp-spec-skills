// cut.ts — hai mặt phẳng cắt (đứng + ngang) dùng chung cho mọi vật liệu qua renderer.localClippingEnabled.
// Không dựng nắp cắt (ống rỗng, nhìn xuyên là đúng); chỉ vẽ khung mặt cắt để biết đang cắt ở đâu.
import * as THREE from 'three';
import type { CutAxis } from './state.ts';
import { PALETTE } from './scene.ts';

const FAR = 1e6;

export class CutState {
  /** [0] mặt đứng, [1] mặt ngang. Hằng số FAR = không cắt. */
  readonly planes: THREE.Plane[] = [
    new THREE.Plane(new THREE.Vector3(-1, 0, 0), FAR),
    new THREE.Plane(new THREE.Vector3(0, -1, 0), FAR)
  ];
  /** Khung hiển thị vị trí hai mặt cắt (quy ước hiển thị). */
  readonly gizmo = new THREE.Group();
  private readonly verticalFrame: THREE.LineLoop;
  private readonly horizontalFrame: THREE.LineLoop;
  private readonly verticalFill: THREE.Mesh;
  private readonly horizontalFill: THREE.Mesh;

  constructor() {
    const lineMat = new THREE.LineBasicMaterial({ color: new THREE.Color(PALETTE.accent), transparent: true, opacity: 0.9 });
    const fillMat = new THREE.MeshBasicMaterial({ color: new THREE.Color(PALETTE.accent), transparent: true, opacity: 0.05, side: THREE.DoubleSide, depthWrite: false });
    const square = new THREE.BufferGeometry().setFromPoints([
      new THREE.Vector3(-0.5, -0.5, 0), new THREE.Vector3(0.5, -0.5, 0), new THREE.Vector3(0.5, 0.5, 0), new THREE.Vector3(-0.5, 0.5, 0)
    ]);
    this.verticalFrame = new THREE.LineLoop(square, lineMat);
    this.horizontalFrame = new THREE.LineLoop(square, lineMat);
    this.verticalFill = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), fillMat);
    this.horizontalFill = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), fillMat);
    this.gizmo.add(this.verticalFrame, this.verticalFill, this.horizontalFrame, this.horizontalFill);
    this.gizmo.visible = false;
  }

  /**
   * @param active  đang ở chế độ cắt lớp
   * @param axis    trục Revit của mặt cắt đứng: 'x' → cắt theo x; 'y' → cắt theo y (three −z)
   * @param fv      0..1 vị trí mặt đứng dọc trục (1 = không cắt)
   * @param fh      0..1 vị trí mặt ngang theo cao độ (1 = không cắt)
   * @param box     hộp bao hiện tại của cảnh (đã tính giãn tầng), toạ độ three
   */
  update(active: boolean, axis: CutAxis, fv: number, fh: number, box: THREE.Box3): void {
    const [pv, ph] = this.planes;
    this.gizmo.visible = active;
    if (!active) {
      pv.normal.set(-1, 0, 0); pv.constant = FAR;
      ph.normal.set(0, -1, 0); ph.constant = FAR;
      return;
    }
    const size = box.getSize(new THREE.Vector3());
    const center = box.getCenter(new THREE.Vector3());
    const pad = 0.5;
    // Mặt ngang: giữ y ≤ yc.  n = (0,−1,0), c = yc  ⇒  −y + yc ≥ 0.
    const yc = box.min.y + fh * (size.y + pad);
    ph.normal.set(0, -1, 0);
    ph.constant = fh >= 1 ? FAR : yc;
    this.horizontalFrame.visible = fh < 1;
    this.horizontalFill.visible = fh < 1;
    for (const o of [this.horizontalFrame, this.horizontalFill]) {
      o.position.set(center.x, yc, center.z);
      o.rotation.set(-Math.PI / 2, 0, 0);
      o.scale.set(size.x + 2, size.z + 2, 1);
    }
    if (axis === 'x') {
      // Giữ x ≤ xc.  n = (−1,0,0), c = xc.
      const xc = box.min.x + fv * (size.x + pad);
      pv.normal.set(-1, 0, 0);
      pv.constant = fv >= 1 ? FAR : xc;
      for (const o of [this.verticalFrame, this.verticalFill]) {
        o.position.set(xc, center.y, center.z);
        o.rotation.set(0, Math.PI / 2, 0);
        o.scale.set(size.z + 2, size.y + 2, 1);
      }
    } else {
      // Trục y Revit tăng ⇔ three z giảm. Cắt "y ≤ y_c" ⇔ giữ z ≥ zc.  n = (0,0,1), c = −zc.
      const zc = box.max.z - fv * (size.z + pad);
      pv.normal.set(0, 0, 1);
      pv.constant = fv >= 1 ? FAR : -zc;
      for (const o of [this.verticalFrame, this.verticalFill]) {
        o.position.set(center.x, center.y, zc);
        o.rotation.set(0, 0, 0);
        o.scale.set(size.x + 2, size.y + 2, 1);
      }
    }
    this.verticalFrame.visible = fv < 1;
    this.verticalFill.visible = fv < 1;
  }
}
