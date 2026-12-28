# -*- coding: utf-8 -*-
"""DỰ ÁN MẪU — số minh hoạ, KHÔNG phải báo giá thật.

Dự án nhỏ, số tròn để tính tay được: 1 tầng hầm, 2 tầng khối chân đế, 3 tầng thân tháp (tầng 3 và 4 cùng một
mặt bằng cơ điện), 1 mái kỹ thuật; 2 tháp (A, B). Dùng làm chỗ chép khi lập dự án thứ hai và làm ca thử cho lõi
(tên khối, số tầng, số đợt thanh toán đều KHÁC dự án DA1 để lộ chỗ lõi còn gắn cứng).

CÁCH CHÉP THÀNH DỰ ÁN MỚI
1. Chép tệp này thành `du_an/<mã>.py` (mã chữ thường không dấu); đổi `CODE`, `NAME`, `ADDRESS`, `AREA_SOURCE`.
2. Đổi số theo hồ sơ thật. Mỗi số đơn giá có `source` (lấy ở đâu) và `status`: đo hay nêu rõ thì ghi nhãn đã chốt,
   còn lại để `GIẢ ĐỊNH`. Xoá chữ "DỰ ÁN MẪU" ở mọi chỗ chữ.
3. Tên khối (`BASEMENT`, `PODIUM`, `TOWER`, `ROOF`) dùng đúng một cách viết ở `FLOORS`, `AREA.blocks`, `QUOTE_FORM`
   (`sections`, `ratio_labels`, `ratio_formulas`) và trong mẫu công thức `{DT_KHOI[tên khối]}`. `AREA.podium_block` là khối
   có giảm trừ theo diện tích thương mại dịch vụ ở phương án 2 (để trống nếu không giảm trừ).
4. Mã đơn giá lõi gọi thẳng, đừng đổi mã: KT, KC, XD, CB, TD, SL_TD, PKT, VAT, VAT_MAX và bốn hệ cơ điện P, M, F, E (nằm liền
   nhau sau KC; luật kiểm S4, S10, S21 và cân chỉnh giá đọc đúng bốn mã này). Thiếu mã nào thì lập file báo lỗi nêu tên mã.
   MEP, MEP_CHOT, SO_LAN_SUA, DT_CHOT và các mã giảm trừ của phương án 2 (LOAI_CAN, GIA_CAN, COPY_CAN, SL_COPY, K_THUE) là của
   dự án: chỉ cần khi có mẫu công thức dùng tới; bỏ DT_CHOT thì ô Kiểm diện tích không so tổng. Dòng `MEP` ghi thẳng địa chỉ ô
   (`=SUM(C7:C10)`): đổi thứ tự dòng thì sửa địa chỉ.
5. Đổi `FLOORS` thì sửa `DT_CHOT` (tổng diện tích sàn) và số căn từng tháp `UNITS_BY_TOWER` cho khớp; tên khu vực của
   `SCOPE.regions` phải trùng tên ở `ROOMS` (danh sách phòng máy theo tầng), đúng thứ tự.
6. Chữ nào trong bản gửi Chủ đầu tư nhắc sheet nội bộ thì thêm quy tắc viết lại vào `CLIENT_REWRITES`
   (mẫu, câu thay; câu thay None = xoá ô). Quy tắc cho câu do lõi sinh nằm ở `client_edition.CORE_REWRITES`.
7. Lập kịch bản nghiệm thu `du_an/<mã>_kich_ban.json` (số tính tay như `mau_kich_ban.json`), rồi chạy chuỗi lệnh ở README.

Chuỗi `{DT_TONG}`, `{DG[mã]}`, `{DT_KHOI[khối]}`, `{DT_KHOI_E[khối]}`, `{LICH_K[n]}` là mẫu công thức, lõi điền địa chỉ ô khi dựng.
"""
from lp_baogia.project import (
    AreaDetailSpec,
    AreaRef,
    AreaSpec,
    BlockRow,
    BreakdownItem,
    BreakdownTexts,
    CheckRow,
    ConditionsSpec,
    CoordinationRound,
    CoordinationSpec,
    Discipline,
    DrawingSetRow,
    DrawingsSpec,
    FloorRow,
    FormBlock,
    FormSection,
    OptionSpec,
    PackageRow,
    PackageSection,
    PaymentSpec,
    PendingItem,
    PriceRefSpec,
    ProcessRow,
    Project,
    QuestionRow,
    QuoteFormSpec,
    QuoteOption,
    RoadmapRow,
    RoadmapSpec,
    RoomRow,
    ScheduleRow,
    ScopeRegion,
    ScopeSpec,
    SheetText,
    StaffingDiscipline,
    SummaryRow,
    SummarySpec,
    TableSheet,
    TierRow,
    UnitPriceCheck,
    UnitPriceRow,
    UnitPriceSpec,
)

CODE = "mau"
NAME = "DỰ ÁN MẪU — TÒA NHÀ HỖN HỢP MINH HOẠ (THÁP A + THÁP B)"
ADDRESS = "Địa chỉ minh hoạ, không có thật"
AREA_SOURCE = "Bảng diện tích minh hoạ của dự án mẫu"
ASSUMED = "GIẢ ĐỊNH"
CONFIRMED = "Đã chốt"
SAMPLE_NOTE = "DỰ ÁN MẪU — số minh hoạ, không có nguồn thật."

# ================================================================ DON_GIA
UNIT_PRICE = UnitPriceSpec(
    text=SheetText(
        "ĐƠN GIÁ VÀ THAM SỐ ĐẦU VÀO — DỰ ÁN MẪU",
        "DỰ ÁN MẪU — số minh hoạ. Ô nền xanh nhạt là ô nhập; mọi dòng ghi GIẢ ĐỊNH là số chưa có nguồn, phải thay trước khi dùng thật.",
    ),
    rows=(
        UnitPriceRow("KT", "Dựng mô hình Kiến trúc", 2000, "đ/m² sàn", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("KC", "Dựng mô hình Kết cấu", 1000, "đ/m² sàn", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("P", "MEP – Cấp thoát nước (PD)", 3000, "đ/m² sàn", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("M", "MEP – ĐHKK và thông gió (ACMV)", 3000, "đ/m² sàn", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("F", "MEP – Phòng cháy chữa cháy (FP)", 2000, "đ/m² sàn", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("E", "MEP – Điện, điện nhẹ (E/ELV)", 2000, "đ/m² sàn", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("MEP", "Cộng 4 hệ cơ điện", "=SUM(C7:C10)", "đ/m² sàn", "Bốn dòng trên cộng lại; dòng Kiểm so với số chốt MEP_CHOT.", ASSUMED),
        UnitPriceRow("XD", "Xử lý xung đột (combine, báo cáo va chạm, sửa mô hình)", 1000, "đ/m² sàn", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("CB", "Bản vẽ combine MEPF đệ trình", 500, "đ/m² sàn", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("TD", "Combine trục đứng (một tháp)", 10000000, "đ/gói", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("SL_TD", "Số gói trục đứng", 2, "gói", "Hai tháp A và B, mỗi tháp một gói. " + SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("LOAI_CAN", "Option 2 – số loại căn hộ không dựng MEP bên trong", 2, "loại", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("GIA_CAN", "Option 2 – giá trị MEP trong một loại căn (giảm trừ)", 500000, "đ/loại", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("COPY_CAN", "Option 2 – sao chép căn điển hình ra các tầng (giảm trừ)", 750000, "đ/gói", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("SL_COPY", "Option 2 – số gói sao chép căn điển hình", 2, "gói", "Mỗi tháp một gói. " + SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("K_THUE", "Option 2 – tỷ lệ giảm đơn giá MEP trên diện tích thương mại dịch vụ khối chân đế", 0.5, "tỷ lệ",
                     "Phần bỏ đi bằng 50 % đơn giá MEP. CHƯA ĐO. " + SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("VAT", "Thuế GTGT", 0.1, "%", "Số minh hoạ 10 %, đổi được ở ô này; mọi tổng gồm VAT và bảng thanh toán tự tính lại.", ASSUMED),
        UnitPriceRow("PKT", "Phòng kỹ thuật tách gói riêng (dòng Technical Room modeling trên form)", 0, "đ/gói",
                     "0 = đã gồm trong đơn giá m²; nhập > 0 thì mỗi dòng phòng kỹ thuật trên form tính thêm một gói.", ASSUMED),
        UnitPriceRow("SO_LAN_SUA", "Số lần chỉnh sửa theo ý kiến trình duyệt đã gồm trong giá", 2, "lần", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("MEP_CHOT", "Số chốt cho tổng 4 hệ cơ điện (dòng Kiểm so với số này)", 10000, "đ/m² sàn", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("VAT_MAX", "Thuế suất GTGT tối đa hợp lệ (kiểm tra nhập ô VAT và dòng Kiểm thuế suất)", 0.2, "tỷ lệ",
                     "Trên 20 % chắc chắn là nhập sai đơn vị (gõ 1 = 100 %, gõ 10 = 1000 %).", "Quy ước"),
        UnitPriceRow("DT_CHOT", "Tổng diện tích sàn tính giá đã chốt (dòng Kiểm diện tích ở DIEN_TICH so TỔNG CỘNG với số này)", 4000, "m² sàn",
                     "Bằng tổng các tầng ở sheet DIEN_TICH. Sửa diện tích tầng thì sửa cả số này theo tờ nguồn mới.", ASSUMED),
    ),
    check=UnitPriceCheck("Kiểm: cộng 4 hệ (MEP) trừ số chốt (MEP_CHOT) (phải = 0)", "={DG[MEP]}-{DG[MEP_CHOT]}"),
    confirmed_status=CONFIRMED,
)

# ================================================================ DIEN_TICH
BASEMENT, PODIUM, TOWER, ROOF = "Hầm", "Chân đế", "Thân tháp", "Mái kỹ thuật"
FLOORS = (
    FloorRow("Hầm 1", BASEMENT, "Hầm 1", (0, 0, 0), 1000, None),
    FloorRow("Tầng 1", PODIUM, "Tầng 1", (500, 200, 100), 800, None),
    FloorRow("Tầng 2", PODIUM, "Tầng 2", (400, 200, 100), 700, None),
    FloorRow("Tầng 3", TOWER, "Tầng 3, 4", (0, 450, 50), 500, 7),
    FloorRow("Tầng 4", TOWER, "Tầng 3, 4", (0, 450, 50), 500, 7),
    FloorRow("Tầng 5", TOWER, "Tầng 5", (0, 225, 25), 250, 4),
    FloorRow("Mái", ROOF, "Mái", (0, 0, 0), 250, None),
)
# Số căn từng tháp (A, B) theo tầng; cộng từng tầng phải bằng cột "Số căn" của FLOORS.
UNITS_BY_TOWER = {"Tầng 3": (4, 3), "Tầng 4": (4, 3), "Tầng 5": (2, 2)}
AREA = AreaSpec(
    text=SheetText(
        "DIỆN TÍCH SÀN THEO TẦNG VÀ NHÓM MẶT BẰNG CƠ ĐIỆN",
        "DỰ ÁN MẪU — số minh hoạ. Mỗi tầng một dòng; tầng cùng nhóm mặt bằng cơ điện (cột D) dựng một lần rồi áp cho cả nhóm.",
    ),
    headers=("STT", "Tầng", "Khối", "Mặt bằng MEP (nhóm tầng)", "DT TMDV (m²)", "DT căn hộ (m²)", "DT PCCC (m²)", "Tổng DT sàn (m²)", "Số căn"),
    floors=FLOORS,
    blocks=(BlockRow(BASEMENT, 1), BlockRow(PODIUM, 2), BlockRow(TOWER, 2), BlockRow(ROOF, 1)),
    tower_block=TOWER,
    tower_names=("A", "B"),
    units_by_tower=UNITS_BY_TOWER,
    source=AREA_SOURCE,
    notes=(
        "1. Tổng 4.000 m² = hầm 1.000 + chân đế 1.500 + thân tháp 1.250 + mái kỹ thuật 250 (số minh hoạ).",
        "2. 7 tầng gom thành 6 nhóm mặt bằng cơ điện: tầng 3 và tầng 4 cùng một mặt bằng điển hình.",
    ),
    podium_block=PODIUM,
)

# ================================================================ bộ môn và bảng diễn giải
S_KT = "Mô hình Kiến trúc toàn công trình (số minh hoạ): kích thước, hình dạng, vị trí, cao độ; lỗ mở cửa."
S_KC = "Mô hình Kết cấu toàn công trình (số minh hoạ): móng, cột, vách, dầm, sàn; không dựng cốt thép."
LOD_MEP = "Mức chi tiết cơ điện (số minh hoạ): tuyến chính, tuyến phụ, trục đứng; thiết bị theo kích thước tổng thể."
CONSTRUCTION = (
    Discipline("KT", "Kiến trúc", S_KT, "Hồ sơ kiến trúc minh hoạ."),
    Discipline("KC", "Kết cấu", S_KC, "Hồ sơ kết cấu minh hoạ."),
)
MEP_SYSTEMS = (
    Discipline("P", "Cấp thoát nước (PD)", "Cấp nước, thoát nước, thông hơi.", "Hồ sơ cấp thoát nước minh hoạ."),
    Discipline("M", "ĐHKK và thông gió (ACMV)", "Ống gas, nước ngưng, cấp gió tươi, hút thải.", "Hồ sơ ĐHKK minh hoạ."),
    Discipline("F", "Phòng cháy chữa cháy (FP)", "Sprinkler, họng vách tường, trục và cụm van tầng.", "Hồ sơ PCCC minh hoạ."),
    Discipline("E", "Điện, điện nhẹ (E/ELV)", "Thang máng cáp, tủ điện, thiết bị điện nhẹ.", "Hồ sơ điện minh hoạ."),
)
BREAKDOWN = BreakdownTexts(
    lod_mep=LOD_MEP,
    mep_basis_prefix="Căn cứ: hồ sơ minh hoạ.",
    construction_items=(
        BreakdownItem("A1", "Mô hình Kiến trúc", S_KT, "Hồ sơ kiến trúc minh hoạ.", "m²", "={DT_TONG}", "={DG[KT]}", "Tính trên toàn bộ diện tích sàn, cả 3 phương án như nhau."),
        BreakdownItem("A2", "Mô hình Kết cấu", S_KC, "Hồ sơ kết cấu minh hoạ.", "m²", "={DT_TONG}", "={DG[KC]}", "Tính trên toàn bộ diện tích sàn, cả 3 phương án như nhau."),
    ),
    service_items=(
        BreakdownItem("C1", "Kiểm soát xung đột thi công", "Combine mô hình KT, KC, MEP; phân loại va chạm theo ưu tiên; lập RFI; sửa mô hình tới khi đóng vấn đề.",
                      "Quy trình phối hợp minh hoạ.", "m²", "={DT_TONG}", "={DG[XD]}", "Đơn giá GIẢ ĐỊNH, áp cho mọi tầng."),
        BreakdownItem("C2", "Bản vẽ combine MEPF đệ trình", "Bản vẽ phối hợp tổng hợp các hệ MEP xuất từ mô hình đã xử lý xung đột.",
                      "Quy trình phối hợp minh hoạ.", "m²", "={DT_TONG}", "={DG[CB]}", "Đơn giá GIẢ ĐỊNH, áp cho mọi tầng."),
        BreakdownItem("C3", "Combine trục đứng", "Trục kỹ thuật điện, nước, gió, PCCC của tháp A và tháp B từ hầm tới mái.",
                      "Quy trình phối hợp minh hoạ.", "gói", "={DG[SL_TD]}", "={DG[TD]}", "Số gói (2 tháp) và giá gói là GIẢ ĐỊNH."),
    ),
)
PENDING = (
    PendingItem("Cập nhật mô hình theo thay đổi thiết kế", "Mỗi lần phát hành bản vẽ mới sau khi đã dựng xong một khu.", "Quy trình minh hoạ.", "lần",
                "Ghi số lần cập nhật đã gồm trong giá; ngoài số đó tính theo diện tích bị ảnh hưởng."),
    PendingItem("Mô hình hoàn công", "Cập nhật mô hình theo thực tế thi công.", "Quy trình minh hoạ.", "gói", "Chưa có đơn giá."),
)
DEDUCTIONS_OP2 = (
    BreakdownItem("G1", "Giảm trừ: MEP bên trong căn hộ", "Không dựng MEP bên trong các loại căn hộ; MEP dừng ở ranh căn.", "Hồ sơ căn hộ minh hoạ.",
                  "loại căn", "={DG[LOAI_CAN]}", "=-{DG[GIA_CAN]}", "Tính theo LOẠI căn, không theo số căn. Đơn giá âm vì đây là phần trừ."),
    BreakdownItem("G2", "Giảm trừ: sao chép căn điển hình ra các tầng", "Không nhân bản và hiệu chỉnh MEP trong căn cho các tầng tháp.", "Quy trình minh hoạ.",
                  "gói", "={DG[SL_COPY]}", "=-{DG[COPY_CAN]}", "Mỗi tháp một gói; giá gói là GIẢ ĐỊNH."),
    BreakdownItem("G3", "Giảm trừ: thiết bị và tuyến nhánh trong mặt bằng thuê khối chân đế", "Không dựng thiết bị và tuyến nhánh trên diện tích thương mại dịch vụ.",
                  "Quy trình minh hoạ.", "m² TMDV", "={DT_KHOI_E[Chân đế]}", "=-{DG[MEP]}*{DG[K_THUE]}",
                  "Khối lượng là diện tích TMDV khối chân đế. Đơn giá = −đơn giá 4 hệ × tỷ lệ giảm (GIẢ ĐỊNH, chưa đo)."),
)
OPTIONS = (
    OptionSpec("DIEN_GIAI_OP1", "OPTION 1 — BIM THEO CHUẨN NHÀ THẦU (DỰ ÁN MẪU)",
               "DỰ ÁN MẪU. Dựng mô hình KT, KC, MEP toàn công trình và phối hợp xung đột, bản vẽ combine, combine trục đứng.",
               "toàn bộ các khu vực (hầm, chân đế, thân tháp, mái kỹ thuật).", True, PENDING),
    OptionSpec("DIEN_GIAI_OP2", "OPTION 2 — MEP HÀNH LANG, TRỤC CHÍNH, PHÒNG MÁY (DỰ ÁN MẪU)",
               "DỰ ÁN MẪU. Mô hình KT, KC toàn công trình; MEP giảm trừ phần trong căn hộ và phần thiết bị, tuyến nhánh trong mặt bằng thuê.",
               "hầm và mái kỹ thuật dựng toàn bộ; chân đế và thân tháp dựng hành lang, trục, phòng máy.", False, PENDING,
               DEDUCTIONS_OP2, "G. GIẢM TRỪ — PHẦN MEP KHÔNG DỰNG TRONG OPTION 2"),
    OptionSpec("DIEN_GIAI_OP3", "OPTION 3 — MEP TOÀN BỘ CÁC KHU VỰC (DỰ ÁN MẪU)",
               "DỰ ÁN MẪU. Mô hình KT, KC, MEP toàn công trình; phối hợp xung đột để ở phần chọn thêm.",
               "toàn bộ các khu vực (hầm, chân đế, thân tháp, mái kỹ thuật).", False, PENDING),
)

# ================================================================ TONG_HOP
SUMMARY = SummarySpec(
    text=SheetText(
        "BÁO GIÁ CÔNG TÁC BIM — DỰ ÁN MẪU (THÁP A + THÁP B)",
        "DỰ ÁN MẪU — số minh hoạ cho lõi báo giá; không gửi cho ai. Ba phương án, diện tích sàn 4.000 m².",
    ),
    rows=(
        SummaryRow("Mô hình Kiến trúc", ("A1",), '=TEXT({DG[KT]},"#,##0")&" đ/m² × "&TEXT({DT_TONG},"#,##0")&" m², ba phương án như nhau."'),
        SummaryRow("Mô hình Kết cấu", ("A2",), '=TEXT({DG[KC]},"#,##0")&" đ/m² × "&TEXT({DT_TONG},"#,##0")&" m², ba phương án như nhau."'),
        SummaryRow("Mô hình MEP 4 hệ", ("B1", "B2", "B3", "B4"), '=TEXT({DG[MEP]},"#,##0")&" đ/m² × "&TEXT({DT_TONG},"#,##0")&" m² ở cả ba phương án."'),
        SummaryRow("Giảm trừ phần MEP không dựng", ("G1", "G2", "G3"), "Chỉ Option 2: trong căn hộ, sao chép căn điển hình và mặt bằng thuê khối chân đế (tỷ lệ giảm là giả định)."),
        SummaryRow("Kiểm soát xung đột thi công", ("C1",), "Chỉ Option 1 tính trong giá."),
        SummaryRow("Bản vẽ combine MEPF đệ trình", ("C2",), "Chỉ Option 1."),
        SummaryRow("Combine trục đứng", ("C3",), "Chỉ Option 1. Số gói và giá gói là GIẢ ĐỊNH."),
    ),
    average_note='="Chia cho "&TEXT({DT_TONG},"#,##0")&" m² (TỔNG CỘNG của DIEN_TICH)."',
    scope_rows=(
        ("Mô hình KT, KC", "Toàn công trình", "Toàn công trình", "Toàn công trình", "Quy trình minh hoạ"),
        ("MEP hầm, mái, phòng máy", "Dựng toàn bộ", "Dựng toàn bộ", "Dựng toàn bộ", "Quy trình minh hoạ"),
        ("MEP trong căn hộ", "Dựng", "Không dựng; dừng ở ranh căn", "Dựng", "Quy trình minh hoạ"),
        ("Kiểm soát xung đột, bản vẽ combine, trục đứng", "Có", "Chọn thêm", "Chọn thêm", "Quy trình minh hoạ"),
    ),
    decisions=(
        "1. Mọi đơn giá và tham số của dự án mẫu là GIẢ ĐỊNH; thay bằng số có nguồn trước khi dùng thật.",
        "2. Option 2 phụ thuộc năm số ở DON_GIA: số loại căn, giá một loại căn, số gói và giá gói sao chép căn điển hình, tỷ lệ giảm trên mặt bằng thuê.",
        "3. Thuế GTGT đang 10 % (số minh hoạ); soát lại mức thuế áp dụng khi ký hợp đồng.",
    ),
)

# ================================================================ CAU_HOI, QUY_TRINH, KIEM_KTKC
QUESTIONS = TableSheet(
    text=SheetText("CÂU HỎI LÀM RÕ GỬI CHỦ ĐẦU TƯ", "DỰ ÁN MẪU — câu hỏi minh hoạ."),
    rows=(
        QuestionRow("Phạm vi áp dụng BIM", "BIM áp dụng cho những bộ môn và giai đoạn nào? Mức LOD yêu cầu là gì?", "Chưa có yêu cầu BIM bằng văn bản.",
                    "Quyết định có hay không phần phối hợp xung đột.", "Chỉ giai đoạn thi công, mô hình LOD 300.", "Mục minh hoạ"),
        QuestionRow("Hồ sơ đầu vào", "Chủ đầu tư có bàn giao mô hình thiết kế không? Được kế thừa hay phải dựng mới?", "Chưa nhận mô hình nào.",
                    "Kế thừa thì giảm công dựng nhưng thêm công đánh giá.", "Tính theo đơn giá dựng mới.", "Mục minh hoạ"),
        QuestionRow("Thương mại", "Hình thức giá, thuế GTGT, tạm ứng và mốc thanh toán?", "Chưa nêu.", "Điều kiện thanh toán và tiến độ.",
                    "Đơn giá cố định theo m² sàn; thuế theo hợp đồng.", "Mục minh hoạ"),
    ),
)
PROCESS = TableSheet(
    text=SheetText("QUY TRÌNH BIM ÁP DỤNG CHO DỰ ÁN MẪU", "DỰ ÁN MẪU — quy trình minh hoạ, thay bằng quy trình thật của đơn vị."),
    rows=(
        ProcessRow("Bước 1", "Tiếp nhận hồ sơ", "Phân loại yêu cầu BIM đã rõ và chưa rõ.", "Danh mục yêu cầu", "Bộ phận BIM", "Mục minh hoạ"),
        ProcessRow("Bước 2", "Dựng mô hình", "Dựng mô hình KT, KC, MEP theo LOD đã chốt.", "Mô hình các bộ môn", "Nhà thầu", "Mục minh hoạ"),
    ),
)
CHECK_KTKC = TableSheet(
    text=SheetText("KIỂM TRA BÁO GIÁ KIẾN TRÚC – KẾT CẤU (DỰ ÁN MẪU)", "DỰ ÁN MẪU — bảng kiểm minh hoạ."),
    rows=(
        CheckRow("Số học", "ĐẠT", "4.000 m² × 2.000 = 8.000.000 đ; × 1.000 = 4.000.000 đ; cộng 12.000.000 đ.", "Không."),
        CheckRow("Kết luận", "DÙNG ĐƯỢC", "Phần KT, KC 12.000.000 đ dùng nguyên cho cả 3 phương án (số minh hoạ).", ""),
    ),
)

# ================================================================ HO_SO_BAN_VE
ROOMS = (
    RoomRow("Hầm 1", "Phòng bơm, phòng điện, phòng quạt gió, sảnh thang."),
    RoomRow("Tầng 1–2", "Sảnh, cửa hàng, phòng kỹ thuật nước, phòng kỹ thuật điện."),
    RoomRow("Tầng 3–5", "Căn hộ, hành lang, khu sảnh thang, phòng kỹ thuật tầng."),
    RoomRow("Mái", "Phòng kỹ thuật thang máy, quạt và dàn nóng trên mái."),
)
DRAWINGS = DrawingsSpec(
    text=SheetText("PHÂN TÍCH BỘ HỒ SƠ — DỰ ÁN MẪU", "DỰ ÁN MẪU — số minh hoạ, không đếm từ gói hồ sơ thật."),
    rows=(
        DrawingSetRow("Bộ cơ điện mẫu", 10, 10, 2, 8, 0, 0, "Số minh hoạ."),
        DrawingSetRow("Bộ chưa nhận", 0, 0, 0, 0, 0, 0, "KHÔNG CÓ trong gói mẫu."),
    ),
    sum_label="Cộng 2 bộ",
    sum_count=2,
    sum_note="Cộng cả hai dòng đầu bảng.",
    rooms_title="PHÒNG MÁY, TRỤC VÀ KHU VỰC THEO TẦNG (nhãn minh hoạ)",
    rooms=ROOMS,
)

# ================================================================ DIEU_KIEN
CONDITIONS = ConditionsSpec(
    text=SheetText("GHI CHÚ / ĐIỀU KIỆN THỰC HIỆN", "Áp dụng cho cả ba phương án."),
    items=(
        '="1. Giá trị từng phương án lấy ở sheet TONG_HOP. Đơn giá cố định theo m² sàn xây dựng; diện tích tính giá "&TEXT({DT_TONG},"#,##0")&" m² theo bảng diện tích của dự án mẫu."',
        "2. Scope bàn giao: mô hình Revit từng bộ môn đạt LOD 300 cho các hạng mục trong bảng. Option 1 có thêm báo cáo xung đột, bản vẽ combine MEPF và combine trục đứng.",
        "3. LOD 300 hiểu theo quy định mức chi tiết của dự án; bảng LOD theo cấu kiện được chốt trong kế hoạch BIM trước khi dựng.",
        "4. Không dựng (ba phương án như nhau): cốt thép, bu lông, chi tiết gắn ốp; chi tiết nhôm kính; nội thất rời; cây xanh, cảnh quan; hạ tầng ngoài nhà.",
        "5. Option 2: MEP dựng toàn bộ hầm và mái kỹ thuật; ở chân đế và thân tháp dựng hành lang, trục kỹ thuật, phòng kỹ thuật và tuyến chính tới ranh căn hộ.",
        "6. Hồ sơ căn cứ: bộ hồ sơ minh hoạ của dự án mẫu.",
        '="7. Giá gồm một lần dựng theo hồ sơ nêu trên và "&{DG[SO_LAN_SUA]}&" lần cập nhật theo bản vẽ phát hành lại. Thay đổi ngoài số đó tính theo diện tích sàn bị ảnh hưởng."',
        '="8. Thanh toán theo lịch đợt ở sheet THANH_TOAN: tạm ứng "&TEXT({LICH_K[1]},"0%")&" khi ký hợp đồng, "&TEXT({LICH_K[2]},"0%")&" khi bàn giao lần đầu, "&TEXT({LICH_K[3]},"0%")&" khi bàn giao hoàn chỉnh, "&TEXT({LICH_K[4]},"0%")&" sau chỉnh sửa. Thuế GTGT "&TEXT({DG[VAT]},"0%")&"."',
    ),
)

# ================================================================ THAM_CHIEU_GIA
PRICE_REFS = PriceRefSpec(
    text=SheetText("GIÁ THAM CHIẾU — DỰ ÁN MẪU", "DỰ ÁN MẪU — số minh hoạ, dùng để đối chiếu, không tham gia công thức của các phương án."),
    tier_title="A. Bảng đơn giá theo bậc tầng (số minh hoạ)",
    tier_headers=("Nguồn", "Hạng mục", "ĐVT", "Bậc 1", "Bậc 2", "Bậc 3", "Ghi chú"),
    tier_rows=(
        TierRow("Hợp đồng tham chiếu MẪU", "Dựng mô hình 4 hệ", "đ/m²", 10000, 12000, 14000, "Số minh hoạ."),
        TierRow("Hợp đồng tham chiếu MẪU", "Xử lý xung đột", "đ/m²", 1000, 1500, 2000, "Số minh hoạ."),
        TierRow("Hợp đồng tham chiếu MẪU", "Cộng", "đ/m²", "=D6+D7", "=E6+E7", "=F6+F7", "Dự án mẫu dùng bậc 1."),
    ),
    package_sections=(
        PackageSection(
            title="B. Các gói trọn (số minh hoạ)",
            headers=("Nguồn", "Hạng mục", "ĐVT", "Giá một gói (đ)", "Số gói", "Thành tiền (đ)", "Ghi chú"),
            rows=(
                PackageRow("Hợp đồng tham chiếu MẪU", "Combine trục đứng một tháp", "gói", 10000000, 1, "Một gói cho một tháp."),
                PackageRow("Hợp đồng tham chiếu MẪU", "Sao chép căn điển hình", "gói", 750000, 1, ""),
            ),
            total_label="Cộng 2 gói",
            total_from_index=0,
        ),
    ),
)

# ================================================================ CHI_TIET_KHU_VUC
AREA_DETAIL = AreaDetailSpec(
    text=SheetText(
        "CHI TIẾT THEO KHU VỰC, TẦNG VÀ HỆ — DỰNG MÔ HÌNH TOÀN BỘ (OPTION 3)",
        "DỰ ÁN MẪU. Mỗi dòng một tầng: khối, nhóm mặt bằng, m² sàn, số căn từng tháp, tiền dựng mô hình từng hệ = m² sàn × đơn giá ở DON_GIA.",
    ),
    system_columns=(("KT", "Kiến trúc (đ)"), ("KC", "Kết cấu (đ)"), ("P", "Cấp thoát nước (đ)"), ("M", "ĐHKK-thông gió (đ)"), ("F", "PCCC (đ)"), ("E", "Điện, điện nhẹ (đ)")),
    notes=("1. Hành lang điển hình là hành lang của nhóm mặt bằng lặp lại ở nhiều tầng: dựng và phối hợp một lần rồi áp cho các tầng trong nhóm.",),
)

# ================================================================ Option 01..03 (form báo giá)
PKT_KT = "phòng kỹ thuật"
QUOTE_FORM = QuoteFormSpec(
    heading="BÁO GIÁ MÔ HÌNH BIM- LOD300 (DỰ ÁN MẪU)",
    project_line=f"Tên dự án: {NAME}",
    address_line=f"Địa điểm: {ADDRESS}",
    date_line="Ngày báo giá :        /        /20…",
    model_level_label="LOD 300",
    systems=(("P", "Layout - Plumbing modeling"), ("F", "Layout - FF modeling"), ("M", "Layout - MVAC modeling"), ("E", "Layout - Electrical modeling")),
    sections=(
        FormSection("A", "MÔ HÌNH KIẾN TRÚC, KẾT CẤU TOÀN CÔNG TRÌNH", "A. Kiến trúc, kết cấu", None, AreaRef("total"), blocks=(
            FormBlock("HẦM", "H1", AreaRef("block", BASEMENT), None, "xd"),
            FormBlock("CHÂN ĐẾ TẦNG 1 - 2", "T1-T2", AreaRef("block", PODIUM), None, "xd"),
            FormBlock("THÂN THÁP A + B, TẦNG 3 - 5", "T3-T5", AreaRef("block", TOWER), None, "xd"),
            FormBlock("MÁI KỸ THUẬT", "RF", AreaRef("block", ROOF), None, "xd"),
        )),
        FormSection("B", "MÔ HÌNH HỆ THỐNG CƠ ĐIỆN PHẦN HẦM", "B. Cơ điện hầm", BASEMENT, AreaRef("block", BASEMENT), blocks=(
            FormBlock("HẦM 1", "H1", AreaRef("floor", "Hầm 1"), "phòng bơm, phòng điện, phòng quạt gió", "mep"),
        )),
        FormSection("C", "MÔ HÌNH HỆ THỐNG CƠ ĐIỆN PHẦN CHÂN ĐẾ (TẦNG 1 - 2)", "C. Cơ điện chân đế", PODIUM, AreaRef("block", PODIUM), blocks=(
            FormBlock("TẦNG 1 (sảnh, cửa hàng)", "T1", AreaRef("floor", "Tầng 1"), PKT_KT, "mep"),
            FormBlock("TẦNG 2 (cửa hàng)", "T2", AreaRef("floor", "Tầng 2"), PKT_KT, "mep"),
        )),
        FormSection("D", "MÔ HÌNH HỆ THỐNG CƠ ĐIỆN PHẦN THÂN THÁP A + B (TẦNG 3 - 5)", "D. Cơ điện thân tháp", TOWER, AreaRef("block", TOWER),
                    from_tower_groups=True, generated_rooms="phòng KT tầng"),
        FormSection("E", "MÔ HÌNH HỆ THỐNG CƠ ĐIỆN MÁI KỸ THUẬT", "E. Cơ điện mái kỹ thuật", ROOF, AreaRef("block", ROOF), blocks=(
            FormBlock("MÁI KỸ THUẬT", "RF", AreaRef("floor", "Mái"), "phòng kỹ thuật thang máy", "mep"),
        )),
        FormSection("F", "COMBINE TRỤC ĐỨNG", "F. Combine trục đứng", None, None, blocks=(
            FormBlock("TRỤC KỸ THUẬT THÁP A VÀ THÁP B", "", None, None, "td"),
        )),
    ),
    riser_item_name="Combine trục đứng từ hầm đến mái, tháp A và tháp B (mỗi tháp một gói)",
    options=(
        QuoteOption("PHƯƠNG ÁN 1 — BIM theo chuẩn Nhà thầu: Kiến trúc, Kết cấu, cơ điện toàn bộ + kiểm soát xung đột + bản vẽ combine + combine trục đứng",
                    "BIM theo chuẩn Nhà thầu", "Mô hình Kiến trúc, Kết cấu và cơ điện 4 hệ toàn công trình; kiểm soát xung đột, bản vẽ combine MEPF và combine trục đứng.",
                    "- Đơn giá tính theo m² sàn xây dựng; đổi đơn giá thì báo giá tự tính lại."),
        QuoteOption("PHƯƠNG ÁN 2 — Cơ điện cho hành lang, trục chính, phòng máy; Kiến trúc và Kết cấu dựng mô hình toàn bộ",
                    "MEP hành lang, trục, phòng máy", "Mô hình Kiến trúc, Kết cấu toàn công trình; cơ điện 4 hệ ở hầm, mái, hành lang, trục chính, phòng máy; không dựng cơ điện bên trong căn hộ.",
                    "- Cột % Diện Tích của khối chân đế và thân tháp là tỷ lệ giá trị còn lại sau khi trừ phần không dựng; tỷ lệ ước tính của Nhà thầu."),
        QuoteOption("PHƯƠNG ÁN 3 — Cơ điện toàn bộ các khu vực; Kiến trúc và Kết cấu dựng mô hình toàn bộ",
                    "MEP toàn bộ khu vực", "Mô hình Kiến trúc, Kết cấu và cơ điện 4 hệ ở toàn bộ các khu vực.",
                    "- Đơn giá tính theo m² sàn xây dựng; đổi đơn giá thì báo giá tự tính lại."),
    ),
    scope_note_suffix=" Mức phát triển mô hình LOD 300. Chi tiết theo khu vực và bộ môn ở sheet PHAM_VI.",
    area_note_formula='="- Diện tích tính giá: "&FIXED({DT_TONG},0)&" m² sàn theo bảng diện tích của dự án mẫu."',
    input_note="- Hồ sơ đầu vào: bộ hồ sơ minh hoạ của dự án mẫu.",
    ratio_labels={BASEMENT: "Hầm", PODIUM: "Khối chân đế, tầng 1 - 2", TOWER: "Khối thân tháp, tầng 3 - 5", ROOF: "Mái kỹ thuật"},
    ratio_formulas={
        PODIUM: "=1-{DT_KHOI_E[Chân đế]}*{DG[K_THUE]}/{DT_KHOI[Chân đế]}",
        TOWER: "=1-({DG[LOAI_CAN]}*{DG[GIA_CAN]}+{DG[SL_COPY]}*{DG[COPY_CAN]})/({DT_KHOI[Thân tháp]}*{DG[MEP]})",
    },
    ratio_option=2,
    ratio_note="Chân đế: 1 − DT thương mại dịch vụ × tỷ lệ giảm ÷ DT sàn. Thân tháp: 1 − (số loại căn × giá một loại + số gói sao chép × giá gói) ÷ (DT sàn × đơn giá 4 hệ). GIẢ ĐỊNH, chưa đo.",
)

# ================================================================ THANH_TOAN / THONG_BAO_TT
PAYMENT = PaymentSpec(
    project_line="Công trình: Dự án mẫu (Tháp A + Tháp B)",
    notice_project_line="P/B/Dự án: Dự án mẫu (Tháp A + Tháp B)",
    notice_package_prefix="Gói thầu: Công tác BIM dự án mẫu — ",
    default_option=3,
    default_period=1,
    schedule_note="Bốn đợt 30 % / 40 % / 20 % / 10 % là số minh hoạ; nhập lại theo hợp đồng thật.",
    schedule=(
        ScheduleRow("Tạm ứng khi ký hợp đồng", "Tạm ứng", 0, 0.3),
        ScheduleRow("Bàn giao mô hình lần đầu", "Thanh toán", 0.5, 0.4),
        ScheduleRow("Bàn giao mô hình hoàn chỉnh", "Thanh toán", 1, 0.2),
        ScheduleRow("Sau khi chỉnh sửa theo ý kiến trình duyệt", "Thanh toán", 1, 0.1),
    ),
)

# ================================================================ PHAM_VI
SCOPE_O1 = "Kiến trúc, Kết cấu, 4 hệ cơ điện dựng toàn bộ; kiểm soát xung đột và bản vẽ combine MEPF."
SCOPE = ScopeSpec(
    text=SheetText(
        "PHẠM VI CÔNG VIỆC — DỰ ÁN MẪU",
        "DỰ ÁN MẪU. Bảng 1: phạm vi theo khu vực và phương án. Bảng 2: đối tượng mô hình theo bộ môn. Hạng mục không dựng và chưa gồm trong giá: sheet DIEU_KIEN.",
    ),
    table1_title="BẢNG 1 — PHẠM VI THEO KHU VỰC VÀ PHƯƠNG ÁN",
    table2_title="BẢNG 2 — ĐỐI TƯỢNG MÔ HÌNH THEO BỘ MÔN (LOD 300)",
    regions=(
        ScopeRegion("Hầm 1", ("Hầm 1",), "day"),
        ScopeRegion("Tầng 1–2", ("Tầng 1", "Tầng 2"), "de"),
        ScopeRegion("Tầng 3–5", ("Tầng 3", "Tầng 5"), "thap"),
        ScopeRegion("Mái", ("Mái",), "day"),
    ),
    texts_by_kind={
        "day": (SCOPE_O1, "Kiến trúc, Kết cấu, 4 hệ cơ điện dựng toàn bộ.", "Kiến trúc, Kết cấu, 4 hệ cơ điện dựng toàn bộ."),
        "de": (SCOPE_O1, "Kiến trúc, Kết cấu dựng toàn bộ. Cơ điện: tuyến chính, trục, phòng kỹ thuật; không dựng thiết bị và tuyến nhánh trong mặt bằng thương mại dịch vụ.",
               "Kiến trúc, Kết cấu, 4 hệ cơ điện dựng toàn bộ."),
        "thap": (SCOPE_O1, "Kiến trúc, Kết cấu dựng toàn bộ. Cơ điện: hành lang, trục, phòng KT tầng; không dựng bên trong căn hộ, dừng ở ranh căn.",
                 "Kiến trúc, Kết cấu, 4 hệ cơ điện dựng toàn bộ, kể cả trong căn hộ."),
    },
    riser_row=(
        "Trục đứng tháp A, tháp B",
        "Trục gió, trục nước từ hầm đến mái.",
        "Dựng trong mô hình từng tầng; lập bản vẽ combine trục đứng cho từng tháp.",
        "Dựng trong mô hình từng tầng; không lập bản vẽ combine trục đứng.",
        "Dựng trong mô hình từng tầng; không lập bản vẽ combine trục đứng.",
    ),
)

# ================================================================ LO_TRINH
# Bảng NHÂN LỰC: bộ môn lấy từ KT, KC, bốn hệ cơ điện của dự án, thêm XD (xung đột + combine, dùng cho phương án 1 và số người ở bước trục đứng).
STAFFING = (*(StaffingDiscipline(d.code, d.name) for d in (*CONSTRUCTION, *MEP_SYSTEMS)), StaffingDiscipline("XD", "Xung đột + combine"))
MEP_CODES = tuple(d.code for d in MEP_SYSTEMS)
ROADMAP = RoadmapSpec(
    text=SheetText(
        "LỘ TRÌNH THỰC HIỆN — DỰ ÁN MẪU",
        "DỰ ÁN MẪU. Số ngày làm việc của từng bước nhập tay hoặc tính từ bảng NHÂN LỰC (năng suất, số người); cả hai đang để trống vì chưa có năng suất đo. Nhập ngày bắt đầu và số ngày thì ngày bắt đầu, ngày kết thúc từng bước tự tính (bỏ thứ bảy, chủ nhật).",
    ),
    rows=(
        RoadmapRow("Khởi động: kick-off, kế hoạch thực hiện BIM, đánh giá hồ sơ đầu vào", "Mục minh hoạ", None, None, None, None, 0),
        RoadmapRow("A. Mô hình Kiến trúc, Kết cấu toàn công trình", "Mục minh hoạ", "{DT_TONG}", "m²", "A", 1, None, tuple(d.code for d in CONSTRUCTION)),
        RoadmapRow("B. Mô hình cơ điện hầm", "Mục minh hoạ", "{DT_KHOI[Hầm]}", "m²", "B", 2, None, MEP_CODES),
        RoadmapRow("C. Mô hình cơ điện khối chân đế tầng 1 - 2", "Mục minh hoạ", "{DT_KHOI[Chân đế]}", "m²", "C", 3, None, MEP_CODES),
        RoadmapRow("D. Mô hình cơ điện khối thân tháp tầng 3 - 5", "Mục minh hoạ", "{DT_KHOI[Thân tháp]}", "m²", "D", 4, None, MEP_CODES),
        RoadmapRow("E. Mô hình cơ điện mái kỹ thuật", "Mục minh hoạ", "{DT_KHOI[Mái kỹ thuật]}", "m²", "E", 5, None, MEP_CODES),
        RoadmapRow("F. Combine trục đứng tháp A, tháp B (chỉ có ở phương án 1)", "Mục minh hoạ", "{DG[SL_TD]}", "gói", "F", 6, None, ("XD",), "package"),
        RoadmapRow("Kiểm tra chất lượng mô hình, bàn giao và trình duyệt", "Mục minh hoạ", None, None, None, 7, 1),
        RoadmapRow("Chỉnh sửa theo ý kiến trình duyệt, bàn giao lần cuối", "Mục minh hoạ", None, None, None, 8, 2),
    ),
    notes=(
        "1. Cột “Bắt đầu sau bước số”: mặc định bước sau nối bước trước; các gói cơ điện có thể chạy song song, sửa số bước đứng trước cho đúng cách tổ chức thực tế.",
        "2. Mốc thanh toán lấy từ lịch đợt ở sheet THANH_TOAN; đổi nội dung mốc ở đó thì cột cuối tự đổi.",
    ),
    staffing=STAFFING,
)

# ================================================================ KE_HOACH_PHOI_HOP
COORDINATION = CoordinationSpec(rounds=(
    CoordinationRound("Hầm", "Hầm 1", "Phòng bơm, phòng điện (số minh hoạ).", "Mục minh hoạ"),
    CoordinationRound("Chân đế và thân tháp", "Tầng 1–5", "Hành lang điển hình phối hợp một lần cho cả nhóm (số minh hoạ).", "Mục minh hoạ"),
))

# Quy tắc viết lại chữ cho bản gửi Chủ đầu tư (mẫu regex, câu thay; None = xoá ô). Chỉ cho câu do dự án tự viết;
# câu do lõi sinh đã có quy tắc ở client_edition.CORE_REWRITES.
CLIENT_REWRITES = (
    (r"lấy ở sheet TONG_HOP", "là dòng tổng của các sheet Option 01, 02, 03"),
    (r"^- Thanh toán theo đợt:.*$", "- Thanh toán theo đợt: tỷ lệ từng đợt ở điều 8 của sheet DIEU_KIEN."),
    (r"theo lịch đợt ở sheet THANH_TOAN", "theo đợt"),
)

PROJECT = Project(
    code=CODE,
    name=NAME,
    address=ADDRESS,
    confidential_names=("Hợp đồng tham chiếu MẪU",),
    unit_price=UNIT_PRICE,
    area=AREA,
    construction=CONSTRUCTION,
    mep_systems=MEP_SYSTEMS,
    breakdown=BREAKDOWN,
    options=OPTIONS,
    summary=SUMMARY,
    questions=QUESTIONS,
    process=PROCESS,
    check_ktkc=CHECK_KTKC,
    drawings=DRAWINGS,
    conditions=CONDITIONS,
    price_refs=PRICE_REFS,
    area_detail=AREA_DETAIL,
    quote_form=QUOTE_FORM,
    payment=PAYMENT,
    scope=SCOPE,
    roadmap=ROADMAP,
    coordination=COORDINATION,
    client_rewrites=CLIENT_REWRITES,
)
