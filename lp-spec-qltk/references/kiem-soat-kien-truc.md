# Kiểm soát thiết kế kiến trúc (bước `kien-truc`)

Người đọc: người sửa lõi và agent gọi lõi. Số đo ngày 23/12/2026 trên một hồ sơ kiến trúc thật, một khối nhà: bản cũ 76 trang, bản mới 69 trang, mỗi bản là một PDF gộp; số đo về điểm chỉ có nét và mây điều chỉnh của thiết kế ngày 25/12/2026 ở mục 5b. Chỗ chưa đo ghi **chưa đo**.

Việc: so hai lần phát hành hồ sơ kiến trúc theo năm nội dung, đúng thứ tự này ở mọi sản phẩm.

| Mục | Nội dung | Tờ nào thuộc mục (theo tên bản vẽ, `sheet_topic`) |
|---|---|---|
| 1 | Mặt bằng, mặt đứng, mặt cắt | tờ không thuộc mục khác |
| 2 | Cấu tạo sàn, tường, trần | tên có HOÀN THIỆN, TRẦN, CẤU TẠO, LÁT GẠCH |
| 3 | Chi tiết vệ sinh, thang bộ, thang máy | tên có WC, VỆ SINH, LOCKER, THANG |
| 4 | Định vị cửa, ký hiệu cửa, vách kính | tên có ĐỊNH VỊ CỬA, CỬA, VÁCH KÍNH |
| 5 | Vị trí và chi tiết chống thấm | tên có CHỐNG THẤM |

Từng điểm được xếp lại theo vật (`topic_of`): ký hiệu cửa, vách, lam trên mặt bằng vào mục 4; ký hiệu cấu tạo, thẻ hoàn thiện, ghi chú vật liệu vào mục 2. Riêng tờ mục 3 và 5 giữ nguyên theo tờ.

## 1. Pipeline

```
 kiem-ke      extract · titleblock · numbering · inventory     tách trang PDF gộp, đọc chữ, đọc SỐ BẢN VẼ trong khung tên
    v
 so-sanh      match · diff                                     ghép cặp theo số bản vẽ, xếp số tự nhiên (0151 -> 1808)
    v
 kien-truc    arch                                             năm giải thuật ở mục 3, mỗi tờ một tiến trình
    |-> scripts/xuat_kien_truc.py                              Excel + trang báo cáo, đọc thêm nhan-xet.json nếu có
    v
 du-lieu      dataset                                          bốn bảng arch_* trong SQLite, JSONL, Parquet
    v
 bao-cao      report                                           liên kết "Kiến trúc" ở đầu báo cáo chung
```

Bước tự chạy trong `chay`; hồ sơ không có tờ kiến trúc thì ghi BỎ QUA. Chạy lại một mình:

```powershell
& $lp --job <tên> kien-truc                      # cả hồ sơ
& $lp --job <tên> kien-truc --only 0151 0905     # vài tờ, kết quả gộp vào đúng thứ tự cũ
```

## 2. Dataflow

```
 PDF cũ, PDF mới
   | chữ có toạ độ (kho theo SHA)              | nét vector (fastpdf.segments: lõi Rust, không được thì numpy)
   v                                           v
 objects()  chữ -> VẬT                       geometry()  đoạn thẳng có ở bản này,
   phòng · dòng bảng diện tích · cửa            bản kia không có mực tại chỗ đó
   vách, lam · cao độ · cấu tạo · hoàn thiện    ^
   độ dốc · tham chiếu · kích thước · ghi chú   |
   v                                           |
 axes() + views() -> shifts()  hình dời trên tờ bao nhiêu pt (đo bằng mọi chữ trùng của hình)
   v                                           |
 compare()  ghép theo MÃ, rồi tên, rồi gần nhất |
   |        moved()          thẻ, nhãn đứng riêng dời chỗ: ghi "dời", không ghi bỏ rồi thêm
   |        _moved_blocks()  khối chữ cùng dời   |
   |        _mirrored()      hình lật gương      |
   |        _resplit()       ghi chú tách, nối   |
   |        đếm mỗi chữ trên CẢ TỜ: bỏ, thêm hay chỉ dời chỗ
   +-----------------> points() <--------------+
                gom mây, đánh số trên xuống, trái sang phải: 0151-01, 0151-02 …
                chỗ nhỏ (một hai chữ, kích thước): 0151-n01, 0151-n02 …
                chỗ chỉ là nét vẽ lại, dải kích thước vẽ lại, chữ dời chỗ: đánh số tiếp sau, KHÔNG khoanh
                         |
     +-------------------+--------------------+---------------------+
     v                   v                    v                     v
  draw()            quantities()           checks()            kien-truc.json
  PDF cũ | mới      đếm bộ cửa theo        điều cần hỏi             |
  mây + ghi chú     tầng, ký hiệu,         thiết kế                 +-> xuat_kien_truc.py -> .xlsx, .html
  HAI bên           chống cháy, cách âm                             +-> dataset arch_*    -> SQLite, REST, MCP
```

Chỗ nhỏ có nội dung thiết kế (kích thước đổi, thêm, bớt; một hai chữ đổi) có mây, nhãn và ghi chú ở cả hai bên như điểm chính, chỉ khác chữ `n` trong mã. Chỗ nhỏ chỉ là nét vẽ lại, dải kích thước vẽ lại hoặc chữ dời chỗ (`quiet`) thì không khoanh trên PDF: nó vẫn có mã `n…`, vị trí, chữ cũ, chữ mới ở bảng CHO_NHO (cột "Trên PDF" ghi "không khoanh"), ở thẻ "Nét vẽ lại, chữ dời chỗ" của trang báo cáo (bấm dòng thì phóng tới chỗ đó) và trong `small_items` với `cloud: false`. Chủ dự án yêu cầu ngày 24/12/2026: bản kiểm soát tập trung vào thay đổi thiết kế, bỏ phần thừa về nét vẽ. Muốn khoanh hết như trước: `"arch": {"quiet_small": false}` trong hồ sơ dự án.

Mã điểm `<số tờ>-<nn>` là khoá chung: số trong mây ở bên cũ, bên mới, hai cột ghi chú dưới bản vẽ, Excel, trang báo cáo và bảng `arch_points` đều dùng cùng một mã.

**Điểm chỉ có nét (`type == "net"`, từ 25/12/2026).** Chủ dự án chốt: giữ khoanh mây nhưng bớt rối, và mỗi điểm phải nói được thay đổi thiết kế thật là gì, ở đâu. Sau khi gom điểm, `_describe_net` gọi tên VIỆC cho từng điểm chỉ có nét (khoá `what`, tên tiếng Việt ở `arch.WHAT_VI`), theo thứ tự luật:

| `what` | Luật (tất định, không mô hình) | Trên PDF |
|---|---|---|
| `dai_kich_thuoc` | dải kích thước vẽ lại (luật cũ `strip_of_dims`) | không khoanh |
| `dau_tk` | nhóm chỉ còn nét của dấu điều chỉnh (tam giác, mây) của thiết kế | không khoanh |
| `doi_cho` | tập nét cũ trùng tập nét mới sau MỘT phép tịnh tiến (`_same_shape`: từng nét có đúng một nét đối ứng sai 1,5 pt, không thừa không thiếu, từ 3 nét và 2 hướng, dời từ 2 pt) | không khoanh, vẫn ở bảng với độ dời |
| `duong_dong` | từ 60 % chiều dài là đường dóng của ghi chú (`_leaders`: một đầu chạm khung chữ, đầu kia đi xa ≥ 15 pt), nhóm ≤ 8 nét | khoanh, nhãn "dóng ghi chú …" |
| `gach_cheo` | tờ hoàn thiện, chống thấm: mảng gạch chéo thêm hoặc bớt (luật cũ), kèm diện tích thật từ khung các cụm | khoanh |
| `day` | mảng nét song song: tô kín (≥ 8 hàng, khe ≤ 3 pt, không cần đều) hoặc dãy cách đều (≥ 4 hàng, khe lệch < 15 %) — hatch lớp tường cắt, lan can, bậc | khoanh, ghi rộng × cao thật |
| `tuong` | cặp nét song song cách nhau 50–600 mm THẬT, chồng nhau ≥ 50 % (`_walls`), chiếm ≥ 50 % chiều dài | khoanh, ghi khoảng cách hai nét và chiều dài thật. Nhãn cạnh mây ghi "nét đôi 110 ≈ 4,7 m", KHÔNG ghi "tường": soi 8 ảnh thì 3 chỗ là rãnh thu nước, chi tiết cột, chiếu nghỉ; ghi chú đầy đủ mới nêu "dạng tường, vách, rãnh, bệ" |
| `net` | còn lại: số nét, hướng, tổng dài thật | khoanh |

Nét đậm trong PDF hay là nhiều nét mảnh chồng lên nhau (một nét 26 pt vẽ 33 lần trong hộp cao 0,1 pt): `_dedupe` gộp nét cùng đường trước khi đếm và đo. Kích thước thật = chiều dài trên giấy × mẫu số tỉ lệ của HÌNH chứa điểm (`scale_in` đọc dòng "TỈ LỆ/SCALE: 1 : 100" dưới tên hình; `scale_by_axes` đo lại từ khoảng cách hai trục kề nhau và con số kích thước giữa chúng, chỉ tin khi ≥ 3 cặp và ≥ 60 % đồng thuận; số đo thắng chữ khi hai bên lệch). Điểm ngoài vùng lưới trục và ngoài hình có tỉ lệ (bảng chú thích) chỉ ghi mm trên giấy kèm lý do. Vị trí (`where`) = tên hình · trục · phòng, cửa, vách, ký hiệu chi tiết gần nhất, không có thì ghi chú gần nhất. Nhãn cạnh mây (`say`, `say_old`) là MỘT dòng ngắn: "thêm tường ≈ 5,9 m", "△2 · thêm nét ≈ 920 mm", "dời ≈ 700 mm chéo"; chi tiết ở ghi chú và bảng. Điểm hỗn hợp (chữ + nét) giữ nguyên loại và số, chỉ dòng "Hình vẽ: N nét … mm trên giấy" đổi thành "Nét vẽ: …" có kích thước thật.

**Mây điều chỉnh do thiết kế tự khoanh** (`rev_clouds`). Trong PDF in từ CAD mây không còn là nét cong: cả hồ sơ đo được 0 mục `c`, mỗi vỏ sò là một đường gấp khúc 5–8 đoạn 2–3,4 pt rẽ cùng chiều 17–30° mỗi đỉnh. Lõi nhận cung (`_arcs`: đường 4–16 đoạn 0,8–9 pt, rẽ cùng chiều 8–60°, cả cung 50–230°), nối cung theo đầu mút (0,8 pt) và đòi ở ≥ 80 % chỗ nối hướng đi gãy ngược ≥ 60° (cusp); đường cong trơn chia khúc, vòng tròn ghép cung, đa giác đều không có chỗ gãy nên không phải mây. Số lần điều chỉnh đọc từ chữ số trong tam giác (`_triangles`: ba đoạn nối kín quanh chữ số), gán cho mây bằng chấm tròn ở chân tam giác (`_dots`, chấm nằm trên đường mây); tam giác không thuộc mây nào mà bên phải có "ĐIỀU CHỈNH / UPDATED" là bảng chú thích (`rev_legend`). Nét của mây và tam giác KHÔNG bị loại khỏi phép gom (loại thì vỡ thành phần liên thông, đổi số điểm và mã điểm của tờ) mà được gắn cờ và không được mô tả là thay đổi. Điểm nằm trong mây ghi đầu ghi chú "Thiết kế khoanh mây điều chỉnh lần N" và nhãn mang "△N"; mây trùm cả hình (≥ 25 % vùng vẽ) chỉ nói một lần ở đầu tờ. Mây ở bản mới mà không điểm nào (chính hoặc nhỏ) phủ lên thì thành dòng "Mây điều chỉnh chưa có điểm" trong `checks` (bảng CAN_HOI_THIET_KE, trang báo cáo bấm phóng tới được), ghi rõ mây mới hay đã có ở bản cũ cùng chỗ. Ngưỡng ở khoá `arch.rev_cloud`, `arch.wall_mm`, `arch.moved` của `profiles/tokens.json`.

## 3. Giải thuật (`core/lpspec/arch.py`)

| Hàm | Cốt lõi | Hằng số |
|---|---|---|
| `objects` | Nối chữ xuống dòng thành câu trước, rồi mới nhận vật theo mẫu `RX`. Mẫu ghi đè được trong hồ sơ dự án, khoá `arch`. | mẫu ở đầu tệp |
| `axes` | Trục nhà = cùng một tên đứng ở hai đầu đối diện của bản vẽ, và bóng trục đứng thành hàng. Số trong bóng chi tiết (`CT8`, `SB6`) bị loại. | 4 bóng |
| `views`, `view_of` | Mỗi hình trên tờ có tên nằm trên dòng TỈ LỆ. Vật thuộc hình có tên ở hàng dưới gần nhất và bắt đầu gần nhất về bên trái; tên lệch nhau dưới 6 % chiều cao tờ tính là cùng hàng. | 70 pt hoặc 6 % |
| `shifts` | Độ dời của từng hình: thử vectơ của chính tên hình trước (cần 5 chữ khác nhau dời theo), rồi các vectơ nhiều phiếu nhất (cần 8 chữ, và phần đứng yên phải dưới 20 %). Hình có phần đứng yên thì chỉ lấy khung của phần đã dời. Mọi so sánh dùng toạ độ bản MỚI; khung bên cũ trừ lại vectơ đó. | 5 · 8 chữ · 3 pt |
| `_apart` | Dò tiếp vùng dời khác với cả hình: từ 8 chữ khác nhau, trải ≥ 80 pt hai chiều, giải thích ≥ 60 % chữ trong vùng. Vùng chiếm quá nửa hình thì thay độ dời của hình đó. | 8 chữ · 80 pt · 60 % |
| `compare` | Phòng ghép theo mã, rồi tên trùng, rồi gần nhất. Vật khác ghép cùng loại trong bán kính `NEAR`. | 13 đến 70 pt tuỳ loại |
| `bare_tags` | Thẻ phòng bản mới bỏ mã và diện tích nhưng còn tên thì vẫn là phòng đó: khớp tên trên 0,88 trong 95 pt, vẫn so cao độ và cấu tạo. Không có bước này, một tờ đổi kiểu thẻ sẽ báo "bỏ" rồi "thêm" mọi phòng. | 0,88 · 95 pt |
| `bilingual` | Ghi chú song ngữ: số mm ở dòng tiếng Việt khác dòng tiếng Anh thì báo ở `checks`, không tự chọn bên nào đúng. | |
| `_mirrored` | Chữ cùng cao độ, tổng hoành độ hai bản không đổi thì hình được vẽ lật trái phải. Cần 12 chữ, 8 nội dung khác nhau, trải rộng cả hai chiều 80 pt. Nét cũng được so qua phép lật đó. | 12 · 8 · 80 pt |
| `_stay` | Chữ vắng ở một chỗ mà số lần ghi trên cả tờ không giảm thì là "dời chỗ", không ghi "Bỏ". Có giảm thì ghi kèm số: "Bỏ: RL.A-04 (cả tờ 6→3)". | |
| `_course`, `geometry` | Đoạn thẳng dài hơn 6 pt mà ít nhất 60 % mẫu không còn ở bản kia; một vùng cần 45 pt nét. "Còn" nghĩa là gần đó có nét **cùng hướng** (±15°), hoặc mực phủ từ 90 % đoạn. Chỉ xét "có mực" thì lưới gạch chéo dày che mất nét mới. Bỏ nét cong và gạch chéo, **trừ tờ hoàn thiện và chống thấm** (`HATCH`, mục 2 và 5): ở đó gạch chéo chính là nội dung. | `SEG_MIN` · `SEG_KEEP` · `GEO_MIN` · `HATCH` |
| `points` | Gom rộng dần cho tới khi một tờ còn tối đa 32 điểm; chuỗi kích thước chỉ dời chỗ thì bỏ; bảng diện tích là một điểm. Mỗi điểm tối đa 12 dòng ghi chú. Chỗ chỉ lệch một hai kích thước hoặc nét ngắn mang mã `n…`, ghi vào `small_items` và bảng CHO_NHO. Trong đó chỗ mà mọi mục đều là nét, chữ dời chỗ (`move`) hoặc chữ còn đủ số lần trên tờ (`_stay`) mang cờ `quiet`: đánh số sau các chỗ nhỏ khác và không vẽ mây (`quiet_small`). | `POINTS_MAX` · `LINES_MAX` |
| `_split_cloud` | Một mây lớn hơn 2,5 % tờ thì tách theo từng cụm vật; cùng một số điểm, mây sau chỉ mang số. | 2,5 % · 12 mây |
| `_tag`, `_beside`, `_strokes` | Nhãn cạnh mây luôn gọi tên vật: "đã bỏ: FFL +4.980", "chưa có: D01a". Điểm chỉ có nét dùng nhãn ngắn `say` của `_describe_net` (việc + kích thước thật); `_strokes` chỉ còn dùng cho dải kích thước. | 120 pt |
| `rev_clouds` (`_arcs`, `_triangles`, `_dots`, `_skip_mask`) | Mây điều chỉnh của thiết kế: chuỗi cung vỏ sò có chỗ gãy, tam giác số gán qua chấm tròn, bảng chú thích; nét của chúng gắn cờ `tk`, không mô tả là thay đổi. | `arch.rev_cloud` |
| `_describe_net` (`_dedupe`, `_same_shape`, `_leaders`, `_series`, `_walls`, `_where`, `_cloud_at`, `_size_vi`) | Việc, kích thước thật, vị trí, mây của từng điểm chỉ có nét; thứ tự luật ở bảng trên. Gọi với `ctx` của `points()`; không có `ctx` (ca thử cũ) thì giữ nguyên hành vi trước. | `arch.wall_mm` 50–600 mm · `arch.moved` 3 nét, 1,5 pt |
| `scale_in`, `scale_by_axes` | Mẫu số tỉ lệ của hình từ dòng tỉ lệ (chỉ nhận giá trị trong bảng tỉ lệ chuẩn) và đo lại từ lưới trục (≥ 3 cặp, ≥ 60 % đồng thuận, sai < 6 % so với tỉ lệ chuẩn). | `SCALES` |
| `_place`, `_spot` | Vị trí theo trục, không có trục thì theo tên hình, không có cả hai thì theo vùng của tờ ("phía trên bên trái tờ"). | |
| `_resplit`, `runs_on` | Ghi chú tách nối dòng, nét đứt lệch pha, khung nhãn nhích theo chữ: không tính là thay đổi. | |
| `draw` | Một trang cũ và mới. Bản vector đầy đủ `<khoá>.pdf`; tờ nặng hơn 3 MB có thêm `<khoá>.nhe.pdf` nền ảnh 170 DPI 12 màu để tập gộp nhẹ, mây và chữ vẫn là chú thích sửa được. | `LIGHT` |
| `quantities` | Mỗi ký hiệu cửa trên tờ định vị cửa là một bộ. Không có tờ đó thì đếm trên mặt bằng. | |
| `checks` | Tham chiếu tới tờ không còn, trùng mã phòng, bảng và thẻ phòng lệch nhau, thẻ phòng rút gọn, tiếng Việt lệch tiếng Anh, chữ bỏ dở (`???`, `+?`). Chỉ xét bản mới. | |

### Lõi nhanh (`core/lpspec/fastpdf.py`, `native/lpfast`)

| Phần | Cách làm |
|---|---|
| Đọc nét | `segments` đọc thẳng luồng lệnh vẽ của trang bằng `lpfast.dll` (Rust, không thư viện ngoài). Trang có khối Form, lớp đang tắt, màu lạ hoặc bị xoay thì lõi Rust từ chối và chuyển sang numpy; kết quả hai đường như nhau. Đặt `LPSPEC_NO_NATIVE=1` để ép đường numpy. |
| Dựng ảnh | Một `DisplayList` dùng chung cho ảnh soi nét và ảnh nền của tập gộp. |
| Bảng màu ảnh nền | `fastpdf.quantize` gọi `lp_quantize` của `lpfast.dll`: gom màu về lưới 5 bit mỗi kênh, cắt hộp theo sai số lớn nhất, gán điểm ảnh qua bảng tra. 0,08 đến 0,11 s mỗi ảnh A1 ở 170 DPI (Pillow 0,83 đến 1,16 s), sai số nhỏ hơn. Không có dll thì dùng Pillow. |
| Ghép trang | `show_page` ghi lại luồng lệnh vẽ bằng nén Flate chia khúc bốn luồng (cách của pigz) thay cho nén lại cả trang ở mức cao nhất. |
| Lập lịch | Tờ nặng nộp trước, kết quả vẫn trả theo thứ tự số bản vẽ. |
| Chữ tìm được | `searchable` sửa bảng chữ của phông trước khi lưu: không có bước này thì dấu gạch trong `0151-01` là gạch mềm, Ctrl+F không ra. |

Dựng lại dll: `cargo build --release --offline` trong `native/lpfast`, chép `lpfast.dll` vào `core/lpspec/native/`, rồi chạy `cong/gauntlet_loi_nhanh.py`.

### Bước khác làm gì với tờ kiến trúc

Một hồ sơ chỉ có **một cách đếm điểm**. Tờ nhóm Kiến trúc đi như sau trong chuỗi `chay`:

| Bước | Với tờ kiến trúc |
|---|---|
| `thiet-bi`, `khoi-luong` | bỏ qua: RCP là mặt bằng trần, không phải mã tủ; nét kiến trúc không phải ống |
| `tuyen` | BỎ QUA khi cả hồ sơ không có tờ MEP |
| `hai-ben`, `the`, `may` | không dựng lại tờ đã có trong `pdf_kien_truc/` (gọi `--only` thì vẫn dựng) |
| `du-lieu` | `sheets.n_points` là số điểm của `arch_points`, `pdf_split` trỏ về `pdf_kien_truc/`; bảng `points` không có dòng của tờ đó |
| `bao-cao` | cột PDF hai bên trỏ về `pdf_kien_truc/` |

BỎ QUA không tính là hỏng; mã thoát vẫn là 0. Hồ sơ lẫn kiến trúc và MEP thì mỗi tờ đi theo nhóm của nó.

## 4. Sản phẩm trong thư mục job

| Tệp | Nội dung |
|---|---|
| `kiem-soat-kien-truc.html` | Trang báo cáo: năm nội dung, rồi cửa, vách và lam, phòng, cần hỏi thiết kế, danh mục |
| `kiem-soat-kien-truc.xlsx` | TONG_HOP · NHAN_XET · DANH_MUC · THAY_DOI (cột "Việc" cho điểm chỉ có nét) · CHO_NHO (cột "Việc") · CUA_TONG · CUA_THEO_TANG · CUA_TUNG_BO · VACH_LAM · PHONG · CAN_HOI_THIET_KE (có dòng "Mây điều chỉnh chưa có điểm"). Trang HTML có ô lọc theo việc cạnh ô tìm và nhãn "△ trong mây điều chỉnh của thiết kế" |
| `kiem-soat-thiet-ke.pdf` | Gộp mọi tờ theo số bản vẽ, có mục lục |
| `pdf_kien_truc/<khoá>.pdf` | Từng tờ cũ và mới, nét vector |
| `kien-truc.json` | `sheets[]` (`points[]`, `objects_old`, `objects_new`, `shifts`, `mirrors`, `small_items`, `view_note`, `rev_clouds` {old, new: box, n, no, covered, whole, both, loc}, `rev_triangles`, `rev_legend`, `scale` {views, measured, axes_view}), `doors`, `checks`, `topics`. Điểm và chỗ nhỏ chỉ có nét mang thêm `what`, `say`, `say_old`, `where`, `scale`, `cloud_tk` {no, box, both, whole}, `geo_old`, `geo_new` (nét đã gộp, tối đa 80), `move` và `cloud: false` khi là hình dời chỗ |
| `nhan-xet.json` (người hoặc agent viết, không bắt buộc) | Nhận xét đã đọc bằng mắt, đứng đầu mỗi nội dung |

`nhan-xet.json`: `[{"topic": 1, "sheets": ["0151"], "points": ["0151-11"], "text": "…", "old": "…", "new": "…"}]`. Viết xong chạy `python scripts/xuat_kien_truc.py --job <tên>`; không phải so lại. **Mỗi nhận xét phải trỏ về mã điểm hoặc số tờ có thật**; câu không trỏ được thì không viết.

Bảng dữ liệu: `arch_points`, `arch_doors`, `arch_rooms`, `arch_checks`. Ví dụ: `service.query(job, "arch_points", where={"topic": 5})`, `service.query(job, "arch_doors", where={"side": "new", "fire": "EI-60"})`. `service.sheet(job, khoá)` trả kèm `arch_points`.

## 5. Số đo (hồ sơ kiến trúc thật, 23/12/2026)

| Phép đo | Kết quả |
|---|---|
| Số bản vẽ đọc từ khung tên | 145/145 trang (76 cũ, 69 mới) |
| Tờ sau ghép | 77: 68 cặp, 1 tờ mới, 8 tờ không còn. Hai cặp không có điểm đổi nào |
| Điểm khác nhau | 1.434: mục 1 có 681, mục 2 có 333, mục 3 có 241, mục 4 có 132, mục 5 có 47. Thêm 1.182 chỗ nhỏ ghi ở bảng CHO_NHO. Số này có từ lượt chạy 20:56 ngày 23/12 và giữ nguyên từng tờ sau khi chuyển sang lõi đánh dấu chung ngày 24/12 (so `kien-truc.json` hai lượt: 0 trên 77 tờ đổi số điểm). Lượt 19:44 cùng ngày ra 1.322 điểm và 715 chỗ nhỏ; số 1.310 và 615 từng ghi ở đây là của một lượt trước nữa. Lõi sửa trong tối 23/12 làm số tăng; chưa truy từng sửa đổi ứng với bao nhiêu điểm |
| Chỗ nhỏ sau khi bỏ phần thừa về nét vẽ (24/12/2026, `quiet_small`) | Trong 1.182 chỗ nhỏ: 508 còn khoanh (221 sửa, 139 bỏ, 148 thêm: đều là kích thước hoặc chữ), 674 không khoanh (503 chỉ nét kể cả dải kích thước vẽ lại, 171 chữ dời chỗ). 1.434 điểm chính và số chỗ nhỏ của từng tờ không đổi (0 trên 77 tờ lệch). Cổng `kiem_may_pdf.py`: 66 tờ, hỏng 0; đổi sai cờ của hai chỗ thì cổng đỏ ở cả hai chiều. Chạy lại cả bước 223 s với 2 tiến trình |
| Điều cần hỏi thiết kế | 19 |
| Tờ nhiều điểm nhất | 40 điểm |
| Thời gian bước `kien-truc` | 182 s với 8 tiến trình; tờ nặng nhất 65 s |
| Cả chuỗi từ hai PDF gộp (406 MB và 302 MB) tới báo cáo | 8 phút 18 giây, 0 lỗi; trước khi bỏ các bước dựng trùng là 17 phút 15 giây |
| Liên kết trong hai trang báo cáo | 372, hỏng 0 |
| Số bộ cửa | cũ 182, mới 217. Đếm lại bằng chữ PDF theo một đường riêng: khớp 5/5 tầng ở cả hai bộ |
| PDF gộp | 167 MB; từng tờ vector cộng lại 763 MB |
| Hồi quy hồ sơ MEP sau khi sửa khung tên và ghép cặp | 736/736 tờ cùng số bản vẽ, 541/541 cặp cùng trạng thái |

Kiểm độc lập (một người soát khác, đọc lại PDF gốc, lấy ngẫu nhiên 30 điểm trên 30 tờ, trước lần sửa độ dời cuối):

| Lượt | Có đổi thật | Thừa | Chữ cũ, mới đúng PDF | Bỏ sót tìm thấy |
|---|---|---|---|---|
| 1 | 28/30 | 2 | 5 điểm sai chữ | 5 tờ: 0153, 0253, 0901, 0906, 1502 |
| 2 | 28/30 | 1, và 1 điểm nửa thật nửa thừa | 18/18 điểm có chữ | 1 chỗ trong 10 tờ: 0702, bốn dấu `?` của một ghi chú chưa điền bị xoá ở bản mới |

Hai điểm hỏng của lượt 2 cùng một gốc là đo sai độ dời của hình (tờ 0803, 1807). Đã sửa bằng `shifts` và `_apart` mới: chỉ 10 tờ đổi kết quả, tờ 1804 từ 14 còn 10 điểm, tờ 1807 từ 30 còn 23. Bản sau khi sửa mới soát bằng mắt ở 1804 và 1807, **chưa** lấy mẫu lại 30 điểm.

Chưa đo: tỉ lệ báo thừa và bỏ sót trên toàn hồ sơ (chưa có đáp án người soát cho cả 68 cặp); độ đúng của con số "N nét" (từ 25/12 con số này đếm trên nét đã gộp, xem 5b).

## 5b. Số đo điểm chỉ có nét và mây điều chỉnh (cùng hồ sơ, 25/12/2026)

**Bảng điều chỉnh của thiết kế** (bảng "REVISION NOTES" có cột tam giác số, mỗi hàng một câu nói lần điều chỉnh đó sửa gì). `rev_clouds` nhận bảng khi có từ hai tam giác KHÁC số xếp thành cột và bên phải có chữ; nhận trước khi gán tam giác cho mây, vì bảng thường nằm trong chính một mây. Mỗi hàng lấy dòng trên cùng (câu tiếng Việt), bỏ dòng tiêu đề, cắt chữ ở khoảng hở ngang lớn hơn năm lần cỡ chữ (nhãn trục, khung tên). Bảng một hàng nhận bằng từ khoá. Điểm nằm trong mây đọc được số lần thì ghi chú mở đầu bằng: "Thiết kế khoanh mây điều chỉnh lần N — bảng điều chỉnh ghi: “…”" và mang trường `tk_note`. Đây là tên việc do chính thiết kế ghi, không phải lõi suy ra. Đo lúc 10:03 25/12 (phiên gốc tự chạy trên hồ sơ thật, bước 277 s, 2 tiến trình): 9 tờ có bảng (5 tờ đủ ba lần, 4 tờ một lần); 55 điểm chính in câu của bảng trong ghi chú (9 điểm chỉ có nét, 46 điểm sửa, thêm, bỏ); 7 điểm chỉ có nét khác mang trường `tk_note` nhưng nằm trong mây trùm cả hình nên ghi chú không lặp lại câu đó (số 62 ghi lúc đầu là cộng nhầm hai cách đếm); 106 mây ở bản mới, đọc được số lần 78; 0 trên 77 tờ lệch điểm so với trước việc này; cổng `kiem_net_kien_truc.py --cay-loi` XANH (7/7 lỗi cấy), `kiem_may_pdf.py` XANH. **Hai vật nhận được bằng hình trong nhóm nét thẳng, và thay đổi lặp ở nhiều tờ** (10:22 25/12, phiên gốc soi 30 điểm ngẫu nhiên rồi viết luật). `duong_dai`: phía có nét chỉ gồm 1 hoặc 2 nét, nét dài nhất từ `arch.long_line_m` (15 m thật), phía kia gần như không có nét (dưới 20 %): ghi "Bỏ một đường thẳng dài ≈ 76,6 m thật chạy suốt hình (dạng đường ranh, đường cắt, khung nhìn)"; lõi không biết đó là đường gì. `dau_cheo` (`_cross`): hai đường chéo ngược chiều, dài gần bằng nhau, tâm trùng nhau, kể cả vẽ bằng nét đứt, chỉ có ở một bản: "Bỏ dấu chéo ô trống, rộng … × cao …". `repeats`: điểm chỉ có nét cùng việc, cùng nhãn, cùng chỗ theo trục ở từ hai tờ mang `same_as` (các tờ còn lại); bảng Excel và trang web ghi "cùng thay đổi ở N tờ khác"; ghi chú trong PDF từng tờ không có dòng này vì PDF dựng trước khi gom cả hồ sơ. Đo trên hồ sơ thật: 332 điểm chỉ có nét = nét thẳng 187, nét đôi 82, đường dài 32, mảng tô hoặc dãy 13, đường dóng 11, dấu chéo 3, gạch chéo 3, dời chỗ 1; 52 điểm có `same_as` (ba đường dài 34,9 m, 76,6 m, 76,8 m lặp ở 9, 9 và 4 tờ); 0 trên 77 tờ lệch điểm so với mốc; hai cổng XANH; bộ thử lõi 188/188. Luật dấu chéo còn chặt: ít nhất hai ca thấy bằng mắt (ô thang có dấu chéo ở cả hai bản, đổi khung) không được nhận.

Giới hạn: 28 mây không đọc được số lần thì không gắn được nội dung; bảng chỉ nói chung cho cả lần điều chỉnh, không nói riêng từng mây; 222 trên 332 điểm chỉ có nét vẫn chỉ ghi được "thêm, bỏ, đổi nét" kèm kích thước thật và vị trí, chưa gọi được tên vật.


Chạy lại bước `kien-truc` ở thư mục riêng từ cùng hai thư mục nguồn, so với bản kết quả trước khi sửa (`kien-truc-truoc.json`):

| Phép đo | Kết quả |
|---|---|
| Tờ lệch về mã, loại, khung điểm chính; về mã, loại, cờ khoanh của chỗ nhỏ | 0 trên 77 (1.434 điểm: sửa 743, thêm 158, bỏ 201, net 332; 1.182 chỗ nhỏ, 508 còn khoanh — giữ nguyên) |
| 332 điểm `net` chia theo việc | nét thẳng 222 · cặp nét song song dạng tường 82 · mảng tô kín, dãy cách đều 13 · đường dóng của ghi chú 11 · mảng gạch chéo 3 · hình dời chỗ nguyên dạng 1 (0153-36, không khoanh; thêm 1 chỗ nhỏ 1802-n32) |
| Điểm `net` nằm trong mây điều chỉnh của thiết kế | 31 (24 trong mây nhỏ, 19 đọc được số lần; 11 mây đã có ở bản cũ cùng chỗ) |
| Điểm `net` có việc và vị trí | 332/332; kích thước thật 324, còn 8 chỉ ghi mm trên giấy kèm lý do (1 ở bảng chú thích ngoài hình, 7 ở hình không đọc được dòng tỉ lệ); 0 điểm còn ghi kiểu "Hình vẽ: N nét" |
| 503 chỗ nhỏ chỉ có nét (đều không khoanh như trước) | nét thẳng 355 · dải kích thước 61 · cặp song song 81 · đường dóng 5 · dời chỗ 1 |
| Điểm hỗn hợp (chữ + nét) | 515 điểm có dòng "Hình vẽ: N nét … mm trên giấy" đổi thành "Nét vẽ: …" theo kích thước thật; loại, số và mây của điểm giữ nguyên |
| Mây điều chỉnh của thiết kế | bản mới 106 trên 17 tờ, bản cũ 78; đọc được số lần 78 (lần 3: 42, lần 2: 20, lần 1: 16); tam giác số 113 (mới), 17 (cũ); 5 mây trùm cả hình; 18 mây mới đã có ở bản cũ cùng chỗ |
| Mây bản mới được điểm của lõi phủ | 101/106; 5 chưa phủ (0801–0805, cùng một mây cũ lặp ở 5 tờ chi tiết thang máy) đều thành dòng "Mây điều chỉnh chưa có điểm" |
| Kiểm chéo bằng mắt số mây | 0154: đếm 10, lõi 10 (ảnh `may-0154-moi.png`); 1802: 4/4; 0803: 6/6 |
| Tỉ lệ hình | 35 tờ đo được từ lưới trục, 35/35 khớp dòng tỉ lệ; 33 tờ chỉ có dòng tỉ lệ. Trước khi đòi đồng thuận, tờ 0701 (số bậc thang 1–23 bị nhận làm trục) đo ra 1:200 thay vì 1:50 |
| Soi 8 điểm ngẫu nhiên mỗi loại (hạt giống 16) | trong mây: 8/8 hợp lý · dời chỗ: 2/2 · đường dóng: 6/8 (1 là viền đậm khối hatch chạm chữ kích thước, 1 không kết luận được) · cặp song song dạng tường: 5/8 là tường thật, 3 là rãnh thu nước rộng 200, chi tiết cột, chiếu nghỉ (tên loại vì vậy ghi "dạng tường") |
| Cổng `cong/kiem_net_kien_truc.py` (đọc lại JSON và PDF nguồn qua `fastpdf`, không dùng arch.py; tự dò mây, tam giác; kiểm hình dời chỗ bằng nét đọc lại từ hai trang với cùng định nghĩa "nét" của mục 3: bỏ hướng 24–66° ở tờ không hatch, gộp nét cùng đường — so nét thô thì ký hiệu mặt cắt dời chỗ ở 1802 ra 11 ≠ 7 vì mũi tên tô vẽ bằng số nét khác nhau) | 68 tờ, 835 điểm và chỗ nhỏ chỉ có nét, 106 mây dò lại độc lập khớp 106, hỏng 0; 7/7 lỗi cấy làm cổng đỏ |
| Ca thử dựng dữ liệu tại chỗ (`test_them.py`, 14 ca) + đột biến | 14/14; phá 10 luật trên bản sao, 10/10 làm ca đỏ, bản đối chứng không đỏ |
| Thời gian | tổng theo tờ 490 s (trước 439 s, +12 %); cả bước 248 s với 2 tiến trình |


## 6. Giới hạn, phải nói kèm khi báo số

- Tờ xếp lại hình (số hình trên tờ đổi) có dòng `view_note` ở đầu PDF và trong trang báo cáo. Lõi chưa dò được khung cắt của từng hình, nên ở các tờ đó mây cùng số ở hai bên cùng chỗ trên giấy, chưa chắc cùng một hình. Đọc theo tên hình.
- Khối lượng cửa là **số bộ theo ký hiệu**. Hồ sơ đã thử không có bảng thống kê cửa nên không có kích thước và diện tích cửa.
- Vách kính, lam đếm theo số lần ký hiệu xuất hiện trên tờ, không phải diện tích.
- Điểm chỉ có nét gọi tên VIỆC theo hình học (cặp nét song song dạng tường, mảng tô kín, đường dóng, dời chỗ), không gọi tên VẬT: "dạng tường" đo được 5/8 là tường thật, còn lại là rãnh, cột, chiếu nghỉ; đọc kèm vị trí và ghi chú gần nhất. Muốn gọi đúng tên vật thì mở PDF rồi ghi vào `nhan-xet.json`.
- Hình dời chỗ nguyên dạng không khoanh theo chính sách "dời chỗ không phải thay đổi" như chữ; một ký hiệu (mặt cắt, thiết bị) dời đi cũng thuộc loại này, bảng vẫn ghi độ dời thật để người soát quyết.
- Chữ số trong tam giác điều chỉnh vẫn được so như chữ ("Thêm: Trục, số hiệu 2" ở chỗ nhỏ); chỉ nét của dấu được gắn cờ. Mây điều chỉnh trùm cả hình thì mọi điểm bên trong không nhắc lại.
- Kích thước thật phụ thuộc dòng tỉ lệ dưới tên hình; hình không có dòng đó và ngoài lưới trục thì chỉ có mm trên giấy. Tỉ lệ đo từ trục chỉ dùng để kiểm và chỉ khi đồng thuận.
- Mây điều chỉnh nhận theo chữ ký vỏ sò đã bung thành gấp khúc; hồ sơ in giữ nét cong (có mục `c`) thì chưa đo.
- Bản mới bỏ thẻ hoàn thiện và ghi "xem bản vẽ nội thất" thì lõi chỉ báo "Bỏ hoàn thiện …"; không có nghĩa là lớp hoàn thiện bị cắt khỏi thiết kế.
- Mẫu mã phòng, mã cửa, ký hiệu cấu tạo đo trên **một** hồ sơ. Dự án đặt mã kiểu khác thì khai khoá `arch` trong `profiles/du-an/<tên>.json`. Hồ sơ kiến trúc thứ hai: **chưa đo**.
- Trang quét ảnh không có lớp chữ: **chưa đo** cho bước này.
