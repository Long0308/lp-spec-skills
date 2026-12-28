# Cách shop chữa cháy và ACMV dạng CAD, và cách lõi dựng lại

Việc DI-13 (24/12/2026): dựng bộ shop DXF và DWG cho hai bộ môn từ số đo của bước khối lượng, theo cùng cơ chế với [bộ shop điện](cach-shop-dien.md). Lõi: `core/lpspec/mep_shop.py` (dựng một tệp), `core/lpspec/mep_shop_view.py` (chạy cả hồ sơ), cổng `cong/gauntlet_mep_shop.py`, quy định ở khoá `mep_shop` của `profiles/tokens.json`. Bộ tờ, khổ, khung tên, lớp, kiểu chữ, kiểu kích thước, nền kiến trúc, lưới trục, chia phần: dùng lại `cad_shopdrawing_sheet` và các hàm của `electrical_shop` (`conduit_runs`, `chain_marks`, `offset_mark`, `place_chain`, `wall_faces`, `split_faces`, `grid_axes`, `tiles`, `detail_scale`). `cad_shopdrawing_sheet.py` không bị sửa; `electrical_shop.place_chain` được thêm hai tham số `tiers` (số bậc thử, mặc định 3) và `strict` (hết chỗ thì trả False thay vì đặt đè, mặc định tắt): mặc định giữ đúng hành vi cũ (so 29.729 lần gọi ngẫu nhiên: giống hệt, cổng `gauntlet_cad_shop.py` vẫn xanh 102/102).

Mọi con số dưới đây là số đo ngày 24/12/2026. Chỗ chưa đo ghi rõ "chưa đo".

## 1. Tệp shop ACMV mẫu đã đọc

Một tệp shop ACMV mẫu của nhà thầu (thư mục Downloads, đổi sang DXF bằng AutoCAD không cửa sổ, chỉ đọc bằng `ezdxf`). Đây là bộ trục đứng nước ngưng căn hộ, không phải mặt bằng tầng, nên chỉ dùng để học cách đặt lớp, cách ghi cỡ, cách ghi kích thước; bộ tờ lấy theo mẫu điện và mẫu CAD của nhà thầu.

| Điều đo được | Số đo trên tệp mẫu |
|---|---|
| Layout | 9: danh mục, sáu tờ trục đứng khổ A3 (khung nhìn chính 1:50, thêm khung nhìn chi tiết 1:184, 1:194), bìa, một tờ A4; bảng nét in đơn sắc |
| Model | 28.952 đối tượng, 624 lớp tính cả lớp của tham chiếu ngoài (191 dòng trong bảng lớp của chính tệp); lớp có nhiều đối tượng nhất là của kiến trúc và Revit |
| Lớp ống theo dịch vụ | `NTC-M-CHILLER-SUPPLY` (màu 132), `NTC-M-CHILLER-RETURN` (200), `NTC-M-COND-DRAIN` (5), mỗi dịch vụ thêm một lớp tim `…-CENTER` (màu 8, kiểu nét Center); bề dày nét 0,15 mm ở mọi lớp `NTC-*` |
| Hình dạng ống | đường thẳng và cung (co, cút), mỗi dịch vụ có lớp tim riêng; 96,7 % chiều dài đường thẳng lớp chiller return, 96,6 % chiller supply, 94,7 % nước ngưng nằm ngang hoặc dọc |
| Ghi cỡ ống nước | nhãn chữ riêng cạnh ống: `CHWR - DN20`, `CHWS - DN25`, `DP - DN25`; cỡ ống nối bằng hai cỡ `DN20/DN25` |
| Ghi cỡ ống gió | nhãn `RAD 450x200`, `FAD 100x100`, `TED 150x150`, `KED 300x150`, `SAD 400x300` (mã loại miệng gió + rộng x cao), kèm `BOD = FFL+2750` (cao độ đáy ống) |
| Thiết bị | thẻ `FCU-HH4.3-L1` kèm công suất `1.602 kW` (lớp `NTC-TAG-ACMV`); tên model trên mặt bằng `FCU-DAIKIN-FWW07DA` |
| Kích thước | 113 kích thước thẳng: 77 ngang, 36 dọc, 0 xiên; làm tròn 5, không số lẻ; 6 kiểu kích thước khác nhau trong cùng tệp, chỉ 26 cái dùng `NTC_DIM_DIAGONAL_A3-A2-A1` (gạch chéo), 34 cái `HBA_25` |
| Chữ | kiểu `NTC_2.0mm_A3-A2-A1`, phông Arial, hệ số bề rộng 0,85 |

Không có tệp shop chữa cháy mẫu: cách ghi cỡ ống chữa cháy, mã đầu phun, kích thước giữa các đầu phun lấy theo luật chung của bộ shop điện và theo bản vẽ thiết kế; **chưa đo trên mẫu chữa cháy**. Tên lớp chữa cháy lấy từ bộ mẫu rút gọn `ntc-mau.dxf`: `NTC-F-SPRINKLER`, `NTC-F-DRAIN`, `NTC-F-HOSEREEL`.

Quyết định rút ra từ mẫu: (1) ống đi theo lớp dịch vụ, không theo cỡ; cỡ ghi bằng nhãn chữ cạnh ống. (2) ống gió ghi `rộng x cao`. (3) kích thước chỉ ngang hoặc dọc, làm tròn 5. (4) kiểu kích thước giữ `NTC_DIM_DOT` của bộ mẫu rút gọn như bộ shop điện; muốn gạch chéo như 26 kích thước của mẫu thì đặt `std.dim_style` trong `cad-shop.json` (tầng ba tuỳ chỉnh có sẵn).

## 2. Bộ tờ

| Tờ | Chữa cháy (`fp`) | ACMV (`acmv`) |
|---|---|---|
| BIA | bìa | bìa |
| 01 | danh mục bản vẽ | danh mục bản vẽ |
| 02 | ký hiệu: hình đầu phun (tô đặc, rỗng), tủ họng chữa cháy, mẫu nét từng lớp ống, số lượng | ký hiệu: FCU, quạt, van, miệng gió…, mẫu nét từng lớp ống, số lượng |
| 03 | thống kê: ống theo hệ và cỡ (số đoạn, mét), đầu phun, thiết bị | thống kê: ống gió theo mã và cỡ (mét, diện tích m2), ống nước theo hệ và cỡ, thiết bị |
| 04 | bố trí đầu phun và thiết bị: nền, lưới trục và kích thước trục, ký hiệu, mã thiết bị; ống, nhãn, kích thước bị ẩn | bố trí thiết bị: như bên trái |
| 05… | ống + cỡ ống chữa cháy; tờ lớn chia phần ở tỉ lệ lớn gấp đôi, kèm mặt bằng vị trí | mỗi hệ có tuyến một tờ ống + cỡ ống: ống gió, nước lạnh, nước ngưng, gas lạnh, chưa xếp hệ; tờ lớn chia phần |

Tờ không có số đo của bộ môn thì không xuất tệp (`mep_shop.build` trả None, tệp cũ bị dọn), `mep_shop_view` ghi lý do vào `skipped`. Hệ không có tuyến thì không có tờ ống riêng (thiết bị của hệ đó vẫn ở tờ 04).

## 3. Luật vẽ

**Tuyến.** Mỗi tuyến đo được của bước khối lượng (`line`, `size`, `flow`, `code`, `m`) thành một đối tượng. Hệ theo `flow` và loại tuyến (`mep_shop.disciplines.<bộ môn>.systems`); luồng lạ vào hệ `OTHER`, không bỏ lặng. Lớp ống theo mã trên nhãn (`CHWS`→`NTC-M-CHILLER-SUPPLY`, `CHWR`→`…RETURN`, `RAD`→`NTC-M-RETURN AIR`, `SAD`→`…SUPPLY AIR`, `TED`→`…EXHAUST-AIR`…), rồi theo tên lớp gốc (`DRAIN`→`NTC-F-DRAIN`), rồi lớp mặc định của hệ.

**Nét theo cỡ.** Ống một nét `LWPOLYLINE` có `const_width` = bề dày trên giấy x tỉ lệ đọc (bảng `pipe_weight_mm`: tới DN25 0,30 mm; tới DN50 0,45; tới DN100 0,60; trên đó 0,80). Cỡ lấy số lớn nhất trong nhãn (`DN50` = 50, `Ø15.9/28.6` = 28,6). Chưa gắn cỡ thì nét mỏng nhất.

**Ống gió hai mép.** Cỡ `rộng x cao`: số đầu là bề rộng nhìn từ trên, vẽ hai mép cách tim ±rộng/2, bề dày nét mép `edge_weight_mm` (0,2 mm). Cỡ đo trên hình (`rộng 100`, bản vẽ không ghi cỡ khớp) vẽ hai mép theo số đo và ghi nhãn `W100 (ĐO)`. Cỡ chưa gắn thì vẽ một nét và không có nhãn. Quy ước "số đầu là bề rộng" là của lõi (`twoedge.dims`), **chưa đối chiếu với chiều đặt thật của từng ống trên mô hình**.

**Nét tim ống gió.** Ống gió hai mép có thêm một nét tim mảnh trên lớp `<lớp ống>-CENTER` (màu 8, kiểu nét Center, bề dày 0,1 mm, bước nét 0,25 mm giấy: mẫu đặt PSLTSCALE = 1 nên không nhân tỉ lệ), như bộ shop mẫu. Hai đầu trùng hai đầu tuyến và có đỉnh ở mọi chân gióng của kích thước nằm trên tim: bộ đọc CAD thứ hai chỉ coi điểm neo là nằm trên hình khi nó trùng một đỉnh của nét vẽ. Chữ tránh nét tim như tránh mép: nhãn trong lòng ống rộng nằm sát một bên nét tim. Lớp tim ẩn ở tờ thiết bị và tờ ống của hệ khác. Ống một nét (nước, chưa gắn cỡ) không cần nét tim vì nét ống đã nằm ở tim. Tắt bằng `mep_shop.centre.on = false`.

**Nhãn cỡ.** Một nhãn cho mỗi đoạn thẳng liên tục cùng hệ, cùng cỡ, cùng mã (đoạn ngang, dọc thẳng hàng chạm nhau gộp thành một; đoạn xiên đứng riêng), dài từ `label_min_mm` (1,5 m). Chữ `MÃ - DN25` (ống nước), `MÃ rộng x cao` (ống gió), `DN25` (chữa cháy, mã `FP` không ghi). Chữ nằm sát đường, song song, không lộn ngược; thử sáu chỗ (giữa trên, giữa dưới, 35 % và 65 % ở hai phía) cho tới khi không đè nhãn hay mã thiết bị đã đặt. Hết chỗ thì bỏ nhãn đó và ghi `labels.<hệ>.skipped` (số ghi + số bỏ = số đoạn đủ điều kiện).

**Ký hiệu.** Đầu phun tô đặc là chấm đặc, đầu phun rỗng là vòng tròn; FCU, dàn nóng, AHU, tủ họng chữa cháy là ô vuông có hai đường chéo; quạt là vòng tròn có dấu x; van, van gió là hình thoi; miệng gió là ô vuông (bảng `shapes`). Mỗi thiết bị có mã được ghi mã cạnh ký hiệu ở lớp `NTC-TAG-<hệ>`. Số lượng và vị trí lấy từ bước đếm, không đếm lại.

**Kích thước.** Chỉ ngang hoặc dọc, theo cùng luật với bộ shop điện (`chain_marks`, `offset_mark`, `place_chain`):
1. Chuỗi liên tục dọc mỗi tuyến dài từ `chain_min_run_mm` (1,5 m): các nút của tuyến, trục cắt qua, hai đầu khép vào trục hoặc mặt tường gần nhất. Nút của tuyến chữa cháy gồm cả các đầu phun nằm trên nó (cách tuyến không quá 150 mm), nên chuỗi là khoảng cách giữa các đầu phun dọc nhánh; nút của tuyến ACMV gồm van, miệng gió, quạt, FCU ở cách tuyến không quá 600 mm (vị trí lấy theo nhãn trên bản vẽ).
2. Kích thước định vị vuông góc của tuyến tới trục hoặc mặt tường song song gần nhất.
3. Kích thước định vị thiết bị cơ (FCU, quạt, AHU, tủ họng chữa cháy…) ra trục hoặc mặt tường gần nhất theo hai phương, trong tầm `locate_reach_mm` (6 m).
4. Không đè nhau: kích thước đã nằm trong chuỗi sát bên thì không ghi lại, còn lại đẩy sang phía kia hoặc bậc xa hơn, tới `dim_tiers` (6) bậc. Hết chỗ ở mọi bậc thì bỏ chuỗi đó và ghi `runs.<hệ>.unplaced` (cả hồ sơ thật: 0). Lượt đầu dùng ba bậc như bộ shop điện thì 11 trên 18 tờ ACMV có cặp kích thước đè nhau (hàm cũ hết chỗ vẫn đặt đè).
Ngoài ra chuỗi kích thước giữa các trục và kích thước tổng như bộ shop điện.

**Lớp và đóng băng.** Một Model: mỗi hệ có lớp ống (lớp của mẫu), lớp ký hiệu `NTC-F|M-DEVICE-<hệ>`, lớp mã `NTC-TAG-<hệ>`, lớp nhãn `NTC-ANNO-TEXT-<hệ>`, lớp kích thước `NTC-ANNO-DIM-<hệ>`. Tờ 04 ẩn ống, nhãn, kích thước; tờ ống của một hệ ẩn mọi lớp của hệ khác. Nền kiến trúc là khối `NEN-KIEN-TRUC` trên lớp `NTC-EXREF` màu 8; nền của tờ MEP là mọi lớp không phải ống, ống gió đã đo và không khớp `background.skip`.

**Vùng vẽ là cụm chính.** Tuyến và ký hiệu được chia vào ô vuông 8 m; các ô kề nhau thành cụm; cụm nhẹ hơn 10 % cụm nặng nhất bị coi là rời (mẫu nét, ký hiệu trong bảng chú thích của bản thiết kế, một chi tiết đặt xa). Chúng vẫn được vẽ trong Model và vẫn được đếm, nhưng không kéo rộng vùng vẽ và không có tờ nào thể hiện chúng; số lượng nằm ở `counts.outside_runs` và `counts.outside_extent`. Lượt đầu tính vùng vẽ theo mọi tuyến thì tờ chia phần số 1 của chữa cháy trống trơn, chỉ có mẫu nét ở góc.

## 4. Đầu vào, đầu ra, quy định

Đầu vào: `tuyen/<bộ>/<khoá>.json` của bước khối lượng (tuyến, đếm), `pairs.json`, `job.json`, PDF thiết kế gốc (nền, trục, mặt tường). Đầu ra: `<job>/shop/<bộ môn>/<khoá>.dxf|dwg` (bộ cũ: `<khoá>-old.dxf`) và `<job>/shop/<bộ môn>.json`.

Quy định ở khoá `mep_shop` của profile; ngưỡng chung (`run_tol_mm`, `run_gap_mm`, `grid_reach_mm`, `dim_min_mm`, `wall_*`, `dim_gap_mm`, `detail_*`, `max_parts`, `background.on`, `background.walls`, `grid_*`) thừa hưởng từ `electrical.shop` trừ khi khoá cùng tên được khai ở `mep_shop`. Mặc định nằm trong `mep_shop.DEFAULTS`; hồ sơ khác đè từng khoá trong `du-an.json`, mỗi tờ đè trong `cad-shop.json` (mục `shop`).

## 5. Số đo trên hồ sơ thật (bộ mới, 24/12/2026)

| | Chữa cháy | ACMV |
|---|---|---|
| Tờ thiết kế dựng được | 15 | 18 |
| Layout | 122 | 252 |
| Kích thước | 3.241 | 2.623 |
| Tuyến | 2.868 (5.322,6 m) | 21.966 (6.317,8 m) |
| Nhãn cỡ ghi / bỏ vì hết chỗ | 1.208 / 0 | 658 / 13 |
| Đầu phun | 1.658 tô đặc + 438 rỗng = 2.096 (bằng `quantity.json`) | 0 |
| Hai mép ống gió | 0 | 2.932 |
| Kích thước định vị thiết bị | 73 | 133 |
| Tuyến rời cụm chính (vẫn vẽ, vẫn đếm) | 814 tuyến, 67,8 m | 165 tuyến, 30,5 m |
| Thời gian một tờ (DXF) | trung bình 12,1 s, chậm nhất 16,4 s | trung bình 10,7 s, chậm nhất 15,5 s |
| Cả hồ sơ, 3 tiến trình, kèm đổi DWG | 108 s (máy đang bận) | 85 s |

## 6. Điều cần biết về dữ liệu đầu vào

- **813 tuyến chữa cháy (67,8 m, 1,3 % số mét) là mẫu nét trong bảng chú thích của bản thiết kế**: lớp `STV_PCCC_PIPE`, chưa gắn cỡ, nằm sát góc trên trái tờ. Bước khối lượng đang cộng chúng vào số mét ống chữa cháy. Bản shop vẽ chúng nhưng để ngoài vùng vẽ. Chưa sửa bước khối lượng (ngoài phạm vi việc này).
- Số đầu phun của bước đếm cũng gồm các ký hiệu đầu phun trong bảng chú thích (mỗi tờ hai cái, tô đặc và rỗng): hai ký hiệu này nằm ngoài vùng vẽ (`counts.outside_extent` = 2 ở cả 15 tờ chữa cháy).
- Phần lớn ống nước lạnh, gas, nước ngưng đo được có rất nhiều đoạn xiên ngắn (10.591 đoạn xiên trên 21.966 tuyến ACMV, 760 trên 2.868 tuyến chữa cháy): co, tê, cút. Chúng được vẽ nhưng không có kích thước ngang dọc.
- Tuyến "chưa gắn cỡ" (813 chữa cháy, 2.382 ACMV) không có nhãn; bảng thống kê ghi đúng `CHƯA GẮN CỠ`.
- "Chuỗi hở" (`n_chain`) của bộ đọc CAD thứ hai xuất hiện cả trước khi sửa gì, ở mọi bộ môn (bản dựng cũ của hồ sơ thật: ACMV 167 trên 2.708 kích thước, chữa cháy 15 trên 3.279): công cụ đọc hai chuỗi song song độc lập thành tổng và phần. Cổng M11 vì vậy chỉ báo số này, không đỏ, trừ khi đặt `mep_shop.second_reader.chain_max`. Mới xem hình một ca chữa cháy; chưa xem từng ca.

## 7. Chưa làm

- Cao độ lắp (`BOD = FFL+…`, `COP = FFL+…` trong mẫu): bản vẽ thiết kế không cho số, bước khối lượng không đo; hỏi người, không điền.
- Ống đứng, mặt cắt, sơ đồ nguyên lý, chi tiết lắp đặt (ty treo, giá đỡ): không có tờ.
- Đường tim ống nước: không vẽ riêng vì ống nước là một nét nằm đúng tim (ống gió đã có nét tim, mục 3).
- Co, tê, côn, van ống nước, bảo ôn: bước khối lượng chưa có, nên không có trên tờ.
- Kích thước tới cạnh ống gió: kích thước ghi tới đường tim.
- Mã nhận diện ống gió (`SAD`, `RAD`, `TED`…) đọc từ tên lớp; hồ sơ đặt tên khác thì thêm `by_code`, `by_layer` trong profile.
- Mặt tường nhận theo tên lớp (`background.walls`), như bộ shop điện.
- Chữ nhãn màu 254 (theo mẫu) in xám nhạt: đọc được ở tờ chia phần 1:50, khó đọc ở tờ tổng 1:100.
- Chưa thử trên hồ sơ MEP thứ hai.

## 8. Cổng và ca thử

`python cong/gauntlet_mep_shop.py [--job <thư mục job>] [--disc fp acmv] [--workers 3] [--pdf 3] [--only <khoá> ...] [--min-dwg 3]`. Mốc đếm lại độc lập với lõi: tuyến, mét, bề dày nét, hai mép ống gió, ký hiệu theo hình, nhãn cỡ, chuỗi kích thước, cụm chính, bảng thống kê tính lại từ `tuyen/<bộ>/<khoá>.json`; nền và trục đọc lại từ PDF thiết kế; `.dwg` đọc bằng bộ đọc thứ hai.

| Mục | Bắt gì |
|---|---|
| M1 | bộ tờ, khổ giấy, thiết bị in, bảng nét in, in 1:1, mỗi hệ có tuyến một tờ ống |
| M2 | khung nhìn khoá, đúng cỡ và tỉ lệ, lớp ẩn đúng từng loại tờ, mặt bằng vị trí ở tờ chia phần |
| M3 | phần vẽ lọt khung nhìn, các tờ chia phần phủ kín, số tuyến và ký hiệu rời cụm chính |
| M4 | số hiệu, tỉ lệ, khổ, tên bản vẽ, chữ không tràn ô khung tên |
| M5 | từng tuyến (lớp, hai đầu, bề dày nét), hai mép ống gió, nét tim ống gió (số lượng, hai đầu, kiểu nét, đỉnh ở chân gióng), ký hiệu theo hình, đầu phun cả hồ sơ bằng `quantity.json`, số kích thước và tổng chiều dài từng hệ, không kích thước xiên, không cặp kích thước nào đè nhau, mọi điểm đo bám nút, trục, mặt tường hay thiết bị, kích thước trục khép đúng, nền và trục khớp PDF |
| M6 | hệ số bề rộng chữ, kiểu chữ, cỡ chữ trong Model, mã thiết bị, nhãn cỡ (đúng chữ, nằm trên đúng đoạn cùng cỡ, ghi + bỏ = đoạn đủ điều kiện) |
| M7 | DWG: bộ đọc thứ hai thấy đủ layout và số đối tượng Model; ít nhất 3 tệp mỗi bộ môn |
| M8 | bảng thống kê ở layout 03 cộng lại bằng số đo |
| M9 | hai mươi bốn kiểu lỗi cấy phải làm đỏ đúng mục của nó (tờ chưa cấy phải xanh, có tờ xanh thì lấy tờ xanh); tờ không có chỗ cấy một kiểu lỗi (chữa cháy không có ống gió) thì kiểu đó không tính |
| M10 | chữ kích thước và nhãn cỡ không cắt nét ống, nét tim, khung chữ khác; chỗ không tránh được phải được đếm đúng trong bảng kê (`text_clash`), đo lại bằng khung chữ thật của phông; phần còn vướng không quá `mep_shop.text_clash_max` (10 %, tối thiểu 1 chữ mỗi hệ) |
| M11 | bộ đọc CAD thứ hai (lõi Rust, đọc thẳng `.dwg`) soát từng tệp: không kích thước nào ghi khác số đo, điểm neo không nằm trên hình không quá ngưỡng `mep_shop.second_reader` (mức nhẹ, lệch vài mm trong Model, không tính); chuỗi hở chỉ báo số; máy chưa cài công cụ thì ghi "bỏ qua", không xanh giả |

"Đè nhau" của kích thước đo bằng đường ghi: hai kích thước cùng phương, đường ghi cách nhau dưới `dim_gap_mm` x tỉ lệ mà đoạn đo chồng nhau quá 1 mm. **Chữ** của kích thước ngắn vẫn có thể chạm chữ kích thước sát bên hay nhãn cỡ ở chỗ ống dày đặc (xem tờ chia phần có nhiều ống gió, khung dưới phải): phần chữ do M10 đo.

Số đo của nét tim và M11 (24/12/2026, phiên gốc tự chạy lại): shop ACMV của hồ sơ mẫu từ 21 điểm neo lơ lửng còn 0, vẫn 59 kích thước và 138,2 m; cổng trên hồ sơ mẫu XANH 12 s (ACMV 24/24 lỗi cấy, chữa cháy 21/24, 3 kiểu không có chỗ cấy); cổng trên sáu tờ ACMV thật XANH 81 s (886 kích thước, 0 ghi sai số đo, 5 điểm neo mức nhẹ trên ống nước lạnh và gas, 60 chuỗi hở chỉ báo số, 24/24 lỗi cấy). Số của worker, phiên gốc chưa đo lại: sáu tờ thật trước khi sửa có 108 điểm neo cảnh báo; chữ ống gió còn vướng tăng từ 14 lên 19 trên 618 vì nét tim là vật cản mới.

Ca thử (dữ liệu dựng sẵn, không dùng tệp khách hàng): sáu ca `test_mep_shop_*` ghép vào `tests/test_core.py`; thử đột biến 8/8 bị bắt (bỏ nhãn cỡ, đầu phun không bám tuyến, lớp luôn mặc định, nét cùng bề dày, bỏ chuỗi kích thước, bỏ định vị thiết bị, không đọc bề rộng ống gió, giữ mọi cụm).

