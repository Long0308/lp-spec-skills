---
name: lp-spec-qltk
description: Kiểm soát thiết kế, so sánh HAI bộ phát hành bản vẽ MEP hoặc KIẾN TRÚC (PDF, DWG, DXF), kèm khối lượng sơ bộ. MEP: thay đổi theo tờ, hệ, mã thiết bị, cỡ ống, ống gió, thang máng, loại căn, sơ đồ nguyên lý, bốc ống và điện trên PDF. Kiến trúc: 5 nội dung (mặt bằng đứng cắt; cấu tạo sàn tường trần; vệ sinh, thang; cửa, vách kính; chống thấm), đếm bộ cửa, điều cần hỏi thiết kế. Ra PDF cũ | mới có mây và ghi chú hai bên, Excel, HTML, SQLite; gọi được qua dòng lệnh, REST, MCP. Dùng khi nghe "/lp-spec-qltk", "so sánh bản vẽ", "kiểm soát thiết kế", "Rev mới khác gì Rev cũ", "bản vẽ kiến trúc đổi gì", "so sánh CAD cũ mới", "phát sinh thiết kế", "mark cloud / mây revision", "thống kê cửa cũ mới", "thiết bị thêm bớt", "cỡ ống đổi", "loại căn đổi", "khối lượng từ bản vẽ", "bốc điện từ PDF", "đo trên bản vẽ", "cài so sánh bản vẽ ở máy khác". Làm xref CAD (tách căn hộ nhiều hệ, hành lang, mặt bằng tổng thể) thì gọi skill con lp-xref-mep, cùng lõi.
---

# lp-spec-qltk — so sánh hai bộ phát hành bản vẽ, không để AI đoán

> **Xref CAD** (tách xref, một căn nhiều hệ trong một bản vẽ, hành lang các tầng, mặt bằng tổng thể, căn nào phải dựng lại khi có bản phát hành mới): dùng skill con **`/lp-xref-mep`** ([hướng dẫn](skill-con/lp-xref-mep/SKILL.md)). Lõi đã có sẵn ở lệnh `xref`, đừng viết script AutoCAD mới, và bỏ qua bốn bước hỏi hai đường dẫn bên dưới.

Mọi kết luận đi ra từ **chữ có toạ độ + nét vector + công cụ mã nguồn mở**; không bước nào để mô hình ngôn ngữ đoán nội dung bản vẽ. Số đo ngày **22/12/2026** trên dự án PRJ: bộ cũ 30/7 (392 tờ), bộ mới 30/11 (344 tờ). Chỗ chưa đo ghi **chưa đo**.

## Khi người dùng gọi skill để so sánh: hỏi hai đường dẫn trước

Theo cách làm của `brainstorming`: hiểu đúng đầu vào rồi mới chạy, mỗi tin hỏi một chuyện. Phần hỏi nằm trọn ở đây, không gọi thêm skill `brainstorming` (skill đó bắt viết tài liệu thiết kế, không hợp với một lượt so bản vẽ).

**Bước 1. Chưa có đủ hai đường dẫn** thì câu trả lời đầu tiên chỉ gồm mẫu dưới đây, chưa chạy lệnh nào, không tự dò ổ đĩa, không lấy lại đường dẫn của dự án trước:

```text
Đường dẫn thư mục bản vẽ cũ :
Đường dẫn thư mục bản vẽ mới :
```

Thêm đúng một câu dưới mẫu: "PDF, DWG, DXF để chung hay chia thư mục con đều được." Người dùng đã cho một đường dẫn thì chỉ hỏi dòng còn thiếu. Đã cho đủ hai (kể cả gõ ngay sau `/lp-spec-qltk`, đường dẫn đầu là cũ) thì sang bước 2.

**Bước 2. Kiểm hai thư mục** (vài giây, chưa so):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "<skill>\scripts\so_sanh.ps1" -Cu "<cũ>" -Moi "<mới>" -ChiKiem
```

- Có dòng `DỪNG` hoặc `CHÚ Ý`, hoặc tên thư mục, ngày phát hành cho thấy có thể đảo cũ với mới: nói rõ chỗ đáng ngờ và hỏi lại đúng một câu, chờ trả lời.
- Không có gì đáng ngờ: báo một dòng số tệp hai bên rồi chạy luôn, không hỏi thêm. So sánh chỉ đọc hai thư mục, không sửa bản vẽ.

**Bước 3. Chạy** cùng lệnh, bỏ `-ChiKiem`, thêm `-Ten <tên-không-dấu> -KhongMo`. Hồ sơ vài trăm tờ mất nhiều phút: chạy nền rồi chờ báo xong, đừng chờ bằng vòng lặp.

**Bước 4. Báo lại**, lấy số từ kết quả (`scripts\lpspec.ps1 --job <tên> tom-tat`), không tự ước: đường dẫn `bao-cao.html`; số tờ đổi, mới, bị bỏ; các bước `BỎ QUA` kèm lý do; cảnh báo tệp hỏng, trùng số, `CHƯA ĐẾM`. Cuối tin hỏi một câu người dùng muốn xem sâu phần nào: tờ, hệ, thiết bị, loại căn hay khối lượng.

**Hồ sơ kiến trúc** (có `kiem-soat-kien-truc.html` trong thư mục kết quả): mở trang đó thay cho `bao-cao.html`, báo theo đúng thứ tự năm nội dung, trong mỗi nội dung theo số tờ rồi số điểm (`0151-01`). Trước khi kết luận, mở PDF của các tờ nhiều điểm nhất, nhìn thật, ghi điều đáng nói vào `nhan-xet.json` kèm mã điểm rồi chạy lại `scripts/xuat_kien_truc.py`. Kể riêng số bộ cửa cũ, mới và danh sách cần hỏi thiết kế. Cách làm và mẫu tệp: [references/kiem-soat-kien-truc.md](references/kiem-soat-kien-truc.md).

Muốn thử hoặc chỉ người khác dùng: hồ sơ mẫu đi kèm ở `<skill>\ho-so-mau\Cu` và `\Moi` (15 PDF, 2 DXF mỗi bên, chạy khoảng 30 giây; có tờ điện E-105, tờ điều hoà M-105 và tờ chữa cháy F-105 để thử bộ shop). Câu lệnh mẫu và đáp án thật của hồ sơ này: `HUONG-DAN-PROMPT.html`.

Người dùng hỏi về một job đã chạy, hoặc nhờ sửa lõi, thì bỏ qua bốn bước này.

## ⓿ ĐỌC TRƯỚC TIÊN

Trước khi sửa lõi, đọc [references/bai-hoc.md](references/bai-hoc.md) — 92 bài học từ lỗi đã xảy ra thật, kèm số. Tóm tắt một dòng:

1. Vét cạn chữ miễn phí (lớp text + chú thích SHX) trước, OCR sau.
2. SHA trùng là hiếm; "không đổi" đo bằng chữ vùng vẽ + % mực.
3. Ghép cặp theo số hiệu, không theo tên file; tờ cũ thuộc khu không có ở bộ mới là **ngoài phạm vi**, không phải "bị bỏ".
4. Một mã nhiều nghĩa tuỳ loại tờ (`K1` trên sơ đồ tủ là contactor, trên mặt bằng là loại phòng).
5. Tờ có thể in hỏng mà lớp chữ vẫn đọc được — phải dựng hình mới biết.
6. Công cụ ngoài không mở được đường dẫn có dấu: đưa file qua `stage/<sha>.pdf` hoặc chép sang đường dẫn ASCII.
7. Khác cách ngắt dòng không phải thay đổi.
8. Viết lớp bọc sau khi đã chạy `--help` thật của công cụ.
9. Khối chữ dời xa phải nhận là DỜI, không phải sửa + thêm + bỏ.
10. Khung tô nằm ngoài ảnh cắt thì không vẽ.
11. Bản phát hành đầu có thể nằm ngoài thư mục `PDF` — liệt kê thư mục cha trước.
12. Mã căn đọc theo CẤU TRÚC THẺ phòng, không theo mẫu chữ.
13. Mã thiết bị "thêm / bỏ" phải tách: trên tờ có ở cả hai bộ, trên tờ mới, trên tờ ngoài phạm vi.
14. `DN` là đơn vị cỡ ống, không phải mã hệ.
15. "Không có thông số" có thể là sự thật của bản vẽ — đừng nới mẫu cho ra số.
16. Cổng lấy mẫu phải chạm thứ nó kiểm; mẫu rỗng thì cổng ĐỎ.
17. Có động cơ sẵn (OpenTakeoff, maiyulao-cad, AcadSharp, BOQ) thì tích hợp, đừng viết lại; chọn động cơ bằng cổng đo, không bằng cảm giác.
18. Script dùng nhiều tiến trình trên Windows phải là file, không chạy qua stdin.
19. Nghĩa của mã (hệ ống, ký hiệu) đọc từ tờ ký hiệu và dòng ghi chú trên bản vẽ, tách theo bộ môn — không hỏi, không đoán, không chép tay.
20. Mã thiết bị còn nằm trong câu dẫn (`TO MSB-2-C`) và ở dạng gộp (`FCU-O-22-1~5`); cổng phải đếm lại từ PDF gốc, không từ dữ liệu của lõi.
21. Chữ bị khung nhìn AutoCAD cắt vẫn có trong lớp chữ của PDF — đọc chữ phải bật `TEXT_MEDIABOX_CLIP`.
22. "Sửa tại chỗ" còn ghép được hai chữ không liên quan trên tờ vẽ lại — chưa sửa.
23. Khung tên hay ghi sai tỉ lệ (22/31 tờ PRJ) — đo tỉ lệ từ kích thước ghi trên bản vẽ.
24. Mét nét trên PDF không phải mét ống: khung nhãn tròn, khe nét đứt và nét chồng đều làm sai tới hàng chục phần trăm.
25. Bộ lọc của công cụ ngoài viết cho hoàn cảnh khác thì phải đo lại trước khi tin.
26. Cổng trả về sớm là cổng im lặng; số 0 đẹp thì phải hỏi phép đếm có chạy tới đó không.
27. Python thuần chạy bằng luồng không nhanh hơn một nhân; dùng tiến trình riêng.
28. "Không có mốc" cũng phải kiểm: DWG điện khớp đủ 37 tờ, câu cũ nói không có là sai.
29. Cao độ, kiểu lắp, quy cách dây không ghi trên bản vẽ thì hỏi người, không điền số quen dùng.
30. Một tủ vẽ trên cả tờ chiếu sáng và tờ cấp nguồn chỉ đếm một lần, và phải so theo mã và tầng.
31. Trang tính lại số bằng JavaScript phải được so với Python; chỗ trang không tính được thì nói ngay trên trang.
32. Mã nhóm hình, mã dòng ký hiệu phải bền qua các lượt chạy; câu trả lời mất chỗ bám phải báo ra.
33. Bỏ một thiết bị, một mạch, một tờ thì phần ăn theo phải bỏ theo; thử bằng cách bỏ hết, tổng phải về 0.
34. Khoá lưu trong trình duyệt phải có tên hồ sơ và dấu của tệp PDF.
35. Cổng xanh chưa đủ: phải có người khác đọc mã trước khi giao.
36. Đo tốc độ ở tờ nặng nhất, không ở tờ mẫu.
37. Chạy song song phải tính bộ nhớ; một tờ hỏng không được làm mất cả lượt.
38. Đổi kiểu nét, độ dày, màu không phải thay đổi; thay đổi là hướng tuyến, kích thước, số lượng, chữ.
39. Dấu gạch nối và khoảng trắng trong PDF có thể là ký tự ẩn: chuẩn hoá ngay chỗ đọc chữ.
40. So DWG phải chỉ rõ layout hai bên; để mặc định thì so nhầm Model với tờ giấy.
41. Thử dự án khác bằng hồ sơ có cách đặt tên và khung tên khác hẳn, không thử lại bằng PRJ.
42. Số bản vẽ trong khung tên có thể nằm ở ô không có nhãn; đọc theo lưới ô rồi kiểm bằng cả bộ.
43. Bản vẽ kiến trúc so theo vật và mã (phòng, cửa, ký hiệu), không theo chỗ đứng của chữ.
44. Hình dời trên tờ phải đo bằng bóng trục trước khi so; nhìn mắt dễ kết luận sai là hình bị lật.
45. Mọi sản phẩm dùng chung một mã điểm và một thứ tự: số tờ, trên xuống, trái sang phải.
46. Thứ là nhiễu ở tờ này có thể là nội dung ở tờ khác: gạch chéo ở tờ chống thấm.
47. Tham số nén cũng phải đo: đặt sai thì tệp phình mà không báo lỗi.

## Bản đồ lõi

Kiến trúc bảy tầng, giải thuật, luồng từng hệ, lược đồ dữ liệu, hợp đồng tích hợp: [references/kien-truc-loi.md](references/kien-truc-loi.md).

| Việc | Module | Bước (`service.STEPS`) | Ra file |
|---|---|---|---|
| Kiểm kê, đọc chữ, khung tên | `inventory`, `extract`, `titleblock`, `vni`, `ocr` | `kiem-ke` | `inventory_*.json`, kho theo SHA |
| Chọn hồ sơ dự án, suy cách đọc số bản vẽ (mục Dự án khác) | `numbering`, `profiles/du-an/*.json` | trong `kiem-ke` | `du-an.json` |
| So tệp CAD: đối tượng, lớp, chữ, xref | `caddiff` | `cad` | `cad.json`, `cad/*.pdf`, `so-sanh-cad.html` |
| Ghép cặp, so chữ + nét | `match`, `diff`, `pipeline`; ghép nhầm thì ép cặp bằng `chay … --ghep P-105=P-106` (số cũ = số mới) | `so-sanh` | `pairs.json`, `pdf/` |
| Từ điển, loại phòng, sơ đồ, độ đủ | `analyze` | `phan-tich` | `analysis.json` |
| Thiết bị theo mã (quạt, FCU, VRV, AHU, chiller, tủ…) | `equipment` | `thiet-bi` | `equipment.json` |
| Nhãn theo hệ: cỡ ống, ống gió, thang máng, busduct, tủ trên sơ đồ nguyên lý, thiết bị lớn | `systems` | `he-thong` | `systems.json` |
| Trục đứng trên sơ đồ nguyên lý (nước, thoát nước, gió, chữa cháy, thang máng): mỗi trục là một tuyến đứng có tên nếu bản vẽ ghi, mã hệ, cỡ theo TỪNG KHOẢNG TẦNG kèm bbox nhãn nguồn; khoảng không có nhãn ghi "không đọc được" (cấm nội suy từ tầng kề), nhiều hệ chung hộc tách theo mã hệ, nhiều cỡ trong một khoảng nêu hết. Chạy trên tờ xếp loại sơ đồ nguyên lý, chưa thử trên bản vẽ thật của skill | `riser_stack` | `truc-dung` (chưa nằm trong `service.ORDER`, gọi riêng) | `truc-dung.json`; REST `/v1/jobs/{job}/truc-dung`, MCP `qltk_riser_stacks` |
| **Đọc mặt bằng cơ điện theo căn** (DWG, DXF không mở AutoCAD, hoặc PDF): tuyến từng hệ, nhãn cỡ, phễu, thông tắc, thiết bị, trục đứng, hướng chảy, mã tuyến từ thông tắc về trục, vai và cỡ theo vật liệu, phòng, tường, chỗ xuyên tường; chồng các hệ trong một khoang trần: trùng làn (lỗi), giao cắt (chờ cao độ), sát nhau. Ra JSON nút + cạnh và ba bản vẽ SVG; chạy cả dự án theo tệp tiến độ, đối chiếu căn chung trục, ghép sơ đồ nguyên lý. Lớp, ký hiệu, màu, cỡ là dữ liệu trong hồ sơ dự án để ngoài kho. Luật đọc, mô hình dữ liệu, giới hạn: [references/mat-bang-co-dien.md](references/mat-bang-co-dien.md) | `mep_plan`, `plan_source`, `plan_symbols`, `plan_network`, `plan_clearance`, `plan_space`, `plan_graph`, `plan_view`, `plan_store` | lệnh `mat-bang <thao tác>` (không gắn với job, không nằm trong `service.STEPS`); REST `/v1/mat-bang/<thao tác>`, MCP `qltk_plan_*` | `<LPSPEC_OUT>/mat-bang/<dự án>/<CĂN>.json`, `.thoat.svg`, `.chong.svg`, `.khong-gian.svg`, `.khoang-ho.json`, `chi-muc.json`, `TANG-<n>.md` |
| **Dựng xref căn hộ, hành lang** từ bản vẽ cả tầng bằng AutoCAD ngầm: mỗi căn một DWG nhiều khung hệ và một xref kiến trúc chỉ còn căn đó; hành lang nhiều hệ, so giữa các tầng; mặt bằng tổng thể; kiểm độc lập từng đối tượng với nguồn; giao không ghi đè; rà bản phát hành mới ra đúng bộ phải dựng lại. Skill con: [lp-xref-mep](skill-con/lp-xref-mep/SKILL.md) | gói con `xref` (`service.XrefMep`; `pick`, `zones`, `arch`, `parts`, `build`, `grid`, `check`, `floor`, `compare`, `update`, `deliver`) | lệnh `xref <lệnh>` (không gắn với job, không nằm trong `service.STEPS`); REST `/v1/xref/<lệnh>`, MCP `qltk_xref_*` | `<LPSPEC_OUT>/xref/<dự án>/ban-dung/`; hồ sơ dự án ở `<LPSPEC_OUT>/xref/_ho-so/<tên>.json`; chỉ `xref giao` ghi vào thư mục CAD của dự án |
| Khối lượng sơ bộ nối BOQ (ống nước, ống gas: mét tim, ống nước lệch tổng +0,6 % so với DWG; ống gió, thang máng: mét tim ghép từ hai mép, chưa có mốc độc lập; **đếm** đầu phun theo hình, thiết bị và ống đứng theo mã, van gió và miệng gió theo nhãn; chưa có co, tê, côn, thiết bị vệ sinh, bảo ôn — kiến trúc mục 5) | `quantity`, `twoedge`, `counts`, `engines` | `khoi-luong` | `quantity.json`, `boq_so_bo.json` |
| Khối lượng từ CAD: mét nét theo lớp, số khối, trong Model của từng tệp; đơn vị theo khai báo của tệp | `cadtakeoff` | `khoi-luong-cad` (sau `cad`) | `khoi_luong_cad.json`, `khoi-luong-cad.html`, sheet `CAD_KHOI_LUONG` |
| Phụ kiện suy từ mạng tuyến đã đo: co 45, co 90, co góc khác, tê, tê thu, côn, chữ thập; ống mềm theo lớp; bảo ôn (mét, và m² khi có cỡ và độ dày); mét ống đứng khi có cao độ tầng; nhân số tầng điển hình. Chưa có mốc độc lập trên bản vẽ thật: là số để soát, mỗi phụ kiện truy được toạ độ và tuyến | `fittings` (khoá `fittings` của profile), `service.fittings` | trong `khoi-luong`; REST `/v1/jobs/{job}/phu-kien`, MCP `qltk_fittings` | `quantity.json › fittings`, `tuyen/<bộ>/<khoá>.json › phu_kien`, sheet `PHU_KIEN`, `ONG_MEM_BAO_ON` |
| Tô tuyến đã đo lên bản vẽ, bấm hoặc tích chọn từng ống, hệ, cỡ, mạng; **kiểm từng tuyến**, vẽ thêm ống còn thiếu; thẻ **Đếm thiết bị** bấm bỏ hoặc chấm thêm từng cái; tổng cả hồ sơ; đo tay (dài, diện tích, đếm, trừ, hiệu chỉnh tỉ lệ); xuất CSV và dòng BOQ | `takeoffview` | `tuyen` (sau `khoi-luong`) | **`khoi-luong.html`** (mở trang này), `tuyen/<khoá>.html`, `tuyen/<khoá>.pdf` |
| Bốc điện và điện nhẹ (loa, camera, đầu đọc thẻ, ổ mạng, báo cháy): thiết bị theo bảng ký hiệu, dây, mạch, về tủ, lên xuống, tuyến thi công, đề xuất nối (kiến trúc mục 5b) | `electrical`, `electrical_job`, `electrical_view` | `dien` | `dien.json`, `boq_dien.json`, `dien/index.html` (thiết lập, trả lời, khối lượng, tra cứu), `dien/<khoá>.html|pdf` |
| Bản shop dạng CAD theo mẫu của nhà thầu: Model 1:1, lớp, kiểu chữ, kiểu kích thước của mẫu; layout khổ ngang có khung tên và khung nhìn khoá đúng tỉ lệ; xuất DXF và DWG; khổ, tỉ lệ, khung tên tuỳ chỉnh theo nhà thầu, dự án, hồ sơ, từng tờ ([mẫu CAD](references/mau-cad-nha-thau.md)) | `cad_shopdrawing_sheet` | `dien`, `dien-cad` | `dien/<khoá>-<bộ>.dxf|dwg`, `dien/cad.json`, thiết lập ở `<job>/cad-shop.json` |
| Bộ shop điện nhiều tờ theo cách nhà thầu trình bày: bìa, danh mục, ký hiệu, bảng mạch, bố trí thiết bị trên nền kiến trúc (lớp tham chiếu màu 8, in mờ) có lưới trục và kích thước trục, rồi mỗi hệ một tờ phân line và một tờ ống + kéo dây, tờ lớn thì chia phần có mặt bằng vị trí. Chuỗi kích thước ngang, dọc theo từng tuyến ống, bám lưới trục; nhãn dây theo mạch đi trong ống; bảng chú thích. Diễn giải và số đo từ bộ mẫu: [cách shop điện](references/cach-shop-dien.md) | `electrical_shop` (`build`, `conduit_runs`, `chain_marks`, `offset_mark`, `wire_label`) + `cad_shopdrawing_sheet` | `dien`, `dien-cad` | một tệp nhiều layout cho mỗi tờ thiết kế: `dien/<khoá>-<bộ>.dxf` và `.dwg`; quy định ở `electrical.shop` của profile |
| Đánh dấu điểm sai khác thống nhất cho mọi bộ môn: số tròn đỏ chữ trắng, khung hoặc mây theo màu loại thay đổi, nhãn có đường dẫn, bảng kê cùng số; bảng màu một chỗ, hồ sơ ghi đè được. Trang kiểm soát kiến trúc: bấm một điểm thì hai khung bản cũ, bản mới cùng phóng tới chỗ đó. Diễn giải: [đánh dấu thống nhất](references/danh-dau-thong-nhat.md) | `marker` (`palette`, `colors`, `pdf_mark`, `view_of_point`, `fit_view`, `sidecar`); `arch`, `markcloud`, `cards` cùng gọi | `kien-truc`, `may`, `the`; service `point_view`, `marker_palette`; REST `GET /v1/jobs/{job}/diem/{point}/vung-nhin`, `GET /v1/danh-dau/bang-mau`; MCP `qltk_point_view`, `qltk_marker_palette` | `pdf_kien_truc/<tờ>.pdf`, `.cu.jpg`, `.moi.jpg`, `toa-do.js`; khoá `marker` của profile |
| Chạy song song an toàn cho mọi bước: số tiến trình không vượt bộ nhớ còn cấp được; việc hỏng trong tiến trình con báo rõ tên việc, tham số đầu, tệp và dòng | `parallel` (`pool`, `safe_workers`, `guard`, `unportable`) | mọi bước có nhiều tiến trình | không ra tệp |
| Bộ shop chữa cháy và điều hoà thông gió dạng CAD theo mẫu nhà thầu, cùng cơ chế với shop điện: ống đậm theo cỡ, ống gió hai mép, đầu phun, thiết bị, nhãn cỡ theo đoạn, chuỗi kích thước và kích thước định vị ra trục hoặc mặt tường, bảng thống kê; vùng vẽ lấy theo cụm chính, tờ không có số đo thì bỏ qua kèm lý do | `mep_shop` (dựng một tệp), `mep_shop_view` (cả hồ sơ), khoá `mep_shop` của profile, `service.mep_shop` | `shop-chua-chay`, `shop-acmv` (sau `tuyen`); REST `/v1/jobs/{job}/shop/{fp|acmv}`, MCP `qltk_mep_shop` | `shop/<bộ môn>/<khoá>.dxf|dwg`, `shop/<bộ môn>.json` |
| Gói xem nhẹ để gửi người khác: đi từ các trang HTML của hồ sơ, chỉ chép tệp mà trang trỏ tới, kể cả tệp trang nạp bằng tên ghép lúc chạy (`'data/pair_' + id + '.js'`, chuỗi mẫu `tuyen/${key}.html`), bỏ tệp trung gian; PDF có bản nhẹ thì đổi sang bản nhẹ, tệp không kèm thì liên kết dẫn sang trang kê tên và lý do; không sửa hồ sơ gốc | `viewpack` (`plan`, `build`), `service.view_pack` | lệnh `goi-xem`, REST `/v1/jobs/{job}/goi-xem`, MCP `qltk_view_pack` | `<LPSPEC_OUT>/_goi-xem/<job>/`, `<job>-xem.zip` |
| Đăng ký máy chủ MCP vào chương trình AI trên máy (Claude Desktop, Claude Code, Codex, Cursor, VS Code, Gemini, Antigravity, Windsurf, Kiro, OpenCode): chỉ thêm mục của mình, sao lưu trước khi ghi, gỡ thì trả tệp về như cũ; người dùng tự bấm, bộ cài chỉ gọi lúc gỡ | `scripts/gan_mcp.py`, `GAN-MCP.cmd` | ngoài chuỗi bước | mục `lp-spec-qltk` trong tệp cấu hình của từng chương trình |
| **Kiểm soát kiến trúc theo 5 nội dung**: phòng, cấu tạo, cửa, vách, chống thấm; PDF cũ và mới có mây, ghi chú hai bên; đếm bộ cửa; điều cần hỏi thiết kế. Pipeline, dataflow, giải thuật: [references/kiem-soat-kien-truc.md](references/kiem-soat-kien-truc.md) | `arch`, `scripts/xuat_kien_truc.py` | `kien-truc` | **`kiem-soat-kien-truc.html`**, `.xlsx`, `kiem-soat-thiet-ke.pdf`, `pdf_kien_truc/`, `kien-truc.json` |
| PDF hai bên · thẻ từng điểm · **mây đánh dấu** | `products`, `splitpdf`, `cards`, `markcloud` | `hai-ben` · `the` · `may` | `pdf_split/`, `pdf_cards/`, `pdf_cloud/` |
| Tình trạng thiếu, đủ từng hệ theo loại căn và tầng (chỉ đọc bộ tờ kiểu dự án gốc; hồ sơ khác thì BỎ QUA) | `unitzones`, `drawstatus`, `statusboard` | `tinh-trang` | `tinh_trang.json`, các trang đầu của bảng layout |
| Loại căn, bảng layout | `scripts/thong_ke_can.py`, `scripts/doi_chieu_loai_can.py`, `layoutboard` | `bang-layout` | `loai-can-goc.html`, `bang-layout-loai-can.pdf` |
| Bộ dữ liệu chuẩn + digest | `dataset` | `du-lieu` | `dataset/lpspec.sqlite` (có khoá ngoại), `dataset/*.jsonl|parquet`, `schema.json`, `digest.json` |
| Đếm căn hộ theo thẻ phòng (số phòng, mã căn bên phải hoặc bên dưới, diện tích bên dưới), tô từng loại căn lên mặt bằng cũ và mới | `scripts/thong_ke_can.py`, `scripts/to_loai_can.py` | `can-ho` · `loai-can` | `room_schedule.json`, `pdf_can/tang-<tầng>.pdf`, `pdf_can/tong-hop-loai-can.pdf` |
| Báo cáo | `report`, `scripts/xuat_excel.py` | `bao-cao` · `excel` | `bao-cao.html`, `thay-doi.xlsx` |

## Chạy

```powershell
$lp = '<skill>\scripts\lpspec.ps1'      # tự tìm Python của bộ cài .msi, của cai_dat.ps1 hoặc C:\dev\venvs\lp-spec-qltk; gọi từ bash: powershell -NoProfile -ExecutionPolicy Bypass -File <skill>/scripts/lpspec.ps1 …
& $lp --job <tên-job> chay --old "<bộ cũ>" --new "<bộ mới>"              # cả chuỗi, PDF và CAD cùng lúc
& $lp --job <tên-job> <bước>                                            # một bước trong bảng trên
```

Cần gọi `python` trực tiếp (kiểm thử, cổng, `lpspec.service`): `. '<skill>\scripts\_moi_truong.ps1'` rồi dùng `& $py -X utf8 …`; tệp đó đặt sẵn `$py` và `PYTHONPATH`.

Kết quả ở `$env:LPSPEC_OUT\<tên-job>` (mặc định `_out` cạnh thư mục skill; cài bằng .msi thì `%USERPROFILE%\So-sanh-ban-ve`). Bước không áp dụng được cho hồ sơ (không có CAD, không có bảng ký hiệu điện) ghi **BỎ QUA** kèm lý do, cả chuỗi vẫn chạy tiếp.

Người dùng không gõ lệnh: `CAI-DAT.cmd` (một lần), `SO-SANH.cmd` (chọn hai thư mục), `MO-TRANG-WEB.cmd`, `GAN-SKILL.cmd` (gắn skill này và skill con `lp-xref-mep` vào các IDE có trên máy; gỡ chương trình thì liên kết tự gỡ). Tạo bộ cài một tệp `.msi` có sẵn Python, thư viện, công cụ CAD (máy nhận không cần Internet, không cần quyền quản trị): `python scripts/dong_bo_cai.py --thu-vien <site-packages sạch> --tam <thư mục trống>`. Tạo gói zip cài qua mạng: `python scripts/dong_goi.py` (thêm `--gon` khi đưa ra bên ngoài). Hướng dẫn cho người nhận: `HUONG-DAN.html`, `HUONG-DAN.pdf`, [HUONG-DAN-CAI-DAT.md](HUONG-DAN-CAI-DAT.md). Sửa `HUONG-DAN.html` xong phải chạy `python scripts/xuat_huong_dan_pdf.py`; `dong_goi.py` dừng khi PDF cũ hơn trang.

Bảng lệnh sản phẩm, tham số loại căn và số đo từng lệnh: [references/san-pham-va-api-cu.md](references/san-pham-va-api-cu.md).

## Agent và hệ thống khác gọi lõi thế nào

Ba cửa vào, cùng một lớp hàm `lpspec.service` (tham số đơn giản, trả JSON, lỗi có mã `not_found | bad_request | not_ready | failed`):

```python
from lpspec import service
service.digest("prj-30_7-vs-30_11")                                         # 6 KB: job có gì
service.query("prj-30_7-vs-30_11", "changes", where={"label_cls": "ong", "kind": "sua"}, limit=20)
service.sheet("prj-30_7-vs-30_11", "P-10139-ZNA")                           # một tờ: điểm, thiết bị, file
service.equipment_of("prj-30_7-vs-30_11", "TEF-H-22-2")                     # một mã thiết bị
service.system_flows("prj-30_7-vs-30_11", "thang máng")                     # một luồng hệ
service.run_step("prj-30_7-vs-30_11", "may", only=["P-10139-ZNA"])          # dựng một sản phẩm
```

- REST chỉ nhận lời gọi tới tên máy cục bộ và từ chối lời gọi do trang web khác phát ra (thêm tên máy được phép bằng `LPSPEC_HOSTS`); đường dẫn mạng dạng `\\máy\thư-mục` bị từ chối trừ khi đặt `LPSPEC_ALLOW_UNC=1`.
- REST: `uvicorn lpspec.api:app --host 127.0.0.1 --port 8791` → `GET /v1/jobs/{job}/digest`, `/v1/jobs/{job}/tables/{bảng}?where=cột:giá_trị`, `/v1/jobs/{job}/sheets/{khoá}`, `/v1/jobs/{job}/equipment/{mã}`, `/v1/jobs/{job}/systems`, `/v1/jobs/{job}/phu-kien`, `/v1/jobs/{job}/truc-dung`, `/v1/mat-bang/<thao tác>` (đọc mặt bằng cơ điện theo căn), `POST /v1/jobs/{job}/steps/{bước}`, `POST /v1/jobs/{job}/chay` (khởi chạy một lượt so sánh hai thư mục, trả về ngay) và `GET /v1/jobs/{job}/chay` (trạng thái, nhật ký).
- MCP: `python -m lpspec.mcp_server` (stdio) → công cụ `qltk_digest`, `qltk_query`, `qltk_sheet`, `qltk_equipment`, `qltk_systems`, `qltk_fittings`, `qltk_riser_stacks`, `qltk_run_step`, `qltk_point_view`, `qltk_marker_palette`, `qltk_view_pack`, `qltk_compare_start`, `qltk_compare_status`, `qltk_electrical_answers`, `qltk_mep_shop`, `qltk_plan_read`, `qltk_plan_project`, `qltk_plan_load`, `qltk_plan_overlaps`, `qltk_plan_risers`, `qltk_xref_info`, `qltk_xref_build`, `qltk_xref_check`, `qltk_xref_deliver` (47 công cụ). Mọi hàm công khai của `service` đều mở qua REST và MCP; ca thử `test_every_public_service_function_is_open_through_rest_and_mcp` giữ điều này. Đăng ký vào chương trình AI: `GAN-MCP.cmd`, chi tiết ở `references/goi-xem-va-mcp.md`.

Luôn gọi `digest` trước: đọc một lần là biết hỏi tiếp bảng nào, không phải mở `pairs.json` (hàng chục MB).

## Cổng nghiệm thu (chạy trước khi tin kết quả)

| Cổng | Lệnh | Bắt gì |
|---|---|---|
| Kiểm thử lõi | `python tests/test_core.py` | tách số hiệu, phân loại tờ, so chữ, khối dời, ghép cặp, lớp dịch vụ |
| Đối chứng công cụ | `python cong/doi_chung_cong_cu.py --job <job> --n 4` (chạy từ PowerShell) | tự so = 0 · khớp `diff-pdf` + `pdfcompare` · cấy lỗi phải bị bắt |
| Đối chứng OpenTakeoff | `python cong/doi_chung_opentakeoff.py --job <job> --n 3` | lõi và OpenTakeoff khoanh cùng vùng |
| Khối dời | `python cong/kiem_khoi_doi.py --job <thư mục job>` | mọi mục "dời chỗ" đúng trên PDF gốc (PRJ 964/964) |
| Thiết bị + hệ thống | `python cong/kiem_he_thong.py --job <job> --n 16` | mã thiết bị có trong chữ thô của PDF · lõi không đếm thừa cỡ ống · số tủ sơ đồ nguyên lý · 2 lỗi cấy phải bị bắt (PRJ: 224 phép kiểm, xanh) |
| Mây đánh dấu | `python cong/kiem_may.py --job <job> --n 24` | trang = dải tiêu đề + tờ gốc · số mây = số điểm · mỗi điểm đúng một mây đúng khung (đã dời theo dải) · nhãn FreeText có chữ, không khoá (sửa được) · nền bản vẽ không bị đụng · mỗi mây có số tròn đỏ bám vào · 4 lỗi cấy phải bị bắt |
| So sánh kiến trúc | `python cong/gauntlet_so_sanh.py --job <thư mục job> --ra <thư mục mới> --hat <n> [--kho 0.5,0.5]` | cấy thay đổi có đáp án vào tờ thật: đếm chỗ có mây, chỗ mô tả đúng, chỗ báo thừa |
| So chữ cơ điện | `python cong/gauntlet_so_chu.py --job <thư mục job> --hat <n> [--kho 0.5]` | cấy sửa, bỏ, thêm vào cụm nhãn dày: đúng cặp cũ -> mới từ 92 %, ghép sai dưới 5 % |
| Điểm kiến trúc chỉ có nét | `python cong/kiem_net_kien_truc.py --job <thư mục job> --cay-loi` | đọc lại độc lập với lõi: mỗi điểm chỉ có nét phải có loại việc, vị trí, kích thước thật (hoặc lý do); mây điều chỉnh của thiết kế dò lại phải khớp; hình dời chỗ kiểm lại từ PDF; lỗi cấy phải bị bắt |
| Mây trong PDF kiến trúc | `python cong/kiem_may_pdf.py --job <thư mục job>` | đọc lại tệp đã xuất: mỗi điểm phải có mây, nhãn, mã và đủ dòng ghi chú ở CẢ HAI BÊN, tìm được bằng Ctrl+F |
| Lõi nhanh | `python cong/gauntlet_loi_nhanh.py --pdf <thư mục> --toi-da 60` | Rust, numpy và vòng lặp gốc ra cùng một danh sách đoạn thẳng; chạy lại sau mỗi lần dựng lại `lpfast.dll` (thư viện còn có `lp_quantize` chọn bảng màu ảnh nền) |
| Khối lượng | `python cong/gauntlet_khoi_luong.py` | động cơ đo nào khớp mốc DWG và nhanh nhất |
| Phụ kiện | `python cong/gauntlet_phu_kien.py --n 40` | 40 ca dựng sẵn xoay nhiều góc đúng từng loại · ống mềm, bảo ôn, ống đứng, nhân tầng · 8 lỗi cấy phải bị bắt · bất biến trên tờ thật |
| Shop chữa cháy, ACMV | `python cong/gauntlet_mep_shop.py --workers 3 --pdf 3` | đọc lại DXF và đếm lại độc lập từ tuyến đã đo: số tờ, lớp, từng tuyến, bề dày nét, hai mép ống gió, ký hiệu, nhãn cỡ đúng đoạn, nét tim ống gió, số kích thước, không cặp kích thước nào đè nhau, chữ không cắt nét ống (M10), bảng thống kê; đầu phun bằng số của bước đếm; bộ đọc CAD thứ hai soát kích thước và điểm neo từng tệp (M11) · lỗi cấy phải bị bắt |
| Mặt bằng cơ điện theo căn | `python cong/gauntlet_mat_bang.py` | bản vẽ mẫu tổng hợp có đáp án tính tay, qua DXF và PDF: số nét, nhãn đúng đoạn, trục, hướng chảy, mã tuyến, vai, chiều dài, trùng làn, giao cắt, phòng, tường, id bền, dự án, sơ đồ nguyên lý, ba cửa gọi · 34 cách phá phải bị bắt |
| Xref căn hộ, hành lang | `python cong/gauntlet_xref.py` (cần AutoCAD) | dự án mẫu 2 tầng, 4 căn, 2 hành lang: dựng, kiểm, giao, mặt bằng, so tầng, hai kiểu lưới, bản phát hành mới · 15 lỗi cấy vào bản vẽ phải bị bắt |
| Bảng VNI | `python cong/kiem_vni.py` | bảng giải mã trùng SHA với nguồn |

Sau mỗi lần sửa lõi: chạy các cổng, rồi giao **giám khảo độc lập** (agent context sạch) mở sản phẩm thật đối chiếu với bản vẽ gốc; mỗi vòng sửa đúng một gap lớn nhất.

## Công cụ ngoài và giới hạn

Bảng công cụ GitHub đã cài (bản, giấy phép, vai trò, số đo) và bảng giới hạn đã biết: [references/cong-cu-ngoai.md](references/cong-cu-ngoai.md). Công cụ GPL / AGPL (`diff-pdf`, `opentakeoff`, `maiyulao-cad`) chỉ gọi qua tiến trình con và đọc JSON; mã của chúng nằm riêng trong `vendor/`.

## Dự án khác

Không khớp hồ sơ nào trong `profiles/du-an/` thì lõi dùng hồ sơ `chung`:

1. **Số bản vẽ**: thử năm cách cắt (`ten_tep`, `ma_dau_ten`, `ma_bo_duoi`, `so_o_khung_ten`, `so_khung_ten_bo_duoi`), chọn cách ghép được nhiều tờ nhất mà ít trùng nhất. Điểm của cả năm nằm trong `<job>/du-an.json`; đọc trước khi tin kết quả ghép.
2. **Khung tên**: tìm nhãn Việt, Anh (số bản vẽ, tên, tỉ lệ, ngày, lần phát hành) ở cột phải hoặc đáy tờ.
3. **Ghép cặp**: số bản vẽ, rồi tên, rồi chữ trên tờ (giống ít nhất 50 % và hơn tờ thứ nhì 10 điểm). Không đủ chắc thì để thành tờ mới, tờ bỏ. Dãy số bị dồn vì chèn một tờ thì tìm cách ghép tốt nhất theo tên và chữ cho cả bộ, rồi chỉ dời số khi cả chuỗi tờ hơn cách giữ theo số. Tờ khác số mà tên khác một chữ ("TẦNG 10" và "TẦNG 11", "HÚT KHÓI" và "HÚT KHÍ") là hai tờ khác nhau.
4. **PDF gộp nhiều trang** được tách từng trang; trang không đọc được số thì căn theo thứ tự và chữ.
5. **Nhiều tệp cùng số trong một bộ**: chỉ bỏ bản cũ khi chắc chắn là bản cũ (cùng thư mục, cùng tên, chữ giống nhau, REV hoặc ngày khác). Còn nghi ngờ thì so cả hai, cột cách ghép ghi `trung_so`.
6. **Tệp hỏng hoặc có mật khẩu** ghi trạng thái `khong_doc_duoc`, không báo là tờ mới hay tờ bị bỏ. Hai bộ khác loại tệp (một bên chỉ PDF, một bên chỉ CAD) thì lệnh dừng, mã 2.

Sau khi chạy, đọc các dòng `CẢNH BÁO` trên màn hình và ở đầu `bao-cao.html` trước khi tin số tờ.

Muốn chỉnh: chép `profiles/du-an/chung.json` thành `<tên>.json`, sửa, thêm `detect` rồi chạy `--du-an <tên>`. **Không mang mã thiết bị, mã phòng của dự án này sang dự án khác**; từ điển `profiles/tokens.json` đo trên PRJ, hồ sơ dự án chỉ ghi phần khác.

Đã thử ngày 23/12/2026 trên ba hồ sơ **giả** có đáp án (PDF kèm DXF, PDF gộp, chỉ có CAD): bắt đủ thay đổi cấy, không báo thừa. Cùng ngày đã thử một hồ sơ **kiến trúc thật** (77 tờ, [số đo](references/kiem-soat-kien-truc.md)). **Chưa thử hồ sơ MEP thật thứ hai**: loại phòng, thiết bị, khối lượng, bốc điện của dự án khác phải xem lại bằng mắt.

Số đo chi tiết và nhật ký ca PRJ: [references/ca-prj-22-12-2026.md](references/ca-prj-22-12-2026.md).
