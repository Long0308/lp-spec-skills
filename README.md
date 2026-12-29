<!-- khung:phien-ban khong ly-do="kho gom nhiều skill, mỗi skill có số riêng" -->
<!-- khung:doi-ten muc=5 ly-do="kho là bộ skill cho agent, không có chatbot RAG" -->
<div align="center">

# LP Spec Skills

**So sánh bản vẽ, bốc khối lượng, bản shop CAD, báo giá BIM và điều khiển Revit bằng lệnh: bộ skill cho Claude, Codex, Cursor**

> 👨‍💻 **Architect & Maintainer:** **Pham Phi Long**<br>
> 🐙 **GitHub:** [Long0308](https://github.com/Long0308)

![lp-spec-qltk 0.6.2](https://img.shields.io/badge/lp--spec--qltk-0.6.2-0B4FD9?style=for-the-badge)
![lp-revit-combine-cad lõi 1.9.3](https://img.shields.io/badge/lp--revit--combine--cad-l%C3%B5i_1.9.3-0B4FD9?style=for-the-badge)
![Giấy phép MIT](https://img.shields.io/badge/Gi%E1%BA%A5y_ph%C3%A9p-MIT-3E8914?style=for-the-badge)

![Python 3.11 – 3.13](https://img.shields.io/badge/Python-3.11_%E2%80%93_3.13-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI 0.128](https://img.shields.io/badge/FastAPI-0.128-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Rust lpfast · client](https://img.shields.io/badge/Rust-lpfast_%C2%B7_client-0A2540?style=for-the-badge&logo=rust&logoColor=white)
![C# Revit API](https://img.shields.io/badge/C%23-Revit_API-5C6795?style=for-the-badge)

![PDF PyMuPDF 1.27](https://img.shields.io/badge/PDF-PyMuPDF_1.27-0B4FD9?style=for-the-badge)
![CAD ezdxf 1.4 · AutoCAD](https://img.shields.io/badge/CAD-ezdxf_1.4_%C2%B7_AutoCAD-00A0E9?style=for-the-badge)
![OCR RapidOCR 3.4](https://img.shields.io/badge/OCR-RapidOCR_3.4-5C6795?style=for-the-badge)
![Excel openpyxl 3.1](https://img.shields.io/badge/Excel-openpyxl_3.1-217346?style=for-the-badge)

![MCP 2.2](https://img.shields.io/badge/MCP-2.2-0B4FD9?style=for-the-badge)
![Hợp đồng REST · MCP · CLI](https://img.shields.io/badge/H%E1%BB%A3p_%C4%91%E1%BB%93ng-REST_%C2%B7_MCP_%C2%B7_CLI-0B4FD9?style=for-the-badge)
![Đối chứng OpenTakeoff · maiyulao-cad](https://img.shields.io/badge/%C4%90%E1%BB%91i_ch%E1%BB%A9ng-OpenTakeoff_%C2%B7_maiyulao--cad-5C6795?style=for-the-badge)

*Đọc hai bộ phát hành bản vẽ, chỉ ra chỗ thay đổi, bốc khối lượng, dựng bản shop điện dạng CAD, lập báo giá BIM, và để agent điều khiển Revit bằng lệnh.*

**Nền tảng:** `Python` · `PyMuPDF` · `ezdxf` · `AutoCAD accoreconsole` · `Rust` · `C# Revit API` · `FastAPI` · `MCP` · `openpyxl`

**[Xem kết quả ví dụ trực tuyến](https://long0308.github.io/lp-spec-skills/)**

</div>

> **Mục tiêu cốt lõi:** Đưa việc đọc hồ sơ, bốc khối lượng và dựng mô hình phối hợp thành các lệnh mà agent gọi được. Kết luận lấy từ chữ, nét và phép đo; mô hình ngôn ngữ chỉ chọn bước chạy và đọc kết quả.

---

## 📑 Mục lục (Table of Contents)

<details open>
<summary><b>✨ 1. <a href="#tinh-nang">Tính Năng Đột Phá (Core Capabilities)</a></b> — hai nhóm skill, trạng thái, giới hạn</summary>

- [1.1 Nhóm 1: hồ sơ bản vẽ](#nhom-1)
- [1.2 Nhóm 2: điều khiển Revit bằng lệnh](#nhom-2)
- [1.3 Đã đo được gì](#da-do)
- [1.4 Giới hạn](#gioi-han)

</details>

- 🏛 **2. [Kiến Trúc Hệ Thống & So Sánh (Architecture)](#kien-truc)** — sơ đồ, công nghệ, vai của OpenTakeoff
- 🚦 **3. [Luồng Xử Lý Dữ Liệu — End-to-End Pipeline](#pipeline)** — từ bản vẽ tới báo cáo và mô hình
- 🔄 **4. [Luồng Dữ Liệu Chi Tiết (Data Flow & Triggers)](#du-lieu)** — ai gọi, dữ liệu đi đâu
- 💬 **5. [Dùng Qua Trợ Lý AI](#chatbot)** — câu lệnh mẫu cho Claude, Codex, Cursor
- ⚙️ **6. [Cấu Hình](#cau-hinh)** — quy định theo dự án
- 🚀 **7. [Hướng Dẫn](#huong-dan)** — cài, chạy, kiểm, góp ý
- 🌐 **8. [Trang Giới Thiệu (Page)](#page)**
- 🧭 **9. [Lộ Trình](#lo-trinh)**
- 📄 **10. [Giấy Phép Và Nguồn](#giay-phep)**

---

<a id="tinh-nang"></a>
## ✨ 1. Tính Năng Đột Phá (Core Capabilities)

Hai nhóm skill, dùng trong Claude, Codex, Cursor hoặc chạy thẳng bằng dòng lệnh. **Nhóm 1** là ba skill cho người làm hồ sơ bản vẽ xây dựng; **Nhóm 2** là [`lp-revit-combine-cad`](#nhom-2), để agent điều khiển Revit bằng lệnh. Với Nhóm 1, mọi bước xử lý nằm trên máy của bạn và bản vẽ không gửi đi đâu. Với Nhóm 2, lõi chạy trong Revit trên máy bạn; agent bạn dùng (Claude, Codex, Cursor…) sẽ nhận tên hệ, tên view và kết quả lệnh để làm việc.

<a id="nhom-1"></a>
### 1.1 Nhóm 1: hồ sơ bản vẽ

| Skill | Làm gì |
|---|---|
| [`lp-spec-qltk`](lp-spec-qltk/) | So sánh hai bộ phát hành bản vẽ (PDF, DWG, DXF), đánh dấu chỗ thay đổi, bốc khối lượng sơ bộ trên bản vẽ, dựng bản shop điện dạng CAD, kiểm soát thiết kế kiến trúc |
| [`lp-spec-baogia`](lp-spec-baogia/) | Từ gói hồ sơ bản vẽ lập file Excel báo giá công tác BIM: phạm vi theo LOD, điều khoản, lộ trình, thanh toán theo đợt, kèm trang web tương tác cùng số |
| [`pdf-drawing-extract`](pdf-drawing-extract/) | Trích chữ, nhãn và nét có toạ độ từ PDF bản vẽ mà không dùng AI; đưa PDF vector về toạ độ CAD (DXF), OCR theo ô chạy trên máy, kiểm chồng với DWG |

Ba skill đi chung một kho vì chung đầu vào: `pdf-drawing-extract` là cách đọc PDF bản vẽ, `lp-spec-qltk` đọc và kiểm kê hồ sơ, `lp-spec-baogia` lấy sổ đăng ký bản vẽ để tính phạm vi và giá.

<a id="nhom-2"></a>
### 1.2 Nhóm 2: `lp-revit-combine-cad`, agent điều khiển Revit bằng lệnh

Nhóm công cụ để agent (Claude, Codex, Cursor, Jev, computer use) điều khiển Autodesk Revit qua REST, MCP hoặc dòng lệnh khi dựng bản vẽ phối hợp MEP, thay cho bấm chuột. Mỗi công cụ là một module có số.

| ID | Skill / module | Làm gì | Trạng thái |
|---|---|---|---|
| 01 | [`selection`](lp-revit-combine-cad/01-selection/) | Chọn, ẩn, hiện, cô lập, chỉ giữ theo hệ MEP (tên hoặc mã viết tắt như SA, RA); crop theo tầng hoặc dải tầng; xoay Section Box và Crop Region theo ống. 30 thao tác | **Đã có.** Lõi 1.9.3, UAT 139/139 ca trên một mô hình thật (Revit 2022), build sạch cho Revit 2022–2026 |
| 02 | [`revit-agent-acmv`](lp-revit-combine-cad/02-revit-agent-acmv/) | Dựng điều hòa và thông gió từ bản vẽ thiết kế: FCU, hộp và miệng gió, ống gió cấp / hồi / tươi / hút, ống nước lạnh, ống nước ngưng | **Đã có.** Skill: luật vẽ, trình tự từ bản vẽ đến tuyến, bẫy Revit. Đã dựng thử trên một căn hộ mẫu; bản có lõi gọi bằng lệnh đang thử, chưa đưa vào kho |
| 03 | [`revit-agent-drainage`](lp-revit-combine-cad/03-revit-agent-drainage/) | Dựng thoát nước và thông hơi: nhận cỡ ống và độ dốc từ bản vẽ, đổi hướng bằng lơi 45°, nhập nhánh bằng Y 45°, bẫy, thông tắc, trục đứng | **Đã có.** Skill: bốn vai vẽ, luật vẽ, bẫy Revit. Đã dựng trọn một căn hộ mẫu (71 ống, 60 phụ kiện, dốc nhỏ nhất 0,97%); bản có lõi gọi bằng lệnh đang thử, chưa đưa vào kho |
| 04 | [`revit-agent-fp`](lp-revit-combine-cad/04-revit-agent-fp/) | Dựng hệ sprinkler: đọc nhãn và cỡ ống, đối chiếu đầu phun, cổ cò lấy từ đỉnh ống chính | **Đã có.** Skill và bộ quy tắc phân loại đầu phun có test. Bước dựng trong Revit chưa có biên nhận; bản có lõi gọi bằng lệnh đang thử, chưa đưa vào kho |
| 05 | [`revit-gauntlet-loop`](lp-revit-combine-cad/05-revit-gauntlet-loop/) | Vòng nghiệm thu: người làm và giám khảo tách biệt, soi sản phẩm thật, mỗi vòng sửa một lỗi lớn nhất | **Đã có** |
| 06 | [`revit-agent-spec-template`](lp-revit-combine-cad/06-revit-agent-spec-template/SKILL.md) | Audit template Revit: cây Project Browser, quy cách đặt tên, hệ ⇄ mã ⇄ màu; xem trước và dựng lại cây Views. 11 thao tác | Có lõi gọi bằng lệnh, thao tác đọc đã chạy trong Revit, thao tác ghi chưa chạy. Kèm mã nguồn lõi để đọc và tự biên dịch; nội dung các trang hướng dẫn của template không kèm |
| 07 | [`revit-mcp-copy-duplicate-sheet`](lp-revit-combine-cad/07-revit-mcp-copy-duplicate-sheet/) | Bê bộ chi tiết giữa hai sheet, hai tệp hoặc hai phiên bản Revit; đặt khung nhìn đúng vị trí | **Đã có.** Skill, đã chạy thật |
| 08 | [`revit-mcp-legend-standardize`](lp-revit-combine-cad/08-revit-mcp-legend-standardize/) | Chuẩn hoá bảng chú giải MEP: năm cột, màu và nét theo hệ, tạo bảng từ hệ có thật trong mô hình | **Đã có.** Skill và một script tạo bảng chú giải, đã chạy thật |
| 09 | [`cad-revit-bridge`](lp-revit-combine-cad/09-cad-revit-bridge/) | Cầu nối AutoCAD / ZWCAD với Revit trên cùng máy: đẩy tên layer và block sang Revit, tạo ống theo layer | **Đã có.** Mô tả kiến trúc và giao thức; mã plugin không kèm |

Module 06 kèm mã nguồn lõi và script audit; nội dung các trang hướng dẫn của template và bảng spec đầy đủ không kèm, chỉ có một tệp spec mẫu số tự đặt. Một lượt dựng căn hộ đi theo thứ tự 06 → 07 → 01 → 03 → 02 → 04, module 05 chấm kết quả. Kiến trúc, dòng dữ liệu và số đo: [README của nhóm](lp-revit-combine-cad/README.md). Cách đưa một tool Revit khác vào nhóm: [công thức bảy bước](lp-revit-combine-cad/01-selection/references/cong-thuc-chuyen-tool-thanh-module.md).

Hai module mới đang thử, chưa đưa vào kho: 10 đọc bản vẽ CAD trong Revit (chỉ đọc) và 11 kiểm, tách khoảng cách ống.

<a id="da-do"></a>
### 1.3 Đã đo được gì

Số dưới đây đo trên chính bản trong kho này, ngày 28/12/2026.

| Hạng mục | Kết quả |
|---|---|
| Bộ thử lõi `lp-spec-qltk` | 234/234 ca đạt |
| Bộ thử `lp-spec-baogia` | 438 ca đạt, 5 bỏ qua; 202 ca không chạy được vì cần số liệu dự án thật không có trong kho |
| Bộ thử `pdf-drawing-extract` | 17/17 ca đạt (phần đối chiếu tên hệ); lệnh `pdf_to_cad.py` chưa chạy lại trên bản trong kho |
| Quét khoá và tên riêng trước khi đưa lên | không thấy khoá nào |

Chưa đo: cài từ kho này trên một máy sạch, chạy trên Linux và macOS.

<a id="gioi-han"></a>
### 1.4 Giới hạn

> **Đọc trước khi dùng.** Khối lượng do `lp-spec-qltk` bốc là sơ bộ, và bản shop dựng tự động chưa qua người duyệt. Kết quả dùng để rà soát, không thay cho hồ sơ đã ký.

- `pdf-drawing-extract` trong kho là bản rút gọn: tài liệu và các script gắn với hồ sơ thật không kèm theo. Bộ cài `.msi` chưa gồm skill này.
- Kho không kèm số liệu của dự án thật. `lp-spec-baogia` chỉ có hai dự án mẫu (`mau`, `mau2`); ba tệp thử dựa trên số liệu dự án thật đã được bỏ ra.
- Bảng đơn giá, điều khoản tham chiếu và nội dung sổ tay BIM của đơn vị không có trong kho. Bạn tự nhập đơn giá của mình vào `du_an/<mã>.py`.
- Mẫu tên lớp, tiền tố mã thiết bị và mẫu khung tên trong `lp-spec-qltk/profiles/` đo trên một dự án. Hồ sơ mới cần dò lại.
- Khối lượng chỉ gồm tuyến nằm ngang trên mặt bằng, chưa có ống đứng, chưa nhân số tầng.
- Bước `truc-dung` (đọc sơ đồ trục đứng theo từng khoảng tầng) còn thử nghiệm: mới kiểm trên PDF tự dựng, chưa đối chiếu với bản vẽ thật, và chưa nằm trong lệnh `chay`.
- Bản shop điện: nhãn về tủ và đọc sơ đồ nguyên lý chưa làm; mặt cắt tường cần người dùng cho chiều cao tầng.
- Kết cấu chưa thử. Bản scan không đo tự động được.
- Lõi Rust không có sẵn dạng nhị phân trong kho. Không dựng nó thì lõi chạy bằng Python, chậm hơn.
- Nhóm 2: lõi dựng của module 02, 03, 04 mới kiểm ngoài Revit, chưa lệnh dựng nào chạy ghi thật trong Revit nên chưa phát hành.

---

<a id="kien-truc"></a>
## 🏛 2. Kiến Trúc Hệ Thống & So Sánh (Architecture)

Sơ đồ mô tả mã trong kho này. Nét liền là luồng đã có mã, nét đứt là công cụ ngoài chỉ dùng để đối chứng.

### Tổng thể: ai gọi vào đâu

```mermaid
%%{init: {'theme': 'neutral'}}%%
flowchart TB
  U1[Người dùng<br/>bấm SO-SANH.cmd] --> CLI
  U2[Claude · Codex · Cursor<br/>gõ /lp-spec-qltk, /lp-spec-baogia] --> SK[SKILL.md<br/>chọn bước chạy]
  U3[Claude Desktop<br/>chương trình AI khác] --> MCP[MCP · công cụ qltk_…]
  U4[Trình duyệt trên máy] --> WEB[Trang web trên máy<br/>FastAPI · REST /v1]
  SK --> CLI[Dòng lệnh<br/>python -m lpspec]
  subgraph MAY[Máy của bạn · Windows]
    CLI --> SV[service<br/>một lõi cho mọi cửa vào]
    MCP --> SV
    WEB --> SV
    SV --> LOI[core/lpspec<br/>luật tất định]
    LOI --> KQ[(Thư mục kết quả<br/>JSON · HTML · PDF · Excel · DXF · DWG)]
    LOI -. tiến trình con .-> NGOAI[OpenTakeoff · maiyulao-cad · diff-pdf]
    LOI --> ACAD[AutoCAD không cửa sổ<br/>đọc và lưu DWG]
    SK --> BG[core/lp_baogia<br/>dựng Excel có công thức]
    KQ -. sổ bản vẽ .-> BG
    BG --> XL[(Báo giá .xlsx<br/>trang web một tệp)]
  end
```

Hai skill `lp-spec-qltk` và `lp-spec-baogia` cùng một cách chia tầng:

| Tầng | `lp-spec-qltk` | `lp-spec-baogia` |
|---|---|---|
| Quy định theo dự án | `profiles/` (JSON: tên lớp, mã thiết bị, khung tên, cỡ ống) | `du_an/<mã>.py` |
| Lõi | `core/lpspec` | `core/lp_baogia` |
| Cửa vào | dòng lệnh, REST `/v1`, MCP `qltk_…`, trang web trên máy | dòng lệnh, trang web một tệp |
| Cổng kiểm | `cong/` và `tests/` | `scripts/kiem_*.py` và `tests/` |

Ba nguyên tắc giữ xuyên suốt:

1. **Luật tất định.** Kết luận lấy từ chữ có toạ độ, nét vector và phép đo. Mô hình ngôn ngữ chỉ chọn bước chạy và đọc kết quả, không đoán nội dung bản vẽ.
2. **Người làm không tự chấm.** Mỗi cổng có lỗi cấy: cố tình làm sai một bước, cổng phải báo đỏ thì mới tin được khi nó báo xanh.
3. **Số có nguồn.** Mỗi giá trị truy được về tờ, toạ độ hoặc ô Excel sinh ra nó.

Tài liệu sâu hơn: [lp-spec-qltk/references/kien-truc-loi.md](lp-spec-qltk/references/kien-truc-loi.md), [lp-spec-baogia/references/KIEN-TRUC.md](lp-spec-baogia/references/KIEN-TRUC.md).

Kiến trúc Nhóm 2 nằm ở [README của nhóm](lp-revit-combine-cad/README.md).

### 2.1 Công nghệ

| Phần | Dùng gì |
|---|---|
| Đọc PDF vector, chữ có toạ độ | PyMuPDF |
| Đọc và ghi DXF, layout, khung nhìn | ezdxf |
| Lõi đọc nét nhanh | Rust (`native/lpfast`), tự lùi về Python khi không chắc |
| Đọc danh mục bản vẽ dạng ảnh | RapidOCR chạy trên máy |
| So ảnh, đo nét | OpenCV, NumPy |
| Excel có công thức | openpyxl |
| REST và trang web trên máy | FastAPI, uvicorn |
| MCP cho ứng dụng AI | `mcp` (Python) |
| Trang web báo giá và lab 3D | JavaScript, TypeScript, Vite |
| Công cụ đối chứng, gọi qua tiến trình con | OpenTakeoff, maiyulao-cad, diff-pdf, pdfcompare |
| Lõi và lệnh gốc trong Revit (Nhóm 2) | C#, Revit API |
| Client gọi Revit: CLI, REST, MCP (Nhóm 2) | Rust, một tệp chạy |

### 2.2 Công nghệ CAD

| Việc | Cách làm |
|---|---|
| Đọc DXF | `ezdxf` đọc thẳng: lớp, khối, thuộc tính, layout, khung nhìn |
| Đọc DWG và DWT | AutoCAD không cửa sổ (`accoreconsole`, lệnh `DXFOUT`) xuất ra DXF trên bản sao ở thư mục tạm, rồi `ezdxf` đọc. |
| So hai tệp CAD | maiyulao-cad so theo từng thực thể (thêm, bỏ, sửa, kèm tên lớp và khung bao); lõi tự so thêm theo chữ và nét |
| Ghi bản shop | `ezdxf` dựng Model và từng layout có khung tên, khung nhìn đúng tỉ lệ, lớp và kiểu chữ theo mẫu CAD của nhà thầu, kiểu nét mang cỡ ống; AutoCAD không cửa sổ lưu thành DWG và in thử |
| Khối lượng từ CAD | đo mét tuyến và đếm khối theo lớp, đối chiếu với số đo trên PDF |

### 2.3 So sánh: lõi tự viết và công cụ đối chứng

[OpenTakeoff](https://github.com/Kentucky-ai/opentakeoff) là công cụ mã nguồn mở (AGPL-3.0) để bốc khối lượng và so revision trên bản vẽ PDF vector. Nó căn hai tờ theo nét rồi chỉ ra vùng nét thêm, bớt, sửa, dời, và có bộ đọc chữ PDFium.

Ở đây nó giữ vai **đối chứng độc lập**: lõi tự so và tự đo, rồi gọi OpenTakeoff trong một tiến trình con, chặn mạng, để xem hai bên có ra cùng kết luận không. Lõi không lấy kết quả của nó làm kết luận, và không chép mã của nó. [maiyulao-cad](https://github.com/daugf2527/maiyulao-cad) (AGPL-3.0) giữ vai tương tự cho tệp CAD.

Cả hai không nằm trong kho này; `CAI-DAT.cmd` tải đúng bản đã ghim về máy bạn.

| Tiêu chí | Lõi `lpspec` | OpenTakeoff | maiyulao-cad |
|---|---|---|---|
| Vai trong kho | ra kết luận | đối chứng tệp PDF | đối chứng tệp CAD |
| Cách chạy | trong tiến trình chính | tiến trình con, chặn mạng | tiến trình con |
| Giấy phép | MIT | AGPL-3.0 | AGPL-3.0 |
| Có trong kho | có | không, `CAI-DAT.cmd` tải bản đã ghim | không, `CAI-DAT.cmd` tải bản đã ghim |

---

<a id="pipeline"></a>
## 🚦 3. Luồng Xử Lý Dữ Liệu — End-to-End Pipeline

```mermaid
%%{init: {'theme': 'neutral'}}%%
flowchart LR
  subgraph Q[lp-spec-qltk · core/lpspec]
    A[Bộ cũ<br/>PDF · DWG · DXF] --> K[kiểm kê<br/>chữ có toạ độ, khung tên, số bản vẽ]
    B[Bộ mới] --> K
    K --> G[so sánh<br/>ghép cặp tờ, so chữ và nét]
    G --> P[phân tích<br/>từ điển dự án, hệ, loại phòng]
    P --> S1[hai bên · thẻ · mây đánh dấu]
    P --> S2[so CAD theo thực thể]
    P --> S3[khối lượng<br/>mét tim, đếm thiết bị]
    P --> S4[điện<br/>thiết bị, mạch, tuyến]
    S4 --> S6[bản shop CAD<br/>Model, layout, khung tên]
    P --> S5[kiểm soát kiến trúc]
    F[lpfast · Rust<br/>đọc nét nhanh] --> K
    PR[(profiles/<br/>quy định theo dự án)] --> P
    PR --> S6
  end
  subgraph BG[lp-spec-baogia · core/lp_baogia]
    H[quét hồ sơ<br/>sổ đăng ký bản vẽ] --> D[(du_an/mã.py<br/>diện tích, đơn giá, phạm vi)]
    D --> X[dựng Excel<br/>mọi số là công thức]
    X --> C[cổng G1 đến G6]
    X --> W[trang web tương tác]
    X --> L[lộ trình · thanh toán theo đợt]
  end
  K -. sổ bản vẽ .-> H
  S1 --> R[báo cáo HTML · Excel · bộ dữ liệu]
  S2 --> R
  S3 --> R
  S5 --> R
  S6 --> R
  OT[OpenTakeoff] -. đối chứng .-> G
  MC[maiyulao-cad] -. đối chứng .-> S2
```

Nhóm 2 đi theo thứ tự: kiểm template và màu hệ (06) → lấy bộ tờ và khung căn (07) → lọc hệ, crop đúng tầng (01) → thoát nước (03) → điều hòa và thông gió (02) → chữa cháy (04). Module 05 chấm kết quả sau mỗi bước dựng.

---

<a id="du-lieu"></a>
## 🔄 4. Luồng Dữ Liệu Chi Tiết (Data Flow & Triggers)

| Điểm kích hoạt | Ai hoặc cái gì gọi | Dữ liệu đi | Ghi ở đâu |
|---|---|---|---|
| Bấm `SO-SANH.cmd` | người dùng | hai thư mục bộ cũ, bộ mới | thư mục kết quả trên máy |
| `python -m lpspec …` | dòng lệnh, SKILL.md | đường dẫn hồ sơ, hồ sơ quy định | thư mục kết quả trên máy |
| Công cụ `qltk_…` | ứng dụng AI qua MCP | tham số JSON | cùng lõi `service` với dòng lệnh |
| REST `/v1` | trang web trên máy | tham số JSON | cùng lõi `service` với dòng lệnh |
| `scripts/lap_bao_gia.py` | dòng lệnh, SKILL.md | `du_an/<mã>.py` | tệp `.xlsx` |
| Thao tác của Nhóm 2 | agent qua CLI, REST hoặc MCP | `{op, args}` | tài liệu Revit đang mở; thao tác ghi cần `--allow-write` |

---

<a id="chatbot"></a>
## 💬 5. Dùng Qua Trợ Lý AI

Kho không có chatbot và không có RAG. Trợ lý AI trên máy bạn đọc `SKILL.md` rồi gọi lệnh.

Vài câu lệnh mẫu, bản đủ ở [docs/HUONG-DAN-PROMPT.pdf](docs/HUONG-DAN-PROMPT.pdf):

- `/lp-spec-qltk so sánh bộ cũ ở <thư mục bộ cũ> với bộ mới ở <thư mục bộ mới>, liệt kê tờ đổi nhiều nhất`
- `/lp-spec-qltk bốc mét ống chữa cháy tầng 5 của bộ mới`
- `/lp-spec-qltk dựng bản shop điện cho tờ E-105`
- `/lp-spec-baogia lập báo giá BIM cho gói hồ sơ ở <thư mục bộ mới> theo dự án mẫu`

---

<a id="cau-hinh"></a>
## ⚙️ 6. Cấu Hình

| Chỗ khai | Dùng cho |
|---|---|
| `lp-spec-qltk/profiles/` | quy định theo dự án: tên lớp, mã thiết bị, khung tên, cỡ ống |
| `lp-spec-baogia/du_an/<mã>.py` | diện tích, đơn giá, phạm vi của một báo giá |
| `--allow-write` | cho phép client Nhóm 2 gọi thao tác ghi; mặc định chỉ đọc |

**Bảo mật.** Với Nhóm 1, bản vẽ không gửi đi đâu. Client Nhóm 2 chỉ nghe trên `127.0.0.1`. Đừng đưa đơn giá hay hồ sơ thật vào nhánh công khai khi góp mã.

---

<a id="huong-dan"></a>
## 🚀 7. Hướng Dẫn

### 7.1 Cài đặt

Cần Windows 10 hoặc 11, Python 3.11, 3.12 hoặc 3.13 bản 64-bit, và Git.

```powershell
git clone https://github.com/Long0308/lp-spec-skills.git
cd lp-spec-skills\lp-spec-qltk
.\CAI-DAT.cmd
```

`CAI-DAT.cmd` tạo môi trường Python riêng, tải thư viện đã ghim phiên bản từ PyPI, rồi tải các công cụ đối chứng từ GitHub (danh sách ở [NOTICE.md](NOTICE.md)). Dòng cuối phải là `KẾT QUẢ: chạy được`. Dòng `[THIẾU]` nào hiện ra thì có ghi phần việc bị ảnh hưởng.

`lp-spec-baogia` chỉ cần Python 3.13 với `openpyxl` và `PyMuPDF`:

```powershell
py -3.13 -m pip install openpyxl PyMuPDF
```

Bước "Excel tính lại" của nó cần Microsoft Excel trên máy. Tệp DWG và in thử bản shop của `lp-spec-qltk` cần AutoCAD; không có thì vẫn ra DXF.

### 7.2 Gắn vào ứng dụng AI

| Việc | Lệnh |
|---|---|
| Gắn `lp-spec-qltk` thành skill cho Claude Code, Codex, Cursor | `lp-spec-qltk\GAN-SKILL.cmd` |
| Đăng ký máy chủ MCP (công cụ `qltk_…`) cho Claude Desktop và các chương trình khác | `lp-spec-qltk\GAN-MCP.cmd`, gỡ bằng `GAN-MCP.cmd -Go` |
| Gắn `lp-spec-baogia` và `pdf-drawing-extract` thành skill | chép hai thư mục đó vào `%USERPROFILE%\.claude\skills\` |

Gắn xong thì thoát hẳn ứng dụng rồi mở lại. Chi tiết từng bước: [lp-spec-qltk/HUONG-DAN-CAI-DAT.md](lp-spec-qltk/HUONG-DAN-CAI-DAT.md).

### 7.3 So sánh hai bộ bản vẽ

| Cách | Làm gì |
|---|---|
| Bấm tệp | `SO-SANH.cmd`, chọn thư mục bộ cũ rồi thư mục bộ mới. Xong thì báo cáo tự mở |
| Dòng lệnh | `python -m lpspec chay --old <thư mục cũ> --new <thư mục mới>` |
| Trang web trên máy | `MO-TRANG-WEB.cmd`, kèm REST `/v1` |
| Trong Claude, Codex, Cursor | gõ `/lp-spec-qltk` rồi đưa hai đường dẫn thư mục |

Kết quả của bộ hồ sơ mẫu, mở xem ngay trên trình duyệt: [báo cáo so sánh](https://long0308.github.io/lp-spec-skills/vi-du/bao-cao.html), [thẻ từng điểm](https://long0308.github.io/lp-spec-skills/vi-du/so-sanh-tung-diem.html), [so sánh CAD](https://long0308.github.io/lp-spec-skills/vi-du/so-sanh-cad.html), [khối lượng](https://long0308.github.io/lp-spec-skills/vi-du/khoi-luong.html), [bốc điện và bản shop](https://long0308.github.io/lp-spec-skills/vi-du/dien/index.html).

Thử ngay với bộ hồ sơ mẫu có sẵn: `lp-spec-qltk\ho-so-mau\Cu` và `lp-spec-qltk\ho-so-mau\Moi`.

Kết quả gồm báo cáo HTML, PDF hai bên cũ và mới có đám mây đánh dấu, thẻ từng điểm thay đổi, bảng Excel, khối lượng theo tuyến, và bản shop điện DXF, DWG.

![Trang bốc điện: thiết bị, mạch và tuyến thi công](lp-spec-qltk/huong-dan/dien-to.png)

![Một tờ bản shop điện dựng tự động](lp-spec-qltk/huong-dan/shop-cad.png)

### 7.4 Lập báo giá BIM

```powershell
cd lp-spec-baogia
py -3.13 scripts/quet_ho_so.py "<gói hồ sơ>" --ra "<thư mục ra>"
py -3.13 scripts/lap_bao_gia.py --du-an mau --ra "<bao-gia.xlsx>"
powershell -NoProfile -File scripts/tinh_lai.ps1 -Path "<bao-gia.xlsx>" -Luu
py -3.13 scripts/kiem_bao_gia.py "<bao-gia.xlsx>"
```

Dự án mới: chép `du_an/mau.py` thành `du_an/<mã>.py` rồi sửa diện tích, đơn giá và phạm vi. Bảng lệnh đủ các bước ở [lp-spec-baogia/README.md](lp-spec-baogia/README.md).

### 7.5 Tài liệu in

Hướng dẫn có hình để in: [docs/HUONG-DAN.pdf](docs/HUONG-DAN.pdf). Câu lệnh mẫu cho Claude: [docs/HUONG-DAN-PROMPT.pdf](docs/HUONG-DAN-PROMPT.pdf).

### 7.6 Kiểm thử và góp ý

```powershell
cd lp-spec-qltk
python tests/test_core.py
```

Báo lỗi hoặc đề xuất ở mục Issues của kho. Kèm lệnh đã chạy và phần kết quả lỗi, bỏ tên dự án và số liệu thật trước khi gửi.

---

<a id="page"></a>
## 🌐 8. Trang Giới Thiệu (Page)

<https://long0308.github.io/lp-spec-skills/>, dựng từ bộ hồ sơ mẫu tự tạo.

| Trang | Nội dung |
|---|---|
| [Báo cáo so sánh](https://long0308.github.io/lp-spec-skills/vi-du/bao-cao.html) | tổng hợp thay đổi giữa hai bộ |
| [Thẻ từng điểm](https://long0308.github.io/lp-spec-skills/vi-du/so-sanh-tung-diem.html) | từng chỗ đổi, cũ và mới cạnh nhau |
| [So sánh CAD](https://long0308.github.io/lp-spec-skills/vi-du/so-sanh-cad.html) | đổi theo thực thể DWG, DXF |
| [Khối lượng](https://long0308.github.io/lp-spec-skills/vi-du/khoi-luong.html) | mét tuyến, số thiết bị |
| [Bốc điện và bản shop](https://long0308.github.io/lp-spec-skills/vi-du/dien/index.html) | thiết bị, mạch, tuyến, bản shop |

---

<a id="lo-trinh"></a>
## 🧭 9. Lộ Trình

| Pha | Việc | Trạng thái |
|---|---|---|
| 1 | Module 01 và 06 của Nhóm 2 gọi được bằng lệnh | đã có trong kho; phần ghi của 06 chưa chạy thật |
| 2 | Lõi lệnh cho 02 điều hòa, 03 thoát nước, 04 chữa cháy | đã viết, kiểm ngoài Revit; đang chờ chạy thật trong Revit |
| 3 | Module 10 đọc CAD, 11 khoảng cách | đã viết, kiểm ngoài Revit |
| 4 | Dựng trọn một căn hộ từ bản vẽ CAD bằng lệnh | chưa xong: còn thiếu lệnh cho phễu, thiết bị vệ sinh, trục đứng |

---

<a id="giay-phep"></a>
## 📄 10. Giấy Phép Và Nguồn

Mã của hai skill dùng giấy phép MIT, xem [LICENSE](LICENSE). Thư viện và công cụ ngoài có giấy phép riêng, trong đó PyMuPDF, OpenTakeoff và maiyulao-cad dùng AGPL-3.0: xem [NOTICE.md](NOTICE.md) trước khi phân phối lại.
