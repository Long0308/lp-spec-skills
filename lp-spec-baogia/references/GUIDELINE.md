# GUIDELINE — nghiệp vụ lập và theo dõi báo giá công tác BIM

Tài liệu này nói **cách nghĩ và cách đọc** file báo giá; lệnh chạy và cấu trúc mã ở `README.md`; căn cứ sổ tay BIM (bảng nào dùng cho việc gì) ở `can-cu-so-tay.md`, không chép lại ở đây.

## 1. Nguyên tắc

1. **Một nguồn số.** Diện tích chỉ nằm ở `DIEN_TICH`, đơn giá và tham số chỉ nằm ở `DON_GIA`. Mọi sheet khác tham chiếu về hai chỗ đó; không sheet nào gõ lại một con số đã có nơi khác. Cổng G5 đếm số gõ sẵn ngoài ô nhập ở các sheet tính toán — phải bằng 0.
2. **Ô nhập nền xanh nhạt** (`DCEBFF`). Người dùng chỉ sửa ở ô nền xanh; ô khác là công thức hoặc chữ. Danh sách ô nhập theo sheet nằm trong sheet `HUONG_DAN` của chính file.
3. **Nhãn GIẢ ĐỊNH.** Số chưa đo hoặc mượn từ dự án khác phải mang trạng thái `GIẢ ĐỊNH` ở `DON_GIA` (chữ đỏ) và được nhắc lại ở chỗ dùng (ghi chú dòng, điểm phải chốt ở `TONG_HOP`). Cổng chỉ đếm, không chặn: giả định được phép tồn tại nhưng không được giấu.
4. **Ô Kiểm phải = 0.** Mỗi tổng có ít nhất một ô Kiểm so với một đường tính khác (bảng diễn giải ↔ form ↔ tổng hợp ↔ thanh toán ↔ lộ trình). Ô Kiểm bọc `ROUND(…, 0)` để không đỏ vì số lẻ nhị phân.
5. **Không gõ thành tiền.** Thành tiền = khối lượng × đơn giá × tỷ lệ, luôn là công thức.

## 2. Chia khu vực và phương án

- **Khu vực** đi theo `DIEN_TICH`: mỗi tầng có `Khối` (tầng hầm, khối đế, khối tháp, mái) và `Nhóm mặt bằng cơ điện` (các tầng dùng chung một mặt bằng điển hình). Form báo giá gom cơ điện theo nhóm mặt bằng; tiêu đề nhóm tự đếm số tầng và số căn bằng `COUNTIF/SUMIF` từ `DIEN_TICH`.
- **Phương án** khác nhau ở phạm vi cơ điện và dịch vụ phối hợp, không ở đơn giá. **Số phương án và tính chất từng phương án là DỮ LIỆU của dự án** (`Project.options`, `QuoteFormSpec.options`; từ T37 không còn gắn cứng "ba phương án"): mỗi phương án có `OptionSpec.has_services` (có xử lý xung đột + bản vẽ combine hay không), `OptionSpec.has_riser` (có combine trục đứng hay không; bỏ trống = theo `has_services`) và `OptionSpec.deductions` (có phần giảm trừ hay không); `QuoteFormSpec.ratio_option` là phương án dùng hai tỷ lệ công thức của khối đế, khối tháp (0 = không phương án nào); `Project.reference_option` là phương án dựng đủ, không giảm trừ, không phối hợp, làm gốc cho dòng "Chênh so với Option n" và kiểm CHI_TIET_KHU_VUC (bỏ trống = phương án cuối). Ví dụ DA1 (ba phương án):
  - PA1 — chỉ làm hầm và mái (đổi 25/12/2026): `OptionSpec.block_scope` khai các khối được dựng; khối khác tỷ lệ 0, dòng ẩn, ghi chú nói rõ không nằm trong giá; bình quân đ/m² chia cho diện tích được dựng. Số license riêng khai ở `OptionSpec.package_quantities` (`SL_PCPM` → `SL_PCPM_1` = 2). Xử lý xung đột đã gồm trong đơn giá dựng mô hình ở MỌI phương án (nguyên tắc chốt 23/12/2026, `XD` = 0). Bản vẽ combine đệ trình (`CB` = 4.500 đ/m²) ĐÃ gồm ở cả ba phương án từ 25/12/2026 (`has_services=True`; PA1 chỉ trên hầm và mái nhờ `block_scope`, dòng của khối ngoài phạm vi có tỷ lệ `IF(tỷ lệ khối = 0, 0, tỷ lệ dịch vụ)`), ghi chú từng phương án nêu số trừ ra nếu Chủ đầu tư không yêu cầu; combine trục đứng ở PA2 và PA3 (`has_riser=False` ở PA1 vì không dựng khối tháp).
  - PA2 — cơ điện hành lang, trục chính, phòng máy: dựng toàn bộ nhưng **giảm trừ** phần trong căn hộ (theo loại căn) và phần thiết bị, tuyến nhánh trong mặt bằng thuê (theo tỷ lệ). Hai tỷ lệ khối đế, khối tháp là công thức từ `DON_GIA`.
  - PA3 — làm toàn bộ (full), không dịch vụ phối hợp tính riêng (phương án gốc; phương án gốc phải dựng mọi khối).
  Dự án mẫu 2 (`du_an/mau2.py`) chỉ có hai phương án: PA1 dựng toàn bộ (phương án gốc), PA2 vừa có phối hợp vừa có giảm trừ. Các hệ cơ điện cũng là dữ liệu: mã (`P M F E` ở DA1, `CT TG CC DI DN` ở mẫu 2) và số hệ do `Project.mep_systems` và `QuoteFormSpec.systems` khai.
- Phòng kỹ thuật: tầng nào khai tỷ lệ `K_PKT_*` thì đơn giá dòng phòng kỹ thuật `= PKT + K × SUM(các dòng cơ điện của tầng đó)`, nên đổi theo phương án (DA1: ba tầng hầm và tầng kỹ thuật mái, mỗi tầng 30 %). Tầng khác mặc định gộp trong đơn giá m² (`PKT = 0`); muốn tách gói riêng thì nhập `PKT` ở `DON_GIA`, mọi phương án cùng tăng và mọi ô Kiểm vẫn = 0.
- Chi phí theo gói (DA1: phần cứng, phần mềm 170 triệu/người, gồm CDE; PA1 2 người, PA2 và PA3 4 người): dòng `số lượng × giá gói`, cả hai trỏ về `DON_GIA`; không nhân diện tích, không chịu tỷ lệ phòng kỹ thuật. Tỷ lệ gói trên sheet Option = 0 thì bỏ gói khỏi riêng phương án đó.

## 3. Cột `% Diện Tích` trên sheet Option

Cột G của mỗi dòng là công thức trỏ về **bảng tỷ lệ** ở khối kiểm soát bên phải (cột K–L, ngoài vùng in), một dòng cho từng nhóm:

| Dòng | Giá trị | Ý nghĩa |
|---|---|---|
| Kiến trúc, kết cấu | 1 (ô nhập); dự án có phương án chỉ dựng một số khối thì mỗi khối một dòng | 0 ở khối ngoài phạm vi phương án |
| Tầng hầm · Khối đế · Khối tháp · Mái | 1 (ô nhập); ở PA2 khối đế và khối tháp là công thức | phần cơ điện được tính của khối |
| Kiểm soát xung đột, bản vẽ combine | 1 nếu thuộc phương án (`has_services`), 0 nếu không (ô nhập) | 0 → dòng XD, CB ẩn và bằng 0; đơn giá `XD` hay `CB` bằng 0 thì form tự ghi "Đã gồm trong đơn giá dựng mô hình", hoặc "Chưa tính trong giá" nếu dòng đơn giá mang trạng thái "Chưa gồm trong giá" |
| Combine trục đứng | 1 nếu thuộc phương án (`has_riser`, bỏ trống = theo `has_services`), 0 nếu không (ô nhập) | 0 → dòng trục đứng ẩn và bằng 0 |
| Phòng kỹ thuật tách gói riêng | 1 (ô nhập) | nhân với tham số `PKT` |

Cột STT tự đếm các dòng có tỷ lệ ≠ 0 trong khối; dòng tỷ lệ 0 để trống STT. Muốn thêm dịch vụ phối hợp vào PA2/PA3: đặt dòng tỷ lệ đó = 1 và bỏ ẩn dòng — không sửa công thức.

## 4. Bản đồ công thức theo sheet (đúng với mã core)

| Sheet | Công thức chính |
|---|---|
| DON_GIA | `MEP = SUM(các hệ cơ điện)`; dòng Kiểm `= ROUND(công thức kiểm của dự án, 0)`; **Kiểm thuế suất** `= IF(VAT < 0 hoặc > VAT_MAX, "LỆCH: thuế suất ngoài 0–20 %", IF(VAT = 0, "Chờ chốt: thuế suất đang 0 %", "Hợp lệ"))` (VAT_MAX là tham số trong bảng, mặc định 20 %; ô VAT có kiểm tra nhập 0…VAT_MAX); **Kiểm đơn giá** `= LỆCH` khi KT, KC hay một hệ cơ điện trống (`ISNUMBER`) hoặc ≤ 0, hay tham số nào < 0 |
| DIEN_TICH | TỔNG CỘNG `SUM`; theo khối: `COUNTIF`, `SUMPRODUCT(1/COUNTIFS)` (số mặt bằng), `SUMIF` |
| CHI_TIET_KHU_VUC | từng hệ `= m² sàn × đơn giá`; cộng cơ điện; cộng tầng; bảng khối/nhóm `SUMIF`; 2 ô Kiểm `ROUND` |
| DIEN_GIAI_OPx | `H = F × G` với F từ DIEN_TICH, G từ DON_GIA; CỘNG TRƯỚC THUẾ; Thuế `= CỘNG × VAT` |
| Option 0x (mỗi phương án một sheet; tên do dự án khai) | `E` diện tích (khối tháp: `SUMIF` theo nhóm); `F` đơn giá; `G` → bảng tỷ lệ; `H = E×F×G`; `A = COUNTIF(G ≠ 0)`; mục `SUBTOTAL(9)`; khối kiểm soát: tổng form, tổng diễn giải, phòng kỹ thuật `SUMIF("*Technical Room modeling*")`, Chênh lệch `ROUND(tổng − diễn giải − phòng KT, 0)`; cột GHI CHÚ của dòng THUẾ GTGT = chữ Kiểm thuế suất của DON_GIA khi không "Hợp lệ" |
| TONG_HOP | từng dòng `SUMIF` theo STT trong DIEN_GIAI_OPx; dòng phòng kỹ thuật lấy ô L của sheet Option; CỘNG; ghi chú cạnh dòng Thuế = chữ Kiểm thuế suất; Kiểm chéo `ROUND(CỘNG − phòng KT − CỘNG diễn giải, 0)`; dòng "Kiểm đơn giá DON_GIA" = ô Kiểm đơn giá; Chênh với form `ROUND` |
| THANH_TOAN | xem mục 5 |
| THONG_BAO_TT | mục A dòng 1 (ô G10) = hợp đồng gốc gồm VAT (THANH_TOAN L230, bản DA1), mục A dòng 2 (G11) = phát sinh gồm VAT + mục E gồm VAT (L231 + L232), mục A dòng 3 (G12) = G10 + G11; mục B dòng 1–10 (G14:G23) = dòng (1)–(10) của THANH_TOAN; ô Kiểm K12 `ROUND(G12 − tổng gồm VAT, 0)`; A24 ghi chú tự mang cảnh báo của các ô Kiểm (THANH_TOAN và Kiểm thuế suất DON_GIA) |
| LO_TRINH | giá trị mục `= CHOOSE(phương án, 'Option 0x'!L mục, …)` (đủ số sheet Option của dự án); ngày bắt đầu `WORKDAY(kết thúc bước trước, 1, lễ)`; kết thúc `WORKDAY(bắt đầu, số ngày dùng − 1, lễ)`; lễ nhập ở cột M; **số ngày tính từ nhân lực** (cột O) `= MAX của từng bộ môn trong bước ROUNDUP(khối lượng ÷ (năng suất × số người), 0)`, bước trục đứng `= ROUNDUP(số gói × ngày công một gói ÷ số người XD, 0)`, thiếu ô nhân lực hoặc kết quả 0 (hay quá 36.500 ngày) thì rỗng; **số ngày đang dùng** (cột P) `= số nhập tay (cột G) nếu có, không thì cột O`; cột Q ghi nguồn; Cộng = SUM(cột P); Kiểm `ROUND(Σ − tổng dòng báo giá, 0)`; Kiểm nhân lực (chữ) |
| PHAM_VI | `SUM` diện tích, số căn các tầng của khu vực; dòng Cộng so với DIEN_TICH → “Khớp”/“LỆCH” |
| DIEU_KIEN | điều 7, 10 là công thức ghép chữ với `SO_LAN_SUA`, `VAT` (DON_GIA) và `% GTHĐ` các đợt (THANH_TOAN) |
| KE_HOACH_PHOI_HOP | Bảng 1 trích nguyên văn Bảng 53 (tr.158); Bảng 2 ngày vòng k `= WORKDAY(ngày họp đầu, (k − 1) × chu kỳ, lễ LO_TRINH)` với ngày đầu mặc định `= LO_TRINH!C3`, chu kỳ và số vòng là ô nhập "Chờ chốt"; Bảng 3 là 8 bước lưu đồ Bảng 54 (tr.159) — AI đọc ảnh, chưa có người duyệt |

## 5. Đọc bảng thanh toán (`THANH_TOAN`) và sáu ô Kiểm

Ô điều khiển: `P2` phương án ký hợp đồng, `P3` kỳ thanh toán. Phần hạng mục chép từ sheet Option của phương án đó (`CHOOSE`), thêm mục **VO** cho công tác phát sinh được duyệt và mục **E** của Bill.

Quyết định của người điều phối 22/12/2026 — **tách hợp đồng gốc và phát sinh**; T25 — **đúng form Bill** (đã mở file Bill gốc đối chiếu):

- `GT` = Tổng giá trị gói thầu gồm VAT (báo giá + VO + mục E) — dòng (1). `GT gốc` = phần báo giá × (1 + VAT) — dòng "Giá trị hợp đồng gốc gồm VAT".
- `pct_gốc` = **% thực hiện phần báo giá** = giá trị thực hiện các dòng báo giá ÷ tổng các dòng báo giá — ô `THANH_TOAN!K225` (cột ĐG của dòng "Trong đó: các dòng theo báo giá", bản DA1). Mọi điều kiện mốc dùng số này, nên phát sinh chưa làm không chặn đợt của hợp đồng gốc và không làm tạm ứng tăng.
- Phần phát sinh thanh toán theo giá trị thực hiện của chính nó (gồm VAT), cộng thẳng vào dòng (3).
- **Mục E "KHẤU TRỪ VT, BHLĐ, THƯỞNG, PHẠT, HỖ TRỢ"** — 6 dòng trong thân bảng đúng Bill (A120:G126): 1 Khấu trừ Vật tư phụ · 2 Khấu trừ BHLĐ (R8200) · 3 Thưởng (R8300) · 4 Phạt tiến độ, chất lượng (R8301) · 5 Hỗ trợ (R8302) · 6 Phí quản lý (X) (R8303). Người dùng nhập **số dương chưa VAT** vào cột Thành tiền; cột Giá trị thực hiện mang dấu theo loại (khấu trừ vật tư phụ, BHLĐ, phạt, phí quản lý: **âm**; thưởng, hỗ trợ: **dương**). Mục E vào Tổng giá trị gói thầu, Giá trị thực hiện và dòng (3) theo giá trị của chính nó (gồm VAT), như phần phát sinh. Lịch đợt vẫn áp trên hợp đồng gốc (không gồm VO, không gồm mục E).
- **Dòng (7)** "Khấu trừ khác (tiền phạt, tiện ích, …)" là **một ô nhập ≥ 0** đúng Bill — không còn bảng khấu trừ/thưởng/phạt/hỗ trợ riêng.
- **Giữ như Bill** (đã xét, không sửa): nhãn dòng (5) "Tạm ứng GTHĐ" đúng như tờ thông báo của Bill (bảng chi tiết của Bill ghi "Thanh toán đợt 2" là riêng kỳ đó); dòng (9) là **tổng** đã thanh toán thực tế đến các kỳ trước (Bill gõ `=N133` cho riêng kỳ 2).
- **Quy ước kỳ**: % thực hiện ở cột M là **lũy kế đến kỳ này**, không nhỏ hơn kỳ trước và trong 0–100 %. File **không lưu lịch sử từng kỳ** — mỗi kỳ lưu một bản file. Cột "Đã thanh toán thực tế" mặc định tính lại theo % hiện tại; số đã chi thật khác thì phải nhập đè. Đã chi cho một đợt mà % lũy kế hiện tại chưa đạt mốc của đợt đó thì Kiểm 5 báo đã thanh toán vượt — đó là cảnh báo đúng, không phải lỗi công thức.

| Dòng | Công thức | Đọc thế nào |
|---|---|---|
| (1) | `GT` | giá trị hợp đồng kể cả VO và mục E (có dấu) |
| (2) | `Σ (KL thực tế × ĐG × % từng dòng) + mục E` gồm VAT | tiến độ giá trị đến kỳ này (cả VO, mục E) |
| (3) | `ROUND(GT gốc × Σ %GTHĐ các đợt loại Thanh toán có đợt ≤ kỳ và pct_gốc + 0,000001 ≥ mốc, 0) + ROUND(VO thực hiện × (1 + VAT), 0) + ROUND(mục E × (1 + VAT), 0)` | đợt chưa đạt mốc **không vào tiền**; phát sinh và mục E vào theo giá trị của chính nó |
| (4) | `(2) × tỷ lệ giữ lại` | chỉ hiển thị, không trừ vào (8) |
| (5) | `ROUND(GT gốc × Σ %GTHĐ các đợt Tạm ứng ≤ kỳ, 0)` | tạm ứng trên hợp đồng gốc, không theo VO |
| (6) | nhập | hoàn trả tạm ứng, số luỹ kế từ đầu hợp đồng đến kỳ này |
| (7) | nhập ≥ 0 | khấu trừ khác (tiền phạt, tiện ích, …) — một ô, đúng Bill |
| (8) | `(3) + (5) − (6) − (7)` | được thanh toán lũy kế |
| (9) | `Σ cột Đã thanh toán thực tế` của lịch đợt `+ ô "Đã thanh toán cho phần phát sinh và mục E ở các kỳ trước"` | mặc định = giá trị các đợt trước kỳ đã đạt mốc; nhập đè theo số đã chi |
| (10) | `(8) − (9)` | đề nghị kỳ này |

Lịch đợt: `% GTHĐ` và `% thực hiện tối thiểu` là ô nhập; `Giá trị đợt = ROUND(GT gốc × %GTHĐ, 0)`; cột Trạng thái báo *Chưa đạt mốc / Đã qua / Kỳ này / Chưa đến*.

| Kiểm | Phải ra | Khi đỏ nghĩa là |
|---|---|---|
| Kiểm 1 | `Đủ 100 %` | tổng %GTHĐ các đợt ≠ 100 % — lịch đợt chưa chốt |
| Kiểm 2 | `Đạt điều kiện thanh toán` | pct_gốc thấp hơn mốc của đợt bằng kỳ; dòng (3) đã tự loại đợt đó |
| Kiểm 3 | 0 | tổng các dòng báo giá (không VO) lệch tổng sheet Option đã chọn — có người sửa tay |
| Kiểm 4 | 0 | tổng giá trị các đợt ≠ GT gốc — đi cùng Kiểm 1 |
| Kiểm 5 | `Hợp lệ` | (9) đã thanh toán các kỳ trước vượt (8) được thanh toán đến kỳ này — ghi số tiền vượt, cổng G3 đỏ |
| Kiểm 6 | `Hợp lệ` | hoàn trả (dòng 6) vượt số tạm ứng (dòng 5); đã trả cho phát sinh và mục E vượt giá trị của chúng; có dòng % thực hiện (cột M, kể cả VO) ngoài 0–100 %, hoặc khối lượng/đơn giá VO âm, hoặc Thành tiền mục E âm (dán số hoặc ghi qua COM lọt kiểm tra nhập) — báo "LỆCH…", cổng G3 đỏ |
| Kiểm 7 | `Khớp KL hợp đồng` | không phải lỗi: `CHÚ Ý: KL thực tế khác KL hợp đồng: n dòng, giá trị thực hiện chênh … đ`. Xét cả dòng báo giá và dòng phát sinh. Không đặt ngưỡng vì khác hợp đồng có thể đúng thực tế; chữ này cũng hiện ở dòng ĐÃ ĐỔI của `TONG_HOP` và ghi chú `THONG_BAO_TT` |

**Bản gửi Chủ đầu tư (T28).** File đầy đủ là BẢN NỘI BỘ: có đơn giá, giả định và tên hợp đồng khác, không gửi nguyên. Chạy `scripts/xuat_ban_gui.py --du-an <mã> --tu <file nội bộ> --ra <bản gửi>`: giữ các sheet Option (mỗi phương án một sheet), PHAM_VI, DIEU_KIEN, CAU_HOI; chỉ giá trị; xoá nội dung các dòng ẩn; bỏ khối kiểm soát giá và cột phân tích nội bộ. Script từ chối khi file chưa qua cổng, thuế chưa chốt hoặc còn chữ nội bộ (tên dự án khác khai ở `confidential_names` của `du_an/<mã>.py`).

**Kiểm đầu vào (T27).** Mọi ô nhập được khai loại trong sheet ẩn `O_NHAP`. Mỗi sheet có ô nhập đều có ô Kiểm (DON_GIA, DIEN_TICH, các sheet Option, THANH_TOAN Kiểm 6, LO_TRINH, KE_HOACH_PHOI_HOP); dòng **KIỂM ĐẦU VÀO** ở `TONG_HOP` gom tất cả về một chỗ. Kiểm diện tích so TỔNG CỘNG của `DIEN_TICH` với tham số `DT_CHOT` ở `DON_GIA`: đổi diện tích theo tờ mới thì đổi cả `DT_CHOT`. Thêm ô nhập mới trong mã thì gọi `ctx.register_input(...)` và mở rộng ô Kiểm của sheet đó, rồi chạy `scripts/kiem_nhap_sai.py "<xlsx>"` (khoảng 1 phút, Excel thật, không lưu): máy đặt giá trị sai vào từng ô, ô nào sai mà không ô Kiểm nào báo thì đỏ. Lượt hai đổi từng ô sang giá trị HỢP LỆ khác: tổng báo giá đổi mà dòng KIỂM ĐẦU VÀO và dòng ĐÃ ĐỔI ở `TONG_HOP` không nói gì thì cũng đỏ.

**Nhân lực và lịch (T34).** Năng suất, số người và ngày bắt đầu là ô nhập để lịch "nhảy theo". Bảng NHÂN LỰC (dưới các dòng Cộng/Kiểm của `LO_TRINH`) có một dòng cho mỗi bộ môn của dự án (KT, KC, từng hệ cơ điện, XD = xung đột + combine; danh sách khai ở `RoadmapSpec.staffing`), hai cột nhập: năng suất (m² sàn mỗi người mỗi ngày) và số người; thêm hai ô: hệ số lặp tầng điển hình (0–1) và ngày công cho một gói trục đứng. Mặc định để trống. Mỗi bước có bộ môn (`RoadmapRow.staffing_codes`) tính số ngày ở cột O: các bộ môn của bước làm song song nên lấy số lớn nhất; năng suất hay số người thiếu, ≤ 0 hay số người lẻ, hoặc kết quả bằng 0 (khối lượng/ngày công bằng 0) thì ô để trống (không ra 0), bước không có bộ môn (khởi động, kiểm tra, chỉnh sửa) chỉ nhập tay ở cột G. Số ngày dùng để tính ngày = số nhập tay nếu có, không thì số tính; cột Q cho biết bước nào dùng số nào. Ô Kiểm "LO_TRINH nhân lực" báo LỆCH khi năng suất hay số người ≤ 0 hoặc là chữ, số người không nguyên, hệ số lặp ngoài 0–1, ngày công trục đứng âm; dòng KIỂM ĐẦU VÀO của `TONG_HOP` gom ô này. Nhân lực chỉ đổi lịch, không đổi tổng tiền. Ước lượng ở LO_TRINH là thô (chia đều cho mọi người, chưa giảm theo hệ số lặp); lịch chi tiết theo khu vực: `scripts/xep_lich.py --du-an <mã> --phuong-an <n> --tu-excel "<xlsx đã tính lại>" --ra <thư mục>` đọc đúng các ô nhập ấy (năng suất, số người, ngày bắt đầu, ngày nghỉ ở cột M, hệ số lặp, ngày công trục đứng), tìm ô theo sổ `O_NHAP` và nhãn chứ không theo địa chỉ; trường nào thiếu thì thoát mã 2, liệt kê đủ, không tạo thư mục, không tự điền (ô ngày nghỉ để trống cũng tính là chưa nhập).

Hai ô Kiểm ra chữ ở `DON_GIA` (giám khảo vòng 9): **Kiểm thuế suất** — "Hợp lệ" khi 0 < VAT ≤ VAT_MAX; "Chờ chốt: thuế suất đang 0 %" khi chưa nhập (không đỏ cổng, nhưng hiện ở ghi chú dòng THUẾ GTGT của các sheet Option, cạnh dòng Thuế của TONG_HOP và ô Ghi chú của THONG_BAO_TT); "LỆCH: thuế suất ngoài 0–20 %" khi gõ 1, 10 hay số âm — cổng G3 đỏ. **Kiểm đơn giá** — "LỆCH: có đơn giá bắt buộc trống, bằng 0 hoặc âm" khi KT, KC hay một hệ cơ điện trống/0, hoặc tham số nào âm; TONG_HOP hiện dòng này ngay dưới bảng tổng nên tổng không còn tụt im lặng.

Tờ `THONG_BAO_TT` tự mang cảnh báo: ô "Ghi chú:" (A24) là công thức nối nguyên văn chữ của Kiểm 1, 2, 4, 5, 6 và Kiểm thuế suất khi có ô không ổn (mặc định bản DA1: "Ghi chú: Chờ chốt: thuế suất đang 0 %"); nhãn dòng 10 (B23) thêm "số âm: đã thanh toán vượt, phải hoàn trả hoặc khấu trừ kỳ sau" khi G23 < 0.

Kịch bản kiểm nhanh (PA3 mặc định, lịch 30/60/10): kỳ 1 → (10) = 30 % GT gốc; kỳ 2 chưa nhập % thực hiện → (3) = 0, (10) = 0, Kiểm 2 báo chưa đạt; kỳ 2 với 100 % → (3) = 60 %, (9) = 30 %, (10) = 60 %; thêm VO 10 triệu làm 100 % → (3) thêm đúng 10 triệu, (5) không đổi; thưởng 1 triệu ở mục E (VAT 0) → (7) = 0, (3) và (10) tăng đúng 1 triệu; phạt 3 triệu → (3) giảm 3 triệu. Hàm thuần `core/lp_baogia/payment_logic.py` (`PaymentInputs(section_e=SectionE(bonus=…, penalty=…), other_deductions=…, vat_rate=…)`) cho ra cùng số để đối chiếu trước khi mở Excel.

Thuế: ô `VAT` ở `DON_GIA` là tỷ lệ (0,08 = 8 %), đang 0 % "Chờ chốt" — sheet `HUONG_DAN` dòng 3 đọc thuế suất đang dùng và cảnh báo khi còn 0 %; kiểm tra nhập chỉ nhận 0…`VAT_MAX` (tham số, 20 %). Số chốt tổng các hệ cơ điện nằm ở tham số `MEP_CHOT` (không gõ cứng trong công thức Kiểm của `DON_GIA`).

## 6. Khi nào phải chốt với anh Long

Mọi dòng `GIẢ ĐỊNH` ở `DON_GIA`, các điểm ở mục “ĐIỂM PHẢI CHỐT TRƯỚC KHI GỬI” của `TONG_HOP`, lịch đợt (đang mượn điều kiện báo giá Golden Palace), VAT, số lần chỉnh sửa (`SO_LAN_SUA`). Mỗi điểm trình bày đủ: nó là gì, chọn A thì sao, chọn B thì sao, rủi ro, đề xuất.
