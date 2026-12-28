# LAB DA1 — số đo Revit + lõi viewer CDE + lõi báo giá

Lab dựng mô hình cơ điện DA1 từ **số đo xuất ra TSV** của mô hình Revit (7.399 đoạn ống / ống gió / máng cáp, 33 cao độ,
489 thiết bị), hiển thị bằng **lõi viewer của CDE** (skill `lp-glb-viewer`) và gắn **lõi báo giá BIM** của skill
(`web/core/bao-gia-core.js`) để xem m², số căn, mét ống từng hệ và tiền dựng mô hình từng tầng theo phương án.
Lớp hiển thị KHÔNG tự viết: lab chỉ sinh **gói dữ liệu viewer** đúng đặc tả `VIEWER-BUNDLE.md` và một **trang bọc**
nói chuyện với viewer bằng **hợp đồng lệnh v1** (`contracts/viewer/commands.v1.json`).

## Chạy (đã đo 22/12/2026)

```bash
cd lab
npm install                              # three, vite, typescript, @types/three (cho lớp dữ liệu + trang bọc)
npm run data                             # 3 tệp TSV → data/da1-lab.js
npm test                                 # node --test tests/*.test.mjs — mốc đo trước từ TSV + lõi báo giá
node tools/tao_goi_viewer.mjs            # data/da1-lab.js → models/da1-m/ (gói viewer v1 + da1-m.elements.tsv)
py -3.13 <kho CDE>/backend/cde_viewer_bundle.py models/da1-m/viewer     # bộ kiểm gói (nhánh claude/v199-viewer-bundle-spec) ⇒ errors=0
powershell -NoProfile -ExecutionPolicy Bypass -File ..\..\lp-glb-viewer\scripts\build_viewer.ps1 ^
  -Repo C:\dev\cde -Commit refs/heads/dev -NodeModules "<node_modules có esbuild 0.25.12 + three 0.183.2>" -Out viewer
                                         # dựng lõi viewer vào viewer/app (git archive, không ghi vào kho, không npm install)
npx vite build -c vite.page.config.mjs   # trang bọc → page/
node tools/chep_trang.mjs                # page/ → viewer/app/lab/
node ..\..\lp-glb-viewer\scripts\serve.mjs --app viewer\app --model da1-m=models\da1-m --port 18961   # chỉ 127.0.0.1
```

**Bật, tắt nhanh:** `tools\chay_lab.ps1` (đang chạy rồi thì chỉ in địa chỉ) · `-TuKhoiDong` đặt lối tắt Startup để đăng nhập Windows là lab tự chạy, không hiện cửa sổ · `-GoTuKhoiDong` gỡ lối tắt · `-Dung` dừng đúng tiến trình lab.

Mở `http://127.0.0.1:18961/app/lab/lab.html` (trang bọc) hoặc `http://127.0.0.1:18961/app/glb.html?job=da1-m` (viewer trần).
Tham số trang bọc: `?tang=tang-7` (hoặc `tang=Tầng 7`, `TẦNG 7`, `b3`, `tang-mai`, `mai-tum`) · `?he=SAD` · `?phuong-an=1|2|3`.

Nghiệm thu: `node ..\..\lp-glb-viewer\scripts\check_page.mjs --url http://127.0.0.1:18961/app/glb.html?job=da1-m --smoke --shot anh.png`.

`node --test lab/tests/` (thư mục trần) **không** chạy trên Node 24 — Node coi tên thư mục là một tệp test; dùng dạng glob như trên.

## Thư mục

```
tools/xuat_du_lieu.mjs   TSV → data/da1-lab.js (globalThis.LP_LAB.da1); ghi cảnh báo dòng không khớp
tools/tao_goi_viewer.mjs data/da1-lab.js → models/<id>/viewer/ (manifest, t1_<levelId>.glb, el*.bin, levels/systems.json, props/, table/)
tools/chep_trang.mjs     page/ → viewer/app/lab/
data/da1-lab.js          dữ liệu đo, dạng cột; thuộc sản phẩm
models/da1-m/            gói viewer sinh ra (8,4 MB + elements.tsv 0,4 MB) — sinh lại được bằng một lệnh
src/data.ts              kiểu dữ liệu + hàm gộp THUẦN: theo tầng, khối, hệ; LEVEL_MAP; SYSTEM_META; khung tầng; dùng chung cho test, bộ chuyển gói, trang bọc
src/state.ts             trạng thái + đọc/ghi URL
src/panels.ts            HTML thuần cho bảng số (tầng, hệ, so sánh, chỗ không khớp, tiền từ lõi báo giá trong try/catch)
src/page.ts, page.css, page.html   trang bọc: bảng số + iframe viewer CDE + hợp đồng lệnh v1
vite.page.config.mjs     build trang bọc (IIFE) → page/
tests/data.test.mjs      mốc đo trước từ TSV + mốc lõi báo giá (ba phương án, gói, số người 4 → 5) + bản chép lõi trong page/ trùng web/
viewer/                  BẢN DỰNG LÕI CDE (gói private, chưa có giấy phép) — chỉ trên máy, đã .gitignore
```

Di sản v1 (cảnh three.js tự dựng, đã dừng theo quyết định 22/12 — còn trên đĩa, chờ quyết giữ/xoá):
`src/scene.ts`, `camera.ts`, `cut.ts`, `levels.ts`, `systems.ts`, `ui.ts`, `main.ts`, `style.css` (trang bọc vẫn dùng chung bảng màu/khung của `style.css`),
`index.html`, `dev.html`, `vite.config.mjs`, `dist/` (mở `dist/index.html` bằng file:// là chạy).

## Gói viewer sinh từ số đo — thứ gì là đo, thứ gì là suy

| Từ TSV (không sửa) | Do bộ chuyển quyết (ghi rõ) |
|---|---|
| Hai đầu mỗi đoạn (x0,y0,z0 → x1,y1,z1), `length_mm`, `d_mm` / `w_mm × h_mm`, `system_abbr`, `ref_level`, `project_elev_mm` | Ống tròn = trụ 10 cạnh theo `d_mm`; ống gió / máng cáp = hộp `w × h`; kích thước 0 ⇒ 50 mm để còn nhìn thấy |
| Thiết bị: họ, loại, tầng, z — **không có x, y ⇒ không vào gói**, chỉ đếm trong bảng số | `offset_m` = [tâm X, Y thấp nhất, tâm Z] (theo `glb.rs:376-394`); hệ Revit (x,y,z) → glTF (x, z, −y) |
| 33 cao độ thật → `levels.json`; `ellevel.bin` theo `ref_level` (không gán lại theo z) | `slot` = 1; tile `t1_<levelId>.glb` theo tầng; một primitive mỗi hệ; `_ID` = chỉ số phần tử |
| | GlobalId **tổng hợp** từ ElementId (TSV không có GUID IFC); `unique_id` trống; `coords` null |
| | Không meshopt / không lượng tử (extensionsRequired rỗng); không node instanced; không co, tê, phụ kiện |

Khác với gói do add-in CDE xuất từ Revit: add-in có hình thật của co/tê/phụ kiện/thiết bị, GUID IFC thật, meshopt + quantization,
instancing, `coords.json`, `elaxis.bin`, bảng tham số đầy đủ. Gói của lab chỉ là **tuyến thẳng đo được**.

## Ánh xạ tầng và tên hệ (bảng `LEVEL_MAP`, `SYSTEM_META` trong `src/data.ts`)

B1/B2/B3 → Tầng hầm 1/2/3 · TẦNG 1…6 → Khối đế · TẦNG 7…27 → Khối tháp · TẦNG MÁI → "Tầng kỹ thuật mái" (**suy đoán**, tên khác nhau) ·
MÁI TUM → khối Mái, không có tầng báo giá riêng · SÂN ĐƯỜNG → không có tầng báo giá, không có ống. Chỗ không khớp hiện trên trang bọc.

Tên tiếng Việt của hệ (SAD gió cấp, RAD gió hồi, FAD gió tươi, EAD gió thải, SEAD hút khói, PAD tăng áp, GAS ống gas lạnh, CD nước ngưng)
là **quy ước viết tắt HVAC thông dụng** đối chiếu tên quạt trong TSV (PAF/SEAF/FAF/EAF); OAD, TEAD, KEAD chưa đối chiếu được nên chỉ hiện viết tắt.

## Cửa nghiệm thu (đã đo 22/12/2026; mốc lõi báo giá đo lại 23/12/2026 sau khi có chi phí theo gói)

1. `node --test lab/tests/*.test.mjs`: 17/17 (7.399 đoạn · 14.989,698 m · hầm 2.364,7 · đế 8.092,3 · tháp 4.189,3 · mái 343,4 · 489 thiết bị · VRV tháp 41 · 249 căn; mốc lõi báo giá chưa VAT PA1 1.067.208.400 · PA2 3.153.068.900 · PA3 3.536.598.400, gồm gói phần cứng, phần mềm 340.000.000 đ ở PA1 và 680.000.000 đ ở PA2, PA3; số người 4 → 5 làm PA2, PA3 +170.000.000 đ; bản chép lõi và dữ liệu web trong `page/` phải trùng bản gốc, lệch là quên build lại).
2. Bộ kiểm gói: `errors=0 warnings=0` — 7.399 phần tử · 204.204 tam giác · 32 tile · GLB 3.316.696 byte · `viewer/` 8.378.006 byte.
3. `check_page.mjs --smoke`: `ok:true`, `smokeOk:true`, consoleErrors 0, httpErrors [], stat `32 phần · 204.204 tam giác` (= gói); lọc tầng giữa cô lập 85 = 85 đoạn TẦNG 13.
4. Trang bọc `?tang=tang-7`: `filter: ok · 681 phần tử | section: ok` (= 681 đoạn TẦNG 7); `?he=SAD`: `filter: ok · 350` (= 350 đoạn SAD).
5. Tổng chiều dài từ `table/*.tsv` và `props/*.json` trong gói = 14.989,698 m.

## Hạn chế đã biết

- Lõi dựng từ `refs/heads/dev` (a7817ad) chứ không từ `main` (701bd4a): `main` chưa có `modules/agent_commands.js` / `runAgentCommands`, nên hợp đồng lệnh v1 và `--smoke` không chạy được trên `main`.
- Chỉ bộ môn ĐHKK – thông gió (tệp hậu tố M); 11 thiết bị không ghi tầng chỉ đếm vào "không tầng"; 40 đoạn GAS gán MÁI TUM ở +106,4…+136,1 m vẽ đúng số đo.
- Đơn giá dùng mặc định của `web/data/da1.js` (kể cả chi phí theo gói: mục G, số người × giá gói, tính theo gói nên KHÔNG chia về tầng; bảng tiền từng tầng nói rõ điều đó); lab không có ô nhập giá (đổi giá ở trang `web/index.html`).
- Đổi lõi hay dữ liệu của `web/` thì phải build lại để trang bọc dùng bản mới: `npx vite build -c vite.page.config.mjs` rồi `node tools/chep_trang.mjs` (build chép `web/core/bao-gia-core.js` và `web/data/da1.js` vào `page/`; test lab so hai bản chép với bản gốc).
- Viewer cần máy chủ (serve.mjs); không có bản một tệp mở bằng file://. `viewer/` không được chép đi nơi khác, không commit.
