# Công thức chuyển một tool LPOpenBIM thành module của /lp-revit-combine-cad

Rút từ việc làm module 01.Selection ngày 28/12/2026 (lõi 1.0.0 → 1.9.x) và module 06.Spec-template. Dùng khi đưa một tool WPF khác (AutoIsolateView, BOQ, SheetManager, AutoTagSmart…) vào bộ: gọi được bằng lệnh, không qua cửa sổ, cho agent / computer use / Jev.

Trạng thái từng việc và số đo mới nhất nằm ở sổ việc nội bộ (không kèm kho này). Các bẫy Revit đã đo nằm ở mục "Bẫy đã đo" của `SKILL.md`. Tệp này chỉ giữ cách làm.

## Thế nào là xong

Một module chỉ được ghi `in_review` khi có đủ sáu thứ, mỗi thứ có bằng chứng chạy thật:

| # | Thứ phải có | Bằng chứng |
|---|---|---|
| 1 | Lõi không cửa sổ: `Catalog()`, `IsWrite(op)`, `Invoke(UIApplication, op, argsJson)` | `call catalog` trả đủ thao tác, mỗi thao tác có ID `MM.NN` |
| 2 | Một lệnh gốc `lp_<module>` nhận `{op, args, allow_write}` | đăng ký được vào phiên Revit đang mở, thao tác ghi chạy được |
| 3 | Cửa REST, MCP, CLI dùng chung lõi đó | `GET /v1/ops`, `POST /v1/<module>/<op>`, tool `<module>_<op>` |
| 4 | Script UAT chạy trên model thật, tự trả nguyên trạng | mã thoát 0, báo cáo JSON, so từng id trước và sau |
| 5 | Duyệt độc lập trên đúng bản mã cuối | phán quyết chấp thuận, hoặc danh sách điều kiện đã làm |
| 6 | Build sạch cho mọi năm Revit | `/t:CoreBuild` 2022–2026, 0 lỗi 0 cảnh báo |

Build xanh, tự kiểm offline xanh và "đã đo qua send_code" không tính cho mục 4 và 5.

## Bảy bước

### 1. Đọc tool trước khi viết gì

- Gọi skill của tool và đọc mục "đọc trước". Đọc trọn handler `ExternalEvent` của tool: mỗi giá trị của enum `Request` là một ứng viên thao tác.
- Lập bảng: Request → việc nó làm → đọc hay ghi → có pick chuột, hộp thoại, hay phụ thuộc cửa sổ không.
- Tìm cổng license của tool (hàm kiểm quyền dùng tool của add-in) và giữ nguyên nó trong lõi.

### 2. Viết lõi lái handler có sẵn, không viết lại thuật toán

- Lõi đặt tham số lên handler, gán `Request`, gọi `Execute`, bắt câu trạng thái qua `StatusCallback`. Thuật toán của tool giữ nguyên; chỉ thêm hàm chuyển tiếp `Api*` ở cuối handler khi cần.
- Nhánh nào phải pick chuột thì lõi không có: thiếu `element_ids` trả lỗi, không treo Revit.
- Mỗi lượt gọi đặt lại tham số mặc định của handler. Tham số số có khoảng chặn.
- `ok` không tin vào việc "không ném lỗi": suy từ câu trạng thái, từ kết quả `Commit`, và từ số đếm đọc lại.
- Mọi thao tác nhận `expect_document` và `expect_view_id`. Lệch thì từ chối trước khi làm gì.
- Việc nhiều bước nằm trong một `TransactionGroup`; hỏng giữa chừng thì lùi hết.
- Ghi rõ trong mô tả từng thao tác: nó tính trên view hay trên cả tài liệu, có đổi vùng chọn không, có để lại gì sau khi chạy không.

### 3. Một lệnh gốc, nạp nóng vào Revit đang mở

- Command set chỉ có một lệnh cho mỗi module. REST, MCP, CLI đều gọi lệnh đó.
- Build lõi bằng `/t:CoreBuild` để không chép DLL vào bản cài khi Revit đang mở.
- Nạp nóng: chép shim và `core-<bản>` sang một thư mục MỚI, rồi `Assembly.LoadFile` và `RegisterCommand` qua `send_code_to_revit`. Mỗi bản lõi một thư mục; đoạn mã nạp kiểm tên tài liệu ở dòng đầu.
- Đo đường gọi: lệnh gốc khoảng 12 ms mỗi lượt, `send_code` khoảng 650 ms và che mất lỗi thiếu Transaction.

### 4. UAT trên model thật

Luật của script, lấy `uat/uat_selection.py` làm mẫu:

- Ghim tài liệu và view ở mọi lệnh. Mọi mã C# gửi vào Revit có đoạn chặn ở đầu.
- Từ chối chạy khi view có sẵn thứ mà bước trả nguyên trạng sẽ làm mất (vật ẩn, cô lập tạm, Section Box, filter, vùng chọn).
- Phép chấm đọc lại bằng đường độc lập với thứ đang thử: mã C# riêng, đếm theo tham số hoặc connector của từng phần tử. Không dùng chính API đang thử để tự chấm.
- Mỗi lỗi đã biết có một ca đặt đúng chỗ bản sai và bản đúng cho kết quả khác nhau.
- Ca không kiểm được trên model ghi "không kiểm được", không tính đạt.
- Cuối lượt trả nguyên trạng rồi so từng id. View lệch thì không khôi phục gì và in lệnh dọn tay.
- Cổng phải đỏ thật ít nhất một lần trước khi tin lúc nó xanh.

Khi một ca đỏ, đo trực tiếp trong Revit trước khi sửa: lỗi của lõi, hành vi của Revit, hay script đếm sai. Ở 01.Selection có sáu lần script đếm sai (đo lúc còn Section Box, đếm cả vật đã ẩn, đếm phụ kiện con lồng trong family…).

### 5. Vòng duyệt độc lập

- Người viết không tự chấm. Giao một agent review độc lập với context sạch, chỉ đọc.
- Đưa cho reviewer bản mã trước đó để nó `git diff --no-index`, và các số đo UAT thật.
- Sửa xong thì chạy UAT, rồi duyệt lại trên đúng bản đã sửa. Lặp tới khi reviewer chấp thuận.
- Hai cổng bắt hai loại lỗi khác nhau, nên cần cả hai:

| Cổng | Bắt được ở 01.Selection |
|---|---|
| Reviewer đọc mã | đường mã UAT không đi qua (thao tác thứ hai cùng tên, view nhân bản), thiết kế sai (thiết bị nối nhiều hệ), trả `ok` khi hỏng, ca UAT luôn xanh |
| UAT trên model | hành vi Revit mà reviewer chỉ đoán được: đường tâm là phần tử riêng, hệ lô-gic rời khỏi view, phụ kiện lồng ẩn theo family mẹ, collector theo view trả chậm |

Diễn biến thật của 01.Selection: bốn lượt duyệt (1.1.0 bác, 1.7.0 bác, 1.8.3 bác, 1.9.1 chấp thuận có điều kiện); UAT đi từ 10/19 lên 139/139 qua hơn mười bản lõi; bản 1.9.3 chưa được duyệt lại.

### 6. Build cho mọi năm

```powershell
# net481: 2022, 2023, 2024
MSBuild.exe <Tool>.csproj /t:CoreBuild /p:Configuration=Debug<năm>
# net8: 2025, 2026
dotnet msbuild <Tool>.net8.csproj -restore -t:CoreBuild -p:Configuration=Debug<năm>
```

- Với project WPF, `-t:Compile` bỏ qua bước dựng XAML và báo lỗi giả; dùng `-t:CoreBuild`.
- Trên máy build đã cài Revit 2025.5, Debug2025 cần thêm `-p:RevitApiDir=<thư mục chứa RevitAPI.dll của bản 2025 gốc>`.
- Sau mỗi lần build, kiểm DLL mang đúng chuỗi phiên bản rồi mới nạp.

### 7. Ghi lại

- `SKILL.md` của bộ: thêm dòng vào "Sổ module", bảng thao tác kèm ID, bảng "Câu nói → thao tác", bẫy mới đo, nhật ký.
- sổ việc nội bộ (không kèm kho này): mỗi task có chủ, người duyệt, phạm vi tệp, nghiệm thu, lệnh kiểm, bằng chứng.
- `catalog.json`: xuất từ lõi đang chạy bằng `call catalog`.
- Bộ nhớ dự án: mẹo và bẫy dùng lại được.
- Kho công khai: chỉ đẩy khi chủ dự án yêu cầu, sau khi quét và có người soát đọc trọn.

## Chia việc

| Vai | Làm gì | Không làm gì |
|---|---|---|
| Root | đọc tool, chia phạm vi tệp, tự chạy lại mọi cổng, nạp vào Revit, chạy UAT, ghi sổ | không tin `PASS` do worker khai |
| Một worker | viết lõi, lệnh gốc, script UAT, tự kiểm offline có lượt phá thử | không nối cổng Revit, không build tool khác, không commit |
| Reviewer độc lập | đọc trọn, nêu `file:dòng` và kịch bản, phán quyết | không sửa tệp, không chạy gì |

Hai worker không sửa chung một tệp. Khi root đang build hay UAT một tool, worker không chạy `build.ps1` thiếu `-SkipCore`.

## Mẫu giao việc

Cho worker (sáu phần, phần nào cũng phải có):

```text
① ĐỌC TRƯỚC: skill của tool · handler · lõi mẫu `SelectionApi` (trong add-in, không kèm kho này) · uat_selection.py · tệp này
② VIỆC: lõi Catalog/IsWrite/Invoke cho <tool>, lệnh gốc lp_<module>, thêm module vào main.rs,
   script UAT, tự kiểm offline có ít nhất một lượt phá thử cho mỗi luật
③ RÀNG BUỘC CỨNG: không đổi hành vi module đã có · Transaction + kiểm Commit · ExternalEvent ·
   thao tác ghi chỉ chạy khi allow_write · nhánh #if REVIT2024_OR_GREATER cho ElementId
④ CỬA NGHIỆM THU: output chạy thật của build, cargo, tự kiểm, py_compile, bảng thao tác in từ mã
⑤ PHẠM VI TỆP: liệt kê tệp được sửa và tệp cấm đụng
⑥ Báo cáo phải có mục "CHỖ NÀO TÔI ĐOÁN"
```

Cho reviewer:

```text
① ĐỌC: bản mới · bản trước (đường dẫn tệp sao lưu) để diff · handler · script UAT
② BỐI CẢNH: số đo UAT thật, những hành vi Revit đã đo
③ VIỆC: từng mục cũ đã đóng chưa (đọc mã, đừng tin lời tác giả) · lỗi mới do bản sửa gây ra ·
   ca UAT nào vẫn xanh khi lỗi nó mang tên còn sống
④ CỬA: mỗi phát hiện có file:dòng, đoạn mã, kịch bản · tối đa 10–14 · phán quyết và điều kiện
⑤ PHẠM VI: đúng các tệp đã nêu
⑥ Mục cuối "CHỖ NÀO TÔI ĐOÁN"
```

## Thứ tự gợi ý cho module kế tiếp

1. Đọc tool, lập bảng Request → thao tác.
2. Lõi chỉ gồm thao tác đọc; nạp nóng; `call catalog`, `call status`.
3. Duyệt độc lập lần một.
4. Thêm thao tác ghi; script UAT; chạy trên view sạch của model thật.
5. Sửa theo UAT tới khi xanh; duyệt lần hai trên bản đó.
6. Build năm năm; ghi skill, sổ việc, catalog, bộ nhớ.
