---
name: lp-revit-combine-cad
description: Bộ công cụ LPOpenBIM điều khiển Revit không qua cửa sổ, cho agent / computer use / Jev. Module 01.Selection - chọn, ẩn, hiện, cô lập theo hệ MEP (theo tên hoặc mã viết tắt như SA, RA), chọn tương tự, chọn cả tuyến, crop theo tầng hoặc dải tầng, xoay Section Box / Crop Region theo ống, kiểm dưới trần, thông thủy. Dùng khi người dùng nói "chọn hệ...", "ẩn hệ...", "hiện hệ...", "cô lập...", "crop tầng...", "xoay khung theo ống". Gọi qua REST, MCP, CLI Rust hoặc lệnh gốc lp_selection của revit-mcp-plugin. Dùng khi cần thao tác Selection bằng lệnh thay vì bấm chuột, khi dựng bản vẽ combine, hoặc khi thêm module mới vào bộ.
---

# /lp-revit-combine-cad

Một lõi trong Revit, nhiều đường gọi. Mỗi tool LPOpenBIM vào bộ này thành một **module có số**; thao tác trong module có ID `MM.NN` dùng chung cho tài liệu, task và báo cáo UAT.

## Sổ module

Skill này là module **01 · Selection**. Bảng đủ các module của nhóm, việc từng module làm và trạng thái: [README của nhóm](../README.md). Kho công khai hiện chỉ kèm module 01 và 05; các skill khác được nhắc tên trong tài liệu này chưa phát hành.

Thêm module: cấp số kế tiếp, viết lõi `Catalog()` + `IsWrite(op)` + `Invoke(UIApplication, op, argsJson)` theo đúng khuôn `SelectionApi`, rồi thêm một dòng vào bảng module trong README của nhóm. Không đổi số đã cấp.

Cách chuyển một tool khác thành module (bảy bước, thế nào là xong, mẫu giao việc cho worker và reviewer): [references/cong-thuc-chuyen-tool-thanh-module.md](references/cong-thuc-chuyen-tool-thanh-module.md). Đọc tệp đó trước khi bắt đầu module mới.


## Thao tác của 01.Selection

Đơn vị mm. ElementId là số nguyên. Thao tác **ghi** chỉ chạy khi client bật cho phép ghi.

| ID | op | Loại | Việc |
|---|---|---|---|
| 01.00 | `catalog` | đọc | Danh sách thao tác kèm JSON Schema |
| 01.01 | `status` | đọc | Tài liệu, view đang mở, số vật đang chọn, khung cắt |
| 01.02 | `systems` | đọc | Hệ MEP kèm mã viết tắt, số phần tử: `total`, `in_view` (đang thấy), `hidden`, `shared` (vật nối nhiều hệ). Vật nối nhiều hệ được đếm ở mọi hệ nó thuộc về, nên tổng các dòng lớn hơn số phần tử |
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
| 01.25 | `keep_only` | ghi | Giữ trọn các hệ của vùng chọn (hệ của ống / máng trong vùng chọn; không có ống thì mọi hệ của thiết bị), ẩn mọi thứ khác. Trả `kept_systems`. Cùng một đường với `system_visibility keep_only` |
| 01.26 | `unhide` | ghi | Hiện tất cả, hoặc theo hệ / category |
| 01.27 | `system_visibility` | ghi | Chọn / ẩn / hiện / cô lập / chỉ giữ theo **tên hệ hoặc mã viết tắt** (SA, RA…), kèm lớp cách nhiệt và lớp lót. Tên hệ dò trên cả tài liệu; tên thắng mã viết tắt. `select` và `isolate` lấy phần tử đang thuộc view (`isolate` trả `limited_to_view_bounds`); `hide`, `show`, `keep_only` tác động cả hệ trên toàn tài liệu. `keep_only` có hai cách: `method:"elements"` (mặc định) ẩn từng phần tử của mọi thứ khác, `method:"filter"` ẩn các hệ MEP khác bằng view filter. `keep_only` kèm một tên hệ sai thì từ chối. Vật nối nhiều hệ (AHU nối CHWS + SA): chọn / hiện / cô lập / giữ khi thuộc ít nhất một hệ trong danh sách; `hide` chỉ ẩn khi mọi hệ của vật đều nằm trong danh sách, số vật để lại trả ở `shared_kept` |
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

Khi người dùng nói "chọn / ẩn / hiện / cô lập / crop / xoay", gọi skill này và dùng đúng thao tác dưới đây. Gọi `status` trước để biết tài liệu và view đang mở (`view_id`); truyền `expect_document` và `expect_view_id` ở mọi lệnh ghi. Lệch tài liệu trả `wrong_document`, lệch view trả `wrong_view`, và lệnh không chạy.

| Người dùng nói | Thao tác |
|---|---|
| "chọn hệ SA và RA" | `system_visibility {"systems":["SA","RA"],"mode":"select"}` |
| "ẩn hệ chữa cháy" | `systems` để lấy tên, rồi `system_visibility {"systems":["F-Sprinkler"],"mode":"hide"}` |
| "hiện lại hệ đó" | `system_visibility {…,"mode":"show"}` |
| "chỉ xem hệ nước lạnh" (trong phiên) | `system_visibility {…,"mode":"isolate","box":false}` |
| "chỉ giữ hệ nước lạnh, lưu theo view" (vẫn thấy kiến trúc, CAD) | `system_visibility {…,"mode":"keep_only","method":"filter"}` |
| "chỉ giữ hệ nước lạnh, ẩn hết mọi thứ khác" | `system_visibility {…,"mode":"keep_only"}` |
| "đổi sang chỉ giữ hệ khác" | gọi lại `keep_only` với hệ mới: nó thay lượt trước, không cần `unhide all` |
| "hiện tất cả" | `unhide {"all":true}` |
| "crop tầng hầm 1" | `crop_by_level {"level":"<tên Level hầm 1>","offset_mm":0}` |
| "crop hầm 1 và hầm 2" | `crop_by_level {"level":"<hầm 2>","to_level":"<hầm 1>","offset_mm":0}` |
| "chọn ống này rồi xoay khung theo nó" | `rotate_box_to_element {"element_id":<id>}` |
| "chọn cả tuyến của ống này" | `select_connected_run {"element_ids":[<id>]}` |

Mã viết tắt có thể trùng giữa hai hệ; kết quả luôn trả `matched_systems` để kiểm. Chuỗi trùng TÊN một hệ thì chỉ hệ đó được lấy, dù có hệ khác mang mã viết tắt y hệt (đo: hệ tên `EV` và hệ `E-EV` mã `EV`).

`unhide {"all":true}` hiện mọi phần tử đang ẩn, bỏ cô lập tạm, gỡ và xoá filter `LPO_SEL_KEEP_*` của tool. Nó không tắt Section Box. Khi view filter "chỉ giữ" còn bật, `show` và `unhide {"systems":[…]}` cho một hệ đang bị filter che trả `blocked_by_keep_filter`.

## Ba đường tới Revit

| Đường | Cổng | Tốc độ đo (status, trung vị) | Ghi được | Cần gì |
|---|---|---|---|---|
| `plugin` — lệnh gốc `lp_selection` | 8080 | **11,5 ms** | có | Command set `LPOpenBIMCombineCad` trong revit-mcp-plugin |
| `lp-host` — tool `lp_sel_<op>` | 8085 | chưa đo | có | AI-Connector bật; **phía host chưa viết** (task H-01) |
| `send-code` — gửi mã C# | 8080 | 650 ms | **không** | Chỉ cần Revit MCP Switch bật |

Client tự dò theo thứ tự trên. `send-code` chậm vì plugin biên dịch lại mã mỗi lượt, và không ghi được vì plugin bọc sẵn một Transaction quanh mã gửi vào.

## Chọn cách ẩn theo số đo

Đo trên một view 3D 20.432 phần tử, giữ hệ F-Sprinkler (3.633 phần tử kể cả đường tâm) và che phần còn lại. Thời gian là `ms` trọn lệnh trong Revit, gồm cả bước Revit dựng lại hình.

| Cách | Lệnh | Chỉ giữ | Hiện tất cả sau đó | Lưu theo view | Còn thấy kiến trúc, CAD | Dùng khi |
|---|---|---|---|---|---|---|
| Cô lập tạm | `isolate`, `box:false` | 0,4–1,0 s | 0,9–3,0 s | không | không | xem và vẽ trong phiên làm việc |
| View filter theo hệ | `keep_only`, `method:"filter"` | 2,1–4,1 s | 1,4–2,7 s | có | có | ẩn lâu dài các hệ MEP khác; tạo 3 filter `LPO_SEL_KEEP_*` trong dự án |
| Ẩn từng phần tử | `keep_only` | 7,2–11,7 s (ẩn 16.577 phần tử) | 7,2–12,1 s | có | không | cần ẩn cả kiến trúc và mọi thứ khác |

Ẩn hoặc hiện MỘT hệ bằng `hide` / `show`: trung vị 0,55 / 0,61 s trên 35 hệ ở lõi 1.8.3 (0,5 s cho hệ 11 phần tử, 1,0–1,5 s cho hệ 1.024 phần tử). Lõi 1.4.0 đo 0,24 s; phần chênh chưa tách được là do máy bận lúc đo hay do bước dò tên hệ trên cả tài liệu (`systems` một mình 0,2–0,6 s). Chi phí của cách ẩn từng phần tử nằm ở bước Revit dựng lại hình, khoảng 0,5 ms mỗi phần tử.

Cách view filter làm đúng những việc sau (đã đo):

- Luật là khẳng định: ẩn phần tử có System Type (ống, ống gió) hoặc Service Type (máng) BẰNG một hệ khác. Ống, phụ kiện, đầu phun chưa gán hệ không bị ẩn.
- Thiết bị và thiết bị vệ sinh thường để trống tham số System Type nên filter không phủ được; thiết bị của hệ khác được ẩn theo phần tử (`hidden_by_element`), `unhide all` hiện lại.
- Phụ kiện con lồng trong family và đường tâm ẩn theo vật chủ.
- `keep_only` (elements) không tự dựng Section Box; truyền `box:true` nếu muốn khung quanh vùng giữ.
- Vật nối hệ được giữ nhưng tham số System Type của chính nó ghi hệ khác (ví dụ VAV ống gió SA có coil nước HWS) vẫn bị filter che. Kết quả báo `kept_hidden_by_filter` và `kept_hidden_ids`; cần thấy cả chúng thì dùng `method:"elements"`.
- `unhide all` dọn luôn filter của tool không còn gắn view nào.

## Dùng

```bash
EXE=dist/bin/lp-revit-combine-cad.exe
$EXE doctor                                   # đường nào đang tới được Revit
$EXE ops                                      # 30 thao tác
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

Mọi kết quả có `ok`, `message`, `ms` (thời gian trong Revit), `round_trip_ms`, `via`, `document`, `view`, `view_id`. Truyền `expect_document` để từ chối khi tab khác đang active, `expect_view_id` để từ chối khi view khác của cùng tài liệu đang active.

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

Script ghim tài liệu VÀ view ở mọi lệnh, và chèn một đoạn chặn vào đầu mọi mã C# gửi vào Revit: Revit chuyển sang tài liệu hoặc view khác thì nó dừng ngay, không gọi gì thêm, không chạy "hiện tất cả" trên view kia. Chạy lại với `--restore-only --confirm-view "<tên view>"` khi đã mở lại đúng view để trả về sạch. Phép kiểm đọc lại bằng mã C# gửi thẳng vào Revit; các ca "chỉ giữ" đếm phần tử theo tham số System Type của từng phần tử, không dùng khoá hệ của lõi. Nó từ chối chạy khi view ban đầu có vật ẩn, đang cô lập, có Section Box, còn filter của tool hoặc đang có vùng chọn, vì bước trả nguyên trạng sẽ làm mất các thứ đó. Ca không kiểm được trên model (thiếu tầng hầm, không có ống chéo) ghi "không kiểm được", không tính đạt.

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
10. **Lệnh chạy trên VIEW đang mở.** Ghim tài liệu chưa đủ: người dùng bấm sang một mặt bằng của cùng tài liệu thì "hiện tất cả" xoá trạng thái ẩn của mặt bằng đó. Truyền `expect_view_id`.
11. **Tên hệ trùng mã viết tắt của hệ khác.** Model có hệ tên `EV` và hệ `E-EV` mang mã `EV`; khớp cả tên lẫn mã thì "ẩn EV" ẩn luôn `E-EV`. Tên phải thắng mã.
12. **Đường tâm là phần tử riêng.** `FilteredElementCollector` theo view trả cả phần tử category `*CenterLine` của ống, phụ kiện, ống gió, mang cùng tham số System Type với vật chủ. "Giữ hệ, ẩn mọi thứ khác" mà ẩn hết chúng thì chính hệ được giữ mất đường tâm (giữ F-Sprinkler: còn 1.896 trong 3.633 phần tử mang hệ đó). Chỉ chừa đường tâm của hệ được giữ; khi hiện lại một hệ phải hiện cả đường tâm đang ẩn của nó.
13. **Luật filter "khác hệ giữ" kéo theo vật chưa gán hệ.** Tham số System Type của vật chưa gán hệ đọc ra `-1`, `HasValue = true`, hiển thị "Undefined". Dùng luật khẳng định (bằng hệ khác 1 HOẶC hệ khác 2 …) qua `LogicalOrFilter`; đo: không luật nào khớp 423 vật chưa gán hệ.
14. **Gỡ view filter lúc thiết bị còn ẩn làm rơi hệ lô-gic.** Hệ lô-gic (`MEPSystem`) của thiết bị đứng riêng rời tập phần tử của view khi filter bật, và KHÔNG quay lại nếu filter bị gỡ lúc thiết bị còn ẩn theo phần tử (14 hệ trên model thử; `IsHidden` vẫn false). Thứ tự đúng: hiện phần tử trước, gỡ filter sau. Chữa khi đã lỡ: ẩn rồi hiện chính hệ lô-gic đó.
15. **Thiết bị vệ sinh mang hệ nhưng không nằm trong danh sách category MEP của tool.** "Chỉ giữ F-Sprinkler" sót 2 thiết bị vệ sinh của P-Potable Water. Lõi API quét thêm `OST_PlumbingFixtures`.
16. **Phụ kiện con lồng trong family (`Var. (nested)`) ẩn theo family mẹ**, dù tham số hệ của chính nó để trống. Phép đếm "vật chưa gán hệ có bị ẩn không" phải loại phần tử có `SuperComponent`.
18. **Thiết bị nối nhiều hệ thuộc MỌI hệ nó nối.** Gán cho một hệ (tên đứng trước theo ABC) thì "chỉ giữ SA" ẩn luôn AHU nối CHWS + SA. Model thử có 10 hệ có vật dùng chung. Luật: chọn / hiện / cô lập / giữ theo "thuộc ít nhất một hệ", ẩn theo "mọi hệ đều nằm trong danh sách".
19. **Phần tử con lồng trong family không tự mang hệ.** "Chỉ giữ" phải kéo theo `GetSubComponentIds()` của vật được giữ, không thì chúng bị ẩn như vật khác (mất 28 vật của ba hệ nước ở ca K-08).
20. **View nhân bản thừa hưởng filter của view gốc.** Filter của tool mang id view trong tên; trên bản nhân phải gỡ filter thừa hưởng trước, và không sửa filter mà view khác còn dùng.
17. **`RevitAPI.dll` của Revit 2025.5 đòi `System.Runtime` 10.0**, trong khi `Selection.net8.csproj` nhắm .NET 8 và ưu tiên bản cài: build Debug2025 báo CS1705. Trỏ `-p:RevitApiDir=<thư mục chứa RevitAPI.dll của bản 2025 gốc>` thì build sạch.

## Nhật ký

| Ngày | Bản | Việc |
|---|---|---|
| 28/12/2026 | lõi 1.3.2 · CLI 0.1.0 | Tạo bộ. Module 01.Selection: 29 thao tác, lệnh gốc 8080, REST, MCP, CLI. UAT ghi trên model thật. Tìm và sửa bẫy 1, 2, 3, 4. |
| 28/12/2026 | lõi 1.4.0 | Đo bốn cách ẩn; thêm cô lập tạm không dựng khung (`box:false`); `catalog` trả ID `MM.NN`. UAT 111/111. |
| 28/12/2026 | lõi 1.5.2 | Crop theo dải tầng (`to_level`), `activate_view`, sửa xoay Crop Region mặt bằng (bẫy 7), API tự đo lại hướng sau khi xoay. Thử cỡ nhỏ 29/30 trước khi sửa bẫy 7; chưa chạy lại đủ. |
| 28/12/2026 | lõi 1.6.0 | `system_visibility` thêm `select` và nhận mã viết tắt; UAT ghim tài liệu (bẫy 8). Chưa UAT ghi. |
| 28/12/2026 | lõi 1.7.0 | Thêm `keep_only method:"filter"`. Reviewer độc lập bác (9 mục mức cao); không chạy bản này trên model. |
| 28/12/2026 | lõi 1.8.0 → 1.8.3 | Sửa theo review và theo UAT: ghim view (`expect_view_id`), dò tên hệ trên cả tài liệu, tên thắng mã viết tắt, `keep_only` thay thế lượt trước và từ chối tên sai, filter luật khẳng định, thứ tự gỡ filter, đường tâm, thiết bị vệ sinh, `unhide all` báo đúng khi hỏng. UAT trên model thật: 119/129 → 125/129 → 127/129 → **129/129**. Bẫy 10–17. |
| 28/12/2026 | lõi 1.9.0 → 1.9.3 | Hai lượt duyệt độc lập nữa (1.8.3 bác, 1.9.1 chấp thuận có điều kiện). Sửa: `keep_only` theo vùng chọn đi chung đường với `system_visibility`, thiết bị nối nhiều hệ, filter trên view nhân bản, `show` / `unhide` khi filter che, phần tử con lồng, dọn filter mồ côi. UAT: 134/135 → 135/135 → 138/139 → **139/139** (bắt đầu 19:40). Bẫy 18–20. Bản 1.9.3 chưa được duyệt lại. |

