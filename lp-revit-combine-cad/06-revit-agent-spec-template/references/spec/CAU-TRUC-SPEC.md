# Cấu trúc tệp spec cho `systems_audit` (mẫu tự đặt)

`spec.sample.json` cùng thư mục là **mẫu tự đặt**: tên hệ, mã viết tắt, màu và tên vật liệu trong đó là số bịa để minh hoạ cấu trúc, không phải dữ liệu của template hay dự án nào. Bản spec đầy đủ của đơn vị (sinh từ các trang hướng dẫn `DI_GUIDE_*` nằm trong template, gồm thêm các mục `browser`, `naming`, `legends`, `worksets`, `types`, `text_sizes`, `data_governance`) **không kèm trong kho**; lõi cũng không đọc các mục đó.

## Ai đọc tệp này

Hàm `LoadSpecJson` trong `core/modules/spec-template/SpecTemplateApi.cs`, khi thao tác `systems_audit` nhận tham số `spec_json` (đường dẫn tệp). Nó chỉ đọc đúng các khoá dưới đây; khoá lạ được bỏ qua, không báo lỗi.

```json
systems_audit {"spec_json": "<đường dẫn>/references/spec/spec.sample.json"}
```

Thay cho `spec_json`, có thể truyền `registry_tsv` (bảng đăng ký hệ dạng TSV, cột `system_type · category · code · color · material · in_template`). Hai tham số loại trừ nhau; `registry_tsv` được ưu tiên nếu truyền cả hai.

## Khoá lõi đọc

| Khoá | Kiểu | Bắt buộc | Lõi dùng để làm gì |
|---|---|---|---|
| `systems` | object | có | Gốc. Thiếu ⇒ lỗi `bad_spec` ("không có mục 'systems'"). |
| `systems.<nhóm>` | object | có ≥ 1 | Tên nhóm (`duct`, `pipe`, …) tự đặt; được ghi vào trường `Category` của dòng đăng ký. Việc so khớp với model chỉ theo `system_type`, không theo nhóm. |
| `systems.<nhóm>.rows` | array | có | Danh sách hệ của nhóm. Nhóm không có `rows` bị bỏ qua. |
| `rows[].system_type` | string | có | Phải trùng **đúng chữ** với tên `MEPSystemType` trong model (phân biệt hoa thường). Trống ⇒ dòng bị bỏ qua. Hệ có trong spec mà model không có ⇒ phát hiện `2 Registry in_template, model KHÔNG có`; hệ có trong model mà spec không có ⇒ `1 Hệ có trong model, KHÔNG có trong registry`. Mọi dòng trong spec đều được coi là `in_template = true`. |
| `rows[].abbreviation` | string | nên có | So với `MEPSystemType.Abbreviation` (không phân biệt hoa thường) ⇒ lệch là `3 Mã viết tắt lệch`. |
| `rows[].hex` | string `#RRGGBB` | nên có | So với `LineColor` của hệ ⇒ lệch là `4 Màu nét lệch`. Không bắt đầu bằng `#` ⇒ bỏ qua phép so màu. |
| `rows[].material` | string | nên có | So với tên vật liệu gán cho hệ ⇒ lệch là `5 Vật liệu lệch registry`. Trống ⇒ bỏ qua. Chuẩn nội bộ của lõi vẫn đòi tên vật liệu = `DI_MAT_{tên hệ}` (điều `C`), độc lập với spec. |

## Khoá chỉ để người đọc (lõi bỏ qua)

`$comment`, `label`, `count`, `rows[].description`, `rows[].rgb`, `rows[].view_templates`, `rows[].filters`. Giữ chúng cho dễ đọc và để đối chiếu tay; đổi hay bỏ không ảnh hưởng kết quả `systems_audit`.

## Tự làm spec cho template của bạn

1. Mỗi `MEPSystemType` trong template thành một dòng `rows[]`: `system_type` đúng tên, `abbreviation` đúng mã, `hex` đúng màu nét, `material` đúng tên vật liệu (theo chuẩn `DI_MAT_{tên hệ}`, hoặc tiền tố của template bạn).
2. Gom theo nhóm tuỳ ý (`duct`, `pipe`, `cable_tray`, …).
3. Kiểm JSON hợp lệ rồi chạy `systems_audit` với `spec_json`; đọc các nhóm phát hiện `1`–`5`, `7` (mã trùng trong model), `8`–`9` (line style legend) và `duplicate_colors`.
