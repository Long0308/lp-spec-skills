# 22 · solver: giải phối hợp cả căn hộ

Từ một căn đã đọc ở xref CAD và không gian trần, dầm, sàn, bộ giải ra: tuyến 3D mọi hệ, phụ kiện, giá treo, DXF từng hệ, IFC, danh sách lệnh dựng Revit và `can.html`.

## Xem kết quả

Tải tệp về rồi mở bằng trình duyệt, không cần mạng: [KS05](vi-du/KS05.html) · [KS06](vi-du/KS06.html). Nhật ký: [KS05](vi-du/KS05-nhat-ky.md) · [KS06](vi-du/KS06-nhat-ky.md). Danh sách lọc trong trang dùng đúng tên filter, màu và view template của template DI.

![KS06 trên mặt TOP](vi-du/KS06-top.png)

## Nguyên lý

1. Dời trái, phải, trên, dưới vào chỗ trống trên mặt TOP trước, kể cả dời tuyến chính.
2. Ống đi thẳng. Hết chỗ trống mới bẻ co hoặc đổi cao độ.
3. Mép cách mép 50, kể bảo ôn. Cặp nhánh nóng, lạnh không chéo nhau.
4. Chữa cháy theo đầu chờ và đầu phun thật. Nhánh lệch 200 so với hàng đầu phun rồi rẽ ra từng đầu.
5. Kết quả được chấm lại bằng khoảng cách 3D, độc lập với mô hình tối ưu.

## Chạy

Cần Python 3.11 trở lên với `numpy scipy shapely`. Chia làn cần trình biên dịch C# của Visual Studio 2022.

```
python -X utf8 pipeline/can_ho.py --can can.json --khong-gian kg.json --thong-so ts.json --ra ket-qua
```

Kiểm: `test_giai_can.py` 31 ca, `test_tuyen_phu_kien.py` 38 ca, `test_chi_tiet.py` 26 ca, `tu_kiem.py`. Mỗi bộ đều có phần phá thử trên mã thật.

## Giới hạn

- Điểm đầu của nước cấp, nước lạnh, nước ngưng, gió thải trong hai căn mẫu lấy theo CAD tư vấn, nên còn lệch so với mô hình Revit đã dựng. Khai đầu chờ thật ở `noi` để khớp.
- Lệnh dựng sinh từ hai căn mẫu chưa chạy ghi vào Revit.
- `three.js` trong `pipeline/thu-vien` theo giấy phép MIT của tác giả.
