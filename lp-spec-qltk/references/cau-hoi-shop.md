# Câu hỏi trước khi dựng shop điện (DI-38)

Bản thiết kế không ghi hết thông số mà bản shop cần. Lõi **không tự đặt số**: những thông số đó được hỏi người dùng, mỗi câu có sẵn lựa chọn để bấm, rồi ghi vào hồ sơ của dự án. Mô-đun `core/lpspec/shop_questions.py`, hai hàm:

- `questions(job_dir)`: danh sách câu CÒN THIẾU. Câu đã có giá trị trong `du-an.json` hoặc `cad-shop.json` của hồ sơ (hoặc trong `tokens.json` gốc) không trả về nữa.
- `answer(job_dir, {mã câu: giá trị})`: kiểm hợp lệ rồi ghi. Một mục sai (mã lạ, số không dương, lựa chọn ngoài danh sách, tên rỗng) thì từ chối CẢ LƯỢT, không ghi gì. Trả `{"saved": [{id, value, file}], "remaining": số câu còn lại}`.

## Các câu

| Mã câu | Hỏi gì | Loại | Ghi vào | Hàm đọc |
|---|---|---|---|---|
| `height:<loại>` | cao độ lắp (mm từ sàn hoàn thiện) của từng LOẠI thiết bị gắn tường có mặt trong hồ sơ: ổ cắm, công tắc, ổ mạng điện thoại, tủ, nút báo cháy, đầu đọc thẻ, và loa, camera khi bảng ký hiệu ghi kiểu lắp có chữ "tường" | `number`, cho nhập số khác | `du-an.json` › `electrical.shop.heights[<loại>]` | `electrical_shop.build` (`shop["heights"].get(kind)`, ghi `H=FFL+…` cạnh thiết bị) |
| `conduit_sizes` | cỡ ống theo số mạch đi chung trong một đoạn | `choice` (3 phương án) | `du-an.json` › `electrical.shop.conduit_sizes.rules` = `[{min_circuits, size}]` | `electrical_shop.conduit_size` |
| `route_sheets` | tách tờ ống và tờ kéo dây, hay gộp một tờ | `choice` (`split`, `merged`) | `du-an.json` › `electrical.shop.route_sheets` | `electrical_shop.build` |
| `storey_mm` | chiều cao tầng (mm từ sàn hoàn thiện tới trần) để vẽ tờ MẶT CẮT TƯỜNG (DI-24); chỉ hỏi khi hồ sơ có thiết bị gắn tường và `wall_sections.on` | `number`, gợi ý 2800 (bộ shop căn hộ mẫu ghi cao độ trần `H=FFL+2800` trên tờ thiết bị trên trần), cho nhập số khác | `du-an.json` › `electrical.shop.wall_sections.storey_mm` | `electrical_wall.prepare` (chưa có thì không vẽ mặt cắt, bảng kê `wall_sections.skipped`) |
| `title:client`, `title:contractor`, `title:prepared`, `title:reviewed`, `title:approved` | tên chủ đầu tư, nhà thầu thi công, người vẽ, kiểm tra, duyệt cho khung tên | `text` | `cad-shop.json` › `default.title_block[<ô>]`, qua `cad_shopdrawing_sheet.save_settings` | `cad_shopdrawing_sheet.title_fields` |

Mỗi câu có: `id` (ổn định), `question` (một câu hỏi), `kind`, `options` (`[{label, value, source}]`, 0 đến 4 mục), `allow_other`, `affects` (`{devices, sheets}`).

- Câu cao độ không ghi kiểu lắp trong bảng ký hiệu vẫn được hỏi với loại luôn gắn tường (ổ cắm, công tắc, ổ mạng điện thoại, tủ, nút báo cháy, đầu đọc thẻ). Thiết bị kiểu lắp âm sàn, âm trần, gắn trần và thiết bị người dùng đã bỏ ở trang bốc điện không được tính.
- `affects.devices` là số ký hiệu thiết bị cộng trên mọi tờ của cả hai bộ (cũ và mới) thuộc loại đó; `affects.sheets` là số khoá tờ khác nhau có chúng. Câu cỡ ống và chia tờ đếm trên các tờ có tuyến (`shop_m`, `proposed_m` hoặc `home_m` lớn hơn 0); câu khung tên đếm trên mọi tờ của `dien.json`. Chưa có `dien.json` thì các số này là 0 và không có câu cao độ.
- Luật cỡ ống nào cũng mở bằng `{min_circuits: 0, size: "D20"}`: để "đã trả lời mọi đoạn D20" khác với `rules` rỗng của `tokens.json` (chưa trả lời). Luật có `min_circuits` lớn nhất không vượt số mạch thắng (`conduit_size`), nên thêm luật đầu không đổi kết quả.
- `answer` không tự tạo `du-an.json`: hồ sơ chưa có tệp đó thì từ chối các câu ghi vào nó (chạy bước `kiem-ke` trước, bước đó chọn hồ sơ dự án). Câu khung tên không cần `du-an.json`.
- Trả lời lại câu đã có thì ghi đè giá trị cũ; mọi khoá khác của `du-an.json` và mọi thiết lập khác của `cad-shop.json` (khổ, tỉ lệ, ghi chú, thiết lập từng tờ) giữ nguyên. `du-an.json` ghi bằng indent 1, không escape tiếng Việt, có xuống dòng cuối, LF.

## Nguồn của lựa chọn

Mục đầu là giá trị đọc được từ thiết kế khi có: `height_mm` trong danh mục ký hiệu của `dien.json` (nhiều thiết bị nhất trước), rồi cao độ người đã nhập ở trang bốc điện (`dien/tra-loi.json` › `heights_mm`, dùng để tính đoạn lên xuống; câu này chỉ đọc số đó làm gợi ý, không ghi vào đó). Sau đó là gợi ý của bộ shop mẫu và gợi ý thông lệ. Trường `source` của mỗi lựa chọn nói rõ nguồn.

| Gợi ý | Nguồn thật |
|---|---|
| ổ cắm 300, công tắc 1250 | có: ghi chú `_heights` của `tokens.json` (bộ shop căn hộ mẫu) |
| cỡ ống: mọi đoạn D20 | có: bộ cấp nguồn hầm mẫu, 558 m ống đều D20 (`_conduit_sizes`) |
| tách tờ ống và tờ kéo dây | có: bộ cấp nguồn hầm mẫu tách hai loại tờ (`_route_sheets`, DI-28) |
| chiều cao tầng 2800 | có một phần: tờ thiết bị trên trần của bộ căn hộ mẫu ghi cao độ trần `H=FFL+2800` (và 2840); tờ mặt cắt của mẫu không ghi chiều cao tầng |
| ổ cắm 400, 1200; công tắc 1300, 1400; nút báo cháy 1400; loa, camera 2600 | **không có**: số do người giao việc nêu, ghi `gợi ý thông lệ, chưa đo trên bộ shop mẫu` |
| cỡ ống tới 3 mạch D20, từ 4 mạch D25; tới 2 mạch D20, 3 đến 4 mạch D25, từ 5 mạch D32 | **không có**: bộ mẫu chỉ có D20 (xem `cach-shop-dien.md` mục 6) |

## Ba cửa, một lõi

| Cửa | Cách gọi |
|---|---|
| Python | `service.shop_questions(job)` trả `{job, count, questions}`; `service.shop_answers(job, answers)` |
| MCP | `qltk_shop_questions(job)`, `qltk_shop_answers(job, answers)`. Mô tả công cụ dặn agent: gọi `qltk_shop_questions` TRƯỚC khi dựng shop, hiện từng câu cho người dùng dưới dạng lựa chọn để bấm (kèm ô nhập khác khi `allow_other`), rồi gọi `qltk_shop_answers`; KHÔNG tự chọn thay người dùng |
| REST | `GET /v1/jobs/{job}/shop/cau-hoi`, `PUT /v1/jobs/{job}/shop/cau-hoi` (thân là `{mã câu: giá trị}`). Hai đường này khai TRƯỚC `/shop/{discipline}`, nếu không `cau-hoi` bị nhận làm tên bộ môn |
| Trang `dien/index.html` | mục 7 "Câu hỏi trước khi dựng shop": mỗi câu một khối, lựa chọn là nút radio, ô nhập số hoặc chữ cho "nhập khác". Mở qua REST (`/v1/jobs/{job}/files/dien/index.html`) thì nút "Lưu câu trả lời và dựng lại shop" gọi `PUT shop/cau-hoi` rồi `POST steps/dien-cad`, cùng cơ chế nút "Lưu và tính lại"; mở từ tệp thì hiện JSON để chép đưa cho agent. Danh sách câu do `electrical_view.build` ghi vào trang (khoá `shop_questions` của dữ liệu trang), nên đổi câu trả lời xong phải chạy lại `dien-cad` thì trang mới bớt câu |

Ghi xong, chạy `qltk_run_step(job, "dien-cad")` (hoặc `POST /v1/jobs/{job}/steps/dien-cad`): quy định và thiết lập CAD đổi nên dấu bộ nhớ đệm đổi, mọi tờ dựng lại.

## Chưa làm

- Lệnh dựng chưa dừng hay ghi bảng kê khi còn câu chưa trả lời: câu chưa trả lời thì bản shop giữ mặc định của `tokens.json` (không ghi cao độ lắp, mọi đoạn D20, gộp một tờ, khung tên trống), không báo ra.
- Chưa hỏi: chia tệp theo tầng hay theo bản vẽ, thư viện khối ký hiệu, tên dự án / công trình / hạng mục của khung tên, cao độ theo kiểu lắp (`electrical_shop` tra `heights` theo LOẠI, nên ổ cắm âm sàn cùng loại với ổ cắm tường sẽ nhận chung một cao độ).
- Hai chỗ khai cao độ khác nhau: `dien/tra-loi.json` › `heights_mm` (tính đoạn lên xuống cho BOQ) và `electrical.shop.heights` (ghi `H=FFL+…` trên shop). Câu này chỉ ghi chỗ thứ hai.
- `answer` giữ `_step_lock` của service khi ghi khung tên (nó đặt hồ sơ dự án của tiến trình), nên nếu một bước dựng đang chạy cùng tiến trình thì phải đợi bước đó xong.

## Kiểm

Ca thử DI-38 (mười một hàm `test_…` trong `tests/test_core.py` khi phiên gốc đã chép vào): câu đã trả lời biến mất, trả lời sai không ghi gì, giá trị ghi ra được `electrical_shop.shop_cfg` và `conduit_size` đọc đúng, dựng thật một bản shop thấy `H=FFL+300`, khung tên giữ nguyên thiết lập CAD khác, ba cửa cho cùng kết quả với lõi, trang chạy bằng DOM giả trong node.
