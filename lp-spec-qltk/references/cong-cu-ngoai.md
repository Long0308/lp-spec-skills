# Công cụ GitHub đã cài, vai trò và giới hạn đã biết

## Công cụ GitHub đã cài và vai trò

Lõi không lấy kết luận của công cụ ngoài; chúng là **đối chứng độc lập** (người làm không tự chấm). Công cụ GPL/AGPL (diff-pdf, opentakeoff, maiyulao-cad) chỉ được **gọi qua tiến trình con và đọc JSON**; mã của chúng nằm riêng trong `vendor/`, không chép vào `core/lpspec/`.

| Công cụ | Bản · giấy phép | Vai trò trong pipeline | Số đo |
|---|---|---|---|
| `vslavik/diff-pdf` | 0.6.0 · GPL-2.0 | cổng nhị phân giống/khác cho mọi cặp; xuất PDF chồng lệch khi cần | 195/195 cặp exit 1, trùng kết luận của lõi; ~1–5 s/cặp |
| `JoshData/pdf-diff` | 0.9.3 · CC0 | đếm khối chữ đổi kèm bbox (chỉ thấy lớp chữ, không thấy SHX) | 0,1–0,4 s/cặp |
| `red6/pdfcompare` | 1.2.3 · Apache-2 | so điểm ảnh bằng PDFBox (Java) | 9–18 s/cặp, exit 1 khớp `diff-pdf` |
| `nowsprinting/diff-pdf-action` | v1.2.3 · MIT | mẫu CI `.github/workflows/so-sanh-ban-ve.yml` | chưa chạy trên GitHub — **chưa đo** |
| `wiera987/PDFComp` | 3.3.0 · Apache-2 | soi tay hai tờ cạnh nhau trên Windows (`external.open_pdfcomp`) | đã giải nén, chưa dùng trong luồng tự động |
| `Formartha/compare-pdf` | 0.2 · MIT | mở cửa sổ `cv2.imshow` ⇒ chỉ soi tay; phần so ảnh tự động do `diff.diff_raster` làm | đã cài, không gọi tự động |
| `Kentucky-ai/opentakeoff` | commit `114fd734` · **AGPL-3.0** | so revision hai tờ PDF vector: căn chỉnh theo nét, vùng nét thêm/bớt/sửa/dời, đám mây revision + tam giác delta, khung tên tách riêng. Gọi `revision_api.compare` trong tiến trình con, chặn mạng, không dùng AI (`ext_revision.opentakeoff_compare`) | 14–27 s/cặp; `P-00101-GEN` ra 38 vùng (4 thêm · 17 sửa · 3 bỏ · 14 khung tên) |
| `daugf2527/maiyulao-cad` | v12.0.0 · **AGPL-3.0** | so theo THỰC THỂ CAD (`maiyulao-cad diff A B --json`), nhận DWG / DXF / PDF vector, phục hồi tên layer từ PDF ⇒ biết thay đổi nằm ở layer nào; xuất redline PDF/JPG (`ext_revision.maiyulao_diff`) | 1,1–1,4 s/cặp; `P-00101-GEN`: 113.892 → 114.630 thực thể, thêm 2.653 · bỏ 1.915 · sửa 8.718; tự so = 0 |
| `mcagriaksoy/DiffAnyDoc` | 0.8.2 · giấy phép không rõ | **không cài**: 1 sao, giấy phép "NOASSERTION", gói 114 MB | — |

## Giới hạn đã biết

| Điều | Trạng thái |
|---|---|
| So hình ở 72 dpi | đủ để khoanh vùng; nét mảnh < 0,35 mm sát nhau có thể gộp. 150 dpi **chưa đo** thời gian cả bộ |
| Chuyển trục | hai phép đo đều là **ứng viên cần rà**: trên mặt bằng đo vị trí NHÃN trục (nhãn dời chưa chắc ống dời); trên sơ đồ chỉ dựng được bảng tầng × trục cho tờ có thang `LEVEL nn` |
| Từ điển từ tờ ký hiệu | ghép "mã IN HOA + dòng chữ cùng hàng bên phải"; chưa nhận hình ký hiệu, hatch chỉ đọc được phần chú thích bằng chữ |
| Tờ in hỏng | chỉ so nội dung chữ, không so vị trí và không so hình |
| Chữ dời xa hơn 90 pt | khối ≥ 3 mục liền nhau thì nhận là dời (mục ⓿ 9); 1–2 nhãn lẻ dời xa vẫn báo bỏ + thêm vì không đủ bằng chứng. Khối dời hiện ở tab "DỜI CHỖ" của báo cáo và ghi "Khối chữ DỜI CHỖ" trên thẻ |
| Danh sách lưu mỗi cặp | trần 3.000 mục mỗi loại (`pipeline.LIST_MAX`); ca PRJ cao nhất 566 nên không tờ nào bị cắt. Khối dời lưu đủ, nhãn dời lẻ lưu 60 mục xa nhất |
| Loại căn | số căn = số thẻ phòng mang mã đó trên tờ mà đa số bộ môn thống nhất; tờ vẽ hai mặt bằng trên một tờ (6 tờ điện bộ cũ) và tờ chỉ in số phòng không in mã không được bỏ phiếu. Tờ HVAC tầng 41–46 in thiếu nhãn `SK1` (11 thẻ có mã, các bộ môn khác 12). "0 nhãn dời" chỉ nói về vị trí nhãn, không nói về ranh căn |
| Loại căn gốc → mã hiện nay | ghép theo HỌ MÃ (bỏ số, dấu ' và -C) hoặc theo tên; là ghép theo cách đặt tên, không phải bằng chứng căn nào được chia từ căn nào. Phòng lần 0 → loại gốc là suy theo vị trí. Tờ bộ mới vẽ lại khác bố cục (`M-10120-ZNA`) thì không nối được theo vị trí |
| Bảng layout loại căn | khung là khung quanh THẺ phòng / nhãn mã căn (toạ độ đọc từ bản vẽ), chưa phải ranh tường của căn — muốn ranh thật phải đọc xref kiến trúc `H - LEVEL nn FLOOR PLAN.dwg`; bộ nhận ranh phòng của opentakeoff gắn vào ứng dụng của họ nên không gọi rời được |
| Đọc DWG | nền kiến trúc là xref ngoài nên hình dựng không có nền; chữ trong block thuộc tính đọc qua khung tên; chưa thử DWG có nhiều khung nhìn chồng nhau |
| Bảng danh mục đọc bằng OCR | số hiệu OCR phải đối chiếu với file thật trước khi kết luận "thiếu" |
| Nhiều trang/file | cả 736 tờ đều 1 trang; lõi mới đọc trang đầu — **chưa đo** ca nhiều trang |
| TCVN3/VISCII | bảng giải mã mới đối chứng trên VNI-Windows |
