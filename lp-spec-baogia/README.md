# lp-spec-baogia — lập, kiểm và theo dõi thanh toán báo giá công tác BIM

Từ một gói hồ sơ bản vẽ (PDF, DWG, RVT) ra một file Excel báo giá BIM mà **mọi con số là công thức sống**: đổi đơn giá, phương án, kỳ thanh toán, % thực hiện thì toàn bộ file tự tính lại và các ô Kiểm tố cáo khi lệch. Có kèm web tương tác dùng cùng lõi số.

Tài liệu nghiệp vụ (nguyên tắc, cách đọc bảng thanh toán, bản đồ công thức): `references/GUIDELINE.md`. Căn cứ sổ tay BIM: `references/can-cu-so-tay.md`. Hướng dẫn gọi skill cho agent: `SKILL.md`.

## 1. Cấu trúc thư mục

```
lp-spec-baogia/
  SKILL.md                      hướng dẫn gọi skill (agent đọc trước)
  README.md                     tệp này
  assets/logo-ngang.png         logo in ở góc trái các sheet Option (đổi bằng biến môi trường LP_LOGO)
  core/lp_baogia/               CORE (Python 3.13, chỉ openpyxl + PyMuPDF)
    project.py                  dataclass mô tả dữ liệu một dự án + load_project(code)
    context.py                  BuildContext: trạng thái dùng chung giữa các bước dựng sheet
    builder.py                  build_workbook(project, out, logo): gọi các build(ctx) đúng thứ tự
    styles.py · names.py        màu, định dạng, hàm ghi ô · tên cố định của sheet, `sheet_order(...)` (thứ tự theo số phương án của dự án), nhóm sheet dữ liệu
    shape.py                    hình dạng file (số phương án, tên sheet báo giá và diễn giải, mã hệ cơ điện): `shape_of_project(project)` lúc dựng, `shape_of_workbook(wb)` lúc kiểm (đọc ngược từ vị trí sheet và sổ O_NHAP); hai cách phải cho cùng một kết quả
    input_kinds.py              các loại ô nhập khai ở sổ O_NHAP (tách riêng để shape.py và context.py không nhập vòng)
    sheets/                     mỗi nhóm sheet một module, mỗi module có build(ctx)
      unit_price (DON_GIA) · area (DIEN_TICH) · breakdown (DIEN_GIAI_OP<k>, mỗi phương án một sheet) · summary (TONG_HOP)
      annexes (CAU_HOI, QUY_TRINH, KIEM_KTKC, HO_SO_BAN_VE, DIEU_KIEN, THAM_CHIEU_GIA)
      area_detail (CHI_TIET_KHU_VUC) · quote_form (mỗi phương án một sheet báo giá: Option 01, 02… hoặc tên dự án đặt) · payment (THANH_TOAN, THONG_BAO_TT)
      scope (PHAM_VI) · roadmap (LO_TRINH) · guide (HUONG_DAN) · finalize (kiểm tra nhập, tên vùng, thứ tự, khổ in)
    gate.py                     cổng G1–G6 → check_workbook(path) trả GateReport
    payment_logic.py            logic thanh toán theo kỳ dạng hàm thuần (trùng Excel và lõi JS)
    staffing_excel.py           đọc bảng NHÂN LỰC và các ô nhập của LO_TRINH (theo sổ O_NHAP + nhãn) ra bộ số nhân lực cho scripts/xep_lich.py --tu-excel
    drawings.py                 quét gói hồ sơ bản vẽ → sổ đăng ký
    totals_check.py             đối chiếu tổng file nội bộ, bản gửi, web; báo khi web/data đã cũ
    delivery.py                 giao file: kế hoạch, cất bản cũ, chép và so mã băm, không ghi đè
    web_export.py               xuất Project → khuôn web/data/<mã>.js
  du_an/da1.py                  TOÀN BỘ số liệu, câu chữ của dự án DA1 (biến PROJECT)
  du_an/mau.py                  dự án MẪU nhỏ (4.000 m², 3 phương án, 4 hệ P M F E, số tính tay được) để chép khi lập dự án mới; mau_kich_ban.json là kịch bản nghiệm thu của nó
  du_an/mau2.py                 dự án MẪU 2 (1.600 m², HAI phương án, NĂM hệ CT TG CC DI DN, tên sheet báo giá tự đặt, một tháp, năm mục A–E, ba đợt thanh toán): bằng chứng thường trực lõi không gắn cứng hình dạng DA1; mau2_kich_ban.json (21 kịch bản) và tests/test_mau2.py
  scripts/                      CLI mỏng
    lap_bao_gia.py · kiem_bao_gia.py · quet_ho_so.py · xuat_web.py
    trich_excel.py · kiem_trich.py · sinh_du_an.py   trích Excel nguồn, đối chiếu, sinh nháp số liệu dự án
    so_sanh_xlsx.py             cổng so hai file Excel từng ô (không thuộc core)
    tinh_lai.ps1                mở Excel tính lại, đặt/đọc ô thử, lưu
    can_cu_so_tay.py            trích căn cứ từ sổ tay (người khác bảo trì)
  tests/                        pytest; tests/moc/dau_van_da1.txt là dấu vân từng sheet của bản mốc
  web/                          lõi JS + giao diện (xem web/README.md); web/data/da1.js là dữ liệu web
  references/                   GUIDELINE.md · can-cu-so-tay.md · dieu-khoan-va-don-gia.md · KIEN-TRUC.md + kien-truc.html (kiến trúc, pipeline, dataflow sinh từ mã)
```

Ba tầng: **dữ liệu dự án** (`du_an/<mã>.py`) → **core** (`core/lp_baogia`) → **CLI** (`scripts/`). Core không chứa số liệu hay tên dự án.

## 2. Lệnh từng bước (chạy trong thư mục skill, `py -3.13`, đặt `PYTHONIOENCODING=utf-8`)

| Bước | Lệnh | Kết quả phải thấy |
|---|---|---|
| 1. Quét gói hồ sơ | `py -3.13 scripts/quet_ho_so.py "<gói hồ sơ>" --ra "<thư mục ra>" [--truoc <so_dang_ky.json cũ>]` | `so_dang_ky.md/.json`: số PDF, trang, DWG, mã tờ thiếu DWG, thay đổi so với lần trước |
| 2. Lập số liệu | chép `du_an/mau.py` thành `du_an/<mã>.py` rồi sửa; có Excel nguồn thì `trich_excel.py --du-an <mã> --ra <thư mục>` + `sinh_du_an.py --du-an <mã> --trich <thư mục> --ra <nháp.py>` (thêm `--doi-chieu` để so với số đang gõ) | nạp được `PROJECT`; đối chiếu in `KHÔNG LỆCH SỐ LIỆU BẮT BUỘC`, mã thoát 0 (1 = có chỗ lệch bắt buộc, in tầng và ô nguồn) |
| 3. Dựng file | `py -3.13 scripts/lap_bao_gia.py --du-an <mã> --ra "<xlsx>"` | `da ghi … \| sheet: [21 sheet]` |
| 4. Excel tính lại | `powershell -NoProfile -File scripts/tinh_lai.ps1 -Path "<xlsx>" -Luu` | `SO_O_LOI=0`, `DA_LUU` |
| 5. Cổng | `py -3.13 scripts/kiem_bao_gia.py "<xlsx>"` | `XANH G1…G6`, `KẾT QUẢ: ĐẠT` |
| 6. Thử kịch bản | `tinh_lai.ps1 -Path "<xlsx>" -Dat "THANH_TOAN!P2=2;THANH_TOAN!P3=2" -Doc "THANH_TOAN!N<dòng 10>"` (không `-Luu`) | số đọc được khớp số tính tay / `payment_logic.py` |
| 7. Xuất dữ liệu web | `py -3.13 scripts/xuat_web.py --du-an <mã> --ra "<tệp .js>"` | tệp JS khuôn `LP_DU_AN[<mã>]`; bỏ `--ra` thì ghi thẳng `web/data/<mã>.js` (dùng khi đổi giá, mục 2a), có `--ra` thì ghi chỗ khác để xem trước |
| Cân giá theo tổng mục tiêu | `py -3.13 scripts/can_chinh_gia.py --du-an <mã> --excel --ra "<thư mục>"` | MILP chọn đơn giá trong biên ở `du_an/<mã>_can_chinh.json`; ghi báo cáo và `<mã>_de_xuat.xlsx` (công thức còn sống, dòng đổi ghi "Chờ chốt"), so tổng Excel với MILP, lệch thì mã 1. Đơn giá riêng của tầng hầm đi theo giá chung khi hai giá đang bằng nhau. Thêm `--thu` để xem cơ chế bằng số thử. |
| 8. Xếp lịch từ nhân lực nhập trong Excel | `py -3.13 scripts/xep_lich.py --du-an <mã> --phuong-an <1..số phương án của dự án> --tu-excel "<xlsx đã tính lại>" --ra "<thư mục mới>"` | đọc năng suất, số người từng bộ môn, ngày bắt đầu, ngày nghỉ lễ, hệ số lặp, ngày công trục đứng từ bảng NHÂN LỰC và ô nhập của LO_TRINH (thay cho `du_an/<mã>_nhan_luc.json`); thiếu hay sai trường nào thì thoát mã 2, liệt kê đủ kèm địa chỉ ô, không tạo thư mục; đủ thì ra `lich.json`, `lich.md` |
| 9. Trang web một tệp | `py -3.13 scripts/dong_goi_web.py --du-an <mã> --ra "<tệp .html>" [--du-lieu <tệp .js>] [--ghi-de]` | một tệp HTML mở bằng `file://` trên máy khác, không tải gì từ mạng; chứa đơn giá của bản nội bộ |
| 10. Tài liệu kiến trúc | `py -3.13 scripts/ve_kien_truc.py` (sinh lại) · `--kiem` (chỉ kiểm) | `references/KIEN-TRUC.md` và `references/kien-truc.html` khớp mã; `--kiem` thoát 1 khi lệch |
| 11. Đối chiếu tổng | `py -3.13 scripts/doi_chieu_tong.py --du-an <mã> --noi-bo <xlsx> --ban-gui <xlsx> --du-lieu-web <js> [--trang-web <html>]` | ba nơi cùng tổng, `web/data` không cũ, `KẾT QUẢ: ĐẠT` |
| 12. Giao file | `py -3.13 scripts/giao_file.py --du-an <mã> --tu "<thư mục làm việc>" [--ngay YYYYMMDD] [--lam]` | không `--lam` thì chỉ in kế hoạch; từ chối khi còn bước chưa xanh, đã cũ, hoặc tệp cũ đang mở; xong in `ĐÃ GIAO` |
| 11. Tiến độ căn hộ và trục riser | `py -3.13 scripts/tien_do_can_ho.py --so-lieu <json> --ra "<xlsx>"` · `tinh_lai.ps1 -Luu` · `--kiem "<xlsx>"` | `KẾT QUẢ: ĐẠT`; cách làm: `references/tien-do-can-ho-truc.md` |

Địa chỉ ô (dòng 10, Kiểm, bảng tỷ lệ…) đọc ở sheet `HUONG_DAN` của chính file.

### 2a. Khi chủ dự án đổi đơn giá hoặc phạm vi

Thử nhanh con số thì đổi ngay ở `DON_GIA` của file nội bộ. Muốn ra bộ file mới thì:

1. `du_an/<mã>.py`: sửa `UNIT_PRICE` (giá, nguồn, trạng thái), cả số chốt `MEP_CHOT`; sửa mọi câu chữ nhắc số cũ (ghi chú form, `PHAM_VI`, `DIEU_KIEN`, `CAU_HOI`, `TONG_HOP`). Tìm lại số cũ bằng `grep` tới khi hết.
2. `du_an/<mã>_nguon.json`: giá chốt khác giá trong Excel nguồn thì khai `"gia_chot": {"gia_tri": …, "ly_do": …}` ở mục đó. Bước `kiem_trich` vẫn so, nhưng so với giá chốt.
3. `du_an/<mã>_kich_ban.json`: TÍNH TAY lại số mong đợi; không chép số từ file vừa dựng. Ba tổng của DA1 chỉ ghi ở kịch bản đầu tiên của tệp này, các test Python, web, lab đều đọc từ đó.
4. **Một lệnh:** `scripts/cap_nhat.py --du-an <mã> --ra "<thư mục làm việc>" [--ho-so "<gói hồ sơ>"]`: xuất web, so mốc dấu vân, dựng lại trang lab và tài liệu kiến trúc, chạy chuỗi và mọi test song song, xuất chữ hai file Excel ra `<ra>/chu/`, ghi các ô khác bản đang giao vào `<ra>/khac_ban_dang_giao.txt`. Dấu vân khác mốc thì dừng (mã 2) và in sheet nào đổi; đổi có chủ đích thì thêm `--cap-moc`.
5. Giám khảo độc lập đọc `<ra>/chu/` và file ô khác; sửa thì quay lại bước 4.
6. `scripts/giao_file.py …`, xem kế hoạch, thêm `--lam`.

## 3. Bảng cổng

| Cổng | Lệnh | Đo gì | Đỏ khi |
|---|---|---|---|
| G1 | `kiem_bao_gia.py` | ô mang giá trị lỗi `#REF!`, `#DIV/0!`… | ≥ 1 ô |
| G2 | `kiem_bao_gia.py` | mọi dòng có nhãn “phải = 0” / “0 = khớp”: các số bên phải nhãn | ô ≠ 0 (sai số 0,5) hoặc không có dòng kiểm nào |
| G3 | `kiem_bao_gia.py` | ô báo “LỆCH…” (Kiểm 6, Kiểm thuế suất, Kiểm đơn giá của DON_GIA, PHAM_VI), “CHƯA ĐỦ 100 %” hoặc “ĐÃ THANH TOÁN VƯỢT” (Kiểm 5) | ≥ 1 ô |
| G4 | `kiem_bao_gia.py` | file đã được Excel tính lại (ô công thức có giá trị lưu) | > 50 % ô công thức chưa có giá trị |
| G5 | `kiem_bao_gia.py` | sheet tính toán: số gõ sẵn ngoài cột A không có nền ô nhập `DCEBFF` | ≥ 1 ô (in tối đa 20 địa chỉ) |
| so từng ô | `py -3.13 scripts/so_sanh_xlsx.py "<mốc>" "<mới>"` · `--dau-van <xlsx>` | giá trị/công thức, định dạng, ô gộp, dòng ẩn, kiểm tra nhập, vùng in, ảnh, tên vùng | sheet nào khác mốc |
| G6 | `kiem_bao_gia.py` | ô nền ô nhập chưa khai loại trong sheet ẩn `O_NHAP` | ≥ 1 ô |
| Thử sai | `kiem_nhap_sai.py "<xlsx>"` | giá trị sai đặt vào từng ô nhập số mà không ô Kiểm nào báo (cần Excel, pywin32) | ≥ 1 phép thử im lặng |
| Kịch bản | `kiem_kich_ban.py --du-an <mã> "<xlsx>"` | số đo trên Excel thật khác số tính tay trong `du_an/<mã>_kich_ban.json` (ô đặt theo tên, không theo địa chỉ) | ≥ 1 kịch bản lệch |
| Tên phải giấu | `dong_goi_web.py`, `xuat_ban_gui.py` | trang web một tệp và bản gửi không nhắc tên nào ở `Project.confidential_names`; câu cần giữ ý thì viết lại ở `Project.client_rewrites` | còn một tên |
| Đối chiếu | `doi_chieu_tong.py` | tổng chưa VAT, VAT, gồm VAT của từng phương án ở file nội bộ, bản gửi, web; bản xuất và `web/data/<mã>.js` so với `du_an/<mã>.py`; trang một tệp nhúng đúng bản xuất | lệch quá 0,5 đ hoặc dữ liệu web cũ |
| Thử web | `node web/tests-trinh-duyet/chay.js` | lõi JS lệch `payment_logic.py`, thao tác trên Edge không đầu ra số khác lõi | ≥ 1 bộ đỏ |
| pytest | `py -3.13 -m pytest tests -q` | đọc mã tờ DWG, cổng G1–G6, dựng DA1 so dấu vân mốc, 3 sheet dữ liệu bất biến, logic thanh toán, xuất web | ca đỏ |
| Tài liệu | `py -3.13 scripts/ve_kien_truc.py --kiem` | bảng module, lệnh, pipeline, dataflow, sheet trong `references/KIEN-TRUC.md` và trang hình so với mã hiện tại | ≥ 1 khối lệch |
| web | `node --test web/core/` | lõi JS: mốc số đo từ Excel, kho trạng thái, UMD | ca đỏ |

Sheet nhóm dữ liệu (G5 bỏ qua): DON_GIA, DIEN_TICH, HO_SO_BAN_VE, THAM_CHIEU_GIA, CAU_HOI, QUY_TRINH, KIEM_KTKC, DIEU_KIEN, PHAM_VI, HUONG_DAN.

## 4. Thêm dự án mới

1. Chép `du_an/mau.py` (mẫu nhỏ; bản đầy đủ là `du_an/da1.py`) thành `du_an/<mã>.py`; sửa `CODE`, `NAME`, `ADDRESS`, `AREA_SOURCE`. Bảng tầng, số căn từng tháp và các dòng đơn giá có trong Excel nguồn thì lấy từ bản nháp của `sinh_du_an.py` (mỗi dòng kèm ô nguồn; chỗ nguồn không có ghi `CHƯA CÓ NGUỒN`); nhóm mặt bằng trong nháp theo cột kiến trúc, phải soát lại theo bản vẽ cơ điện. Câu chữ, điều khoản, phạm vi vẫn tự viết.
   Khai thêm: `AreaSpec.podium_block` (tên khối đế, dùng cho giảm trừ và cân chỉnh giá) và `Project.client_rewrites` (các câu riêng của dự án cần viết lại ở bản gửi chủ đầu tư, ví dụ câu trỏ số điều thanh toán).
2. Sửa từng khối theo thứ tự sheet: `UNIT_PRICE` (giữ các mã lõi `KT KC XD CB TD SL_TD PKT VAT VAT_MAX`; `MEP MEP_CHOT SO_LAN_SUA DT_CHOT` và các mã giảm trừ `LOAI_CAN GIA_CAN COPY_CAN SL_COPY K_THUE` là của dự án, chỉ cần khi mẫu công thức dùng tới; mã TỪNG HỆ CƠ ĐIỆN tự đặt (`P M F E` ở DA1, `CT TG CC DI DN` ở mẫu 2) và khai đủ ở `MEP_SYSTEMS`, `QUOTE_FORM.systems`, `AREA_DETAIL.system_columns` — ba nơi phải cùng một bộ mã; `KT KC` và các hệ cơ điện phải nằm liền nhau vì Kiểm đơn giá quét một vùng; dòng `MEP` ghi thẳng địa chỉ ô nên phải sửa nếu thêm bớt dòng phía trên; dòng Kiểm là mẫu `{DG[MEP]}-{DG[MEP_CHOT]}`; Kiểm thuế suất và Kiểm đơn giá do core tự thêm), `FLOORS`/`UNITS_BY_TOWER`/`AREA`, `CONSTRUCTION`/`MEP_SYSTEMS`/`BREAKDOWN`, `OPTIONS`, `SUMMARY`, phụ lục, `QUOTE_FORM`, `PAYMENT`, `SCOPE`, `ROADMAP` (muốn có bảng NHÂN LỰC và cột số ngày tính từ nhân lực: khai `RoadmapSpec.staffing` = các bộ môn có năng suất, số người, và `RoadmapRow.staffing_codes` + `workload` ("area" hoặc "package") của từng bước; không khai thì LO_TRINH giữ dạng cũ, số ngày chỉ nhập tay).
   **Số phương án** là số phần tử của `OPTIONS` (một `OptionSpec` mỗi phương án: `has_services` = xung đột + bản vẽ combine, `has_riser` = combine trục đứng (bỏ trống thì theo `has_services`), `deductions`, `block_scope`) và của `QUOTE_FORM.options` (một `QuoteOption` mỗi phương án; `sheet_name` trống thì sheet tên "Option 01", "Option 02"…); `SUMMARY.scope_rows` có `số phương án + 2` ô mỗi dòng, `SCOPE.texts_by_kind` và `SCOPE.riser_row` có đúng một mô tả cho mỗi phương án; `PAYMENT.default_option`, `QUOTE_FORM.ratio_option` (0 = không có), `Project.reference_option` (phương án gốc tính chênh; bỏ trống = phương án cuối) nằm trong 1..số phương án. Mọi chỗ lệch này bị `Project.__post_init__` chặn từ lúc nạp dự án, thông báo nêu đúng nguyên nhân (ví dụ "OPTIONS có 1 phương án nhưng QUOTE_FORM.options có 2", "SUMMARY.rows không cộng các dòng diễn giải ['B6']").
   **Đơn giá riêng theo khối** (ví dụ tầng hầm dày thiết bị hơn tháp): thêm dòng `P_HAM M_HAM F_HAM E_HAM` (đúng dạng `<mã hệ>_<hậu tố>`), dòng cộng `MEP_HAM` và số chốt `MEP_HAM_CHOT` ở `UNIT_PRICE.rows`, rồi khai `block_prices=(BlockPrice("Tầng hầm", "HAM", "MEP_HAM"),)` và một `extra_checks`. Khối đang có công thức giảm trừ thì chưa nhận giá riêng (bị chặn lúc nạp). **Phòng kỹ thuật tính theo tỷ lệ**: `FormBlock.room_rate_code="K_PKT_B1"` cộng thêm K × tổng các dòng cơ điện của chính tầng đó. Không khai thì file giữ như cũ.
   **Chi phí theo gói** (số lượng × giá gói, không theo m², ví dụ phần cứng và phần mềm cho nhân sự BIM): thêm hai dòng ở `UNIT_PRICE.rows` (DA1: `PCPM` giá một người, `SL_PCPM` số người), `BREAKDOWN.package_items` với khối lượng `={DG[SL_PCPM]}` và đơn giá `={DG[PCPM]}`, một mục form có `FormBlock(..., "goi")`, một dòng `SUMMARY` nhắc STT đó và gắn mã mục vào một bước của `ROADMAP`. Thiếu nơi nào thì dừng lúc nạp hoặc cổng G2, G3 đỏ. Dự án không khai thì file giữ như cũ.
   **Ranh giới công việc và câu hỏi**: `SCOPE.boundaries` (bảng 3 của PHAM_VI), `QUOTE_FORM.common_notes` (ghi chú in dưới mỗi form báo giá), `QuestionRow.group` (nhóm câu hỏi). Nội dung tối thiểu ở `references/dieu-khoan-va-don-gia.md` mục 1a, 1b.
   **Tệp khai báo nguồn** `du_an/<mã>_nguon.json` là bắt buộc để chạy cả chuỗi `chay_workflow.py`: thiếu nó thì bước `trich` báo đỏ, chuỗi dừng (cố ý, không tự bỏ qua bước kiểm nguồn). Hai dự án mẫu không có Excel nguồn nên chạy từng lệnh ở mục 2. `du_an/<mã>_giao.json` khai nơi giao file cho `giao_file.py`; chưa khai thì lệnh giao từ chối, các bước khác không ảnh hưởng.
3. Mẫu công thức trong dữ liệu: `{DT_TONG}`, `{DG[mã]}`, `{DT_KHOI[khối]}`, `{DT_KHOI_E[khối]}` (cột E của bảng theo khối), `{LICH_K[n]}` (ô % GTHĐ đợt n).
4. Dựng, tính lại, chạy cổng (mục 2). Lấy dấu vân mốc riêng cho dự án nếu muốn giữ hồi quy.

Logic thanh toán (quyết định 22/12/2026, đúng form Bill từ T25): lịch đợt, tạm ứng và Kiểm 4 áp trên **giá trị hợp đồng gốc gồm VAT** (phần báo giá); điều kiện mốc dùng **% thực hiện phần báo giá**; phần phát sinh (VO) và **mục E** (6 dòng khấu trừ VT, BHLĐ, thưởng, phạt, hỗ trợ, phí quản lý trong thân bảng — nhập số dương chưa VAT, dấu theo loại) thanh toán theo giá trị của chính nó và cộng vào dòng (3); **(7)** là một ô nhập ≥ 0 "Khấu trừ khác (tiền phạt, tiện ích, …)"; (9) = cột Đã thanh toán thực tế + ô đã thanh toán phần phát sinh và mục E; **Kiểm 5** báo khi (9) vượt (8); **Kiểm 6** báo % ngoài 0–100 % hoặc số âm ở VO, mục E. Hàm thuần: `payment_logic.PaymentInputs(base_value, schedule, period, progress, vo_value, vo_executed, vo_paid_before, retention_rate, advance_repayment, other_deductions, section_e=SectionE(materials_deduction, ppe_deduction, bonus, penalty, support, management_fee), vat_rate, paid_override)` — ba tên cũ `penalties/bonuses/supports` vẫn nhận và đổ vào mục E. Chi tiết: `references/GUIDELINE.md` mục 5 và sheet `HUONG_DAN`.

## 5. Chỗ còn giả định hình dạng DA1

**Đã gỡ ở T37 (23/12)** — đo bằng dự án mẫu 2 (`du_an/mau2.py`: HAI phương án, NĂM hệ mã `CT TG CC DI DN`, tên sheet báo giá "Phuong an 1/2", một tháp, năm mục A–E, ba đợt) và năm biến thể dựng bằng `dataclasses.replace` từ dự án mẫu (2 phương án; 4 phương án; thêm hệ thứ 5; bỏ một hệ còn 3; đổi mã hệ khác hẳn). Mỗi cái qua dựng, Excel tính lại `SO_O_LOI=0`, G1–G6, `kiem_nhap_sai.py` (0 phép im lặng), `kiem_luat.py` và ba tổng trùng phép tính tay viết riêng; riêng mẫu 2 còn qua 21 kịch bản trên Excel thật và bản gửi.

- **Số phương án** (trước: đúng 3): `Project.options` / `QuoteFormSpec.options` quyết định số cột TONG_HOP, số sheet báo giá (`QuoteOption.sheet_name`), số sheet diễn giải, các lựa chọn của ô `P2` ở THANH_TOAN và `CHOOSE`, số cột phạm vi ở PHAM_VI, kiểm ở bản gửi, `TONG1…TONGn` của kịch bản, mô hình cân chỉnh. Lõi đọc hình dạng qua `lp_baogia/shape.py`; luật và cổng đọc ngược từ vị trí sheet của chính file nên chạy được trên file do bản mã khác dựng.
- **Hệ cơ điện** (trước: đúng 4 mã `P M F E` ở luật S4, S10, S21, `calibration.py`, `xep_lich.py`, `can_chinh_gia.py`): mã và số hệ lấy từ `MEP_SYSTEMS` / `QUOTE_FORM.systems`; luật đọc các đơn giá bắt buộc từ sổ ô nhập `O_NHAP` (loại `bat_buoc_duong`). Luật không có đối tượng thì trả KHÔNG ĐO kèm lý do (S10 khi file không có hệ cơ điện; S4, S21 khi không đọc được sổ `O_NHAP`), không xanh giả, không đỏ giả.
- **Mục trên form** (trước: S1 chỉ đếm mục A–F): mục là chữ cái in hoa ở cột A; dự án khai bao nhiêu mục cũng được.
- **Phương án gốc tính chênh** (trước: luôn Option 3): `Project.reference_option`, bỏ trống thì phương án cuối; dòng "Chênh so với Option n" ở TONG_HOP và dòng Kiểm của CHI_TIET_KHU_VUC theo phương án này.
- **Một tháp** (hở từ T29, lộ ở T37): tổng số căn của CHI_TIET_KHU_VUC là `=G5` nên gõ chữ vào ô số căn không ra lỗi và `kiem_nhap_sai.py` báo IM LẶNG; một tháp thì công thức là `=G5+0`. Bản hai tháp trở lên giữ nguyên công thức cũ (DA1, mẫu: file giống hệt trước khi sửa).
- **Lệnh có `--phuong-an`** (`xep_lich.py`, `chay_workflow.py`): nhận 1..số phương án của dự án; dự án 2 phương án thì 3 bị từ chối kèm số phương án thật (mã thoát 2 ở `xep_lich.py`, 64 ở `chay_workflow.py`, không tạo thư mục).
- **Bản gửi** (`xuat_ban_gui.py`): các sheet giữ lại và danh sách tên sheet nội bộ cấm lộ (kể cả sheet diễn giải) theo dự án; theo mã cũ (đọc, chưa chạy) hằng ba sheet Option làm phương án thứ tư bị xoá im lặng khỏi bản gửi.
- **Dữ liệu dự án tự mâu thuẫn bị chặn từ đầu**: số phương án lệch nhau giữa các khối dữ liệu, `default_option` ngoài dải, mã hệ không khớp giữa ba nơi khai, dòng TONG_HOP không cộng một dòng diễn giải (đo trên bản cũ đã bỏ riêng ba chỗ ném lỗi đầu tiên: bốn phương án dựng ra file mà cột phương án thứ tư của TONG_HOP bị cột Ghi chú đè, G1–G6 vẫn XANH).

**Còn gắn cứng (nói rõ để không tin quá):**

- **Web** (`web/**`, `core/lp_baogia/web_export.py`, lõi JS `bao-gia-core.js`): từ 23/12/2026 đọc số phương án, mã hệ, khối, tháp, đơn giá riêng theo khối và tỷ lệ phòng kỹ thuật từ dữ liệu dự án (mẫu 2: 2 phương án, 5 hệ mở được). Còn thiếu so với Excel: cột khối lượng thực tế từng dòng và Kiểm 7 (web chỉ có một ô % thực hiện chung). Vai hầm, mái vẫn suy từ thứ tự khối. `can_chinh_gia.py` và `xep_lich.py` khi không nạp được `du_an/<mã>.py` rơi về dữ liệu web nên dùng lại hằng 3 phương án và `P M F E` (`FALLBACK_*`, có chú thích tại chỗ); đường chính (nạp được dự án) đã đọc từ `Project`.
- **Số thử có nhãn** `TRIAL_STAFFING` (`xep_lich.py`) vẫn ghi mã `P M F E` làm số thử cho DA1; mã khác lấy `TRIAL_DEFAULT_*`. `can_chinh_gia.py --thu` thì suy bộ thử từ giá hiện tại của mọi dự án (±25 %), vẫn mang nhãn SỐ THỬ.
- **Quy ước form** (không phải hình dạng dự án, giữ có chủ ý): mã đơn giá lõi `KT KC XD CB TD SL_TD PKT VAT VAT_MAX`; hai dòng xây dựng KT, KC; mục "E" của Bill ở THANH_TOAN; 3 dòng phát sinh VO, 6 dòng mục E, 10 dòng thanh toán, 6 ô Kiểm; THONG_BAO_TT dùng vị trí dòng cố định 9–23; ba cột diện tích thành phần của DIEN_TICH (`FloorRow.sub_areas`, cột đầu là diện tích thương mại cho giảm trừ).
- **Bộ môn của bảng NHÂN LỰC** là dữ liệu dự án (`RoadmapSpec.staffing`) nhưng `xep_lich.py` chỉ xếp lịch các bộ môn của `Project.construction` và `Project.mep_systems` (+ XD): bộ môn khai thêm ở bảng NHÂN LỰC mà không có trong hai danh sách đó thì bị bỏ qua. Số ngày trên LO_TRINH là ước lượng thô theo bước (khối lượng ÷ (năng suất × số người)), chưa giảm theo hệ số lặp.
- **Tên khối đế, khối tháp, nhóm mặt bằng**: `AreaSpec.podium_block` và `tower_block` là một khối mỗi loại; dự án có hai khối đế khác nhau chưa mô tả được. Tên sheet báo giá tuỳ ý nhưng phải duy nhất, 1–31 ký tự, không chứa `[]:*?/\` và không trùng sheet cố định của lõi (`Project.__post_init__` chặn).
- Bảng tỷ lệ % diện tích của sheet Option: một dòng cho mỗi khối của DIEN_TICH + ba dòng cố định (xây dựng, dịch vụ phối hợp, phòng kỹ thuật), thêm dòng chi phí theo gói khi dự án khai gói; công thức giảm trừ chỉ gắn cho phương án `ratio_option`.
- Mã tầng trên form sinh từ nhóm mặt bằng bằng cách bỏ tiền tố “Tầng ” (`quote_form.FLOOR_LABEL_PREFIX`).
- DON_GIA dòng `MEP` và dòng Kiểm là công thức ghi địa chỉ trong dữ liệu dự án (thêm bớt dòng đơn giá phía trên thì sửa địa chỉ).
- Chưa có dự án THẬT thứ hai chạy trọn chuỗi `chay_workflow.py` (mẫu và mẫu 2 không có Excel nguồn); hình dạng khác DA1 mới được chứng minh trên số minh hoạ.
