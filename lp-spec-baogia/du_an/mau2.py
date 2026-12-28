# -*- coding: utf-8 -*-
"""DỰ ÁN MẪU 2 — số minh hoạ, KHÔNG phải báo giá thật. Bằng chứng thường trực rằng lõi không gắn cứng hình dạng DA1.

Khác dự án DA1 và dự án mẫu `mau` ở đúng những chỗ lõi từng gắn cứng (T37):
- HAI phương án (không phải ba): phương án 1 dựng toàn bộ (phương án gốc tính chênh, `reference_option=1`), phương án 2 có phối hợp xung đột
  và trục đứng NHƯNG đồng thời có giảm trừ MEP (hai tính chất cùng nằm ở phương án cuối, khác DA1 nơi mỗi tính chất một phương án);
- NĂM hệ cơ điện (không phải bốn), mã hệ tự đặt: CT, TG, CC, DI, DN — không có mã P, M, F, E nào;
- tên sheet báo giá do dự án đặt ("Phuong an 1", "Phuong an 2"), không phải "Option 01", "Option 02";
- ba khối (hầm, thương mại, văn phòng), BỐN tầng, MỘT tháp, năm mục A–E trên form (không có mục F);
- lịch thanh toán BA đợt, VAT 8 %.
Mọi số đơn giá là GIẢ ĐỊNH; diện tích 1.600 m² nhỏ để tính tay được (xem du_an/mau2_kich_ban.json và tests/test_mau2.py).

Số chốt: KT 1.000 + KC 500 + 5 hệ (800 + 700 + 600 + 900 + 400 = 3.400) = 4.900 đ/m² × 1.600 = 7.840.000 (phương án 1).
Phương án 2 = 7.840.000 + 1.600 × (300 + 200) + 1 × 2.000.000 − (1 × 200.000 + 1 × 150.000) − 300 × 3.400 × 0,5 = 9.780.000.

Chuỗi `{DT_TONG}`, `{DG[mã]}`, `{DT_KHOI[khối]}`, `{DT_KHOI_E[khối]}`, `{LICH_K[n]}` là mẫu công thức, lõi điền địa chỉ ô khi dựng."""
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

CODE = "mau2"
NAME = "DỰ ÁN MẪU 2 — NHÀ HỖN HỢP NHỎ (THÁP N)"
ADDRESS = "Địa chỉ minh hoạ, không có thật"
AREA_SOURCE = "Bảng diện tích minh hoạ của dự án mẫu 2"
ASSUMED = "GIẢ ĐỊNH"
CONFIRMED = "Đã chốt"
SAMPLE_NOTE = "DỰ ÁN MẪU 2 — số minh hoạ, không có nguồn thật."

# ================================================================ DON_GIA
UNIT_PRICE = UnitPriceSpec(
    text=SheetText(
        "ĐƠN GIÁ VÀ THAM SỐ ĐẦU VÀO — DỰ ÁN MẪU 2",
        "DỰ ÁN MẪU 2 — số minh hoạ. Ô nền xanh nhạt là ô nhập; mọi dòng ghi GIẢ ĐỊNH là số chưa có nguồn, phải thay trước khi dùng thật.",
    ),
    rows=(
        UnitPriceRow("KT", "Dựng mô hình Kiến trúc", 1000, "đ/m² sàn", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("KC", "Dựng mô hình Kết cấu", 500, "đ/m² sàn", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("CT", "MEP – Cấp thoát nước", 800, "đ/m² sàn", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("TG", "MEP – ĐHKK và thông gió", 700, "đ/m² sàn", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("CC", "MEP – Phòng cháy chữa cháy", 600, "đ/m² sàn", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("DI", "MEP – Điện", 900, "đ/m² sàn", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("DN", "MEP – Điện nhẹ (ELV)", 400, "đ/m² sàn", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("MEP", "Cộng 5 hệ cơ điện", "=SUM(C7:C11)", "đ/m² sàn", "Năm dòng trên cộng lại; dòng Kiểm so với số chốt MEP_CHOT.", ASSUMED),
        UnitPriceRow("XD", "Xử lý xung đột (combine, báo cáo va chạm, sửa mô hình)", 300, "đ/m² sàn", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("CB", "Bản vẽ combine MEPF đệ trình", 200, "đ/m² sàn", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("TD", "Combine trục đứng (một tháp)", 2000000, "đ/gói", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("SL_TD", "Số gói trục đứng", 1, "gói", "Một tháp N, một gói. " + SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("LOAI_CAN", "Phương án 2 – số loại căn không dựng MEP bên trong", 1, "loại", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("GIA_CAN", "Phương án 2 – giá trị MEP trong một loại căn (giảm trừ)", 200000, "đ/loại", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("COPY_CAN", "Phương án 2 – sao chép căn điển hình ra các tầng (giảm trừ)", 150000, "đ/gói", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("SL_COPY", "Phương án 2 – số gói sao chép căn điển hình", 1, "gói", "Một tháp một gói. " + SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("K_THUE", "Phương án 2 – tỷ lệ giảm đơn giá MEP trên diện tích thương mại khối thương mại", 0.5, "tỷ lệ",
                     "Phần bỏ đi bằng 50 % đơn giá MEP. CHƯA ĐO. " + SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("VAT", "Thuế GTGT", 0.08, "%", "Số minh hoạ 8 %, đổi được ở ô này; mọi tổng gồm VAT và bảng thanh toán tự tính lại.", ASSUMED),
        UnitPriceRow("PKT", "Phòng kỹ thuật tách gói riêng (dòng Technical Room modeling trên form)", 0, "đ/gói",
                     "0 = đã gồm trong đơn giá m²; nhập > 0 thì mỗi dòng phòng kỹ thuật trên form tính thêm một gói.", ASSUMED),
        UnitPriceRow("SO_LAN_SUA", "Số lần chỉnh sửa theo ý kiến trình duyệt đã gồm trong giá", 1, "lần", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("MEP_CHOT", "Số chốt cho tổng 5 hệ cơ điện (dòng Kiểm so với số này)", 3400, "đ/m² sàn", SAMPLE_NOTE, ASSUMED),
        UnitPriceRow("VAT_MAX", "Thuế suất GTGT tối đa hợp lệ (kiểm tra nhập ô VAT và dòng Kiểm thuế suất)", 0.2, "tỷ lệ",
                     "Trên 20 % chắc chắn là nhập sai đơn vị (gõ 1 = 100 %, gõ 10 = 1000 %).", "Quy ước"),
        UnitPriceRow("DT_CHOT", "Tổng diện tích sàn tính giá đã chốt (dòng Kiểm diện tích ở DIEN_TICH so TỔNG CỘNG với số này)", 1600, "m² sàn",
                     "Bằng tổng các tầng ở sheet DIEN_TICH. Sửa diện tích tầng thì sửa cả số này theo tờ nguồn mới.", ASSUMED),
    ),
    check=UnitPriceCheck("Kiểm: cộng 5 hệ (MEP) trừ số chốt (MEP_CHOT) (phải = 0)", "={DG[MEP]}-{DG[MEP_CHOT]}"),
    confirmed_status=CONFIRMED,
)

# ================================================================ DIEN_TICH
BASEMENT, COMMERCE, OFFICE = "Hầm", "Thương mại", "Văn phòng"
FLOORS = (
    FloorRow("Hầm 1", BASEMENT, "Hầm 1", (0, 0, 0), 600, None),
    FloorRow("Tầng 1", COMMERCE, "Tầng 1", (300, 0, 100), 400, None),
    FloorRow("Tầng 2", OFFICE, "Tầng 2, 3", (0, 270, 30), 300, 3),
    FloorRow("Tầng 3", OFFICE, "Tầng 2, 3", (0, 270, 30), 300, 3),
)
UNITS_BY_TOWER = {"Tầng 2": (3,), "Tầng 3": (3,)}  # một tháp: mỗi tầng một số căn
AREA = AreaSpec(
    text=SheetText(
        "DIỆN TÍCH SÀN THEO TẦNG VÀ NHÓM MẶT BẰNG CƠ ĐIỆN",
        "DỰ ÁN MẪU 2 — số minh hoạ. Mỗi tầng một dòng; tầng cùng nhóm mặt bằng cơ điện (cột D) dựng một lần rồi áp cho cả nhóm.",
    ),
    headers=("STT", "Tầng", "Khối", "Mặt bằng MEP (nhóm tầng)", "DT thương mại (m²)", "DT văn phòng (m²)", "DT PCCC (m²)", "Tổng DT sàn (m²)", "Số căn"),
    floors=FLOORS,
    blocks=(BlockRow(BASEMENT, 1), BlockRow(COMMERCE, 1), BlockRow(OFFICE, 2)),
    tower_block=OFFICE,
    tower_names=("N",),
    units_by_tower=UNITS_BY_TOWER,
    source=AREA_SOURCE,
    notes=(
        "1. Tổng 1.600 m² = hầm 600 + thương mại 400 + văn phòng 600 (số minh hoạ).",
        "2. 4 tầng gom thành 3 nhóm mặt bằng cơ điện: tầng 2 và tầng 3 cùng một mặt bằng điển hình.",
    ),
    podium_block=COMMERCE,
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
    Discipline("CT", "Cấp thoát nước", "Cấp nước, thoát nước, thông hơi.", "Hồ sơ cấp thoát nước minh hoạ."),
    Discipline("TG", "ĐHKK và thông gió", "Ống gas, nước ngưng, cấp gió tươi, hút thải.", "Hồ sơ ĐHKK minh hoạ."),
    Discipline("CC", "Phòng cháy chữa cháy", "Sprinkler, họng vách tường, trục và cụm van tầng.", "Hồ sơ PCCC minh hoạ."),
    Discipline("DI", "Điện", "Thang máng cáp, tủ điện, chiếu sáng.", "Hồ sơ điện minh hoạ."),
    Discipline("DN", "Điện nhẹ (ELV)", "Camera, mạng, báo cháy, kiểm soát ra vào.", "Hồ sơ điện nhẹ minh hoạ."),
)
BREAKDOWN = BreakdownTexts(
    lod_mep=LOD_MEP,
    mep_basis_prefix="Căn cứ: hồ sơ minh hoạ.",
    construction_items=(
        BreakdownItem("A1", "Mô hình Kiến trúc", S_KT, "Hồ sơ kiến trúc minh hoạ.", "m²", "={DT_TONG}", "={DG[KT]}", "Tính trên toàn bộ diện tích sàn, cả hai phương án như nhau."),
        BreakdownItem("A2", "Mô hình Kết cấu", S_KC, "Hồ sơ kết cấu minh hoạ.", "m²", "={DT_TONG}", "={DG[KC]}", "Tính trên toàn bộ diện tích sàn, cả hai phương án như nhau."),
    ),
    service_items=(
        BreakdownItem("C1", "Kiểm soát xung đột thi công", "Combine mô hình KT, KC, MEP; phân loại va chạm theo ưu tiên; lập RFI; sửa mô hình tới khi đóng vấn đề.",
                      "Quy trình phối hợp minh hoạ.", "m²", "={DT_TONG}", "={DG[XD]}", "Đơn giá GIẢ ĐỊNH, áp cho mọi tầng."),
        BreakdownItem("C2", "Bản vẽ combine MEPF đệ trình", "Bản vẽ phối hợp tổng hợp các hệ MEP xuất từ mô hình đã xử lý xung đột.",
                      "Quy trình phối hợp minh hoạ.", "m²", "={DT_TONG}", "={DG[CB]}", "Đơn giá GIẢ ĐỊNH, áp cho mọi tầng."),
        BreakdownItem("C3", "Combine trục đứng", "Trục kỹ thuật điện, nước, gió, PCCC của tháp N từ hầm tới mái.",
                      "Quy trình phối hợp minh hoạ.", "gói", "={DG[SL_TD]}", "={DG[TD]}", "Số gói (1 tháp) và giá gói là GIẢ ĐỊNH."),
    ),
)
PENDING = (
    PendingItem("Cập nhật mô hình theo thay đổi thiết kế", "Mỗi lần phát hành bản vẽ mới sau khi đã dựng xong một khu.", "Quy trình minh hoạ.", "lần",
                "Ghi số lần cập nhật đã gồm trong giá; ngoài số đó tính theo diện tích bị ảnh hưởng."),
    PendingItem("Mô hình hoàn công", "Cập nhật mô hình theo thực tế thi công.", "Quy trình minh hoạ.", "gói", "Chưa có đơn giá."),
)
DEDUCTIONS_OP2 = (
    BreakdownItem("G1", "Giảm trừ: MEP bên trong căn", "Không dựng MEP bên trong các loại căn; MEP dừng ở ranh căn.", "Hồ sơ căn minh hoạ.",
                  "loại căn", "={DG[LOAI_CAN]}", "=-{DG[GIA_CAN]}", "Tính theo LOẠI căn, không theo số căn. Đơn giá âm vì đây là phần trừ."),
    BreakdownItem("G2", "Giảm trừ: sao chép căn điển hình ra các tầng", "Không nhân bản và hiệu chỉnh MEP trong căn cho các tầng văn phòng.", "Quy trình minh hoạ.",
                  "gói", "={DG[SL_COPY]}", "=-{DG[COPY_CAN]}", "Mỗi tháp một gói; giá gói là GIẢ ĐỊNH."),
    BreakdownItem("G3", "Giảm trừ: thiết bị và tuyến nhánh trong mặt bằng thuê khối thương mại", "Không dựng thiết bị và tuyến nhánh trên diện tích thương mại.",
                  "Quy trình minh hoạ.", "m² TMDV", "={DT_KHOI_E[Thương mại]}", "=-{DG[MEP]}*{DG[K_THUE]}",
                  "Khối lượng là diện tích thương mại của khối thương mại. Đơn giá = −đơn giá 5 hệ × tỷ lệ giảm (GIẢ ĐỊNH, chưa đo)."),
)
OPTIONS = (
    OptionSpec("DIEN_GIAI_OP1", "PHƯƠNG ÁN 1 — DỰNG MÔ HÌNH TOÀN BỘ (DỰ ÁN MẪU 2)",
               "DỰ ÁN MẪU 2. Dựng mô hình KT, KC, MEP 5 hệ toàn công trình; phối hợp xung đột để ở phần chọn thêm.",
               "toàn bộ các khu vực (hầm, thương mại, văn phòng).", False, PENDING),
    OptionSpec("DIEN_GIAI_OP2", "PHƯƠNG ÁN 2 — PHỐI HỢP XUNG ĐỘT, MEP RÚT GỌN TRONG CĂN (DỰ ÁN MẪU 2)",
               "DỰ ÁN MẪU 2. Mô hình KT, KC toàn công trình; MEP giảm trừ phần trong căn và phần thiết bị, tuyến nhánh trong mặt bằng thuê; thêm phối hợp xung đột, bản vẽ combine, combine trục đứng.",
               "hầm dựng toàn bộ; thương mại và văn phòng dựng hành lang, trục, phòng máy.", True, PENDING,
               DEDUCTIONS_OP2, "G. GIẢM TRỪ — PHẦN MEP KHÔNG DỰNG TRONG PHƯƠNG ÁN 2"),
)

# ================================================================ TONG_HOP
SUMMARY = SummarySpec(
    text=SheetText(
        "BÁO GIÁ CÔNG TÁC BIM — DỰ ÁN MẪU 2 (THÁP N)",
        "DỰ ÁN MẪU 2 — số minh hoạ cho lõi báo giá; không gửi cho ai. Hai phương án, diện tích sàn 1.600 m².",
    ),
    rows=(
        SummaryRow("Mô hình Kiến trúc", ("A1",), '=TEXT({DG[KT]},"#,##0")&" đ/m² × "&TEXT({DT_TONG},"#,##0")&" m², hai phương án như nhau."'),
        SummaryRow("Mô hình Kết cấu", ("A2",), '=TEXT({DG[KC]},"#,##0")&" đ/m² × "&TEXT({DT_TONG},"#,##0")&" m², hai phương án như nhau."'),
        SummaryRow("Mô hình MEP 5 hệ", ("B1", "B2", "B3", "B4", "B5"), '=TEXT({DG[MEP]},"#,##0")&" đ/m² × "&TEXT({DT_TONG},"#,##0")&" m² ở cả hai phương án."'),
        SummaryRow("Giảm trừ phần MEP không dựng", ("G1", "G2", "G3"), "Chỉ phương án 2: trong căn, sao chép căn điển hình và mặt bằng thuê khối thương mại (tỷ lệ giảm là giả định)."),
        SummaryRow("Kiểm soát xung đột thi công", ("C1",), "Chỉ phương án 2 tính trong giá."),
        SummaryRow("Bản vẽ combine MEPF đệ trình", ("C2",), "Chỉ phương án 2."),
        SummaryRow("Combine trục đứng", ("C3",), "Chỉ phương án 2. Số gói và giá gói là GIẢ ĐỊNH."),
    ),
    average_note='="Chia cho "&TEXT({DT_TONG},"#,##0")&" m² (TỔNG CỘNG của DIEN_TICH)."',
    scope_rows=(
        ("Mô hình KT, KC", "Toàn công trình", "Toàn công trình", "Quy trình minh hoạ"),
        ("MEP hầm", "Dựng toàn bộ", "Dựng toàn bộ", "Quy trình minh hoạ"),
        ("MEP trong căn văn phòng", "Dựng", "Không dựng; dừng ở ranh căn", "Quy trình minh hoạ"),
        ("Kiểm soát xung đột, bản vẽ combine, trục đứng", "Chọn thêm", "Có", "Quy trình minh hoạ"),
    ),
    decisions=(
        "1. Mọi đơn giá và tham số của dự án mẫu 2 là GIẢ ĐỊNH; thay bằng số có nguồn trước khi dùng thật.",
        "2. Phương án 2 phụ thuộc năm số ở DON_GIA: số loại căn, giá một loại căn, số gói và giá gói sao chép căn điển hình, tỷ lệ giảm trên mặt bằng thuê.",
        "3. Thuế GTGT đang 8 % (số minh hoạ); soát lại mức thuế áp dụng khi ký hợp đồng.",
    ),
)

# ================================================================ CAU_HOI, QUY_TRINH, KIEM_KTKC
QUESTIONS = TableSheet(
    text=SheetText("CÂU HỎI LÀM RÕ GỬI CHỦ ĐẦU TƯ", "DỰ ÁN MẪU 2 — câu hỏi minh hoạ."),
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
    text=SheetText("QUY TRÌNH BIM ÁP DỤNG CHO DỰ ÁN MẪU 2", "DỰ ÁN MẪU 2 — quy trình minh hoạ, thay bằng quy trình thật của đơn vị."),
    rows=(
        ProcessRow("Bước 1", "Tiếp nhận hồ sơ", "Phân loại yêu cầu BIM đã rõ và chưa rõ.", "Danh mục yêu cầu", "Bộ phận BIM", "Mục minh hoạ"),
        ProcessRow("Bước 2", "Dựng mô hình", "Dựng mô hình KT, KC, MEP theo LOD đã chốt.", "Mô hình các bộ môn", "Nhà thầu", "Mục minh hoạ"),
    ),
)
CHECK_KTKC = TableSheet(
    text=SheetText("KIỂM TRA BÁO GIÁ KIẾN TRÚC – KẾT CẤU (DỰ ÁN MẪU 2)", "DỰ ÁN MẪU 2 — bảng kiểm minh hoạ."),
    rows=(
        CheckRow("Số học", "ĐẠT", "1.600 m² × 1.000 = 1.600.000 đ; × 500 = 800.000 đ; cộng 2.400.000 đ.", "Không."),
        CheckRow("Kết luận", "DÙNG ĐƯỢC", "Phần KT, KC 2.400.000 đ dùng nguyên cho cả hai phương án (số minh hoạ).", ""),
    ),
)

# ================================================================ HO_SO_BAN_VE
ROOMS = (
    RoomRow("Hầm 1", "Phòng bơm, phòng điện, phòng quạt gió."),
    RoomRow("Tầng 1", "Sảnh, cửa hàng, phòng kỹ thuật nước, phòng kỹ thuật điện."),
    RoomRow("Tầng 2–3", "Văn phòng cho thuê, hành lang, khu sảnh thang, phòng kỹ thuật tầng."),
)
DRAWINGS = DrawingsSpec(
    text=SheetText("PHÂN TÍCH BỘ HỒ SƠ — DỰ ÁN MẪU 2", "DỰ ÁN MẪU 2 — số minh hoạ, không đếm từ gói hồ sơ thật."),
    rows=(
        DrawingSetRow("Bộ cơ điện mẫu 2", 6, 6, 1, 4, 0, 0, "Số minh hoạ."),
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
    text=SheetText("GHI CHÚ / ĐIỀU KIỆN THỰC HIỆN", "Áp dụng cho cả hai phương án."),
    items=(
        '="1. Giá trị từng phương án lấy ở sheet TONG_HOP. Đơn giá cố định theo m² sàn xây dựng; diện tích tính giá "&TEXT({DT_TONG},"#,##0")&" m² theo bảng diện tích của dự án mẫu 2."',
        "2. Scope bàn giao: mô hình Revit từng bộ môn đạt LOD 300 cho các hạng mục trong bảng. Phương án 2 có thêm báo cáo xung đột, bản vẽ combine MEPF và combine trục đứng.",
        "3. LOD 300 hiểu theo quy định mức chi tiết của dự án; bảng LOD theo cấu kiện được chốt trong kế hoạch BIM trước khi dựng.",
        "4. Không dựng (hai phương án như nhau): cốt thép, bu lông, chi tiết gắn ốp; chi tiết nhôm kính; nội thất rời; cây xanh, cảnh quan; hạ tầng ngoài nhà.",
        "5. Phương án 2: MEP dựng toàn bộ hầm; ở thương mại và văn phòng dựng hành lang, trục kỹ thuật, phòng kỹ thuật và tuyến chính tới ranh căn.",
        "6. Hồ sơ căn cứ: bộ hồ sơ minh hoạ của dự án mẫu 2.",
        '="7. Giá gồm một lần dựng theo hồ sơ nêu trên và "&{DG[SO_LAN_SUA]}&" lần cập nhật theo bản vẽ phát hành lại. Thay đổi ngoài số đó tính theo diện tích sàn bị ảnh hưởng."',
        '="8. Thanh toán theo lịch đợt ở sheet THANH_TOAN: tạm ứng "&TEXT({LICH_K[1]},"0%")&" khi ký hợp đồng, "&TEXT({LICH_K[2]},"0%")&" khi bàn giao mô hình, "&TEXT({LICH_K[3]},"0%")&" khi quyết toán. Thuế GTGT "&TEXT({DG[VAT]},"0%")&"."',
    ),
)

# ================================================================ THAM_CHIEU_GIA
PRICE_REFS = PriceRefSpec(
    text=SheetText("GIÁ THAM CHIẾU — DỰ ÁN MẪU 2", "DỰ ÁN MẪU 2 — số minh hoạ, dùng để đối chiếu, không tham gia công thức của các phương án."),
    tier_title="A. Bảng đơn giá theo bậc tầng (số minh hoạ)",
    tier_headers=("Nguồn", "Hạng mục", "ĐVT", "Bậc 1", "Bậc 2", "Bậc 3", "Ghi chú"),
    tier_rows=(
        TierRow("Hợp đồng tham chiếu MẪU HAI", "Dựng mô hình 5 hệ", "đ/m²", 3400, 3800, 4200, "Số minh hoạ."),
        TierRow("Hợp đồng tham chiếu MẪU HAI", "Xử lý xung đột", "đ/m²", 300, 400, 500, "Số minh hoạ."),
        TierRow("Hợp đồng tham chiếu MẪU HAI", "Cộng", "đ/m²", "=D6+D7", "=E6+E7", "=F6+F7", "Dự án mẫu 2 dùng bậc 1."),
    ),
    package_sections=(
        PackageSection(
            title="B. Các gói trọn (số minh hoạ)",
            headers=("Nguồn", "Hạng mục", "ĐVT", "Giá một gói (đ)", "Số gói", "Thành tiền (đ)", "Ghi chú"),
            rows=(
                PackageRow("Hợp đồng tham chiếu MẪU HAI", "Combine trục đứng một tháp", "gói", 2000000, 1, "Một gói cho một tháp."),
                PackageRow("Hợp đồng tham chiếu MẪU HAI", "Sao chép căn điển hình", "gói", 150000, 1, ""),
            ),
            total_label="Cộng 2 gói",
            total_from_index=0,
        ),
    ),
)

# ================================================================ CHI_TIET_KHU_VUC
AREA_DETAIL = AreaDetailSpec(
    text=SheetText(
        "CHI TIẾT THEO KHU VỰC, TẦNG VÀ HỆ — DỰNG MÔ HÌNH TOÀN BỘ (PHƯƠNG ÁN 1)",
        "DỰ ÁN MẪU 2. Mỗi dòng một tầng: khối, nhóm mặt bằng, m² sàn, số căn tháp N, tiền dựng mô hình từng hệ = m² sàn × đơn giá ở DON_GIA.",
    ),
    system_columns=(("KT", "Kiến trúc (đ)"), ("KC", "Kết cấu (đ)"), ("CT", "Cấp thoát nước (đ)"), ("TG", "ĐHKK-thông gió (đ)"),
                    ("CC", "PCCC (đ)"), ("DI", "Điện (đ)"), ("DN", "Điện nhẹ (đ)")),
    notes=("1. Hành lang điển hình là hành lang của nhóm mặt bằng lặp lại ở nhiều tầng: dựng và phối hợp một lần rồi áp cho các tầng trong nhóm.",),
)

# ================================================================ báo giá theo form (mỗi phương án một sheet)
PKT_KT = "phòng kỹ thuật"
QUOTE_FORM = QuoteFormSpec(
    heading="BÁO GIÁ MÔ HÌNH BIM- LOD300 (DỰ ÁN MẪU 2)",
    project_line=f"Tên dự án: {NAME}",
    address_line=f"Địa điểm: {ADDRESS}",
    date_line="Ngày báo giá :        /        /20…",
    model_level_label="LOD 300",
    systems=(("CT", "Layout - Plumbing modeling"), ("TG", "Layout - MVAC modeling"), ("CC", "Layout - FF modeling"),
             ("DI", "Layout - Electrical modeling"), ("DN", "Layout - ELV modeling")),
    sections=(
        FormSection("A", "MÔ HÌNH KIẾN TRÚC, KẾT CẤU TOÀN CÔNG TRÌNH", "A. Kiến trúc, kết cấu", None, AreaRef("total"), blocks=(
            FormBlock("HẦM", "H1", AreaRef("block", BASEMENT), None, "xd"),
            FormBlock("KHỐI THƯƠNG MẠI TẦNG 1", "T1", AreaRef("block", COMMERCE), None, "xd"),
            FormBlock("KHỐI VĂN PHÒNG TẦNG 2 - 3", "T2-T3", AreaRef("block", OFFICE), None, "xd"),
        )),
        FormSection("B", "MÔ HÌNH HỆ THỐNG CƠ ĐIỆN PHẦN HẦM", "B. Cơ điện hầm", BASEMENT, AreaRef("block", BASEMENT), blocks=(
            FormBlock("HẦM 1", "H1", AreaRef("floor", "Hầm 1"), "phòng bơm, phòng điện, phòng quạt gió", "mep"),
        )),
        FormSection("C", "MÔ HÌNH HỆ THỐNG CƠ ĐIỆN PHẦN THƯƠNG MẠI (TẦNG 1)", "C. Cơ điện thương mại", COMMERCE, AreaRef("block", COMMERCE), blocks=(
            FormBlock("TẦNG 1 (sảnh, cửa hàng)", "T1", AreaRef("floor", "Tầng 1"), PKT_KT, "mep"),
        )),
        FormSection("D", "MÔ HÌNH HỆ THỐNG CƠ ĐIỆN PHẦN VĂN PHÒNG THÁP N (TẦNG 2 - 3)", "D. Cơ điện văn phòng", OFFICE, AreaRef("block", OFFICE),
                    from_tower_groups=True, generated_rooms="phòng KT tầng"),
        FormSection("E", "COMBINE TRỤC ĐỨNG", "E. Combine trục đứng", None, None, blocks=(
            FormBlock("TRỤC KỸ THUẬT THÁP N", "", None, None, "td"),
        )),
    ),
    riser_item_name="Combine trục đứng từ hầm đến mái, tháp N (một gói)",
    options=(
        QuoteOption("PHƯƠNG ÁN 1 — Dựng mô hình toàn bộ: Kiến trúc, Kết cấu và cơ điện 5 hệ ở mọi khu vực",
                    "Dựng mô hình toàn bộ", "Mô hình Kiến trúc, Kết cấu và cơ điện 5 hệ ở toàn bộ các khu vực.",
                    "- Đơn giá tính theo m² sàn xây dựng; đổi đơn giá thì báo giá tự tính lại.", sheet_name="Phuong an 1"),
        QuoteOption("PHƯƠNG ÁN 2 — Phối hợp xung đột và combine trục đứng; cơ điện rút gọn trong căn; Kiến trúc và Kết cấu dựng toàn bộ",
                    "Phối hợp, MEP rút gọn trong căn", "Mô hình Kiến trúc, Kết cấu toàn công trình; cơ điện 5 hệ ở hầm, hành lang, trục, phòng máy; không dựng cơ điện bên trong căn; có xung đột, combine và trục đứng.",
                    "- Cột % Diện Tích của khối thương mại và khối văn phòng là tỷ lệ giá trị còn lại sau khi trừ phần không dựng; tỷ lệ ước tính của Nhà thầu.",
                    sheet_name="Phuong an 2"),
    ),
    scope_note_suffix=" Mức phát triển mô hình LOD 300. Chi tiết theo khu vực và bộ môn ở sheet PHAM_VI.",
    area_note_formula='="- Diện tích tính giá: "&FIXED({DT_TONG},0)&" m² sàn theo bảng diện tích của dự án mẫu 2."',
    input_note="- Hồ sơ đầu vào: bộ hồ sơ minh hoạ của dự án mẫu 2.",
    ratio_labels={BASEMENT: "Hầm", COMMERCE: "Khối thương mại, tầng 1", OFFICE: "Khối văn phòng, tầng 2 - 3"},
    ratio_formulas={
        COMMERCE: "=1-{DT_KHOI_E[Thương mại]}*{DG[K_THUE]}/{DT_KHOI[Thương mại]}",
        OFFICE: "=1-({DG[LOAI_CAN]}*{DG[GIA_CAN]}+{DG[SL_COPY]}*{DG[COPY_CAN]})/({DT_KHOI[Văn phòng]}*{DG[MEP]})",
    },
    ratio_option=2,
    ratio_note="Thương mại: 1 − DT thương mại × tỷ lệ giảm ÷ DT sàn. Văn phòng: 1 − (số loại căn × giá một loại + số gói sao chép × giá gói) ÷ (DT sàn × đơn giá 5 hệ). GIẢ ĐỊNH, chưa đo.",
)

# ================================================================ THANH_TOAN / THONG_BAO_TT
PAYMENT = PaymentSpec(
    project_line="Công trình: Dự án mẫu 2 (Tháp N)",
    notice_project_line="P/B/Dự án: Dự án mẫu 2 (Tháp N)",
    notice_package_prefix="Gói thầu: Công tác BIM dự án mẫu 2 — ",
    default_option=2,
    default_period=1,
    schedule_note="Ba đợt 40 % / 40 % / 20 % là số minh hoạ; nhập lại theo hợp đồng thật.",
    schedule=(
        ScheduleRow("Tạm ứng khi ký hợp đồng", "Tạm ứng", 0, 0.4),
        ScheduleRow("Bàn giao mô hình", "Thanh toán", 0.6, 0.4),
        ScheduleRow("Quyết toán sau chỉnh sửa", "Thanh toán", 1, 0.2),
    ),
)

# ================================================================ PHAM_VI
SCOPE_O1 = "Kiến trúc, Kết cấu, 5 hệ cơ điện dựng toàn bộ; phối hợp xung đột để ở phần chọn thêm."
SCOPE = ScopeSpec(
    text=SheetText(
        "PHẠM VI CÔNG VIỆC — DỰ ÁN MẪU 2",
        "DỰ ÁN MẪU 2. Bảng 1: phạm vi theo khu vực và phương án. Bảng 2: đối tượng mô hình theo bộ môn. Hạng mục không dựng và chưa gồm trong giá: sheet DIEU_KIEN.",
    ),
    table1_title="BẢNG 1 — PHẠM VI THEO KHU VỰC VÀ PHƯƠNG ÁN",
    table2_title="BẢNG 2 — ĐỐI TƯỢNG MÔ HÌNH THEO BỘ MÔN (LOD 300)",
    regions=(
        ScopeRegion("Hầm 1", ("Hầm 1",), "day"),
        ScopeRegion("Tầng 1", ("Tầng 1",), "de"),
        ScopeRegion("Tầng 2–3", ("Tầng 2", "Tầng 3"), "thap"),
    ),
    texts_by_kind={
        "day": (SCOPE_O1, "Kiến trúc, Kết cấu, 5 hệ cơ điện dựng toàn bộ; có phối hợp xung đột."),
        "de": (SCOPE_O1, "Kiến trúc, Kết cấu dựng toàn bộ. Cơ điện: tuyến chính, trục, phòng kỹ thuật; không dựng thiết bị và tuyến nhánh trong mặt bằng thương mại."),
        "thap": (SCOPE_O1, "Kiến trúc, Kết cấu dựng toàn bộ. Cơ điện: hành lang, trục, phòng KT tầng; không dựng bên trong căn, dừng ở ranh căn."),
    },
    riser_row=(
        "Trục đứng tháp N",
        "Trục gió, trục nước từ hầm đến mái.",
        "Dựng trong mô hình từng tầng; không lập bản vẽ combine trục đứng.",
        "Dựng trong mô hình từng tầng; lập bản vẽ combine trục đứng cho tháp N.",
    ),
)

# ================================================================ LO_TRINH
# Bảng NHÂN LỰC: KT, KC, năm hệ cơ điện của dự án, thêm XD (xung đột + combine, dùng cho phương án có phối hợp và số người ở bước trục đứng).
STAFFING = (*(StaffingDiscipline(d.code, d.name) for d in (*CONSTRUCTION, *MEP_SYSTEMS)), StaffingDiscipline("XD", "Xung đột + combine"))
MEP_CODES = tuple(d.code for d in MEP_SYSTEMS)
ROADMAP = RoadmapSpec(
    text=SheetText(
        "LỘ TRÌNH THỰC HIỆN — DỰ ÁN MẪU 2",
        "DỰ ÁN MẪU 2. Số ngày làm việc của từng bước nhập tay hoặc tính từ bảng NHÂN LỰC (năng suất, số người); cả hai đang để trống vì chưa có năng suất đo. "
        "Nhập ngày bắt đầu và số ngày thì ngày bắt đầu, ngày kết thúc từng bước tự tính (bỏ thứ bảy, chủ nhật).",
    ),
    rows=(
        RoadmapRow("Khởi động: kick-off, kế hoạch thực hiện BIM, đánh giá hồ sơ đầu vào", "Mục minh hoạ", None, None, None, None, 0),
        RoadmapRow("A. Mô hình Kiến trúc, Kết cấu toàn công trình", "Mục minh hoạ", "{DT_TONG}", "m²", "A", 1, None, tuple(d.code for d in CONSTRUCTION)),
        RoadmapRow("B. Mô hình cơ điện hầm", "Mục minh hoạ", "{DT_KHOI[Hầm]}", "m²", "B", 2, None, MEP_CODES),
        RoadmapRow("C. Mô hình cơ điện khối thương mại tầng 1", "Mục minh hoạ", "{DT_KHOI[Thương mại]}", "m²", "C", 3, None, MEP_CODES),
        RoadmapRow("D. Mô hình cơ điện khối văn phòng tầng 2 - 3", "Mục minh hoạ", "{DT_KHOI[Văn phòng]}", "m²", "D", 4, None, MEP_CODES),
        RoadmapRow("E. Combine trục đứng tháp N (chỉ có ở phương án 2)", "Mục minh hoạ", "{DG[SL_TD]}", "gói", "E", 5, None, ("XD",), "package"),
        RoadmapRow("Kiểm tra chất lượng mô hình, bàn giao và trình duyệt", "Mục minh hoạ", None, None, None, 6, 1),
        RoadmapRow("Chỉnh sửa theo ý kiến trình duyệt, bàn giao lần cuối", "Mục minh hoạ", None, None, None, 7, 2),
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
    CoordinationRound("Thương mại và văn phòng", "Tầng 1–3", "Hành lang điển hình phối hợp một lần cho cả nhóm (số minh hoạ).", "Mục minh hoạ"),
))

# Quy tắc viết lại chữ cho bản gửi Chủ đầu tư (mẫu regex, câu thay; None = xoá ô). Chỉ cho câu do dự án tự viết;
# câu do lõi sinh đã có quy tắc ở client_edition.CORE_REWRITES.
CLIENT_REWRITES = (
    (r"lấy ở sheet TONG_HOP", "là dòng tổng của các sheet báo giá Phuong an 1, Phuong an 2"),
    (r"^- Thanh toán theo đợt:.*$", "- Thanh toán theo đợt: tỷ lệ từng đợt ở điều 8 của sheet DIEU_KIEN."),
    (r"theo lịch đợt ở sheet THANH_TOAN", "theo đợt"),
)

PROJECT = Project(
    code=CODE,
    name=NAME,
    address=ADDRESS,
    confidential_names=("Hợp đồng tham chiếu MẪU HAI",),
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
    reference_option=1,
)
