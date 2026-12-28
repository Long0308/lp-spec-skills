# Khối lượng phụ kiện, ống mềm, bảo ôn, ống đứng, nhân tầng (KL-07)

Số đo ngày 24/12/2026 trên tuyến đã đo của hồ sơ MEP thật (job `prj-30_7-vs-30_11`, 6 tờ) và hồ sơ mẫu `ho-so-mau` (job `kl07-mau`). Chỗ chưa đo ghi **chưa đo**.

Mô-đun: `core/lpspec/fittings.py`, gọi từ `quantity.run` ngay sau khi có các tuyến của một tờ (`takeoffview.runs_of`). **Không đo lại nét nào**: mét tim của `quantity.json` giữ nguyên, cổng `cong/gauntlet_khoi_luong.py` vẫn là thước của mét tim. Cổng riêng của phần này: `cong/gauntlet_phu_kien.py`.

## 1. Luật (tất định, không mô hình đoán)

Đầu vào là các tuyến của tờ: `layer, cls (ong | ong_gio | thang_mang), flow, size, m, line`. Tuyến chỉ nối với tuyến **cùng hệ, cùng loại**.

| Bước | Luật | Ngưỡng (khoá `fittings` của profile) |
|---|---|---|
| Nút | đầu tuyến chạm đầu tuyến khác trong `node_pt`; với ống gió, thang máng cộng 3/4 tổng bề rộng hai tuyến (tim nhánh dừng ở mép ống chính, tim hai bên co dừng trước góc) | `node_pt` 1,5 pt |
| Nhánh | đầu tuyến chạm **thân** tuyến khác (hình chiếu nằm trong lòng, cách hai đầu hơn `node_pt`): tuyến đó đi QUA nút, góp hai cánh. Tuyến song song chồng nhau không phải nhánh | — |
| Khe co | hai đầu CỤT hướng vào nhau, giao điểm hai đường kéo dài nằm phía trước cả hai đầu trong `gap_pt`: nối (co vẽ bằng cung tròn đã bị `curve_edges` bỏ ở bước đo). Thẳng hàng cách khe (chỗ đặt van) thì nối thẳng | `gap_pt` 12 pt |
| Co rút | tuyến ngắn hơn `short_mm` (mm **thật**, đổi ra điểm theo tỉ lệ tờ) được gộp vào nút; nút gộp chỉ xét cánh là tuyến dài | `short_mm` 300 mm |
| Bậc 2 | góc quay giữa hai cánh ≤ `straight_deg`: thẳng; trong `elbow_tol_deg` quanh 45° → **co 45°**, quanh 90° → **co 90°**; còn lại **co góc khác** (ghi góc). Co đặt ở giao điểm hai đường kéo dài | `straight_deg` 8°, `elbow_tol_deg` 12° |
| Lơi | hai cánh thẳng hàng nhưng tim lệch nhau hơn `node_pt` qua một đoạn nối ngắn đã gộp: **hai co** theo góc của đoạn chéo (lơi chữ S) | — |
| Côn | bậc 2, hai cỡ **đã đọc được** khác nhau: một **côn** (co khác cỡ ra cả co lẫn côn); cỡ `chưa gắn cỡ` hay `rộng N` không bịa côn | — |
| Tê | bậc 3: **tê**; khác cỡ là **tê thu**, KHÔNG cộng thêm côn (đổi cỡ tại tê không đếm hai lần). Đặt ở hình chiếu lên ống chính | — |
| Chữ thập | bậc 4: **chữ thập** — hoặc hai tuyến cắt nhau vẽ chạm (không phân biệt được bằng hình học): ghi "cần soi", **không vào BOQ** | — |
| Nhiều nhánh | bậc ≥ 5: **nút nhiều nhánh** (phễu thu gom nhiều ống, ống vẽ chồng): ghi "cần soi", không vào BOQ | — |
| Ống mềm | tuyến trên lớp trúng `flex.layer_rx` (mỗi mạng một ống, không dự vào nút phụ kiện); và **GIẢ ĐỊNH**: đoạn ống gió cụt dài ≤ `flex.max_m`, đầu cụt cách miệng gió đã đếm ≤ `flex.reach_pt` — ghi `assumed: true`, tách riêng | `FLEX|ONG[-_ ]?MEM`, 3 m, 30 pt |
| Bảo ôn | luật `insulation[]`: hệ, loại, (lớp), độ dày. Mét luôn đo; m² mặt trần từ đường kính ngoài (`pipe_od_mm`, ISO 4200) hay chu vi ống gió; m² mặt ngoài chỉ khi có độ dày. Thiếu cỡ, thiếu độ dày → `null` kèm lý do | mặc định độ dày `null` |
| Ống đứng | số trục theo nhãn đã đếm (mục `Ống đứng · …`); mét = số trục × `riser.floor_height_mm` × số tầng, chỉ khi profile cho chiều cao | mặc định `null` → chưa đo |
| Số tầng | `floors.by_sheet[khoá]` → `floors.from_levels` (đọc cột levels: `12-20 & 22-24` = 12) → `floors.default` | mặc định 1, `from_levels` tắt |

Vì sao có luật co rút: trên tờ thật 68–72 % số tuyến là đoạn dưới 3 pt (chữ của kiểu nét `CHWR` chạy dọc ống, ký hiệu vẽ trên lớp ống, cung tròn vẽ nhiều đoạn). Xét từng đoạn thì `M-10120-ZNA` ra 344 "co góc khác", 348 "chữ thập", 123 "nút nhiều nhánh"; sau co rút còn 46 · 13 · 12 và R-10113 giữ nguyên số tê, co. Giá phải trả: đoạn nối thật ngắn hơn 300 mm giữa hai phụ kiện bị gộp, co trước một tê sát nó mất một.

## 2. Kết quả ghi ở đâu, truy nguồn thế nào

- `tuyen/<bộ>/<khoá>.json › phu_kien`: `items[]` từng phụ kiện `{id, kind, cls, flow, layer, size, size2, angle, x, y, runs, note}` — `x, y` là điểm PDF trên trang, `runs` là chỉ số các tuyến liên quan trong cùng tệp (kể cả đoạn ngắn đã gộp); `flex.items[]`, `insulation[]`, `risers[]`, `floors`, `by_kind`, `params`.
- `quantity.json` (khoá mới, khoá cũ không đổi): `fittings` = `{fittings, flex, insulation, risers, floors}` mỗi bảng có cột một tầng `old, new, paired_old, paired_new` và cột đã nhân tầng `*_x`; `fittings_params`; `fittings_sheets` (số từng loại theo tờ). Chạy `--only` thì `quantity-rieng.json` có thêm `fittings_items`.
- `boq_so_bo.json`: dòng `BoqRowDto` với `typeOfItem` = `PIPE FITTING` (menu 10) · `DUCT FITTING` (4) · `CABLE TRAY FITTING` (2), `quantity` là số MỘT tầng, remark ghi tờ, "suy từ mạng tuyến đã đo" và `× n tầng = …`. Chữ thập, nút nhiều nhánh, ống mềm, bảo ôn, ống đứng không thành dòng BOQ (không có sheet trong `BoqMenuCatalog.cs` hoặc cần soi).
- `khoi-luong.html`: bảng "Phụ kiện, cái", "Ống mềm", "Bảo ôn" (ô `chưa đo` là chưa đo, không phải 0); bấm một dòng mở tờ ở thẻ Phụ kiện. `tuyen/<khoá>.html`: thẻ **Phụ kiện** — bảng theo loại · cỡ, ô vuông màu trên bản vẽ, bấm để chọn các tuyến liên quan, xuất CSV. `tuyen/<khoá>.pdf`: mỗi phụ kiện một chú thích Square, mỗi loại một lớp bật tắt.
- `thay-doi.xlsx`: sheet `PHU_KIEN`, `ONG_MEM_BAO_ON`. `bao-cao.html`: một dòng tóm tắt trong đoạn khối lượng.

## 3. Số đo

Tờ thật (tuyến của bộ mới, `short_mm` 300, các ngưỡng mặc định; bảo ôn chạy với độ dày thử 25 / 13 / 13 / 25 mm):

| Tờ | Tuyến | giây | co 45° | co 90° | co khác | côn | tê | tê thu | chữ thập | nhiều nhánh | bảo ôn m |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `R-10113-ZNA` chữa cháy | 184 | 0,1 | 0 | 17 | 0 | 11 | 11 | 38 | 3 | 0 | — |
| `P-10124-ZNA` thoát nước | 194 | 0,0 | 29 | 1 | 3 | 12 | 17 | 5 | 0 | 0 | — |
| `M-10120-ZNA` HVAC | 1.973 | 0,6 | 0 | 26 | 46 | 14 | 17 | 4 | 13 | 12 | 294,8 (7 cỡ chưa đo m²) |
| `M-10112-ZNA` HVAC | 870 | 0,1 | 0 | 20 | 18 | 11 | 4 | 11 | 24 | 12 | 119,2 |
| `E-10205-ZNA` thang máng | 69 | 0,0 | 0 | 5 | 5 | 2 | 9 | 1 | 6 | 8 | — |
| `P-10126.1-ZNA` thoát nước (tờ nặng nhất) | 4.679 | 1,4 | 7 | 3 | 51 | 39 | 31 | 12 | 92 | 132 | — |

Soi ảnh (`C:\dev\tmp-lpspec\kl07\anh\`): R-10113 tê tại mọi chỗ rẽ nhánh, co tại góc, 3 chữ thập là nhánh cắt ngang ống chính vẽ chạm. P-10124 "co góc khác" là ống thoát vẽ xiên 30–60° (góc ghi kèm). M-10120 "chữ thập" phần lớn là ống gió cắt qua ống gió đứng vẽ chạm; "nút nhiều nhánh" ở P-10126.1 là phễu thu gom nhiều ống. **Chưa có mốc độc lập trên bản vẽ thật** (DWG không có khối phụ kiện; lớp `FITTNG` của DWG là nét, không phải khối): số trên chỉ là chỉ báo, phải soi bằng thẻ Phụ kiện trước khi dùng.

Hồ sơ mẫu (`kl07-mau`, chạy trọn chuỗi 3 tiến trình): bước `khoi-luong` 0,9 s cho 24 tờ; `P-105` 15 → 16 tê thu DN80/DN50 giữa bộ cũ và mới, không co, không côn; không có lớp ống mềm, không hệ bảo ôn, không nhãn ống đứng.

Cổng `cong/gauntlet_phu_kien.py --n 40` (24/12/2026, 4 s): F1 40/40 ca dựng sẵn đúng từng loại (mỗi ca 3–6 tê trên ống chính liền hoặc bị cắt, co 45°/90° lệch tới 3°, cung tròn ba đoạn, khe co, lơi, gãy 4°, côn, chữ thập, hệ khác, ống gió hai mép, chữ của kiểu nét và ký hiệu tí hon, xoay ngẫu nhiên 0–90°); F2 40/40 ống mềm, bảo ôn (10 m DN50, dày 25 → 3,46 m²), ống đứng (2 trục × 3,3 m × 3 tầng), nhân tầng; F3 8/8 lỗi cấy bị bắt (bỏ ngưỡng thẳng 33/40, dung sai co 1° 40/40, không gộp đoạn ngắn 40/40, không nối khe 29/40, bỏ bề rộng ống gió 40/40, đổi cỡ tại tê đếm hai lần 40/40, bỏ nhân tầng 40/40, bỏ độ dày bảo ôn 40/40); F4 bất biến trên 10 tờ thật.

## 4. Giới hạn, nói kèm mỗi khi đưa số

- Chữ thập và hai tuyến cắt nhau vẽ chạm không phân biệt được; ống cắt nhau mà vẽ có khe ngắt (quy ước "ống dưới đứt nét") thì không thành nút. Nút nhiều nhánh cần soi.
- Co chỉ nhận khi hai tuyến gặp nhau trong mạng đã đo: co ở chỗ ống đi lên đứng (một đầu cụt) không đếm được; mét ống đứng chỉ có khi profile cho chiều cao tầng.
- Đoạn nối ngắn hơn `short_mm` giữa hai phụ kiện bị gộp vào một nút (mất một co). Kiểu nét có chữ dọc ống làm mạng đứt quãng: khe dài hơn `gap_pt` thành hai đầu cụt.
- Ống mềm nối miệng gió là GIẢ ĐỊNH: bản vẽ của hồ sơ thật không vẽ ống mềm; chỉ đếm khi có nhãn miệng gió đã đếm ở gần đoạn cụt ngắn.
- Bảo ôn: luật hệ nào có bảo ôn và độ dày phải lấy từ spec dự án, điền vào `fittings.insulation` của hồ sơ dự án; mặc định độ dày `null` nên m² mặt ngoài là **chưa đo**. Hệ ống gió cấp nhận theo mẫu tên lớp `-S-DUCT|-F-DUCT|SAD|FAD|SUPPLY|FRESH` — đoán theo cách đặt tên lớp của hồ sơ thật, dự án khác phải xem lại.
- Van ống nước không ghi nhãn: chưa đếm được (mục 5). Thiết bị vệ sinh: đếm theo hình, chưa tự gọi tên (mục 5).

## 5. Ký hiệu theo hình và cụm vẽ chính (KL-09, KL-10, 24/12/2026)

**Đếm ký hiệu theo hình** (`core/lpspec/symbols.py`, cấu hình `quantity.symbols` trong `profiles/tokens.json`). Dùng lại lõi nhận diện hình của `electrical.py` (`read_strokes`, `clusters`, `_shape_groups`, `shape_gap`, `read_legend`, `_templates`, `_best`), không có lõi thứ hai. Năm bước: lấy nét trên lớp của họ ký hiệu và bỏ nét to hơn cỡ ký hiệu lớn nhất; gom nét chạm nhau thành cụm, giữ cụm có cỡ thật trong khoảng khai báo, bỏ cụm có chữ ngắn bên trong (bóng trục, thẻ); gom cụm cùng hình thành nhóm và gộp nhóm sát nhau; so với bảng ký hiệu của bộ môn để lấy tên, không khớp thì ghi "chưa có tên · nhóm Hn (≈cỡ mm)"; họ nằm trên ống thì chỉ tính cụm có tâm trên đoạn ống đã đo. Kết quả vào cùng cấu trúc đếm `dem` của từng tờ, thêm khoá `hinh` để truy nguồn. Mục chưa có tên không vào dòng BOQ.

| Phép đo | Kết quả |
|---|---|
| Hồ sơ mẫu, tờ P-105 và P-106, bộ cũ và bộ mới, so với khối trong DXF (LAVABO 8, WC-BET 8 mỗi tờ) | 8 và 8 ở cả bốn tờ; 5 bóng trục không bị đếm |
| Hồ sơ cơ điện thật, một tờ thoát nước tầng nhà hàng, so với khối của xref kiến trúc chiếu qua khung nhìn DWG | xí 6/6, lavabo 7/7, tiểu nam 2/2 trong 8 pt |
| Cùng tờ đó, hình lặp lại khác trên cùng lớp | 20 hình (6, 12 và 2 cái) là đồ đạc, mang tên "chưa có tên" |
| Van trên ống nước không ghi mã, một tờ cấp nước thật | DWG có 18 van; nét PDF của cụm van dính thành một cụm, lõi không tách được: họ này **tắt** theo mặc định |
| Chữa cháy | không có mốc khối (tệp DWG vượt ngân sách bộ nhớ của công cụ đọc): **chưa đo** |
| Cổng `cong/gauntlet_dem_ky_hieu.py` | XANH 15 s; 5 lỗi cấy của KL-09 và 2 của KL-10 đều bị bắt (phiên gốc chạy lại 17:05 ngày 24/12) |

Giới hạn: ngưỡng gộp nhóm chọn từ một tờ thật và hồ sơ mẫu; lớp của họ thiết bị vệ sinh (`^(KT-Others|)$`) là của hồ sơ đã thử, dự án khác khai trong hồ sơ dự án; tên nhóm theo cỡ nên hai bản lệch cỡ qua mốc 50 mm sẽ khác tên; nhánh đặt tên theo bảng ký hiệu chưa có dữ liệu thật đi qua (bảng ký hiệu cấp thoát nước của hồ sơ thật viết bằng chữ SHX, `read_legend` không đọc được); ký hiệu vẽ bằng mảng tô bị bỏ; chỉ số trang BOQ `PLUMBING FIXTURES = 12` suy từ thứ tự khai báo, chưa chạy công cụ BOQ để xác nhận.

**Cụm vẽ chính** (`quantity.main_cluster_flags`, khoá `quantity.main_cluster.on`). Tuyến và ký hiệu nằm ngoài cụm vẽ chính của tờ (nét mẫu và ký hiệu mẫu trong bảng chú thích của bản thiết kế) mang cờ `ngoai_cum`: không cộng vào mét và số đếm, vẫn có trong tệp tuyến và vẽ mờ trên trang. Dùng đúng luật `mep_shop.main_cluster` của bộ shop (ô 8.000 mm, giữ cụm từ 10 % cụm nặng nhất). Ba tờ chữa cháy thật: 640,07 thành 635,74 m; 324,79 thành 320,29 m; 343,95 thành 339,13 m; mỗi tờ 2 ký hiệu đầu phun mẫu ra ngoài. Hồ sơ mẫu không đổi số.

Luật chỉ áp cho nhóm tờ kê ở `quantity.main_cluster.groups` (mặc định chữa cháy và cấp thoát nước). Bản đầu áp cho mọi bộ môn; phiên gốc chạy lại cả hồ sơ cơ điện thật thì tổng mét bộ mới giảm 0,97 %, trong đó có ống thật: một tờ điều hoà mất 30,5 m ống gas của mặt bằng phụ vẽ cạnh mặt bằng chính, một tờ điện mất đoạn máng cáp 10,2 m ngay trong nhà (hệ thưa, cụm nhẹ hơn 10 % cụm nặng nhất). Sau khi thu hẹp, chạy lại cả hồ sơ: chỉ chữa cháy đổi (bộ mới 5.322,7 thành 5.254,8 m, bớt 67,9 m ở 15 tờ, mỗi tờ 2 ký hiệu đầu phun mẫu; đầu phun 2.096 thành 2.066) và cấp nước của bộ cũ (bớt 52,6 m ở hai tờ, **chưa soi hình hai tờ này**); điều hoà, điện, điện nhẹ về đúng số cũ. Tờ cấp thoát nước bộ mới: 0 m, 144 nhãn ống đứng nằm trong bảng chú thích (đã soi một tờ). Tắt hẳn bằng `quantity.main_cluster.on: false`.
