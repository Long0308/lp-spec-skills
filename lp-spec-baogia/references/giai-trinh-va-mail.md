# Giải trình chênh giữa các phương án và soạn mail gửi báo giá

Rút từ lượt DA1 ngày 25–26/12/2026. Số ví dụ là số của bản đó; dự án khác lấy số từ `SO_SANH` của chính nó.

## 1. Khi bị hỏi "sao hai phương án chênh ít vậy"

Trả lời theo thứ tự này, số nào cũng đọc từ sheet `SO_SANH`:

1. **Tách hai phần:** phần hai phương án làm như nhau, và phần chịu ảnh hưởng của phạm vi. DA1, Option 2 và 3: phần chung 1.809.255.400 đ; cơ điện và bản vẽ combine của khối đế, khối tháp 1.343.813.500 đ so với 1.727.343.000 đ.
2. **Nêu hai tỷ lệ:** mức giảm trên phần bị ảnh hưởng (22 %, bản vẽ combine giảm cùng tỷ lệ) và trên tổng giá (11 %; tính ngược từ Option 2 lên Option 3 là 12 %). Nói rõ tính trên số nào.
3. **Kể từng khoản bớt** kèm phép tính: trong căn hộ 140.000.000 đ (13 loại căn × 8 triệu + 2 gói sao chép × 18 triệu); mặt bằng thuê 185.025.000 đ (14.802 m² × 25.000 đ × 50 %); bản vẽ combine của hai phần đó 58.504.500 đ. Cộng 383.529.500 đ.
4. **Nêu lý do kỹ thuật:** hành lang, trục, phòng máy là chỗ nhiều hệ đi chung nên vẫn phải làm đủ; căn hộ dựng theo loại rồi sao chép.
5. **"Vậy tôi làm full":** đồng ý, không bảo vệ phương án giữa. Phương án giữa chỉ hợp khi phần bớt do đơn vị khác làm hoặc chưa chốt thiết kế.

Trước khi hướng chủ đầu tư sang phương án đầy đủ, báo anh Long hai điều: khoản chênh có đủ công làm thêm không (nếu mức trừ là giả định thì nói là giả định), và hồ sơ đã đủ để làm phần thêm chưa.

## 2. Tự soát trước khi giải trình

| Soát | Vì sao |
|---|---|
| Cách cộng và cách trừ có cùng đơn vị không | DA1 cộng phần căn hộ theo m² sàn nhưng trừ theo loại căn, nên mức trừ trông nhỏ. Chủ đầu tư dễ hỏi chỗ này nhất. |
| Bản vẽ combine có tính trên phần không dựng không | DA1 Option 1 tính trên khối có dựng, còn Option 2 từng tính đủ diện tích sàn. Anh Long duyệt 26/12: khai `OptionSpec.services_by_ratio=True` kèm hai dòng giảm trừ (G4, G5 của `du_an/da1.py`); Option 2 bớt 58.504.500 đ, còn 3.153.068.900 đ. |
| Tên phương án có hạng mục nào mà giá bỏ ra không | Option 2 tên là "hành lang, trục chính, phòng máy" nên combine trục đứng phải nằm trong giá; đừng mời chủ đầu tư trừ khoản này. |
| Bản trước và bản này khác khoản nào | Người đọc nhớ số cũ. Khi tổng đổi, đưa bảng: tổng cũ, từng khoản cộng, tổng mới. |

## 3. Soạn mail

Dùng skill `mail-banbim`, chủ đề `chu-de/bao-gia-bim.md`, mẫu thân mail `assets/bao-gia-bim.body.html` (mục ⑦: Times New Roman 11 pt, chữ xanh `#2F5597`, mẫu HTML có nút sao chép). Trả lời luồng mail cũ thì giữ tiêu đề luồng.

**Thứ tự:** thay cho bản nào → bảng giá các phương án (chưa VAT, gồm VAT) → đã gồm, gồm thêm, chưa gồm → giải trình chênh → giá còn lại nếu bỏ hạng mục tuỳ chọn → việc cần xác nhận → hạn phản hồi → tên tệp đính kèm và các tab cần xem.

**Màu:**

| Nội dung | Định dạng |
|---|---|
| **Thứ làm giá thay đổi**: mức tăng, giảm; số nhân sự; hạng mục thêm, bớt | đậm, đỏ `#FF0000` (anh Long nhắc 26/12: "tăng từ 2 lên 4 nhân sự BIM sao không có highlight đỏ") |
| Hạn phản hồi | đậm, đỏ `#FF0000` |
| Việc bên nhận phải xác nhận | đậm, nền vàng `#FFFF00` |
| Tổng từng phương án, tiêu đề mục | đậm, xanh `#2F5597` |

Nền vàng là quy ước riêng của mail; Excel và trang web vẫn không dùng cam, vàng, be.

**Phạm vi trong bảng giá phải so được bằng số:** Option 2 "dừng ở đầu chờ vào 249 căn hộ", Option 3 "dựng đủ MEPF bên trong cả 249 căn hộ (13 loại căn)". Không chỉ ghi "tất cả khu vực" (anh Long sửa 26/12).

**Luật:**
- Mail nội bộ được ghi giá NET, hệ số lợi nhuận, mức trừ tạm tính. Mail gửi chủ đầu tư thì KHÔNG; báo anh Long đừng chuyển tiếp nguyên mail nội bộ.
- Không tự đặt hạn: ghi `<cần bổ sung: dd/mm/yyyy>` và nhắc khi giao.
- Số trong mail lấy từ đúng tệp đính kèm. Đổi giá thì làm lại cả tệp và mail.
- Không tự gửi.

**Kiểm trước khi giao** (rồi mở trang lên nhìn thật):

```
py -3.13 scripts/kiem_mail.py --mail <mail.html> --file <bản gửi.xlsx> --tinh "A=B-C" [--nhap]
```

Số không có trong tệp thì phải khai phép tính bằng `--tinh`; `--nhap` cho qua chỗ chưa điền hạn. Tiền viết kiểu nào cũng quy về số đủ để so ("3,5 tỷ" là 3.500.000.000), nên số làm tròn sẽ bị báo: viết đủ số `1.067.208.400`. Số chỉ nằm ở sheet, dòng, cột ẩn của tệp thì không tính là có. Script không kiểm tỷ lệ phần trăm, số căn và câu chữ: phải tự đọc lại.
