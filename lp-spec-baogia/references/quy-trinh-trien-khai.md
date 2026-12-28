# Quy trình triển khai BIM theo Sổ tay BIM của đơn vị

Tệp này do `scripts/quy_trinh_so_tay.py` sinh từ dữ liệu ở `D:\61.SetupAgent-cde\Data Governance\So_Tay_BIM_HST_AI`. Không sửa tay; sổ tay đổi bản thì chạy lại.

Cách đọc: mỗi dòng là một mục của sổ tay, đúng thứ tự trong sổ tay (cây mục, đối chiếu quan hệ `LA_BUOC_CUA` và `BUOC_KE_TIEP`). Tên mục in đậm là nguyên văn. Mã chunk viết rút gọn, bỏ tiền tố `sotay-bim-hst-2026.12.22::`. Câu đặt trong dấu nháy kép thẳng, đứng sau chữ **Trích** và mã chunk, là câu nguyên văn của chunk đó. Chữ nằm giữa hai dấu ngoặc kép góc là chữ chép từ ảnh lưu đồ.

Lưu đồ: **AI đọc ảnh, chưa có người duyệt**. Ô, mũi tên và trách nhiệm trong lưu đồ do mô hình ngôn ngữ chép từ ảnh (`sotay_flowcharts.jsonl`), chưa ai đối chiếu với ảnh; khi trích dẫn ra ngoài phải kèm nhãn này.

## Tóm tắt

| # | Quy trình (mục gốc) | Trang | Số mục | Số bước | Số chunk | Lưu đồ |
|---|---|---|---|---|---|---|
| 1 | 3.3.2 Vai trò và trách nhiệm (`3.3.2`) | 68–72 | 11 | 8 | 11 | 1 |
| 2 | 4.3.2 Hoạt động phối hợp (`4.3.2`) | 119–138 | 10 | 3 | 13 | 1 |
| 3 | 5.3.1 Kế thừa và phát triển từ mô hình thiết kế kỹ thuật (`5.3.1`) | 146–158 | 9 | 0 | 15 | 0 |
| 4 | 5.3.2 Kiểm soát xung đột thi công (`5.3.2`) | 159–185 | 12 | 9 | 17 | 1 |
| 5 | 5.3.3 Triển khai shop drawing hoàn thiện (`5.3.3`) | 186–201 | 16 | 9 | 23 | 1 |
| 6 | 5.3.5 Kiểm soát khối lượng (`5.3.5`) | 205–215 | 17 | 7 | 22 | 1 |
| 7 | 5.3.6 Xây dựng cơ sở dữ liệu hoàn công BIM (`5.3.6`) | 215–221 | 9 | 0 | 13 | 0 |
| 8 | 6.3 Quy trình triển khai hoàn công BIM và bàn giao (`6.3`) | 231–241 | 16 | 4 | 15 | 2 |
| 9 | 7.2 Phối hợp BIM – giai đoạn đấu thầu (`7.2`) | 259–265 | 6 | 0 | 9 | 0 |
| 10 | 7.3.2 Các bước phối hợp BIM (`7.3.2`) | 266–270 | 6 | 3 | 4 | 0 |
| | **Cộng** | | 112 | 43 | 142 | 7 |

## 1. 3.3.2 Vai trò và trách nhiệm

Mục gốc `3.3.2`, tr.68–72; đường dẫn: CHƯƠNG 3 – NGUYÊN LÝ SET UP BIM DỰ ÁN DESIGN & BUILD – GIAI ĐOẠN THIẾT KẾ CƠ SỞ › 3.3 Phương pháp phối hợp BIM – giai đoạn thiết kế cơ sở › 3.3.2 Vai trò và trách nhiệm.

- **3.3.2 Vai trò và trách nhiệm** · mục `3.3.2` · tr.68–72 · chunk: không có chunk riêng
  - **a) Sơ đồ phối hợp trong giai đoạn thiết kế cơ sở** · mục `3.3.2/a` · tr.68–69 · chunk: `3.3.2/a::t1` · Hình 22
  - **b) Lưu đồ thực hiện** · mục `3.3.2/b` · tr.70–72 · chunk: `B12::r1`, `3.3.2/b::t1` · Bảng 12
    - **Bước 1. Yêu cầu triển khai** · mục `3.3.2/b/B1` · tr.71 · chunk: `3.3.2/b/B1::t1`
    - **Bước 2. Chuyển giao thông tin, EIR (nếu có)** · mục `3.3.2/b/B2` · tr.71 · chunk: `3.3.2/b/B2::t1`
    - **Bước 3. Lựa chọn NTP thiết kế** · mục `3.3.2/b/B3` · tr.71 · chunk: `3.3.2/b/B3::t1`
    - **Bước 4. Lập kế hoạch triển khai BIM (BEP)** · mục `3.3.2/b/B4` · tr.71 · chunk: `3.3.2/b/B4::t1`
    - **Bước 5. Triển khai thiết kế** · mục `3.3.2/b/B5` · tr.72 · chunk: `3.3.2/b/B5::t1`
    - **Bước 6. Kiểm tra** · mục `3.3.2/b/B6` · tr.72 · chunk: `3.3.2/b/B6::t1`
    - **Bước 7. Phê duyệt** · mục `3.3.2/b/B7` · tr.72 · chunk: `3.3.2/b/B7::t1`
    - **Bước 8. Chuyển giao hồ sơ** · mục `3.3.2/b/B8` · tr.72 · chunk: `3.3.2/b/B8::t1`

### Lưu đồ Bảng 12 — Lưu đồ thực hiện phối hợp trong giai đoạn thiết kế cơ sở (tr.70)

**AI đọc ảnh, chưa có người duyệt.** Nguồn dữ liệu `B12::LD`; ảnh: `tables_img/B12-tr070.png`; bảng nằm ở mục `3.3.2/b`.

| Ô | Loại | Chữ trong ô | TT | Trách nhiệm |
|---|---|---|---|---|
| n1 | bat_dau | «Yêu cầu triển khai» | 1 | CĐT |
| n2 | buoc | «Chuyển giao thông tin, EIR (nếu có)» | 2 | PĐT, PQLTK |
| n3 | buoc | «Lựa chọn NTP thiết kế» | 3 | PQLTK |
| n4 | buoc | «Thống nhất Môi trường dữ liệu chung, BEP» | 4 | CĐT, BIM, PKTXD/CĐ, PĐT, PQLTK, NTPTK |
| n5 | buoc | «Triển khai thiết kế» | 5 | NTPTK |
| n6 | quyet_dinh | «Kiểm tra» | 6 | CĐT, BIM, PKTXD/CĐ, PĐT, PQLTK, NTPTK |
| n7 | quyet_dinh | «Phê duyệt» | 7 | CĐT |
| n8 | ket_thuc | «Chuyển giao hồ sơ» | 8 | BIM, PKTXD/CĐ, PĐT, PQLTK, NTPTK |

Mũi tên:

- n1 «Yêu cầu triển khai» → n2 «Chuyển giao thông tin, EIR (nếu có)»
- n2 «Chuyển giao thông tin, EIR (nếu có)» → n3 «Lựa chọn NTP thiết kế»
- n3 «Lựa chọn NTP thiết kế» → n4 «Thống nhất Môi trường dữ liệu chung, BEP»
- n4 «Thống nhất Môi trường dữ liệu chung, BEP» → n5 «Triển khai thiết kế»
- n5 «Triển khai thiết kế» → n6 «Kiểm tra»
- n6 «Kiểm tra» —[Đạt]→ n7 «Phê duyệt»
- n6 «Kiểm tra» —[Không đạt]→ n5 «Triển khai thiết kế»
- n7 «Phê duyệt» —[Duyệt]→ n8 «Chuyển giao hồ sơ»
- n7 «Phê duyệt» —[Không duyệt]→ n5 «Triển khai thiết kế»

## 2. 4.3.2 Hoạt động phối hợp

Mục gốc `4.3.2`, tr.119–138; đường dẫn: CHƯƠNG 4 – NGUYÊN LÝ SET UP BIM DỰ ÁN DESIGN & BUILD – GIAI ĐOẠN THIẾT KẾ KỸ THUẬT › 4.3 Phương pháp phối hợp BIM – giai đoạn thiết kế kỹ thuật › 4.3.2 Hoạt động phối hợp.

- **4.3.2 Hoạt động phối hợp** · mục `4.3.2` · tr.119–138 · chunk: không có chunk riêng
  - **a) Thống nhất quy ước triển khai** · mục `4.3.2/a` · tr.119–121 · chunk: `4.3.2/a::t1`, `B40::r1`, `B40::r2`, `B40::r3` · Bảng 40
  - **b) Sơ đồ các bên tham gia (tham khảo)** · mục `4.3.2/b` · tr.121–123 · chunk: `4.3.2/b::t1`
  - **c) Lưu đồ phối hợp và phân quyền trách nhiệm (tham khảo)** · mục `4.3.2/c` · tr.124 · chunk: `B41::r1` · Bảng 41
  - **d) Kiểm tra xung đột** · mục `4.3.2/d` · tr.125–126 · chunk: không có chunk riêng
    - **\* Va chạm mềm (Clearance clash)** · mục `4.3.2/d/s~1` · tr.125 · chunk: `4.3.2/d/s~1::t1` · Hình 34, Hình 35
    - **\* Va chạm cứng (Hard clash)** · mục `4.3.2/d/s~2` · tr.126 · chunk: `4.3.2/d/s~2::t1` · Hình 36, Hình 37
  - **e) Một số yêu cầu kiểm tra không gian kỹ thuật chính** · mục `4.3.2/e` · tr.127–135 · chunk: `B42::r1`, `B42::r2`, `4.3.2/e::t1` · Bảng 42 · Hình 38, Hình 39, Hình 40, Hình 41, Hình 42, Hình 43, Hình 44, Hình 45, Hình 46
  - **f) Một số yêu cầu kiểm tra mô hình chính** · mục `4.3.2/f` · tr.135–136 · chunk: `B43::r1` · Bảng 43
  - **g) Xử lý xung đột** · mục `4.3.2/g` · tr.137–138 · chunk: `4.3.2/g::t1` · Hình 47, Hình 48, Hình 49
    - Bước nằm trong chữ của chunk (Trích `4.3.2/g::t1` tr.137–138): "Bước 1. Phòng/Ban BIM đánh giá chất lượng mô hình và đưa ra các vấn đề phải xử lý (Hình 47)."
    - Bước nằm trong chữ của chunk (Trích `4.3.2/g::t1` tr.137–138): "Bước 2. Tổ chức cuộc họp với các bên liên quan (chủ đầu tư, tư vấn, nhà thầu phụ…) theo BEP và thống nhất các nội dung sau:"
    - Bước nằm trong chữ của chunk (Trích `4.3.2/g::t1` tr.137–138): "Bước 3. Phòng/Ban BIM kiểm tra chất lượng mô hình và đóng vấn đề khi đạt yêu cầu (Hình 49)."

### Lưu đồ Bảng 41 — Lưu đồ phối hợp và phân quyền trách nhiệm trong TKKT (tr.124)

**AI đọc ảnh, chưa có người duyệt.** Nguồn dữ liệu `B41::LD`; ảnh: `tables_img/B41-tr124.png`; bảng nằm ở mục `4.3.2/c`.

| Ô | Loại | Chữ trong ô | TT | Trách nhiệm |
|---|---|---|---|---|
| n1 | bat_dau | «Yêu cầu triển khai TKKT» | 1 | CĐT |
| n2 | buoc | «Tiếp nhận hồ sơ thiết kế cơ sở được phê duyệt» | 2 | PQLTK |
| n3 | buoc | «Kiểm tra, tổng hợp yêu cầu và vấn đề tồn đọng» | 3 | PQLTK, BIM, PKTXD/CĐ, PĐT, NTPTK |
| n4 | buoc | «Triển khai cho NTP thiết kế» | 4 | PQLTK, BIM |
| n5 | buoc | «Triển khai thiết kế kỹ thuật» | 5 | NTPTK |
| n6 | quyet_dinh | «Kiểm tra» | 6 | CĐT, BIM, PKTXD/CĐ, PĐT, PQLTK, NTPTK |
| n7 | quyet_dinh | «Phê duyệt» | 7 | CĐT |
| n8 | ket_thuc | «Chuyển giao hồ sơ» | 8 | BIM, PKTXD/CĐ, PĐT, PQLTK, NTPTK |

Mũi tên:

- n1 «Yêu cầu triển khai TKKT» → n2 «Tiếp nhận hồ sơ thiết kế cơ sở được phê duyệt»
- n2 «Tiếp nhận hồ sơ thiết kế cơ sở được phê duyệt» → n3 «Kiểm tra, tổng hợp yêu cầu và vấn đề tồn đọng»
- n3 «Kiểm tra, tổng hợp yêu cầu và vấn đề tồn đọng» → n4 «Triển khai cho NTP thiết kế»
- n4 «Triển khai cho NTP thiết kế» → n5 «Triển khai thiết kế kỹ thuật»
- n5 «Triển khai thiết kế kỹ thuật» → n6 «Kiểm tra»
- n6 «Kiểm tra» —[Đạt]→ n7 «Phê duyệt»
- n6 «Kiểm tra» —[Không đạt]→ n5 «Triển khai thiết kế kỹ thuật»
- n7 «Phê duyệt» —[Duyệt]→ n8 «Chuyển giao hồ sơ»
- n7 «Phê duyệt» —[Không duyệt]→ n5 «Triển khai thiết kế kỹ thuật»

## 3. 5.3.1 Kế thừa và phát triển từ mô hình thiết kế kỹ thuật

Mục gốc `5.3.1`, tr.146–158; đường dẫn: CHƯƠNG 5 – NGUYÊN LÝ SET UP BIM DỰ ÁN DESIGN & BUILD – GIAI ĐOẠN THI CÔNG › 5.3 Phương pháp phối hợp BIM – giai đoạn thi công › 5.3.1 Kế thừa và phát triển từ mô hình thiết kế kỹ thuật.

- **5.3.1 Kế thừa và phát triển từ mô hình thiết kế kỹ thuật** · mục `5.3.1` · tr.146–158 · chunk: không có chunk riêng
  - **a) Tổng quan** · mục `5.3.1/a` · tr.146 · chunk: `5.3.1/a::t1` · Hình 51
  - **b) Cập nhật BEP dự án** · mục `5.3.1/b` · tr.147–158 · chunk: không có chunk riêng
    - **\* Xác định mục tiêu BIM** · mục `5.3.1/b/s~1` · tr.147–148 · chunk: `5.3.1/b/s~1::t1`, `B47::r1`, `B47::r2` · Bảng 47
    - **\* Làm rõ mức độ chi tiết hình học (LOD-G)** · mục `5.3.1/b/s~2` · tr.148–155 · chunk: `5.3.1/b/s~2::t1`, `B48::r1`, `B49::r1`, `B50::r1`, `B51::r1`, `B52::r1` · Bảng 48, Bảng 49, Bảng 50, Bảng 51, Bảng 52
    - **\* Xây dựng quy trình phối hợp BIM** · mục `5.3.1/b/s~3` · tr.156 · chunk: `5.3.1/b/s~3::t1` · Hình 52
    - **\* Thống nhất môi trường dữ liệu chung (CDE)** · mục `5.3.1/b/s~4` · tr.157 · chunk: `5.3.1/b/s~4::t1` · Hình 53
    - **\* Kế hoạch phối hợp BIM** · mục `5.3.1/b/s~5` · tr.158 · chunk: `5.3.1/b/s~5::t1`, `B53::r1` · Bảng 53
    - **\* Quy định đặt tên tệp** · mục `5.3.1/b/s~6` · tr.158 · chunk: `5.3.1/b/s~6::t1`

## 4. 5.3.2 Kiểm soát xung đột thi công

Mục gốc `5.3.2`, tr.159–185; đường dẫn: CHƯƠNG 5 – NGUYÊN LÝ SET UP BIM DỰ ÁN DESIGN & BUILD – GIAI ĐOẠN THI CÔNG › 5.3 Phương pháp phối hợp BIM – giai đoạn thi công › 5.3.2 Kiểm soát xung đột thi công.

- **5.3.2 Kiểm soát xung đột thi công** · mục `5.3.2` · tr.159–185 · chunk: không có chunk riêng
  - **a) Lưu đồ phối hợp và phân quyền trách nhiệm (tham khảo)** · mục `5.3.2/a` · tr.159 · chunk: `B54::r1` · Bảng 54
  - **b) Các bước thực hiện kiểm soát xung đột** · mục `5.3.2/b` · tr.160–185 · chunk: `5.3.2/b::t1` · Hình 54
    - **Bước 1. Kiểm tra và cập nhật mô hình - Kiểm tra và cập nhật mô hình theo LOD-G quy định trong BEP** · mục `5.3.2/b/B1` · tr.161–162 · chunk: `5.3.2/b/B1::t1` · Hình 55, Hình 56, Hình 57
    - **Bước 2. Phân loại xung đột** · mục `5.3.2/b/B2` · tr.162–163 · chunk: `5.3.2/b/B2::t1`
    - **Bước 3. Phối hợp xung đột** · mục `5.3.2/b/B3` · tr.163 · chunk: `5.3.2/b/B3::t1`
    - **Bước 3.1. Phối hợp xung đột – tầng hầm** · mục `5.3.2/b/B3.1` · tr.164–166 · chunk: `5.3.2/b/B3.1::t1`, `B55::r1` · Bảng 55 · Hình 58
    - **Bước 3.2. Phối hợp xung đột – tầng gom, tầng chuyển, khối đế** · mục `5.3.2/b/B3.2` · tr.167–169 · chunk: `5.3.2/b/B3.2::t1`, `B56::r1` · Bảng 56 · Hình 59
    - **Bước 3.3. Phối hợp xung đột – tầng điển hình** · mục `5.3.2/b/B3.3` · tr.170–173 · chunk: `5.3.2/b/B3.3::t1`, `B57::r1` · Bảng 57 · Hình 60
    - **Bước 3.4. Phối hợp xung đột – tầng mái** · mục `5.3.2/b/B3.4` · tr.174–176 · chunk: `5.3.2/b/B3.4::t1`, `B58::r1` · Bảng 58 · Hình 61
    - **Bước 3.5. Phối hợp xung đột – các phòng kỹ thuật hệ thống chính** · mục `5.3.2/b/B3.5` · tr.177–185 · chunk: `5.3.2/b/B3.5::t1`, `B59::r1`, `B59::r2` · Bảng 59 · Hình 62
    - **Bước 4. Tạo Yêu cầu cung cấp thông tin (RFI) giải quyết xung đột và họp phối hợp (Hình 63)** · mục `5.3.2/b/B4` · tr.185 · chunk: `5.3.2/b/B4::t1` · Hình 63

### Lưu đồ Bảng 54 — Lưu đồ phối hợp và phân quyền trách nhiệm trong thi công (tr.159)

**AI đọc ảnh, chưa có người duyệt.** Nguồn dữ liệu `B54::LD`; ảnh: `tables_img/B54-tr159.png`; bảng nằm ở mục `5.3.2/a`.

| Ô | Loại | Chữ trong ô | TT | Trách nhiệm |
|---|---|---|---|---|
| n1 | bat_dau | «Mô hình BIM các bộ môn» | 1 | PQLTK |
| n2 | buoc | «Kiểm tra và cập nhật mô hình» | 2 | BCH |
| n3 | buoc | «Phối hợp mô hình đa bộ môn» | 3 | BCH |
| n4 | quyet_dinh | «Kiểm tra xung đột» | 5 | BCH, BIM |
| n5 | buoc | «Tạo Report» | 5 | BCH, BIM |
| n6 | buoc | «Họp phối hợp mô hình» | 4 | CĐT, TVTK, TVGS, BCH, BIM |
| n7 | buoc | «Đệ trình RFI» | 3 | BCH |
| n8 | ket_thuc | «Mô hình Combine» | 6 | BCH |

Mũi tên:

- n1 «Mô hình BIM các bộ môn» → n2 «Kiểm tra và cập nhật mô hình»
- n2 «Kiểm tra và cập nhật mô hình» → n3 «Phối hợp mô hình đa bộ môn»
- n3 «Phối hợp mô hình đa bộ môn» → n4 «Kiểm tra xung đột»
- n4 «Kiểm tra xung đột» —[Không đạt]→ n5 «Tạo Report»
- n4 «Kiểm tra xung đột» —[Đạt]→ n8 «Mô hình Combine»
- n5 «Tạo Report» → n6 «Họp phối hợp mô hình»
- n6 «Họp phối hợp mô hình» → n7 «Đệ trình RFI»
- n7 «Đệ trình RFI» → n2 «Kiểm tra và cập nhật mô hình»

## 5. 5.3.3 Triển khai shop drawing hoàn thiện

Mục gốc `5.3.3`, tr.186–201; đường dẫn: CHƯƠNG 5 – NGUYÊN LÝ SET UP BIM DỰ ÁN DESIGN & BUILD – GIAI ĐOẠN THI CÔNG › 5.3 Phương pháp phối hợp BIM – giai đoạn thi công › 5.3.3 Triển khai shop drawing hoàn thiện.

- **5.3.3 Triển khai shop drawing hoàn thiện** · mục `5.3.3` · tr.186–201 · chunk: không có chunk riêng
  - **a) Mục tiêu** · mục `5.3.3/a` · tr.186 · chunk: `5.3.3/a::t1`
  - **b) Yêu cầu triển khai** · mục `5.3.3/b` · tr.186–196 · chunk: không có chunk riêng
    - **\* Công tác hồ sơ** · mục `5.3.3/b/s~1` · tr.186–191 · chunk: `5.3.3/b/s~1::t1`, `B60::r1`, `B60::r2`, `B60::r3`, `B60::r4`, `B60::r5` · Bảng 60
    - **\* Lập bảng tiến độ** · mục `5.3.3/b/s~2` · tr.192 · chunk: `5.3.3/b/s~2::t1`, `B61::r1` · Bảng 61
    - **\* Công tác mô hình** · mục `5.3.3/b/s~3` · tr.192–196 · chunk: `5.3.3/b/s~3::t1`, `B62::r1`, `B62::r2` · Bảng 62
  - **c) Quy trình triển khai shop drawing hoàn thiện** · mục `5.3.3/c` · tr.197–201 · chunk: `B63::r1`, `5.3.3/c::t1` · Bảng 63
    - **Bước 1. Khởi tạo mô hình shop drawing** · mục `5.3.3/c/B1` · tr.198 · chunk: `5.3.3/c/B1::t1`
    - **Bước 2. Link mô hình kết cấu** · mục `5.3.3/c/B2` · tr.198 · chunk: `5.3.3/c/B2::t1`
    - **Bước 3. Thiết lập mô hình theo yêu cầu thi công** · mục `5.3.3/c/B3` · tr.198 · chunk: `5.3.3/c/B3::t1`
    - **Bước 4. Phối hợp lỗ mở MEP và thiết bị vệ sinh** · mục `5.3.3/c/B4` · tr.199 · chunk: `5.3.3/c/B4::t1` · Hình 64
    - **Bước 5. Triển khai shop drawing và xuất bản vẽ chi tiết** · mục `5.3.3/c/B5` · tr.199–201 · chunk: `5.3.3/c/B5::t1` · Hình 65, Hình 66, Hình 67
    - **Bước 6. Kiểm tra** · mục `5.3.3/c/B6` · tr.201 · chunk: `5.3.3/c/B6::t1`
    - **Bước 7. Trình duyệt** · mục `5.3.3/c/B7` · tr.201 · chunk: `5.3.3/c/B7::t1`
    - **Bước 8. Phát hành bản vẽ thi công** · mục `5.3.3/c/B8` · tr.201 · chunk: `5.3.3/c/B8::t1`
    - **Bước 9. Lưu hồ sơ** · mục `5.3.3/c/B9` · tr.201 · chunk: `5.3.3/c/B9::t1`

### Lưu đồ Bảng 63 — Lưu đồ quy trình triển khai shop drawing hoàn thiện (tr.197)

**AI đọc ảnh, chưa có người duyệt.** Nguồn dữ liệu `B63::LD`; ảnh: `tables_img/B63-tr197.png`; bảng nằm ở mục `5.3.3/c`.

| Ô | Loại | Chữ trong ô | TT | Trách nhiệm |
|---|---|---|---|---|
| n1 | bat_dau | «Bắt đầu» | 0 | BCH |
| n2 | buoc | «Khởi tạo mô hình Shop từ Template» | 1 | BCH |
| n3 | buoc | «Link mô hình Kết cấu» | 2 | BCH |
| n4 | buoc | «Thiết lập mô hình theo yêu cầu thi công» | 3 | BCH |
| n5 | buoc | «Phối hợp lỗ mở MEP & Thiết bị vệ sinh» | 4 | BCH |
| n6 | buoc | «Shop drawing và xuất bản vẽ chi tiết» | 5 | BCH |
| n7 | quyet_dinh | «Kiểm tra» | 6 | BCH |
| n8 | quyet_dinh | «Trình duyệt» | 7 | TVTK, CĐT |
| n9 | buoc | «Phát hành bản vẽ thi công» | 8 | BCH |
| n10 | ket_thuc | «Lưu hồ sơ» | 9 | BCH |

Mũi tên:

- n1 «Bắt đầu» → n2 «Khởi tạo mô hình Shop từ Template»
- n2 «Khởi tạo mô hình Shop từ Template» → n3 «Link mô hình Kết cấu»
- n3 «Link mô hình Kết cấu» → n4 «Thiết lập mô hình theo yêu cầu thi công»
- n4 «Thiết lập mô hình theo yêu cầu thi công» → n5 «Phối hợp lỗ mở MEP & Thiết bị vệ sinh»
- n5 «Phối hợp lỗ mở MEP & Thiết bị vệ sinh» → n6 «Shop drawing và xuất bản vẽ chi tiết»
- n6 «Shop drawing và xuất bản vẽ chi tiết» → n7 «Kiểm tra»
- n7 «Kiểm tra» —[Đạt]→ n8 «Trình duyệt»
- n7 «Kiểm tra» —[Không đạt]→ n6 «Shop drawing và xuất bản vẽ chi tiết»
- n8 «Trình duyệt» —[Đạt]→ n9 «Phát hành bản vẽ thi công»
- n8 «Trình duyệt» —[Không đạt]→ n6 «Shop drawing và xuất bản vẽ chi tiết»
- n9 «Phát hành bản vẽ thi công» → n10 «Lưu hồ sơ»

## 6. 5.3.5 Kiểm soát khối lượng

Mục gốc `5.3.5`, tr.205–215; đường dẫn: CHƯƠNG 5 – NGUYÊN LÝ SET UP BIM DỰ ÁN DESIGN & BUILD – GIAI ĐOẠN THI CÔNG › 5.3 Phương pháp phối hợp BIM – giai đoạn thi công › 5.3.5 Kiểm soát khối lượng.

- **5.3.5 Kiểm soát khối lượng** · mục `5.3.5` · tr.205–215 · chunk: không có chunk riêng
  - **a) Phạm vi ứng dụng** · mục `5.3.5/a` · tr.205–207 · chunk: `B64::r1`, `B64::r2` · Bảng 64
  - **b) Mục tiêu ứng dụng BIM quản lý khối lượng** · mục `5.3.5/b` · tr.207 · chunk: `5.3.5/b::t1`
  - **c) Mô hình khối lượng dùng chung** · mục `5.3.5/c` · tr.208–209 · chunk: `5.3.5/c::t1`, `B65::r1` · Bảng 65
  - **d) Yêu cầu triển khai** · mục `5.3.5/d` · tr.209 · chunk: `5.3.5/d::t1`
  - **a) Xử lý hình học - Chung cho các bộ môn:** · mục `5.3.5/a~2` · tr.209–210 · chunk: `5.3.5/a~2::t1`
  - **b) Chuẩn hóa và bổ sung tham số dữ liệu** · mục `5.3.5/b~2` · tr.210 · chunk: `5.3.5/b~2::t1`
  - **c) Quy tắc giao cắt hình học** · mục `5.3.5/c~2` · tr.210–211 · chunk: `5.3.5/c~2::t1`, `B66::r1` · Bảng 66 · Hình 73
  - **e) Quy trình kiểm soát khối lượng** · mục `5.3.5/e` · tr.212–214 · chunk: `B67::r1`, `5.3.5/e::t1` · Bảng 67
    - **Bước 1. Tiếp nhận mô hình** · mục `5.3.5/e/B1` · tr.213 · chunk: `5.3.5/e/B1::t1`, `B68::r1` · Bảng 68
    - **Bước 2. Thống nhất quy tắc đo bóc** · mục `5.3.5/e/B2` · tr.213 · chunk: `5.3.5/e/B2::t1`
    - **Bước 3. Xử lý hình học và chuẩn hóa tham số dữ liệu** · mục `5.3.5/e/B3` · tr.213–214 · chunk: `5.3.5/e/B3::t1`
    - **Bước 4. Thiết lập bảng thống kê khối lượng** · mục `5.3.5/e/B4` · tr.214 · chunk: `5.3.5/e/B4::t1`
    - **Bước 5. Thiết lập công thức tính toán mở rộng** · mục `5.3.5/e/B5` · tr.214 · chunk: `5.3.5/e/B5::t1`
    - **Bước 6. Kiểm tra trực quan** · mục `5.3.5/e/B6` · tr.214 · chunk: `5.3.5/e/B6::t1`
    - **Bước 7. Trích xuất khối lượng và chuyển giao** · mục `5.3.5/e/B7` · tr.214 · chunk: `5.3.5/e/B7::t1` · Hình 74
  - **f) Tham số dữ liệu** · mục `5.3.5/f` · tr.215 · chunk: `5.3.5/f::t1`, `B69::r1` · Bảng 69

### Lưu đồ Bảng 67 — Lưu đồ quy trình kiểm soát khối lượng (tr.212)

**AI đọc ảnh, chưa có người duyệt.** Nguồn dữ liệu `B67::LD`; ảnh: `tables_img/B67-tr212.png`; bảng nằm ở mục `5.3.5/e`.

| Ô | Loại | Chữ trong ô | TT | Trách nhiệm |
|---|---|---|---|---|
| n1 | bat_dau | «Tiếp nhận mô hình» | 1 | BCH |
| n2 | buoc | «Thống nhất quy tắc đo bóc» | 2 | BCH, QS, Đấu thầu |
| n3 | buoc | «Xử lý hình học & chuẩn hóa tham biến dữ liệu» | 3 | BCH |
| n4 | buoc | «Thiết lập bảng thống kê khối lượng» | 4 | BCH |
| n5 | buoc | «Thiết lập công thức tính toán mở rộng» | 5 | BCH |
| n6 | quyet_dinh | «Kiểm chứng trực quan» | 6 | BCH |
| n7 | buoc | «Cập nhật mô hình» | 6 | BCH |
| n8 | buoc | «Trích xuất khối lượng & chuyển giao» | 7 | BCH, QS |

Mũi tên:

- n1 «Tiếp nhận mô hình» → n2 «Thống nhất quy tắc đo bóc»
- n2 «Thống nhất quy tắc đo bóc» → n3 «Xử lý hình học & chuẩn hóa tham biến dữ liệu»
- n3 «Xử lý hình học & chuẩn hóa tham biến dữ liệu» → n4 «Thiết lập bảng thống kê khối lượng»
- n4 «Thiết lập bảng thống kê khối lượng» → n5 «Thiết lập công thức tính toán mở rộng»
- n5 «Thiết lập công thức tính toán mở rộng» → n6 «Kiểm chứng trực quan»
- n6 «Kiểm chứng trực quan» —[Không đạt]→ n7 «Cập nhật mô hình»
- n7 «Cập nhật mô hình» → n3 «Xử lý hình học & chuẩn hóa tham biến dữ liệu»
- n6 «Kiểm chứng trực quan» —[Đạt]→ n8 «Trích xuất khối lượng & chuyển giao»

## 7. 5.3.6 Xây dựng cơ sở dữ liệu hoàn công BIM

Mục gốc `5.3.6`, tr.215–221; đường dẫn: CHƯƠNG 5 – NGUYÊN LÝ SET UP BIM DỰ ÁN DESIGN & BUILD – GIAI ĐOẠN THI CÔNG › 5.3 Phương pháp phối hợp BIM – giai đoạn thi công › 5.3.6 Xây dựng cơ sở dữ liệu hoàn công BIM.

- **5.3.6 Xây dựng cơ sở dữ liệu hoàn công BIM** · mục `5.3.6` · tr.215–221 · chunk: không có chunk riêng
  - **a) Thống nhất LOD-G theo BEP phê duyệt** · mục `5.3.6/a` · tr.215 · chunk: `5.3.6/a::t1`
  - **b) Thống nhất LOD-I theo BEP phê duyệt** · mục `5.3.6/b` · tr.215–218 · chunk: `5.3.6/b::t1`, `B70::r1`, `B70::r2`, `B70::r3` · Bảng 70
  - **c) Tạo tệp tham số Shared Parameter từ LOD-I** · mục `5.3.6/c` · tr.219 · chunk: `5.3.6/c::t1` · Hình 75
  - **d) Thống nhất quy định đặt tên Family** · mục `5.3.6/d` · tr.219–220 · chunk: `5.3.6/d::t1`, `B71::r1`, `B71::r2` · Bảng 71
  - **e) Gán tham số Shared Parameter vào dự án (Project Parameters)** · mục `5.3.6/e` · tr.221 · chunk: `5.3.6/e::t1` · Hình 76
  - **f) Phát triển và cập nhật LOD-G** · mục `5.3.6/f` · tr.221 · chunk: `5.3.6/f::t1`
  - **g) Thu thập dữ liệu LOD-I** · mục `5.3.6/g` · tr.221 · chunk: `5.3.6/g::t1`
  - **h) Đồng bộ lưu trữ trên CDE** · mục `5.3.6/h` · tr.221 · chunk: `5.3.6/h::t1`

## 8. 6.3 Quy trình triển khai hoàn công BIM và bàn giao

Mục gốc `6.3`, tr.231–241; đường dẫn: CHƯƠNG 6 – NGUYÊN LÝ SET UP BIM DỰ ÁN DESIGN & BUILD – GIAI ĐOẠN HOÀN CÔNG VÀ BÀN GIAO › 6.3 Quy trình triển khai hoàn công BIM và bàn giao.

- **6.3 Quy trình triển khai hoàn công BIM và bàn giao** · mục `6.3` · tr.231–241 · chunk: không có chunk riêng
  - **6.3.1 Hoàn công hình học** · mục `6.3.1` · tr.231–235 · chunk: không có chunk riêng
    - **a) Quy trình tổng thể** · mục `6.3.1/a` · tr.231–232 · chunk: `B75::r1` · Bảng 75
    - **b) Công tác hồ sơ** · mục `6.3.1/b` · tr.233 · chunk: `6.3.1/b::t1`
    - **c) Công tác mô hình** · mục `6.3.1/c` · tr.233–235 · chunk: không có chunk riêng
      - **\* Cập nhật mô hình theo hồ sơ phê duyệt** · mục `6.3.1/c/s~1` · tr.233 · chunk: `6.3.1/c/s~1::t1`
      - **\* Cập nhật mô hình theo thực tế thi công** · mục `6.3.1/c/s~2` · tr.233–234 · chunk: `6.3.1/c/s~2::t1`, `BX1::r1` · bảng không đánh số BX1 · Hình 78
      - **\* Mô hình hoàn công hình học** · mục `6.3.1/c/s~3` · tr.235 · chunk: `6.3.1/c/s~3::t1` · Hình 79
  - **6.3.2 Hoàn công phi hình học** · mục `6.3.2` · tr.236–241 · chunk: không có chunk riêng
    - **a) Quy trình tổng thể** · mục `6.3.2/a` · tr.236 · chunk: `B76::r1` · Bảng 76
    - **b) Công tác hồ sơ** · mục `6.3.2/b` · tr.237–239 · chunk: không có chunk riêng
      - **\* Tổng hợp các trường thông tin phi hình học** · mục `6.3.2/b/s~1` · tr.237–239 · chunk: `6.3.2/b/s~1::t1`, `B77::r1`, `B78::r1`, `B79::r1`, `B80::r1` · Bảng 77, Bảng 78, Bảng 79, Bảng 80
    - **c) Công tác mô hình** · mục `6.3.2/c` · tr.240–241 · chunk: không có chunk riêng
      - **\* Các bước nhập thông tin phi hình học** · mục `6.3.2/c/s~1` · tr.240 · chunk: `6.3.2/c/s~1::t1` · Hình 80
        - Bước nằm trong chữ của chunk (Trích `6.3.2/c/s~1::t1` tr.240): "Bước 1. Tạo các bảng thống kê trong mô hình tương ứng với dữ liệu hoàn công (Hình 80)."
      - **Bước 2. Dùng công cụ Export Excel để xuất bảng thống kê từ mô** · mục `6.3.2/c/B2` · tr.240 · chunk: `6.3.2/c/B2::t1` · Hình 81
        - Bước nằm trong chữ của chunk (Trích `6.3.2/c/B2::t1` tr.240): "Bước 3. Sau khi điền đầy đủ thông tin, sử dụng công cụ Import Excel để chèn tệp Excel vào lại mô hình."
      - **Bước 4. Kiểm tra thông tin phi hình học đã được chèn vào trong** · mục `6.3.2/c/B4` · tr.241 · chunk: `6.3.2/c/B4::t1` · Hình 82

### Lưu đồ Bảng 75 — Quy trình tổng thể hoàn công hình học (tr.231–232)

**AI đọc ảnh, chưa có người duyệt.** Nguồn dữ liệu `B75::LD`; ảnh: `tables_img/B75-tr231.png`, `tables_img/B75-tr232.png`; bảng nằm ở mục `6.3.1/a`.

| Ô | Loại | Chữ trong ô | TT | Trách nhiệm |
|---|---|---|---|---|
| n1 | bat_dau | «Hoàn công hình học» |  |  |
| n2 | buoc | «Cập nhật mô hình theo hồ sơ phê duyệt» |  |  |
| n3 | quyet_dinh | «Nghiệm thu» |  |  |
| n4 | buoc | «Cập nhật mô hình theo thực tế thi công» |  |  |
| n5 | quyet_dinh | «Nghiệm thu» |  |  |
| n6 | ket_thuc | «Chốt biên bản nghiệm thu» |  |  |

Mũi tên:

- n1 «Hoàn công hình học» → n2 «Cập nhật mô hình theo hồ sơ phê duyệt»
- n2 «Cập nhật mô hình theo hồ sơ phê duyệt» → n3 «Nghiệm thu»
- n3 «Nghiệm thu» —[Không đạt]→ n2 «Cập nhật mô hình theo hồ sơ phê duyệt»
- n3 «Nghiệm thu» —[Đạt]→ n4 «Cập nhật mô hình theo thực tế thi công»
- n4 «Cập nhật mô hình theo thực tế thi công» → n5 «Nghiệm thu»
- n5 «Nghiệm thu» —[Không đạt]→ n4 «Cập nhật mô hình theo thực tế thi công»
- n5 «Nghiệm thu» —[Đạt]→ n6 «Chốt biên bản nghiệm thu»

Ghi chú của người chép (nguyên văn trong `unreadable` hoặc cờ `unsure`):

- Không ghép được ô lưu đồ với ô Trách nhiệm: ở tr.231 hàng TT 00 (BCH) có ô lưu đồ trống, toàn bộ hình lưu đồ (6 ô) nằm ở tr.232 và chỉ có 5 hàng TT 01–05 đi kèm. Theo vị trí trên ảnh thì «Hoàn công hình học» đứng cùng hàng 01, «Chốt biên bản nghiệm thu» và «Nghiệm thu» lần hai cùng đứng trong hàng 05; theo cách ghép của Bảng 76 (cùng cấu trúc, đủ 6 hàng 00–05) thì «Hoàn công hình học» thuộc hàng 00. Hai cách ghép cho kết quả khác nhau nên để trống, chờ người duyệt.

### Lưu đồ Bảng 76 — Quy trình tổng thể hoàn công phi hình học (tr.236)

**AI đọc ảnh, chưa có người duyệt.** Nguồn dữ liệu `B76::LD`; ảnh: `tables_img/B76-tr236.png`; bảng nằm ở mục `6.3.2/a`.

| Ô | Loại | Chữ trong ô | TT | Trách nhiệm |
|---|---|---|---|---|
| n1 | bat_dau | «Hoàn công phi hình học» | 00 | BCH |
| n2 | buoc | «Tổng hợp các trường thông tin phi hình học» | 01 | GS BIM, QAQC |
| n3 | quyet_dinh | «Nghiệm thu» | 02 | TVGS, CĐT |
| n4 | buoc | «Nhập phi hình học vào mô hình hình học» | 03 | GS BIM |
| n5 | quyet_dinh | «Nghiệm thu» | 04 | TVGS, CĐT |
| n6 | ket_thuc | «Chốt biên bản nghiệm thu» | 05 | BCH, TVGS, CĐT |

Mũi tên:

- n1 «Hoàn công phi hình học» → n2 «Tổng hợp các trường thông tin phi hình học»
- n2 «Tổng hợp các trường thông tin phi hình học» → n3 «Nghiệm thu»
- n3 «Nghiệm thu» —[Không đạt]→ n2 «Tổng hợp các trường thông tin phi hình học»
- n3 «Nghiệm thu» —[Đạt]→ n4 «Nhập phi hình học vào mô hình hình học»
- n4 «Nhập phi hình học vào mô hình hình học» → n5 «Nghiệm thu»
- n5 «Nghiệm thu» —[Không đạt]→ n4 «Nhập phi hình học vào mô hình hình học»
- n5 «Nghiệm thu» —[Đạt]→ n6 «Chốt biên bản nghiệm thu»

## 9. 7.2 Phối hợp BIM – giai đoạn đấu thầu

Mục gốc `7.2`, tr.259–265; đường dẫn: CHƯƠNG 7 – NGUYÊN LÝ SET UP BIM DỰ ÁN BID BUILD › 7.2 Phối hợp BIM – giai đoạn đấu thầu.

- **7.2 Phối hợp BIM – giai đoạn đấu thầu** · mục `7.2` · tr.259–265 · chunk: không có chunk riêng
  - **7.2.1 Phối hợp BIM trong hồ sơ dự thầu** · mục `7.2.1` · tr.259–260 · chunk: `7.2.1::t1`, `B86::r1`, `B87::r1` · Bảng 86, Bảng 87
  - **7.2.2 Trường hợp 1 – Chủ đầu tư có yêu cầu BIM rõ ràng** · mục `7.2.2` · tr.260–264 · chunk: không có chunk riêng
    - **a) Lập danh mục yêu cầu** · mục `7.2.2/a` · tr.260–262 · chunk: `7.2.2/a::t1`, `B88::r1` · Bảng 88
    - **b) Những lưu ý khi báo giá triển khai BIM** · mục `7.2.2/b` · tr.262–264 · chunk: `7.2.2/b::t1`, `B89::r1` · Bảng 89
  - **7.2.3 Trường hợp 2 – Chủ đầu tư có yêu cầu BIM nhưng chưa rõ ràng** · mục `7.2.3` · tr.265 · chunk: `7.2.3::t1`, `B90::r1` · Bảng 90

## 10. 7.3.2 Các bước phối hợp BIM

Mục gốc `7.3.2`, tr.266–270; đường dẫn: CHƯƠNG 7 – NGUYÊN LÝ SET UP BIM DỰ ÁN BID BUILD › 7.3 Phối hợp BIM – giai đoạn thi công › 7.3.2 Các bước phối hợp BIM.

- **7.3.2 Các bước phối hợp BIM** · mục `7.3.2` · tr.266–270 · chunk: không có chunk riêng
  - **a) Trường hợp 1 – Dự án đã có yêu cầu BIM rõ ràng** · mục `7.3.2/a` · tr.266 · chunk: `7.3.2/a::t1`
    - Bước nằm trong chữ của chunk (Trích `7.3.2/a::t1` tr.266): "Bước 1. Đệ trình BEP thi công với Tư vấn và Chủ đầu tư để thống nhất các nội dung thực hiện BIM trước khi bắt đầu triển khai."
    - Bước nằm trong chữ của chunk (Trích `7.3.2/a::t1` tr.266): "Bước 2. Triển khai mô hình BIM:"
    - Bước nằm trong chữ của chunk (Trích `7.3.2/a::t1` tr.266): "Bước 3. Phương pháp phối hợp BIM: (tham khảo chi tiết nội dung Mục 5.3, Chương 5)."
  - **b) Trường hợp 2 – Dự án có yêu cầu BIM nhưng chưa rõ ràng** · mục `7.3.2/b` · tr.266–270 · chunk: không có chunk riêng
    - **\* Yêu cầu “LOD-G 400” nhưng chưa rõ mức độ chi tiết từng cấu kiện** · mục `7.3.2/b/s~1` · tr.266–267 · chunk: `7.3.2/b/s~1::t1`
    - **\* Yêu cầu “hoàn công BIM” nhưng chưa rõ mức độ thông tin “LOD-I” từng cấu kiện** · mục `7.3.2/b/s~2` · tr.267 · chunk: `7.3.2/b/s~2::t1`
    - **\* Yêu cầu “áp dụng BIM 4D, 5D” nhưng chưa rõ phạm vi thực hiện** · mục `7.3.2/b/s~3` · tr.267–270 · chunk: `7.3.2/b/s~3::t1` · Hình 83, Hình 84, Hình 85, Hình 86

