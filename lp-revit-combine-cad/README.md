# lp-revit-combine-cad

Nhóm công cụ để agent (Claude, Codex, Cursor, Jev, computer use) điều khiển Autodesk Revit bằng lệnh thay cho bấm chuột, phục vụ dựng bản vẽ phối hợp MEP. Mỗi công cụ trong nhóm là một **module có số**; thao tác trong module có ID `MM.NN` dùng chung cho tài liệu, sổ việc và báo cáo UAT.

| ID | Module | Làm gì | Kiểu | Trạng thái trong kho này |
|---|---|---|---|---|
| **01** | [`selection`](01-selection/) | Chọn, ẩn, hiện, cô lập, chỉ giữ theo hệ (tên hoặc mã viết tắt); crop theo tầng hoặc dải tầng; xoay khung theo ống; kiểm dưới trần; thông thủy | Lõi trong Revit + lệnh gốc + CLI / REST / MCP | Đã có: lõi 1.9.3, 30 thao tác, UAT 139/139 |
| 02 | [`revit-agent-acmv`](02-revit-agent-acmv/) | Dựng điều hòa và thông gió từ bản vẽ thiết kế: FCU, hộp và miệng gió, ống gió, ống nước lạnh, ống nước ngưng | Skill cho agent: lập tuyến ngoài Revit rồi gửi mã vào Revit | **Đã có.** Skill: luật vẽ, trình tự từ bản vẽ đến tuyến, bẫy Revit. Đã dựng thử trên một căn hộ mẫu; chưa có lõi gọi bằng lệnh |
| 03 | [`revit-agent-drainage`](03-revit-agent-drainage/) | Dựng thoát nước và thông hơi: cỡ ống và độ dốc từ bản vẽ, lơi 45°, Y 45°, bẫy, thông tắc, trục đứng | Skill cho agent, cùng khung với 02 | **Đã có.** Skill: bốn vai vẽ, luật vẽ, bẫy Revit. Đã dựng trọn một căn hộ mẫu (71 ống, 60 phụ kiện, dốc nhỏ nhất 0,97%); chưa có lõi gọi bằng lệnh |
| 04 | [`revit-agent-fp`](04-revit-agent-fp/) | Dựng hệ sprinkler: nhãn và cỡ ống, đối chiếu đầu phun, cổ cò lấy từ đỉnh ống chính | Skill cho agent, cùng khung với 02 | **Đã có.** Skill và bộ quy tắc phân loại đầu phun có test. Bước dựng trong Revit chưa có biên nhận |
| **05** | [`revit-gauntlet-loop`](05-revit-gauntlet-loop/) | Vòng nghiệm thu: người làm và giám khảo tách biệt, soi sản phẩm thật, mỗi vòng sửa một lỗi lớn nhất | Skill cho agent | Đã có |
| 06 | `revit-agent-spec-template` (trước là `revit-browser-tree-audit`) | Spec template Revit: cây Project Browser, quy cách đặt tên, bảng màu hệ, legend và filter; audit, xem trước và dựng lại cây Views | Lõi 0.2.0 (11 thao tác) + lệnh gốc `lp_spec_template` | Mã nguồn lõi có trong kho. Thao tác đọc đã chạy trong Revit; thao tác ghi chưa chạy |
| 07 | [`revit-mcp-copy-duplicate-sheet`](07-revit-mcp-copy-duplicate-sheet/) | Bê bộ chi tiết giữa hai sheet, hai tệp hoặc hai phiên bản Revit; đặt khung nhìn đúng vị trí; giữ bộ tờ của căn hộ mẫu mà 02, 03, 04 đọc trước khi dựng | Skill cho agent | **Đã có.** Skill, đã chạy thật |
| 08 | [`revit-mcp-legend-standardize`](08-revit-mcp-legend-standardize/) | Chuẩn hoá bảng chú giải MEP: năm cột, màu và nét theo hệ. Là phần ghi của chuẩn màu; phần kiểm nằm ở 06 | Skill cho agent | **Đã có.** Skill và một script tạo bảng chú giải, đã chạy thật |
| 09 | [`cad-revit-bridge`](09-cad-revit-bridge/) | Cầu nối AutoCAD / ZWCAD với Revit trên cùng máy: đẩy tên layer và block sang Revit, tạo ống theo layer | HTTP trên máy + plugin CAD | **Đã có.** Mô tả kiến trúc và giao thức; mã plugin không kèm |
| **22** | [`solver`](22-solver/) | Giải phối hợp cả căn hộ trên máy, không cần mở Revit: từ xref CAD ra tuyến 3D mọi hệ, phụ kiện, giá treo, CAD từng hệ, lệnh dựng Revit và trang xem 3D một tệp | Python: Dijkstra trên lưới thoát, MILP HiGHS, chấm va chạm độc lập · REST · MCP | **Đã có.** Hai căn mẫu KS05, KS06 đạt đủ cổng: [KS05](22-solver/vi-du/KS05.html), [KS06](22-solver/vi-du/KS06.html), kèm nhật ký giải |

Module 06 nằm ở [06-revit-agent-spec-template](06-revit-agent-spec-template/SKILL.md): mã nguồn lõi, lệnh gốc, script audit và một tệp spec mẫu số tự đặt. Nội dung các trang hướng dẫn của template và bảng spec đầy đủ không kèm.

Thứ tự một lượt dựng căn hộ: 06 kiểm template và màu hệ → 07 lấy bộ tờ và khung căn → 01 chỉ giữ hệ cần nhìn, crop đúng tầng → 03 thoát nước → 02 điều hòa và thông gió → 04 chữa cháy → 05 chấm → 08 bảng chú giải, 07 xuất tờ. Module 02, 03, 04 dùng chung một khung: đọc bản vẽ, chốt tuyến ngoài Revit, ghi vào Revit, đọc lại.

## Kiến trúc: ai gọi vào đâu

Nét liền là luồng đã có mã và đã đo. Nét đứt là luồng dự kiến.

```mermaid
flowchart TB
  A1[Agent<br/>Claude · Codex · Cursor · Jev] -->|MCP stdio / HTTP| CLI
  A2[Script · computer use] -->|REST /v1/selection/op| CLI
  A3[Người dùng] -->|dòng lệnh| CLI
  CLI[lp-revit-combine-cad.exe<br/>Rust · một tệp · chỉ 127.0.0.1]

  subgraph REVIT[Tiến trình Revit]
    P8080[revit-mcp-plugin<br/>TCP 8080 · JSON-RPC 2.0]
    SHIM[Lệnh gốc lp_selection<br/>command set · ExternalEvent]
    CORE[SelectionApi<br/>Catalog · IsWrite · Invoke]
    H[Handler và service của tool Selection<br/>cùng mã với cửa sổ WPF]
    API[(Revit API<br/>mô hình · view)]
    SC[send_code_to_revit<br/>biên dịch mã mỗi lượt]
    P8080 --> SHIM --> CORE --> H --> API
    P8080 --> SC -. chỉ thao tác đọc .-> CORE
  end

  CLI -->|11,5 ms mỗi lượt| P8080
  A1 -. đọc SKILL.md .-> SK[Skill 02 · 03 · 04 · 07 · 08]
  SK -. mã C# qua send_code .-> SC
  SK -. chọn hệ hiện / ẩn trước khi vẽ .-> CLI
  G[05 · Gauntlet loop<br/>giám khảo độc lập] -. soi sản phẩm thật của mọi module .-> API
```

Điểm chính của thiết kế:

- **Một lõi, nhiều cửa.** `SelectionApi` chỉ có ba hàm, vào và ra đều là chuỗi JSON. Lệnh gốc, REST, MCP và CLI đều chuyển nguyên `{op, args}` cho nó, nên thêm thao tác chỉ sửa một chỗ.
- **Không viết lại thuật toán.** Lõi lái đúng handler và service mà cửa sổ Selection đang dùng. Ba chỗ bản cửa sổ phải pick chuột thì lõi nhận `element_ids`; thiếu thì trả lỗi chứ không treo Revit.
- **Ghi phải được cho phép.** Client mặc định chỉ đọc. Thao tác đổi vùng chọn, view hoặc mô hình cần `--allow-write`, và lệnh gốc chỉ chạy khi yêu cầu có `allow_write: true`.
- **Lõi nằm trong add-in LPOpenBIM**, không kèm kho này. Thư mục `01-selection` có lệnh gốc, client, script UAT và hợp đồng thao tác (`catalog.json`).

## Dòng dữ liệu của một lượt gọi

```mermaid
sequenceDiagram
  participant Ag as Agent / script
  participant Cl as lp-revit-combine-cad.exe
  participant Pl as revit-mcp-plugin (luồng socket)
  participant Rv as Luồng Revit
  Ag->>Cl: tools/call selection_system_visibility {systems, mode}
  Cl->>Cl: tra catalog: thao tác ghi? có --allow-write?
  Cl->>Pl: TCP 8080 · {"method":"lp_selection","params":{op,args,allow_write,timeout_ms}}
  Pl->>Rv: xếp việc + ExternalEvent.Raise
  Rv->>Rv: SelectionApi.Invoke → handler → Transaction → Revit API
  Rv-->>Pl: JSON {ok, message, ms, …}
  Pl-->>Cl: JSON-RPC result
  Cl-->>Ag: structuredContent + round_trip_ms + via
```

Hết giờ được xử lý ở hai đầu: lệnh gốc bỏ cuộc trước client 5 giây và nói rõ việc **chưa chạy** (gọi lại an toàn) hay **đã bắt đầu** (kiểm mô hình trước khi gọi lại).

## Pipeline dự kiến của cả nhóm

```mermaid
flowchart LR
  T[06 · audit template<br/>hệ, màu, filter, tên] -.-> S[01 · selection<br/>hệ nào hiện, hệ nào ẩn, tầng nào]
  S -.-> D[02 ACMV · 03 thoát nước · 04 chữa cháy<br/>dựng tuyến]
  D -.-> G[05 · gauntlet<br/>giám khảo độc lập soi kết quả]
  G -. một lỗi lớn nhất mỗi vòng .-> D
```

Module 01 và 06 có lõi gọi được bằng lệnh. Module 02–04 là skill: agent đọc hướng dẫn rồi gửi mã vào Revit, nên mỗi lượt gọi chịu chi phí biên dịch của đường `send_code`. Mã nguồn module 06 nằm ở `06-revit-agent-spec-template/core/`, tách khỏi cây build của `01-selection`: `build.ps1` ở đó tự bỏ qua tệp nguồn không có và `command.json` chỉ khai lệnh `lp_selection`. Muốn có lệnh `lp_spec_template` thì chép `core/modules/spec-template/` và `core/commandset/LpSpecTemplateCommand.cs` vào cây build rồi khai thêm lệnh trong `command.json`; cả hai module đều cần Revit API và lõi Selection mà kho không kèm. Bộ lệnh build cho Revit 2022–2024; lõi Selection build sạch cho 2022–2026.

## Công nghệ

| Lớp | Công nghệ | Ghi chú |
|---|---|---|
| Lõi | C#, .NET Framework 4.8 và .NET 8, Revit API | chạy trên luồng Revit; UAT trên Revit 2022, build sạch cho 2022–2026 |
| Lệnh gốc | C#, RevitMCPSDK `IRevitCommand`, `ExternalEvent` | một lệnh cho mỗi module: `lp_selection`, `lp_spec_template` |
| Dây nối | JSON-RPC 2.0 qua TCP 127.0.0.1:8080 | một yêu cầu mỗi kết nối |
| Client | Rust, phụ thuộc duy nhất `serde_json` | tệp chạy 383 KB, đa module |
| MCP | 2025-06-18, stdio và HTTP `POST /mcp` | mỗi thao tác là tool `selection_<op>` |
| REST | `GET /health` · `GET /v1/ops` · `POST /v1/selection/<op>` | bắt `Content-Type: application/json`, bác `Origin` lạ |
| UAT | Python, chỉ thư viện chuẩn | đọc lại độc lập bằng mã gửi thẳng vào Revit |

## Đã đo được gì

Revit 2022, mô hình MEP 86.557 phần tử, view 3D 20.432 phần tử.

| Phép đo | Kết quả |
|---|---|
| Lệnh gốc, mỗi lượt gọi | trung vị 11,5 ms |
| Gửi mã `send_code`, mỗi lượt gọi | trung vị 650 ms |
| Ẩn / hiện một hệ (35 hệ) | trung vị 243 / 247 ms ở lõi 1.4.0; 881 / 704 ms ở lõi 1.9.3 (dò hệ theo mọi connector, kéo theo đường tâm và phần tử con), chưa tối ưu lại |
| Crop theo một tầng (57 tầng, mép khớp trong 1 mm) | trung vị 133 ms |
| Chọn tương tự | 107–285 ms |
| Chỉ còn thấy một hệ, cô lập tạm không dựng khung | 363 ms |
| Chỉ còn thấy một hệ, view filter theo hệ (lưu theo view, vẫn thấy kiến trúc) | 2–5 s |
| Chỉ còn thấy một hệ, ẩn từng phần tử (lưu theo view) | 7–12 s |

Vì sao cách cuối chậm: lệnh ẩn 16.577 phần tử chỉ 200 ms, nhưng Revit dựng lại hình mất 8,4 s. So bốn cách ẩn nằm ở [01-selection/SKILL.md](01-selection/SKILL.md).

UAT ghi trên mô hình thật ở lõi 1.9.3: **139/139 ca**, view trở về đúng nguyên trạng (so từng id). Gồm chọn hệ qua MCP bằng mã viết tắt, ẩn rồi hiện từng hệ (35/35), cô lập và cô lập thay thế, crop từng tầng (57/57) và các dải tầng, xoay Section Box và Crop Region theo ống, "chỉ giữ" bằng ẩn từng phần tử và bằng view filter (kể cả thay thế A → B, view nhân bản, thiết bị nối nhiều hệ). Phép chấm đọc lại bằng mã riêng gửi thẳng vào Revit, đếm theo tham số và connector của từng phần tử.

Cổng đã đỏ thật nhiều lần trước khi xanh: UAT đi từ 10/19 lên 139/139 qua mười mấy bản lõi, và bốn lượt duyệt độc lập (ba lần bác, một lần chấp thuận có điều kiện ở lõi 1.9.1). Bản 1.9.3 chưa được duyệt lại. Những hành vi của Revit đo được dọc đường (đường tâm là phần tử riêng, luật view filter phải khẳng định, thứ tự gỡ filter…) nằm ở mục "Bẫy đã đo" của [01-selection/SKILL.md](01-selection/SKILL.md).

## Giới hạn

- Module 01 cần add-in LPOpenBIM có lõi `SelectionApi` và giấy phép hợp lệ của tool Selection. Kho này không kèm add-in.
- Mới chạy trên Revit 2022, view 3D, một mô hình. Mặt bằng, mặt cắt và Revit 2023–2026 chưa UAT.
- Các thao tác khối file link, kiểm dưới trần, thông thủy, `crop_xy` mới có mã, chưa UAT ghi.
- Lệnh chạy trên tài liệu và view đang mở trong Revit. Truyền `expect_document` và `expect_view_id` để bị từ chối khi người dùng đã chuyển sang tài liệu hoặc view khác.
- Thiết bị nối nhiều hệ thuộc mọi hệ nó nối: `hide` chỉ ẩn khi mọi hệ của vật đều nằm trong danh sách, nên ẩn hai hệ bằng hai lệnh riêng thì thiết bị nối cả hai vẫn hiện.
- Số đo là của một mô hình. Mô hình khác đo lại bằng lệnh `bench` và script UAT.
