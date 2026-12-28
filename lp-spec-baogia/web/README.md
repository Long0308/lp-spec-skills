# Web báo giá BIM — lõi tính giá + giao diện tương tác

Một trang báo giá chạy thật: nhập đơn giá, đổi phương án, kéo % thực hiện, sửa lịch đợt thì mọi số đổi theo; thẻ **Lộ trình** nhận ngày bắt đầu, năng suất, số người, số ngày thì các mốc ngày nhảy theo (mục 4b). Công thức giữ đúng file Excel báo giá (form mẫu chuẩn), nhưng nằm trong một **lõi JS thuần** để app khác dùng lại được, không cần giao diện.

- Không khung giao diện (không React, Vue): JS thuần + custom element + GSAP 3.14.2 (đi kèm trong `vendor/`, giấy phép trong `vendor/GSAP-NOTICE.txt`).
- Không mạng, không `fetch`, không `type="module"`, không phông tải ngoài. Chạy được trên `file://`.
- Mọi con số trên màn hình do lõi tính từ dữ liệu dự án; giao diện không tự tính tiền.
- **Hình dạng dự án đọc từ dữ liệu** (T41): số phương án, phương án nào có phối hợp hay giảm trừ, mã và tên các hệ cơ điện, tên khối và vai trò của khối, số tháp, các mục A.. của form. Lõi JS và giao diện không còn giữ tên khối, mã hệ hay số phương án của một dự án cụ thể (mục 4c).

## 1. Mở nhanh

| Cách | Lệnh |
|---|---|
| Xem trang | Bấm đúp `web/index.html` (hoặc kéo vào Edge/Chrome). |
| Chọn dự án khác | `index.html?du-an=<mã>` (xem mục 8). |
| Chạy bộ kiểm của lõi | `node --test web/core/*.test.js` từ thư mục skill (Node 22 trở lên). Dạng `node --test web/core/` chỉ chạy bốn tệp test cũ mà `core/index.js` liệt kê, không gồm hai tệp test lộ trình mới. |

## 2. Thư mục

```
web/
  index.html              trang vỏ: chỉ có <lp-bao-gia du-an="da1"> và các thẻ <script>
  core/bao-gia-core.js    LÕI: hàm thuần, UMD, không đụng DOM
  core/bao-gia-store.js   KHO TRẠNG THÁI đầu vào (UMD, không đụng DOM): giá, phương án, kỳ, lịch đợt
  core/*.test.js          bộ kiểm (node --test): lõi, kho, kiểm tĩnh trên mã nguồn; core/index.js là điểm vào của thư mục
  app/app.js              giao diện: LPBaoGiaApp.mount() và custom element <lp-bao-gia>
  app/app.css             kiểu (nền trắng, mọi class có tiền tố lpbg-)
  app/logo-ngang.png      bản chép của assets/logo-ngang.png (để thư mục web tự đủ khi mang đi nơi khác)
  data/da1.js             dữ liệu dự án DA1 (LP_DU_AN.da1); sinh bằng scripts/xuat_web.py từ du_an/da1.py, gồm cả khối lo_trinh (chữ viết tay cũ của `ten` đơn giá và `ten`/`mo_ta` phương án được giữ, xem tests/test_xuat_web.py)
  data/mau.js             dữ liệu dự án mẫu: 3 phương án, 4 hệ P F M E, bốn khối tên khác DA1 (mở bằng index.html?du-an=mau)
  data/mau2.js            dữ liệu dự án mẫu 2: 2 phương án, 5 hệ CT TG CC DI DN, 3 khối, 1 tháp N, 5 mục A–E (mở bằng index.html?du-an=mau2)
  core/fixtures/          tệp thông số .json do MÃ CŨ lưu, để thử nạp lại bằng mã mới
  vendor/gsap-3.14.2.min.js
  tests-trinh-duyet/      bộ thử trên Edge không đầu và đối chiếu số đo Excel (mục 9)
```

Thứ tự nạp `<script>` (mọi nơi nhúng đều phải theo): `gsap` → `data/<mã>.js` → `core/bao-gia-core.js` → `core/bao-gia-store.js` → `app/app.js`. Chỉ dùng lõi thì chỉ cần dữ liệu + `bao-gia-core.js`.

## 3. Công thức của lõi

Ký hiệu: `S` = tổng `dt_san`; `S_k` = tổng `dt_san` khối k; `MEP` = tổng đơn giá các hệ cơ điện của dự án (`he_co_dien`; ở DA1 là P + M + F + E). Dưới đây "phương án 1, 2, 3" là cách gọi ở DA1; phương án nào có phối hợp hay giảm trừ do cờ `phoi_hop`, `giam_tru` trong dữ liệu quyết định (mục 4c).

| Phần | Công thức |
|---|---|
| Mục kiến trúc (A) | `S_k × (KT + KC)` cho từng khối, mọi phương án |
| Mục cơ điện (B–E ở DA1: mỗi khối một mục) | `dt_san × đơn_giá_hệ × tỷ_lệ_khối`, hệ ∈ `he_co_dien` của dự án, tính theo nhóm mặt bằng điển hình. Khối có **đơn giá riêng** (`gia_rieng_khoi`, DA1: tầng hầm có mã riêng `P_HAM`, `M_HAM`, `F_HAM`, `E_HAM`; mặc định đang bằng đơn giá chung 25.000 đ/m² nhưng đổi được riêng) dùng mã riêng của từng hệ (`ma_he`) thay mã chung; các khối khác vẫn dùng mã chung |
| Phương án không giảm trừ (DA1: 1 và 3) | tỷ lệ = 1 mọi khối |
| Phương án có giảm trừ (`giam_tru`; DA1: 2) | khối vai trò hầm, mái, khác = 1; `tỷ_lệ_đế = 1 − (TMDV_đế × K_THUE) / S_đế` (khối vai trò `de`); `tỷ_lệ_tháp = 1 − (LOAI_CAN × GIA_CAN + SL_COPY × COPY_CAN) / (S_tháp × MEP)` (khối vai trò `thap`) |
| Phương án có phối hợp (`phoi_hop`; DA1: cả ba) | thêm `dt_san × XD` và `dt_san × CB` ở mọi tầng cơ điện thuộc khối trong phạm vi của phương án |
| Phương án có combine trục đứng (`truc_dung`; không khai thì bằng `phoi_hop`; DA1: 2 và 3) | mục trục đứng `SL_TD × TD` |
| Chi phí theo gói (`chi_phi_goi`, chỉ khi dự án khai; DA1: mục G) | mỗi dòng của gói = `số lượng × giá gói`, **có ở MỌI phương án** (số lượng như nhau, trừ phương án khai `ma_sl_rieng`), không nhân tỷ lệ diện tích, không có mức LOD. Mã số lượng và mã giá gói đọc từ dữ liệu (`chi_phi_goi.dong[].ma_sl`, `ma_gia`; DA1: 4 người × 170.000.000 đ = 680.000.000 đ, đã gồm CDE, chưa gồm phần mềm cho Chủ đầu tư). Số lượng 0 là hợp lệ (mục bằng 0, không cảnh báo); số lượng và giá gói âm, chữ, trống bị chặn như mọi đơn giá. Dòng kết quả mang `code` = mã giá gói, `qtyCode`, `priceCode`, `noModelLevel: true` |
| Phòng kỹ thuật (mọi phương án) | mỗi khu vực cơ điện (DA1: 3 tầng hầm, 6 tầng đế, 13 nhóm tháp, mái = 23 khu) thêm một dòng "Technical Room modeling": 1 gói × (`PKT` + `tỷ_lệ_khu_vực` × `Σ` mọi dòng cơ điện của chính khu vực đó trong phương án đang xem), **không nhân tỷ lệ khối**. `Σ` gồm các hệ và, ở phương án có phối hợp, cả XD và CB; không gồm trục đứng. `tỷ_lệ_khu_vực` là ô `K_*` khai ở `ty_le_phong_kt` (DA1: 30 % cho từng tầng hầm B1, B2, B3), khu vực không khai thì chỉ `PKT`. Dòng ghi "Tính thêm 30 % giá trị các dòng cơ điện của khu vực này." khi tỷ lệ > 0. `PKT` mặc định 0 (đã gồm trong đơn giá m²). Dữ liệu không khai báo `PKT` thì không có các dòng này (và không được khai tỷ lệ) |
| `SO_LAN_SUA`, `MEP_CHOT`, số chốt riêng của khối | không vào tiền. `MEP_CHOT` (tổng các hệ cơ điện đã chốt) chỉ là ô kiểm: nếu tổng đơn giá các hệ khác `MEP_CHOT` thì `quote.warnings` có cảnh báo và `quote.mepCheck = { sum, locked, diff, ok }`. Khối có đơn giá riêng có số chốt riêng (`ma_so_chot`): tổng các giá riêng khác số chốt thì cảnh báo và `quote.blockChecks[] = { khoi, totalCode, lockCode, codes, sum, locked, diff, ok }` |
| Tổng | trước thuế = cộng các mục (A+B+C+D+E+F+G ở DA1, G là chi phí theo gói); thuế = trước thuế × VAT; sau thuế = trước thuế + thuế; bình quân = trước thuế / S |
| Kiểm thuế suất (DON_GIA) | `VAT` phải trong `[0, VAT_MAX]` (`VAT_MAX` là tham số trong dữ liệu, thiếu thì 0,2): ngoài khoảng thì lõi **ném lỗi** "LỆCH: thuế suất ngoài 0–20 %" (gõ 1, 8, 25 % hay số âm đều bị chặn); `VAT = 0` là "Chờ chốt: thuế suất đang 0 %" — không chặn tính, lõi trả `quote.pending` và giao diện hiện cạnh tổng sau thuế và ở khu thanh toán |
| Kiểm đơn giá (DON_GIA) | `KT`, `KC`, đơn giá từng hệ cơ điện và đơn giá riêng của từng khối trống hoặc âm thì lõi **ném lỗi**; bằng 0 thì tính nhưng `quote.warnings` có "LỆCH: có đơn giá bắt buộc trống, bằng 0 hoặc âm (KT)." và giao diện hiện ngay cạnh tổng (cả khi đang gõ sai ô: số trên trang giữ giá trị hợp lệ cuối nhưng cảnh báo vẫn hiện) |

Thanh toán (theo form Bill). `Q` = giá trị hợp đồng gốc GỒM VAT = phần báo giá (tổng SAU thuế của phương án chọn); `KY` = kỳ; `pct` = % thực hiện của **phần báo giá**; phát sinh (VO) nhập chưa VAT rồi lõi nhân thêm `(1 + VAT)`: `voValue` = giá trị VO gồm VAT, `voDone` = giá trị VO đã thực hiện gồm VAT. **Mục E** (6 dòng: Khấu trừ Vật tư phụ, Khấu trừ BHLĐ, Thưởng, Phạt tiến độ chất lượng, Hỗ trợ, Phí quản lý) nhập số DƯƠNG chưa VAT, dấu theo loại: thưởng và hỗ trợ được cộng (+), bốn khoản kia bị trừ (−); `E = (thưởng + hỗ trợ − khấu trừ VT − BHLĐ − phạt − phí quản lý) × (1 + VAT)`, có dấu:

| Dòng | Công thức |
|---|---|
| (1) | `Q + voValue + E` |
| (2) | `Q × pct + voDone + E` |
| (3) | `round(Q × Σ ty_le` các đợt loại "Thanh toán" có `dot ≤ KY` **và** `pct ≥ nguong_thuc_hien)` `+ round(voDone) + round(E)` — đợt chưa đạt mốc không tính |
| (4) | `(2) × tỷ lệ giữ lại` (mặc định 0, chỉ hiển thị, không trừ vào (8)) |
| (5) | `round(Q × Σ ty_le` các đợt loại "Tạm ứng" có `dot ≤ KY)` |
| (6) | hoàn trả tạm ứng, nhập tay |
| (7) | "Khấu trừ khác (tiền phạt, tiện ích, …)": MỘT ô nhập ≥ 0 (`otherDeduct`); thưởng, phạt, hỗ trợ nhập ở mục E, KHÔNG vào (7) |
| (8) | `(3) + (5) − (6) − (7)` |
| (9) | `Σ paidActual + voPaidBefore` (`voPaidBefore` = đã thanh toán cho phần phát sinh và mục E ở các kỳ trước). `paidActual[i]` nhập tay; để `null` thì mặc định = `round(Q × ty_le[i])` nếu đợt `< KY` **và** đã đạt mốc, ngược lại 0 |
| (10) | `(8) − (9)`; âm nghĩa là đã thanh toán nhiều hơn được thanh toán (giao diện nổi màu cảnh báo) |
| Kiểm 1 | `Σ ty_le` mọi đợt = 100 % → "Đủ 100 %" / "CHƯA ĐỦ 100 %" |
| Kiểm 2 | `pct ≥ nguong` của đợt `KY` (chỉ tính phần báo giá, VO và mục E không ảnh hưởng) → "Đạt điều kiện thanh toán" / "CHƯA ĐẠT: thực hiện thấp hơn mốc" |
| Kiểm 4 | `Σ giá trị các đợt − Q` = 0 → "Khớp giá trị hợp đồng" / "LỆCH <số>" |
| Kiểm 5 | `(9) ≤ (8)` → "Hợp lệ", ngược lại "ĐÃ THANH TOÁN VƯỢT: <(9) − (8)>" |
| Kiểm 6 | giá trị phát sinh và các dòng mục E không âm, `voDone ≤ voValue` (% thực hiện phát sinh ≤ 100 %); **hoàn trả tạm ứng (6) không vượt số tạm ứng (5) + 0,5** (hoàn trả là số LUỸ KẾ); **đã trả cho phát sinh và mục E (luỹ kế) không vượt `max(0, giá trị phát sinh + giá trị mục E) + 1`** (đúng công thức ô Kiểm 6 của Excel, T45) → "Hợp lệ", ngược lại "LỆCH: …" nêu từng lý do, cách nhau bằng dấu chấm phẩy ("có % thực hiện ngoài 0–100 % hoặc khối lượng, đơn giá, số tiền âm"; "hoàn trả vượt số tạm ứng"; "đã trả cho phát sinh vượt giá trị phát sinh"). Số âm lọt vào lõi vẫn được tính theo đúng số nhận được kèm Kiểm 6 báo LỆCH (không im lặng); trên giao diện và kho thì ô nhập chặn số âm ngay |

Cột Trạng thái của từng đợt (`installments[i].status`) giống sheet THANH_TOAN: `Chưa đạt mốc` / `Đã qua` / `Kỳ này` / `Chưa đến`, rỗng với đợt không có tỷ lệ. Làm tròn `round` là nửa ra xa số 0 như `ROUND(x, 0)` của Excel (−5,5 → −6).

Logic này đã đối chiếu chéo với `core/lp_baogia/payment_logic.py` (bản chuẩn của Excel): 600 kịch bản ngẫu nhiên có hạt giống cố định (lịch 3–6 đợt, mốc 0/30/50/100 %, VO, đã thanh toán nhập đè, mục E 6 dòng có thuế 0–20 %, dòng (7), tên cũ) cho cùng các dòng (1)–(10), giá trị mục E, cột đã thanh toán, trạng thái đợt và Kiểm 1, 2, 5.

Tên cũ của các khoản (như `payment_logic.py`): `penalties`/`penalty` → mục E dòng Phạt, `bonuses`/`bonus` → dòng Thưởng, `supports`/`support` → dòng Hỗ trợ (cộng dồn với `sectionE`), `otherDeduction` → `otherDeduct` (dòng (7)). Gọi kiểu cũ (chỉ `contractValue`, không có VO, không có mục E) cho đúng các số mốc cũ.

### Quy ước đơn vị (một quy ước duy nhất, không đoán)

| Đại lượng | Đơn vị trong lõi, kho và tệp `.json` | Giao diện |
|---|---|---|
| `VAT` | **TỶ LỆ trong [0, VAT_MAX]** (`VAT_MAX` mặc định 0,2): `0.08` là 8 %, `0.01` là 1 %; `1` hay `8` là LỆCH | hiển thị và nhập theo %; gõ `8` thì đưa `0.08` vào kho; gõ ngoài 0–`VAT_MAX` bị chặn với câu "LỆCH: thuế suất ngoài 0–20 %" |
| `VAT_MAX`, `K_THUE` (và mọi mã có `dvt` là "tỷ lệ") | tỷ lệ trong [0, 1] (`VAT_MAX` trong (0, 1]) | hiển thị và nhập theo % |
| Mục E (6 dòng), phát sinh | số tiền dương chưa VAT (mục E), đơn giá phát sinh chưa VAT | gõ số dương; dấu theo loại do hệ thống áp |
| `ty_le`, `nguong_thuc_hien`, `progress`, `retentionRate` | tỷ lệ trong [0, 1] | hiển thị và nhập theo % |
| Các đơn giá còn lại | số ≥ 0 | như dữ liệu |

Lõi **không đoán** đơn vị: truyền `VAT: 8` vào lõi là lỗi "LỆCH: thuế suất ngoài 0–20 %", không phải 8 %.

### Lỗi lõi ném ra (không im lặng ra số sai)

Mọi lỗi là `Error` có `name === 'LPBaoGiaError'`, thông báo dạng `<tên> = <giá trị>: <lý do>`, kèm `err.param` và `err.value`.

| Tình huống | Hàm | Ví dụ thông báo |
|---|---|---|
| Đơn giá không phải số (NaN, `''`, chữ, `null`, vô cực) hoặc âm | `resolvePrices`, `computeQuote`, `computeFloorBreakdown` | `Đơn giá KT = "abc": không phải số hợp lệ.` (`err.priceCode === 'KT'`) |
| `VAT` ngoài `[0, VAT_MAX]` (kể cả 1, 8, 25 % khi `VAT_MAX` là 20 %); `K_THUE` ngoài [0, 1]; `VAT_MAX` ngoài (0, 1] | như trên, `vatToRate` | `Đơn giá VAT = 1: LỆCH: thuế suất ngoài 0–20 %.` |
| Dự án thiếu `tang`, `don_gia`, mã đơn giá (tuỳ hình dạng: hệ cơ điện, phương án có phối hợp, có giảm trừ), `phuong_an`, `lich_thanh_toan`; thiếu hay sai `khoi`, `thap`, `he_co_dien`, `muc`, `phuong_an[].phoi_hop/giam_tru`, `phuong_an_goc`; **dữ liệu khuôn cũ chưa có các trường hình dạng** (mục 4c); `dt_san` không phải số hay âm; `gia_tri` không phải số | `computeQuote`, `computeFloorBreakdown`, `computeAllOptions` (tự gọi `validateProject`) | `project = "da1": dữ liệu dự án không hợp lệ: tang[3] (Tầng 1): "dt_san" phải là số ≥ 0 (nhận "3270").` |
| Phương án không có trong dự án | `computeQuote`, `computeFloorBreakdown` | `option = 9: Phương án 9 không có trong dự án da1.` |
| Kỳ không phải số nguyên trong [1, N] (N = đợt cuối có tỷ lệ > 0) hoặc lịch chưa có đợt nào có tỷ lệ | `computePayment` | `period = 4: kỳ phải là số nguyên trong [1, 3] (lịch có 3 đợt có tỷ lệ).` |
| `progress` ngoài [0, 1] (lõi **không tự kẹp**) | `computePayment` | `progress = 1.2: % thực hiện phải là tỷ lệ trong [0, 1] (0,5 = 50 %).` |
| `contractValue` (hoặc `quoteValue`) âm hoặc không phải số; `voValue`, `voDone`, các dòng mục E, `vatRate` không phải số; `voPaidBefore`, `advanceRepayment`, `otherDeduct` (dòng (7)), `paidActual[i]` âm hoặc không phải số; `retentionRate`, `vatRate` ngoài [0, 1]; lịch đợt sai (`ty_le`, `nguong_thuc_hien` ngoài [0, 1], `loai` lạ) | `computePayment`, `padSchedule` | `otherDeduct = -1: không được âm.` · `schedule[1].ty_le = 60: phải là tỷ lệ trong [0, 1] …` |
| Dòng phát sinh có `qty` hoặc `price` âm hay không phải số, `progress` ngoài [0, 1]; thuế suất ngoài [0, 1] | `computeVariations` | `items[0].qty = -1: khối lượng không được âm.` |

Mã đơn giá không có trong dự án không làm đổi số nào và không ném lỗi: lõi trả cảnh báo trong `quote.warnings`. Số âm ở phát sinh (`voValue`, `voDone`) và mục E không ném lỗi ở `computePayment`: Kiểm 6 báo LỆCH.

## 4. API của lõi (`bao-gia-core.js`)

Trong Node: `const Core = require('./web/core/bao-gia-core.js')`. Trên trang: biến toàn cục `LPBaoGiaCore`.

| Hàm | Việc |
|---|---|
| `computeQuote(project, prices, option)` | Báo giá một phương án: `{ option, optionName, lod, area, ratios:{podium,tower}, mepRate, mepCheck, sections[{code,name,inScope,total,blocks[{name,floors,area,apartments,apartmentsByTower[],total,rows[{code,name,unit,qty,price,ratio,total,note}]}]}], subtotal, vatRate, vatMax, vat, total, perM2, warnings[], pending[], checks:{vat:{ok,pending,text}, prices:{ok,text,codes}}, blockChecks[] }`; mỗi dòng hệ cơ điện mang thêm `priceCode` (mã đơn giá thực dùng: mã chung hoặc mã riêng của khối), dòng phòng kỹ thuật có tỷ lệ mang `rateCode`, `rate`. `warnings` là cảnh báo lỗi (đơn giá bắt buộc bằng 0, lệch `MEP_CHOT`, mã lạ); `pending` là điều chưa chốt không chặn tính (`VAT = 0`). `prices` chỉ cần các mã muốn đè; mã thiếu lấy mặc định của dự án. |
| `computeAllOptions(project, prices)` | Mảng kết quả của mọi phương án của dự án, theo thứ tự `project.phuong_an`. |
| `computeFloorBreakdown(project, prices, option)` | Tiền từng tầng, từng hệ (`parts:{KT,KC,<mã từng hệ>,XD,CB,PKT}`, `apartmentsByTower[]`, `mep`, `total`; gói phòng kỹ thuật chia đều cho các tầng cùng nhóm). Tổng các tầng + mục trục đứng (F) + mục chi phí theo gói (G) = `subtotal` (hai mục này không chia về tầng; Excel cũng loại gói khỏi bảng CHI_TIET_KHU_VUC). |
| `computePayment(contractValue, schedule, period, progress, extras)` hoặc `computePayment({ quoteValue, schedule, period, progress, …extras })` | 10 dòng thanh toán và các phép kiểm: `{ lines[{no,label,value,ratio}], values{1..10}, installments[{dot, loai, ty_le, value, status, reached, paidActual, paidDefault, paidIsDefault}], checks:{ sum (Kiểm 1), milestone (Kiểm 2), installmentTotal (Kiểm 4), overpaid (Kiểm 5), range (Kiểm 6), list[] }, sectionE:{lines[{key,label,sign,amount,value,valueWithVat}], net, valueWithVat}, contractValue, quoteValue, voValue, voDone }`. `extras` (tất cả tuỳ chọn): `voValue`, `voDone`, `sectionE:{materialsDeduction, ppeDeduction, bonus, penalty, support, managementFee}` (số dương chưa VAT), `vatRate` (thuế áp cho mục E), `otherDeduct` (dòng (7); tên cũ `otherDeduction`), `paidActual[]`, `voPaidBefore`, `advanceRepayment`, `retentionRate`; tên cũ `penalties`/`bonuses`/`supports` (và `penalty`/`bonus`/`support`) ánh xạ vào mục E như `payment_logic.py`. Hai kiểu gọi cho cùng kết quả. |
| `computeVariations(items, vatRate)` | Công tác phát sinh: mỗi dòng `{name, unit, qty, price, progress}` (đơn giá chưa VAT, `progress` là tỷ lệ) → `{ rows[{amount, done, …}], value, done, valueWithVat, doneWithVat }`; hai số gồm VAT là `voValue`, `voDone` đưa vào `computePayment`. |
| `defaultPrices(project)` | Bảng giá mặc định: mã → số. |
| `groupFloors(project, khoi)` / `groupTowerFloors(project)` | Gom tầng theo nhóm mặt bằng điển hình (`nhom`); `groupTowerFloors` lấy khối có vai trò `thap` (DA1 ra 13 nhóm). Mỗi nhóm có `apartmentsByTower[]` (một phần tử mỗi tháp) và `apartments` (tổng). |
| `areaSummary(project)` | `{ total, byKhoi }`. |
| `validateProject(project)` | Danh sách lỗi dữ liệu (rỗng là hợp lệ). |
| `padSchedule(schedule, size)` | Chuẩn hóa lịch đợt và bù đủ `size` dòng. |
| `formatVnd(n)`, `formatNumber(n, digits)`, `formatPercent(ratio, digits)` | Định dạng kiểu Việt: `1.866.324.500`, `1.234,5`, `58,2 %`. |

## 4c. Hình dạng dự án: các trường của dữ liệu (T41)

Lõi không còn bảng quy tắc theo số phương án hay bảng hệ cơ điện gõ cứng. Dữ liệu `data/<mã>.js` (sinh bằng `scripts/xuat_web.py` từ `du_an/<mã>.py`) mang cả hình dạng:

| Trường | Nghĩa |
|---|---|
| `khoi[]` | `{ten, vai_tro}` theo thứ tự khối của bảng diện tích. `vai_tro` ∈ `ham` · `de` · `thap` · `mai` · `khac`. Chỉ `de` (khối đế: giảm trừ theo diện tích thương mại) và `thap` (khối tháp: giảm trừ trong căn) đổi công thức; mỗi vai trò này nhiều nhất một khối. Hầm và mái chỉ dùng cho đường "Mặt đất" và màu mặt cắt. |
| `thap[]` | `{ten, truong}`: tên tháp và khoá số căn trong từng tầng (`can_a`, `can_b`, …). Số tháp tuỳ dự án (kể cả không có). |
| `he_co_dien[]` | `{ma, ten, nhan}` theo thứ tự dòng trên form: mã đơn giá của hệ, nhãn dòng ("Layout - … modeling") và tên bộ môn. Mã phải có trong `don_gia`. |
| `muc[]` | `{ma, loai, ten, khoi?}` các mục của form: `loai` = `kien_truc` (mọi khối), `co_dien` (một khối, cần `khoi`) `truc_dung` hoặc `goi` (chi phí theo gói, tối đa một mục, cần `chi_phi_goi`). Tên mục lấy ở `ten_muc[mã]` nếu có, không thì `ten`. |
| `phuong_an[].khoi`, `phuong_an[].ma_sl_rieng` | tuỳ chọn. `khoi`: phương án chỉ dựng mô hình ở các khối này (khối khác 0 đ, mục cơ điện của khối đó báo ngoài phạm vi, bình quân chia cho diện tích được dựng); không kèm được `giam_tru` hay combine trục đứng (`truc_dung`, hoặc `phoi_hop` khi không khai `truc_dung`); kèm được bản vẽ combine (`phoi_hop`), tính trên các khối đó. `ma_sl_rieng`: mã số lượng gói chung → mã riêng của phương án. |
| `phuong_an[]` | thêm `phoi_hop` (có xử lý xung đột XD, bản vẽ combine CB), `giam_tru` (có giảm trừ phần không dựng) cho mỗi phương án và tuỳ chọn `truc_dung` (có mục trục đứng; không khai thì theo `phoi_hop`; `Core.optionVertical`); `so` là số duy nhất ≥ 1. |
| `phuong_an_goc` | số phương án gốc để tính chênh (`Core.referenceOption`, có ở `getResult().referenceOption`). Trang chưa hiện cột chênh: chỉ lõi và kho mang số này. |
| `gia_rieng_khoi[]` | (chỉ khi dự án khai) `{khoi, ma_he:{mã hệ: mã đơn giá riêng}, ma_cong, ma_so_chot}`: khối có đơn giá cơ điện riêng, mã riêng của từng hệ (đủ mọi hệ), mã dòng cộng các hệ của khối (công thức ở Excel, không có trong `don_gia`) và mã số chốt riêng (hoặc `null`). Không dùng cho khối đế, tháp khi có phương án giảm trừ. |
| `ty_le_phong_kt[]` | (chỉ khi dự án khai) `{khoi, nhom, ma}`: khu vực cơ điện (khối + nhóm mặt bằng) có phòng kỹ thuật tính thêm theo tỷ lệ; `ma` là mã tỷ lệ `K_*` ở `don_gia`. Cần mã `PKT`. |
| `chi_phi_goi` | (chỉ khi dự án khai) `{ten, dong[{ten, dvt, ma_sl, ma_gia}]}`: chi phí theo gói của mọi phương án. `ten` là tên khối trên form (đứng dưới mục loại `goi` của `muc`), mỗi dòng có tên, đơn vị, mã số lượng và mã giá gói (cả hai là mã số ở `don_gia`, không phải mã tỷ lệ), lấy từ `BREAKDOWN.package_items` và khối kiểu `goi` của form. Dữ liệu có mục `goi` mà thiếu `chi_phi_goi` (hoặc ngược lại) bị `validateProject` báo. Dự án không khai thì khoá này không có và tệp dữ liệu ra y hệt như trước. Ghi chú về gói đi theo `ranh_gioi` (từ `common_notes` và `boundaries`), không viết riêng. |
| `ranh_gioi` | (chỉ khi dự án khai) `{ghi_chu[], bang[{hang_muc, gom, khong_gom, can_cu}]}`: ranh giới công việc, lấy từ `QUOTE_FORM.common_notes` (bỏ dấu "- " đầu dòng) và `SCOPE.boundaries`. Trang hiện thành khối "Ranh giới công việc"; không có thì ẩn. |

Mã đơn giá phụ thuộc hình dạng: `KT`, `KC`, từng mã hệ cơ điện và `VAT` luôn bắt buộc; `XD CB` chỉ khi có phương án `phoi_hop`, `TD SL_TD` khi có phương án có trục đứng (`truc_dung`, mặc định = `phoi_hop`); `LOAI_CAN GIA_CAN COPY_CAN SL_COPY` khi có phương án `giam_tru` và khối `thap`; `K_THUE` khi có phương án `giam_tru` và khối `de`; mọi mã ở `gia_rieng_khoi[].ma_he` và `ty_le_phong_kt[].ma` (và `PKT` khi có tỷ lệ), mọi mã `ma_sl` và `ma_gia` của `chi_phi_goi` (`Core.requiredPriceCodes(project)`; hai mã gói không nằm trong nhóm "phải > 0": số lượng 0 hợp lệ). Số chốt riêng không bắt buộc. Các mã này là QUY ƯỚC FORM, không đổi theo dự án.

**Dữ liệu khuôn cũ** (chưa có `khoi`, `thap`, `he_co_dien`, `muc`): lõi KHÔNG chạy ngầm theo hình dạng DA1. `validateProject` trả một câu nêu các trường thiếu và lệnh xuất lại (`py -3.13 scripts/xuat_web.py --du-an <mã>`); `computeQuote`, kho và trang báo đúng câu đó. Dữ liệu tự mâu thuẫn (vai trò lạ, mã hệ không có trong `don_gia`, mục trỏ khối không có, số phương án lặp, `phuong_an_goc` ngoài dải, giảm trừ mà không có khối đế hay tháp…) bị báo kèm tên trường.

Bộ xuất (`core/lp_baogia/web_export.py`) từ chối dự án có chỗ trang web không mô hình hoá được thay vì xuất số sai: công thức tỷ lệ đế, tháp và dòng giảm trừ phải đúng mẫu web hiểu; phương án áp tỷ lệ diện tích (`QUOTE_FORM.ratio_option`) phải đúng phương án có giảm trừ; số khối cơ điện trên form phải bằng số nhóm mặt bằng của khối; mục kiến trúc phải liệt kê đủ khối. Vai trò hầm và mái được SUY từ vị trí (khối trước khối đế hoặc tháp đầu tiên là hầm, sau khối cuối là mái) vì `Project` chưa khai hai vai trò này.

## 4b. Lộ trình (thẻ "Lộ trình thực hiện")

Thẻ nằm sau khu thanh toán. Người dùng nhập ngày bắt đầu, năng suất (m² sàn mỗi người mỗi ngày) và số người từng bộ môn, ngày công một gói trục đứng, tối đa 20 ngày nghỉ, số ngày nhập tay từng bước và bước đứng trước; trang cho ra, với mỗi bước: khối lượng, số ngày tính từ nhân lực, số ngày đang dùng (nhập tay đè số tính), nguồn số ngày ("nhập tay" / "tính từ nhân lực" / "chưa có số ngày", đúng nhãn của sheet LO_TRINH), ngày bắt đầu, ngày kết thúc (dd/mm/yyyy), mốc thanh toán liên quan (đọc từ lịch đợt đang sửa), cuối bảng là tổng số ngày đang dùng, ngày hoàn thành, số ngày lịch từ ngày bắt đầu đến ngày hoàn thành; dưới bảng là một thanh thời gian (mỗi bước một thanh ngang theo ngày bắt đầu–kết thúc).

**Mọi ô để TRỐNG** tới khi người dùng nhập (không có năng suất, số người, ngày hay số ngày điền sẵn trong dữ liệu hay trong mã); duy nhất cột "Bắt đầu sau bước số" lấy mặc định của dự án (bước sau nối bước trước), sửa được. Ô sai KHÔNG bị chặn và KHÔNG bị sửa: kho giữ nguyên chữ đã gõ, lõi `computeRoadmap` báo lỗi theo từng ô và giao diện hiện câu báo tiếng Việt của lõi ngay cạnh ô sai (ô viền đỏ). Ô nhập số là ô chữ: số thập phân dùng dấu chấm (`1,5` bị báo là sai, không đoán).

### Dữ liệu dự án: khối `lo_trinh`

Sinh cùng `data/<mã>.js` bằng `scripts/xuat_web.py` (nguồn là khối ROADMAP của `du_an/<mã>.py`); thiếu khối này thì trang không có thẻ Lộ trình và mọi thứ khác chạy như cũ.

| Khoá | Nghĩa |
|---|---|
| `bo_mon[]` | `{ma, ten}` các bộ môn của bảng nhân lực (mã KT, KC, P, M, F, E, XD) |
| `ngay_nghi_toi_da` | số ô ngày nghỉ (20, bằng `HOLIDAY_COUNT` của sheet LO_TRINH) |
| `buoc[]` | `ten`, `can_cu`, `dvt`; `loai_kl` (`area` = theo m², `package` = theo gói, hoặc null); `nguon_kl` (khối lượng lấy từ đâu, xem dưới, hoặc null); `bo_mon` (bộ môn làm song song ở bước này); `buoc_truoc` (số thứ tự mặc định, từ 1, hoặc null); `dot_thanh_toan` (đợt trong `lich_thanh_toan` làm mốc của bước, từ 1, hoặc null) |

`nguon_kl`: `{loai: "tong_dt"}` = tổng `dt_san` mọi tầng; `{loai: "dt_khoi", khoi}` = tổng `dt_san` các tầng của khối đó; `{loai: "don_gia", ma}` = giá trị mã đơn giá hiện hành (số gói trục đứng `SL_TD`). Khối lượng đổi theo diện tích trong dữ liệu và theo đơn giá đang nhập trên trang; **không đổi theo phương án** (như công thức cột D của sheet LO_TRINH).

### Hàm của lõi

| Hàm | Việc |
|---|---|
| `computeRoadmap(input)` | `input = { startDate, holidays[], steps[{quantity, quantityKind, disciplines[], manualDays, predecessor}], labor{mã:{productivity, people}}, verticalDaysPerPackage }` → `{ steps[{no, daysFromLabor, daysEffective, daysSource, start, end}], finishDate, totalDays, spanCalendarDays, errors[{code, field, message, step}] }`. Ô trống là null hoặc chuỗi rỗng; ô sai không ném lỗi mà vào `errors` (field theo khuôn `startDate`, `holidays[i]`, `labor.<mã>.<ô>`, `verticalDaysPerPackage`, `steps[k].manualDays`, `steps[k].quantity`, `steps[k].predecessor`). Ngày làm việc thứ hai–thứ sáu trừ ngày nghỉ; bước không có bước đứng trước bắt đầu đúng ngày bắt đầu; bước sau bắt đầu ở ngày làm việc kế tiếp bước trước; kết thúc = WORKDAY(bắt đầu, số ngày − 1, ngày nghỉ) như Excel. Bản Python cùng logic: `core/lp_baogia/roadmap_logic.py` (hai bản đối chiếu bằng `chong_python_lo_trinh.js`). |
| `addWorkdays(ngày, n, nghỉ[])`, `ceilRobust(x)` | WORKDAY trên chuỗi ngày; làm tròn lên bền với sai số dấu phẩy động như `ROUNDUP(ROUND(x, 9), 0)` |
| `roadmapQuantity(project, prices, nguon_kl)` | khối lượng một bước theo `nguon_kl`; nguồn lạ, khối không có tầng, mã đơn giá không có thì ném lỗi |
| `checkRepeatFactor(v)` | hệ số lặp của lịch chi tiết: trống hợp lệ, số thì trong [0, 1]; chỉ kiểm, không dùng để tính ngày ở bảng này |
| `formatDate(iso)`, `calendarDaysBetween(từ, đến)` | `2027-01-04` → `04/01/2027`; số ngày lịch giữa hai ngày (dùng để vẽ thanh thời gian) |

Giao diện không tự tính ngày nào: mọi ngày và số ngày do `computeRoadmap` tính qua kho (`getResult().roadmap`: các bước đã gắn khối lượng, tên, mốc thanh toán; `errors` gồm cả lỗi hệ số lặp; số ngày tính từ nhân lực bằng 0 hiện như trống và lõi vẫn báo `DAYS_ZERO`; chưa có số ngày nào thì tổng là 0 như ô Cộng của Excel).

### Lưu và nạp

Khối `lo_trinh` của tệp thông số (ô trống là `null`): `ngay_bat_dau`, `ngay_nghi[]` (tối đa 20), `nhan_luc{mã:{nang_suat, so_nguoi}}`, `ngay_cong_truc_dung`, `he_so_lap`, `so_ngay_nhap_tay[]` và `buoc_truoc[]` (đúng bằng số bước của dự án). Nạp kiểm KHUÔN (kiểu ô, độ dài mảng, mã bộ môn) và báo hết lỗi một lượt rồi không đổi gì; ô có chữ sai vẫn nạp để lõi báo đúng ô. Tệp không có `lo_trinh` đưa lộ trình về trống. "Về mặc định" của thẻ xoá mọi ô về trống (bước đứng trước về mặc định của dự án) và không đụng đơn giá; "Về mặc định" của bảng đơn giá không đụng lộ trình.

### Đối chiếu số đo Excel

`du_an/<mã>_kich_ban.json` có 15 kịch bản "LO_TRINH" mỗi dự án đã đo trên Excel thật. `chong_excel_lo_trinh.js` và `thu_lo_trinh.js` (mục 9) so từng ô `mong` với số của web: kịch bản hợp lệ phải khớp tuyệt đối, kịch bản nhập sai phải báo lỗi đúng ô sai.

## 5. Kho trạng thái (`bao-gia-store.js`)

`LPBaoGiaStore.createStore(project, { prices?, option?, period?, progress? })` trả về một kho độc lập (hai kho không dùng chung gì). Giao diện chỉ gọi kho rồi vẽ lại, nên kiểm được trong Node không cần trình duyệt.

`getState()` · `getResult()` (`{ option, quote, quotes, floors, variations, payment, paymentError, lastPeriod }`) · `setOption(n)` · `setPrice(mã, giá)` · `setPrices({…})` · `resetPrices()` · `setPeriod(k)` · `setProgress(0..1)` · `setScheduleField(i, 'ty_le'|'nguong_thuc_hien'|'loai'|'noi_dung', v)` · `resetSchedule()` · `setSectionE(khóa, số dương)` (`materialsDeduction`, `ppeDeduction`, `bonus`, `penalty`, `support`, `managementFee`) · `setExtra(tên, v)` (`retentionRate`, `advanceRepayment`, `otherDeduct`, `voPaidBefore`; tên cũ `penalty`/`bonus`/`support`/`penalties`/`bonuses`/`supports` ánh xạ vào mục E, `otherDeduction` → `otherDeduct`) · `setVariation(i, 'name'|'unit'|'qty'|'price'|'progress', v)` (3 dòng phát sinh, đơn giá chưa VAT) · `setPaidActual(i, số|null)` · `resetPaidActual()` · lộ trình: `hasRoadmap()` · `setRoadmapStart(yyyy-mm-dd)` · `setRoadmapHoliday(i, ngày)` · `setRoadmapLabor(mã bộ môn, 'productivity'|'people', v)` · `setRoadmapVerticalDays(v)` · `setRoadmapRepeat(v)` · `setRoadmapManualDays(bước, v)` · `setRoadmapPredecessor(bước, v)` · `resetRoadmap()` (mục 4b) · `exportParams({savedAt})` · `importParams(obj)` · `subscribe(fn)`.

Mỗi hàm `set*` trả `true` nếu có đổi. Đầu vào sai xử lý như sau, trạng thái luôn giữ nguyên:

- Đơn giá (`setPrice`, `setPrices`, giá khởi tạo): **ném lỗi** nêu mã và giá trị (VAT ngoài `[0, VAT_MAX]`, K_THUE là tỷ lệ; mã lạ cũng là lỗi; hạ `VAT_MAX` thấp hơn `VAT` đang dùng cũng bị từ chối). `setPrices` kiểm hết rồi mới ghi: một giá sai thì không đổi giá nào.
- Ô lịch đợt (`setScheduleField`), dòng phát sinh (`setVariation`), mục E (`setSectionE`, số âm là lỗi), số đã thanh toán thực tế (`setPaidActual`): ném lỗi khi giá trị sai (`ty_le`/`nguong_thuc_hien`/`progress` ngoài [0, 1], số lượng, đơn giá hay số tiền âm, `loai` lạ). `setPaidActual(i, null)` hoặc chuỗi rỗng trả đợt `i` về mặc định.
- Phương án, kỳ, `% thực hiện`, khoản nhập thêm: kho kẹp hoặc từ chối (trả `false`) để thanh kéo và nút bấm không bao giờ làm hỏng trang. Kỳ chỉ nhận trong [1, `lastPeriod`]; sửa lịch làm kỳ vượt đợt cuối thì kỳ được kéo về đợt cuối.
- `getResult().payment` là `null` khi lịch chưa có đợt nào có tỷ lệ; lý do ở `paymentError`.
- `importParams`: ô đơn giá mà tệp không có (tệp lưu trước khi dự án thêm ô mới, ví dụ đơn giá riêng của hầm) lấy mặc định của dự án và được nêu trong `notes` của kết quả (`{ ok: true, errors: [], notes: ["Tệp thiếu N ô đơn giá (…): các ô đó dùng giá trị mặc định của dự án."] }`); trang hiện câu đó ở thông báo nạp. Tệp đủ ô thì không có `notes`.
- Tệp thông số có thêm khối `lo_trinh` (khuôn vẫn là `/4`, khối này là phần thêm TUỲ CHỌN; mục 4b nói rõ các khoá). Tệp cũ không có khối này vẫn nạp được và đưa lộ trình về mặc định (trống).
- `exportParams` ghi `schema: "lp-bao-gia/thong-so/4"`: VAT, VAT_MAX, K_THUE dạng tỷ lệ, kèm `thanh_toan.phat_sinh[]`, `da_thanh_toan_thuc_te[]` (null = mặc định), `muc_e` (`khau_tru_vat_tu_phu`, `khau_tru_bhld`, `thuong`, `phat`, `ho_tro`, `phi_quan_ly`: số dương chưa VAT), `khau_tru_khac` (dòng (7)), `da_tt_phat_sinh_ky_truoc`. `importParams` kiểm HẾT trước khi ghi và trả mọi lỗi một lượt `{ ok:false, errors }`; tệp khuôn 3, 2, 1 vẫn đọc được (phần thiếu lấy mặc định; ở khuôn 3 trở về trước, `phat`, `thuong`, `ho_tro` là ba ô riêng nên được ánh xạ vào dòng tương ứng của mục E, `khau_tru_khac` vẫn là dòng (7)), nhưng `VAT` ngoài `[0, VAT_MAX]` (kể cả VAT lưu theo %, vd 8) bị từ chối kèm cách sửa, không đoán.

## 6. Giao diện: `mount()` và thẻ `<lp-bao-gia>`

```js
const handle = LPBaoGiaApp.mount(document.querySelector('#cho'), {
  project: LP_DU_AN.da1,          // bắt buộc (hoặc code: 'da1')
  prices: { KT: 3000 },           // tuỳ chọn: đơn giá khởi đầu
  onChange: (detail) => {}        // tuỳ chọn: cùng nội dung với sự kiện lpbg-change
});
handle.getState();                // trạng thái đầu vào hiện tại
handle.getResult();               // kết quả lõi hiện tại (chỉ đọc)
handle.setPrices({ VAT: 0.08 });  // đổi đơn giá theo mã; VAT là TỶ LỆ (0.08 = 8 %), giá sai thì ném lỗi
handle.setOption(2);              // đổi phương án
handle.setPeriod(2);              // đổi kỳ thanh toán
handle.setProgress(1);            // % thực hiện chung, 0..1
handle.destroy();                 // dọn sạch DOM, listener, hiệu ứng
```

Mọi truy vấn DOM đi từ phần tử gốc, không dùng `id` cố định, mọi class có tiền tố `lpbg-`, mỗi lần `mount` có kho riêng: một trang nhúng được nhiều bản độc lập.

Ô nhập trên giao diện: ô VAT và `K_THUE` (và các ô tỷ lệ của khu thanh toán) hiển thị và nhập theo **%**, đổi sang tỷ lệ trước khi đưa vào kho (gõ `8` → `0.08`, gõ `1` → `0.01`). Gõ ngoài 0–100, để trống hoặc không phải số thì hiện thông báo ngay dưới ô, viền đỏ, và KHÔNG đưa vào kho (số trên trang giữ ở giá trị hợp lệ cuối; rời khỏi ô thì ô trả về giá trị đó). Thuế suất hiện ở ba nơi (dòng chú dưới ô VAT, thẻ "Thuế GTGT", chân bảng chi tiết) đều đọc cùng một tỷ lệ từ kết quả lõi qua một hàm định dạng duy nhất nên không thể lệch nhau.

Khu thanh toán trên giao diện: chọn kỳ (chỉ tới đợt cuối có tỷ lệ), kéo % thực hiện của PHẦN BÁO GIÁ, **3 dòng công tác phát sinh** (diễn giải, đơn vị, khối lượng, đơn giá chưa VAT, % thực hiện; thành tiền và giá trị thực hiện do lõi tính, kèm tổng chưa VAT và gồm VAT), **mục E 6 dòng** (nhập số dương chưa VAT; dấu −/+ theo loại; cột "Giá trị gồm VAT, có dấu" và hai dòng cộng do lõi tính), **ba khoản nhập thêm** (hoàn trả tạm ứng, dòng (7) "Khấu trừ khác (tiền phạt, tiện ích, …)" là MỘT ô, đã thanh toán cho phần phát sinh và mục E ở các kỳ trước) cùng ô giữ lại, lịch đợt có cột **Đã thanh toán thực tế** sửa được (để trống ô thì ô đó về mặc định; nút "về mặc định" trả cả cột), mười dòng thanh toán (dòng (10) âm đổi sang màu cảnh báo) và năm ô Kiểm 1, 2, 4, 5, 6. Thuế suất chưa chốt (VAT 0 %) hiện chữ "Chờ chốt: thuế suất đang 0 %" ngay cạnh tổng sau thuế và ở đầu khu thanh toán; ô VAT chỉ cho gõ trong 0–`VAT_MAX` (hiện trong nhóm Thuế cùng ô `VAT_MAX`). Ô `PKT` nằm trong bảng đơn giá, nhóm "Phòng kỹ thuật tách gói". Chi phí theo gói có nhóm "Chi phí theo gói — mọi phương án" đứng ngay sau nhóm đó: ô số lượng rồi ô giá gói của từng dòng (mã đọc từ `chi_phi_goi`), một câu "Làm đổi tiền: thành tiền = số lượng × giá gói (…), cộng vào mục G của báo giá ở TẤT CẢ ba phương án như nhau…" và dòng "Thành tiền chi phí theo gói (mục G), mỗi phương án" kèm chữ "giống nhau ở ba phương án" (đỏ nếu lệch giữa các phương án). Bảng chi tiết có mục G với một khối và dòng gói (cột "ĐỐI TƯỢNG MÔ HÌNH" là "–" vì không phải mô hình).

Bảng đơn giá chia nhóm theo dữ liệu: "Mô hình" (KT, KC, từng hệ chung, dòng cộng); với mỗi khối có đơn giá riêng một nhóm "<khối> — đơn giá cơ điện riêng, thay đơn giá chung ở nhóm trên" (các ô giá riêng, dòng "Cộng N hệ cơ điện <khối>" với chữ "Khớp số đã chốt"/"LỆCH số đã chốt", rồi ô số chốt riêng); nhóm "Phòng kỹ thuật tính thêm theo tỷ lệ" (mỗi khu vực một ô nhập theo %); rồi các nhóm còn lại. **Mỗi nhóm Thuế, Điều kiện và ô kiểm, Khác có một câu nói ô nào làm đổi tiền**: chỉ VAT đổi tiền (tổng gồm VAT, bảng thanh toán); VAT_MAX là trần chặn gõ nhầm thuế suất; SO_LAN_SUA chỉ in vào điều kiện 7; MEP_CHOT, số chốt riêng của khối và DT_CHOT chỉ để so (DT_CHOT trang không dùng). Ba nhóm đơn giá riêng, tỷ lệ và chi phí theo gói cũng có câu "Làm đổi tiền: …". Khối "Ranh giới công việc" (nếu dữ liệu có `ranh_gioi`) đứng sau bảng báo giá chi tiết: các ghi chú chung và bảng hạng mục | đã gồm | không gồm | căn cứ. Dòng (6) hoàn trả tạm ứng và (7) khấu trừ khác nhập số LUỸ KẾ từ đầu hợp đồng đến kỳ này.

Thẻ custom element (light DOM, không Shadow DOM nên CSS của trang chủ áp được):

| | |
|---|---|
| `du-an="da1"` | Chọn dữ liệu trong `LP_DU_AN`. Chưa có sẵn thì tự nạp `data/<mã>.js` (cạnh `app/`). Mã chỉ gồm chữ, số, `-`, `_`. |
| `nguon="đường/dẫn.js"` | Tuỳ chọn: nạp dữ liệu từ tệp khác. |
| Phương thức của thẻ | `getState()`, `getResult()`, `setPrices(obj)`, `setOption(n)`, `setPeriod(n)`, `api` (tay cầm như trên; `null` trước khi nạp xong). |
| Sự kiện `lpbg-change` | Phát trên thẻ (nổi bọt) mỗi khi số đổi. `event.detail = { reason, state, result }`, trong đó `state` là `getState()` và `result` là `getResult()`. Lần đầu phát ngay sau khi dựng (`reason: 'mount'`), nên gắn listener ngay sau khi tạo thẻ; gắn trễ thì gọi `getState()`/`getResult()` để lấy trạng thái hiện tại. |
| Gỡ thẻ rồi gắn lại | Dọn sạch khi gỡ, khi gắn lại thì khôi phục phương án, đơn giá, kỳ, lịch. |

## 7. Ví dụ tích hợp

### (a) Gọi lõi trong Node (`require`)

```js
const Core = require('./web/core/bao-gia-core.js');
const project = require('./web/data/da1.js');

const prices = Core.defaultPrices(project);          // { KT: 2500, KC: 1500, P: 4000, ... }
const pa2 = Core.computeQuote(project, { KT: 3000, P: 5000, VAT: 0.08 }, 2);   // VAT là tỷ lệ: 0.08 = 8 %
console.log('PA2 trước thuế:', Core.formatVnd(pa2.subtotal), 'đ');
console.log('PA2 sau thuế  :', Core.formatVnd(pa2.total), 'đ');

const lich = Core.padSchedule(project.lich_thanh_toan, 6);
const tt = Core.computePayment(pa2.total, lich, 2, 1, { otherDeduct: 0 });
console.log('Kỳ 2, thực hiện 100 %, đề nghị thanh toán (10):', Core.formatVnd(tt.values[10]), 'đ');
console.log(tt.checks.sum.text, '|', tt.checks.milestone.text);
```

### (b) Nhúng lõi vào trang khác bằng `<script>` (không giao diện)

```html
<!-- vi-du-nhung-loi.html, đặt cạnh index.html -->
<!DOCTYPE html>
<html lang="vi">
<head><meta charset="utf-8"><title>Dùng riêng lõi</title></head>
<body>
  <pre id="kq"></pre>
  <script src="data/da1.js"></script>
  <script src="core/bao-gia-core.js"></script>
  <script>
    var project = LP_DU_AN.da1;
    var q = LPBaoGiaCore.computeQuote(project, { VAT: 0.08 }, 3);   // 0.08 = 8 %
    document.getElementById('kq').textContent =
      'PA3 trước thuế: ' + LPBaoGiaCore.formatVnd(q.subtotal) + ' đ\n' +
      'PA3 sau thuế:   ' + LPBaoGiaCore.formatVnd(q.total) + ' đ\n' +
      'Bình quân:      ' + LPBaoGiaCore.formatVnd(q.perM2) + ' đ/m²';
  </script>
</body>
</html>
```

### (c) HTML thuần với giao diện đầy đủ

```html
<link rel="stylesheet" href="app/app.css">
<lp-bao-gia du-an="da1"></lp-bao-gia>

<script src="vendor/gsap-3.14.2.min.js"></script>
<script src="data/da1.js"></script>
<script src="core/bao-gia-core.js"></script>
<script src="core/bao-gia-store.js"></script>
<script src="app/app.js"></script>
<script>
  var el = document.querySelector('lp-bao-gia');
  el.addEventListener('lpbg-change', function (e) {
    console.log(e.detail.reason, e.detail.result.quote.total);
  });
  // điều khiển từ ngoài:
  // el.setOption(2); el.setPrices({ KT: 3000 }); el.setPeriod(2);
</script>
```

### (d) Trong component React (gắn thẻ + nghe `lpbg-change`)

Chép thư mục `web/` vào `public/lp-bao-gia/` và nạp năm tệp theo thứ tự ở mục 2 (ví dụ bằng `next/script` hoặc thẻ `<script>` ở layout), chỉ phía trình duyệt.

```jsx
'use client';
import { useEffect, useRef } from 'react';

export function BaoGia({ duAn = 'da1', onChange }) {
  const ref = useRef(null);
  useEffect(() => {
    const el = ref.current;
    const handler = (e) => onChange && onChange(e.detail);   // detail = { reason, state, result }
    el.addEventListener('lpbg-change', handler);
    return () => el.removeEventListener('lpbg-change', handler);
  }, [onChange]);
  return <lp-bao-gia ref={ref} du-an={duAn} />;
}
```

React 19 truyền thuộc tính cho custom element đúng như HTML. Với TypeScript, khai báo `'lp-bao-gia'` trong `JSX.IntrinsicElements`. Lõi tách riêng cũng dùng được trong React theo cách (a) nếu app tự vẽ giao diện.

## 8. Thêm dự án mới

**Cách nên làm: xuất từ dữ liệu dự án**, không chép tay. `py -3.13 scripts/xuat_web.py --du-an <mã>` ghi `data/<mã>.js` từ `du_an/<mã>.py`, gồm cả các trường hình dạng của mục 4c và khối `lo_trinh`; dự án có chỗ trang không mô hình hoá được thì lệnh dừng và nêu chỗ đó (không xuất số sai).

Nếu vẫn viết tay một tệp dữ liệu (chép `data/mau2.js`, tệp nhỏ nhất, rồi sửa):

1. `"ma"` là `<mã>` (chữ, số, `-`, `_`); sửa `ten`, `dia_diem`, `lod`, `tang[]`, `don_gia`, `phuong_an`, `lich_thanh_toan`.
   - **Hình dạng**: `khoi[]`, `thap[]`, `he_co_dien[]`, `muc[]`, `phuong_an[].phoi_hop/giam_tru`, `phuong_an_goc` như mục 4c. Thiếu một trường thì trang báo "khuôn cũ" hoặc nêu đúng tên trường.
   - Mỗi tầng: `ten`, `khoi` là một tên có trong `khoi[]`, `nhom` (nhóm mặt bằng điển hình; tầng cùng nhóm cùng sắc độ trên mặt cắt), `dt_san`, `dt_tmdv`, và số căn từng tháp ở khoá `thap[].truong` (`can_a`, `can_b`, …).
   - `don_gia` phải có đủ các mã mà hình dạng cần (`Core.requiredPriceCodes`, mục 4c), mỗi mã có `ten`, `gia_tri` (số ≥ 0, kiểu số chứ không phải chuỗi), `dvt`, `trang_thai`; thêm `chua_tinh: true` khi đơn giá 0 vì việc đó chưa tính trong giá (dòng ghi "Chưa tính trong giá" thay cho "Đã gồm"). Nhãn `trang_thai` hiện nguyên chữ trên ô, không có nhãn nào gõ cứng trong mã; giao diện chỉ chọn màu theo từ khóa (giả định, chờ chốt, suy từ…, đã nêu / đo từ / theo hồ sơ, còn lại màu trung tính).
   - Mã tuỳ chọn: `VAT_MAX` (thuế suất tối đa hợp lệ, tỷ lệ, mặc định 0,2 nếu thiếu), `PKT` (giá gói phòng kỹ thuật, đ/gói; có mã này thì mỗi khu vực cơ điện có một dòng Technical Room), `SO_LAN_SUA` (số lần chỉnh sửa, không vào tiền), `MEP_CHOT` (tổng các hệ cơ điện đã chốt, chỉ dùng cho ô kiểm).
   - `VAT` và `K_THUE` có `gia_tri` là TỶ LỆ trong [0, 1] và `dvt` là "tỷ lệ" (mọi mã có `dvt` "tỷ lệ" đều bị lõi coi là tỷ lệ).
   - `ten_muc` (tuỳ chọn): `{ "<mã mục>": "…" }` đè tên mục; thiếu thì lấy `muc[].ten`.
   - `lich_thanh_toan[]`: `dot` (số nguyên ≥ 1), `noi_dung`, `loai` ("Tạm ứng" | "Thanh toán"), `nguong_thuc_hien` và `ty_le` là tỷ lệ trong [0, 1].
   - Không ghi diện tích hành lang khi chưa đo.
   - Khối `lo_trinh` (tuỳ chọn): không viết tay; xuất bằng lệnh trên (xuất không được thì báo lỗi nêu bước và mẫu khối lượng chưa hỗ trợ).
2. Mở `index.html?du-an=<mã>`. Trang tự chèn `<script src="data/<mã>.js">` rồi dựng. Thiếu tệp thì hiện thông báo lỗi thay vì treo; dữ liệu sai khuôn thì liệt kê từng lỗi (`validateProject`).
3. Muốn cố định dự án trong trang: đổi thuộc tính `du-an` của thẻ, hoặc thêm `<script src="data/<mã>.js">` rồi dùng `<lp-bao-gia du-an="<mã>">`.
4. Bản một tệp gửi đi: `py -3.13 scripts/dong_goi_web.py --du-an <mã> --ra "<tệp .html>"` (đã thử với `mau2`).

## 9. Kiểm

```
node --test web/core/*.test.js                       # mốc đo từ Excel, ca biên của lõi, thanh toán, kho, UMD, kiểm tĩnh, lộ trình (lõi, hàm thêm cho web, kho)
node web/tests-trinh-duyet/chay.js                   # 12 bộ: giao diện thật trên Edge không đầu, đối chiếu Python, ví dụ README, ba bộ lộ trình, ba bộ hình dạng dự án
node web/tests-trinh-duyet/chong_python_lo_trinh.js  # lõi lộ trình JS ↔ roadmap_logic.py, 600 kịch bản ngẫu nhiên
node web/tests-trinh-duyet/chong_excel_lo_trinh.js   # 35 kịch bản LO_TRINH (da1, mau, mau2) ↔ số đo Excel thật, qua lõi và qua kho
node web/tests-trinh-duyet/thu_lo_trinh.js           # 15 kịch bản LO_TRINH gõ vào trang thật, đọc chữ trên DOM, so với Excel và lõi
node web/tests-trinh-duyet/chong_python_ham_web.js   # bốn hàm lõi thêm cho web (hệ số lặp, định dạng ngày, số ngày lịch, khối lượng) JS ↔ Python, 1600 ca
node web/tests-trinh-duyet/chong_python_hinh_dang.js # 300 dự án sinh ngẫu nhiên (1–5 phương án, 1–6 hệ, 1–5 khối, 1–3 tháp, một phần có đơn giá riêng theo khối, tỷ lệ phòng kỹ thuật và chi phí theo gói 1–2 dòng với mã đặt tên khác nhau từng ca) JS ↔ mô hình calibration.py, mỗi dự án 3 lần tính
node web/tests-trinh-duyet/chong_excel_tien.js       # mọi kịch bản tiền của da1, mau, mau2 qua kho ↔ số đo Excel thật (gồm Kiểm 6 mở rộng, đơn giá hầm, tỷ lệ phòng kỹ thuật); liệt kê ô Excel mà web không có ô tương ứng
node web/tests-trinh-duyet/thu_hinh_dang.js          # trang thật của da1, mau, mau2 trên Edge: số thẻ phương án, tên hệ, tên khối, tổng = Excel, đổi giá một hệ, nhóm ô đơn giá hầm và tỷ lệ phòng kỹ thuật, nhóm ô chi phí theo gói (số lượng, giá gói, thành tiền, mục G có ở mọi phương án, gõ 4 → 5 và gõ sai), ranh giới công việc, kịch bản tiền và LO_TRINH gõ vào trang, không lỗi console
py -3.13 -m pytest tests/test_xuat_web.py tests/test_web_hinh_dang.py tests/test_web_bundle.py   # bộ xuất dữ liệu (kể cả chi phí theo gói; dự án không khai thì tệp ra y hệt từng byte), từ chối chỗ web không mô hình hoá, lõi JS ↔ mô hình dựng từ Project, bản một tệp (LP_TEST_BROWSER=1 mở bằng Edge)
```

`chay.js` chạy các bộ song song trên BẢN SAO của `web/` trong thư mục tạm (đặt VAT = 0 cho mốc cũ; ba bộ hình dạng dự án chạy trên bản sao thứ hai giữ VAT thật vì so với số gồm VAT của Excel) và cần Microsoft Edge cho các bộ trình duyệt. Hai bộ lộ trình đọc `du_an/*_kich_ban.json` (không mở Excel); số đo trong đó chỉ đổi khi chạy lại `scripts/kiem_kich_ban.py` trên Excel thật.

Các mốc cũ trong `bao-gia-core.test.js`, `bao-gia-store.test.js` và các bộ trình duyệt cũ là số ĐO TRÊN EXCEL NGÀY 22/12 ở cấu hình "tầng hầm dùng đơn giá chung, phòng kỹ thuật 0 %, VAT 0 %" (mặc định trước thuế: PA1 = 1.695.467.000 · PA2 = 1.041.133.000 · PA3 = 1.277.346.000; cùng các mốc theo mục A–F, đổi KT = 3.000 và P = 5.000 — ở cấu hình đó P đổi cả P của hầm —, VAT 8 % (nhập `0.08`), và bốn kịch bản thanh toán). Từ 23/12 dữ liệu DA1 mặc định đổi giá (KT 4.000, bốn hệ 7.500 + 7.500 + 5.000 + 5.000 = 25.000 đ/m², hầm bằng các tầng khác nhưng có mã riêng và phòng kỹ thuật hầm +30 %) và có chi phí theo gói (4 người × 170.000.000 đ = 680.000.000 đ, mục G), nên các bộ đó đặt dữ liệu về cấu hình cũ bằng `web/core/test-helpers.js` (`neutralizeBlockPrices`: giá mô hình 22/12 là KT 2.500 và bốn hệ 4.000/3.000/4.000/2.000, nhãn "Suy từ hợp đồng cũ" của bốn hệ, đơn giá hầm = chung, phòng kỹ thuật 0 %, số lượng gói 0; `neutralizeOwnPrices` chỉ làm phần đơn giá riêng của khối; `chay.js` làm vậy trên bản sao): mốc cũ vẫn đúng và chứng minh đơn giá riêng, tỷ lệ phòng kỹ thuật, dòng gói ở mức trung tính không đổi một đồng. **Số của dữ liệu mặc định mới đọc thẳng từ kịch bản Excel** (`du_an/da1_kich_ban.json`, kịch bản mặc định `TONG1…3`, `GOMVAT1…3`: PA1 3.534.527.500 · PA2 2.769.309.000 · PA3 3.094.334.000 chưa VAT, gồm VAT 8 %: 3.817.289.700 · 2.990.853.720 · 3.341.880.720; số tính tay, Excel ra cùng số), không chép vào test. Lệch cho phép dưới 1 đồng ở phép chia tỷ lệ của phương án 2. Chi phí theo gói (dữ liệu mặc định thật, hai kịch bản Excel đã đo): đổi số người 4 → 5 làm MỖI phương án tăng 170.000.000 (PA1 3.704.527.500 · PA2 2.939.309.000 · PA3 3.264.334.000), 0 người giảm 680.000.000; kiểm ở `bao-gia-core.test.js`, `bao-gia-store.test.js` (qua kho), `thu_hinh_dang.js` (gõ vào trang, gõ sai bị chặn). Phòng kỹ thuật: `PKT = 12.000.000` làm mỗi phương án tăng 276.000.000 ở cấu hình 22/12. Mục E (PA3, kỳ 2, 100 %, VAT 0): nền (3) = (10) = 766.407.600; thưởng 1.000.000 → (7) = 0, (3) = (10) = 767.407.600; phạt 3.000.000 → (3) = 763.407.600. VAT 1 hoặc 8 ném "LỆCH: thuế suất ngoài 0–20 %". Thanh toán có phát sinh (PA3, kỳ 2): VO 10.000.000 thực hiện 100 % → (3) 776.407.600, (8) 1.159.611.400, (10) 776.407.600; VO 500.000.000 thực hiện 0 → (10) 766.407.600; progress 0,5 và đã thanh toán đợt 2 = 766.407.600 → (10) −766.407.600 và "ĐÃ THANH TOÁN VƯỢT: 766.407.600". Ca biên: VAT `0.01` ra thuế 1 %, VAT `8` ném lỗi, đơn giá sai, dự án sai khuôn, kỳ ngoài lịch, `progress` ngoài [0, 1], tệp cũ có VAT > 1. `bao-gia-static.test.js` kiểm trên mã nguồn: hằng namespace SVG viết thẳng, không có nhãn trạng thái gõ cứng, mọi chỗ hiển thị thuế suất qua cùng một hàm; `bao-gia-shape.test.js` kiểm không còn mã hay tên khối của một dự án trong lõi, kho, giao diện.

## 10. Hạn chế đã biết

- Bảng chi tiết có bề rộng tối thiểu 1.000 px; khối chứa hẹp hơn thì bảng cuộn ngang trong khung của nó.
- Diện tích hành lang, lõi từng tầng chưa đo: lõi không dùng, giao diện không vẽ và không ghi.
- Thư mục `web/app/logo-ngang.png` là bản chép của `assets/logo-ngang.png`; đổi logo ở `assets/` thì chép lại.
- Mô hình giảm trừ của trang chỉ có hai kiểu: khối đế (diện tích thương mại × tỷ lệ giảm) và khối tháp (số loại căn, số gói sao chép); mỗi vai trò một khối. Dự án khai kiểu khác thì bộ xuất từ chối (mục 4c).
- Web CHƯA có cột "khối lượng thực tế" (báo giá và phát sinh) và Kiểm 7 của Excel: web chỉ có một % thực hiện chung của phần báo giá, không có bảng từng dòng nên không có chỗ đặt khối lượng thực tế; các kịch bản Excel dùng `KL_TT_*`, `VO*_KL_TT` được liệt kê là "không có ô tương ứng" ở bộ `chong_excel_tien.js`. Làm tiếp cần bảng thanh toán theo từng dòng báo giá.
- Hai điều kiện thêm của Kiểm 6 (hoàn trả vượt số tạm ứng; đã trả cho phát sinh vượt giá trị) đã có ở web và khớp Excel (đối chiếu kịch bản Excel), nhưng `core/lp_baogia/payment_logic.py` (bản Python chuẩn của logic thanh toán) chưa có chúng nên bộ `chong_python.js` không kiểm được hai điều kiện này.
- Mã đơn giá lạ truyền vào lõi bị bỏ qua kèm cảnh báo; truyền vào kho (`setPrice`, `setPrices`) thì ném lỗi, vì ở đó gõ nhầm mã phải biết ngay.
- Kỳ thanh toán chỉ chọn được tới đợt cuối có tỷ lệ; muốn lập kỳ 4 thì nhập tỷ lệ cho đợt 4 trước.
- Lộ trình: ô ngày dùng ô chọn ngày của trình duyệt nên chữ hiển thị trong ô theo ngôn ngữ hệ điều hành (máy tiếng Việt hiện dd/mm/yyyy, máy tiếng Anh hiện mm/dd/yyyy); các ngày tính ra trong bảng luôn dd/mm/yyyy.
- Lộ trình: hệ số lặp có ô nhập và được kiểm (0–1) nhưng KHÔNG đổi ngày nào ở bảng này, chỉ dành cho lịch chi tiết bằng `scripts/xep_lich.py`.
- Dữ liệu `data/<mã>.js` chép tay từ khuôn cũ (trước T41) không mở được: phải xuất lại bằng `xuat_web.py` (mục 4c).
- Ô đơn giá, nhãn và màu của trang đọc theo dữ liệu; nhãn tiêu đề các nhóm đơn giá ("Chỉ phương án 1, 3 — …") dùng số phương án của dữ liệu, còn tiêu đề của mỗi nhóm (xung đột, giảm trừ) là quy ước form.
- Ví dụ React ở mục 7(d) là mẫu cách gắn, chưa chạy trong dự án React thật trong lần kiểm này; phần thẻ và sự kiện đã kiểm bằng trình duyệt không đầu ở mục 9.
