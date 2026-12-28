# Mẫu CAD của nhà thầu áp cho bản shop

Rà ngày 24/12/2026. Nguồn là thư mục mẫu của nhà thầu (`00. TEMPLATE NTC/02. CAD`). Skill không chép thư mục đó; skill mang theo một **bộ mẫu rút gọn** (`profiles/cad/ntc-mau.dxf`, 200 KB) tạo từ tệp mẫu bằng `scripts/tao_mau_cad.py`, và bảng nét in `profiles/cad/NTC_Black_A3-A2-A1.ctb`. Tệp mẫu gốc `.dwg` không đi kèm vì trong đó có khung tên của một dự án cũ. Lệnh `kiem-may` báo bộ mẫu có đủ không; máy mất tệp mẫu thì lõi vẫn dựng được bản shop, tự tạo lớp và kiểu chữ theo profile.

Mã: mô-đun `core/lpspec/cad_shopdrawing_sheet.py`. Quy định: khối `cad` trong `profiles/tokens.json`. Cổng: `cong/gauntlet_cad_shop.py`.

## 1. Thư mục mẫu có gì

| Nguồn | Đọc được gì | Dùng thế nào |
|---|---|---|
| `NTC-TEMPLATE_CAD.dwg` | 305 lớp (123 lớp `NTC-…`), kiểu chữ `NTC_…`, kiểu kích thước `NTC_DIM_…`, 361 khối, 5 layout `A0_NGANG` đến `A4_NGANG` | **Chuẩn.** Rút lớp, kiểu chữ, kiểu kích thước, kiểu nét, khối chuẩn vào bộ mẫu rút gọn |
| `20210408_NTC_TIEU CHUAN SHOP DRAWING.docx` (REV.02, 4/2021) | Khổ giấy, lề, khung tên, tỉ lệ, nét, chữ, kích thước, lưới trục | Số đưa vào khối `cad` của profile |
| `Net in/NTC_Black_A3-A2-A1.ctb` | Màu các lớp hệ thống in đen 0,20 mm; màu 8 và 254 in xám 0,09 mm; màu 251 in xám 0,20 mm | Ghi tên bảng nét in vào layout |
| `Net in/…_Rve.01.ctb` | Mọi màu in xám 0,05 mm, trừ 1, 5, 7 in đen 0,09 mm | Không dùng |
| `Layout/NTC_STANDARD_LAYOUT.dwt` | Bản cũ tiền tố `CTC`, đơn vị inch, 60 lớp | Không dùng |
| `Layer/NTC_STANDARD_LAYER_CAD.las` | Tiền tố `CTC-`, lệch màu so với tệp mẫu | Không dùng |
| `Thư viên CAD/` | Thư viện điều hoà, cấp thoát nước, kiến trúc | Chưa dùng. Không có thư viện ký hiệu điện (đo lại 25/12: tệp mẫu 361 khối cũng không có khối điện). Ký hiệu điện của bản shop lấy từ thư viện riêng `profiles/cad/ky-hieu-dien.dxf`, tạo bằng `scripts/tao_thu_vien_ky_hieu.py` |
| `Font/VNTIMEH.SHX`, `Addin/*.lsp` | Phông SHX cũ, ba lệnh AutoLISP (cắt kích thước, đổi điểm chèn khối, làm tròn kích thước) | Chưa dùng |

Tệp `.dwt` và `.dwg` đọc bằng AutoCAD không cửa sổ (`accoreconsole`, lệnh `DXFOUT`) trên bản sao ở thư mục tạm, rồi đọc tệp DXF bằng ezdxf.

## 2. Số đo từ tệp mẫu

**Lớp.** Mọi lớp `NTC-…` nét 0,15 mm, kiểu nét liền. Màu các lớp dùng tới:

| Lớp | Màu ACI | Lớp | Màu ACI |
|---|---|---|---|
| `NTC-E-LIGHTING` | 41 | `NTC-E-CONDUIT` | 51 |
| `NTC-E-SOCKET` | 211 | `NTC-ANNO-TEXT` | 254 |
| `NTC-E-PANEL` | 100 | `NTC-ANNO-DIM` | 111 |
| `NTC-E-PUBLIC ADDRESS` | 150 | `NTC-ANNO-TITLES` | 244 |
| `NTC-E-CCTV`, `NTC-E-ACCESS CONTROL` | 160 | `NTC-ANNO-LINE` | 7 |
| `NTC-E-DATA AND TELEPHONE` | 220 | `NTC-ANNO-GRID`, `NTC-ANNO-GRID HEAD` | 234 |
| `NTC-E-FIRE ALARM` | 240 | `NTC-EXREF` | 8 |

Văn bản tiêu chuẩn ghi báo cháy màu 1, tệp mẫu là 240. Skill theo tệp mẫu.

**Kiểu chữ.** Phông Arial Narrow, hệ số bề rộng 0,85: `NTC_1.5mm_A4`, `NTC_2.0mm_A3-A2-A1`, `NTC_2.5mm_A0`, và `NTC_2.0mm_Tiêu đề` đến `NTC_5.0mm_Tiêu đề`.

**Kiểu kích thước.** `NTC_DIM_DOT_A4`, `…_A3-A2-A1`, `…_A0` (đầu chấm tròn) và `NTC_DIM_DIAGONAL_…` (gạch chéo). Không số thập phân, làm tròn tới 5, chữ 1,5 / 2,0 / 2,5 mm.

**Khối chuẩn.** Tiêu đề bản vẽ chính `M_NTC_MAIN TITLE…`, đầu trục `M_NTC_GRID HEAD_…`, nhãn `NTC_TAG_…`, cao độ `M_NTC_LEVEL…`, mặt cắt `M_NTC_Section_…`.

**Layout.** Năm layout khổ ngang, thiết bị in `DWG To PDF.pc3`, in 1:1, lề 0. Trong layout chỉ có khung nhìn, không có khung tên.

**Khung tên.** Tệp mẫu chỉ có một khung tên A3 của một dự án cũ (khối mang tên chủ đầu tư và tư vấn của dự án đó). Skill không dùng khối này. Khung tên dựng sẵn giữ khổ giấy, lề và bề rộng cột khung tên của tiêu chuẩn, còn các hàng thì **xếp như khung tên của bộ shop mẫu** (`title_block_rows`, xem `cach-shop-dien.md` mục 4 và 5); hoặc lấy khối riêng của dự án (mục 4).

## 3. Quy định đang áp (khối `cad` của profile)

| Mục | Giá trị |
|---|---|
| Khổ giấy, chỉ khung ngang | A0 1189×841, A1 841×594, A2 594×420, A3 420×297, A4 297×210 mm |
| Lề đóng tập · lề · bề rộng khung tên | A0 25 · 20 · 140; A1 20 · 20 · 120; A2 20 · 10 · 85; A3 20 · 10 · 60; A4 20 · 10 · 45 mm |
| Chữ nhỏ · vừa · lớn | A4 1,5 · 2,5 · 3,0; A3 đến A1 2,0 · 3,0 · 4,0; A0 2,5 · 4,0 · 5,0 mm; in hoa |
| Dãy tỉ lệ | 1:1, 2, 5, 10, 20, 25, 30, 50, 100, 150, 200, 250, 300, 500, 1000, 2000, 5000; nhỏ hơn 1:250 ghi cảnh báo |
| Trang in | `DWG To PDF.pc3`, khổ `ISO full bleed`, bảng nét in `NTC_Black_A3-A2-A1.ctb`, in 1:1 |
| Tên layout | `{paper}_NGANG` |
| Tệp DWG | định dạng 2010 (tiêu chuẩn ghi dùng cho AutoCAD 2010 đến 2021) |

**Luật chốt khổ và tỉ lệ** (`fit`): giữ khổ và tỉ lệ của bản thiết kế. Phần vẽ không lọt khung nhìn thì tăng khổ tới A0. Vẫn không lọt thì hạ tỉ lệ theo dãy. Người ép khổ hoặc tỉ lệ thì dùng đúng giá trị đó, không lọt chỉ ghi cảnh báo.

**Layout dựng ra gồm:** khung bản vẽ và khung tên (một khối có thuộc tính, sửa được bằng cách bấm đúp trong AutoCAD), một khung nhìn khoá ở đúng tỉ lệ nằm trên lớp `Defpoints` (không in), khối tiêu đề bản vẽ chính của mẫu ở góc trái dưới, ghi chú ở góc phải dưới.

## 4. Tuỳ chỉnh

Ba tầng, tầng sau đè tầng trước:

| Tầng | Tệp | Dùng cho |
|---|---|---|
| Nhà thầu | `profiles/tokens.json`, khối `cad` | khổ, lề, cỡ chữ, dãy tỉ lệ, bảng nét in, các hàng của khung tên |
| Dự án | `<job>/du-an.json`, khối `cad` | khung tên riêng, tên dự án, chủ đầu tư, tư vấn |
| Hồ sơ và từng tờ | `<job>/cad-shop.json` | khổ, tỉ lệ, số hiệu, tên, lần hiệu chỉnh, ngày, ghi chú của từng tờ |

`cad-shop.json`:

```json
{"default": {"title_block": {"project": "…", "client": "…", "contractor": "…", "prepared": "…"}},
 "sheets": {"E-10105-ZNA": {"paper": "A0", "scale": 150},
            "E-10105-ZNA@new": {"no": "SD-E-10105", "rev": "02", "date": "24/12/2026", "title": "…", "notes": ["…"], "std": {"layout_name": "{no}"}}}}
```

- `default` áp cho mọi tờ; `sheets["<khoá>"]` áp cho cả hai bộ; `sheets["<khoá>@new"]` chỉ bộ mới.
- `std` đè bất cứ mục nào của quy định cho riêng tờ đó.
- Trong `title_block`, khoá viết hoa là tên thẻ và điền thẳng vào ô cùng tên, kể cả ô tự thêm.
- Đổi các hàng của khung tên: sửa `title_block_rows` (mỗi hàng có phần chiều cao, các ô, nhãn, thẻ, cỡ chữ, số dòng; `align: center` canh giữa giá trị, `logo_share` chừa chỗ logo, dấu `|` trong nhãn là chỗ xuống dòng, hàng `hidden: true` giữ thẻ không hiện trên khung). Khoá thường của `title_block`: `client`, `project`, `building` (công trình), `package` (hạng mục), `contractor`, `consultant`, `prepared`, `reviewed`, `approved`, `type`, `rev`.
- Tệp lưu ra có khung nhìn của tab Model ôm toàn bộ bản vẽ (`fit_model_view`, gọi trong `save`): mở tệp trong AutoCAD là thấy hình.
- Dùng khung tên riêng của dự án: khai `custom_title_block` theo khổ, gồm tệp DXF, tên khối, vùng vẽ trên giấy và bảng đổi tên thẻ.

Sau khi sửa `cad-shop.json`, chạy bước `dien-cad` (chỉ dựng lại bản shop, không bốc điện lại): một tờ 9 giây, cả hồ sơ 102 tờ 86 giây.

## 5. Cửa vào

| Việc | Hàm lõi | Service | REST | MCP |
|---|---|---|---|---|
| Xem quy định và tình trạng máy | `standard`, `bundle_status`, `converter`, `style_sheet_installed` | `cad_standard` | `GET /v1/cad/chuan` | `qltk_cad_standard` |
| Chép bảng nét in vào AutoCAD (không ghi đè) | `install_style_sheet` | `cad_install_style_sheet` | `POST /v1/cad/bang-net-in` | `qltk_cad_standard(install_style_sheet=true)` |
| Đọc, ghi thiết lập của hồ sơ | `settings`, `save_settings`, `sheet_options` | `cad_settings`, `save_cad_settings` | `GET`, `PUT /v1/jobs/{job}/cad/thiet-lap` | `qltk_cad_settings` |
| Chốt khổ, tỉ lệ; dựng layout | `fit`, `new_document`, `add_layout`, `title_block` | bước `dien`, `dien-cad` | `POST /v1/jobs/{job}/steps/dien-cad` | `qltk_run_step` |
| Bảng kê, đọc lại một tờ; chữ tràn ô khung tên | `read_back`, `title_block_overflow` | `electrical_cad` | `GET /v1/jobs/{job}/dien/cad` | `qltk_electrical_cad` |
| Đổi DXF sang DWG, in thử | `convert`, `convert_many`, `plot` | `plot_electrical_cad` | `POST /v1/jobs/{job}/dien/cad/in-thu` | `qltk_electrical_cad(plot=true)` |

## 6. Đã đo và chưa đo

Đo ngày 24/12/2026 trên một hồ sơ cơ điện thật (102 tờ điện và điện nhẹ, khổ A1) và trên hồ sơ mẫu đi kèm (khổ A3):

| Phép đo | Kết quả |
|---|---|
| Dựng và đổi DWG | 102/102 tờ có `.dxf` và `.dwg`; khổ A1, tỉ lệ 1:100, không tờ nào phải đổi khổ hay tỉ lệ |
| Cổng `gauntlet_cad_shop.py` | Hồ sơ thật: C1 đến C7 đạt 102/102. Hồ sơ mẫu khổ A3: 2/2. C8 bắt đủ 7 lỗi cấy ở cả hai |
| Bộ đọc thứ hai (maiyulao-cad) | thấy đúng layout và số đối tượng Model ở cả 102 tệp `.dwg` |
| AutoCAD 2026 in thử | ra PDF đúng khổ 420×297, 841×594 và 1189×841; chữ tiếng Việt đúng, phông Arial Narrow |
| Khung tên ở năm khổ A4 đến A0 | ca thử lõi: không dòng chữ nào tràn ô; ô ký tên khổ A3, A4 tự xuống hai dòng |
| Tờ không đọc được thiết bị nào | không xuất bản shop (hồ sơ mẫu: 3 tờ), bảng kê không có dòng |
| Thử tuỳ chỉnh qua service và REST | 11/11: ép khổ A0 tỉ lệ 1:150, đổi khung tên, tờ khác không đổi |

Chưa làm hoặc chưa đo:

- Bảng nét in `NTC_Black_A3-A2-A1.ctb` chưa cài trong AutoCAD của máy thử, nên bản in thử dùng `monochrome.ctb`. Máy người vẽ phải có tệp `.ctb` này trong thư mục Plot Styles.
- Chưa mở tệp trong cửa sổ AutoCAD để người nhìn và sửa thử thuộc tính khung tên.
- Nền kiến trúc (`NTC-EXREF`), lưới trục (`NTC-ANNO-GRID`) và kích thước định vị chưa đưa vào. Tiêu chuẩn yêu cầu ghi kích thước từ lưới trục chính hoặc lưới trục phụ.
- Phông Arial Narrow thiếu một số chữ Việt có dấu; AutoCAD vẽ các chữ đó bằng Arial thường nên dòng chữ dài hơn số đo. Lõi cộng 12 % khi bẻ dòng.
- Máy không có AutoCAD thì chỉ ra `.dxf`. Khổ A0, A2, A4 và khung tên riêng mới thử bằng ca thử lõi, chưa có hồ sơ thật.
