---
name: revit-agent-fp
description: Dựng hệ sprinkler (bộ môn chữa cháy) trong Revit bằng agent. Đọc bản vẽ FP, lần nhãn cỡ ống theo đường dóng tới đúng đoạn, phân loại đầu phun theo hướng cổng và vị trí so với ống gió, dựng cổ cò theo luật hình học đo được, đọc lại model để nghiệm thu. Kèm nhánh bóc và đối chiếu đầu phun chỉ đọc.
---

<!-- lp-combine-id:start -->
> **Module 04 của bộ `lp-revit-combine-cad`.** Dùng chung một khung với module điều hoà thông gió (`revit-agent-acmv`) và module thoát nước (`revit-agent-drainage`): chốt layout trước khi dựng, đọc bản vẽ theo hệ, ghi model qua một bộ ghi theo lô lệnh, đọc lại sau commit. Đổi luật chung thì sửa đủ ba skill. Thứ tự dựng căn hộ: thoát nước → điều hoà thông gió → **sprinkler dựng sau cùng**, trong cùng khoang trần. Module `revit-gauntlet-loop` chấm kết quả.
<!-- lp-combine-id:end -->

# Revit Agent FP — dựng hệ sprinkler bằng agent

> Bản công khai: đã lược dữ liệu dự án. Các công cụ nội bộ được nhắc tới (bộ ghi model, bộ giải tuyến, bộ đọc bản vẽ) không kèm kho này; skill mô tả cách làm và luật, đủ để tự dựng lại bằng công cụ của bạn.

FP là Fire Protection, bộ môn phòng cháy chữa cháy. Skill này tập trung vào **mạng sprinkler trong căn hộ hoặc tầng**: đầu phun, ống nhánh, ống chính, phụ kiện ren. Có hai nhánh:

- **Dựng** (phần chính của tệp này): từ bản vẽ FP đến model native có đầu phun, ống và phụ kiện nối đúng cổng.
- **Đếm và đối chiếu đầu phun, chỉ đọc**: xem [references/doi-chieu-dau-phun.md](references/doi-chieu-dau-phun.md) và các script trong `scripts/`.

Bản công khai có phần đếm và đối chiếu đầu phun: quy tắc phân loại, script `fp_sprinkler_rules.py` và bộ xuất danh mục chú giải. Phần xuất bảng khối lượng theo mẫu Excel của đơn vị không kèm.

## 1. Thứ tự dựng và luật hình học

Luật dưới đây rút từ một căn hộ mẫu đã dựng và được chủ dự án chốt. Con số đo là của bộ family mẫu; khi dùng family khác phải đo lại và ghi số của mình.

**Thứ tự.** Dựng sprinkler sau cùng, sau thoát nước và điều hoà thông gió, trong cùng khoang trần (dưới sàn của tầng trên). Khoang còn lại cho sprinkler là khoang sau khi hai hệ kia đã chiếm chỗ, nên phải đọc thông thuỷ thật trước khi chọn khoảng nâng.

**Đầu phun.** Loại và hướng lấy theo chú giải của bản vẽ (ví dụ đầu quay xuống bán âm trần). Đặt theo mặt dưới trần của từng vùng, không theo một cao độ chung cho cả căn.

**Ống.** Pipe Type thép của template, Piping System Type dành cho sprinkler của template (trong ca mẫu tên `F-Sprinkler`). Cỡ DN lấy theo nhãn đọc được trên bản vẽ sau khi đã lần đường dóng (mục 3).

**Nhánh lấy từ ống chính.**
- Ống nối đầu phun **luôn DN25**.
- Nhánh **luôn cao hơn ống chính** và **lấy từ đỉnh ống chính**: tê ren có cổng nhánh hướng lên. Trong bộ fitting mẫu, tim cổng nhánh của tê cao hơn tim ống chính 55,3 mm; số này là của family tê, không phải luật.
- **Cổ cò** (từ ống chính tới đầu phun): ống đứng DN25 (mẫu đo 104,1 mm) → co → ống ngang DN25 **vuông góc với ống chính**, tim ống ngang ở mức tim ống chính **+200 mm** → co → ống đứng xuống DN25 → nối giảm (mẫu DN25×DN20) → đầu phun.
- Khoảng nâng 200 mm là theo mẫu. Khi khoang trần thấp, **giảm tới mức tối thiểu mà hình học fitting còn cho phép** và **ghi số đo đã dùng** vào báo cáo.

**Phụ kiện.** Tê ren, co ren, nối giảm ren của template. Bẫy Revit: routing preference mặc định của Pipe Type là fitting hàn, nên nếu để Revit tự chèn fitting khi nối ống thì ra sai loại. Đặt fitting ren theo đúng mẫu, không dựa vào auto-route.

**Dấu vết.** Ghi Comments cho mọi phần tử agent dựng theo mẫu `FP-<cụm>|<vai>` (vai: chính, nhánh, đứng, ngang, co, tê, giảm, đầu phun). Khoá này dùng để đọc lại, so hai mốc và gỡ sai; ElementId đổi khi Sync nên không dùng ElementId làm khoá lâu dài. Sau khi dựng mỗi cụm: view 3D và ảnh từng đoạn.

**Hợp đồng trước, ghi sau.** Chốt layout thành một tệp JSON (tuyến, thiết bị, phụ kiện, size, màu, tag, Z) và chạy script kiểm hợp đồng trước khi ghi Revit. Phần tử nào thiếu bằng chứng thì quay về xử lý ngoài Revit, không ghi tạm.

## 2. Quy trình sáu bước

1. **Xác định nguồn.** Bản vẽ FP, căn hộ hoặc tầng, trang, vùng cắt và revision. Lưu SHA của tệp nguồn. Dùng phép căn (alignment) riêng của FP, đừng mượn phép căn của hệ khác.
2. **Đọc ký hiệu.** OCR hoặc trích vector giữ raw text, confidence, bbox và mã đầu phun. Đối chiếu số lượng đầu phun theo ba nguồn: ký hiệu trên mặt bằng, bảng thiết bị và ghi chú.
3. **Lần nhãn DN.** Theo đường dóng tới đúng đoạn ống (mục 3). Giữ ID nét CAD, hình học nguồn và trạng thái "đã xác định / chưa rõ". Đọc cung phụ kiện (ARC) cùng LINE để kiểm độ phủ.
4. **Tra template.** Hệ sprinkler, Pipe Type, vật liệu, family và type đầu phun, hướng pendant hay sidewall theo template và thiết kế hiện hành. Số liệu của ca cũ chỉ là đầu vào thử; mọi số phải đọc lại từ bản nguồn đang xử lý.
5. **Dựng theo phạm vi.** Nhận layout đã chốt rồi dựng trong phạm vi được giao. Sau commit, đọc lại ID ống, tê và co, đầu phun, connector peer, cỡ, cao độ và quan hệ với trần.
6. **Nghiệm thu.** Lưu ảnh overlay và log từng nhánh. Phép so nét phải có một ca dịch lệch đối chứng (so với bản đã dịch đi, phải báo khác). Ghi riêng ba loại bằng chứng: bản vẽ (PDF/CAD), tag đã gán, kết nối native trong Revit.

## 3. Chốt layout trước khi dựng

**Quy ước plan offline.** Mọi nhận diện và định tuyến chốt trên OCR và layout CAD trước khi ghi Revit. Plan phải có: ID nguồn của tuyến, nút, cổng, thiết bị; hướng, hệ, size, màu, toạ độ; ràng buộc và ngoại lệ; coverage của từng thiết bị CAD. Dùng một snapshot chỉ đọc của model để đối chiếu cấu kiện, trở ngại và cổng hiện hữu. Khi ghi, Revit resolve đúng document, view, ID, family, type, Level, workset rồi dựng theo plan và đọc lại. Trường thiếu bằng chứng trả về xử lý offline trước khi ghi.

**Lần nhãn cỡ ống theo đường dóng.** Một nhãn DN trên tờ FP chỉ được gán cho phần tử sau khi đã lần đường dóng (leader) và nhánh. Cách lần: theo hướng của MTEXT, toạ độ của nhãn và đường ống cục bộ gần nó; đi qua tê, co và chỗ đổi cỡ; kiểm cổng ở hai đầu đoạn. Hai nét có thể chồng một phần trên cùng tuyến, nên giữ riêng kết quả của từng nét. Ghi bảng: nhãn → đoạn → trạng thái (khớp, chưa rõ, mâu thuẫn).

**Độ phủ cung và nét.** Gói CAD nhập vào Revit có thể thiếu toàn bộ cung (ARC) ở ngưỡng 1 mm dù LINE phủ 100%. DXF đọc offline giữ được cung và HATCH nhưng không thay cho ImportInstance trong Revit. Không suy mỗi cung thành một phụ kiện.

**Cụm ký hiệu đầu phun.** Một ký hiệu đầu phun trên CAD thường là một cụm HATCH, ARC và LINE. Đếm cụm, đối chiếu với bảng thiết bị và với family trước khi nghiệm thu số đầu native. CAD → ImportInstance có biên nhận riêng; khối lượng đầu phun và ống native lấy từ ID, category, connector của model sau khi dựng, không lấy từ số cụm CAD.

**Bảng từng đối tượng.** Trước khi dựng và khi nghiệm thu toàn hệ, lập bảng mỗi đối tượng nguồn (PDF, OCR, CAD) → ID native Revit. Mỗi hàng giữ `mapped`, `missing` hoặc `unclear`, kèm peer và lý do. Coverage báo mẫu số nguồn, số khớp, số thiếu hoặc chưa rõ, và số native dư. Kiểm toàn tuyến theo topology; ghi riêng kết quả overlay và nghiệm thu native.

## 4. Phân loại đầu phun theo bằng chứng

Phần này dùng cho cả dựng (chọn family, hướng) lẫn bóc (đếm theo loại). Hàm `classify_sprinkler` trong [scripts/fp_sprinkler_rules.py](scripts/fp_sprinkler_rules.py) cài đúng các luật dưới đây và không cần Revit.

**Hướng theo cổng.** Lấy cổng piping tròn hợp lệ của đầu phun, đọc vector BasisZ đã chuẩn hoá. Với family mẫu: Z gần −1 là phun lên, +1 là phun xuống, 0 là ngang (ngưỡng 0,01), khác là nghiêng. Chỉ khi thiếu cổng hợp lệ mới đọc chữ theo thứ tự Comments → Type Comments → Type → Family. Lưu xung đột giữa cổng và chữ. Quy ước dấu của cổng phải xác minh lại trước khi áp cho family khác.

**Kiểu lắp.** Tờ riêng cho đầu dưới dầm và workset có ưu tiên cao hơn tên family dùng chung. Tên family có chữ "dưới ống gió" chỉ là chủ đích thiết kế, không phải bằng chứng hình học.

**Quan hệ với ống gió.** Tại XY của điểm đặt, dò đoạn thẳng đứng ±500 mm (đổi sang hệ toạ độ của link ống gió). `Solid.IntersectWithCurve` kiểm điểm có nằm trong thân ống; `Face.Intersect` lấy mặt thật; đổi về hệ host. ΔZ = Z mặt ống − Z điểm đặt. Mặt nằm trên điểm đặt → "dưới ống"; điểm nằm trong thân hoặc sát mặt → "giao thân"; mặt dưới điểm đặt → "trên ống"; có cả hai phía → "giữa hai ống". Điểm đặt nằm trong thân ống, nhiều mặt cách nhau dưới dung sai, điểm nằm giữa hai ống, hoặc bằng chứng hệ hút khói tự mâu thuẫn thì bật cờ mơ hồ. Hệ của ống chưa xác định thì kết quả mang nhãn "… hệ chưa rõ" và không bật cờ; trường hợp đó vẫn không được khẳng định. Khoảng đo theo điểm đặt và thân ống, chưa tính bảo ôn hay khoảng cách tới đĩa tán nước.

**Hệ hút khói.** Đọc System Name, System Type và System Abbreviation của chính ống hoặc fitting vừa gặp. Nhận theo token và hậu tố số, kiểm phủ định, tránh từ chứa cùng chuỗi. Tên "exhaust" chung chưa đủ. Danh sách alias hút khói cấu hình theo model; không coi mọi hệ exhaust là hút khói.

**Điều kiện để khẳng định.** Chỉ ghi "dưới ống gió" hoặc "dưới ống hút khói" khi có đủ: quan hệ `under` đo được, hệ của ống xác định (hút khói hay không), không mơ hồ, không lỗi bằng chứng. Thiếu link, chưa dò hoặc kết quả mơ hồ thì giữ cảnh báo, không gán tên. Ứng viên xa (500–3.200 mm, cùng tầng, dưới mặt sàn giới hạn) chỉ là ứng viên, không bao giờ được khẳng định.

**K và nhiệt độ.** So từng trường độc lập giữa model và thiết kế; thiết kế chỉ có hiệu lực khi có nguồn (tờ, chú giải). Không suy K từ chữ trong tên family. Nhãn K chưa rõ đơn vị SI hay US phải review; nhiệt độ phải khớp nguồn có đơn vị.

## 5. Bẫy Revit API và cách chữa

| Bẫy | Dấu hiệu | Cách làm đúng |
|---|---|---|
| Routing preference của Pipe Type là hàn | Nối ống ra fitting hàn trong khi thiết kế là ren | Đặt từng fitting ren theo mẫu, không dùng auto-route |
| ElementId đổi khi Sync | Khoá theo ID mất dấu sau khi đồng bộ | Khoá bằng Comments hoặc khoá hình học |
| Journal Revit không ghi ElementId của phần tử bị sửa | Biết người dùng đã làm bước gì nhưng không biết trên phần tử nào | Nối bước với phần tử qua hiệu hai mốc, ghi rõ là suy luận |
| Hình học của link chưa đổi hệ | ΔZ sai, không gặp ống dù mặt bằng cho thấy có | Đổi đoạn dò sang hệ link, lấy mặt rồi đổi về host |
| Link bị tháo | Không gặp ống trong vùng dò | Phân biệt "link không tải" với "thật sự không có ống" |
| Đếm bằng view | Số ID lệch theo crop, filter, phase | Tính hợp và hiệu của các tập ID, không cộng số lần xuất hiện |
| Tên Section, số viewport, tiêu đề trên tờ | Ba trường bị gộp làm một | Lưu riêng ba trường |
| Giá trị mặc định vô nghĩa | K0, −273 °C | Chuẩn hoá thành "thiếu" trước khi so |
| Timeout khi đọc qua MCP | Kết quả rỗng hoặc dở | Kiểm lại trạng thái Revit và document rồi mới thử tiếp; không xuất ảnh hàng loạt hay sửa view để đếm |

## 6. Báo cáo và nghiệm thu

Mỗi đầu phun cần có: tag nguồn, loại đầu, size, vị trí và hướng, family/type, ID Revit, nhánh cấp và kết quả peer. Mỗi phụ kiện cần có: vị trí, cỡ các cổng và nguồn nhận dạng. Tên trong log, layer và block xuất phải theo template đã đọc; alias trên PDF giữ ở trường nguồn.

Trang nghiệm thu nên có: thanh kéo PDF và overlay, thời gian từng bước, dữ liệu vào và ra, trạng thái còn mở. Cổng offline xanh chưa phải đạt; chỉ đọc lại từ model sau commit mới đóng được hạng mục.

**Khi người dùng sửa tay tuyến agent đã dựng**, đừng chỉ ghi chú bằng lời:
1. Chụp hai mốc, trước và sau khi sửa. Khoá phần tử bằng Comments hoặc khoá hình học. Hiệu hai mốc là danh sách lỗi theo ID.
2. Đọc journal Revit đúng khoảng giờ sửa để biết người dùng đã làm bước nào; nối bước với phần tử là suy luận qua hiệu hai mốc. Gom thành luật ứng viên có tham số, kèm ca không áp dụng.
3. Hiệu chỉnh lặp: mỗi vòng thêm đúng một luật ứng viên. Ràng buộc cứng lấy từ chính skill này, mỗi dòng kèm nguồn (skill › mục). Không có số kỳ vọng độc lập (bản người đã sửa) thì không chạy hiệu chỉnh.
4. Mô hình tối ưu xanh chỉ là xanh của mô hình. Áp plan qua bộ ghi, commit, đọc lại ID, hình học, khe hở từ Revit rồi mới báo đạt.

## 7. Nhánh đếm và đối chiếu đầu phun (chỉ đọc)

Quy trình đầy đủ ở [references/doi-chieu-dau-phun.md](references/doi-chieu-dau-phun.md). Tóm tắt:

- Đếm từng Element ID đúng một lần; phân biệt số ID mô hình, số theo tờ đại diện và khối lượng đã nhân tầng.
- Số ghi trên chú giải, số ID trong model và số block CAD là ba con số khác nhau; ghi chênh lệch theo tờ và nhóm.
- Chỉ mục vùng ảnh chú giải: cấu trúc mẫu ở [references/legend-index.mau.json](references/legend-index.mau.json) (giá trị bịa để minh hoạ); [scripts/export_legend_catalog.py](scripts/export_legend_catalog.py) kiểm SHA-256 ảnh trước khi ghép nhóm ID với dòng chú giải.
- Test chạy bằng dữ liệu tự tạo, không cần Revit: `python -m pytest scripts/tests -q` hoặc `python -m unittest discover -s scripts/tests -v`.

## 8. Công cụ cần có (không kèm kho này)

- **Bộ đọc bản vẽ**: probe, căn trục, trích vector, OCR và so nét bằng một engine dùng chung cho mọi hệ; profile riêng cho FP.
- **Bộ nối đầu phun tự động**: đọc connector, hướng đầu phun, trần và cỡ nhánh để chọn trường hợp nối.
- **Bộ ghi model theo lô lệnh**: đặt family theo Z tuyệt đối và góc xoay, nối ống, đổi hệ, chép cụm mẫu; mỗi lệnh có đọc lại.
- **Bộ dò ống gió**: hộp bao → giao solid → mặt thật, trả ΔZ và hệ của ống, như mô tả ở mục 4.

Thiếu công cụ nào thì tự dựng lại theo luật ở trên; đừng bỏ bước đọc lại sau commit.
