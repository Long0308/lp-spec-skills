---
name: pdf-drawing-extract
description: >-
  Trích dữ liệu thật từ PDF bản vẽ kỹ thuật (xuất từ AutoCAD, Revit) mà không dùng AI và không tốn tiền,
  theo bậc thang bốn tầng: lớp chữ, chú thích "AutoCAD SHX Text", hình học vector, rồi mới tới OCR.
  Kèm công cụ đưa PDF vector về toạ độ CAD (DXF), OCR theo ô chạy trên máy và kiểm chồng với DWG.
  Dùng khi nghe "đọc bản vẽ PDF", "trích nhãn PDF", "bảng tầng × trục", "PDF sang CAD", "pdf-drawing-extract".
---

# pdf-drawing-extract: trích bản vẽ PDF không dùng AI

Bản công khai rút gọn. Số đo chi tiết trên hồ sơ thật không kèm theo kho này.

## Luật

| # | Luật | Vì sao |
|---|---|---|
| P1 | Chưa thử hết ba bậc miễn phí thì chưa gọi OCR hay mô hình ngôn ngữ | Bản vẽ vector thường đã có đủ chữ và nét kèm toạ độ |
| P2 | Không ghi cứng ngưỡng. Ranh khung tên tự dò, bước tầng lấy trung vị, dung sai suy từ bước tầng | Mỗi trang một tỉ lệ và một cách bố trí |
| P3 | Mỗi giá trị xuất ra phải kèm `bbox` gốc trong PDF | Số không truy được nguồn là số không tin được |
| P4 | Tiếng Việt bảng mã cũ (VNI) đổi bằng bảng tra cố định, không để mô hình đoán | Bảng tra sai thì thấy và sửa được |
| P5 | Kết quả bậc miễn phí là mốc để chấm mọi bước chạy sau, kể cả OCR | Phân biệt được đọc với bịa |

## Bậc thang bốn tầng

```
PDF bản vẽ
 ├─ Bậc 0 · pypdf .extract_text()            lớp chữ: khung tên, bảng ghi chú
 ├─ Bậc 1 · PyMuPDF page.annots()            chú thích "AutoCAD SHX Text": chữ SHX kèm toạ độ thật
 ├─ Bậc 2 · PyMuPDF page.get_drawings()      mọi đoạn thẳng, hình chữ nhật kèm toạ độ
 └─ Bậc 3 · dựng ảnh theo ô rồi mới OCR      chỉ cho phần ba bậc trên không với tới
```

Chỉ lên bậc sau khi bậc trước ra rỗng hoặc thiếu đúng thứ đang cần, và ghi lại bậc trước trả về bao nhiêu.

Hai điều hay bị bỏ sót:

- `page.annots()` thấy chữ SHX mà `extract_text()` và `page.get_text()` không thấy. PDF nào cũng phải thử, kể cả khi lớp chữ rỗng. `page.annots()` có thể trả `None`, luôn viết `page.annots() or []`.
- Một vạch chia tầng trong CAD thường là hàng chục đến hàng nghìn đoạn ngắn cùng cao độ. Gom các đoạn theo trục, hợp các khoảng rồi đo **tổng độ phủ**; lọc theo độ dài từng đoạn sẽ chỉ còn lại khung tờ giấy.

## Dựng bảng tầng × trục

1. Tìm nhãn tầng (`LEVEL`, `TẦNG`, `TANG` kèm số), lấy toạ độ y theo trung vị, bước tầng là trung vị các khoảng cách.
2. Nhận nhãn kích thước của mọi hệ: `DN…`, `W×H`, `Ø…`, `D…`.
3. Gom trục dọc theo x với dung sai `0,6 × bước tầng`; trục dưới ba nhãn thì bỏ.
4. Gán tầng với dung sai `0,75 × bước tầng`; nhãn không thuộc tầng nào thì đếm riêng và báo ra, không ép vào tầng gần nhất.
5. In ba số: ô có dữ liệu trên tổng ô, phần trăm nhãn gán được, số nhãn không thuộc tầng nào.

## PDF sang CAD có toạ độ: `scripts/pdf_to_cad.py`

Dùng khi PDF là vector nhưng lớp chữ hỏng mã phông. Nét lấy bằng bậc 2, chữ đọc bằng RapidOCR chạy trên máy theo ô, cả hai đổi về milimét CAD.

| Lệnh | Việc | Đầu ra |
|---|---|---|
| `probe` | PDF là ảnh hay vector, số nét, tỉ lệ ký tự rác, chú thích SHX, góc xoay | `probe.json` |
| `grid` | tìm bóng trục, đọc tên trục, giải phép đổi toạ độ từ trục CAD, báo sai số | `registration.json` |
| `vectors` | nét trong vùng cắt ra DXF, mỗi lớp theo độ xám và độ dày nét | `pdf-vectors.dxf`, `pdf-segments.json` |
| `ocr` | dựng ô chồng mép, OCR, khử trùng, đổi về milimét CAD, gán nhãn theo profile | `ocr-labels.json`, `.csv` |
| `overlay` | đo tỉ lệ nét DWG có nét PDF trong dung sai, kèm đối chứng dịch lệch | `overlay.json`, `overlay.png` |

```powershell
python -X utf8 scripts/pdf_to_cad.py probe   <pdf> --out-dir <thư mục>
python -X utf8 scripts/pdf_to_cad.py grid    <pdf> --clip x0,y0,x1,y1 --grid-from-inventory <json> --scale 50 --out-dir <thư mục>
python -X utf8 scripts/pdf_to_cad.py vectors <pdf> --clip x0,y0,x1,y1 --registration <thư mục>/registration.json --out-dir <thư mục>
python -X utf8 scripts/pdf_to_cad.py ocr     <pdf> --clip x0,y0,x1,y1 --registration <thư mục>/registration.json --profile acmv --dpi 300 --out-dir <thư mục>
```

Cần `pymupdf`, `rapidocr-onnxruntime`, `pillow`. Trên Windows giữ `-X utf8` để in được nhãn tiếng Việt.

Luật rút ra khi kiểm chồng:

- Cổng chồng nét phải có đối chứng dịch lệch (`--control-shift`). Không có nó, nét nền kiến trúc làm tỉ lệ cao giả.
- So nhãn OCR với chữ trong DWG theo nội dung và bán kính, không theo toạ độ tuyệt đối.

## Profile theo bộ môn

| Bộ môn | Tệp |
|---|---|
| Điều hoà và thông gió | `profiles/acmv.json` |
| Phòng cháy chữa cháy | `profiles/fp.json` |
| Thoát nước và thông hơi | `profiles/wd.json` |

Thêm bộ môn mới: chép một profile, sửa `aliases` (nhãn sang mã và tên hệ), `label_rules` (mẫu kích thước), `dwg_layers`. Không sửa mã. Đối chiếu tên hệ với mẫu dự án: `references/template-registry.md`.

## Trước khi đụng vào một PDF bản vẽ

- Đã chạy `extract_text()`, `page.annots()`, `page.get_drawings()` chưa, mỗi bậc ra bao nhiêu?
- Hình học đã cộng dồn độ phủ chưa?
- Mọi ngưỡng đã suy từ chính trang chưa?
- Mỗi giá trị đã có `bbox` chưa?
- Chuỗi VNI đã qua bảng tra chưa, ký tự lạ đã gắn cờ chưa?

## Chưa kiểm chứng

- PDF chưa qua bước nhận dạng SHX của Acrobat có chú thích kiểu này không.
- PDF xuất thẳng từ Revit.
- Bảng mã TCVN3 và VISCII.
- Bảng tầng × trục trên bản vẽ mặt bằng; nhãn tầng kiểu `L33`, `33F`, `TRỆT`, `HẦM 2`.
