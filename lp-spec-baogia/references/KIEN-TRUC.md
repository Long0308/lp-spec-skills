# Kiến trúc skill lp-spec-baogia

Tài liệu này trả lời: mã nằm ở đâu, lệnh nào gọi cái gì, dữ liệu đi từ đâu tới đâu, và chỗ nào một logic bị viết nhiều lần.
Các bảng nằm giữa hai dòng đánh dấu `tu-dong:<tên>` là **sinh từ mã** bằng `scripts/ve_kien_truc.py`; đừng sửa tay, sửa mã rồi chạy lại.
Kiểm tài liệu còn khớp mã: `py -3.13 scripts/ve_kien_truc.py --kiem` (mã thoát 1 = lệch). Hình: mở `references/kien-truc.html`.

## 1. Ba tầng

| Tầng | Ở đâu | Chứa gì | Quy tắc |
|---|---|---|---|
| Số liệu dự án | `du_an/<mã>.py` và các tệp `du_an/<mã>_*.json` | Mọi con số, tên, câu chữ, điều khoản của MỘT dự án (biến `PROJECT`) | Mỗi số có nguồn và trạng thái (đã nêu, GIẢ ĐỊNH, chờ chốt). Dự án mới chép từ `du_an/mau.py` (3 phương án, 4 hệ) hoặc `du_an/mau2.py` (2 phương án, 5 hệ, 1 tháp). Dữ liệu tự mâu thuẫn bị chặn ngay lúc nạp. |
| Lõi | `core/lp_baogia/` | Hàm dựng Excel, cổng kiểm, thanh toán, xếp lịch, trích nguồn, bản gửi, web | Không chứa tên hay số liệu dự án (luật S7). Hàm không quá 80 dòng. Nhận `Project`, trả kết quả. |
| Lệnh | `scripts/` | CLI mỏng: đọc tham số, gọi lõi, in kết quả, trả mã thoát | Mã thoát có nghĩa: 0 đạt, 1 có chỗ đỏ, 2 thiếu đầu vào hoặc bị chặn. Không tự điền số. |

Ngoài ba tầng: `web/` (trang tương tác, lõi JavaScript chạy cùng logic với Python), `lab/` (lab 3D, lõi viewer và dữ liệu mô hình ở lại máy), `tests/` (pytest), `references/` (tài liệu nghiệp vụ), `assets/` (logo đi theo skill).

## 2. Module lõi

<!-- tu-dong:module -->
| Tệp | Dòng | Làm gì | Hàm, lớp công khai |
|---|---:|---|---|
| `core/lp_baogia/__init__.py` | 33 | lp_baogia — core lập, kiểm và kê khai hồ sơ cho báo giá công tác BIM | — |
| `core/lp_baogia/arch_doc.py` | 166 | Sinh tài liệu kiến trúc của skill TỪ CHÍNH MÃ: bảng module lõi, bảng lệnh, pipeline, dataflow giữa các bước và sheet nào đọc sheet nào trong file Excel | `ModuleInfo`, `StepInfo`, `collect_modules`, `collect_steps`, `sheet_links`, `render_modules` … (+5) |
| `core/lp_baogia/arch_figure.py` | 154 | Trang hình kiến trúc của skill (HTML nền trắng, SVG nội tuyến) vẽ từ số liệu thật do arch_doc thu được: sơ đồ các tầng, sơ đồ pipeline theo quan hệ "chạy sau bước" và bảng sheet nào đọc sheet nào | `pipeline_svg`, `layers_svg`, `render_page`, `default_columns` |
| `core/lp_baogia/bad_input.py` | 147 | Cổng thử sai mọi ô nhập (phần không cần Excel): đọc sổ O_NHAP của file đã dựng, lập danh sách phép thử và các công thức cờ | `Probe`, `ProbePlan`, `build_change_plan`, `progress_value_cell`, `summary_cells`, `build_plan` |
| `core/lp_baogia/builder.py` | 87 | Dựng file báo giá: gọi các `build(ctx)` đúng thứ tự rồi lưu | `default_logo_path`, `resolve_logo_path`, `require_logo`, `build_context`, `check_formula_lengths`, `build_workbook` |
| `core/lp_baogia/calibration.py` | 427 | Cân chỉnh đơn giá: chọn đơn giá theo bộ môn (tuỳ chọn theo khối) sao cho tổng một phương án đạt TỔNG MỤC TIÊU ± dung sai, mỗi đơn giá nằm trong biên [thấp, cao], là bội số của bước làm tròn, và lệch ít nhất so với đơn giá hiện tại (tối thiểu tổng lệch tuyệt đối có trọng số) | `OptionRule`, `BlockArea`, `RoomRate`, `QuoteData`, `LinearTotal`, `own_price_fields` … (+15) |
| `core/lp_baogia/client_edition.py` | 177 | Bản gửi Chủ đầu tư, tách từ file báo giá nội bộ đã được Excel tính lại | `client_sheets`, `hidden_sheet_names`, `quote_sheets_of_client`, `confidential_hits`, `rewrite_text`, `quote_totals` … (+2) |
| `core/lp_baogia/context.py` | 256 | Trạng thái dùng chung giữa các bước dựng sheet | `OptionResult`, `SummaryResult`, `LayoutRow`, `QuoteFormResult`, `PaymentResult`, `InputCell` … (+2) |
| `core/lp_baogia/delivery.py` | 121 | Giao file: chép bản đã qua cổng từ thư mục làm việc ra thư mục giao, cất bản cũ sang thư mục lưu, không bao giờ ghi đè hay xoá | `DeliveryError`, `DeliveryItem`, `sha256_of`, `is_open_elsewhere`, `plan_delivery`, `open_files` … (+1) |
| `core/lp_baogia/drawings.py` | 175 | Quét một gói hồ sơ bản vẽ thành sổ đăng ký (dict → JSON + Markdown) | `sheet_codes_from_name`, `read_pdf`, `scan_discipline`, `scan_package`, `compare_registers`, `build_register` … (+2) |
| `core/lp_baogia/extract_excel.py` | 767 | extract_excel — trích số liệu từ các file Excel nguồn, mỗi giá trị kèm nguồn gốc từng ô | `ExtractError`, `CellSource`, `Sourced`, `TableResult`, `HeaderRow`, `SheetView` … (+21) |
| `core/lp_baogia/gate.py` | 195 | Cổng kiểm file báo giá SAU KHI Excel đã tính lại | `has_input_fill`, `is_plain_number`, `GateItem`, `GateReport`, `registered_input_ranges`, `scan_workbook` … (+2) |
| `core/lp_baogia/input_kinds.py` | 14 | Các loại ô nhập khai trong sổ O_NHAP (cổng G6 và máy thử sai đọc) | — |
| `core/lp_baogia/names.py` | 57 | Tên sheet và thứ tự sheet của file báo giá | `default_quote_sheet_name`, `sheet_order`, `main_sheets` |
| `core/lp_baogia/payment_logic.py` | 171 | Logic thanh toán theo kỳ dưới dạng hàm thuần, cùng công thức với sheet THANH_TOAN | `round_vnd`, `Installment`, `SectionE`, `PaymentInputs`, `PaymentResultValues`, `installment_value` … (+3) |
| `core/lp_baogia/price_proposal.py` | 64 | Áp bộ đơn giá đề xuất (lời giải MILP của calibration) vào một bản sao của Project để dựng Excel xem trước; không sửa du_an/<mã>.py | `price_changes`, `apply_prices` |
| `core/lp_baogia/project.py` | 840 | Mô tả dữ liệu một dự án báo giá BIM và hàm nạp `du_an/<mã>.py` | `SheetText`, `UnitPriceRow`, `UnitPriceCheck`, `BlockPrice`, `UnitPriceSpec`, `FloorRow` … (+47) |
| `core/lp_baogia/project_draft.py` | 819 | project_draft — sinh NHÁP phần số liệu của `du_an/<mã>.py` từ bản trích Excel (`trich.json`) | `DraftError`, `CellRef`, `SourceFile`, `DraftFloor`, `DraftTowerUnits`, `DraftBlock` … (+12) |
| `core/lp_baogia/roadmap_logic.py` | 516 | Lõi tính lộ trình dạng hàm thuần: từ ngày bắt đầu, ngày nghỉ, khối lượng, năng suất và số người ra số ngày, ngày bắt đầu/kết thúc từng bước và ngày hoàn thành cả lộ trình | `Labor`, `RoadmapStep`, `RoadmapInput`, `RoadmapError`, `StepSchedule`, `RoadmapResult` … (+11) |
| `core/lp_baogia/rules.py` | 956 | Luật rút từ các lần chủ dự án sửa tay kết quả của AI (22/12/2026), mỗi luật có tham số và một hàm kiểm thuần đo được trên file Excel đã dựng hoặc trên cây mã skill | `RuleResult`, `CheckContext`, `Rule`, `check_form_the_one`, `check_logo`, `check_live_numbers` … (+25) |
| `core/lp_baogia/scheduling.py` | 1162 | Xếp lịch gói việc dựng mô hình BIM: tìm kiếm BRKGA cho bài lớn, MILP rời rạc theo ngày (scipy HiGHS) cho bài vừa và nhỏ | `SolveStatus`, `Task`, `Problem`, `LowerBound`, `BoundBreakdown`, `Schedule` … (+23) |
| `core/lp_baogia/shape.py` | 127 | Hình dạng của một file báo giá: có bao nhiêu phương án, sheet báo giá và sheet diễn giải tên gì, có những hệ cơ điện nào | `ProjectShape`, `number_word`, `list_words`, `quote_sheet_names`, `shape_of_project`, `shape_of_workbook` … (+2) |
| `core/lp_baogia/sheets/__init__.py` | 2 | Mỗi module trong gói này dựng một nhóm sheet qua hàm `build(ctx)` | — |
| `core/lp_baogia/sheets/annexes.py` | 243 | Các sheet phụ lục: CAU_HOI, QUY_TRINH, KIEM_KTKC, HO_SO_BAN_VE, DIEU_KIEN, THAM_CHIEU_GIA | `build`, `build_questions`, `build_process`, `build_check_ktkc`, `build_drawings`, `build_conditions` … (+1) |
| `core/lp_baogia/sheets/area.py` | 121 | Sheet DIEN_TICH: diện tích sàn theo tầng, bảng tổng hợp theo khối, ghi chú | `build`, `area_check_formula` |
| `core/lp_baogia/sheets/area_detail.py` | 182 | Sheet CHI_TIET_KHU_VUC: tiền dựng mô hình từng hệ theo tầng (phương án gốc: dựng toàn bộ), tổng hợp theo khối và theo nhóm mặt bằng khối tháp | `Columns`, `price_code_at`, `build` |
| `core/lp_baogia/sheets/breakdown.py` | 187 | Ba sheet DIEN_GIAI_OP1..3: bảng diễn giải từng phương án (hạng mục, khối lượng, đơn giá, thành tiền), cộng trước thuế, thuế, tổng, và phần chưa tính trong giá | `build`, `build_option` |
| `core/lp_baogia/sheets/comparison.py` | 195 | Sheet SO_SANH: giải trình chênh lệch giữa các phương án | `build` |
| `core/lp_baogia/sheets/coordination.py` | 205 | Sheet KE_HOACH_PHOI_HOP: kế hoạch phối hợp BIM theo Sổ tay BIM của đơn vị | `build` |
| `core/lp_baogia/sheets/finalize.py` | 86 | Bước cuối: kiểm tra nhập cho DON_GIA, tên vùng, thứ tự sheet, màu tab, khổ in | `build` |
| `core/lp_baogia/sheets/guide.py` | 302 | Sheet HUONG_DAN: ô nhập nằm ở đâu, bản đồ công thức từng sheet, trình tự dùng, nghĩa của từng ô Kiểm | `build` |
| `core/lp_baogia/sheets/payment.py` | 748 | Sheet THANH_TOAN (bảng khối lượng thanh toán theo form NTP, lấy dòng từ sheet báo giá của phương án đã chọn) và THONG_BAO_TT (thông báo thanh toán) | `build`, `build_payment`, `build_notice` |
| `core/lp_baogia/sheets/quote_form.py` | 571 | Các sheet báo giá theo form (mỗi phương án một sheet: Option 01, 02… theo dữ liệu dự án): cùng bố cục dòng, chỉ khác dòng ẩn và bảng tỷ lệ % diện tích ở khối kiểm soát (cột K–M, ngoài vùng in) | `option_input_check_key`, `FormRow`, `ratio_keys_of`, `build`, `build_form`, `Differences` … (+1) |
| `core/lp_baogia/sheets/roadmap.py` | 349 | Sheet LO_TRINH: các gói việc theo Sổ tay BIM, giá trị theo phương án đã chọn, ngày bắt đầu/kết thúc tính bằng WORKDAY từ ô nhập | `StaffingLayout`, `staffing_layout`, `build`, `computed_days_formula`, `staffing_check_formula` |
| `core/lp_baogia/sheets/scope.py` | 178 | Sheet PHAM_VI: bảng 1 phạm vi theo khu vực và phương án; bảng 2 đối tượng mô hình theo bộ môn; bảng 3 (nếu dự án khai) ranh giới công việc: đã gồm, không gồm | `option_cols`, `table1_headers`, `table2_headers`, `column_widths`, `build` |
| `core/lp_baogia/sheets/summary.py` | 300 | Sheet TONG_HOP: so các phương án (một cột mỗi phương án, từ cột C), phạm vi từng phương án, điểm phải chốt; phần đối chiếu với báo giá theo form được ghi thêm sau khi có các sheet Option | `tech_room_note`, `tech_room_texts`, `option_cols`, `note_col`, `column_widths`, `item_sum_formula` … (+5) |
| `core/lp_baogia/sheets/unit_price.py` | 193 | Sheet DON_GIA: bảng đơn giá và tham số đầu vào; mọi phương án tham chiếu về đây | `is_formula`, `is_ratio_code`, `rounded`, `number_format_for`, `missing_core_price_codes`, `required_price_codes` … (+6) |
| `core/lp_baogia/staffing_excel.py` | 167 | Đọc bảng NHÂN LỰC của sheet LO_TRINH trong file Excel báo giá, trả về bộ số đúng dạng tệp nhân lực JSON của scripts/xep_lich.py (du_an/<mã>_nhan_luc.json) | `productivity_label`, `people_label`, `ExcelStaffing`, `extract_staffing`, `read_staffing_excel` |
| `core/lp_baogia/styles.py` | 116 | Bảng màu, định dạng số và các hàm ghi ô dùng chung cho mọi sheet | `put`, `title`, `header`, `widths`, `fit_height`, `cols` |
| `core/lp_baogia/text_dump.py` | 37 | Xuất chữ và số của một file Excel ra văn bản (mỗi sheet một tệp) và so hai file theo từng ô, để người và giám khảo đọc hết mà không cần mở Excel | `read_cells`, `write_dump`, `diff_cells` |
| `core/lp_baogia/totals_check.py` | 92 | Đối chiếu tổng từng phương án giữa file nội bộ, bản gửi Chủ đầu tư và lõi web; báo cả khi dữ liệu web đang dùng đã cũ so với số liệu dự án | `CheckLine`, `excel_totals`, `web_totals`, `compare_totals`, `check_export_current`, `check_web_data_fresh` … (+1) |
| `core/lp_baogia/web_bundle.py` | 99 | Đóng trang báo giá web thành MỘT tệp HTML: mọi CSS, JavaScript, dữ liệu dự án và logo nằm trong tệp, mở bằng file:// trên máy khác không cần thư mục web/ và không tải gì từ mạng | `BundleError`, `Bundle`, `find_confidential`, `bundle_html` |
| `core/lp_baogia/web_export.py` | 448 | Xuất dữ liệu dự án (du_an/<mã>.py) sang khuôn JS của web (`web/data/<mã>.js`): `LP_DU_AN[<mã>]` + `module.exports` | `export_project`, `render_js`, `write_web_data` |
| `core/lp_baogia/workflow.py` | 692 | workflow — chạy cả chuỗi bước của skill bằng một lệnh, có dấu vân đầu vào để bỏ qua bước không đổi | `WorkflowError`, `StepDef`, `WorkflowContext`, `ExecResult`, `StepResult`, `WorkflowResult` … (+14) |
| **44 tệp** | **12944** |  |  |
<!-- /tu-dong:module -->

## 3. Lệnh

Thêm `scripts/tinh_lai.ps1` (PowerShell, không nằm trong bảng dưới): mở Excel thật để tính lại công thức, đặt và đọc ô thử, lưu; mã thoát 0 sạch, 1 có ô lỗi, 2 không mở hoặc không đặt được.

<!-- tu-dong:lenh -->
| Tệp | Dòng | Làm gì | Hàm, lớp công khai |
|---|---:|---|---|
| `scripts/can_chinh_gia.py` | 414 | Cân chỉnh đơn giá theo tổng mục tiêu bằng MILP (core/lp_baogia/calibration.py) | `CalibrationInput`, `read_web_data`, `option_rules_of`, `discipline_names`, `load_quote_data`, `calibration_codes` … (+10) |
| `scripts/can_cu_so_tay.py` | 104 | Sinh references/can-cu-so-tay.md TỪ DỮ LIỆU của gói Sổ tay BIM của đơn vị (không chép theo trí nhớ) | `doc_jsonl`, `phan_bang`, `phan_van_ban`, `main` |
| `scripts/cap_nhat.py` | 203 | Một lệnh sau khi đổi giá, phạm vi hay mã lõi: làm mới mọi thứ sinh ra, chạy chuỗi và test song song, xuất chữ để soát | `run`, `fingerprints`, `baseline_path`, `unexpected_blocks`, `check_baseline`, `refresh_lab` … (+6) |
| `scripts/chay_workflow.py` | 126 | Chạy cả chuỗi workflow của skill bằng một lệnh, bỏ qua bước có đầu vào không đổi | `load_workflow_module`, `UsageParser`, `build_parser`, `project_option_count`, `main` |
| `scripts/doi_chieu_tong.py` | 53 | Đối chiếu tổng từng phương án giữa file nội bộ, bản gửi Chủ đầu tư và web; kiểm luôn dữ liệu web đang dùng có cũ không | `main` |
| `scripts/dong_goi_web.py` | 55 | Đóng trang báo giá web thành MỘT tệp HTML mở được trên máy khác (không cần thư mục web/, không tải gì từ mạng) | `main` |
| `scripts/giao_file.py` | 64 | Giao file: chép ba bản (nội bộ, gửi Chủ đầu tư, web) từ thư mục làm việc của chuỗi ra thư mục giao, cất bản cũ vào thư mục lưu | `stale_steps`, `main` |
| `scripts/kiem_bao_gia.py` | 36 | Cổng kiểm file báo giá SAU KHI Excel đã tính lại (chạy tinh_lai.ps1 -Luu trước) | `main` |
| `scripts/kiem_kich_ban.py` | 176 | Nghiệm thu file báo giá bằng kịch bản trên Excel thật (một phiên COM, KHÔNG lưu) | `name_map`, `roadmap_names`, `matches`, `run`, `main` |
| `scripts/kiem_luat.py` | 44 | Chạy các luật rút từ lời sửa tay của chủ dự án (core/lp_baogia/rules.py) trên một file báo giá đã dựng và trên cây mã skill | `main` |
| `scripts/kiem_mail.py` | 160 | Kiểm mail báo giá trước khi gửi: mọi số tiền trong mail phải có trong file Excel đính kèm, hoặc tính ra được từ số trong file | `MailCheckError`, `visible_text`, `amounts`, `mail_amounts`, `count_blanks`, `workbook_amounts` … (+2) |
| `scripts/kiem_nhap_sai.py` | 214 | Cổng thử sai mọi ô nhập: đặt lần lượt giá trị sai vào TỪNG ô nhập của file báo giá (Excel thật, một phiên COM riêng, KHÔNG lưu) và đòi có ô Kiểm báo | `run`, `run_changes`, `main` |
| `scripts/kiem_trich.py` | 515 | Cổng kiểm kết quả trích Excel (trich.json) | `GateInputError`, `Check`, `table`, `val`, `where`, `same` … (+18) |
| `scripts/lap_bao_gia.py` | 38 | Lập file báo giá công tác BIM từ dữ liệu một dự án (du_an/<mã>.py) | `main` |
| `scripts/lap_bep.py` | 591 | Dựng KHUNG BEP của một dự án từ Sổ tay BIM của đơn vị và dữ liệu dự án (du_an/<mã>.py) | `Trich`, `Fill`, `DeMuc`, `nw`, `vn`, `sach` … (+35) |
| `scripts/quet_ho_so.py` | 39 | Quét một gói hồ sơ bản vẽ → sổ đăng ký (JSON + Markdown) | `main` |
| `scripts/quy_trinh_so_tay.py` | 316 | Sinh references/quy-trinh-trien-khai.md TỪ DỮ LIỆU của gói Sổ tay BIM của đơn vị | `SoTay`, `doc_jsonl`, `load_so_tay`, `tron_trang`, `buoc_theo_quan_he`, `kiem_thu_tu_buoc` … (+12) |
| `scripts/sinh_du_an.py` | 113 | Sinh NHÁP phần số liệu của du_an/<mã>.py từ bản trích Excel (trich.json); hoặc đối chiếu bản nháp với số liệu gõ tay | `InputError`, `load_json`, `resolve_output`, `write_draft`, `run`, `main` |
| `scripts/so_sanh_xlsx.py` | 96 | So hai file Excel từng ô: giá trị/công thức, định dạng, ô gộp, dòng ẩn, kiểm tra nhập, vùng in, ảnh, tên vùng | `mau`, `ke`, `ke_file`, `so_sanh`, `dau_van` |
| `scripts/tien_do_can_ho.py` | 313 | Tiến độ combine căn hộ theo cặp và trục riser: dựng bảng Excel có công thức sống, rồi đối chiếu với phép tính độc lập | `InputError`, `Task`, `load_spec`, `riser_names`, `schedule`, `write_settings` … (+5) |
| `scripts/trich_excel.py` | 67 | Trích số liệu dự án từ các file Excel nguồn, mỗi giá trị kèm tệp, sheet, ô (và công thức) | `parse_overrides`, `write_outputs`, `main` |
| `scripts/ve_kien_truc.py` | 76 | Sinh tài liệu kiến trúc của skill từ chính mã, hoặc kiểm tài liệu có còn khớp mã không | `generate`, `main` |
| `scripts/xep_lich.py` | 585 | Xếp lịch lộ trình dựng mô hình BIM bằng MILP (core/lp_baogia/scheduling.py) | `FloorRecord`, `Zone`, `Plan`, `Staffing`, `read_web_floors`, `load_plan` … (+13) |
| `scripts/xuat_ban_gui.py` | 52 | Tách bản gửi Chủ đầu tư từ file báo giá nội bộ | `main` |
| `scripts/xuat_web.py` | 37 | Xuất dữ liệu dự án từ du_an/<mã>.py sang khuôn JS của web (LP_DU_AN[<mã>] + module.exports) | `main` |
| **25 tệp** | **4487** |  |  |
<!-- /tu-dong:lenh -->

## 4. Pipeline: chuỗi một lệnh

`py -3.13 scripts/chay_workflow.py --du-an <mã> --ra "<thư mục làm việc>" [--ho-so "<gói hồ sơ>"]`

Mỗi bước có dấu vân sha256 của đầu vào (tệp nó đọc, lệnh, dấu vân của bước nó cần), lưu ở `workflow_state.json` trong thư mục làm việc. Lần sau dấu vân không đổi, lần trước xanh và đầu ra còn đủ thì bước được bỏ qua. Bước đỏ thì chuỗi dừng và in 20 dòng cuối của đầu ra. Đầu ra từng bước ở `logs/`.

<!-- tu-dong:pipeline -->
| # | Bước | Việc | Lệnh | Chạy sau bước | Đạt khi đầu ra có | Bị chặn (không đỏ) khi |
|---:|---|---|---|---|---|---|
| 1 | `quet` | Quét gói hồ sơ bản vẽ | `scripts/quet_ho_so.py` | — | mã thoát 0 | chưa khai gói hồ sơ |
| 2 | `trich` | Trích Excel nguồn | `scripts/trich_excel.py` | — | mã thoát 0 | — |
| 3 | `kiem_trich` | Kiểm bản trích | `scripts/kiem_trich.py` | `trich` | `KẾT QUẢ: ĐẠT` | — |
| 4 | `dung` | Dựng Excel báo giá | `scripts/lap_bao_gia.py` | `kiem_trich` | mã thoát 0 | — |
| 5 | `tinh_lai` | Excel tính lại và lưu | `scripts/tinh_lai.ps1` | `dung` | `SO_O_LOI=0\b`, `DA_LUU` | — |
| 6 | `cong` | Cổng G1–G6 | `scripts/kiem_bao_gia.py` | `tinh_lai` | `KẾT QUẢ: ĐẠT` | — |
| 7 | `luat` | Kiểm luật tự sửa tay | `scripts/kiem_luat.py` | `cong` | `KẾT QUẢ: ĐẠT` | — |
| 8 | `nhap_sai` | Thử sai mọi ô nhập (Excel thật, không lưu) | `scripts/kiem_nhap_sai.py` | `cong` | `KẾT QUẢ: ĐẠT` | — |
| 9 | `kich_ban` | Kịch bản nghiệm thu trên Excel (số tính tay) | `scripts/kiem_kich_ban.py` | `cong` | `KẾT QUẢ: ĐẠT` | — |
| 10 | `ban_gui` | Tách bản gửi Chủ đầu tư | `scripts/xuat_ban_gui.py` | `luat`, `nhap_sai`, `kich_ban` | `BẢN GỬI` | — |
| 11 | `web` | Xuất dữ liệu web | `scripts/xuat_web.py` | `kiem_trich` | mã thoát 0 | — |
| 12 | `web_thu` | Thử web: lõi JS, đối chiếu Python, trình duyệt không đầu *(tuỳ chọn: hỏng thì bỏ qua)* | `web/tests-trinh-duyet/chay.js` | `kiem_trich` | `KẾT QUẢ: ĐẠT` | — |
| 13 | `dong_goi` | Đóng trang web thành một tệp | `scripts/dong_goi_web.py` | `web` | `da ghi` | — |
| 14 | `doi_chieu` | Đối chiếu tổng: file nội bộ, bản gửi, web | `scripts/doi_chieu_tong.py` | `ban_gui`, `dong_goi` | `KẾT QUẢ: ĐẠT` | — |
| 15 | `lich` | Xếp lịch lộ trình | `scripts/xep_lich.py` | `kiem_trich` | mã thoát 0 | thiếu dữ liệu nhân lực |
<!-- /tu-dong:pipeline -->

## 5. Dataflow giữa các bước

<!-- tu-dong:dataflow -->
| Bước | Đọc (ngoài mã lõi và script của chính nó) | Ghi vào thư mục làm việc |
|---|---|---|
| `quet` | gói hồ sơ bản vẽ (`--ho-so`) | `quet/so_dang_ky.json`; `quet/so_dang_ky.md` |
| `trich` | các tệp Excel nguồn khai trong `du_an/<mã>_nguon.json`; `du_an/<mã>_nguon.json` | `trich/trich.json`; `trich/trich.md` |
| `kiem_trich` | đầu ra của bước `trich`; `du_an/<mã>_nguon.json`; `web/data/<mã>.js`; `references/dieu-khoan-va-don-gia.md` | `logs/kiem_trich.log` |
| `dung` | `du_an/<mã>.py`; `assets/*`; logo khác nếu đặt biến môi trường | `<mã>_bao_gia.xlsx` |
| `tinh_lai` | — | `<mã>_bao_gia.xlsx` |
| `cong` | đầu ra của bước `tinh_lai` | `logs/cong.log` |
| `luat` | đầu ra của bước `tinh_lai`; `du_an/*.py`; `README.md`; `references/GUIDELINE.md`; `SKILL.md` | `logs/luat.log` |
| `nhap_sai` | đầu ra của bước `tinh_lai` | `logs/nhap_sai.log` |
| `kich_ban` | đầu ra của bước `tinh_lai`; `du_an/<mã>_kich_ban.json` | `logs/kich_ban.log` |
| `ban_gui` | đầu ra của bước `tinh_lai`; `du_an/<mã>.py` | `ban_gui/<mã>_gui_cdt.xlsx` |
| `web` | `du_an/<mã>.py` | `web/<mã>.js` |
| `web_thu` | `web/core/*.js`; `web/app/*`; `web/data/*.js`; `web/index.html`; `web/tests-trinh-duyet/*` | `logs/web_thu.log` |
| `dong_goi` | đầu ra của bước `web`; `web/core/*.js`; `web/app/*`; `web/index.html`; `web/vendor/*` | `web/<mã>_bao_gia.html` |
| `doi_chieu` | đầu ra của bước `tinh_lai`; đầu ra của bước `ban_gui`; đầu ra của bước `web`; đầu ra của bước `dong_goi`; `web/data/<mã>.js` | `logs/doi_chieu.log` |
| `lich` | `du_an/<mã>.py`; `du_an/<mã>_nhan_luc.json`; `web/data/<mã>.js` | `lich/lich.json`; `lich/lich.md` |
<!-- /tu-dong:dataflow -->

Ngoài chuỗi một lệnh còn các nhánh chạy rời: `xep_lich.py --tu-excel <xlsx đã tính lại>` (đọc năng suất, số người, ngày bắt đầu, ngày nghỉ từ chính các ô nhập của `LO_TRINH`; bước `lich` trong chuỗi vẫn đọc tệp JSON nhân lực), `sinh_du_an.py` (bản trích → nháp số liệu dự án, có `--doi-chieu`), `can_chinh_gia.py` (đề xuất đơn giá đạt tổng mục tiêu, chỉ đề xuất), `lap_bep.py` (khung BEP trích nguyên văn sổ tay), `giao_file.py` (ba file đã qua cổng → thư mục giao), `ve_kien_truc.py` (tài liệu này).

## 6. Dataflow trong file Excel

Một con số đi theo một chiều: **ô nhập → công thức → tổng → thanh toán → tờ thông báo**. Không có số thành tiền nào gõ tay (cổng G5 đếm).

<!-- tu-dong:sheet -->
| Sheet | Công thức của nó đọc các sheet | Được các sheet đọc |
|---|---|---|
| `TONG_HOP` | `Option 01`, `Option 02`, `Option 03`, `SO_SANH`, `THANH_TOAN`, `THONG_BAO_TT`, `LO_TRINH`, `DON_GIA`, `DIEN_TICH`, `CHI_TIET_KHU_VUC`, `DIEN_GIAI_OP1`, `DIEN_GIAI_OP2`, `DIEN_GIAI_OP3`, `KE_HOACH_PHOI_HOP` | — |
| `HUONG_DAN` | `DON_GIA` | — |
| `Option 01` | `DON_GIA`, `DIEN_TICH`, `DIEN_GIAI_OP1` | `TONG_HOP`, `SO_SANH`, `THANH_TOAN`, `THONG_BAO_TT`, `LO_TRINH` |
| `Option 02` | `DON_GIA`, `DIEN_TICH`, `DIEN_GIAI_OP2` | `TONG_HOP`, `SO_SANH`, `THANH_TOAN`, `THONG_BAO_TT`, `LO_TRINH` |
| `Option 03` | `DON_GIA`, `DIEN_TICH`, `DIEN_GIAI_OP3` | `TONG_HOP`, `SO_SANH`, `THANH_TOAN`, `THONG_BAO_TT`, `LO_TRINH` |
| `PHAM_VI` | `DON_GIA`, `DIEN_TICH` | — |
| `SO_SANH` | `Option 01`, `Option 02`, `Option 03`, `DON_GIA` | `TONG_HOP` |
| `THANH_TOAN` | `Option 01`, `Option 02`, `Option 03`, `DON_GIA` | `TONG_HOP`, `THONG_BAO_TT`, `LO_TRINH`, `DIEU_KIEN` |
| `THONG_BAO_TT` | `Option 01`, `Option 02`, `Option 03`, `THANH_TOAN`, `DON_GIA`, `DIEN_TICH` | `TONG_HOP` |
| `LO_TRINH` | `Option 01`, `Option 02`, `Option 03`, `THANH_TOAN`, `DON_GIA`, `DIEN_TICH` | `TONG_HOP`, `KE_HOACH_PHOI_HOP` |
| `DON_GIA` | — (chỉ có ô nhập và chữ) | `TONG_HOP`, `HUONG_DAN`, `Option 01`, `Option 02`, `Option 03`, `PHAM_VI`, `SO_SANH`, `THANH_TOAN`, `THONG_BAO_TT`, `LO_TRINH`, `DIEN_TICH`, `CHI_TIET_KHU_VUC`, `DIEN_GIAI_OP1`, `DIEN_GIAI_OP2`, `DIEN_GIAI_OP3`, `DIEU_KIEN` |
| `DIEN_TICH` | `DON_GIA` | `TONG_HOP`, `Option 01`, `Option 02`, `Option 03`, `PHAM_VI`, `THONG_BAO_TT`, `LO_TRINH`, `CHI_TIET_KHU_VUC`, `DIEN_GIAI_OP1`, `DIEN_GIAI_OP2`, `DIEN_GIAI_OP3`, `DIEU_KIEN` |
| `CHI_TIET_KHU_VUC` | `DON_GIA`, `DIEN_TICH`, `DIEN_GIAI_OP3` | `TONG_HOP` |
| `DIEN_GIAI_OP1` | `DON_GIA`, `DIEN_TICH` | `TONG_HOP`, `Option 01` |
| `DIEN_GIAI_OP2` | `DON_GIA`, `DIEN_TICH` | `TONG_HOP`, `Option 02` |
| `DIEN_GIAI_OP3` | `DON_GIA`, `DIEN_TICH` | `TONG_HOP`, `Option 03`, `CHI_TIET_KHU_VUC` |
| `CAU_HOI` | — (chỉ có ô nhập và chữ) | — |
| `QUY_TRINH` | — (chỉ có ô nhập và chữ) | — |
| `KE_HOACH_PHOI_HOP` | `LO_TRINH` | `TONG_HOP` |
| `KIEM_KTKC` | — (chỉ có ô nhập và chữ) | — |
| `HO_SO_BAN_VE` | — (chỉ có ô nhập và chữ) | — |
| `DIEU_KIEN` | `THANH_TOAN`, `DON_GIA`, `DIEN_TICH` | — |
| `THAM_CHIEU_GIA` | — (chỉ có ô nhập và chữ) | — |
| `O_NHAP` | — (chỉ có ô nhập và chữ) | — |
<!-- /tu-dong:sheet -->

Ba thứ giữ cho dòng chảy này không lặng lẽ sai:

| Cơ chế | Ở đâu | Bắt cái gì |
|---|---|---|
| Sổ ô nhập | Sheet ẩn `O_NHAP`: mỗi ô nhập khai loại (bắt buộc dương, không âm, tỷ lệ, thuế, ngày, chọn, chữ) | Cổng G6: ô nền ô nhập mà chưa khai. Máy thử sai đọc sổ này để biết đặt giá trị sai kiểu gì vào ô nào. |
| Ô Kiểm | Từng sheet có ô Kiểm riêng, khai bằng `register_check`; `TONG_HOP` gom lại ở dòng KIỂM ĐẦU VÀO | Đầu vào sai (thuế ngoài khoảng, đơn giá 0, diện tích lệch số chốt, lịch đợt không đủ 100 %, thanh toán vượt). |
| Dòng ĐÃ ĐỔI | `TONG_HOP`: so tham số hiện tại với giá trị lúc lập file | Gõ nhầm một giá trị hợp lệ (ví dụ 25 thay cho 2.500) mà không ô Kiểm nào coi là sai. |

## 7. Một logic viết ở nhiều nơi

Đây là chỗ dễ lệch nhất, nên mỗi cặp có một cổng đối chiếu.

| Logic | Bản 1 | Bản 2 | Bản 3 | Cổng đối chiếu |
|---|---|---|---|---|
| Thanh toán theo kỳ (10 dòng, mục E, phát sinh) | Công thức Excel do `sheets/payment.py` sinh | Hàm thuần `payment_logic.py` | `web/core/bao-gia-core.js` | `kiem_kich_ban.py` (Excel thật ↔ số tính tay), `web/tests-trinh-duyet/chong_python.js` (JS ↔ Python, 600 kịch bản) |
| Tổng các phương án | Công thức Excel (`quote_form.py`, `summary.py`) | `calibration.py` (cân chỉnh giá) | Lõi JS của web | `test_calibration.py`, `test_xuat_web.py`, `chong_python_hinh_dang.js` (300 dự án sinh ngẫu nhiên, có đơn giá riêng theo khối và tỷ lệ phòng kỹ thuật), `chong_excel_tien.js` (web ↔ kịch bản tiền đã đo trên Excel) |
| Lộ trình: số ngày từ năng suất × số người, ngày làm việc trừ ngày nghỉ | Công thức Excel do `sheets/roadmap.py` sinh (WORKDAY, ROUNDUP) | Hàm thuần `roadmap_logic.py` | `computeRoadmap` trong `web/core/bao-gia-core.js` | `kiem_kich_ban.py` (15 kịch bản LO_TRINH mỗi dự án, Excel thật ↔ số tính tay), `chong_python_lo_trinh.js` (JS ↔ Python), `chong_excel_lo_trinh.js` (web ↔ số đã đo trên Excel) |
| Hình dạng dự án: số phương án, tên sheet báo giá, mã các hệ | `du_an/<mã>.py` | `shape.py` đọc ngược từ file đã dựng (vị trí sheet, sổ `O_NHAP`) | — | `test_mau2.py` (biến thể 2 và 4 phương án, 3 và 5 hệ, mã hệ khác) |
| Dữ liệu dự án cho web | `du_an/<mã>.py` | `web/data/<mã>.js` (xuất bằng `xuat_web.py`) | — | `test_xuat_web.py` so sâu hai bên |
| Số liệu gõ tay ↔ Excel nguồn | `du_an/<mã>.py` | Bản trích `trich.json` | — | `kiem_trich.py` (giá đã chốt khác nguồn khai ở `gia_chot`, vẫn được so), `sinh_du_an.py --doi-chieu` |
| Tổng trên ba file sẽ giao | File nội bộ | Bản gửi Chủ đầu tư | Trang web một tệp | `doi_chieu_tong.py` (bước `doi_chieu`) |

## 8. Bản làm việc và bản đi theo git

- Bản làm việc: `.claude/skills/lp-spec-baogia/` (kho chặn thư mục này bằng `.gitignore`).
- Bản đi theo git: `.agents/skills/lp-spec-baogia/` — bản chép của bản làm việc, bỏ `lab/viewer`, `lab/models`, `lab/dist`, `lab/data`. Sửa bản làm việc xong phải chép lại rồi mới commit.
- File báo giá thật, bản gửi và trang một tệp nằm ngoài skill, ở thư mục dự án của người dùng; skill không tự gửi cho ai.
- Giao file là bước riêng sau pipeline (`giao_file.py`, nơi giao khai ở `du_an/<mã>_giao.json`): chuỗi chỉ ghi trong thư mục làm việc, còn bước này ghi ra ngoài nên phải có `--lam`. Nó lập lại kế hoạch của chuỗi và từ chối nếu có bước chưa xanh hoặc đã cũ; chép và so mã băm trước, dời bản cũ vào thư mục lưu sau, không ghi đè và không xoá.

## 9. Giới hạn của kiến trúc hiện tại

- Phần Excel đã hết gắn cứng số phương án và mã hệ cơ điện (đo trên dự án mẫu 2 và năm biến thể). Phần WEB cũng vậy từ 23/12/2026: trang mở được cả hai dự án mẫu. Web còn thiếu so với Excel: cột khối lượng thực tế từng dòng và Kiểm 7; vai hầm, mái vẫn suy từ thứ tự khối.
- Còn là quy ước form, chưa tuỳ biến: các mã đơn giá lõi (`KT KC XD CB TD SL_TD PKT VAT VAT_MAX`), sáu dòng mục E và ba dòng phát sinh của bảng thanh toán, mười dòng thanh toán, ba cột diện tích thành phần.
- Số ngày trên `LO_TRINH` là ước lượng thô theo khối: không đổi theo phương án, không dùng hệ số lặp; lịch chi tiết theo khu vực là việc của `xep_lich.py`. Bước không có khối lượng phải nhập tay số ngày.
- Xếp lịch bài lớn mới chứng minh được tối ưu khi lịch chạm một cận dưới; khi chưa chạm thì chỉ biết khoảng cách tới cận.
- Cần Excel thật trên Windows (COM) cho bước tính lại, thử sai và kịch bản; openpyxl chỉ ghi công thức, không tính.
- Câu chữ, điều khoản, phạm vi của dự án mới vẫn viết tay; `sinh_du_an.py` chỉ sinh phần số có trong Excel nguồn.
- Lõi chưa đóng thành gói cài được; dùng ở máy khác thì kéo cả thư mục skill từ git.
