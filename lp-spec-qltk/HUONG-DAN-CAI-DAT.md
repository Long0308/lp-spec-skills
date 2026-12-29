# So sánh hai bộ bản vẽ cũ và mới: cài và dùng

Chạy trên Windows 10 hoặc 11. Mọi bước xử lý nằm trên máy, không gửi bản vẽ ra ngoài.

## Cài bằng tệp .msi (nên dùng)

1. Bấm đúp `CAI-DAT-so-sanh-ban-ve-….msi`. Tệp có sẵn Python, thư viện và công cụ đọc CAD nên không cần Internet, không cần quyền quản trị.
2. Windows hiện "Windows protected your PC" thì bấm `More info` rồi `Run anyway`; tệp chưa có chữ ký số.
3. Cài xong thì trang hướng dẫn tự mở. Màn hình nền có năm biểu tượng: **So sánh bản vẽ cũ mới**, **trang web**, **gắn skill vào IDE**, **đăng ký máy chủ MCP** và **hướng dẫn**. Bản có hình để in: `HUONG-DAN.pdf`; câu lệnh mẫu cho Claude: `HUONG-DAN-PROMPT.pdf`; hồ sơ để thử: thư mục `ho-so-mau`. Kết quả nằm ở `C:\Users\<tên>\So-sanh-ban-ve`.
4. Bản mới cài đè lên bản cũ. Gỡ trong Settings › Apps; kết quả đã so vẫn còn.

## Cài bằng gói zip

1. Cài Python 3.11, 3.12 hoặc 3.13 bản 64-bit từ python.org nếu máy chưa có.
2. Giải nén gói vào một thư mục, ví dụ `D:\lp-spec-qltk`.
3. Bấm đúp `CAI-DAT.cmd`. Lần đầu cần Internet để tải thư viện Python từ PyPI. Gói có đuôi `-gon` còn tải thêm hai công cụ từ GitHub, cần có Git.
4. Dòng cuối phải là `KẾT QUẢ: chạy được`. Dòng `[THIẾU]` nào hiện ra thì có ghi kèm phần việc bị ảnh hưởng.
5. Bộ cài dừng giữa chừng thì đọc dòng `DỪNG:`, dòng đó nói thiếu gì và làm gì tiếp. Thiếu Visual C++ Runtime thì cài `vc_redist.x64.exe` của Microsoft rồi bấm lại `CAI-DAT.cmd`.

## So sánh

Bấm biểu tượng **So sánh bản vẽ cũ mới** (gói zip: `SO-SANH.cmd`), chọn thư mục bản vẽ cũ rồi thư mục bản vẽ mới. PDF, DWG và DXF nằm chung hay chia thư mục con đều được. Xong thì báo cáo tự mở.

Muốn dùng trên trình duyệt thì bấm **So sánh bản vẽ - trang web** (gói zip: `MO-TRANG-WEB.cmd`). Trang này chỉ máy đang chạy truy cập được.

## Dùng qua IDE có AI

Bấm **So sánh bản vẽ - gắn skill vào IDE** (gói zip: `GAN-SKILL.cmd`), mở lại IDE rồi gõ `/lp-spec-qltk`. AI hỏi hai dòng `Đường dẫn thư mục bản vẽ cũ :` và `Đường dẫn thư mục bản vẽ mới :`, điền vào là chạy. Muốn làm xref căn hộ, hành lang từ bản vẽ cả tầng thì gõ `/lp-xref-mep` (cần AutoCAD bản đầy đủ). Bộ cài không tự gắn. Máy đã có skill `lp-spec-qltk` khác thì giữ nguyên bản đó. Gỡ chương trình thì liên kết được gỡ theo; gói zip thì chạy `GAN-SKILL.cmd -Go` trước khi xoá thư mục.

## Máy chủ MCP cho Claude Desktop và chương trình AI khác

Bấm **So sánh bản vẽ - đăng ký máy chủ MCP** (gói zip: `GAN-MCP.cmd`), rồi đóng và mở lại chương trình AI. Công cụ có tên bắt đầu bằng `qltk_`.

| Chương trình | Tệp cấu hình được ghi |
|---|---|
| Claude Desktop | `%APPDATA%\Claude\claude_desktop_config.json` |
| Claude Code | `%USERPROFILE%\.claude.json` |
| Codex | `%USERPROFILE%\.codex\config.toml` |
| Cursor | `%USERPROFILE%\.cursor\mcp.json` |
| VS Code (Copilot) | `%APPDATA%\Code\User\mcp.json` |
| Gemini CLI, Antigravity | `%USERPROFILE%\.gemini\settings.json`, `.gemini\antigravity\mcp_config.json` |
| Windsurf, Kiro, OpenCode | `.codeium\windsurf\mcp_config.json`, `.kiro\settings\mcp.json`, `.config\opencode\opencode.json` |

- Chỉ ghi vào chương trình đã có trên máy. Mỗi tệp được sao lưu một lần cạnh nó, đuôi `.lp-spec-qltk.bak`.
- Đã có mục `lp-spec-qltk` của người khác thì để nguyên. Tệp có chú thích hoặc sai cú pháp thì không ghi: chạy `GAN-MCP.cmd -In` lấy đoạn cấu hình rồi dán tay.
- `GAN-MCP.cmd -Thu` chỉ báo sẽ làm gì. `GAN-MCP.cmd -Go` gỡ đúng mục đã thêm; gỡ chương trình trong Settings › Apps cũng gỡ mục này.
- Đóng Claude Code trước khi bấm: Claude Code đang mở có thể ghi đè tệp `.claude.json`.

## Gửi kết quả cho người khác

Thư mục kết quả có cả tệp trung gian nên nặng. `scripts\lpspec.ps1 --job <tên lần so> goi-xem` tạo gói chỉ gồm trang HTML, ảnh và Excel ở `_goi-xem\<tên lần so>`, kèm tệp `.zip`. Thêm `--pdf nhe` để kèm PDF bản nhẹ, `--pdf day-du` để kèm mọi PDF, `--thu` để xem trước dung lượng.

## Kết quả nằm ở đâu

Cài bằng .msi: `C:\Users\<tên>\So-sanh-ban-ve\<tên lần so>`. Cài bằng gói zip: `_out\<tên lần so>` cạnh thư mục đã giải nén.

| Tệp | Nội dung |
|---|---|
| `bao-cao.html` | Trang chính: tờ nào mới, bỏ, đổi số, đổi nội dung |
| `pdf_cloud\` | PDF có mây khoanh chỗ đổi trên tờ cũ và tờ mới |
| `pdf_split\` | Bản cũ bên trái, bản mới bên phải |
| `pdf_can\` | Từng loại căn tô trên mặt bằng cũ và mới, khi mặt bằng có số phòng, mã căn và diện tích |
| `so-sanh-cad.html`, `cad\` | So DWG và DXF: đối tượng thêm, bỏ, sửa, theo lớp |
| `khoi-luong.html` | Ống tô trên mặt bằng, kiểm từng tuyến, vẽ thêm ống, tổng số mét cả hồ sơ |
| `khoi-luong-cad.html` | Mét nét theo lớp và số khối trong từng tệp DWG, DXF |
| `dien\` | Bốc điện, tuyến dây thi công (`index.html`, mỗi tờ có HTML, PDF, DXF) |
| `tuyen\` | Trang và PDF đã tô ống của từng bản vẽ |
| `thay-doi.xlsx` | Sổ Excel tổng hợp |
| `dataset\lpspec.sqlite` | Cơ sở dữ liệu để phần mềm khác đọc |

## Dự án có cách đặt tên riêng

Lõi tự thử năm cách đọc số bản vẽ (tên tệp, cụm mã đầu tên, bỏ đuôi phát hành, khung tên, khung tên bỏ đuôi) và chọn cách ghép được nhiều tờ nhất. Cách đã chọn hiện ở đầu lần chạy và ghi trong `du-an.json`.

Nếu ghép chưa đúng: chép `profiles\du-an\chung.json` thành `profiles\du-an\<tên>.json`, đổi dòng `numbering` thành `{"mode": "auto", "rule": "so_o_khung_ten"}` (hoặc cách khác), rồi chạy `scripts\so_sanh.ps1 -HoSo <tên>`.

## Giới hạn cần biết

- Trang web, REST và máy chủ MCP không nhận thư mục dạng `\\máy\thư-mục`: gán ổ đĩa mạng rồi dùng đường dẫn ổ đĩa, hoặc đặt biến môi trường `LPSPEC_ALLOW_UNC=1`. Biểu tượng **So sánh bản vẽ cũ mới** và dòng lệnh nhận cả đường dẫn mạng.
- Trang web chỉ trả lời khi mở bằng `127.0.0.1` hoặc `localhost` trên chính máy đó; muốn mở bằng tên máy khác thì đặt `LPSPEC_HOSTS=<tên máy>`.

- Báo cáo có cảnh báo tệp hỏng hoặc hai tệp trùng số thì xem các tờ đó trước. Tệp trùng số mà không rõ tệp nào mới hơn được so cả hai với tờ cũ.
- Mỗi bộ phải có cùng loại tệp: PDF so với PDF, CAD so với CAD. Có cả hai loại thì chạy cùng lúc.
- Khung tên nằm ngang dưới đáy tờ: ô REV và ô ngày được bỏ qua khi có nhãn đọc được (`REV:`, `DATE:`, `NGÀY:`). Hai ô này phải đứng gần ô số hoặc tên bản vẽ; đứng xa thì vẫn tính là thay đổi. Các ô khác trong khung tên đáy vẫn tính như chữ trên bản vẽ.
- Bản vẽ scan không có lớp chữ thì chỉ so được hình, không so được chữ.
- Tờ danh mục bản vẽ dạng ảnh được đọc bằng OCR trên máy.
- Tệp CAD vẽ lại từ đầu được báo là "vẽ lại", không liệt kê từng nét.
- Số mét ống là số sơ bộ của ống nằm ngang; ống đứng chỉ có khi khai cao độ tầng. Phụ kiện (co, tê, côn) là số suy từ hình vẽ, chưa có nguồn độc lập để đối chiếu. Bản vẽ không có tên lớp rõ thì không bốc được khối lượng.
- Đếm loại căn dựa vào thẻ phòng: số phòng, mã căn bên phải hoặc bên dưới, diện tích bên dưới. Tầng có hai tháp phải ghi rõ tháp trong tên bản vẽ (`THÁP A`, `BLOCK 2`); khi đó tầng ấy ghi "CHƯA ĐẾM". Nếu tên không ghi tháp mà số phòng lại trùng nhau thì mỗi phòng chỉ được tính một lần, báo cáo có cảnh báo.
- Bảng layout loại căn (`bang-layout-loai-can.pdf`) cần tờ điển hình của bản phát hành đầu; không có thì bước này ghi "BỎ QUA".
- Phần bốc điện cần bảng ký hiệu điện trong hồ sơ; thiếu thì bước này ghi "BỎ QUA".

## Giấy phép công cụ đi kèm

`maiyulao-cad` và `opentakeoff` theo giấy phép AGPL-3.0, được gọi như chương trình riêng; tệp LICENSE nằm trong `vendor\`. Cần chuyển gói cho đơn vị bên ngoài thì tạo gói bằng `python scripts\dong_goi.py --gon`, máy nhận sẽ tự tải hai công cụ này.
