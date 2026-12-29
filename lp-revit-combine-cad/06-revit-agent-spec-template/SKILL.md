---
name: revit-agent-spec-template
description: Module 06.Spec-template của bộ /lp-revit-combine-cad — audit template Revit theo chuẩn DI và dựng lại cây Project Browser bằng lệnh (REST · MCP · CLI Rust · lệnh gốc lp_spec_template), không qua cửa sổ. Gộp skill revit-browser-tree-audit (đổi tên) với luật rút từ các trang hướng dẫn DI_GUIDE_* của template (nội dung trang không kèm) (spec-template · spec-teamplate · spec template). Việc - audit template, kiểm cây Project Browser (DI_VIEW_STAGE › TYPE › VIEW_CATEGORY › DI_VIEW_LEVEL, luật L1–L10, view rơi vào ???), audit tên DI_ (tệp, family, view template, filter, kiểu chữ, kiểu dim, pipe/duct/tray type, Level), audit hệ thống (System Type ⇄ mã viết tắt ⇄ màu ⇄ vật liệu DI_MAT_), đọc chữ trang hướng dẫn DI_GUIDE_*, tạo lại cây Views (browser_rebuild dry_run trước, ghi sau). Dùng khi người dùng nói "audit template", "kiểm tra cây thư mục", "tạo lại cây Views", "check rule đặt tên", "template đã đồng nhất chưa", "màu hệ đúng chưa", "spec template", "spec-teamplate", "data governance", "legend khớp filter chưa", "kiểm tên file IFC", "LOIN/IDS", "BEP ISO 19650".
---

<!-- lp-combine-id:start -->
> **Module 06 của bộ `/lp-revit-combine-cad`.** Sổ module, thứ tự dựng và quan hệ giữa các module: skill `lp-revit-combine-cad`, mục "Sổ module".
> - Đây là phần KIỂM của chuẩn màu và legend; phần GHI legend là `08` (`revit-mcp-legend-standardize`). Chuyển legend giữa hai phiên bản Revit là `07` (`revit-mcp-copy-duplicate-sheet` §8).
> - Đừng nhầm với skill viết spec MVVM cho một add-in MỚI (không kèm bộ công khai này): skill đó không đụng template hay model.
<!-- lp-combine-id:end -->

# /revit-agent-spec-template — module 06 của /lp-revit-combine-cad

> Bản công khai: đã lược dữ liệu dự án. Các công cụ nội bộ được nhắc tới (bộ ghi model, bộ giải tuyến, bộ đọc bản vẽ, công cụ quản lý sheet, công cụ bóc khối lượng) không kèm kho này; skill mô tả cách làm và luật, đủ để tự dựng lại bằng công cụ của bạn. **Nội dung các trang hướng dẫn của template (`DI_GUIDE_00…07`, `00A`) và bản spec đầy đủ sinh từ chúng không kèm trong kho** — chú thích `Guide_NN` trong mã trỏ tới trang `DI_GUIDE_NN` nằm trong template. `DI_` là tiền tố của bộ template mà skill này được viết cho; dùng cho template khác thì đổi các hằng đầu lớp `SpecRules` trong `core/modules/spec-template/SpecRules.cs` (`Prefix`, `MaterialPrefix`, `GuideViewPrefix`, `CatalogViewPrefix`, `ParamStage`, `ParamLevel`, bảng `DisciplinePrefixes`, `TemplateRules`, các regex `Rx*`), `PREFIX` / `RX_*` đầu `scripts/audit_di_naming.cs` và bảng `TPL_PREFIX` đầu `scripts/audit_browser_tree.cs`. Chỗ giữ khác: `OLD_` = tiền tố cũ của đơn vị trước khi chuyển sang `DI_`; `XX`, `XY`, `XZ`… = mã công ty hai chữ ví dụ; `T01`, `T02` = mã khu ví dụ.

Một lõi trong Revit (`SpecTemplateApi`, mã nguồn ở `core/`, ở bản gốc biên dịch chung DLL `LpRevitCombineCad.dll` với module 01), nhiều đường gọi. Skill này gồm **luật đã thi hành** rút từ các trang hướng dẫn `DI_GUIDE_*` của template (nội dung trang không kèm) cộng **bộ thao tác** audit / dựng lại cây Browser. Skill cũ `revit-browser-tree-audit` đã đổi tên và gộp vào đây.

## ⓿ Đọc trước

1. **Dòng `document` trong mọi kết quả là tài liệu lệnh vừa chạm.** Lệnh chạy trên tài liệu ĐANG MỞ (bẫy 8 của bộ /lp-revit-combine-cad): gọi `status` trước, rồi truyền `expect_document` ở mọi lệnh — lõi từ chối (`wrong_document`) khi tab khác active. Mở hai file thì không được bỏ bước này.
2. **Mặc định chỉ đọc.** `browser_rebuild` không có `dry_run:false` thì chỉ trả kế hoạch; thao tác ghi còn cần client bật `--allow-write`. Ghi thật chỉ làm trên **bản sao** của template.
3. **Luật lấy từ trang hướng dẫn, trang thắng ý người viết.** Các trang `DI_GUIDE_*` nằm trong template (đọc bằng `guides` / `guide_text`); nội dung trang và bản spec đầy đủ sinh từ chúng không kèm trong kho. Chỗ trang mơ hồ thì lõi không bịa giá trị (`unresolved`, để người chốt). Luật thi hành nằm ở một chỗ: `core/modules/spec-template/SpecRules.cs` (đổi chuẩn = sửa bảng đầu lớp). Mẫu cấu trúc tệp spec cho `systems_audit`: `references/spec/spec.sample.json` (số bịa) + `references/spec/CAU-TRUC-SPEC.md`.
4. **Trạng thái:** lõi 0.2.0 build Revit 2022 (csc, 0 lỗi), tự kiểm offline + lượt phá thử đỏ (mục "Chứng minh luật bắt được lỗi"). **Thao tác đọc đã chạy thật trong Revit 2022** trên một mô hình dự án, client không bật ghi: `catalog` 11 thao tác, `status`, `guides`, `browser_tree`, `browser_audit`, `naming_audit`, `systems_audit`, `browser_plan` đều trả kết quả; `browser_rebuild` thiếu `--allow-write` trả `write_disabled`, sai tài liệu trả `wrong_document`. **Thao tác ghi chưa chạy** (cần bản sao không workshared của template). Lệch chưa sửa: trên cùng mô hình, `browser_tree` trả `question_mark_count: null` trong khi `browser_audit` vẫn đếm được L9. Số ở các mục dưới là của bản offline.

## Thao tác (ID `06.NN`, in từ `catalog`)

Đơn vị mm, ElementId là số nguyên. Thao tác **ghi** chỉ chạy khi client cho phép ghi (`--allow-write`).

| ID | op | Loại | Việc |
|---|---|---|---|
| 06.00 | `catalog` | đọc | Danh sách thao tác kèm JSON Schema |
| 06.01 | `status` | đọc | Tài liệu (tên, `path`, `paths` gồm central, `workshared`), view đang mở (`view_info.id` để ghim), Browser Organization và các cấp nhóm, số view trong cây, view có/không có 4 tham số cây, số trang hướng dẫn |
| 06.02 | `guides` | đọc | Trang `DI_GUIDE_*` (và `DI_CATALOG_*` với `prefix:"DI_"`) kèm số ô chữ, tỉ lệ |
| 06.03 | `guide_text` | đọc | Chữ của một trang: `{guide, offset, limit}` → ô `y_mm · x_mm · type · text`, xếp từ trên xuống, trái sang phải; tên trùng ≥ 2 view ⇒ `ambiguous` |
| 06.04 | `browser_tree` | đọc | Cây thật theo `DI_VIEW_STAGE › TYPE › VIEW_CATEGORY › DI_VIEW_LEVEL` với số đếm từng nhánh, view rơi vào nhánh thiếu giá trị; `include_actual:true` đọc đường dẫn Browser đang xếp (`???`); không đọc được ⇒ `question_mark_count: null`, `l9_unavailable: true` |
| 06.05 | `browser_audit` | đọc | Luật L1–L10 (bảng dưới) → từng phát hiện: luật · view id · tên · tham số · giá trị hiện tại · giá trị mong đợi; `rules:["L1","L6"]` lọc, `skip_l9` bỏ L9. L9 không đọc được ⇒ `l9_unavailable: true` và message KHÔNG ghi "SẠCH" |
| 06.06 | `naming_audit` | đọc | Tên tệp 7 trường, family nạp được (kèm phân bố chưa DI_ theo category), view template, filter, kiểu chữ, kiểu dim, Pipe/Duct/Cable Tray Type, Level (chữ thường · dấu cách · sai mẫu · kiểu viết đang dùng) |
| 06.07 | `systems_audit` | đọc | System Type ⇄ mã ⇄ màu nét ⇄ vật liệu `DI_MAT_{hệ}` ⇄ màu vật liệu; mã trùng (lỗi), màu trùng (cảnh báo), line style legend theo mã; tuỳ chọn `registry_tsv` hoặc `spec_json` để so hệ thừa/thiếu, mã, màu |
| 06.08 | `browser_plan` | đọc | Kế hoạch dựng lại cây — cùng kết quả như `browser_rebuild` dry_run nhưng là op ĐỌC (xem không cần cổng ghi): từng dòng `view · parameter · from → to · reason · status` với status `planned` / `locked` (VT khoá) / `no_param` / `not_string` / `owned_by_others`; `will_apply`, `views_to_write`, `unresolved`, `ids_not_found`. `scope: all | active | ids`, `only_missing`, `plan_limit` |
| 06.20 | `browser_rebuild` | ghi | Như `browser_plan` rồi ghi các dòng `planned`. `dry_run` **mặc định true**. `dry_run:false`: MỘT Transaction có bộ chặn hộp thoại (IFailuresPreprocessor); `Parameter.Set` trả false hoặc ném ⇒ **rollback cả lô**, `ok:false`, `errors_count`, `failures`. `limit` = trần SỐ VIEW được ghi (mặc định 500, trần cứng 2000) — kế hoạch chạm nhiều view hơn ⇒ `too_many_views`, không ghi. Chạy lại sau khi ghi phải ra `will_apply: 0` (dòng còn lại = số bị khoá) |
| 06.21 | `view_set_params` | ghi | Đặt `stage · type · category · level` cho MỘT view trong cây; `stage`/`type` phải trong giá trị chuẩn trừ khi `force:true`. Từ chối view template, sheet/schedule/legend (`not_in_tree`), tên trùng (`ambiguous`); tham số bị khoá / không có ⇒ `ok:false not_writable`, không ghi gì; mọi giá trị đã đúng ⇒ `transaction: no_changes` (không commit rỗng) |

**Điều kiện ghi (cả hai op ghi):** bắt buộc `expect_document` (thiếu ⇒ `expect_document_required`); nhận thêm `expect_path` (PathName hoặc central) và `expect_view_id`; tham số gõ sai tên ⇒ `bad_argument` nêu tên; tài liệu **workshared bị từ chối** (`workshared_refused`) trừ khi `allow_workshared:true` — khi đó view người khác đang giữ (`WorksharingUtils.GetCheckoutStatus = OwnedByOtherUser`) bị bỏ qua và đếm `owned_by_others`. Tài liệu chỉ đọc ⇒ `read_only`.

Chưa đưa vào lõi (vẫn chạy bằng script `send_code`): legend ⇄ filter ⇄ hatch (`scripts/audit_legend_filter.cs`, `audit_guide_duct_hatch.cs`), độ phủ 21 hạng mục (`audit_template_coverage*.cs`), IFC (`ifc/`).

## Câu nói → thao tác

Gọi `status` trước; truyền `expect_document` ở mọi lệnh.

| Người dùng nói | Thao tác |
|---|---|
| "audit template", "template đã đồng nhất chưa" | `browser_audit` → `naming_audit` → `systems_audit {"spec_json":"<tệp spec của đơn vị bạn, cấu trúc như references/spec/spec.sample.json>"}` |
| "kiểm tra cây thư mục", "view nào rơi vào ???" | `browser_tree {"include_actual":true}` rồi `browser_audit {"rules":["L9"]}` |
| "tạo lại cây Views", "dựng lại Project Browser" | `browser_rebuild` (dry_run) → đọc `plan` và `unresolved` → người chốt → `browser_rebuild {"dry_run":false}` → `browser_rebuild` lần hai phải ra `changes: 0` (trừ số bị VT khoá) → `browser_audit` |
| "view này nằm sai thư mục" | `view_set_params {"view":"<tên>","stage":"II.WORKING","type":"01_M_MECHANICAL","category":"HVAC","level":"LEVEL_25"}` |
| "check rule đặt tên", "level in hoa chưa" | `naming_audit` |
| "màu hệ đúng chưa", "màu hệ khớp bảng đăng ký chưa" | `systems_audit {"registry_tsv":"<đường dẫn bảng đăng ký hệ .tsv của bạn>"}` hoặc `{"spec_json":"<tệp spec của bạn, cấu trúc như references/spec/spec.sample.json>"}` |
| "đọc trang hướng dẫn 05" | `guides` → `guide_text {"guide":"<tên hoặc ElementId của trang DI_GUIDE_05 trong template>"}` (trang nằm trong template; kho không kèm nội dung) |
| "legend khớp filter chưa", "legend duct làm hatch chưa" | dán `scripts/audit_legend_filter.cs` rồi `scripts/audit_guide_duct_hatch.cs` vào `send_code_to_revit` |
| "template đủ hạng mục chưa", "độ phủ template" | `scripts/audit_template_coverage.cs` + `_b.cs`; đọc `references/template-coverage.md` |
| "kiểm tên file IFC", "LOIN/IDS", "BEP ISO 19650" | `ifc/test_ten_tep_ifc.py`, `ifc/vendor/*`; `references/template-coverage.md` mục 5–6 |

## Đường gọi

| Đường | Cổng | Cách |
|---|---|---|
| CLI Rust | — | `lp-revit-combine-cad call spec_template.<op> '<json>'`; thêm `--allow-write` cho thao tác ghi; `ops` in cả hai module |
| REST | 8795 (`serve`) | `GET /v1/spec_template` · `POST /v1/spec_template/<op>` (thân = tham số) · `GET /v1/ops` trả cả `modules` |
| MCP | `serve --http` → `POST /mcp`, hoặc `mcp` stdio | tool `spec_template_<op>`; không `--allow-write` thì tool ghi không xuất hiện |
| Lệnh gốc | 8080 | `{"jsonrpc":"2.0","method":"lp_spec_template","params":{"op":"browser_audit","args":{},"allow_write":false},"id":1}` |

Module này **chỉ có đường plugin** (lõi nằm trong `LpRevitCombineCad.dll`); không có đường `send-code` và `lp-host` như Selection. **Bản công khai kèm mã nguồn lõi (`core/`) để đọc và tự biên dịch, không kèm DLL đã build.** Muốn build bằng `build.ps1` của module 01 thì máy bạn phải tự có Revit API (`RevitAPI.dll`, `RevitAPIUI.dll`), `Newtonsoft.Json`, `RevitMCPSDK` và DLL / mã nguồn của module 01 — kho không kèm. Các bước (chi tiết ở `core/README.md`): chép lõi vào cạnh thư mục `commandset` của module 01, thêm `lp_spec_template` vào `command.json`, chạy `build.ps1` của module 01 (thêm `-Install` để chép vào thư mục plugin); trong Revit: MCP Settings → Refresh → tick `lp_spec_template` → Save, tắt bật Revit MCP Switch. Nạp nóng như mô tả ở skill `lp-revit-combine-cad` nhưng tạo `LpSpecTemplateCommand(uiapp)`. Không có các phụ thuộc trên thì vẫn chạy được phần luật thuần bằng `run_selftest.ps1` (chỉ cần `csc`).

## Luật cây Browser L1–L10 (Guide_05 mục D · `scripts/audit_browser_tree.cs` · `SpecRules.AuditTree`)

| Luật | Bắt gì | Rebuild sửa được? |
|---|---|---|
| L1 | `DI_VIEW_STAGE` trống hoặc ngoài `I.DRAFTING_VIEW · II.WORKING · III.EXPORT` | có: drafting → I · tên có `_EX` → III · còn lại → II |
| L2 | `TYPE` trống hoặc ngoài 8 giá trị chuẩn (bắt gõ sai `01_M_MECHANICL`) | có với 3D/section/drafting và mặt bằng có VT bộ môn; mặt bằng không VT → `unresolved` |
| L3 | `VIEW_CATEGORY` trống | có khi suy được từ VT / tên (`DI_GUIDE_*` → `00_GUIDE`, `DI_CATALOG_*` → `01_FAMILY CATALOG`); không thì `unresolved` |
| L4 | tầng I ⇔ `TYPE = 00_0_DRAFTING VIEW` (cả hai chiều) | có |
| L5 | `05_3D VIEW` ⇔ view 3D · `06_SECTION` ⇔ mặt cắt / elevation / detail (cả hai chiều) | có |
| L6 | cặp `II.WORKING` ⇄ `III.EXPORT`: thiếu bản `_EX` · bản `_EX` mồ côi · bản `_EX` lệch `TYPE`/`VIEW_CATEGORY` · tên trong III không có đuôi `_EX` | một phần: bản `_EX` nhận `TYPE`/`VIEW_CATEGORY` của bản gốc; không tạo/xoá view |
| L7 | tên view có ký tự ngoài `a-z A-Z 0-9 - _` (Hướng dẫn BIM của Bộ Xây dựng mục 3.3.4a) | không (không đổi tên) |
| L8 | mặt bằng sai nhánh bộ môn so với tiền tố view template (`DI_M_` → 01_M · `DI_ELC_`/`DI_E_` → 02_E · `DI_P_` → 03_P · `DI_F_` → 04_F) | có |
| L9 | **thực tế** Browser xếp view vào `???` (`BrowserOrganization.GetFolderItems`) — bắt cả cấp nhóm người dùng thêm tay | gián tiếp (điền đủ 4 tham số) |
| L10 | `DI_VIEW_LEVEL`: trống · mặt bằng lệch tên Level đang gắn · trang `00_GUIDE` khác `DATA GOVERNANCE` · view không level khác `NO_LEVEL` | có |

`BrowserOrganization` **không có hàm ghi** (đã soi bằng reflection): API đọc được cây, không sửa được cấu hình nhóm; module chỉ sửa THAM SỐ của view. Thêm `Associated Level` làm cấp 4 thì mọi view không level (3D, mặt cắt, drafting — thường là phần lớn cây) rơi vào `???` — vì thế cấp 4 là `DI_VIEW_LEVEL` điền cho mọi view.

**Bảng VT → TYPE / VIEW_CATEGORY của rebuild** (Guide_05 mục D): `DI_M_DUCT_*` → 01_M / HVAC · `DI_M_PIPE_CHILLER*` → 01_M / CHILLER · `DI_M_CD`, `DI_M_GAS` → 01_M, nhánh **không ghi rõ** ⇒ giữ giá trị hiện có · `DI_ELC_*`, `DI_E_BUSWAY`, `DI_E_*` → 02_E / POWER · `DI_P_PIPE_DRAINAGE*`, `DI_P_PIPE_RAIN_WATER` → 03_P / DRAINAGE · `DI_P_PIPE_WATER_SUPPLY*` → 03_P / WATER SUPPLY · `DI_F_*` → 04_F / FIRE PROTECTION · `DI_COORD`, `DI_SLEEVE`, `DI_WORKING` → 00_C / COORDINATION · `DI_SECTION` → 06_SECTION / COORDINATION · VT `*_3D` → 05_3D VIEW, nhánh tra tên VT sau khi bỏ `_3D`. Tham số bị VT khoá là read-only ⇒ bỏ qua và đếm, không ném.

## Luật tên DI_ (`naming_audit` · Guide_02 · `scripts/audit_di_naming.cs`)

Mỗi nhóm trả: tổng · có `DI_` · chưa `DI_` (trong đó tiền tố cũ — bảng `OLD` đầu script, mặc định `OLD_ OLD- LPO_`, đổi theo đơn vị bạn) · ký tự ngoài chuẩn · sai mẫu.

- Bộ ký tự: `^[A-Za-z0-9_\-\.]+$` — dấu `.` được nới cho cỡ chữ `2.5mm` và đuôi `_w0.7` (Guide_02 6A lại bảo số thập phân viết bằng `-`: ngoại lệ có chủ đích của script).
- Kiểu chữ `^DI_Text_(?:[A-Za-z][A-Za-z0-9]*_)?\d+\.\d+mm_[A-Za-z0-9]+(?:_bold)?(?:_w0\.\d+)?$` · kiểu dim `^DI_Dimension_[A-Za-z]+_\d+(?:\.\d+)?mm$` · filter `^DI_VT_[A-Z0-9]+(?:_[A-Z0-9&\-]+)*$` · Level `^(?:LEVEL_(?:\d{2}|B\d{2}|GF|RF|MZ\d{0,2})|DI_CATALOG_\d{2})(?:_[A-Z0-9]+)*$` (đã chốt: `LEVEL_01`, `LEVEL_25_A`; khác mã tầng `L02` trong tên tệp).
- Tên tệp 7 trường `PROJECT-ORIGINATOR-VOLUME-LEVEL-TYPE-ROLE-NUMBER` (ORIGINATOR 2 chữ, VD `XX`, không nhận mã 3 chữ; TYPE `M3`; NUMBER 3 số), `.rte` hoặc trường 2 = `TPL` ⇒ `CO-TPL-RO-RVT{năm}-R{xx}`; workshared lấy tên **central**. Harness: `scripts/test_ten_tep.ps1` (20 ca × 2 lượt + phá thử) và `ifc/test_ten_tep_ifc.py`.
- System Type: có màu · vật liệu `DI_MAT_{tên hệ}` · màu vật liệu = màu hệ · có mã · **trùng mã = lỗi** (filter bắt theo mã) · trùng màu = cảnh báo.

**Ngoại lệ đã biết — chưa chốt, đừng tự sửa:** một số family mà công cụ nội bộ gọi cứng theo tên (sleeve, cụm van, giá đỡ, khung tên) vẫn mang tiền tố cũ; các kiểu chữ riêng của trang hướng dẫn / catalog và kiểu chữ mà công cụ quản lý sheet dò cứng bị báo "sai mẫu" có chủ đích; filter do công cụ sinh (`LP_*` / `LPO_*`); tên System Type và `DI_MAT_` giữ dấu cách (khoá tra cứu của bảng chuẩn); lớp bọc giữ dấu cách (filter bắt theo chữ). Số lượng cụ thể tuỳ template — đọc từ kết quả `naming_audit` của bạn, không có trong kho.

## Spec (references/spec)

| Tệp | Nội dung |
|---|---|
| `spec.sample.json` | **Mẫu tự đặt** cho tham số `spec_json` của `systems_audit`: mục `systems` gồm vài nhóm (`duct`, `pipe`), mỗi hệ có `system_type · abbreviation · hex · material` (lõi đọc) và `description · rgb · view_templates · filters` (chỉ để người đọc). Tên hệ, mã, màu là số bịa |
| `CAU-TRUC-SPEC.md` | Ý nghĩa từng khoá, khoá nào lõi đọc, khoá nào bỏ qua, cách tự làm spec cho template của bạn |

**Không kèm trong kho:** nội dung chín trang hướng dẫn của template (`DI_GUIDE_00…07`, `00A`) và bản spec đầy đủ sinh từ chúng (các mục `browser`, `naming`, `legends`, `worksets`, `types`, `text_sizes`, `data_governance`); lõi cũng không đọc các mục đó — mọi luật thi hành đã nằm trong `SpecRules.cs`. Các trang của một template có thể mâu thuẫn nhau (quy cách tên view, cỡ chữ dim/tag theo khổ giấy, số loại ống, cấu trúc mã bản vẽ so với tên tệp); module không tự chọn bên nào ngoài phạm vi luật đã thi hành (L1–L10, bộ ký tự, regex của script cũ) — chỗ mơ hồ trả `unresolved` để người chốt.

## Chứng minh luật bắt được lỗi

- Offline: `powershell -NoProfile -ExecutionPolicy Bypass -File core\modules\spec-template\selftest\run_selftest.ps1 -Mutate` — biên dịch `SpecRules.cs` không cần Revit (tự tìm `csc.exe` của Visual Studio, hoặc truyền `-Csc`); 58 ca (đích 4 tham số, L1–L10, tên tệp, regex); 5 lượt phá thử (đuôi `_EX`, bảng VT, tắt L4, nới NUMBER, khoá cặp `_EX` chỉ theo tên) đều phải đỏ. Đo trên bản công khai: 58/58 xanh, 5/5 lượt phá thử bị bắt.
- Trong Revit (lịch sử skill cũ, trên một bản template): xoá `DI_VIEW_STAGE` của một mặt cắt → L1 + L6 bắt; đổi `TYPE` trang hướng dẫn sang `00_C_COORDINATION` → L4 bắt; đổi tên `..._EX` thành `... EX` → L6 + L6 + L7 bắt; L9 đỏ thật khi thêm `Associated Level` làm cấp nhóm; L2/L3 **không cài được** trên view có VT (tham số khoá); L10 và hatch legend chưa mutation. Cách làm: lưu giá trị gốc ra TSV trước, chạy audit, hoàn nguyên, đo lại.
- UAT: `core/uat/uat_spec_template.py` (đọc; `browser_rebuild` dry_run so với đọc lại độc lập qua `send_code`; `--apply` chỉ trên bản sao). Chưa chạy.

## Bẫy đã biết

1. Plugin MCP 8080 treo với script `send_code` > ~8 KB — giữ mọi script trong `scripts/` < 8 KB; viết đủ namespace `Autodesk.Revit.DB.Plumbing` / `.Mechanical`. Lệnh gốc `lp_spec_template` không bị giới hạn này.
2. Filter của hệ phải dò bằng **luật bên trong filter** (`RBS_DUCT_PIPE_SYSTEM_ABBREVIATION_PARAM = mã`), không đoán theo tên — một hệ mã `SP` có thể nằm trong filter tên `…_SW` (filter gom nhiều hệ, tên không chứa mã).
3. View template `DI_SLEEVE` tô xám có chủ đích — bỏ khỏi phép so màu, nếu không mọi hệ đều bị báo lệch màu oan.
4. Lập `Dictionary` theo tên phải lọc loại view trước — tên **sheet** trùng nhau làm `ToDictionary` ném lỗi (lõi gom theo tên trong tập view của cây, nơi tên là duy nhất).
5. `send_code_to_revit` bọc một giao dịch lên tài liệu đang mở kể cả khi chỉ đọc ⇒ tài liệu mang cờ "đã sửa"; UAT luôn kiểm `expect_document` trước khi gửi.
6. Trang bảng màu của một template có thể cấp cùng một mã hai chữ cho một hệ điện và một hệ nước, hoặc để một mã nằm trong hai filter — đây là hiện trạng trang ghi, `systems_audit` báo trùng mã là lỗi để người chốt, không tự sửa.

## Giới hạn và tài liệu liên quan

- Thao tác ghi chưa chạy thật trong Revit; chỉ chạy trên bản sao template không workshared, luôn `dry_run` trước.
- Việc GHI legend / màu nằm ở module khác của bộ: chuyển legend giữa hai phiên bản Revit (`07` §8), legend từ bảng đăng ký (`08`).
- Cổng license cho module 06: **chưa quyết** (`SpecTemplateApi.EnsureLicense()` hiện cho qua).
- Độ phủ template 21 hạng mục, màu hệ ⇄ bảng đăng ký, IFC/IDS, BEP: `references/template-coverage.md`. Mã nguồn lõi và cách build: `core/README.md`.
