# Đo tốc độ trước khi viết Rust (T16a, 22/12/2026)

Yêu cầu của chủ dự án: "rust lại tối ưu tốc độ lần sau". Nguyên tắc đã chốt: chỉ viết lại bước chậm mà Rust thật sự giúp, bản Python giữ làm chuẩn đối chiếu. Tài liệu này là số đo; **kết luận: không có bước nào đáng viết Rust**, vì lý do và cách tăng tốc đúng nằm ở mục 3 và 4.

## 1. Cách đo

Mỗi script đo **một lượt** bằng `cProfile` (`py -3.13 -m cProfile -o <tệp.prof> <script> …`, đặt `PYTHONIOENCODING=utf-8 PYTHONDONTWRITEBYTECODE=1`), ghi mọi đầu ra vào thư mục tạm của phiên (`…\scratchpad\t16\`). Gói hồ sơ, PDF và dữ liệu sổ tay chỉ đọc; sau các lượt đo không có tệp nào của chúng đổi mtime.

| # | Script | Lệnh đã chạy (rút gọn đường dẫn) |
|---|---|---|
| 1 | `scripts/quet_ho_so.py` | `quet_ho_so.py "D:\65.BIM-DAUTHAU-2026\OneDrive_2026-12-09\261102-DA1-TKKT MEP-phap ly" --ra t16\quet_out` |
| 2 | `extract_sotay.py` (gói sổ tay) | `extract_sotay.py "D:\61.SetupAgent-cde\Data Governance\So_Tay_BIM_HST_Chuong_1-9_Nam_2026.12.22.pdf" t16\sotay_out` |
| 3 | `kiem_tra.py` (gói sổ tay) | `kiem_tra.py "<cùng PDF>"` (dữ liệu mặc định của gói, chỉ đọc) |
| 4 | `scripts/lap_bep.py` | `lap_bep.py --du-an da1 --ra t16\bep.md` |
| 5 | `scripts/so_sanh_xlsx.py` | `so_sanh_xlsx.py nt_t22\DA1_v3_nt.xlsx nt_t22\DA1_v3b_nt.xlsx` (thoát mã 1 vì hai bản khác nhau: hành vi đúng của cổng) |

Phân loại thời gian tự thân (`tottime`) của từng hàm:

- **(a) thư viện C/bên thứ ba**: hàm nằm trong `site-packages` (PyMuPDF/mupdf, openpyxl…), hàm C do chúng gọi, zlib, hashlib.
- **(b) Python thuần của ta**: mã script, regex, ghép chuỗi, so khớp, stdlib thuần.
- **(c) I/O đĩa**: `os.stat`, `os.path.exists`, `scandir`, `open`, đọc ghi tệp.

Hạn chế của phép đo: (1) cProfile phóng đại theo số lệnh gọi hàm nhỏ (rõ nhất ở `so_sanh_xlsx.py`: 1,86 triệu lần `getattr`), nên phần (b) là **cận trên**; (2) thời gian chờ đĩa nằm bên trong một lệnh gọi C (PyMuPDF đọc tệp) được tính vào (a), không tách được sang (c).

## 2. Số đo

| Script | Giây (lượt cProfile) | Tổng tự thân | (a) thư viện C | (b) Python thuần | (c) I/O |
|---|---:|---:|---:|---:|---:|
| quet_ho_so | ≈ 65 (không ghi được đồng hồ tường; tổng tự thân 64,6) | 64,59 | 64,25 (99,5 %) | 0,29 (0,4 %) | 0,06 (0,1 %) |
| extract_sotay | 68 | 68,09 | 67,12 (98,6 %) | 0,93 (1,4 %) | 0,05 (0,1 %) |
| kiem_tra | 42 | 41,60 | 37,83 (90,9 %) | 0,41 (1,0 %) | 3,36 (8,1 %) |
| lap_bep | 0,68 | 0,46 | 0,05 (11 %) | 0,30 (65 %, chủ yếu nạp mô-đun) | 0,11 (24 %) |
| so_sanh_xlsx | 3,29 | 3,04 | 2,19 (72 %) | 0,79 (26 %, bị cProfile phóng đại) | 0,06 (2 %) |

Năm hàm tốn nhất của từng script (giây tự thân / số lần gọi):

- **quet_ho_so**: `pymupdf._extra.page_get_textpage` 49,83 / 219 · `fz_load_outline` 12,18 / 8 · `fz_open_document` 1,39 / 8 · `fz_load_page` 0,56 / 219 · `fz_lookup_metadata2` 0,12 / 88. Hàm của ta tốn nhất theo cumtime: `drawings.read_pdf` 64,27 (8 lần).
- **extract_sotay**: `fz_md5_pixmap2` 13,44 / 2.542 · `JM_make_textpage_dict` 11,21 / 627 · `page_get_textpage` 7,08 / 1.448 · `fz_run_display_list` 6,33 / 1.096 · `fz_save_pixmap_as_jpeg` 3,89 / 418. Hàm của ta theo cumtime: `doc_dong` 17,06 (331 lần), `anh_trang_tri` 8,07, `anh_noi_dung` 7,48 (296 lần).
- **kiem_tra**: `fz_md5_pixmap2` 14,42 / 2.542 · `JM_make_textpage_dict` 3,73 / 303 · `nt._path_exists` 3,19 / 830 (I/O) · `page_get_textpage` 1,90 / 1.769 · `ll_fz_get_pixmap_from_image_outparams_fn` 1,34 / 2.542. Hàm của ta theo cumtime: `anh_trang_tri` 8,70, `anh_noi_dung` 8,19 (hai hàm này nạp từ `extract_sotay.py`).
- **lap_bep**: `_io.open` 0,05 · `_mimetypes_read_windows_registry` 0,04 · `exec` 0,03 / 406 · `marshal.loads` 0,02 / 345 · `nt.stat` 0,02 / 1.557 (toàn bộ là nạp mô-đun và đọc tệp).
- **so_sanh_xlsx**: `getattr` 0,24 / 1.860.412 · `ke` 0,17 / 42 · `Serialisable.__hash__` 0,15 / 69.186 · `__eq__` 0,13 / 68.552 · `StyleDescriptor.__get__` 0,13 / 137.752 (openpyxl).

Số đo bổ sung, **không** chạy dưới cProfile:

- `chay_workflow.py --ho-so <gói>` lượt 1, bước `quet` (cùng gói, cùng đầu ra: so với lượt cProfile trùng từng trường trừ `ngay_quet`): **12,3 s**. Lượt cProfile trước đó 64,6 s. Chênh 5 lần; đoán là đĩa HDD lạnh so với đĩa đã nằm trong bộ nhớ đệm hệ điều hành (845 MB, 8 PDF): chưa tách được bằng phép đo vì chỉ có một lượt mỗi loại.
- Các bước khác của workflow trên DA1: `trich` 1,2–1,3 s, `kiem_trich` 0,3 s, `dung` 1,2 s, `tinh_lai` (Excel COM) 2,8 s ở lượt đo T18b và 10,2 s ở lượt đo này (dao động theo tải máy), `cong` 0,8 s, `web` 0,3 s, `luat` 0,7–0,8 s, `lich` 0,6 s (bị chặn). Cả chuỗi 27,6 s ở lượt 1 và 0,6 s ở lượt 2.

## 3. Bảng ứng viên Rust

Ngưỡng chủ dự án đặt: chỉ viết khi phần Python thuần ≥ 5 giây.

| Bước | Giây hiện tại | Phần Python thuần (giây, %) | Rust giảm tối đa (chỉ phần b) | Đáng không |
|---|---:|---:|---:|---|
| quet_ho_so | 12,3 (đĩa ấm) – 64,6 (đĩa lạnh, cProfile) | 0,29 (0,4 %) | ≤ 0,29 s | **Không**: 99,5 % là PyMuPDF đọc và dựng chữ trang PDF |
| extract_sotay | 68 | 0,93 (1,4 %) | ≤ 0,93 s (giảm 1,4 %) | **Không**: 98,6 % là PyMuPDF (băm điểm ảnh, dựng chữ, lưu JPEG) |
| kiem_tra | 42 | 0,41 (1,0 %) | ≤ 0,41 s | **Không**: 91 % là PyMuPDF, 8 % là I/O |
| lap_bep | 0,68 | 0,30 (65 %), nhưng là nạp mô-đun | ≤ 0,3 s trên tổng 0,68 s | **Không**: quá nhanh, Python phải khởi động dù thế nào |
| so_sanh_xlsx | 3,3 | 0,79 (26 %, cận trên) | ≤ 0,8 s | **Không**: 72 % là openpyxl; muốn nhanh phải bỏ openpyxl, tức viết lại bộ đọc xlsx |

**Không bước nào có phần Python thuần ≥ 5 giây** (lớn nhất là 0,93 s, thấp hơn ngưỡng 5 lần), nên theo yêu cầu **không viết bản Rust nào** và thư mục `rust/` không được tạo. Ngay cả khi Rust làm phần (b) nhanh vô hạn, thời gian chỉ giảm 0,4–1,4 % ở ba bước tốn nhiều giây nhất.

Thêm một lý do thực tế: kho crate ngoại tuyến của máy (`~/.cargo/registry`) chỉ có 12 crate (`serde_json`, `memchr`, `indexmap`, `itoa`, `hashbrown`, `serde_core`, …). Không có crate đọc PDF, đọc xlsx, `regex` hay `sha2`. Một bản Rust cho các bước PDF hoặc Excel phải tự viết bộ đọc PDF/xlsx (không khả thi) hoặc tải crate (chưa được phép). Viết cho phần (b) thì không đủ lợi để bù.

## 4. Cách tăng tốc đúng theo số đo (chưa làm, ngoài phạm vi T16a; ước lượng chưa đo)

1. **Đệm theo dấu vân ở workflow (đã có, nay có thêm bước `quet`)**. Trên DA1 lượt 2 bỏ qua `quet`: 12,3 s → 0,0 s (và 64,6 s → 0,0 s nếu đĩa lạnh). Dấu vân của `quet` là danh sách tệp + kích thước + mtime, không băm nội dung 297 tệp (845 MB); chi phí duyệt 297 tệp để tính dấu vân chưa đo riêng (bảng giây của bộ chạy chỉ tính thời gian chạy lệnh, ghi 0,0 s cho bước bỏ qua). Đánh đổi có chủ đích: sửa nội dung một tệp mà giữ nguyên kích thước và mtime thì không bị phát hiện (đã có test ghi lại điều này).
2. **Sổ tay: `fz_md5_pixmap2` 13,4 s trong `extract_sotay` (20 %) và 14,4 s trong `kiem_tra` (35 %), cùng 2.542 lần gọi.** Nguồn là `page.get_image_info(xrefs=True)` ở `anh_trang_tri` và `anh_noi_dung`; theo tài liệu PyMuPDF (nhớ lại, chưa tra lại với bản đang cài) tuỳ chọn `xrefs` buộc băm điểm ảnh từng ảnh để suy ra xref. `kiem_tra.py` băm lại đúng những ảnh mà `extract_sotay.py` đã băm. Ghi xref của từng ảnh vào `sotay_images.jsonl` (đã có sổ đăng ký ảnh) rồi cho `kiem_tra` đọc thay vì tính lại có thể bớt cỡ 14 s trên 42 s. Cần người bảo trì gói sổ tay quyết định.
3. **`kiem_tra`: `os.path.exists` 830 lần = 3,2 s** trên ổ HDD. Một lần `os.scandir` mỗi thư mục ảnh rồi tra trong bộ nhớ có thể gom về dưới 0,5 s.
4. **`quet_ho_so`: quét tăng dần theo từng PDF.** Hiện sửa một PDF là quét lại cả 8 PDF (12–65 s), trong đó `fz_load_outline` riêng 12,2 s khi mở 8 tệp. Dùng sổ đăng ký lần trước (`--truoc` đã có): PDF nào kích thước, mtime và họ mã tờ không đổi thì lấy lại kết quả, chỉ mở PDF đã đổi.

## 5. Chỗ tôi đoán

- Quy tắc phân loại (a)/(b)/(c) là quy tắc heuristic theo đường dẫn tệp và tên hàm C; hàm C do mã của ta gọi mà không thuộc nhóm I/O hay zlib/hashlib bị tính vào (b), nên (b) nếu có sai thì thiên về lớn hơn thực tế. Kết luận "không có ứng viên" vì thế chắc hơn con số.
- Chênh 64,6 s so với 12,3 s ở `quet` do đĩa lạnh/ấm là suy luận: không có lượt đo thứ ba để chứng minh. Dù nguyên nhân nào, phần Python thuần của `quet` chỉ 0,29 s.
- Giây tường của lượt `quet_ho_so` không in được (`bc` không có trên máy); dùng tổng tự thân 64,59 s làm số thay thế (với `extract_sotay` và `kiem_tra` tổng tự thân khớp giây tường 68 và 42 trong sai số 1 s).
- Ước lượng ở mục 4 chưa được đo và chưa thử.
