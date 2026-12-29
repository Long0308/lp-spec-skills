# Gói xem nhẹ và đăng ký máy chủ MCP

Hai phần này thêm ngày 24/12/2026. Cả hai là hàm lõi: gọi được từ dòng lệnh, `lpspec.service`, REST và MCP.

## 1. Gói xem nhẹ (`viewpack`)

**Vì sao cần.** Thư mục một hồ sơ kiến trúc 77 tờ đo được 2.983 MB, 921 tệp. Phần người xem cần chỉ là trang HTML, ảnh và Excel.

| Thành phần của thư mục hồ sơ (đo trên hồ sơ 77 tờ) | Dung lượng | Người xem có cần |
|---|---|---|
| PDF đầy đủ từng tờ, hai bên có mây | 812 MB | chỉ khi in |
| `tach-trang`, `stage` (tệp trung gian của lượt so) | 675 MB + 642 MB | không |
| PDF tô sai khác từng tờ (`pdf/`) | 308 MB | chỉ khi in |
| Tập PDF gộp | 215 MB | chỉ khi in |
| PDF bản nhẹ từng tờ | 211 MB | chỉ khi in |
| Ảnh hai bên và ảnh nhỏ cho trang | 101 MB | có |
| Trang HTML, toạ độ, Excel | 2 MB | có |

**Cách làm.** `viewpack.plan` đi từ các trang `.html` ở gốc hồ sơ; tệp trang nạp bằng tên ghép lúc chạy (`'data/pair_' + id + '.js'`, chuỗi mẫu `tuyen/${key}.html`) được đổi thành mẫu có dấu `*` và lấy mọi tệp khớp. Với đường dẫn viết nguyên, hàm tìm mọi chuỗi có dáng đường dẫn (kể cả trong dữ liệu JSON nhúng trong trang và trong tệp `.js`), chuỗi nào trỏ tới một tệp có thật trong hồ sơ thì tệp đó vào gói. Đường dẫn được thử từ thư mục của tệp đang đọc rồi từ gốc hồ sơ. Đường dẫn tuyệt đối, có giao thức, hoặc ra ngoài hồ sơ thì bỏ.

| Tham số | Nghĩa |
|---|---|
| `pdf="khong"` | không kèm PDF nào; liên kết PDF đổi sang `khong-kem.html` |
| `pdf="nhe"` | PDF có `<tên>.nhe.pdf` nằm cạnh thì gói bản nhẹ và đổi liên kết; PDF lớn hơn `max_mb` mà không có bản nhẹ thì không kèm |
| `pdf="day-du"` | kèm mọi PDF, không giới hạn dung lượng |
| `cad` | kèm `.dwg`, `.dxf` mà trang trỏ tới |
| `max_mb` | trần dung lượng mỗi tệp (mặc định 25), `0` là không giới hạn |
| `pages` | chỉ gói các trang này |

Kết quả đo trên hồ sơ 77 tờ nói trên, chế độ `khong`: 371 tệp, 105,9 MB. Hồ sơ cơ điện 541 cặp: 5.392 tệp, 1.300 MB (ảnh thẻ từng điểm chiếm phần lớn).

**Ràng buộc.** Không sửa hồ sơ gốc. Thư mục gói không được nằm trong hoặc chứa hồ sơ. Thư mục gói đã có thì chỉ dựng đè khi nó có `goi-xem.json` do chính hàm này ghi.

**Về nén PDF.** Ảnh trong PDF bản nhẹ đã là ảnh bảng màu 12 màu, 4 bit, nén Flate. Đo trên một tờ: mã hoá lại bằng JPEG làm tệp to hơn (6,4 đến 16 MB so với 4,5 MB); nén Flate mức cao nhất chỉ bớt khoảng 15 % (1,60 xuống 1,36 MB mỗi ảnh). Muốn nhẹ hơn nữa phải hạ độ phân giải, tức là đổi chất lượng lấy dung lượng.

Gọi: `python -m lpspec --job <tên> goi-xem [--pdf khong|nhe|day-du] [--cad] [--max-mb N] [--trang …] [--thu]` · `service.view_pack(job, pdf, cad, max_mb, pages, dry_run)` · `GET|POST /v1/jobs/{job}/goi-xem`, `GET /v1/jobs/{job}/goi-xem/tai` · MCP `qltk_view_pack`.

## 2. Đăng ký máy chủ MCP (`scripts/gan_mcp.py`)

Máy chủ MCP của skill chạy qua stdio: `python -X utf8 -m lpspec.mcp_server`, kèm biến `PYTHONPATH=<skill>/core`. Script ghi đúng lệnh đó vào tệp cấu hình của từng chương trình AI có trên máy.

| Luật | Vì sao |
|---|---|
| Chỉ ghi khi thư mục của chương trình đã có | không tạo cấu hình cho chương trình chưa cài |
| Sao lưu một lần trước khi ghi (`.lp-spec-qltk.bak`), ghi qua tệp tạm rồi đổi tên | tệp cấu hình là của người dùng |
| Mục cùng tên không trỏ về `lpspec.mcp_server` thì để nguyên | có thể là máy chủ khác của người dùng |
| Mục cũ của chính skill (bản cài ở chỗ khác) thì cập nhật | cài lại ở thư mục khác vẫn chạy |
| Tệp JSON có chú thích hoặc sai cú pháp thì không ghi, báo dán tay | ghi đè sẽ làm mất chú thích hoặc làm hỏng tệp |
| Codex dùng TOML: khối của script nằm giữa hai dòng đánh dấu; gỡ là cắt đúng khối đó | không cần viết lại cả tệp TOML |
| Gỡ: bỏ mục của mình, xoá bản sao lưu, tệp do script tạo mà rỗng thì xoá | gỡ sạch |

Bộ cài không tự đăng ký. Lúc gỡ chương trình, `gan_skill.ps1 -Go` gọi `gan_mcp.py --go`.

Kiểm: ca thử `test_mcp_registration_adds_only_its_own_entry_and_removal_restores_every_file` dùng thư mục người dùng giả; đã bắt được 4 trên 4 lỗi cấy. Khởi động máy chủ bằng đúng lệnh đăng ký rồi bắt tay MCP: 21 công cụ lúc đó (29/12/2026: 47, đếm trong `mcp_server.py`).

Chưa kiểm trên chương trình thật: chưa mở Claude Desktop, Codex, Cursor… để xem công cụ hiện lên, vì máy phát triển không đăng ký máy chủ này vào cấu hình thật. Định dạng tệp của Antigravity, Kiro, OpenCode lấy theo tài liệu của từng chương trình, chưa chạy thử.

## 3. Khởi chạy một lượt so sánh từ chương trình AI không có dòng lệnh

Claude Desktop chỉ có công cụ MCP, không gõ lệnh được. `service.start_compare(job, old, new)` khởi chạy cả quy trình ở tiến trình riêng rồi trả về ngay; `service.compare_status(job)` cho biết đang chạy, xong, hỏng, kèm đoạn cuối nhật ký. Trạng thái nằm ở `<job>/chay.json` nên trang web, REST `/v1/jobs/{job}/chay` và MCP (`qltk_compare_start`, `qltk_compare_status`) cùng thấy một trạng thái. Mỗi lúc chỉ một lượt chạy. Tiến trình khởi chạy tắt giữa chừng thì trạng thái là `ended`: xem nhật ký `<job>/chay.log`.

## 4. Rào chắn

| Rào | Ở đâu | Chặn gì |
|---|---|---|
| `-P` trên mọi lệnh `python -m` | `gan_mcp.py`, `service.start_compare`, `api.py`, các tệp `.ps1` | mã trong thư mục đang đứng bị nạp thay cho lõi |
| Chỉ nhận tên máy cục bộ, từ chối nguồn lạ và lời gọi khác trang | `api.only_this_machine` | trang web lạ gọi REST cục bộ, tên miền ngoài trỏ về 127.0.0.1 |
| Từ chối đường dẫn mạng trước khi chạm hệ tệp | `service.local_path`, `service.file_path`, `viewpack.resolve`, `viewpack.plan` | Windows tự gửi thông tin đăng nhập tới máy lạ |
| Trần `workers` 16, `dpi` 300 | `service.start_compare`, `api.RunBody` | lời gọi làm cạn bộ nhớ máy |
| Một lượt so sánh mỗi lúc, khoá liền khối | `service.start_compare` | hai lượt ghi chung một thư mục |
| Khoá theo hồ sơ khi dựng gói, đánh dấu gói sớm | `service.view_pack`, `viewpack.build` | hai lượt xoá thư mục của nhau; lượt hỏng giữa chừng khoá gói |

Người soát bảo mật còn nêu các điểm chưa xử lý ở bản này: đường dẫn ghi cứng làm mặc định trong `config.py`, `engines.py` và `_moi_truong.ps1` (dành cho máy phát triển); chưa soát `innerHTML` trong các trang báo cáo; chưa thử trên trình duyệt thật và chưa thử kết nối mạng thật.
