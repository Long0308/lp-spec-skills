# lp-revit-combine-cad

Nhóm công cụ để agent (Claude, Codex, Cursor, Jev, computer use) điều khiển Autodesk Revit bằng lệnh thay cho bấm chuột, phục vụ dựng bản vẽ phối hợp MEP. Mỗi công cụ trong nhóm là một **module có số**; thao tác trong module có ID `MM.NN` dùng chung cho tài liệu, sổ việc và báo cáo UAT.

| ID | Module | Làm gì | Kiểu | Trạng thái trong kho này |
|---|---|---|---|---|
| **01** | [`selection`](01-selection/) | Chọn, ẩn, hiện, cô lập theo hệ (tên hoặc mã viết tắt); crop theo tầng hoặc dải tầng; xoay khung theo ống; kiểm dưới trần; thông thủy | Lõi trong Revit + lệnh gốc + CLI / REST / MCP | Đã có. Lõi 1.6.0; UAT đủ gần nhất 111/111 ở lõi 1.4.0 |
| 02 | `revit-agent-acmv` | Vẽ hệ thống thông gió và điều hòa không khí | Skill cho agent | Chưa phát hành: đang lược dữ liệu dự án |
| 03 | `revit-agent-drainage` | Vẽ hệ thống thoát nước và cấp nước | Skill cho agent | Chưa phát hành: đang lược dữ liệu dự án |
| 04 | `revit-agent-fp` | Vẽ hệ thống chữa cháy | Skill cho agent | Chưa phát hành: đang lược dữ liệu dự án |
| **05** | [`revit-gauntlet-loop`](05-revit-gauntlet-loop/) | Vòng nghiệm thu: người làm và giám khảo tách biệt, soi sản phẩm thật, mỗi vòng sửa một lỗi lớn nhất | Skill cho agent | Đã có |
| 06 | `revit-agent-spec-template` (trước là `revit-browser-tree-audit`) | Spec template Revit: cây Project Browser, quy cách đặt tên, bảng màu hệ, legend và filter; audit và dựng lại cây Views | Đang dựng lõi theo khuôn module 01 | Chưa phát hành |

Bốn module chưa phát hành được viết trong lúc làm dự án thật, còn mang số hiệu bản vẽ, khối lượng và tên dự án. Chúng chỉ vào kho sau khi được lược và soát lại.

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
  A1 -. đọc SKILL.md .-> SK[Skill 02 · 03 · 04 · 06]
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

Hiện chỉ module 01 có lõi gọi được bằng lệnh. Module 02–04 và 06 là skill: agent đọc hướng dẫn rồi gửi mã vào Revit, nên mỗi lượt gọi chịu chi phí biên dịch của đường `send_code`.

## Công nghệ

| Lớp | Công nghệ | Ghi chú |
|---|---|---|
| Lõi | C#, .NET Framework 4.8, Revit API | chạy trên luồng Revit; đã chạy Revit 2022 |
| Lệnh gốc | C#, RevitMCPSDK `IRevitCommand`, `ExternalEvent` | một lệnh `lp_selection` |
| Dây nối | JSON-RPC 2.0 qua TCP 127.0.0.1:8080 | một yêu cầu mỗi kết nối |
| Client | Rust, phụ thuộc duy nhất `serde_json` | tệp chạy 358 KB |
| MCP | 2025-06-18, stdio và HTTP `POST /mcp` | mỗi thao tác là tool `selection_<op>` |
| REST | `GET /health` · `GET /v1/ops` · `POST /v1/selection/<op>` | bắt `Content-Type: application/json`, bác `Origin` lạ |
| UAT | Python, chỉ thư viện chuẩn | đọc lại độc lập bằng mã gửi thẳng vào Revit |

## Đã đo được gì

Revit 2022, mô hình MEP 86.557 phần tử, view 3D 20.432 phần tử.

| Phép đo | Kết quả |
|---|---|
| Lệnh gốc, mỗi lượt gọi | trung vị 11,5 ms |
| Gửi mã `send_code`, mỗi lượt gọi | trung vị 650 ms |
| Ẩn / hiện một hệ (35 hệ) | trung vị 243 / 247 ms |
| Crop theo một tầng (57 tầng, mép khớp trong 1 mm) | trung vị 133 ms |
| Chọn tương tự | 107–285 ms |
| Chỉ còn thấy một hệ, cô lập tạm không dựng khung | 363 ms |
| Chỉ còn thấy một hệ, ẩn từng phần tử (lưu theo view) | 4,5–11 s |

Vì sao cách cuối chậm: lệnh ẩn 16.577 phần tử chỉ 200 ms, nhưng Revit dựng lại hình mất 8,4 s. So bốn cách ẩn nằm ở [01-selection/SKILL.md](01-selection/SKILL.md).

UAT ghi trên mô hình thật ở lõi 1.4.0: 111/111 ca. Gồm ẩn rồi hiện từng hệ (35/35), cô lập, cô lập thay thế, ẩn khi có Section Box, crop từng tầng (57/57), chỉ giữ một hệ, và so từng id để chắc view trở về nguyên trạng.

Thêm sau lượt đó, mới thử cỡ nhỏ: crop tầng hầm trên cùng, dải hai tầng hầm, dải ba tầng tháp (mép khớp cao độ Level); xoay Section Box theo ống (lệch 0,00003, giữ tâm và kích thước). Xoay Crop Region trên mặt bằng đã sửa theo công thức đo đúng nhưng chưa chạy lại qua tool. Chọn theo hệ bằng mã viết tắt (lõi 1.6.0) chưa UAT.

## Giới hạn

- Module 01 cần add-in LPOpenBIM có lõi `SelectionApi` và giấy phép hợp lệ của tool Selection. Kho này không kèm add-in.
- Mới chạy trên Revit 2022, view 3D, một mô hình. Mặt bằng, mặt cắt và Revit 2023–2026 chưa UAT.
- Các thao tác khối file link, kiểm dưới trần, thông thủy, `crop_xy` mới có mã, chưa UAT ghi.
- Lệnh chạy trên tài liệu đang mở trong Revit. Truyền `expect_document` để bị từ chối khi người dùng đã chuyển sang tài liệu khác.
- Số đo là của một mô hình. Mô hình khác đo lại bằng lệnh `bench` và script UAT.
