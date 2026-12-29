# Kiến trúc lõi, giải thuật và hợp đồng tích hợp

Số trong file này đo ngày 22/12/2026 trên job `prj-30_7-vs-30_11`. Chỗ chưa đo ghi **chưa đo**.

## 1. Các tầng, một chiều phụ thuộc

Bản vẽ sơ đồ: [kien-truc-so-do.html](kien-truc-so-do.html) (các tầng, luồng bản shop CAD, ba tầng tuỳ chỉnh).

```
 HỒ SƠ       numbering · profiles/du-an · config.tokens                      dự án nào, đọc số bản vẽ kiểu gì (ghi du-an.json)
 ĐỌC         extract · titleblock · vni · ocr · sheetname · inventory        PDF -> chữ có toạ độ (kho theo SHA)
 SO          match · diff · pipeline · external · ext_revision               cặp tờ -> sửa / thêm / bỏ / dời + vùng nét
             caddiff                                                         cặp .dwg / .dxf -> đối tượng thêm / bỏ / sửa, chữ, xref
 PHÂN TÍCH   analyze · equipment · systems · quantity                        thiết bị theo mã · nhãn theo hệ · khối lượng sơ bộ
 KIẾN TRÚC   arch                                                            phòng, cửa, cấu tạo, chống thấm -> điểm đánh số, PDF cũ | mới, số bộ cửa
 SẢN PHẨM    products · splitpdf · cards · markcloud · layoutboard · report  PDF hai bên · thẻ · mây · bảng layout · HTML
             cad_shopdrawing_sheet                                           bản shop CAD theo mẫu nhà thầu: khổ, tỉ lệ, layout, khung tên, DXF và DWG
             electrical_shop                                                 bộ shop điện nhiều tờ theo cách nhà thầu: tuyến ống, chuỗi kích thước bám trục, nhãn dây, bảng mạch
             parallel                                                        chạy song song an toàn: số tiến trình theo bộ nhớ, lỗi tiến trình con còn nguyên tên việc
             mep_shop, mep_shop_view                                         bộ shop chữa cháy và điều hoà thông gió: ống theo cỡ, ống gió hai mép, đầu phun, nhãn cỡ, chuỗi kích thước, bảng thống kê
             fittings                                                        phụ kiện suy từ mạng tuyến: co, tê, côn, chữ thập; ống mềm, bảo ôn, ống đứng, nhân tầng
             xref/                                                           dựng xref căn hộ, hành lang, mặt bằng tổng thể bằng AutoCAD ngầm; kiểm, giao, rà bản phát hành mới
             viewpack                                                        gói xem nhẹ: chỉ chép tệp mà các trang HTML cần, kể cả tệp nạp bằng tên ghép lúc chạy
             runjob                                                          chạy một lệnh dài ở tiến trình riêng, tự ghi trạng thái và mã thoát ra đĩa
 DỮ LIỆU     dataset                                                         16 bảng phẳng + SQLite + lược đồ + digest
 DỊCH VỤ     service                                                         một lớp hàm, tham số đơn giản, lỗi có mã
 CỬA VÀO     cli · api (/v1) · mcp_server                                    dòng lệnh · REST · MCP — cùng gọi service
```

Tầng dưới không biết tầng trên. Mọi hệ thống ngoài (skill khác, web, agent) chỉ chạm tầng DỊCH VỤ trở lên.
File trung gian đều nằm trong thư mục job: `pairs.json` → `equipment.json` → `systems.json` → `quantity.json` → `kien-truc.json` → `dataset/`.

## 2. Giải thuật theo module (tất định, không gọi AI)

| Module | Việc | Cốt lõi | Hằng số |
|---|---|---|---|
| `diff` | so chữ hai tờ | cùng chỗ → gộp ngắt dòng → dời gần → khối dời xa → sửa tại chỗ | 4 pt · 90 pt · khối ≥ 3 mục, cùng vectơ ± 3 pt, liền nhau ≤ 60 pt · 14 pt |
| `cards` | gom ĐIỂM thay đổi | gom tham lam theo thứ tự đọc; vùng nét bám vào điểm chữ gần nó | khe 34 pt · tối đa 430 × 290 pt · 10 vùng nét/tờ |
| `markcloud` | mây trên PDF | mỗi điểm một chú thích Polygon viền mây trên tờ MỚI và tờ CŨ + một nhãn FreeText `số · LOẠI: chữ cũ → chữ mới` (bấm vào sửa được trong Acrobat / Bluebeam / Foxit; nội dung Unicode nên giữ dấu tiếng Việt); chú thích SHX của file gốc không chép sang; bảng kê điểm ở trang sau | lề 7 pt · nét 1,4 pt · `clouds=2` · nhãn cách mây 9 pt |
| `equipment` | thiết bị theo mã | mã = `TIỀN TỐ-khu-tầng-số`; thông số trong 70 pt; đoạn ống = nhãn cỡ mà thiết bị đó gần nhất trong 150 pt; nguồn cấp = mã tủ có số lộ trong 45 pt; lệch cơ - điện | `ATTR_R` 70 · `SEG_R` 150 · `FEED_R` 45 |
| `systems` | nhãn theo hệ | mỗi nhãn → (luồng hệ, loại, mã hệ, cỡ); song ngữ lấy max(Việt, Anh); tủ trên sơ đồ nguyên lý = mã bỏ số lộ | `profiles/tokens.json › system_flows` |
| `quantity`, `engines` | khối lượng sơ bộ | OpenTakeoff đo mạng tuyến theo layer × tỉ lệ suy từ kích thước; hệ theo nhãn rồi bảng BOQ; cỡ theo tên layer rồi nhãn gần nhất | xem mục 5 |
| `arch` | kiểm soát kiến trúc | nhận vật (phòng, cửa, cấu tạo…) → đo độ dời từng hình bằng mọi chữ trùng của hai bản (kể cả phần hình dời riêng) → ghép theo mã, soát lại bằng đếm cả tờ, bỏ cửa chỉ lật gương và nét vẽ cùng hướng → gom và đánh số điểm; đầy đủ ở [kiem-soat-kien-truc.md](kiem-soat-kien-truc.md) | 5 trục · 13–70 pt theo loại · tối đa 32 điểm/tờ; tờ kiến trúc không đi qua thiết bị, khối lượng ống, tuyến, hai bên, thẻ, mây |
| `layoutboard`, `scripts/thong_ke_can.py` | loại căn | đọc theo cấu trúc thẻ phòng; nối phòng bản đầu ↔ mã căn theo vị trí | 34 pt · 60 pt |

Chi tiết từng lỗi đã gặp khi dựng các giải thuật này: [bai-hoc.md](bai-hoc.md).

## 3. Luồng từng hệ

Khai trong `profiles/tokens.json › system_flows`. 

| Luồng hệ | Đọc từ tờ nào | Nhãn được bóc | Thiết bị |
|---|---|---|---|
| HVAC · ống gió | mặt bằng + sơ đồ HVAC | `600x400`, `600x400 SAD`, `EI 30` | quạt (EAF, OAF, SSF, SPF, TEF, KEF…) |
| HVAC · ống nước | HVAC | `DN50` (nhãn không ghi hệ) | — |
| HVAC · nước lạnh | sơ đồ chiller | `CHWS DN100` nếu có | CH, CT, CHWP, SCHWP, PCHWP, CDWP, PHE |
| HVAC · FCU · AHU / PAU · VRV | mặt bằng + sơ đồ | `Ø9.5/15.9` (gas lạnh) | FCU, ACU, AHU, PAU, CDU |
| Cấp nước | cấp thoát nước | `DN20-CW`, `-HW`, `-HWR`, `-PW`, `-RW`… | bơm, bồn (BP, TP, HP, HWT, WT) |
| Thoát nước | cấp thoát nước | `DN100-WP`, `-SP`, `-VP`, `-SVP`, `-KWP`, `-KVP`, `-WPD` | — |
| Thoát nước mưa | cấp thoát nước | `DN100-RP`, `-RWO`, `-RWO-D`, `-RWO-F` | — |
| Chữa cháy | chữa cháy | `DN100` | — |
| Điện · thang máng cáp, busduct | điện | `MÁNG CÁP W700XH100`, `BUSDUCT AL 2500A` | — |
| Điện · tủ điện | sơ đồ nguyên lý + mặt bằng | — | DB, MCC, EMCC, MSB, FDR, TX, GEN… (đặt trên tờ + được nhắc tới trong câu dẫn) |
| ELV | ELV | `CABLE TRUNKING W100XH100` | DDC, CP, CAM… |

Số nhãn cũ → mới của từng luồng ở ca PRJ: `references/ca-prj-22-12-2026.md` mục 9 (sinh từ `systems.json`).

**Nghĩa của mã hệ ống đọc từ bản vẽ**, không chép tay: bảng ký hiệu của tờ legend (`analyze.legend_dictionary`, chọn phía mô tả bằng phiếu "mã là chữ viết tắt của mô tả") + dòng ghi chú `MÃ: MÔ TẢ` trên các tờ; tách theo bộ môn; mô tả được xếp vào luồng bằng `system_flows.flow_keywords`. Thứ tự giải một mã trên nhãn: đúng mã → mã gốc trước dấu `-` / `.` → họ mã (`RWO-x`) → `pipe_system` trong hồ sơ dự án → "chưa giải nghĩa" (liệt kê, không đoán). Kết quả ở `systems.json › pipe_dictionary`, `pipe_codes_resolved`, `unclassified_pipe_codes`.

Đây là đếm NHÃN. Mét ống là việc của `quantity` (mục 5).

Thiết bị lớn = tiền tố trong `system_flows.major_prefixes` (chiller, tháp, bơm, AHU/PAU, CDU, máy biến áp, máy phát, MSB, bồn, quạt hút khói/tạo áp): 322 mã ở ca PRJ, xem `systems.json › major`.

## 4. Bộ dữ liệu chuẩn (`<job>/dataset/`)

`lpspec.sqlite` gồm đủ 16 bảng có khoá chính, khoá ngoại: hệ khác mở bằng bất kỳ trình đọc SQLite nào. Ngoài ra mỗi bảng một file JSONL và một file Parquet có kiểu cột; `schema.json` ghi khoá chính, khoá ngoại, ý nghĩa cột; `manifest.json` ghi số dòng và SHA-256; `digest.json` (6 KB) là bản tóm tắt cho agent.

| Bảng | Dòng (ca PRJ) | Khoá | Dùng cho |
|---|---|---|---|
| `sheets` | 736 | `sheet_id` | sổ bản vẽ hai bộ |
| `pairs` | 541 | `key` | cặp tờ + số thay đổi + đường dẫn sản phẩm |
| `cad_files` | 48 | `key` | cặp tệp CAD cũ, mới và tình trạng |
| `cad_changes` | theo hồ sơ | `change_id` | đối tượng CAD thêm, bỏ, sửa; chữ khác nhau |
| `changes` | 18.578 | `change_id` (băm, bền giữa các lần chạy) | từng chữ sửa / thêm / bỏ / dời; cột `label_cls`, `equipment_tag` |
| `points` | 4.063 | `key#no` | từng điểm = một mây = một thẻ |
| `equipment` | 9.717 | `side:key:tag:n` | từng lần một mã xuất hiện; `ref` = chỉ được nhắc tới, `units` = số thiết bị của mã gộp |
| `equipment_register` | 3.198 | `tag` | sổ thiết bị: giữ / thêm / bỏ, ở tờ nào, luồng hệ, thiết bị lớn |
| `equipment_changes` | 115 | `key, tag` | mã đổi thông số / đoạn ống / nguồn cấp |
| `system_labels` | 9.803 | `side, key, flow, cls, system, size` | nhãn theo hệ từng tờ |
| `rooms` | 119 | `sheet, room_no` | phòng bản đầu ↔ mã căn cũ / mới |
| `room_types` | 37 | `code` | loại căn |
| `arch_points` | 0 (hồ sơ MEP) | `point_id` = `0151-01` | điểm thay đổi kiến trúc, theo năm nội dung |
| `arch_doors` | 0 | `door_id` | từng bộ cửa: ký hiệu, chống cháy, cách âm, trục |
| `arch_rooms` | 0 | `room_id` | phòng từ thẻ và từ bảng diện tích |
| `arch_checks` | 0 | `check_id` | điều cần hỏi thiết kế |

Dựng lại: 4,4–12 s. Lọc bảng lần đầu 0,11 s (nạp file), các lần sau khoảng 10 ms (nhớ đệm theo thời điểm sửa file).

**Cho học máy / MILP.** Bảng đã ở dạng một dòng một quan sát, cột có kiểu, có khoá ngoại — đọc thẳng bằng pandas / pyarrow / polars. `schema.json › uses` nêu bài toán nào dùng bảng nào. **Chưa có mô hình nào được dựng**; venv chưa cài `scikit-learn`, `pulp`, `ortools`. Bảng `changes` chưa có cột nhãn do người duyệt gắn — muốn học "thay đổi nào đáng xem" thì phải có bước duyệt tay sinh nhãn trước.

## 5. Khối lượng sơ bộ và động cơ đo

Phần ĐO dùng động cơ có sẵn, gọi qua `engines.py` (tiến trình con); `quantity.py` chỉ nối và làm sạch.

| Động cơ | Vai trò | Thời gian đo 23/12/2026 |
|---|---|---|
| OpenTakeoff `linear_networks.read_page → networks` (Python, AGPL) | đo mạng tuyến trên PDF | 4–36 s/tờ khi chạy song song 6–8 tờ, tờ nặng tới 90 s; nhớ đệm theo SHA |
| `maiyulao-cad query --layout` (Rust, AGPL) | mốc DWG: thực thể nhìn qua khung nhìn của đúng tờ | 0,3–11 s/tờ |
| AcadSharp `CadVectorExtractor.exe` (LPOpenBIM, .NET 9) | bộ đọc DWG thứ hai, đối chứng maiyulao-cad | khoảng 4 s/file |

Chuỗi xử lý, mỗi bước có lỗi thật đứng sau:

1. **Tỉ lệ** (`true_scale`): số kích thước ÷ độ dài đường kích thước trên lớp `DIM`, bỏ phiếu về tỉ lệ chuẩn. Cần 3 phiếu và 70 %; hoặc 2 phiếu nhất trí từ kích thước ≥ 5 m. Không đủ thì dùng khung tên và gắn cờ `khung_ten`.
2. **Đo**: mọi mạng tuyến từ 12 pt trở lên trên layer trúng `profiles/tokens.json › quantity.candidate`, không dùng cờ `not_trade` của OpenTakeoff. Chỉ dựng nét của các layer đó: OpenTakeoff xử lý từng bút vẽ độc lập nên kết quả y hệt chạy trọn tờ (cổng G7), 6 tờ thử từ 229 s còn 84 s.
3. **Làm sạch** (`run_pieces`): bỏ cung tròn (`curve_edges`) → nối khe nét đứt lặp đều (`linetype_gaps`) → bỏ nét chồng (`drop_overlap`).
4. **Hệ của layer** (`decide_layer`): nhãn ống gần nhất bỏ phiếu, cần 60 % số mét hoặc trùng đuôi tên layer; không đủ thì tra bảng hệ BOQ `%APPDATA%\LPOpenBIM\MepfSettings.json` trong gói thầu của bộ môn (`tender_by_group`).
5. **Cỡ**: tên layer nếu có (`size_from_layer`, ví dụ `SPK-25`), không thì **nhãn chọn ống trước** (`labels_of_pipes`): nhãn thuộc về ống nằm sát nó nhất trong 22 pt, ống thẳng có nhãn riêng thì mỗi khúc 40 pt lấy nhãn của mình gần nó nhất; ống không có nhãn riêng mới lấy nhãn cùng loại, cùng hệ gần nhất trong 140 pt; xa hơn ghi `chưa gắn cỡ`. Mã hệ chưa khai trong hồ sơ dự án vẫn dùng được cho layer đã bầu ra mã đó.
6. **Xuất**: `quantity.json` (theo tờ, layer, hệ, cỡ; cũ và mới; `scale_mismatch`) và `boq_so_bo.json` (dòng `BoqRowDto`; `typeOfItem` là PIPE, DUCT hoặc CABLE TRAY).
7. **Ống gió, thang máng** (`twoedge.centerlines`): đọc nét GỐC của lớp vì opentakeoff gộp hai mép cách nhau dưới khoảng 5 pt. Gom nét theo hướng, bỏ hoa văn (từ 6 nét bằng nhau cách đều liên tiếp; hàng vạch li ti), ghép mép bằng quy hoạch động từng lát, nối quãng bị nhánh cắt, bỏ hộp gen đứng, đầu bịt, thanh ngang. Cỡ: nhãn trong 140 pt có cạnh bằng bề rộng đo được; thang máng còn nhận nhãn ở xa nếu cả tờ chỉ một cỡ mang bề rộng đó; không khớp thì ghi `rộng N`. Nét không ghép được nằm ở `sheets[..].le_m` và hiện trên trang của tờ.

Cổng `cong/gauntlet_khoi_luong.py` (mốc: `cong/moc_dwg_tss.json`), kết quả 23/12/2026 trên 29 tờ có từ 20 m ống trở lên:

| Phép đo | Kết quả | Ngưỡng |
|---|---|---|
| Tỉ lệ đúng khung nhìn DWG | 31/31 tờ (khung tên sai 22/31) | 100 % |
| Tổng mét ống | +0,6 % | 2 % |
| Trung vị độ lệch từng tờ | 0,88 % | 2 % |
| Tờ tệ nhất (`P-10139-ZNA`) | 4,7 % | 6 % |
| Số tờ lệch trong 2 % | 24/29 | chỉ báo cáo |
| Mét ống gắn đúng cỡ (15 tờ chữa cháy có cỡ trong tên layer) | 97,1 % | 95 % |
| Mét đo được mà DWG không có mốc (6 tờ `R-10119` … `R-10125`) | 1.925 m | không chấm được, chỉ in ra (G5) |

Ngưỡng ban đầu là 2 % cho TỪNG tờ; 5/29 tờ không đạt nên đã đổi thành bộ ba ngưỡng trên. Ngưỡng mạng ngắn 12 pt chọn bằng cùng phép đo này: 24 pt mất nhánh tê (tổng −1,0 %, tệ nhất 5,8 %), 6 pt lẫn ký hiệu (tệ nhất 10,1 %). Luật được chỉnh trên chính các tờ này, không còn tờ có DWG nào để kiểm mù.

**Giới hạn, phải nói kèm mỗi khi đưa số:**
- Chỉ ống nằm ngang trên mặt bằng; không ống đứng, không trừ phụ kiện. Tờ điển hình tính cho MỘT tầng (cột `levels`).
- HVAC của PRJ nằm trong xref, maiyulao-cad không bung qua khung nhìn ⇒ **không có mốc, chưa kiểm**. Điện có mốc riêng, xem mục 5b. Ống gió, thang máng là mét tim nhưng **chưa có mốc độc lập**: mới có ca dựng sẵn trong `tests/test_core.py` và soi ảnh. Không gồm co, tê, côn, ống mềm.
- Layer gộp nhiều hệ (ví dụ một layer thoát nước chứa cả KWP, SP, WP) chỉ mang một mã của bảng BOQ.
- `boq_so_bo.json` không có `elementIds` nên KHÔNG đưa vào `/v1/boq/takeoff/reconcile` được (bắt buộc ID Revit). Khối lượng chính thức vẫn là skill `boq` bóc từ mô hình.

### Tô và tích chọn trên bản vẽ (`takeoffview`, bước `tuyen`)

`quantity.size_pieces` trả từng đoạn đo kèm cỡ và toạ độ. Bảng số (`sheet_rows`) và lớp tô (`save_runs`) cùng lấy từ đó, nên tổng mét trên bản vẽ bằng `quantity.json`.

1. `straight_runs`: gộp vạch thẳng hàng chạm đầu nhau, cùng layer và cỡ, thành một ống để một lần bấm là một ống. Chỉ gộp, không đo lại.
2. `networks_of`: đầu ống chạm thân ống cùng hệ trong 1,5 pt là cùng mạng (bấm đúp chọn cả mạng).
3. `khoi-luong.html` (`write_index`): trang chung của hồ sơ, liệt kê mọi bản vẽ đo được, tổng theo hệ và cỡ, mở trang của tờ trong khung. Trang của tờ báo tổng đã sửa và phần đã kiểm qua `localStorage` cộng `postMessage`; `stamp` (mã băm từng ống) phải khớp mới áp; phần sửa lưu theo toạ độ ống nên đo lại vẫn bám đúng ống. Tờ chưa dựng hoặc dựng hỏng hiện trạng thái đó trong danh sách, không tính là 0 m.
4. **Kiểm từng tuyến** (`steps_of`): một bước là các ống nối liền cùng hệ, cùng cỡ; đoạn dưới 2 m cùng mạng và cỡ gom chung; mạng dài đi trước, cỡ lớn đi trước. Mỗi ống nằm trong đúng một bước. **Vẽ thêm ống** ghi vào `adds`, nằm sau các ống đã đo nên không đổi `stamp`, layer `vẽ tay`, vào tổng, CSV và dòng BOQ.
5. `tuyen/<khoá>.html`: một tệp độc lập, mở bằng trình duyệt, hai thẻ bộ cũ và bộ mới. Bỏ hoặc gán lại hệ, cỡ được lưu trong trình duyệt của máy đang mở, KHÔNG ghi ngược vào `quantity.json`; muốn dùng tiếp thì xuất CSV hoặc dòng BOQ.
6. `tuyen/<khoá>.pdf`: mỗi ống là một chú thích Line, mỗi hệ và cỡ một lớp bật tắt. Chú thích ghi thẳng đối tượng PDF và lưu với `garbage=2`, vì `add_line_annot` và `garbage=3` đều chậm theo bình phương (tờ 21.801 tuyến nay mất 5 s). Tờ hỏng nằm ở `failed`, các tờ khác vẫn dựng; tờ hết bộ nhớ khi chạy song song được dựng lại một mình ở cuối lượt.

Giao diện của OpenTakeoff (`TakeoffCanvas.jsx`, khoảng 1,5 MB, gắn với máy chủ và dự án của nó) không tách ra dùng riêng được, nên trang này là phần hiển thị của lp-spec; số đo vẫn của OpenTakeoff.

**Đếm** (`counts`, chạy trong bước `khoi-luong`): mỗi mục là danh sách điểm `[x, y, mã, số cái]`, đi theo tuyến trong `tuyen/<bộ>/<khoá>.json`, tổng ở `quantity.json` khoá `counts`, dòng ở `boq_so_bo.json` (tên sheet theo `BoqMenuCatalog.cs`).
- Đầu phun: vòng tròn cùng lớp, cùng đường kính, từ một nửa trở lên có tâm nằm trên ống chữa cháy; tô đặc và rỗng đếm riêng, nghĩa của hai ký hiệu phải đọc bảng ký hiệu. Cổng G8 so với CIRCLE và HATCH của DWG.
- Thiết bị: mã đọc trên mặt bằng. Một mã ở nhiều tờ của cùng bộ tính một; `/P7` là lộ của tủ, không phải tủ khác; mã nhắc trong câu ghi chú không tính. Thiết bị vẽ mà không ghi mã thì không đếm được.
- Sửa trên trang lưu ở khoá `<khoá tuyến>:dem` với dấu riêng (`dem_stamp`), nên đo lại tuyến không làm mất phần đếm và ngược lại.
- Theo nhãn (`quantity.count_labels` trong `profiles/tokens.json`, thêm luật là thêm một dòng): VCD, FD, MFD, OBD, miệng gió có ghi cỡ và tên, FH, ống đứng theo mã. Mỗi nhãn đứng riêng là một cái; vật không ghi nhãn thì không đếm được. Ống đứng chỉ đếm số trục, chưa có mét.
- Chưa có: co, tê, côn, van ống nước không ghi nhãn, ống mềm, thiết bị vệ sinh, bảo ôn.

**Khối lượng từ CAD** (`cadtakeoff`, bước `khoi-luong-cad`): lấy cặp tệp trong `cad.json`, gọi `maiyulao-cad measure --layout Model` cho từng tệp, cộng mét theo tên lớp đã bỏ tiền tố xref và đếm khối có tên. Đơn vị theo `$INSUNITS`; tệp không khai thì giữ đơn vị bản vẽ và gắn cờ. Trang mặc định chỉ hiện lớp tuyến (`quantity.is_candidate` hoặc tên lớp có WIRE, CABLE, CONDUIT, ONG, DAY, MANG). PRJ 23/12/2026: 48 tệp, 73 s, 2 tệp vượt giới hạn bộ nhớ của công cụ được báo lỗi theo tên.

**Đo tay** (`do-tay.js`, dùng chung cho trang ống và trang điện): hạng mục có tên, kiểu đo, màu và nét gạch riêng; đo dài, diện tích, đếm, trừ; hiệu chỉnh tỉ lệ bằng hai điểm có khoảng cách đã biết. Nét đo lưu trong trình duyệt theo hồ sơ, tệp PDF, tờ và bộ; xuất CSV.

Tờ hết bộ nhớ khi chạy nhiều tiến trình được `quantity.run` đo lại một mình ở cuối lượt. Chạy với `--only` thì ghi `quantity-rieng.json` và `boq_so_bo-rieng.json`, không đè số của cả hồ sơ.

## 5b. Bốc điện (`electrical`, `electrical_job`, `electrical_view`, bước `dien`)

Phạm vi theo `profiles/tokens.json` khối `electrical` (PRJ: `^E-10[12]..-ZN`, 37 tờ mới, 30 tờ cũ). Tờ ngoài phạm vi có ghi lý do ở `dien.json.skipped`.

**Tuyến điện nhẹ** (`electrical.lanes`, `electrical_job.lanes_of`): mỗi tuyến ghi đè nhóm tờ, mẫu số tờ, mẫu lớp và đọc bảng ký hiệu của chính nhóm đó (PRJ: nhóm ELV, `^E-103..-ZN`, tờ ký hiệu `E-00006-GEN`). Bảng ký hiệu các tuyến được gộp theo mã dòng cho phần tổng hợp. Loại mới: loa, camera, đầu đọc thẻ, ổ mạng điện thoại, đầu báo, nút báo cháy, chuông còi báo cháy; dòng BOQ về sheet `COMUNICATION DEVIVES` và `FIREALARM`. Đo 24/12/2026: 19 tờ mới, 412 loa và 6 camera, bằng đúng số khối trên lớp `MEP-E-PA-EQP` và `MEP-E-SE-EQP` của DWG (`measure --instances`). Bộ hồ sơ này không có mặt bằng báo cháy nên phần báo cháy chưa thử trên bản vẽ thật.

1. **Bảng ký hiệu** (PRJ: `E-00003-GEN`; dự án khác: tờ có cột tiêu đề theo `electrical.legend_heads`, tiếng Anh hoặc `STT`, `KÝ HIỆU`, `MÔ TẢ`): mỗi dòng thành hình mẫu, nhãn, tên, loại, kiểu lắp, cao độ nếu có ghi. Mã dòng lấy theo nội dung (nhãn, mô tả, kiểu lắp), nên hai bộ và các đợt phát hành sau dùng chung mã.
2. **Thiết bị**: gom nét trên layer thiết bị thành hình, so với hình mẫu (xoay, lật) và chữ trong hình. Khớp đúng một dòng thì nhận; hình giống nhiều dòng hoặc không có trong bảng thì **hỏi người**, không cộng vào BOQ. Mã nhóm hình giữ trong `dien/nhom.json`; đừng xoá tệp này khi đã có `tra-loi.json`.
3. **Dây và mạch**: nối nét đứt, bỏ nét chồng, gắn mã dây vào sợi gần nhất, dựng mạch (nối tiếp, phân nhánh, vòng), tìm tủ cấp theo đường dóng. Tủ không vẽ trên tờ thì ghi ở `homes_elsewhere`.
4. **Tuyến thi công**: vẽ lại vuông góc theo hướng nhà. **Đề xuất nối thêm**: thiết bị cần dây mà chưa có dây, nối tới thiết bị cùng loại nguồn gần nhất; là đề xuất, chưa duyệt.
5. **Lên xuống** = số đầu dây × |cao độ đi dây − cao độ lắp|. Cao độ đi dây: người nhập cho tờ, rồi số duy nhất in trên tờ, rồi số chung người nhập. Cao độ lắp: riêng ký hiệu, rồi loại và kiểu lắp, rồi loại. Ổ âm sàn là 0. Thiếu số nào thì đếm vào `unknown_ends`, không giả định. Thiết bị bỏ tích thì không cộng đoạn lên xuống của nó.
6. **Tổng** nhân số tầng của tờ điển hình; tủ vẽ lặp giữa tờ chiếu sáng và tờ cấp nguồn cùng tầng chỉ đếm một lần (`repeats` = mỗi tủ một danh sách tờ cấp nguồn đã vẽ nó; số trừ là min(số tầng tờ chiếu sáng, tổng số tầng các tờ cấp nguồn đó), nên tờ cấp nguồn 0 tầng hoặc ít tầng hơn thì phần còn lại vẫn đếm). `off_route` bỏ một loại tuyến khỏi tổng; bỏ tuyến về tủ thì bỏ luôn đoạn đứng xuống tủ. Trang từng tờ áp cùng các mục bỏ tích đã lưu và ghi rõ đã bỏ gì.
7. **Câu trả lời** ở `dien/tra-loi.json`: sửa trên `dien/index.html` rồi lưu (`PUT /v1/jobs/{job}/dien/tra-loi` + `POST /v1/jobs/{job}/steps/dien`). Mở trang bằng tệp thì tải `tra-loi.json` về, chép vào `dien/` và chạy lại bước `dien`. Khoá lạ hoặc số sai bị từ chối. Câu trả lời không còn chỗ dùng nằm ở `answers_lost`.

`dien/<khoá>-<bộ>.dxf|dwg` là bản shop theo mẫu CAD của nhà thầu, dựng bằng `cad_shopdrawing_sheet` (mục 5c). Model đơn vị mm thật; thiết bị và tuyến thi công nằm trên lớp chuẩn `NTC-E-…` theo `electrical.cad.kind`; ba lớp phụ `LP-E-DAY-GOC` · `LP-E-DE-XUAT-NOI` · `LP-E-TB-CHUA-CO-TEN` để người vẽ soát rồi xoá.

Cổng `cong/gauntlet_dien.py` (mốc `cong/moc_dien_dwg_tss.json`, 37 tờ bộ mới), 23/12/2026:

| Phép đo | Kết quả | Ngưỡng |
|---|---|---|
| D1 thiết bị có đúng một khối DWG | 1.648/1.670 (98,7 %), thừa 36 | 97 % |
| D2 mét dây DWG có dây PDF | 3.323/3.392 m (98,0 %) | 97 % |
| D3 tổng mét ở 16 tờ mốc đủ dây | 422,3 so với 422,4 m | 2 % |
| D4 đúng loại; cùng khối cùng dòng | 657/657; 1.187/1.189 | 99 %; 97 % |
| D5 mã dây gắn được vào dây | 1.553/1.561 | 97 % |
| D6 lỗi cấy bị bắt | 6/6 | 6/6 |

Đếm mù bằng mắt trên hai tờ bộ mới (người đếm không biết số của lõi): E-10110-ZNA lõi 49 cái, người 47; E-10210-ZNA lõi 26, người 26 nhưng khác một ổ đơn hay đôi. Mở lại ảnh phóng to từng chỗ lệch: 2 đèn máng người đếm sót và ổ hai chấu người đọc thành ổ đơn, tức 75/75 cái của lõi có thật và đúng loại.

**Giới hạn:** bộ cũ không có DWG điện để làm mốc; 334/4.018 m dây PDF không có mốc nên chưa chấm; tuyến thi công, đề xuất và về tủ là máy vẽ, chưa có mốc; BOQ chưa có mục dây và ống luồn điện nên mét dây chỉ ở `dien.json` và Excel; không có 3D.

## 5c. Bản shop dạng CAD (`cad_shopdrawing_sheet`, bước `dien` và `dien-cad`)

Một mô-đun hàm, không phụ thuộc bộ môn; `electrical_view._dxf` là nơi gọi đầu tiên. Quy định ở khối `cad` của profile; chi tiết và số đo ở [mẫu CAD](mau-cad-nha-thau.md).

| Hàm | Việc |
|---|---|
| `standard(over)` · `settings(job)` · `save_settings` · `sheet_options` | quy định đang dùng; thiết lập của hồ sơ `<job>/cad-shop.json` cho cả hồ sơ, từng tờ, từng bộ |
| `paper_of` · `drawing_area` · `view_box` · `fit` | khổ A của tờ; vùng vẽ; khung nhìn; chốt khổ và tỉ lệ |
| `new_document` · `layer` · `text_style` · `text_attribs` · `text_height` · `text_width` · `fit_lines` | tài liệu trên bộ mẫu rút gọn; lớp; chữ đúng kiểu và hệ số bề rộng; bẻ dòng theo phông thật |
| `title_block` · `title_fields` · `add_layout` · `title_block_overflow` | khối khung tên có thuộc tính (dựng theo `title_block_rows` hoặc lấy khối riêng của dự án); layout có trang in, khung nhìn khoá, tiêu đề, ghi chú |
| `converter` · `convert` · `convert_many` · `plot` · `style_sheet_installed` | AutoCAD không cửa sổ: đổi DXF sang DWG, in thử layout ra PDF |
| `read_back` | đọc lại tệp đã ghi để nghiệm thu |
| `bundle_status` · `install_style_sheet` | bộ mẫu đi kèm skill có đủ không (lệnh `kiem-may` gọi); chép bảng nét in vào AutoCAD, không ghi đè |

**Luật chốt** (`fit`): giữ khổ và tỉ lệ thiết kế → không lọt thì tăng khổ tới A0 → vẫn không lọt thì hạ tỉ lệ theo dãy chuẩn. Người ép thì theo người, không lọt chỉ cảnh báo.
**Ba tầng tuỳ chỉnh:** profile nhà thầu → `du-an.json` của job → `cad-shop.json` (`default`, `sheets[khoá]`, `sheets[khoá@bộ]`, mỗi mục có thể mang `std` để đè quy định).
**Đổi DWG** chạy sau khi dựng xong mọi tờ, bốn tiến trình AutoCAD song song; không có AutoCAD thì chỉ có DXF và `dien/cad.json` ghi `dwg: null`.

Cổng `cong/gauntlet_cad_shop.py`, 24/12/2026, 102 tờ: C1 layout và trang in · C2 khung nhìn · C3 phần vẽ lọt khung · C4 khung tên · C5 số đối tượng theo lớp so với dữ liệu bóc · C6 chữ · C7 tệp DWG qua bộ đọc thứ hai đều 102/102 (hồ sơ mẫu khổ A3: 2/2); C8 bắt 7/7 lỗi cấy. C4 đo thêm chữ tràn ô khung tên. Tờ không có gì để vẽ thì không xuất bản shop.

## 5f. Dựng xref căn hộ, hành lang (gói con `xref`, lệnh `xref`)

Không gắn với job so sánh. Là gói con riêng vì có tên tệp trùng lõi (`arch`, `service`) và có vòng đời riêng: hồ sơ dự án → dựng → kiểm → giao → rà bản mới.

```
 ĐẦU VÀO       <CAD dự án>/Xref/*.dwg (kiến trúc)   <CAD>/…/*.dwg (MEP cả tầng, điển hình)   _ho-so/<dự án>.json
                     │ chép bản sao, băm SHA               │                                        │ project, zones
 ĐỌC           catalog ──► nguon/<khoá>.dxf, danh mục đối tượng (dùng lại khi SHA không đổi) ◄──────┘
                     │
 CHỌN          pick (typ | lev | pipe | zone) ──► mỗi hệ: handle lấy nguyên, nét phải cắt, ghi chú
                     │                 names ──► bảng đổi tên khối, lớp, kiểu chữ trùng tên khác hình
 CẮT           arch ──► kientruc/ (xref chỉ còn vùng)      parts ──► manh/ (mảnh từng hệ)      grid ──► lưới trục
                     │
 GHÉP          build ──► ban-dung/<mục>.dwg + Xref/KT <mục>.dwg, so-cai/<mục>.json, tam/in_*.pdf
                     │
 KIỂM          check: đọc lại thành phẩm, so từng đối tượng, nét cắt, lưới, kiến trúc với NGUỒN; đạt thì ghi dấu SHA vào sổ
                     │ chỉ bản có dấu khớp
 GIAO          deliver ──► thư mục CAD dự án (không ghi đè, sao lưu khi thay, mở lại để soát), nhat-ky-giao.jsonl

 NHÁNH         floor: mặt bằng tổng thể · compare: so tầng ra Excel, PDF · update: moc → cap-nhat → đúng những bộ phải dựng lại
```

Hồ sơ JSON (`project`) → vùng cắt (`zones`) → chọn đối tượng từng hệ (`pick`, trên danh mục `catalog` cất theo mã băm tệp nguồn) → đổi tên khối, lớp trùng (`names`) → cắt mảnh hệ (`parts`), cắt kiến trúc (`arch`), lưới trục (`grid`) → ghép khung và tờ in (`build`) → đọc lại, so với nguồn (`check`) → chép vào hồ sơ dự án (`deliver`). `floor` mặt bằng tổng thể, `compare` so tầng, `update` mốc phát hành.

| Luật | Vì sao |
|---|---|
| Tìm AutoCAD và số tiến trình qua `xref/host.py`, tức `cad_shopdrawing_sheet.converter` và `parallel` | một máy chỉ có một cách tìm và một cách tính bộ nhớ |
| Hồ sơ dự án ở `<LPSPEC_OUT>/xref/_ho-so`, `profiles/xref` chỉ có bản mẫu trống; khung A1 do `project.blank_sheet` dựng lúc chạy | gói cài và kho mã không mang dữ liệu dự án |
| Chỉ `deliver` ghi vào thư mục CAD của dự án; qua service phải có `confirm=True` | mọi bước khác chạy trên bản sao |
| Đổi cách cắt thì tăng `xref.__version__` | số này nằm trong khoá kho mảnh cắt, không tăng thì dùng lại mảnh cũ |
| `service.xref_*` giữ một khoá trong tiến trình | kho mảnh và thư mục tạm của một dự án dùng chung |

Cách dùng, hồ sơ, bài học: [skill con lp-xref-mep](../skill-con/lp-xref-mep/SKILL.md).

<a id="xref-dataflow"></a>

### Đường thực thi của xref 1.1.1

**Python điều phối, AutoCAD ghép DWG và in PDF.** Khi mở nhiều bộ môn, mỗi đối tượng vẫn phải truy được về tệp nguồn và handle của nó. Lõi kiểm lại cả bộ sau khi ghép. Xem [bảng lệnh, REST và MCP](../skill-con/lp-xref-mep/references/core-api.md) và [mã của gói xref](../core/lpspec/xref).

```mermaid
flowchart TD
    CLI["Dòng lệnh xref"] --> S["XrefMep"]
    API["REST /v1/xref và MCP qltk_xref_*"] --> S
    P["Hồ sơ JSON, ranh và hệ"] --> J["Project và zones"]
    S --> J
    D["DWG kiến trúc và MEP"] --> C["catalog · bản sao, SHA-256, DXF"]
    J --> C
    C --> A["arch · cắt kiến trúc"]
    C --> G["grid · đọc trục và gốc"]
    C --> K["pick và names · chọn handle và xử lý trùng tên"]
    K --> M["parts · tách mảnh từng hệ"]
    A --> B["build · ghép khung và in thử"]
    G --> B
    M --> B
    B --> O["DWG, xref kiến trúc, PDF và sổ cái"]
    O --> Q{"check · đọc lại và so với nguồn"}
    C --> Q
    Q -->|Lệch| X["Dừng và đối chiếu đối tượng"]
    Q -->|Đạt| V["Xem PDF, rà ghi chú và điểm gốc"]
    V --> T["giao --thu · xem danh sách tệp"]
    T -->|Chủ hồ sơ đồng ý từng bộ| Y["deliver · kiểm dấu và chép"]
```

| Khâu | Chạy bằng gì | Bằng chứng cần kiểm |
|---|---|---|
| Đọc | [catalog](../core/lpspec/xref/catalog.py) chép DWG, [cad](../core/lpspec/xref/cad.py) chạy AutoCAD Core Console xuất DXF. Python đọc hình học bằng ezdxf | Đúng bản phát hành, mã băm và danh sách khối cần tách |
| Chọn và cắt | [pick](../core/lpspec/xref/pick.py), [geom](../core/lpspec/xref/geom.py) dùng hình học Python, NumPy và Shapely. [parts](../core/lpspec/xref/parts.py) dùng AutoCAD `-WBLOCK` | Handle, nét bị cắt, độ dời, lớp, phông và tên khối |
| Ghép | [build](../core/lpspec/xref/build.py) gọi AutoCAD để chèn mảnh, gắn xref, kiểm DWG và in bằng `-PLOT` | Khung từng hệ, đường dẫn xref, PDF trong `tam` và sổ cái |
| Kiểm | [check](../core/lpspec/xref/check.py) đọc lại thành phẩm và đối chiếu với nguồn | Sai số lớn nhất, đối tượng thiếu hoặc thừa, nhãn mũi tên, trục và ghi chú bị loại |

**Rust nằm ở đâu?** [fastpdf](../core/lpspec/fastpdf.py) có thể dùng `lpfast` để đọc nét PDF. [cad_shopdrawing_sheet](../core/lpspec/cad_shopdrawing_sheet.py) có lựa chọn in bằng Rust cho luồng khác. Đường dựng xref này dùng [host](../core/lpspec/xref/host.py) để tìm AutoCAD và điều phối tài nguyên. Không có lời gọi trực tiếp tới hai bộ xử lý Rust trên trong đường dựng và kiểm xref.

### Hiệu năng và giới hạn của bộ nhớ đệm

| Dữ liệu dùng lại | Điều kiện hiện có | Khi thay quy tắc |
|---|---|---|
| Danh mục nguồn | SHA-256 của DWG, danh sách khối cần tách và phiên bản định dạng. Nếu chỉ đổi định dạng, có thể đọc lại DXF hiện có | Đo riêng lúc tạo danh mục và lúc dùng lại |
| [Mảnh MEP](../core/lpspec/xref/parts.py) | Nguồn, handle, nét cắt, độ dời, bảng đổi tên, tỉ lệ nét và phiên bản xref. Tối đa 30 mảnh cùng nguồn trong một lượt AutoCAD | `font_alias` chưa có trường riêng trong khóa. Nếu đổi ánh xạ phông, kiểm lại với thư mục làm việc mới |
| [Kiến trúc](../core/lpspec/xref/arch.py) | Mã băm nguồn, ranh đã làm tròn, lớp bỏ hoặc tắt và số hiệu thuật toán riêng | Khi đổi thuật toán, xét cả số hiệu này |
| [Lưới trục](../core/lpspec/xref/grid.py) | Tên tệp đệm dùng tiền tố mã băm nguồn | Đổi `grid_layers`, `grid_min` hoặc `grid_label` mà giữ DWG có thể dùng lại lưới cũ. Đối chiếu trên thư mục làm việc mới |

Để đo thời gian, dùng cùng một bộ nguồn và một mục thử trong thư mục làm việc riêng. Ghi thời gian `ho-so`, `dung`, `kiem` từng bước. Đo lại trên cùng dữ liệu để tách chi phí tạo danh mục và mảnh lần đầu. Khâu ghép và in vẫn chạy khi dùng lại mảnh. Giữ nguyên thư mục có mốc phát hành, sổ cái và bộ đã giao.

**Ưu tiên khi tối ưu tiếp**

1. Kiểm thử việc đổi phông và quy tắc trục trên cùng tệp nguồn. Đưa đủ các tham số ảnh hưởng kết quả vào khóa trước khi mở rộng bộ nhớ đệm.
2. Đo số phiên AutoCAD đồng thời trên cả cây tiến trình. `cad.many` giới hạn theo nhóm, còn `arch.cut_plans` có thể chia tiếp trong từng tiến trình. Giữ một lượt dựng mỗi dự án.
3. Đo riêng thời gian mở DWG, đọc DXF, lọc hình học, ghép và in. Nếu lọc chiếm phần lớn, thử loại đối tượng theo hộp bao trước khi tạo hình học chi tiết. Giữ biên cho mũi tên và đối chiếu từng handle trên bộ thử cũ trước khi cân nhắc Rust.

### Tự kiểm sau khi gắn skill

Chạy từ thư mục `lp-spec-qltk`. Dùng Python mà `scripts/lpspec.ps1` chọn và AutoCAD bản đầy đủ. Chạy từng lệnh, dừng nếu có lỗi.

```powershell
. .\scripts\_moi_truong.ps1
if ($notReady) { throw $notReady }
$env:PYTHONUTF8 = "1"
$env:PYTHONPATH = "core"
& $py -P tests/test_core.py
if ($LASTEXITCODE -ne 0) { throw "Bộ thử lõi chưa đạt" }
& $py -P cong/gauntlet_xref.py
if ($LASTEXITCODE -ne 0) { throw "Bộ thử xref chưa đạt" }
```

Mốc kiểm lại ngày 29/12/2026 trên một máy có AutoCAD 2026 là **237/237** kiểm thử lõi và **61/61** mục xref trong **175 giây** cho riêng bộ xref, gồm 15 lỗi cấy đều bị phát hiện. Thời gian này phụ thuộc máy và dữ liệu thử. Kiểm một bộ thực tế vẫn cần mở PDF, rà ghi chú, rồi đối chiếu điểm gốc với Grid trong Revit trước khi làm hàng loạt.

## 5e. Đọc mặt bằng cơ điện theo căn (`mep_plan`, lệnh `mat-bang`)

Không gắn với job so sánh: kho riêng theo dự án và căn. Bản vẽ -> `plan_source` (thực thể mm, tách khung, dời về một gốc) -> `plan_symbols` (ký hiệu theo hình) -> `plan_network` (mạng, trục, hướng, mã tuyến, vai, cỡ) -> `plan_clearance` (trùng làn, giao cắt, sát nhau) và `plan_space` (phòng, tường, hướng về trục) -> `plan_graph` (nút + cạnh, JSON Schema) -> `plan_view` (SVG), `plan_store` (kho, cả dự án). Luật, mô hình dữ liệu, bảng lõi cũ được gọi ở đâu: [mat-bang-co-dien.md](mat-bang-co-dien.md).

## 5d. Trục đứng trên sơ đồ nguyên lý (`riser_stack`, bước `truc-dung`)

Đọc sơ đồ trục đứng (nước, thoát nước, gió, chữa cháy, thang máng) thành danh sách TRỤC: mỗi trục là một tuyến đứng có tên nếu bản vẽ ghi, mã hệ và cỡ theo từng khoảng giữa hai mốc tầng. Chạy trên các tờ có `pairs[].kind = so_do_nguyen_ly` (cùng điều kiện với `analyze`), cả bản cũ và bản mới; không có tờ nào thì vẫn ghi `truc-dung.json` rỗng kèm `reason`, không ném lỗi. Chưa nằm trong `service.ORDER`: gọi riêng bằng `lpspec --job <job> truc-dung`, `POST /v1/jobs/{job}/steps/truc-dung` hoặc `qltk_run_step`. `analyze.riser_table` và `riser_transfers` (bảng chéo TẦNG × TRỤC, chuyển trục) giữ nguyên; bộ đọc này đứng cạnh, không thay chúng.

| Bước | Hàm | Việc |
|---|---|---|
| 1 | `glue_words`, `page_labels` | Dán các từ rời cùng dòng, sát nhau (không quá 0,36 chiều cao chữ) thành nhãn; chú thích SHX nạp thêm, nhãn có cả ở lớp chữ lẫn chú thích chỉ tính một |
| 2 | `level_name`, `build_ladders` | Nhãn tầng (`FLOOR 14`, `TẦNG 14 (LẦU 13)`, `L14`, `14F`, `TRỆT`, `HẦM 2`, `MÁI`) về một tên; gom cột theo x, cắt thành thang khi đi xuống mà bậc tầng tăng lại |
| 3 | `merge_strokes`, `merge_close_axes` | Nối nét đứng đứt đoạn (khe không quá 3,6 chiều cao chữ) thành trục; vách hộc sát nhau gộp một trục; trục phải cắt từ 2 mốc của một thang |
| 4 | `read_size`, `attach_names` | Nhãn cỡ (`DN`, `Ø`, `600x300`, `W700xH100`) và mã hệ về trục gần nhất trong 5 chiều cao chữ; nhãn tên trục (`TRỤC: A1`) cùng ngưỡng; nhiều tên sát một trục thì nêu hết, không chọn hộ |
| 5 | `build_spans` | Một dòng mỗi khoảng tầng mà trục phủ từ 50 %; nhiều cỡ trong cùng khoảng thì cỡ gần trục là chính, các cỡ khác ở `other_sizes`; **không có nhãn thì "không đọc được" kèm lý do (hộc dùng chung, hoặc bản vẽ không ghi), không nội suy** |
| 6 | `merge_bands`, `resolve_flow` | Dải cỡ liên tục (bị cắt tại ô trống và ô tranh chấp); luồng hệ qua `systems.resolve_code` và `system_flows` của hồ sơ, cộng `systems.json › pipe_dictionary` nếu job đã chạy `he-thong` |

Lược đồ `truc-dung.json`: `{version, reason, n_sheets, n_stacks, n_spans_unreadable, n_spans_disputed, n_errors, sheets[], stacks[]}`. Mỗi `stacks[]`: `key, side, group, name, name_on_drawing, names_on_drawing, name_disputed, name_bbox, system, flow, flow_how, kind, axis{x, y_top, y_bottom}, levels[], from_level, to_level, contiguous, n_spans, n_readable, n_unreadable, n_disputed, spans[], bands[], page`. Mỗi `spans[]`: `order, zone (between | above_top | below_bottom), from_level, to_level, size, kind, unit, empty_reason, bbox, source_text, other_sizes[], disputed`. Tờ in hỏng hoặc tệp mất ghi ở `sheets[].error`, các tờ khác vẫn chạy.

**Giới hạn:** chưa thử trên bản vẽ riser thật của skill, 11 ca thử `test_riser_*` và `test_truc_dung_*` trong `tests/test_core.py` đều dùng PDF tự dựng; các ngưỡng chuyển thể từ bộ đọc gốc, đo trên một bản vẽ khác. Nhãn không ghi mã hệ (`DN50` trần) thành trục riêng với `system = ""`, không gộp vào trục có mã. Cao độ mốc tầng lấy theo dòng chữ tầng, không theo vạch tầng. Chưa có mét ống đứng. Tốc độ trên tờ nặng: **chưa đo**.

## 6. Lớp dịch vụ — hợp đồng cho hệ thống khác

`lpspec.service`: tham số kiểu đơn giản, trả dict ghi được ra JSON, lỗi là `ServiceError(code, message)` với `code` ∈ `not_found` · `bad_request` · `not_ready` · `skipped` (bước không áp dụng cho hồ sơ này) · `failed`.

| Hàm | Trả gì |
|---|---|
| `list_jobs()` | các job và trạng thái |
| `digest(job)` | tóm tắt 6 KB: cặp theo trạng thái, điểm, thiết bị theo họ, luồng hệ, sản phẩm đã có |
| `tables(job)` | lược đồ + manifest |
| `query(job, table, where, contains, fields, limit, offset, sort)` | lọc một bảng |
| `sheet(job, key)` | một tờ: cặp, điểm, điểm kiến trúc, thiết bị đổi, dòng cỡ đổi, đường dẫn file |
| `equipment_of(job, tag)` | một mã thiết bị: sổ, mọi lần xuất hiện, thay đổi, các điểm gần nó |
| `system_flows(job, flow)` | luồng hệ, tủ trên sơ đồ nguyên lý, thiết bị lớn |
| `steps()`, `run_step(job, step, only, force, workers)` | các bước dựng: `cad` · `thiet-bi` · `he-thong` · `truc-dung` · `can-ho` · `khoi-luong` · `tuyen` · `dien` · `kien-truc` · `hai-ben` · `the` · `may` · `loai-can` · `bang-layout` · `du-lieu` · `excel` · `bao-cao` |
| `riser_stacks(job, key, side, system)` | trục đứng của bước `truc-dung`: lọc theo tờ, bản cũ hoặc mới, mã hệ; rỗng thì `reason` nói vì sao |
| `electrical(job, …)`, `electrical_answers(job)`, `save_electrical_answers(job, a)` | bốc điện: số liệu kèm tờ và dòng ký hiệu, câu trả lời của người |
| `file_path(job, rel)` | đường dẫn file trong job, chặn thoát thư mục |

Ba cửa vào cùng gọi lớp này: `python -m lpspec …` · REST `/v1/…` (phong bì `{ok, data, meta}`) · MCP `python -m lpspec.mcp_server` (công cụ `qltk_*`). Route REST đời đầu `/jobs/…` giữ nguyên cho báo cáo HTML.

Thêm một khả năng mới = viết hàm lõi → đăng ký một dòng trong `service.STEPS` (hoặc thêm một hàm đọc) → ba cửa vào có ngay.

## 7. Hồ sơ dự án và hồ sơ của các Revit agent

`profiles/tokens.json` giữ mọi thứ riêng của dự án: mẫu nhãn ống / ống gió, tiền tố thiết bị, họ thiết bị, mẫu thông số, mã loại phòng, luồng hệ. `profiles/agents/{acmv,fp,wd}.json` chép nguyên byte từ skill `pdf-drawing-extract` (SHA ghi ở `NGUON.json`); lõi thiết bị dùng `label_rules` và `aliases` của chúng để nhận nhãn cỡ và mã hệ. 
`profiles/du-an/<tên>.json` ghi đè `tokens.json` theo từng khoá (trộn sâu). Lúc kiểm kê, bản được chọn chép vào `<job>/du-an.json`; mọi bước sau và mọi tiến trình con đọc lại đúng bản đó nên một job luôn chạy bằng một hồ sơ. Job cũ không có tệp này thì chạy như PRJ. Dự án mới: chép `chung.json`, không sửa `tokens.json`.

### Ghép cặp khi dự án tự suy số bản vẽ (`match`)

Hồ sơ PRJ ghép theo số và tên như cũ. Hồ sơ `chung` đi thêm các bước sau, PDF và CAD dùng chung mã:

| Bước | Hàm | Việc |
|---|---|---|
| 1 | `renumbered` | Dãy số bị dồn hoặc hoán đổi. Điểm một cặp = tỉ lệ chữ chung + 0,5 nếu trùng tên. Tìm cách ghép có tổng điểm lớn nhất cho cả bộ (`_best_pairs`, thuật toán Hungary), so với cách giữ theo số. Hai cách khác nhau ở vài chuỗi tờ rời nhau; chuỗi nào có tổng điểm hơn ít nhất 0,03 mới dời. Chuỗi chỉ dời một tờ thì cặp đó phải hơn mọi cặp khác ít nhất 0,1 và số này không phải số kia thêm đuôi; tệp có đuôi CU, OLD, COPY… cạnh tệp gốc là bản sao, không tham gia. `newest_only` gạt bản REV cũ trước bước này. Tờ khác số chỉ được xét khi chữ giống ít nhất 50 % |
| 2 | `same_number` | Nhiều tờ cùng số: xét bộ môn, tên tệp, thư mục, chữ; `_supersedes` quyết định tệp nào chắc chắn là bản cũ |
| 3 | `in_order` | Trang PDF gộp không có số: căn hai dãy trang theo thứ tự và chữ |
| 4 | tên bản vẽ | Khác số, tên cùng chủ đề (`_same_topic`) và giống ít nhất 93 %, chữ giống ít nhất 30 % |
| 5 | `by_content` | Khác số, tên cùng chủ đề hoặc một bên không có tên, chữ giống ít nhất 50 % và hơn tờ thứ nhì 10 điểm |

`_same_topic`: tờ khác số chỉ được coi là một tờ khi thiếu tên, trùng tên, hoặc tên này chỉ thêm chữ so với tên kia. Có một chữ bị thay ("HÚT KHÓI" | "HÚT KHÍ", "TẦNG 10" | "TẦNG 11") là hai tờ. Hệ quả chấp nhận: tờ vừa đổi số vừa đổi chữ trong tên hiện thành một tờ bỏ và một tờ mới. `_name` bỏ dấu, lần phát hành và số 0 đứng đầu trước khi so tên. `own_words` bỏ số bản vẽ của chính tờ, giữ mã khác nằm trong tên tệp.

Đo 23/12/2026 bằng bộ sinh ca có đáp án của người rà (3.200 bộ, có dồn số, hoán đổi, vẽ lại, sửa tới 40 % chữ): số cặp ghép sai 793, cách xét từng tờ ngay trước đó 1.824; các bộ không đổi số thì 0. Phần sai còn lại nằm ở tầng điển hình gần như giống hệt nhau hoặc sửa quá nửa số chữ. 600 tờ mỗi bên mất 0 đến 14 giây, 1.200 tờ khoảng 47 giây.

### So tệp CAD (`caddiff`)

Mỗi cặp tệp được so theo từng không gian cùng tên (Model, từng layout) bằng `maiyulao-cad`, tối đa 500 đối tượng một không gian. Dưới 10 % đối tượng giữ nguyên thì kết luận "vẽ lại" và chỉ so chữ. Một tờ cũ tách thành nhiều tờ mới (`P-23103` thành `P-23103.1`, `.4`) thì so chữ với cả nhóm. Tệp trong thư mục xref so bằng SHA-256. Đo 23/12/2026: PRJ 1 tệp cũ, 48 tệp mới, 187 xref, 62 giây.
