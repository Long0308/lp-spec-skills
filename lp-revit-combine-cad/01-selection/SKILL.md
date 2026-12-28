---
name: lp-revit-combine-cad
description: Bộ công cụ LPOpenBIM điều khiển Revit không qua cửa sổ, cho agent / computer use / Jev. Module 01.Selection - chọn, ẩn, hiện, cô lập theo hệ MEP (theo tên hoặc mã viết tắt như SA, RA), chọn tương tự, chọn cả tuyến, crop theo tầng hoặc dải tầng, xoay Section Box / Crop Region theo ống, kiểm dưới trần, thông thủy. Dùng khi người dùng nói "chọn hệ...", "ẩn hệ...", "hiện hệ...", "cô lập...", "crop tầng...", "xoay khung theo ống". Gọi qua REST, MCP, CLI Rust hoặc lệnh gốc lp_selection của revit-mcp-plugin. Dùng khi cần thao tác Selection bằng lệnh thay vì bấm chuột, khi dựng bản vẽ combine, hoặc khi thêm module mới vào bộ.
---

# /lp-revit-combine-cad

Một lõi trong Revit, nhiều đường gọi. Mỗi tool LPOpenBIM vào bộ này thành một **module có số**; thao tác trong module có ID `MM.NN` dùng chung cho tài liệu, task và báo cáo UAT.

## Sổ module

| ID | Module | Mô tả | Lõi | Trạng thái |
|---|---|---|---|---|
| **01** | **Selection** | Chọn và lọc phần tử MEP, ẩn / hiện / cô lập theo hệ, crop theo tầng, kiểm dưới trần, thông thủy. Nền để dựng bản vẽ combine: chọn hệ nào hiện, hệ nào ẩn rồi mới vẽ. | `SelectionApi` (trong add-in LPOpenBIM, không kèm kho này) | Lõi 1.6.0 chạy thật trên Revit 2022; chưa vào bản cài |

Thêm module: cấp số kế tiếp, viết lõi `Catalog()` + `IsWrite(op)` + `Invoke(UIApplication, op, argsJson)` theo đúng khuôn `SelectionApi`, rồi thêm một dòng vào bảng này. Không đổi số đã cấp.

## Thao tác của 01.Selection

Đơn vị mm. ElementId là số nguyên. Thao tác **ghi** chỉ chạy khi client bật cho phép ghi.

| ID | op | Loại | Việc |
|---|---|---|---|
| 01.00 | `catalog` | đọc | Danh sách thao tác kèm JSON Schema |
| 01.01 | `status` | đọc | Tài liệu, view đang mở, số vật đang chọn, khung cắt |
| 01.02 | `systems` | đọc | Hệ MEP kèm mã viết tắt, số phần tử: tổng, thuộc view, đang ẩn |
| 01.03 | `seed_summary` | đọc | Tóm tắt vùng chọn |
| 01.04 | `expand` | đọc | Chọn tương tự, chỉ tính, không đổi vùng chọn |
| 01.05 | `connected_run` | đọc | Cả tuyến nối vật lý, chỉ tính |
| 01.06 | `hidden_groups` | đọc | Vật đang ẩn trong view, gom theo hệ và category |
| 01.07 | `ceiling_sources` | đọc | Nguồn trần: host và từng file link |
| 01.08 | `under_ceiling_scan` | đọc | Vật MEP xuyên trần / sát trần / an toàn |
| 01.09 | `clear_height_scan` | đọc | Thông thủy: vùng cao độ từng vật so với sàn, trần, dầm |
| 01.10 | `storey_info` | đọc | Số liệu kết cấu của tầng |
| 01.20 | `select` | ghi | Đặt vùng chọn theo id |
| 01.21 | `select_similar` | ghi | Chọn tương tự rồi chọn / cô lập / ẩn / chỉ giữ |
| 01.22 | `select_connected_run` | ghi | Chọn cả tuyến rồi làm tiếp |
| 01.23 | `isolate` | ghi | Cô lập tạm, kèm Section Box hoặc Crop Box. `box:false` = chỉ cô lập, không dựng khung: đường nhanh nhất |
| 01.24 | `hide` | ghi | Hide in view |
| 01.25 | `keep_only` | ghi | Giữ hệ của vùng chọn, ẩn mọi thứ khác |
| 01.26 | `unhide` | ghi | Hiện tất cả, hoặc theo hệ / category |
| 01.27 | `system_visibility` | ghi | Chọn / ẩn / hiện / cô lập / chỉ giữ theo **tên hệ hoặc mã viết tắt** (SA, RA…), kèm lớp cách nhiệt. `select` đặt vùng chọn của Revit. `hide` và `show` tác động cả hệ trên toàn tài liệu; `isolate` chỉ trong khung cắt hiện có (trả `limited_to_view_bounds`) |
| 01.30 | `crop_by_level` | ghi | Cắt trên dưới theo tầng trên khung hiện có. `to_level` = crop cả dải tầng (vd hầm 2 → hầm 1) |
| 01.31 | `crop_xy` | ghi | Nới hoặc thu bốn mặt ngang của khung |
| 01.32 | `rotate_box_to_element` | ghi | Xoay Section Box (3D) hoặc Crop Region (mặt bằng) song song một ống thẳng; tự đo lại hướng sau khi xoay |
| 01.33 | `activate_view` | ghi | Chuyển view đang mở theo tên hoặc id |
| 01.40 | `link_proxy_from_selection` | ghi | Dựng khối DirectShape cho vật trong file link đang chọn (Revit 2023+) |
| 01.41 | `link_proxy_recolor` | ghi | Tô lại màu khối |
| 01.42 | `link_proxy_clear` | ghi | Xoá khối |
| 01.50 | `under_ceiling_fix` | ghi | Dời vật lên khoang trần, cần quét ngay trước |
| 01.60 | `clear_height_warm` | ghi | Xếp hàng dựng lưới nền thông thủy |
| 01.61 | `clear_height_view_create` | ghi | Tạo view thông thủy tô màu + legend |
| 01.62 | `clear_height_view_clear` | ghi | Gỡ filter thông thủy |

Bản WPF có ba chỗ phải pick chuột (pick vật trong file link, pick điểm, pick seed). Bộ này không có nhánh pick: thiếu `element_ids` thì trả lỗi, không treo Revit.

## Câu nói → thao tác

Khi người dùng nói "chọn / ẩn / hiện / cô lập / crop / xoay", gọi skill này và dùng đúng thao tác dưới đây. Gọi `status` trước để biết tài liệu và view đang mở; truyền `expect_document` ở mọi lệnh ghi.

| Người dùng nói | Thao tác |
|---|---|
| "chọn hệ SA và RA" | `system_visibility {"systems":["SA","RA"],"mode":"select"}` |
| "ẩn hệ chữa cháy" | `systems` để lấy tên, rồi `system_visibility {"systems":["F-Sprinkler"],"mode":"hide"}` |
| "hiện lại hệ đó" | `system_visibility {…,"mode":"show"}` |
| "chỉ xem hệ nước lạnh" (trong phiên) | `system_visibility {…,"mode":"isolate","box":false}` |
| "chỉ giữ hệ nước lạnh, lưu theo view" | `system_visibility {…,"mode":"keep_only"}` |
| "hiện tất cả" | `unhide {"all":true}` |
| "crop tầng hầm 1" | `crop_by_level {"level":"<tên Level hầm 1>","offset_mm":0}` |
| "crop hầm 1 và hầm 2" | `crop_by_level {"level":"<hầm 2>","to_level":"<hầm 1>","offset_mm":0}` |
| "chọn ống này rồi xoay khung theo nó" | `rotate_box_to_element {"element_id":<id>}` |
| "chọn cả tuyến của ống này" | `select_connected_run {"element_ids":[<id>]}` |

Mã viết tắt có thể trùng giữa hai hệ; kết quả luôn trả `matched_systems` để kiểm.

## Ba đường tới Revit

| Đường | Cổng | Tốc độ đo (status, trung vị) | Ghi được | Cần gì |
|---|---|---|---|---|
| `plugin` — lệnh gốc `lp_selection` | 8080 | **11,5 ms** | có | Command set `LPOpenBIMCombineCad` trong revit-mcp-plugin |
| `lp-host` — tool `lp_sel_<op>` | 8085 | chưa đo | có | AI-Connector bật; **phía host chưa viết** (task H-01) |
| `send-code` — gửi mã C# | 8080 | 650 ms | **không** | Chỉ cần Revit MCP Switch bật |

Client tự dò theo thứ tự trên. `send-code` chậm vì plugin biên dịch lại mã mỗi lượt, và không ghi được vì plugin bọc sẵn một Transaction quanh mã gửi vào.

## Chọn cách ẩn theo số đo

Đo trên view 3D 20.432 phần tử, giữ một hệ 3.633 phần tử và che 16.577 phần tử còn lại:

| Cách | Lệnh | Revit dựng lại hình | Lưu theo view | Dùng khi |
|---|---|---|---|---|
| Cô lập tạm (`isolate`, `box:false`) | 18 ms | 0 ms | không | xem và vẽ trong phiên làm việc |
| View filter theo hệ (chưa có trong lõi) | 23 ms | 2,5–3,0 s, bật lại 3 ms | có | ẩn lâu dài số lượng lớn; tạo filter trong dự án |
| Ẩn category + ẩn từng phần tử (chưa có trong lõi) | 170 ms | 5,0 s | có | |
| Ẩn từng phần tử (`keep_only`) | 202 ms | 8,4 s | có | cần lưu theo view |

Chi phí nằm ở bước Revit dựng lại hình, khoảng 0,5 ms cho mỗi phần tử bị ẩn kiểu từng phần tử. Vì thế ẩn hoặc hiện MỘT hệ (dưới 2.000 phần tử) bằng `system_visibility` chỉ 0,2–0,6 s và nhanh hơn view filter; còn "chỉ giữ một hệ" thì cô lập tạm nhanh hơn khoảng 450 lần.

## Dùng

```bash
EXE=dist/bin/lp-revit-combine-cad.exe
$EXE doctor                                   # đường nào đang tới được Revit
$EXE ops                                      # 29 thao tác
$EXE call systems                             # hệ trong view đang mở
$EXE --allow-write call system_visibility '{"systems":["F-Sprinkler"],"mode":"hide"}'
$EXE --allow-write call system_visibility '{"systems":["F-Sprinkler"],"mode":"isolate","box":false}'
$EXE --allow-write call crop_by_level '{"level":"<tên Level>","offset_mm":0}'
$EXE bench status --n 7                       # đo tốc độ thật từng đường (chỉ thao tác đọc)
$EXE serve --allow-write --http 8795          # REST + MCP HTTP, chỉ 127.0.0.1
$EXE mcp                                      # MCP stdio cho Claude / Cursor / Jev
```

REST: `GET /health` · `GET /v1/ops` · `POST /v1/selection/<op>` (thân = tham số, `Content-Type: application/json`) · `POST /mcp`.
MCP: mỗi thao tác là một tool `selection_<op>`; không có `--allow-write` thì tool ghi không xuất hiện.
Gọi thẳng dây TCP 8080: `{"jsonrpc":"2.0","method":"lp_selection","params":{"op":"systems","args":{},"allow_write":false},"id":1}`.

Mọi kết quả có `ok`, `message`, `ms` (thời gian trong Revit), `round_trip_ms`, `via`. Truyền `expect_document` để từ chối khi tab khác đang active.

## Build và nạp

```powershell
powershell -NoProfile -File build.ps1 -Year 2022           # lõi + command set + CLI
powershell -NoProfile -File build.ps1 -Year 2022 -Install  # chép vào Commands của plugin
```

Lõi build bằng `/t:CoreBuild` nên không chép gì vào bản cài LPOpenBIM. Mỗi bản lõi nằm ở thư mục riêng `core-<ApiVersion>` vì Revit khoá tệp đã nạp. Sau `-Install`: MCP Settings → Refresh → tick `lp_selection` → Save, tắt bật Revit MCP Switch.

Nạp nóng khi Revit đang mở (không khởi động lại): chép `LpRevitCombineCad.dll` và `core-<ver>` sang một thư mục mới, rồi gửi qua `send_code_to_revit` đoạn mã `LoadFile` tệp đó, tạo `LpSelectionCommand(uiapp)` và gọi `SocketService.Instance._commandRegistry.RegisterCommand`. Đăng ký nóng mất khi tắt Revit.

## UAT

```bash
$EXE serve --allow-write --http 8795 &
cd uat && PYTHONUTF8=1 python uat_selection.py --out reports/<tên>.json
```

Script đi đúng đường của agent (MCP `tools/call`) cho ca "chọn hệ SA và RA", rồi ẩn và hiện từng hệ, cô lập, cô lập thay thế, crop từng tầng, tầng hầm trên cùng, dải hai tầng hầm, dải ba tầng tháp, xoay Section Box theo ống, xoay Crop Region trên một mặt bằng nhân tạm, chỉ giữ, rồi trả view về nguyên trạng. Kèm theo báo cáo JSON là bảng theo dõi từng hệ (`.systems.tsv`, `.md`); thêm `--spec <registry.tsv>` để đối chiếu với spec template. Chạy trên model nào cũng ra cùng bộ bảng.

Script ghim tài liệu ở mọi lệnh: Revit chuyển sang tài liệu khác thì nó dừng ngay và không gọi gì thêm; chạy lại với `--restore-only` khi đã mở lại đúng view để trả về sạch. Mọi phép kiểm đọc lại bằng mã C# gửi thẳng vào Revit, không dùng chính API đang thử để tự chấm. Nó từ chối chạy khi view ban đầu đã có vật ẩn hoặc đang cô lập, vì bước trả nguyên trạng dùng "hiện tất cả".

Số hệ của spec template lấy từ bảng registry của đơn vị. Đối chiếu với `systems` để biết hệ nào của model nằm ngoài spec.

## Bẫy đã đo (28/12/2026, Revit 2022, một model MEP 86.557 phần tử)

1. **`DisableTemporaryViewMode` cần Transaction.** Gọi trần thì Revit báo "Attempt to modify the model outside of transaction". Nút "Hiện tất cả" của cửa sổ Selection hỏng vì thế khi view đang cô lập tạm. Lần đo cũ đi qua `send_code` nên không lộ, vì plugin bọc sẵn Transaction.
2. **Khoá hệ lấy "connector đầu tiên" không ổn định.** Thiết bị nối hai hệ lúc ẩn thuộc hệ này, lúc hiện lại thuộc hệ kia, nên kẹt ẩn. Lõi API gom mọi hệ của các connector rồi lấy tên đứng trước theo ABC. `SysKey` của handler (dùng cho danh sách Unhide của cửa sổ WPF) vẫn theo cách cũ.
3. **Collector theo view trễ sau khi ẩn.** Ngay sau `HideElements`, `FilteredElementCollector(doc, view.Id)` còn trả 842 trong 1.895 phần tử vừa ẩn. Đếm "đang ẩn" phải dùng `IsHidden`.
4. **Collector theo view BỊ Section Box cắt.** Cùng view, hệ P-Waste Pipe: 1.024 phần tử khi không có khung, 782 khi có khung nhỏ, ổn định sau 4 giây. Ẩn theo view vì thế chỉ ẩn phần trong khung; nới khung ra là lòi lại. `system_visibility hide` quét cả tài liệu. Skill `selection` có hai ghi chú trái nhau về điểm này (v1.7.1 nói không cắt, v1.7.3 nói có cắt); số đo này khớp v1.7.3.
5. **`send_code` chậm 56 lần** so với lệnh gốc và làm phép đo nói dối: mã chạy trong Transaction của plugin, nên lỗi thiếu Transaction không bao giờ lộ.
6. **Revit 2022 nạp cả Newtonsoft 11 lẫn 13.** Bộ tìm thư viện phải khớp tên đầy đủ trước, tên ngắn sau.
7. **Gán `ViewPlan.CropBox` với hệ trục đã xoay không xoay được mặt bằng**, còn dời khung đi hơn 1 km, trong khi tool cũ vẫn báo "đã xoay". Revit chỉ nhận Min/Max trong hệ toạ độ của chính khung. Xoay thật: quay PHẦN TỬ khung crop (phần tử duy nhất hiện/ẩn theo Crop Region Visible) quanh trục đứng qua tâm khung bằng `ElementTransformUtils.RotateElement`; đo: lệch 0, tâm và kích thước giữ nguyên.
8. **Lệnh chạy trên tài liệu ĐANG MỞ.** Giữa lượt UAT người dùng mở file khác, lệnh sau đó rơi vào file đó và một hệ ở model cũ bị bỏ dở đang ẩn. Luôn truyền `expect_document`. `send_code_to_revit` còn bọc một giao dịch rỗng lên tài liệu đang mở, làm tài liệu đó mang cờ "đã sửa" dù chỉ đọc.
9. **Script `.ps1` có tiếng Việt cần BOM**, PowerShell 5.1 đọc UTF-8 không BOM thành ANSI và báo lỗi cú pháp.

## Nhật ký

| Ngày | Bản | Việc |
|---|---|---|
| 28/12/2026 | lõi 1.3.2 · CLI 0.1.0 | Tạo bộ. Module 01.Selection: 29 thao tác, lệnh gốc 8080, REST, MCP, CLI. UAT ghi trên model thật. Tìm và sửa bẫy 1, 2, 3, 4. |
| 28/12/2026 | lõi 1.4.0 | Đo bốn cách ẩn; thêm cô lập tạm không dựng khung (`box:false`); `catalog` trả ID `MM.NN`. UAT 111/111. |
| 28/12/2026 | lõi 1.5.2 | Crop theo dải tầng (`to_level`), `activate_view`, sửa xoay Crop Region mặt bằng (bẫy 7), API tự đo lại hướng sau khi xoay. Thử cỡ nhỏ 29/30 trước khi sửa bẫy 7; chưa chạy lại đủ. |
| 28/12/2026 | lõi 1.6.0 | `system_visibility` thêm `select` và nhận mã viết tắt; UAT ghim tài liệu (bẫy 8). Chưa UAT ghi. |

