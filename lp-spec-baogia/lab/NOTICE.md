# Ghi nhận nguồn

## Lõi viewer CDE (private)

Lớp hiển thị 3D là lõi viewer của kho `C:\dev\cde` (`Model Coordination/frontend`, `startViewer(root, opts)`), dựng bằng
`scripts/build_viewer.ps1` của skill `lp-glb-viewer` từ commit `a7817ad` (nhánh `dev`) bằng `git archive` — kho chỉ đọc, không
`npm install`, không sửa, không commit. Bản dựng nằm ở `lab/viewer/` (đã `.gitignore`): gói đang `private`, **chưa có giấy phép**,
không chép sang kho khác, không đăng công khai. Gói dữ liệu viewer theo đặc tả `Model Coordination/docs/VIEWER-BUNDLE.md` và
bộ kiểm `backend/cde_viewer_bundle.py` (nhánh `claude/v199-viewer-bundle-spec`); hợp đồng lệnh `contracts/viewer/commands.v1.json`.

## airsup-lab (MIT)

Cách tổ chức của bản v1 (đã dừng) học theo [AirsupHQ/airsup-lab](https://github.com/AirsupHQ/airsup-lab) (MIT): trạng thái + URL
(`src/state.ts`), rig bay camera (`src/camera.ts`), ý "cắt lớp bằng mặt phẳng kéo được" và "vệt sáng đi theo một dòng"
(`src/cut.ts`, `src/systems.ts`), bố cục `vite.config.mjs` / `tsconfig.json`, bảng "thứ gì là đo, thứ gì là ước lượng" trong README.
Không chép nguyên tệp nào.

## Thư viện

- [three.js](https://threejs.org) — MIT (v1 dùng trực tiếp; lõi CDE dùng three 0.183.2).
- Vite, TypeScript, esbuild — MIT; chỉ dùng lúc phát triển và build.

## Dữ liệu và thương hiệu

- Số đo trong `data/da1-lab.js` và gói `models/da1-m/` xuất từ mô hình Revit cơ điện dự án DA1 (TSV ở `D:\65.BIM-DAUTHAU-2026\outputs\claude-20261222\`);
  `data/da1.js` và `core/bao-gia-core.js` chép nguyên từ `web/` của skill `lp-spec-baogia` lúc build (chỉ đọc).
- Logo `assets/logo-ngang.png` thuộc chủ sở hữu thương hiệu; chỉ dùng trên thanh tiêu đề của trang nội bộ.
