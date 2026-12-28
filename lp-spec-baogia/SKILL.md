---
name: lp-spec-baogia
description: Phân tích gói hồ sơ bản vẽ và lập báo giá công tác BIM theo Sổ tay BIM của đơn vị — quản lý bản vẽ, phạm vi (scope) theo LOD, điều khoản, lộ trình, thanh toán theo đợt kiểu QS, form báo giá mẫu chuẩn có logo, khung BEP, web tương tác và lab 3D. Dùng khi nghe "/lp-spec-baogia", "báo giá BIM", "lập báo giá mô hình", "phân tích bản vẽ để báo giá", "báo giá 3 option", "bảng thanh toán theo đợt", "scope LOD 350", "kiểm tra báo giá BIM", "khung BEP", "xếp lịch dựng mô hình", "tiến độ căn hộ", "tiến độ combine trục riser", "lab báo giá", "mail báo giá", "giải trình báo giá", "sao option chênh ít".
---

# lp-spec-baogia — từ gói bản vẽ tới file báo giá BIM có công thức

## Khi nào chạy
Có một gói hồ sơ thiết kế (PDF, DWG, RVT) và cần ra file Excel báo giá BIM: báo giá theo form mẫu chuẩn, phạm vi, thanh toán theo đợt, lộ trình, kèm web tương tác cùng số. Cũng dùng để kiểm lại một báo giá BIM đã có.

## Các bước
Mọi lệnh chạy bằng `py -3.13` trong thư mục skill. Mã lõi ở `core/lp_baogia/`, số liệu từng dự án ở `du_an/<mã>.py`. Chi tiết từng ô, từng công thức: `README.md`, `references/GUIDELINE.md`; kiến trúc, pipeline, dataflow: `references/KIEN-TRUC.md` (sinh từ mã). Sổ việc: `TASKS.md`.

1. **Đọc căn cứ**: `references/can-cu-so-tay.md`, `references/dieu-khoan-va-don-gia.md`, `references/quy-trinh-trien-khai.md` (quy trình phối hợp, BEP theo sổ tay), `references/luat-tu-sua-tay.md` (22 luật rút từ các lần anh Long sửa).
2. **Quản lý bản vẽ**: `scripts/quet_ho_so.py "<gói hồ sơ>" --ra "<thư mục>" [--truoc <sổ lần trước>]` → số tờ, DWG thiếu, bộ môn thiếu, thay đổi.
3. **Số liệu dự án**: chép `du_an/mau.py` (3 phương án, 4 hệ) hoặc `du_an/mau2.py` (2 phương án, 5 hệ, 1 tháp), số tính tay được, bản đầy đủ xem `du_an/da1.py`, thành `du_an/<mã>.py`; khai Excel nguồn ở `du_an/<mã>_nguon.json`, rồi `scripts/sinh_du_an.py --du-an <mã> --trich <thư mục trích> --ra <nháp.py>` sinh nháp bảng tầng, số căn, đơn giá kèm ô nguồn (`--doi-chieu` so với số đang gõ; câu chữ vẫn tự viết). Mỗi số có nguồn và trạng thái (đã nêu / GIẢ ĐỊNH / chờ chốt).
4. **Chạy trọn chuỗi một lệnh**: `scripts/chay_workflow.py --du-an <mã> --ra "<thư mục làm việc>" [--ho-so "<gói hồ sơ>"]` = quét hồ sơ → trích Excel nguồn → đối chiếu số gõ tay → dựng Excel → Excel tính lại → cổng G1–G6 → kiểm 22 luật → máy thử sai mọi ô nhập → kịch bản nghiệm thu số tính tay (`du_an/<mã>_kich_ban.json`) → tách bản gửi CĐT → xuất dữ liệu web → thử web trên trình duyệt → đóng web thành một tệp → đối chiếu tổng ba nơi (nội bộ, bản gửi, web) → xếp lịch. Bước không đổi đầu vào thì bỏ qua; mã thoát 0 đạt · 1 có bước đỏ · 2 có bước bị chặn (thiếu dữ liệu).
   Chạy rời từng bước khi cần: `trich_excel.py`, `kiem_trich.py`, `lap_bao_gia.py --du-an <mã> --ra <xlsx>`, `tinh_lai.ps1 -Path <xlsx> -Luu`, `kiem_bao_gia.py <xlsx>`, `kiem_nhap_sai.py <xlsx>` (máy gõ sai vào từng ô nhập), `kiem_luat.py <xlsx>`, `xuat_web.py`, `xep_lich.py` (`--tu-excel <xlsx>` đọc năng suất, số người, ngày bắt đầu từ các ô nhập của `LO_TRINH`), `can_chinh_gia.py` (đề xuất đơn giá đạt tổng mục tiêu trong biên; chỉ đề xuất, không ghi vào file).
5. **Thử thanh toán** (không `-Luu`): `tinh_lai.ps1 -Dat "THANH_TOAN!P2=3;THANH_TOAN!P3=2" -Doc "…"`, ít nhất một kịch bản cố ý sai (chưa đạt mốc, lịch không đủ 100 %, nhập đè đã thanh toán vượt), xem ô Kiểm 1–5 có tố cáo.
6. **Khung BEP và quy trình**: `scripts/lap_bep.py --du-an <mã> --ra <md>` (trích nguyên văn sổ tay, chỗ thiếu ghi "CHƯA CÓ").
7. **Web tương tác**: mở `web/index.html` (thẻ `<lp-bao-gia du-an="<mã>">`, có báo giá, thanh toán, lộ trình; lõi `web/core/bao-gia-core.js`, không cần máy chủ); đổi lõi thì `node --test web/core/*.test.js`; gửi máy khác thì `scripts/dong_goi_web.py --du-an <mã> --ra <html>` (một tệp, bản nội bộ).
8. **Lab 3D** (`lab/README.md`): gói viewer sinh từ số đo Revit, xem bằng lõi của skill `lp-glb-viewer`, chỉ nghe 127.0.0.1.
9. **Giám khảo độc lập** (agent context sạch) đọc file thật, so chữ với số và với form mẫu; sửa đúng một gap lớn nhất mỗi vòng tới khi PASS.
10. **Giao file**: giám khảo PASS rồi mới `scripts/giao_file.py --du-an <mã> --tu "<thư mục làm việc>"` (in kế hoạch), xem xong thêm `--lam`: chép bản nội bộ, bản gửi, web ra nơi khai ở `du_an/<mã>_giao.json`, cất bản cũ. File nội bộ có đơn giá và tên hợp đồng khác nên KHÔNG gửi nguyên cho CĐT.
   **Phương án chỉ làm một số khối** (ví dụ chỉ hầm và mái): khai `OptionSpec.block_scope`, số license riêng khai `package_quantities`; xem Option 1 của `du_an/da1.py`. **Anh đổi giá hoặc phạm vi**: sửa `du_an/<mã>.py` và số tính tay ở `<mã>_kich_ban.json`, rồi một lệnh `scripts/cap_nhat.py --du-an <mã> --ra "<thư mục làm việc>" --cap-moc` (README mục 2a); đừng sửa thẳng trong file Excel đã giao. **Có tổng mục tiêu**: `scripts/can_chinh_gia.py --excel` chọn đơn giá bằng MILP và dựng luôn Excel đề xuất.
   **Phải giải trình chênh giữa các phương án:** khai `Project.comparison` (sheet `SO_SANH`) và `QuoteFormSpec.compare` (tô dòng khác nhau). Phương án làm toàn bộ phải có bản vẽ combine và combine trục đứng. Hai sản phẩm này khai bằng hai cờ: `OptionSpec.has_services` (xung đột + bản vẽ combine) và `OptionSpec.has_riser` (trục đứng; bỏ trống = theo `has_services`). Phương án có giảm trừ thì khai thêm `services_by_ratio=True` để bản vẽ combine chỉ tính trên phần có dựng, kèm hai dòng giảm trừ tương ứng (G4, G5 của DA1). DA1 từ 25/12/2026: cả ba phương án có bản vẽ combine (Option 1 chỉ trên các khối trong `block_scope`), Option 2 chỉ trên phần có dựng, Option 2 và 3 có trục đứng; ghi chú từng phương án và sheet CAU_HOI nêu số tiền trừ ra nếu Chủ đầu tư không yêu cầu bản vẽ combine.
   **Bị hỏi vì sao chênh ít hoặc vì sao giá đổi, và soạn mail gửi báo giá:** đọc `references/giai-trinh-va-mail.md` (mail tô đỏ thứ làm giá thay đổi), dựng mail bằng skill `mail-banbim`, rồi `scripts/kiem_mail.py --mail <html> --file <bản gửi.xlsx>` đối chiếu mọi số trong mail với tệp đính kèm.
11. Báo anh Long: tổng từng phương án, các ô GIẢ ĐỊNH, các điểm chờ chốt (đủ 5 phần cho mỗi quyết định). Thêm, bớt module hoặc bước thì `scripts/ve_kien_truc.py`; lưu nhật ký phiên bằng `tools/nhat_ky_phien.py` của kho.
12. **Tiến độ từng căn hộ và trục riser** (việc riêng, không nằm trong chuỗi bước 4): đọc `references/tien-do-can-ho-truc.md`, khai `du_an/<mã>_tien_do_can.json` (mẫu `du_an/mau_tien_do_can.json`), chạy `scripts/tien_do_can_ho.py --so-lieu <json> --ra <xlsx>` (hoặc `--vao <xlsx có sẵn>`), `tinh_lai.ps1 -Luu`, rồi `--kiem`. 2 căn một cặp 4 ngày, cặp chung trục trước; trục làm sau khi cả hai căn xong; nghỉ Chủ nhật và lễ. Lịch này làm cả thứ bảy, KHÁC `LO_TRINH` (thứ hai–thứ sáu).

## 🩸 CẤM
| Cấm | Vì sao |
|---|---|
| Chép tay file ra thư mục giao, hoặc giao Excel mà để web giá cũ | Ca thật 23/12: đổi giá xong mà web vẫn giá cũ, không lệnh nào báo; `doi_chieu` và `giao_file.py` nay chặn. |
| Để tên hợp đồng, dự án khác trên trang web hoặc bản gửi | Trang web là một tệp dễ chuyển tiếp; khai tên ở `Project.confidential_names`, `dong_goi_web.py` và `xuat_ban_gui.py` từ chối (mã 1). |
| Gõ số thành tiền bằng tay | Mọi thành tiền là công thức nối về `DON_GIA`, `DIEN_TICH`; cổng G5 đếm ô số gõ sẵn ngoài ô nhập. |
| Đưa số không có nguồn, tự điền năng suất, nhân lực, tổng mục tiêu | Không đo được thì ghi "chưa đo"; ô nhân lực của `LO_TRINH` và của web mặc định TRỐNG; script thiếu đầu vào phải thoát mã 2, số thử phải mang nhãn SỐ THỬ. |
| Sửa file gốc của anh Long hoặc của chủ đầu tư | Báo giá cũ, bill, bản vẽ, sổ tay, logo gốc chỉ đọc. |
| Viết danh sách loại trừ ở hai nơi | Chỉ `DIEU_KIEN` giữ danh sách (luật S11). |
| Để hướng dẫn nói khác công thức | Giám khảo vòng 7 bắt đúng lỗi này; sửa công thức thì sửa `HUONG_DAN`, `GUIDELINE.md` cùng lượt. |
| Dẫn điều khoản văn bản pháp lý khi chưa có bản gốc | Gói sổ tay chỉ có phần trích dẫn; quyết định BIM của Bộ Xây dựng phải đọc bản gốc. |
| Sửa mã lõi mà không chạy `so_sanh_xlsx.py` với bản trước | Sửa mã phải cho ra file giống hệt, trừ đúng chỗ định đổi. |
| Đưa `lab/viewer/` vào git, mở cổng ra ngoài 127.0.0.1, gửi số chào thầu cho model ngoài | Lõi viewer chưa có giấy phép; giá chào thầu ở lại máy. |
| Tự gửi báo giá cho chủ đầu tư; khai đạt khi chưa qua Excel tính lại | Skill chỉ lập và kiểm; openpyxl không tính công thức. |

## Cửa nghiệm thu
1. `tinh_lai.ps1` in `SO_O_LOI=0`; `kiem_bao_gia.py` in `KẾT QUẢ: ĐẠT` (G1–G6); `kiem_nhap_sai.py` ra 0 phép im lặng; `kiem_luat.py` in `KẾT QUẢ: ĐẠT`.
2. Tổng mỗi phương án giống nhau ở `TONG_HOP`, sheet `Option 0x`, bảng diễn giải, `THANH_TOAN`; `doi_chieu_tong.py` in `KẾT QUẢ: ĐẠT` cho file nội bộ, bản gửi, web.
3. Kịch bản thanh toán cố ý sai bị ô Kiểm tố cáo; kịch bản đúng khớp số tính tay.
4. `py -3.13 -m pytest tests`, `node --test web/core/*.test.js` và `scripts/ve_kien_truc.py --kiem` xanh.
5. Giám khảo độc lập trả PASS trên file thật. Chưa PASS thì chưa nói "gửi được".
