# Độ phủ template DI_ — 16 hạng mục + 5 hạng mục DI_, màu hệ, legend, IFC, BEP

Khung 16 hạng mục và 7 bước thử lấy từ skill `template-setup` của [chuongmep/bim-skills](https://github.com/chuongmep/bim-skills) (MIT, commit `eddbf9c1`), áp vào chuẩn DI_. Bản công khai chỉ gồm **phương pháp đo, bảng hạng mục và ngưỡng**; không kèm số đo trên template thật, bản kê điểm yếu của nó, nội dung các trang hướng dẫn `Guide_NN` của template, lẫn bảng chuẩn dạng Excel của đơn vị — chạy script trên template của bạn để có số.

## 1. Chạy

| Lệnh (dán vào `send_code_to_revit`) | Đo gì |
|---|---|
| `scripts/audit_template_coverage.cs` | hạng mục 01–08 |
| `scripts/audit_template_coverage_b.cs` | hạng mục 09–16 + D1–D5 |
| `scripts/audit_registry_colors.cs` | System Type ⇄ bảng đăng ký hệ ⇄ vật liệu ⇄ line style legend |

Mỗi script có hằng `TARGET` ở đầu tệp = tên document cần audit (`""` = tài liệu đang active). MCP chạy trên tab **đang active**; mở hai file thì phải điền `TARGET`. `audit_registry_colors.cs` còn hằng `REG` = đường dẫn bảng đăng ký hệ (TSV); để trống thì script dừng và nhắc.

**Giới hạn ~8 KB của plugin MCP cổng 8080:** script lớn hơn hết giờ 2 phút; tách đôi thì mỗi nửa chạy dưới 1 giây. Giữ mọi script < 8 KB. Plugin này không tự `using` namespace MEP — viết đủ `Autodesk.Revit.DB.Plumbing.PipingSystemType`, `Autodesk.Revit.DB.Mechanical.MechanicalSystemType`.

## 2. 21 hạng mục

| # | Hạng mục | Chuẩn DI_ ở đâu | Script đo gì (ngưỡng "CÓ" trong bảng `MIN`) |
|---|---|---|---|
| 01 | Đơn vị | **chưa có** — so tay với BEP Guide_00 | định dạng và độ chính xác của dài · diện tích · thể tích · góc · dốc · lưu lượng gió · đường kính ống (`XEM`) |
| 02 | Browser | Guide_05 D · `audit_browser_tree.cs` | tên Browser Organization của views và sheets |
| 03 | View template + filter | bảng Excel chuẩn của đơn vị (không kèm) | số VT · số VT `DI_` · số VT có filter (≥ 20) |
| 04 | Object styles | **chưa có** | số category model · annotation (`XEM`) |
| 05 | Line style / pattern | module 08 §5a | số line style (≥ 10) · số line pattern |
| 06 | Fill pattern | bảng Excel chuẩn (không kèm) | drafting · model · số `DI_` (≥ 10) |
| 07 | Chú thích | bảng Excel chuẩn (không kèm) · `audit_di_naming.cs` | kiểu chữ (`DI_Text_`) · dim tuyến tính (`DI_Dim`) · type tag (≥ 5 · ≥ 5) |
| 08 | Khung tên | Guide_02/05 | số type khung tên + 4 tên đầu (≥ 1) |
| 09 | Sheet / revision | công cụ quản lý sheet (không kèm) | số sheet · revision · dãy đánh số (phải có ≥ 1 dãy) |
| 10 | Schedule | bảng Excel chuẩn (không kèm) | số schedule · số `DI_` (≥ 1) |
| 11 | Tham số | Guide_05 | shared parameter · project binding · số `DI_` · số `OLD_` · tên tệp shared parameter (≥ 1) |
| 12 | Phase | **chưa có** | số phase + 5 tên đầu · số phase filter (≥ 1) |
| 13 | Workset | Guide_01 bảng 6B | workshared: số user workset (≥ 6); non-workshared: `XEM` |
| 14 | Bộ xuất DWG/IFC | **chưa có** bảng layer DI_ | số DWG setup (≥ 1); IFC setup API không đọc — mở tay |
| 15 | Vật liệu | `DI_MAT_{hệ}` | tổng vật liệu · số `DI_MAT_` (≥ 60) |
| 16 | View mở đầu | nên là `DI_GUIDE_00` | tên view mở đầu (phải đặt) |
| D1 | System Type | bảng Excel chuẩn (không kèm) · `audit_registry_colors.cs` | tổng (ống · gió) (≥ 60) |
| D2 | Filter DI_VT_ | bảng Excel chuẩn (không kèm) | tổng filter · số `DI_VT_` (≥ 60) |
| D3 | Legend | module 08 §12 | tổng legend · số `DI_Legend_` (≥ 5) |
| D4 | Trang hướng dẫn | Guide_00…07 | số `DI_GUIDE_` (≥ 8) · số `DI_CATALOG_` |
| D5 | Family | bảng Excel chuẩn (không kèm) | tổng family · số `DI_` · số `OLD_` (`XEM`) |

Script chấm "CÓ" theo số lượng tối thiểu (bảng `MIN` đầu script); "XEM" = API không đo hết, phải mở tay. Lỗi **tên** đọc từ số đo, chưa thành luật đỏ/xanh.

## 3. Màu hệ ⇄ bảng đăng ký ⇄ legend (`audit_registry_colors.cs`)

Thước: một bảng đăng ký hệ dạng TSV, dòng đầu là tiêu đề, các cột theo thứ tự `system_type · category · code · color (#RRGGBB) · material · in_template (1/0)`; dòng có `category = CableTray` bị bỏ qua (script chỉ so ống và gió). Điền đường dẫn vào hằng `REG`. Chín điều kiểm:

| # | Điều kiểm | Mức |
|---|---|---|
| 1 | Hệ có trong model, không có trong bảng | lỗi |
| 2 | Bảng ghi `in_template = 1`, model không có | lỗi |
| 3 | Mã viết tắt lệch | lỗi |
| 4 | Màu nét (`LineColor`) lệch | lỗi |
| 5 | Vật liệu không đúng tên `DI_MAT_{hệ}` | lỗi |
| 6 | Màu vật liệu ≠ màu nét | lỗi |
| 7 | Mã viết tắt trùng trong model (filter bắt theo mã) | lỗi |
| 8 | Thiếu line style legend (subcategory `OST_Lines`) tên = mã | lỗi |
| 9 | Màu line style legend ≠ màu hệ | lỗi |

Bảng `LS_ALIAS` trong script coi tên mã cũ của line style (`CHS/CHR/CDS/CDR` cho `CHWS/CHWR/CWS/CWR`) là khớp khi màu đã đúng. Trên template thật, cổng này bắt lỗi thật ngay lượt đầu (hệ đã bỏ nhưng bảng còn, màu đã đổi nhưng bảng chưa cập nhật, line style thiếu) nên không cần cài lỗi để chứng minh. Bài học: **bảng đăng ký và template phải cùng phiên bản** trước khi dùng bảng làm nguồn cho legend hay OCR.

## 4. Bảy bước thử template trên dự án mẫu

1. Tạo dự án mới từ template: mở được, view mở đầu đúng, không cảnh báo.
2. Dựng thử: tường, sàn, cửa, phòng và **một hệ cho mỗi bộ môn M/E/P/F**.
3. Đặt view từ từng view template: kiểm màu filter, hatch lớp bọc, legend (`audit_legend_filter.cs`, `audit_guide_duct_hatch.cs`).
4. Tag, dim, schedule: cỡ chữ đúng theo tỉ lệ thường dùng (bảng cỡ chữ Guide_06 mục C).
5. In PDF, xuất DWG và IFC bằng setup lưu trong template. Kiểm layer và thuộc tính; kiểm IFC bằng mục 5.
6. Bật cộng tác: Workset mặc định theo Guide_01 6B.
7. Ghi dung lượng tệp + thời gian mở so với bản trước.

## 5. IFC — tên tệp, tên phần tử, độ đủ tham số, IDS (`../ifc/`)

| Tệp | Việc | Trạng thái |
|---|---|---|
| `ifc/di-naming-config.json` + `vendor/iso19650_name.py` | Kiểm tên tệp (.rvt/.ifc/.nwc/.pdf) theo Guide_02 | **Đã kiểm**: `test_ten_tep_ifc.py` — 17 ca trùng luật C# `audit_di_naming.cs`, 2 lượt, phá thử 7/7 trường bắt |
| `ifc/di-naming-rules.json` + `vendor/check_names.py` | Tên tệp + tầng `LEVEL_xx` + type ống/gió DI_ trong IFC | Nháp — chưa có IFC mẫu, chưa cài `ifcopenshell` |
| `ifc/di-requirements-draft.json` + `vendor/check_completeness.py` | Độ đủ thuộc tính theo LOIN | Nháp — tên Pset phải đọc từ IFC thật |
| `vendor/ids_from_spec.py` · `vendor/ids_validate.py` | Sinh IDS 1.0 từ JSON, kiểm IFC theo IDS (BCF/HTML) | Chưa có spec DI |

Cài: `py -3.11 -m pip install "ifcopenshell>=0.8.4,<0.9" "ifctester>=0.8.4,<0.9"` (vào một venv riêng). Mã vendor chép nguyên văn, giấy phép ở `ifc/vendor/LICENSE-bim-skills-MIT.txt`; đã đọc: chỉ đọc IFC và ghi báo cáo, không gọi mạng.

## 6. BEP / ISO 19650 ⇄ Guide DI_ (đối chiếu theo đề mục, chưa soát từng câu)

| BEP sau bổ nhiệm (bim-skills `bep-builder`) | Guide DI_ |
|---|---|
| §1 Thông tin dự án · §2 Vai trò | Guide_00 / form chốt BEP `00A` (có hàng mã dự án) |
| §3.4 Mức độ thông tin cần (LOIN) | **chưa có** — nền cho `di-requirements-draft.json` |
| §4 Chuẩn thông tin · đặt tên | Guide_02 (tên tệp 7 trường) · Guide_07 (CO · SL · SS · RO · FI) |
| §5.2 QA trước khi chia sẻ | các script audit của skill này + mục 5 |
| §7 CDE · mã trạng thái S0–S7/A/B, bản P01/C01 | Guide_02 luồng CDE · Guide_07 mục G (S0–AB) |
| Phụ lục A/B ma trận EIR, trách nhiệm | **chưa có** |

ISO 19650-2 tên tệp UK NA dùng ORIGINATOR 3–6 ký tự, NUMBER 4–6 số; DI chốt ORIGINATOR **2 chữ**, NUMBER **3 số**, LEVEL theo bảng riêng — cấu hình DI ở `ifc/di-naming-config.json`, không dùng mặc định UK.
