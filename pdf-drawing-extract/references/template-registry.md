# Kiểm tra alias OCR với template DI

Đường chạy chung của FP, ACMV và WD là `scripts/pdf_to_cad.py`. Bản profile đã promote và các kết quả CM01 giữ nguyên. Thêm `--template-registry`, `--discipline-scope` và tùy chọn `--template-snapshot` vào lệnh `ocr` để bật xác thực trước khi render hoặc OCR. Các nhãn sau đó giữ nguồn tên hệ, danh sách ứng viên, cảnh báo, màu registry, vật liệu và filter trong JSON. Tệp `template-resolution.json` giữ hash các đầu vào.

Có thể kiểm ngoại tuyến bằng Python chuẩn, không cần chạy OCR hay mở Revit.

```powershell
python .agents/skills/pdf-drawing-extract/scripts/template_registry.py `
  --registry D:/50.LOpenBIMAI/LPOpenBIM-RevitMCPSkill/LP/HANDOVER/by-tool/SettingMEPF/OCR-INTEGRATION/template_system_registry.json `
  --profile .agents/skills/pdf-drawing-extract/profiles/acmv.json `
  --scope M `
  --template-snapshot .runtime/boq-machine-20261217/duct/template-v11.tsv `
  --out .runtime/ocr-registry-20261217/acmv-template-check.json
```

`--template-snapshot` nhận JSON gồm mảng tên System Type chính xác hoặc TSV đọc từ template, dòng S có tên tại cột thứ tư. Nếu thiếu snapshot, kết quả ghi `template_verified=false` và cảnh báo rằng cờ `in_template` từ registry chưa chứng minh nội dung tệp Revit hiện tại. Màu, vật liệu và filter trả về là giá trị registry, cần đối chiếu snapshot riêng trước khi áp vào model.

Tên hệ đã ghim trong profile có ưu tiên. ACMV của CM01 ghim `OAD → M-Fresh Air`, được giữ cùng cảnh báo khác quy ước alias DI. Khi chưa ghim, `OAD` tra DI thành `M-Outside Air`. Alias nhiều ứng viên trong cùng bộ môn như `SP`, `TED`, `DRY`, `PAS` và `EV` dừng ở trạng thái `blocked`. Tên ghim không tồn tại, sai bộ môn, registry đánh dấu chưa có trong template hoặc không xuất hiện trong snapshot cung cấp cũng bị chặn.

Profile WD có `FD/FW` trả `entity_kind=floor_drain` và trạng thái `accessory`, không gán System Type. `EX-RP` giữ trạng thái chưa giải quyết cho tới khi profile dự án mới ghim tên hệ được chấp thuận. Không tự bỏ tiền tố hiện trạng. Nhãn DN chỉ có thể tra theo mã FP khi người gọi đã cung cấp scope F và profile xác nhận code FP.

CLI trả mã thoát 1 nếu còn alias bị chặn và vẫn ghi đủ report. CLI trả 0 khi các alias đều giải quyết thành hệ hoặc phụ kiện. Lệnh OCR có bật registry sẽ ghi report rồi dừng trước OCR nếu profile còn mục bị chặn. Để cập nhật quy ước dự án, dùng profile mới tại đường dẫn riêng, giữ file đã promote để tái lập lịch sử.

Kiểm thử chạy bằng lệnh sau.

```powershell
.runtime/pdf-cad-venv/Scripts/python.exe -m unittest discover `
  -s .agents/skills/pdf-drawing-extract/scripts/tests -p test_template_registry.py -v
```

Bộ kiểm tra bao gồm alias cùng bộ môn bị trùng, tên đã ghim, FD/FW, scope bắt buộc, OAD theo profile và registry, tên thiếu trong snapshot, mục mới đề xuất, JSON/TSV snapshot, chống ghi đè đầu vào và gọi trực tiếp `map_label` có hoặc không bật registry. Các phép kiểm này xác minh bước giải tên hệ sau nhận diện nhãn. Chất lượng OCR của ảnh hoặc PDF cần kiểm riêng trên nguồn bản vẽ tương ứng.
