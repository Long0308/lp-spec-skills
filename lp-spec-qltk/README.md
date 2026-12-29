# lp-spec-qltk

So sánh hai bộ phát hành bản vẽ (PDF, DWG, DXF) của cùng một công trình, đánh dấu chỗ thay đổi, và bốc khối lượng sơ bộ ngay trên bản vẽ. Chạy trọn trên máy Windows, không gửi bản vẽ ra ngoài.

Phiên bản 0.6.2, ngày 25/12/2026. Dùng cho cơ điện và kiến trúc. Kết cấu chưa thử.

Mọi kết luận lấy từ chữ có toạ độ, nét vector và công cụ mã nguồn mở. Không bước nào để mô hình ngôn ngữ đoán nội dung bản vẽ. Claude chỉ chọn bước chạy và đọc kết quả.

## Dùng thế nào

| Cách | Làm gì |
|---|---|
| Bấm biểu tượng | Cài tệp `.msi`, bấm **So sánh bản vẽ cũ mới**, chọn thư mục cũ rồi thư mục mới |
| Qua Claude, Codex, Cursor | Gõ `/lp-spec-qltk`, đưa hai đường dẫn thư mục. Câu lệnh mẫu ở `HUONG-DAN-PROMPT.html` |
| Làm xref căn hộ, hành lang | Gõ `/lp-xref-mep` (skill con, cần AutoCAD bản đầy đủ), hoặc `python -m lpspec xref --help` |
| Dòng lệnh | `python -m lpspec chay --old <thư mục cũ> --new <thư mục mới>` |
| Trang web trên máy | `MO-TRANG-WEB.cmd`, kèm REST `/v1` |
| Claude Desktop và chương trình AI khác | `GAN-MCP.cmd` đăng ký máy chủ MCP (công cụ `qltk_…`); gỡ bằng `GAN-MCP.cmd -Go` |
| Gửi kết quả cho người khác | `python -m lpspec --job <tên> goi-xem` tạo gói chỉ gồm trang HTML và tệp trang cần, kèm zip |

Cài đặt chi tiết: `HUONG-DAN-CAI-DAT.md`. Hướng dẫn đọc kết quả: `HUONG-DAN.html`.

Kho git này không chứa bộ công cụ ngoài (OpenTakeoff, maiyulao-cad). Bộ cài `.msi` có sẵn; cài từ mã nguồn thì chạy `scripts/cai_cong_cu.ps1` để tải đúng bản đã ghim.

## Luồng xử lý

```mermaid
flowchart LR
  A[Thư mục bộ cũ] --> K[kiem-ke: đọc chữ, khung tên, số bản vẽ]
  B[Thư mục bộ mới] --> K
  K --> G[so-sanh: ghép cặp tờ, so chữ và nét]
  G --> P[phan-tich: từ điển dự án, hệ, loại phòng]
  P --> S1[Sản phẩm so sánh: PDF hai bên, thẻ từng điểm, mây đánh dấu]
  P --> S2[cad: so DWG và DXF]
  P --> S3[khoi-luong, tuyen: mét tim và số cái trên bản vẽ]
  P --> S4[dien: thiết bị, mạch, tuyến dây thi công]
  P --> S5[kien-truc: 5 nội dung kiểm soát thiết kế]
  S1 --> R[bao-cao.html, thay-doi.xlsx, dataset]
  S2 --> R
  S3 --> R
  S4 --> R
  S5 --> R
```

Lệnh `chay` đi lần lượt: `kiem-ke`, `so-sanh`, `phan-tich`, rồi `cad`, `khoi-luong-cad`, `can-ho`, `thiet-bi`, `he-thong`, `khoi-luong`, `tuyen`, `dien`, `kien-truc`, `hai-ben`, `the`, `may`, `du-lieu`, `excel`, `bao-cao`. Bước nào hỏng thì in rõ lý do, các bước sau vẫn chạy, mã thoát cuối là 2.

Dữ liệu trung gian của một lượt nằm trong một thư mục kết quả: `inventory_*.json`, `pairs.json`, `analysis.json`, `equipment.json`, `systems.json`, `quantity.json`, `dien.json`, `kien-truc.json`. Chữ và nét đã đọc được lưu theo mã SHA-256 của tệp, chạy lại không đọc lại.

## Lõi (`core/lpspec`)

| Việc | Mô-đun |
|---|---|
| Kiểm kê, đọc chữ, khung tên, số bản vẽ, bảng mã VNI | `inventory`, `extract`, `titleblock`, `numbering`, `sheetname`, `vni`, `ocr` |
| Ghép cặp tờ, so chữ và nét | `match`, `diff`, `pipeline` |
| Lõi đọc nét nhanh viết bằng Rust, tự lùi về Python khi không chắc | `fastpdf`, `native/lpfast` |
| Phân tích dự án, thiết bị theo mã, nhãn theo hệ | `analyze`, `equipment`, `systems` |
| Sản phẩm so sánh: hai bên, thẻ, mây sửa được trong PDF | `splitpdf`, `cards`, `markcloud`, `products` |
| So tệp CAD, khối lượng từ CAD | `caddiff`, `cadtakeoff` |
| Khối lượng trên PDF: mét tim ống, ống gió, thang máng; đếm đầu phun, thiết bị, van gió | `quantity`, `twoedge`, `counts`, `engines` |
| Trang tô tuyến, kiểm từng tuyến, đếm, đo tay | `takeoffview`, `tuyen.html`, `khoi-luong.html`, `do-tay.js` |
| Bốc điện và điện nhẹ: thiết bị theo bảng ký hiệu, mạch, về tủ, tuyến thi công | `electrical`, `electrical_job`, `electrical_view` |
| Bản shop dạng CAD theo mẫu của nhà thầu: lớp và kiểu chữ chuẩn, layout có khung tên, khung nhìn đúng tỉ lệ, xuất DXF và DWG, tuỳ chỉnh theo dự án và từng tờ | `cad_shopdrawing_sheet` |
| Kiểm soát kiến trúc, bảng loại căn, tình trạng bản vẽ | `arch`, `layoutboard`, `statusboard`, `drawstatus`, `unitzones` |
| Báo cáo, Excel, bộ dữ liệu | `report`, `dataset` |
| Một lõi cho dòng lệnh, REST và MCP | `cli`, `service`, `api`, `mcp_server` |
| Gọi công cụ ngoài qua tiến trình con, ghim phiên bản | `ext_revision`, `external`, `doctor` |

Kiến trúc chi tiết: `references/kien-truc-loi.md`. Kiểm soát kiến trúc: `references/kiem-soat-kien-truc.md`. Bài học đã trả giá: `references/bai-hoc.md`.

Hồ sơ dự án khác chỉnh ở `profiles/`: mẫu tên lớp, tiền tố mã thiết bị, nhãn đếm, cách đọc số bản vẽ. Thêm luật là thêm dòng JSON, không sửa mã.

## Đã đo được gì

| Hạng mục | Kết quả đo ngày 24/12/2026 |
|---|---|
| Bộ thử lõi | 94/94 đạt, chạy cả bằng Python kèm trong bộ cài |
| Mét ống nước và chữa cháy so với DWG | tổng lệch +0,60 %, tờ lệch nhiều nhất 4,7 %, 24/29 tờ trong 2 % |
| Tỉ lệ bản vẽ đo từ kích thước so với khung nhìn DWG | 31/31 tờ đúng |
| Đầu phun đếm trên PDF so với DWG | 9/9 tờ lệch không quá 1 %, 8 tờ khớp tuyệt đối |
| Chạy trọn hồ sơ mẫu từ bộ cài | 38 giây |
| Cài và gỡ bộ `.msi` | cài 771 tệp, gỡ sạch |

Mỗi cổng trong `cong/` có lỗi cấy: cố tình làm sai một bước và cổng phải báo đỏ.

## Giới hạn

- Khối lượng là sơ bộ: chỉ tuyến nằm ngang trên mặt bằng, chưa có ống đứng, chưa nhân số tầng.
- Ống gió, thang máng, nước lạnh, gas và đếm thiết bị chưa có mốc độc lập để kiểm.
- Co, tê, côn, ống mềm, bảo ôn suy từ mạng tuyến đã đo, chưa có mốc độc lập. Thiết bị vệ sinh đếm theo hình lặp lại trên lớp thiết bị, chưa tự gọi tên được; van trên ống nước không ghi mã chưa đếm được. Van gió và miệng gió chỉ đếm cái có ghi nhãn.
- Phần điện và điện nhẹ (loa, camera, đầu đọc thẻ, ổ mạng; báo cháy khi hồ sơ có) vẽ tuyến dây thi công và xuất bản shop DXF, DWG theo mẫu CAD của nhà thầu: có layout, khung tên, khung nhìn đúng tỉ lệ. Tệp DWG và in thử cần AutoCAD trên máy. Chưa có nền kiến trúc, lưới trục và kích thước định vị thiết bị.
- Mẫu tên lớp và tiền tố mã thiết bị đo trên một dự án; hồ sơ mới cần dò lại trong `profiles/`.
- Bản in thu nhỏ chưa đo cho khối lượng. Bản scan không đo tự động được.

## Giấy phép của công cụ đi kèm

OpenTakeoff và maiyulao-cad dùng giấy phép AGPL-3.0 và chỉ được gọi qua tiến trình con, không sửa mã. Bộ cài đầy đủ chỉ dùng nội bộ. Đưa ra ngoài thì đóng gói bằng `python scripts/dong_goi.py --gon`.
