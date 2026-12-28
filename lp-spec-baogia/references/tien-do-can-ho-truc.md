# Tiến độ combine căn hộ và trục riser

Cách làm anh Long chốt ngày 24/12/2026 (tháp khách sạn, tầng 26). Dùng khi cần lịch theo TỪNG CĂN và TỪNG TRỤC trong một tầng điển hình. Lịch cả dự án theo khối vẫn là `LO_TRINH` và `scripts/xep_lich.py`.

## 1. Luật xếp

| Luật | Nội dung |
|---|---|
| Ghép cặp | 2 căn một cặp, làm song song, cùng ngày bắt đầu và kết thúc |
| Thứ tự | Cặp chung trục riser xếp trước, theo chiều đi trên mặt bằng; căn có trục riêng xếp cuối |
| Số ngày | 4 ngày làm việc một cặp (đếm cả ngày đầu): vào thứ hai thì xong thứ năm |
| Nối cặp | Cặp sau bắt đầu ngày làm việc kế tiếp sau cặp trước |
| Trục riser | Bắt đầu ngày làm việc kế tiếp sau khi CẢ HAI căn của trục xong; chạy song song với cặp sau, không đẩy lịch căn hộ |
| Ngày nghỉ | Vướng Chủ nhật hoặc ngày lễ, Tết thì cộng thêm ngày, các hạng mục sau tự dời |
| Tổng ngày | Đếm ngày làm việc thật, nên căn vướng Chủ nhật vẫn ghi 4 |

**Khác `LO_TRINH`:** `LO_TRINH` làm thứ hai đến thứ sáu (`WORKDAY`). Lịch này làm cả thứ bảy, chỉ nghỉ Chủ nhật và lễ (`WORKDAY.INTL`, mã `"0000001"`). Không chép ngày từ bảng này sang bảng kia.

**Chưa chốt:** số ngày một trục. Mẫu đang để 2 ngày, là số TẠM TÍNH. Dự án mới phải hỏi; để trống thì lệnh dừng, mã thoát 2.

## 2. Lấy số phòng và trục từ bản vẽ

1. Số phòng và loại phòng nằm ở mặt bằng kiến trúc (thường là xref của bản vẽ MEP). Ký hiệu trục (H2, H4…) nằm ở bản vẽ HVAC. Làm trên bản sao, không chạy vòng lặp COM trong AutoCAD đang mở.
2. Chuyển hai bản sao sang DXF, đọc chữ kèm toạ độ, rồi **dựng hình chồng hai bản vẽ và nhìn**: trục nằm ở vách chung của hai căn mới là chung trục. Khoảng cách tới nhãn phòng không đủ để kết luận.
3. Đếm phòng trên bản vẽ, không tin danh sách loại phòng. Một loại có thể có nhiều phòng: tầng 26 có 11 loại nhưng 12 phòng (K là CH06 và CH08). Tên hạng mục luôn ghi `số phòng-loại`.

## 3. Lệnh

Chép `du_an/mau_tien_do_can.json` thành `du_an/<mã>_tien_do_can.json` rồi sửa. `truc` là chữ (`"H9"`) khi hai căn chung trục, là danh sách (`["H5", "H10"]`) khi mỗi căn một trục.

```
py -3.13 scripts/tien_do_can_ho.py --so-lieu du_an/<mã>_tien_do_can.json --ra "<xlsx mới>"
py -3.13 scripts/tien_do_can_ho.py --so-lieu <json> --vao "<xlsx có sẵn>" --sheet Sheet1 --dong 99 --den-dong 110 --ra "<xlsx mới>"
powershell -NoProfile -File scripts/tinh_lai.ps1 -Path "<đường dẫn đầy đủ xlsx mới>" -Luu
py -3.13 scripts/tien_do_can_ho.py --so-lieu <json> --kiem "<xlsx mới>"
```

- `--dong` là dòng tiêu đề khối căn hộ, `--den-dong` là dòng cuối của danh sách cũ. Cột phải đúng thứ tự A STT, B hạng mục, C bắt đầu, D kết thúc, E tổng ngày, I %.
- File gốc không bị sửa. File ra có thêm sheet `NGÀY NGHỈ`: số ngày một cặp, số ngày một trục, nghỉ Chủ nhật CÓ/KHÔNG, ngày bắt đầu, danh sách ngày lễ. Sửa ô chữ xanh là mọi ngày tự chạy lại.
- `--kiem` so với số liệu trong JSON. Đã sửa tay ở sheet `NGÀY NGHỈ` thì sửa JSON theo rồi mới kiểm.

## 4. Kiểm trước khi giao

1. `SO_O_LOI=0`, rồi `--kiem` in `KẾT QUẢ: ĐẠT`.
2. Tra lịch nghỉ Tết của đúng năm. Lịch công bố là của khối công chức; công ty nghỉ khác thì sửa.
3. File của người dùng đang mở (có tệp `~$…`) thì không ghi đè, giao bản mới cạnh bên. Có ghi đè thì giữ bản gốc trước.
4. Đọc lại các dòng còn lại của bảng: cột TỔNG NGÀY gõ tay hay lệch với ngày; báo ra, chỉ sửa trong phạm vi được giao.

## 5. Ca mẫu (nghỉ Chủ nhật và 01/01/2027)

| Cặp | Căn hộ | Trục | Ngày trục |
|---|---|---|---|
| CH05-DK2 + CH06-K | 28/12 – 31/12 | H9 | 02/01 – 04/01 |
| CH08-K + CH08A-K1 | 02/01 – 06/01 | H8 | 07/01 – 08/01 |
| CH10-D' + CH09-DDA | 07/01 – 11/01 | H6 | 12/01 – 13/01 |
| CH11-K3 + CH12-DK1 | 12/01 – 15/01 | H4 | 16/01 – 18/01 |
| CH01-DK3 + CH02-D1 | 16/01 – 20/01 | H2 | 21/01 – 22/01 |
| CH03-K2 + CH05A-DD (trục riêng) | 21/01 – 25/01 | H5, H10 | 26/01 – 27/01 |
