# Lõi module 06 (`SpecTemplateApi` 0.2.0) — mã nguồn kèm bản công khai

Lõi không cửa sổ của module 06.Spec-template: **11 thao tác** (`catalog`, `status`, `guides`, `guide_text`, `browser_tree`, `browser_audit`, `naming_audit`, `systems_audit`, `browser_plan` là đọc; `browser_rebuild`, `view_set_params` là ghi). Luật thuần nằm ở `modules/spec-template/SpecRules.cs` (không tham chiếu Revit API), phần đọc/ghi Revit ở `SpecTemplateApi.cs`, lệnh gốc `lp_spec_template` cho plugin MCP cổng 8080 ở `commandset/LpSpecTemplateCommand.cs`.

| Đường dẫn | Việc |
|---|---|
| `modules/spec-template/SpecRules.cs` | bảng chuẩn (4 tham số cây, giá trị cho phép, view template → TYPE / VIEW_CATEGORY, regex tên) + luật L1–L8, L10 và luật tên tệp |
| `modules/spec-template/SpecTemplateApi.cs` | 11 thao tác; hợp đồng `Catalog()` / `IsWrite(op)` / `Invoke(uiapp, op, argsJson)`; Transaction có bộ chặn hộp thoại, lỗi là rollback cả lô |
| `modules/spec-template/selftest/` | tự kiểm offline bằng `csc` (không cần Revit): `run_selftest.ps1 [-Mutate] [-Csc <csc.exe>]` |
| `commandset/LpSpecTemplateCommand.cs` | lệnh gốc `lp_spec_template` (`IRevitCommand`), đưa việc sang luồng Revit bằng `ExternalEvent`, chờ kết quả có hạn giờ |
| `uat/uat_spec_template.py` | UAT qua REST trên model đang mở; nhóm ghi chỉ chạy với `--apply --expect-doc --expect-path` và chỉ trên bản sao |

## Build cùng module 01 — nói thật về bản công khai

Kho công khai kèm **mã nguồn lõi để đọc và tự biên dịch**; không kèm DLL đã build, không kèm Revit API, không kèm DLL của module 01. Lõi này không có dự án build riêng: ở bản gốc nó biên dịch chung DLL `LpRevitCombineCad.dll` với module 01 (`01-selection`), và `build.ps1` của module 01 đã liệt kê sẵn các đường dẫn dưới đây (bỏ qua tệp không có).

1. Chép thư mục `core/modules` vào cạnh thư mục `commandset` của `01-selection` (thành `01-selection/modules/spec-template/…`).
2. Chép `core/commandset/LpSpecTemplateCommand.cs` vào `01-selection/commandset/`.
3. Thêm lệnh `lp_spec_template` vào `command.json` của module 01 (cùng khuôn với `lp_selection`).
4. Chạy `build.ps1` của module 01 (thêm `-Install` để chép vào thư mục plugin). Trong Revit: MCP Settings → Refresh → tick `lp_spec_template` → Save, tắt bật Revit MCP Switch.

Muốn `build.ps1` chạy được, máy bạn phải tự có: Revit API (`RevitAPI.dll`, `RevitAPIUI.dll` của bản Revit cài trên máy), `Newtonsoft.Json`, `RevitMCPSDK` của plugin revit-mcp, và DLL / mã nguồn của module 01 — kho này **không kèm** các thứ đó. Không có chúng thì chỉ biên dịch được phần luật thuần (`SpecRules.cs`) bằng `csc` theo mục "Tự kiểm offline" dưới đây. Hằng tiền xử lý `REVIT2024_OR_GREATER` chọn kiểu `ElementId` (long) cho Revit 2024 trở lên.

## Tự kiểm offline

```
powershell -NoProfile -ExecutionPolicy Bypass -File core\modules\spec-template\selftest\run_selftest.ps1 -Mutate
```

Biên dịch `SpecRules.cs` + `SpecRulesSelfTest.cs` bằng `csc.exe` của Visual Studio (tự tìm trong Program Files; không thấy thì truyền `-Csc`). Mã thoát 0 = mọi ca đạt và mọi lượt phá thử (M1–M5) đều bị bắt.

## Giới hạn

- Thao tác đọc đã chạy thật trong Revit 2022. **Thao tác ghi (`browser_rebuild` với `dry_run:false`, `view_set_params`) chưa chạy thật** — chỉ chạy trên bản sao template không workshared, luôn `dry_run` trước.
- Cổng license (`EnsureLicense()`) hiện cho qua, chưa quyết.
- `OldPrefixes` trong `SpecRules.cs` (`OLD_`, `OLD-`, `LPO_`) là chỗ giữ cho tiền tố cũ của đơn vị bạn — đổi theo template của bạn. Mã công ty hai chữ `XX` trong chú thích và ca thử là mã ví dụ.
- `DI_` là tiền tố của bộ template mà lõi này được viết cho. Dùng cho template khác thì đổi các hằng đầu lớp `SpecRules` (`Prefix`, `MaterialPrefix`, `GuideViewPrefix`, `CatalogViewPrefix`, `ParamStage`, `ParamLevel`, bảng `DisciplinePrefixes`, `TemplateRules` và các regex `RxText`, `RxDim`, `RxFilter`, `RxLevel`) rồi chạy lại tự kiểm offline.
- Chú thích `Guide_NN` trong mã trỏ tới trang hướng dẫn `DI_GUIDE_NN` nằm **trong template** (đọc bằng op `guides` / `guide_text`); nội dung các trang này **không kèm trong kho**. Mẫu cấu trúc tệp spec cho `systems_audit`: `../references/spec/spec.sample.json` (số bịa) và `../references/spec/CAU-TRUC-SPEC.md`.
