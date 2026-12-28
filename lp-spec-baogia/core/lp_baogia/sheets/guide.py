# -*- coding: utf-8 -*-
"""Sheet HUONG_DAN: ô nhập nằm ở đâu, bản đồ công thức từng sheet, trình tự dùng,
nghĩa của từng ô Kiểm. Chỉ chữ; không công thức nào trỏ về sheet này."""
from __future__ import annotations

from openpyxl.worksheet.worksheet import Worksheet

from ..context import KIND_TEXT, BuildContext
from ..names import (
    SHEET_AREA, SHEET_AREA_DETAIL, SHEET_CONDITIONS, SHEET_COORDINATION, SHEET_GUIDE, SHEET_NOTICE, SHEET_PAYMENT,
    SHEET_COMPARE, SHEET_QUESTIONS, SHEET_ROADMAP, SHEET_SCOPE, SHEET_SUMMARY, SHEET_UNIT_PRICE,
)
from ..shape import breakdown_range_label, number_word, option_sheets_label
from ..styles import ACCENT, FILL_INPUT, MUTED, fit_height, header, put, title, widths
from .annexes import ANSWER_COL
from .area_detail import Columns as AreaDetailColumns
from .quote_form import RATIO_SERVICES, RATIO_TECH_ROOM, TECH_ROOM_MARK
from .summary import option_cols
from .roadmap import (
    COL_COMPUTED, COL_MANUAL, COL_SOURCE, COL_USED, HOLIDAY_RANGE, HOLIDAYS_COL, START_CELL, StaffingLayout, staffing_layout,
)
from .summary import INPUT_CHECK_ROW_LABEL
from .unit_price import CHECK_PRICES, CHECK_VAT_RATE, FIRST_ROW as PRICE_FIRST_ROW

WIDTHS = (22, 40, 110)


def _options_label(ctx: BuildContext) -> str:
    """Nhãn gộp các sheet báo giá ("Option 01, 02, 03")."""
    return option_sheets_label(ctx.shape.quote_sheets)


def _breakdown_label(ctx: BuildContext) -> str:
    """Nhãn dải sheet diễn giải ("DIEN_GIAI_OP1..3")."""
    return breakdown_range_label(ctx.shape.breakdown_sheets)


def _option_cols_label(ctx: BuildContext) -> str:
    """Dải cột phương án của TONG_HOP: "C–E" với ba phương án, "C–D" với hai, "C" với một."""
    cols = option_cols(ctx.project.n_options)
    return cols[0] if len(cols) == 1 else f"{cols[0]}–{cols[-1]}"


def _ratio_formula_text(ctx: BuildContext) -> str:
    """Câu về các khối có tỷ lệ là công thức (chỉ khi dự án có phương án giảm trừ)."""
    form = ctx.project.quote_form
    if not form.ratio_option or not form.ratio_formulas:
        return ""
    return f"; {number_word(len(form.ratio_formulas))} khối có giảm trừ ở phương án {form.ratio_option} là công thức"


def build(ctx: BuildContext) -> None:
    ws = ctx.wb.create_sheet(SHEET_GUIDE, 1)
    title(ws, "HƯỚNG DẪN DÙNG FILE BÁO GIÁ",
          "Ô nền xanh nhạt là ô nhập; mọi ô khác là công thức, chữ hoặc số nguồn (diện tích ở DIEN_TICH, có ô Kiểm riêng). Đổi số ở ô nhập thì toàn bộ file tự tính lại. "
          "Chữ ở đây mô tả công thức thật của file; sửa mã thì sửa cả sheet này.", "C")
    put(ws, "A3", "Mẫu ô nhập", bold=True, border=False, wrap=False)
    put(ws, "B3", None, fill=FILL_INPUT)
    ctx.register_input(ws.title, "B3", KIND_TEXT, "Ô mẫu màu nền ô nhập")
    vat = ctx.price_refs["VAT"]
    put(ws, "C3", f'="Thuế suất VAT đang dùng (ô {vat.replace("$", "")}): "&TEXT({vat},"0%")'
                  f'&IF({vat}=0," — đang 0 % (Chờ chốt): mọi tổng gồm VAT đang bằng tổng trước thuế; nhập thuế suất theo hợp đồng trước khi gửi.","")',
        color=ACCENT, bold=True, border=False)
    ws.row_dimensions[3].height = 30
    r = _write_table(ws, 5, "1. Ô NHẬP THEO SHEET", ("Sheet", "Ô nhập", "Ý nghĩa"), _input_rows(ctx))
    r = _write_table(ws, r + 2, "2. BẢN ĐỒ CÔNG THỨC", ("Sheet", "Ô", "Bằng gì"), _formula_rows(ctx))
    r = _write_table(ws, r + 2, "3. TRÌNH TỰ DÙNG", ("Bước", "Ở đâu", "Làm gì"), _steps(ctx))
    _write_table(ws, r + 2, "4. NGHĨA CỦA TỪNG Ô KIỂM (cổng kiem_bao_gia.py đọc các ô này)", ("Sheet", "Ô", "Phải ra gì"), _check_rows(ctx))
    widths(ws, WIDTHS)
    ws.freeze_panes = "A5"


def _write_table(ws: Worksheet, r: int, heading: str, columns: tuple[str, str, str], rows: list[tuple[str, str, str]]) -> int:
    put(ws, f"A{r}", heading, bold=True, color=ACCENT, border=False, wrap=False)
    r += 1
    header(ws, r, columns)
    for a, b, c in rows:
        r += 1
        put(ws, f"A{r}", a, bold=True)
        put(ws, f"B{r}", b, color=MUTED, size=9)
        put(ws, f"C{r}", c)
        fit_height(ws, r, (a, b, c), WIDTHS)
    return r


def _quote_rows(ctx: BuildContext) -> tuple[str, str]:
    """Địa chỉ bảng tỷ lệ và khối kiểm soát của sheet báo giá (giống nhau ở mọi sheet báo giá)."""
    form = ctx.require_quote_forms()[0]
    ratio = form.ratio_rows
    first, last = min(ratio.values()), max(ratio.values())
    return f"L{first}:L{last}", f"L{form.control_rows['total']}:L{form.control_rows['average']}"


def _check_cells(ctx: BuildContext) -> tuple[str, str]:
    """Ô Kiểm thuế suất và Kiểm đơn giá của DON_GIA, dạng C28 (không ký hiệu $)."""
    vat_check = ctx.check_refs[CHECK_VAT_RATE].split("!")[1].replace("$", "")
    price_check = ctx.check_refs[CHECK_PRICES].split("!")[1].replace("$", "")
    return vat_check, price_check


def _block_price_note(ctx: BuildContext) -> str:
    """Câu thêm cho dự án có đơn giá riêng theo khối hoặc phòng kỹ thuật tính theo tỷ lệ; dự án không khai thì rỗng."""
    spec = ctx.project.unit_price
    parts = [f" Khối '{b.block}' dùng đơn giá riêng ({', '.join(f'{c}_{b.suffix}' for c in ctx.shape.system_codes)}, tổng ở {b.total_code}); đổi thì sửa cả số chốt của khối đó." for b in spec.block_prices]
    if ctx.project.room_rate_codes:
        parts.append(f" {', '.join(ctx.project.room_rate_codes)}: tỷ lệ cộng thêm cho phòng kỹ thuật, tính trên giá trị các dòng cơ điện của chính tầng đó trong từng phương án (0 % = không cộng).")
    return "".join(parts)


def _input_rows(ctx: BuildContext) -> list[tuple[str, str, str]]:
    spec = ctx.project.unit_price
    ratio_range, _control = _quote_rows(ctx)
    pay = ctx.require_payment()
    last_price = PRICE_FIRST_ROW + len(spec.rows) - 1
    e0, e1 = pay.section_e_rows[0], pay.section_e_rows[-1]
    n_sys = len(ctx.shape.system_codes)
    return [
        (SHEET_UNIT_PRICE, f"C{PRICE_FIRST_ROW}:C{last_price} (trừ dòng công thức)",
         "Đơn giá từng hệ và dịch vụ, tham số phương án giảm trừ, thuế VAT (tỷ lệ, định dạng %; kiểm tra nhập 0…VAT_MAX), PKT (phòng kỹ thuật tách gói, 0 = đã gồm trong đơn giá m²), "
         f"SO_LAN_SUA (số lần chỉnh sửa gồm trong giá), MEP_CHOT (số chốt cho tổng {n_sys} hệ; dòng Kiểm so tổng {n_sys} hệ với số này, đổi đơn giá hệ thì đổi cả MEP_CHOT), "
         "VAT_MAX (thuế suất tối đa hợp lệ, mặc định 20 %), DT_CHOT (tổng diện tích sàn đã chốt theo tờ nguồn; ô Kiểm diện tích so với số này). Mọi sheet khác lấy đơn giá từ đây."
         + _block_price_note(ctx)),
        (SHEET_AREA, "Không có ô nền xanh", "Diện tích, khối, nhóm mặt bằng, số căn là dữ liệu dự án nạp từ du_an/<mã>.py; nên sửa ở đó rồi dựng lại file. "
         "Sửa thẳng trên sheet thì tổng phải bằng tham số DT_CHOT của DON_GIA, không thì ô Kiểm diện tích báo LỆCH."),
        (SHEET_QUESTIONS, f"Cột {ANSWER_COL}", "Trả lời của Chủ đầu tư cho từng câu hỏi làm rõ; chỉ là chữ, không vào tiền. Câu trả lời nào đổi phạm vi thì sửa DIEU_KIEN, PHAM_VI và đơn giá tương ứng."),
        (SHEET_AREA_DETAIL, "Cột " + ", ".join(f"Căn tháp {t}" for t in ctx.project.area.tower_names),
         "Số căn từng tháp theo bảng cơ cấu căn hộ; chỉ để đối chiếu, không vào tiền."),
        (_options_label(ctx), f"{ratio_range} và cột E các dòng {TECH_ROOM_MARK}",
         f"Bảng tỷ lệ % diện tích: 1 = tính đủ, 0 = không thuộc phương án{_ratio_formula_text(ctx)}. "
         "Cột E dòng phòng kỹ thuật: số gói (mặc định 1)."),
        (SHEET_PAYMENT, f"P2, P3; cột J và M từng dòng; mục VO; mục E cột L (L{e0}:L{e1}); N{pay.vo_paid_row}; dòng (4) cột H, dòng (6) và (7) cột N; lịch đợt",
         f"P2 = phương án ký hợp đồng (1–{ctx.project.n_options}), P3 = kỳ thanh toán. J = KL thực tế (mặc định = KL HĐ), M = % thực hiện lũy kế từng dòng. "
         f"Mục VO (dòng {pay.vo_rows[0]}–{pay.vo_rows[-1]}): Diễn giải, Đvt, KL HĐ, ĐG, % thực hiện. "
         f"Mục E (dòng {e0}–{e1}, 6 dòng của Bill: khấu trừ vật tư phụ, khấu trừ BHLĐ, thưởng, phạt, hỗ trợ, phí quản lý): nhập số DƯƠNG chưa VAT vào Thành tiền; "
         f"Giá trị thực hiện tự mang dấu (bị trừ âm, thưởng/hỗ trợ dương). Dòng (7) = một ô nhập ≥ 0 'Khấu trừ khác (tiền phạt, tiện ích, …)'. "
         f"N{pay.vo_paid_row} = đã thanh toán cho phần phát sinh và mục E ở các kỳ trước (nguồn của dòng 9). "
         "Lịch đợt: nội dung, loại, % thực hiện tối thiểu, % GTHĐ (có thể có nhiều đợt cùng loại Tạm ứng, dòng (5) cộng tất cả); cột Đã thanh toán thực tế có công thức mặc định, nhập đè khi số đã chi khác."),
        (SHEET_NOTICE, "Không có ô nhập", f"Mọi số lấy từ {SHEET_PAYMENT}; in trang này để ký."),
        (SHEET_ROADMAP, f"{START_CELL}, cột G, cột H, {HOLIDAY_RANGE}" + _roadmap_staffing_cells(ctx),
         f"Ngày bắt đầu; số ngày làm việc từng bước (nhập tay, đè số tính từ nhân lực); bước đứng trước; cột {HOLIDAYS_COL}: ngày nghỉ lễ, Tết (tối đa 20, để trống = chưa trừ lễ)."
         + _roadmap_staffing_inputs_text(ctx)),
        (SHEET_COORDINATION, "Bảng 2: ngày họp đầu tiên, chu kỳ họp, số vòng (cột C); các dòng trống cột B, C, E",
         f"Ngày họp đầu mặc định = ngày bắt đầu {SHEET_ROADMAP}; chu kỳ và số vòng để trống (Chờ chốt) tới khi chốt; "
         f"ngày vòng k = WORKDAY(ngày đầu, (k − 1) × chu kỳ, ngày lễ {SHEET_ROADMAP}). Bảng 1 và Bảng 3 là chữ trích sổ tay (Bảng 53, 54), không nhập."),
    ]


def _formula_rows(ctx: BuildContext) -> list[tuple[str, str, str]]:
    _ratio, control = _quote_rows(ctx)
    form = ctx.require_quote_forms()[0]
    pay = ctx.require_payment()
    c = form.control_rows
    vat_check, price_check = _check_cells(ctx)
    e0, e1 = pay.section_e_rows[0], pay.section_e_rows[-1]
    n_opt = number_word(ctx.project.n_options)
    detail = AreaDetailColumns(len(ctx.project.area.tower_names), len(ctx.project.area_detail.system_columns))
    return [
        (SHEET_UNIT_PRICE, f"Dòng MEP, dòng Kiểm, {vat_check}, {price_check}",
         f"MEP = SUM {number_word(len(ctx.shape.system_codes))} hệ cơ điện; Kiểm = ROUND(công thức kiểm của dự án, 0). {vat_check} Kiểm thuế suất = IF(VAT < 0 hoặc > VAT_MAX, 'LỆCH: thuế suất ngoài 0–20 %', "
         f"IF(VAT = 0, 'Chờ chốt: thuế suất đang 0 %', 'Hợp lệ')). {price_check} Kiểm đơn giá = LỆCH khi một đơn giá bắt buộc ({', '.join(ctx.shape.required_codes)}) trống hoặc ≤ 0, tham số nào âm hay là chữ, hệ số ngoài 0–100 %."),
        (SHEET_AREA, "TỔNG CỘNG, bảng theo khối", "TỔNG CỘNG = SUM từng cột; Số tầng = COUNTIF theo Khối; Số mặt bằng = SUMPRODUCT(1/COUNTIFS); diện tích = SUMIF theo Khối."),
        (SHEET_AREA_DETAIL, f"{detail.prices[0]}–{detail.row_total}, bảng khối, bảng nhóm",
         f"{detail.prices[0]}–{detail.prices[-1]} = m² sàn × đơn giá DON_GIA; cột cộng cơ điện = SUM các hệ; cộng tầng = KT + KC + cơ điện; bảng khối và nhóm = SUMIF."),
        (_breakdown_label(ctx), "F, G, H, tổng", "F = diện tích DIEN_TICH (hoặc số gói DON_GIA); G = đơn giá DON_GIA; H = F × G; CỘNG TRƯỚC THUẾ = tổng H; Thuế = CỘNG × VAT; TỔNG = CỘNG + Thuế."),
        (_options_label(ctx), f"A, E, F, G, H, {control}, cột I dòng THUẾ GTGT",
         f"E = diện tích DIEN_TICH (khối tháp: SUMIF theo nhóm mặt bằng); F = đơn giá DON_GIA; G = trỏ về bảng tỷ lệ; H = E × F × G; "
         f"A = COUNTIF các dòng có G ≠ 0 trong khối; dòng mục = SUBTOTAL(9); TỔNG = SUBTOTAL(9) cả bảng; tiêu đề nhóm tầng tháp lấy số tầng, số căn bằng COUNTIF/SUMIF từ DIEN_TICH. "
         f"Khối kiểm soát: L{c['total']} tổng form, L{c['breakdown']} tổng diễn giải, L{c['techroom']} = SUMIF các dòng {TECH_ROOM_MARK}, "
         f"L{c['diff']} = ROUND(L{c['total']} − L{c['breakdown']} − L{c['techroom']}, 0), L{c['average']} bình quân đ/m². "
         f"Cột GHI CHÚ của dòng THUẾ GTGT = chữ của {SHEET_UNIT_PRICE}!{vat_check} khi không 'Hợp lệ' (thuế sai hoặc chưa chốt hiện ngay trên tờ gửi)."),
        (SHEET_SUMMARY, f"{_option_cols_label(ctx)}, CỘNG, Kiểm", f"{_option_cols_label(ctx)} = SUMIF theo STT trong DIEN_GIAI_OPx; dòng phòng kỹ thuật = ô L phòng kỹ thuật của sheet Option; "
         "CỘNG TRƯỚC THUẾ = SUM; Thuế = CỘNG × VAT (ghi chú cạnh dòng thuế = chữ Kiểm thuế suất của DON_GIA); Kiểm chéo = ROUND(CỘNG − phòng kỹ thuật − CỘNG của DIEN_GIAI, 0); "
         f"dòng 'Kiểm đơn giá DON_GIA' = {SHEET_UNIT_PRICE}!{price_check}; Chênh với form = ROUND(tổng form − CỘNG, 0)."),
        (SHEET_PAYMENT, "Dòng hạng mục, mục E, (1)–(10), lịch đợt",
         f"Dòng hạng mục = CHOOSE(P2, {n_opt} sheet Option): Diễn giải, Đvt, KL HĐ = số lượng × % diện tích, ĐG; Thành tiền = KL HĐ × ĐG; Giá trị thực hiện = KL thực tế × ĐG × %. "
         f"Mục E (dòng {e0}–{e1}): Giá trị thực hiện = −Thành tiền (bị trừ) hoặc +Thành tiền (thưởng, hỗ trợ). "
         f"Tổng gói thầu chưa VAT (L{pay.total_row}) = SUBTOTAL(9) dòng báo giá và VO + mục E có dấu (L{pay.e_total_row}); GT (dòng 1) = tổng gồm VAT; "
         f"GT gốc (L{pay.base_contract_row}) = phần báo giá × (1 + VAT); phần phát sinh gồm VAT ở dòng {pay.vo_contract_row}; mục E gồm VAT ở dòng {pay.e_contract_row}. "
         f"% thực hiện phần báo giá = {pay.progress_cell} = giá trị thực hiện các dòng báo giá ÷ tổng các dòng báo giá — mọi điều kiện mốc dùng ô này, không dùng % chung. "
         f"(3) = ROUND(GT gốc × SUMPRODUCT(đợt loại Thanh toán, đợt ≤ kỳ, {pay.progress_cell} + 0,000001 ≥ mốc), 0) + ROUND(VO thực hiện gồm VAT, 0) + ROUND(mục E gồm VAT, 0); "
         "(5) = ROUND(GT gốc × Σ đợt Tạm ứng ≤ kỳ, 0); (7) = ô nhập ≥ 0; (8) = (3) + (5) − (6) − (7); "
         f"(9) = SUM cột Đã thanh toán thực tế + N{pay.vo_paid_row}; (10) = (8) − (9). "
         "Lịch đợt: Giá trị đợt = ROUND(GT gốc × % GTHĐ, 0); Đã thanh toán thực tế mặc định = IF(đợt < kỳ và đã đạt mốc theo % phần báo giá, giá trị đợt, 0); "
         "Trạng thái báo Chưa đạt mốc / Đã qua / Kỳ này / Chưa đến."),
        (SHEET_NOTICE, "G10:G12, G14:G23, A24, B23",
         f"Mục A dòng 1 (ô G10) = hợp đồng gốc gồm VAT ({SHEET_PAYMENT}!L{pay.base_contract_row}); mục A dòng 2 (G11) = phát sinh gồm VAT + mục E gồm VAT "
         f"({SHEET_PAYMENT}!L{pay.vo_contract_row} + {SHEET_PAYMENT}!L{pay.e_contract_row}); mục A dòng 3 (G12) = G10 + G11; mục B dòng 1–10 (G14:G23) = dòng (1)–(10) của {SHEET_PAYMENT}. "
         f"Ô A24 'Ghi chú:' là công thức nối nguyên văn chữ của Kiểm 1, 2, 4, 5, 6 ({SHEET_PAYMENT}), Kiểm thuế suất ({SHEET_UNIT_PRICE}!{vat_check}), Kiểm đơn giá, Kiểm diện tích và Kiểm đầu vào của {n_opt} sheet Option khi có ô không ổn "
         "— tờ gửi đi tự mang cảnh báo, kể cả 'Chờ chốt: thuế suất đang 0 %'; nhãn dòng 10 (B23) thêm câu 'số âm: đã thanh toán vượt…' khi G23 < 0. Ô kiểm K12 = ROUND(G12 − tổng gồm VAT, 0)."),
        (SHEET_PAYMENT, "Quy ước kỳ", "% thực hiện (cột M) là LŨY KẾ đến kỳ này, không nhỏ hơn kỳ trước; file không lưu lịch sử từng kỳ — mỗi kỳ lưu một bản file. "
         "Cột Đã thanh toán thực tế mặc định tính lại theo % hiện tại nên số đã chi thật khác thì phải nhập đè; đã chi cho đợt chưa đạt mốc thì Kiểm 5 báo vượt là đúng."),
        (SHEET_PAYMENT, "Giữ như Bill", "Hai điểm đã đối chiếu file Bill gốc và GIỮ NGUYÊN: nhãn dòng (5) 'Tạm ứng GTHĐ' đúng như tờ thông báo của Bill "
         "(bảng chi tiết của Bill ghi 'Thanh toán đợt 2' là riêng kỳ đó); dòng (9) là TỔNG đã thanh toán thực tế đến các kỳ trước (Bill gõ =N133 cho riêng kỳ 2). "
         "Mục E 6 dòng và dòng (7) một ô nhập cũng theo đúng Bill."),
        (_options_label(ctx), "Khác mẫu mẫu chuẩn", "Form có thêm 2 dòng THUẾ GTGT và TỔNG (ĐÃ BAO GỒM VAT) dưới TỔNG (CHƯA BAO GỒM VAT) theo yêu cầu chủ dự án 22/12/2026 "
         "'VAT cũng phải nhập và vào công thức'; thuế suất lấy từ ô VAT của DON_GIA."),
        (SHEET_ROADMAP, "D, F, I, J, Cộng" + _roadmap_staffing_formula_cells(ctx),
         f"D = diện tích hoặc số gói; F = CHOOSE({SHEET_PAYMENT}!P2, giá trị mục trên sheet Option); I = ngày bắt đầu hoặc WORKDAY(kết thúc bước trước, 1, lễ); "
         + _roadmap_days_text(ctx) + "Cộng F = SUM; ngày kết thúc chung = MAX(J)."),
        (SHEET_SCOPE, "C, D, dòng Cộng", "C, D = SUM diện tích, số căn các tầng của khu vực từ DIEN_TICH; dòng Cộng so với DIEN_TICH ra Khớp/LỆCH."),
        (SHEET_COMPARE, "Bảng 1, 3", "Tiền từng hạng mục = SUMIF hoặc dòng mục của sheet báo giá; chênh = phương án sau trừ phương án trước. Lời giải trình khai ở Project.comparison."),
        (SHEET_CONDITIONS, "Điều 7, 10", "Công thức ghép chữ: số lần chỉnh sửa và VAT lấy từ DON_GIA, tỷ lệ các đợt lấy từ lịch đợt THANH_TOAN."),
    ]


def _roadmap_layout(ctx: BuildContext) -> StaffingLayout | None:
    return staffing_layout(ctx.project.roadmap)


def _roadmap_staffing_cells(ctx: BuildContext) -> str:
    """Địa chỉ các ô nhập của bảng NHÂN LỰC (rỗng khi dự án chưa khai bảng)."""
    lay = _roadmap_layout(ctx)
    if lay is None:
        return ""
    return (f"; bảng NHÂN LỰC: D{lay.first_code_row}:D{lay.last_code_row} (năng suất), E{lay.first_code_row}:E{lay.last_code_row} (số người), "
            f"D{lay.repeat_row} (hệ số lặp), D{lay.riser_row} (ngày công trục đứng)")


def _roadmap_staffing_inputs_text(ctx: BuildContext) -> str:
    if _roadmap_layout(ctx) is None:
        return ""
    return (" Bảng NHÂN LỰC (mặc định để trống): năng suất (m² sàn mỗi người mỗi ngày) và số người từng bộ môn (KT, KC, từng hệ cơ điện, XD = xung đột + combine); "
            "hệ số lặp tầng điển hình (0–1) và ngày công cho một gói trục đứng. Danh sách bộ môn lấy từ dữ liệu dự án. "
            "scripts/xep_lich.py --tu-excel đọc đúng các ô này (cùng ngày bắt đầu và ngày nghỉ lễ) để xếp lịch chi tiết.")


def _roadmap_staffing_formula_cells(ctx: BuildContext) -> str:
    return f", {COL_COMPUTED}, {COL_USED}, {COL_SOURCE}" if _roadmap_layout(ctx) else ""


def _roadmap_days_text(ctx: BuildContext) -> str:
    if _roadmap_layout(ctx) is None:
        return "J = WORKDAY(I, số ngày − 1, lễ); "
    return (f"{COL_COMPUTED} = số ngày tính từ nhân lực: bước theo m² = MAX của từng bộ môn trong bước ROUNDUP(D ÷ (năng suất × số người), 0) — các bộ môn của bước làm song song nên lấy số lớn nhất; "
            "bước trục đứng = ROUNDUP(D × ngày công một gói ÷ số người XD, 0); thiếu hay sai một ô nhân lực cần cho bước, kết quả bằng 0 hoặc quá 36.500 ngày thì ô này để trống (không ra 0, không ra lỗi); "
            f"{COL_USED} = số ngày đang dùng = cột {COL_MANUAL} (nhập tay) nếu có, không thì cột {COL_COMPUTED}; {COL_SOURCE} ghi nguồn (nhập tay / tính từ nhân lực / chưa có số ngày); "
            f"J = WORKDAY(I, số ngày đang dùng ({COL_USED}) − 1, lễ); Cộng cột {COL_MANUAL} và cột {COL_USED} = SUM số ngày đang dùng. ")


def _roadmap_staffing_check_rows(ctx: BuildContext) -> list[tuple[str, str, str]]:
    lay = _roadmap_layout(ctx)
    if lay is None:
        return []
    return [(SHEET_ROADMAP, f"F{lay.check_row} (Kiểm nhân lực)",
             "Hợp lệ khi mọi ô nhân lực đã nhập đều đúng; LỆCH khi năng suất hay số người ≤ 0 hoặc là chữ, số người không nguyên, hệ số lặp ngoài 0–1, ngày công trục đứng âm. "
             "Ô để trống không sai (chưa nhập). Dòng KIỂM ĐẦU VÀO của TONG_HOP gom ô này ('LO_TRINH nhân lực'); nhân lực chỉ đổi lịch, không đổi tổng tiền.")]


def _steps(ctx: BuildContext) -> list[tuple[str, str, str]]:
    ratio_range, _control = _quote_rows(ctx)
    return [
        ("1", SHEET_UNIT_PRICE, "Nhập đơn giá, tham số, VAT (dạng tỷ lệ, ví dụ 8 %), PKT, SO_LAN_SUA. Dòng Kiểm phải = 0; Kiểm thuế suất và Kiểm đơn giá phải 'Hợp lệ' "
         "(thuế 0 % ra 'Chờ chốt' — chưa gửi được)."),
        ("2", f"{SHEET_PAYMENT} P2, P3", f"Chọn phương án ký hợp đồng và kỳ thanh toán. Ở {_options_label(ctx)}, bảng {ratio_range} quyết định dòng nào thuộc phương án."),
        ("3", f"{SHEET_PAYMENT} cột M, J", "Nhập % thực hiện LŨY KẾ đến kỳ này (không nhỏ hơn kỳ trước; 0–100 %) và KL thực tế nếu khác KL HĐ từng dòng; "
         "nhập VO khi được duyệt; nhập mục E (khấu trừ VT, BHLĐ, thưởng, phạt, hỗ trợ, phí quản lý — số dương chưa VAT) và khấu trừ khác ở ô (7) nếu có; "
         "kiểm cột Đã thanh toán thực tế và nhập đè theo số đã chi."),
        ("4", SHEET_NOTICE, "Đọc mục B dòng 10 (ô G23) đề nghị thanh toán kỳ này; mục A dòng 1–3 (G10:G12) là giá trị hợp đồng ban đầu, điều chỉnh, sau điều chỉnh; "
         "ô A24 'Ghi chú:' có chữ cảnh báo (kể cả thuế chưa chốt) thì chưa gửi."),
        ("5", "scripts/", "Chạy tinh_lai.ps1 -Luu (Excel tính lại) rồi kiem_bao_gia.py: G1–G6 XANH, KẾT QUẢ: ĐẠT. Kiểm 2 báo chưa đạt thì dòng (3) tự loại đợt chưa đạt mốc."),
        ("6", "scripts/xuat_ban_gui.py", "FILE NÀY LÀ BẢN NỘI BỘ (có đơn giá và tên hợp đồng khác). Gửi Chủ đầu tư thì chạy xuat_ban_gui.py để ra bản gửi: "
         f"chỉ {number_word(ctx.project.n_options)} sheet Option, phạm vi, câu hỏi làm rõ, điều kiện; chỉ giá trị; script từ chối khi thuế chưa chốt hay còn chữ nội bộ."),
    ]


def _check_rows(ctx: BuildContext) -> list[tuple[str, str, str]]:
    form = ctx.require_quote_forms()[0]
    c = form.control_rows
    vat_check, price_check = _check_cells(ctx)
    return [
        (SHEET_UNIT_PRICE, "Dòng Kiểm dưới bảng", "Cộng các hệ cơ điện (MEP) trừ số đã chốt (MEP_CHOT): phải = 0; đổi đơn giá hệ thì sửa MEP_CHOT theo số mới đã chốt."),
        (SHEET_UNIT_PRICE, vat_check, "Kiểm thuế suất: 'Hợp lệ' khi 0 < VAT ≤ VAT_MAX; 'Chờ chốt: thuế suất đang 0 %' khi chưa nhập (không đỏ cổng, nhưng hiện ở Option, TONG_HOP, THONG_BAO_TT); "
         "'LỆCH: thuế suất ngoài 0–20 %' khi gõ 1, 10 hay số âm (dán/COM lọt kiểm tra nhập) — cổng G3 đỏ."),
        (SHEET_UNIT_PRICE, price_check, "Kiểm đơn giá: 'Hợp lệ'; 'LỆCH…' khi KT, KC hay một hệ cơ điện trống/0, tham số nào âm hay là chữ, hệ số ngoài 0–100 % — "
         "tổng tụt im lặng không còn: cổng G3 đỏ, TONG_HOP hiện dòng kiểm."),
        (SHEET_SUMMARY, INPUT_CHECK_ROW_LABEL, f"MỘT CHỖ cho cả file: 'Hợp lệ' khi mọi ô Kiểm đầu vào của DON_GIA, DIEN_TICH, {number_word(ctx.project.n_options)} sheet Option, THANH_TOAN, LO_TRINH, "
         "KE_HOACH_PHOI_HOP đều ổn; không thì 'LỆCH: ô nhập sai ở …' kèm tên sheet. Gồm cả Kiểm 1 (lịch đợt đủ 100 %) và Kiểm 5 (đã chi vượt). Thuế còn 0 % thì dòng này ghi 'Chờ chốt'. Dòng 'ĐÃ ĐỔI' ngay dưới liệt kê đơn giá khác lúc lập file để soát gõ nhầm."),
        (SHEET_AREA, "Dòng Kiểm diện tích", "'Hợp lệ' khi mỗi tầng là số dương, ba diện tích thành phần cộng bằng m² sàn, số căn không âm, TỔNG CỘNG = DT_CHOT; không thì LỆCH."),
        (SHEET_SUMMARY, "Kiểm chéo với sheet DIEN_GIAI_OP; Chênh với bảng diễn giải; Kiểm đơn giá DON_GIA",
         f"Hai dòng số phải = 0 ở {number_word(ctx.project.n_options)} cột: tổng hợp, bảng diễn giải và form báo giá cùng một số; dòng Kiểm đơn giá phải 'Hợp lệ'."),
        (_options_label(ctx), f"L{c['diff']}; cột I dòng THUẾ GTGT", "Chênh lệch form so với (bảng diễn giải + phòng kỹ thuật): 0 = khớp; khác 0 khi có người sửa tay trên sheet. "
         "Ghi chú dòng thuế trống khi thuế suất hợp lệ."),
        (SHEET_AREA_DETAIL, "Hai ô Kiểm dưới TỔNG CỘNG", f"Tổng bảng chi tiết trừ CỘNG TRƯỚC THUẾ của Option {ctx.project.reference_number} = 0; tổng số căn trừ số căn DIEN_TICH = 0."),
        (SHEET_PAYMENT, "Kiểm 1", "Tổng % GTHĐ các đợt = 100 % → Đủ 100 %; khác → báo chưa đủ 100 % (cổng G3 đỏ)."),
        (SHEET_PAYMENT, "Kiểm 2", "% thực hiện phần báo giá ≥ % thực hiện tối thiểu của đợt bằng kỳ → Đạt điều kiện thanh toán; không thì báo chưa đạt (chỉ báo, dòng (3) đã tự loại đợt đó)."),
        (SHEET_PAYMENT, "Kiểm 3", "Tổng các dòng báo giá (không gồm VO) trừ TỔNG chưa VAT của sheet Option đã chọn: phải = 0."),
        (SHEET_PAYMENT, "Kiểm 4", "Tổng giá trị các đợt trừ giá trị hợp đồng gốc gồm VAT: phải = 0 (khác 0 khi lịch đợt chưa đủ 100 %)."),
        (SHEET_PAYMENT, "Kiểm 5", "Dòng (9) đã thanh toán các kỳ trước không được vượt dòng (8): ghi Hợp lệ; vượt thì ghi số tiền vượt và cổng G3 đỏ "
         "(xảy ra khi đã chi cho đợt mà % thực hiện lũy kế hiện tại chưa đạt mốc, hoặc nhập đè sai)."),
        (SHEET_PAYMENT, "Kiểm 7", "Số dòng có KL thực tế (cột J) khác KL hợp đồng và giá trị thực hiện chênh theo. Không phải lỗi, nhưng hiện chú ý ở đây, "
         "ở dòng ĐÃ ĐỔI của TONG_HOP và ở ghi chú THONG_BAO_TT để soát gõ nhầm độ lớn."),
        (SHEET_PAYMENT, "Kiểm 6", "Mọi ô nhập của sheet: % thực hiện, mốc và tỷ lệ đợt trong 0–100 %; khối lượng, đơn giá, số tiền là số không âm; loại đợt và số kỳ đúng. "
         "Dán số hay ghi qua COM lọt kiểm tra nhập (M = 2 → 200 %, KL VO = −5, mốc đợt 150 %) thì báo LỆCH và cổng G3 đỏ."),
        (SHEET_NOTICE, "Ô Kiểm K12 ngoài vùng in; ô Ghi chú A24", "K12: mục A dòng 3 (G12) trừ Tổng giá trị gói thầu gồm VAT của THANH_TOAN: phải = 0. "
         "A24 chỉ còn 'Ghi chú:' khi Kiểm 1, 2, 4, 5, 6 và Kiểm thuế suất đều ổn; có cảnh báo (kể cả thuế chưa chốt) thì chữ của ô Kiểm hiện ngay trên tờ gửi đi."),
        (SHEET_ROADMAP, "Dòng Kiểm dưới Cộng", "Cộng giá trị các gói việc trừ tổng các dòng báo giá ở THANH_TOAN: phải = 0."),
        *_roadmap_staffing_check_rows(ctx),
        (SHEET_SCOPE, "Dòng Cộng, cột E", "Phải ghi Khớp sheet DIEN_TICH; LỆCH làm cổng G3 đỏ."),
        ("kiem_bao_gia.py", "G1–G6", "G1 không ô lỗi; G2 mọi ô cạnh nhãn phải = 0 đều 0; G3 không có ô báo lệch, chưa đủ 100 % hay đã thanh toán vượt; G4 đã được Excel tính lại; "
         f"G5 không có số gõ sẵn ngoài ô nhập ở các sheet tính toán (tỷ lệ {RATIO_SERVICES}/{RATIO_TECH_ROOM} và các hằng khác đều nằm trong ô nhập); G6 mọi ô nền ô nhập đã khai loại trong sheet ẩn O_NHAP."),
        ("kiem_nhap_sai.py", "Mọi ô nhập số", "Máy đặt lần lượt giá trị sai (âm, 0, quá 100 %, chữ, trống) vào từng ô nhập, không lưu; ô nào sai mà không ô Kiểm nào báo thì cổng đỏ."),
    ]
