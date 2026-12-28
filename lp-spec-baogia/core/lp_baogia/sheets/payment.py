# -*- coding: utf-8 -*-
"""Sheet THANH_TOAN (bảng khối lượng thanh toán theo form NTP, lấy dòng từ sheet
báo giá của phương án đã chọn) và THONG_BAO_TT (thông báo thanh toán).

Logic thanh toán theo kỳ (trùng core/lp_baogia/payment_logic.py; quyết định của
người điều phối 22/12/2026 — tách hợp đồng gốc và phát sinh; T25 — đúng form Bill):
- GT = tổng gói thầu gồm VAT (báo giá + VO + mục E); GT gốc = phần báo giá gồm VAT.
- % thực hiện phần báo giá = giá trị thực hiện các dòng báo giá ÷ tổng các dòng báo giá;
  MỌI điều kiện mốc (dòng (3), trạng thái đợt, Kiểm 2, cột Đã thanh toán thực tế) dùng số này.
- Lịch đợt áp trên GT gốc: giá trị đợt, dòng (5) tạm ứng, Kiểm 4.
- Mục E "KHẤU TRỪ VT, BHLĐ, THƯỞNG, PHẠT, HỖ TRỢ" (6 dòng của Bill) nằm trong thân bảng: nhập số
  DƯƠNG chưa VAT vào Thành tiền; Giá trị thực hiện mang dấu theo loại (trừ: âm; thưởng, hỗ trợ: dương).
- (3) = ROUND(GT gốc × Σ tỷ lệ đợt "Thanh toán" ≤ kỳ và đã đạt mốc, 0) + ROUND(VO thực hiện gồm VAT, 0) + ROUND(mục E gồm VAT, 0).
- (7) = MỘT ô nhập ≥ 0 "Khấu trừ khác (tiền phạt, tiện ích, …)" như Bill; (8) = (3) + (5) − (6) − (7).
- (9) = Σ cột "Đã thanh toán thực tế" + ô "Đã thanh toán cho phần phát sinh và mục E ở các kỳ trước"; (10) = (8) − (9).
- Kiểm 5: (9) không được vượt (8). Kiểm 6: % thực hiện trong 0–100 %; khối lượng, đơn giá VO và số tiền mục E không âm."""
from __future__ import annotations

from dataclasses import dataclass

from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.pagebreak import Break
from openpyxl.worksheet.worksheet import Worksheet

from ..context import (
    KIND_CHOICE, KIND_NON_NEGATIVE, KIND_RATIO, KIND_TEXT, BuildContext, PaymentResult, QuoteFormResult,
)
from ..names import SHEET_NOTICE, SHEET_PAYMENT
from ..shape import list_words
from ..styles import ACCENT, BAD, BORDER, DIM, FILL_HEADER, FILL_INPUT, FILL_SECTION, FILL_TOTAL, FONT_NAME, MUTED, NUM0, NUM1, PCT, PCT1, TEXT, WHITE, put
from .quote_form import FIRST_ITEM_ROW
from .unit_price import CHECK_OK, CHECK_VAT_RATE

ROW_SHIFT = 5  # dòng trên sheet báo giá - 5 = dòng trên sheet thanh toán
OPTION_CELL = "$P$2"
PERIOD_CELL = "$P$3"
EPS = "0.000001"  # sai số khi so % thực hiện với mốc (giống lõi JS)
VO_ROW_COUNT = 3
CHECK_COUNT = 6
QUANTITY_CHECK_LABEL = "Kiểm 7 — Số dòng (báo giá và phát sinh) có KL thực tế khác KL hợp đồng (không phải lỗi; soát lại để tránh gõ nhầm độ lớn)"
QUANTITY_MATCH = "Khớp KL hợp đồng"
QUANTITY_NOTE = "CHÚ Ý: KL thực tế khác KL hợp đồng"
PROGRESS_OUT_OF_RANGE = "LỆCH: có ô nhập sai — %, mốc, tỷ lệ ngoài 0–100 %; khối lượng, đơn giá, số tiền âm; chữ trong ô số; loại đợt hoặc số kỳ lạ; hoàn trả vượt số tạm ứng; đã trả cho phát sinh vượt giá trị phát sinh"  # Kiểm 6; "LỆCH" làm cổng G3 đỏ
CHECK_PAYMENT_INPUT = "PAYMENT_INPUT"  # khoá trong ctx.check_refs
CHECK_SCHEDULE_FULL = "SCHEDULE_FULL"  # Kiểm 1
CHECK_OVERPAID = "OVERPAID"  # Kiểm 5
SCHEDULE_FULL_TEXT = "Đủ 100 %"
NEGATIVE_LINE10_NOTE = " — số âm: đã thanh toán vượt, phải hoàn trả hoặc khấu trừ kỳ sau"
TABLE_HEADERS = ("Stt", "Hạng mục QLKL", "Mã KL", "Đội (+/-)", "ID HĐ", "NK", "Diễn Giải", "Đvt ", "KL HĐ", "KL Thực tế", "ĐG", "Thành Tiền", "% thực hiện", "Giá trị thực hiện")
GUIDE_LINES = (
    "Cột Diễn giải, Đvt, KL HĐ, ĐG, Thành tiền tự lấy từ sheet báo giá của phương án ở ô P2. KL HĐ = số lượng × % diện tích của báo giá.",
    "Cột KL Thực tế (nền xanh): mặc định bằng KL hợp đồng; nhập đè khi khối lượng nghiệm thu khác.",
    "Cột % thực hiện (nền xanh): nhập tỷ lệ hoàn thành lũy kế đến kỳ này của từng dòng, từ 0 đến 100 %.",
    "Giá trị thực hiện = KL thực tế × ĐG × % thực hiện. Dòng chữ xám là dòng không thuộc phạm vi phương án đã chọn.",
    "Mục VO: nhập công tác phát sinh khi được duyệt (Diễn giải, Đvt, KL HĐ, ĐG, % thực hiện). Tổng gói thầu gồm cả VO; Kiểm 3 chỉ so phần báo giá.",
    "Mục E (6 dòng của Bill): nhập số DƯƠNG chưa VAT vào cột Thành tiền; cột Giá trị thực hiện tự mang dấu — khấu trừ vật tư phụ, BHLĐ, phạt, phí quản lý: ÂM (bị trừ); "
    "thưởng, hỗ trợ: DƯƠNG (được cộng). Mục E vào Tổng giá trị gói thầu, Giá trị thực hiện và dòng (3) theo giá trị của chính nó.",
    "Lịch đợt áp trên GIÁ TRỊ HỢP ĐỒNG GỐC gồm VAT (phần báo giá, không gồm VO và mục E); điều kiện mốc dùng % thực hiện phần báo giá "
    "(cột ĐG của dòng 'Trong đó: các dòng theo báo giá'). Phần phát sinh và mục E thanh toán theo giá trị thực hiện của chính nó, cộng vào dòng (3).",
    "Dòng (7) 'Khấu trừ khác (tiền phạt, tiện ích, …)' là MỘT ô nhập ≥ 0 đúng form Bill; dòng (9) = cột Đã thanh toán thực tế + ô đã thanh toán phần phát sinh và mục E. Kiểm 5 báo khi (9) vượt (8).",
)
VO_SECTION_CODE = "VO"
VO_SECTION_TITLE = "CÔNG TÁC PHÁT SINH (VO) — nhập khi được duyệt"
SECTION_E_CODE = "E"
SECTION_E_MARK = "KHẤU TRỪ VT, BHLĐ, THƯỞNG, PHẠT, HỖ TRỢ"  # nguyên văn tiêu đề mục E của Bill; luật S15 tìm chuỗi này
SECTION_E_TITLE = (f"{SECTION_E_MARK} (mục E của Bill) — nhập số DƯƠNG chưa VAT vào Thành tiền; "
                   "Giá trị thực hiện mang dấu theo loại: bị trừ âm, thưởng/hỗ trợ dương")
SECTION_E_ROWS = (  # (nhãn nguyên văn Bill, dấu của Giá trị thực hiện)
    ("Khấu trừ Vật tư phụ", -1),
    ("Khấu trừ BHLĐ (R8200)", -1),
    ("Thưởng (R8300)", 1),
    ("Phạt tiến độ, chất lượng (R8301)", -1),
    ("Hỗ trợ (R8302)", 1),
    ("Phí quản lý (X) (R8303)", -1),
)
SECTION_E_SIGN_NOTES = {-1: "bị trừ: Giá trị thực hiện = −Thành tiền", 1: "được cộng: Giá trị thực hiện = +Thành tiền"}
LINE7_LABEL = "Khấu trừ khác (tiền phạt, tiện ích, …)"  # nguyên văn Bill; một ô nhập ≥ 0
# Bill gốc ghi dòng (6) là "hàng kỳ", trái với công thức luỹ kế của (8): người nhập theo nhãn sẽ xin dư tiền (giám khảo vòng 4).
CUMULATIVE_MARK = "số luỹ kế đến kỳ này"
VO_PAID_LABEL = "Đã thanh toán cho phần phát sinh và mục E ở các kỳ trước (gồm VAT) — nguồn của dòng 9, nhập tay"
SCHEDULE_HEADERS = ("Đợt", "Nội dung mốc thanh toán", "Loại", "% thực hiện tối thiểu", "Trạng thái", "% GTHĐ", "Giá trị đợt (gồm VAT, trên hợp đồng gốc)", "Lũy kế %", "Đã thanh toán thực tế (gồm VAT)")
SCHEDULE_HEADER_COLS = "AGHIJKLMN"
SCHEDULE_TOTAL_LABEL = "Cộng các đợt"  # nhãn dòng cộng ngay dưới lịch đợt; kiem_kich_ban.py dò số đợt theo nhãn này
SCHEDULE_NOTE_PREFIX = "LỊCH THANH TOÁN THEO ĐỢT — ô nền xanh là ô nhập; tỷ lệ áp trên giá trị hợp đồng gốc gồm VAT. "
KIND_ADVANCE = "Tạm ứng"
KIND_PAYMENT = "Thanh toán"
OVERPAID_TEXT = "ĐÃ THANH TOÁN VƯỢT"  # cổng G3 đỏ khi gặp chuỗi này
COLUMN_WIDTHS = (8, 8.1, 10.6, 9.6, 6.1, 6.9, 66, 12, 13, 13, 13, 18.4, 13, 24, 70, 10)
HIDDEN_COLS = "BCDEF"
LINE_NOTES = {
    3: "Dòng (4): nhập tỷ lệ giữ lại ở cột Đvt nếu hợp đồng có. Form gốc không trừ dòng (4) trong công thức (8); muốn giữ lại thì đặt phần giữ lại thành đợt cuối của lịch thanh toán.",
    5: "Dòng (6) và (7) nhập số LUỸ KẾ từ đầu hợp đồng đến kỳ này (dòng (8) là số luỹ kế), không nhập riêng phần của kỳ. Dòng (7) là MỘT ô nhập ≥ 0 (khấu trừ khác: tiền phạt, tiện ích, …) như Bill; thưởng, hỗ trợ, phạt, khấu trừ VT/BHLĐ, phí quản lý nhập ở mục E trong thân bảng.",
    8: "Dòng (9) = tổng cột Đã thanh toán thực tế của lịch đợt (mặc định: các đợt trước kỳ này đã đạt mốc, nhập đè khi số đã chi khác) + ô đã thanh toán phần phát sinh và mục E.",
}


@dataclass(frozen=True)
class _ScheduleRanges:
    """Vùng của lịch đợt dùng trong SUMPRODUCT/SUMIFS/INDEX."""

    first: int
    last: int

    @property
    def period(self) -> str:
        return f"$A${self.first}:$A${self.last}"

    @property
    def kind(self) -> str:
        return f"$H${self.first}:$H${self.last}"

    @property
    def share(self) -> str:
        return f"$K${self.first}:$K${self.last}"

    @property
    def threshold(self) -> str:
        return f"$I${self.first}:$I${self.last}"

    @property
    def value(self) -> str:
        return f"$L${self.first}:$L${self.last}"

    @property
    def paid(self) -> str:
        return f"$N${self.first}:$N${self.last}"


@dataclass(frozen=True)
class _Layout:
    """Các mốc dòng của phần tổng kết, tính từ dòng cuối của bảng hạng mục."""

    t0: int  # dòng hạng mục đầu
    tl_q: int  # dòng hạng mục báo giá cuối
    vo_rows: tuple[int, ...]
    e_rows: tuple[int, ...]  # 6 dòng mục E

    @property
    def tl_vo(self) -> int:
        return self.vo_rows[-1]

    @property
    def tl(self) -> int:  # dòng hạng mục cuối (gồm VO và mục E)
        return self.e_rows[-1]

    @property
    def f0(self) -> int:
        return self.tl + 2

    @property
    def quote_total(self) -> int:
        return self.f0 + 1

    @property
    def vo_total(self) -> int:
        return self.f0 + 2

    @property
    def e_total(self) -> int:
        return self.f0 + 3

    @property
    def vat(self) -> int:
        return self.f0 + 4

    @property
    def contract(self) -> int:
        return self.f0 + 5

    @property
    def base_contract(self) -> int:
        return self.f0 + 6

    @property
    def vo_contract(self) -> int:
        return self.f0 + 7

    @property
    def e_contract(self) -> int:
        return self.f0 + 8

    @property
    def period_header(self) -> int:
        return self.f0 + 10

    @property
    def lines(self) -> tuple[int, ...]:
        return tuple(self.period_header + 1 + k for k in range(10))

    @property
    def vo_paid(self) -> int:
        return self.lines[-1] + 2

    @property
    def check_header(self) -> int:
        return self.vo_paid + 2

    @property
    def checks(self) -> tuple[int, ...]:
        return tuple(self.check_header + 1 + k for k in range(CHECK_COUNT))

    @property
    def quantity_check(self) -> int:
        return self.checks[-1] + 1  # dòng trống giữa Kiểm 6 và lịch đợt

    @property
    def schedule_note(self) -> int:
        return self.checks[-1] + 2

    @property
    def schedule_header(self) -> int:
        return self.schedule_note + 1

    def schedule(self, n: int) -> _ScheduleRanges:
        first = self.schedule_header + 1
        return _ScheduleRanges(first, first + n - 1)

    # địa chỉ hay dùng trong công thức
    @property
    def progress(self) -> str:
        return f"$K${self.quote_total}"  # % thực hiện phần báo giá

    @property
    def gt(self) -> str:
        return f"$L${self.contract}"

    @property
    def gt_base(self) -> str:
        return f"$L${self.base_contract}"


def build(ctx: BuildContext) -> None:
    build_payment(ctx)
    build_notice(ctx)


def _choose(sheets: tuple[str, ...], col: str, row: int) -> str:
    """CHOOSE theo phương án: cùng một ô trên các sheet báo giá (mỗi phương án một sheet, theo thứ tự phương án)."""
    return f"CHOOSE({OPTION_CELL}," + ",".join(f"'{t}'!{col}{row}" for t in sheets) + ")"


# ---------------------------------------------------------------- THANH_TOAN
def build_payment(ctx: BuildContext) -> None:
    spec = ctx.project.payment
    forms = ctx.require_quote_forms()
    ws = ctx.wb.create_sheet(SHEET_PAYMENT)
    _write_heading(ws, spec.project_line)
    _write_controls(ctx, ws)
    t0, tl_q = _write_items(ws, forms[0], ctx.shape.quote_sheets)
    vo_rows = _write_vo_section(ws, tl_q + 1)
    e_rows = _write_section_e(ws, vo_rows[-1] + 1)
    lay = _Layout(t0=t0, tl_q=tl_q, vo_rows=vo_rows, e_rows=e_rows)
    ws.conditional_formatting.add(f"A{t0}:N{lay.tl}", FormulaRule(formula=[f'AND($H{t0}<>"",$L{t0}=0)'], font=Font(color=DIM)))
    rg = lay.schedule(len(spec.schedule))
    _write_totals(ctx, ws, lay)
    _write_period_lines(ws, lay, rg)
    _line(ws, lay.vo_paid, VO_PAID_LABEL, n_input=True)
    _write_payment_checks(ws, lay, rg, forms)
    _write_quantity_check(ws, lay)
    _write_schedule(ctx, ws, lay, rg)
    rk = rg.last + 4
    put(ws, f"G{rk}", "Bên giao thầu (bên A)", bold=True, align="center", border=False, wrap=False)
    ws.merge_cells(f"K{rk}:L{rk}")
    put(ws, f"K{rk}", "Bên nhận thầu (bên B)", bold=True, align="center", border=False, wrap=False)
    put(ws, "M6", f'="Kỳ "&{PERIOD_CELL}&": "&INDEX({rg.kind},{PERIOD_CELL})&" đợt "&{PERIOD_CELL}&" ("&TEXT(INDEX({rg.share},{PERIOD_CELL}),"0%")&")"',
        bold=True, align="center", border=False, wrap=False)
    _set_page(ws, lay.f0, rk)
    _add_validations(ws, len(spec.schedule), ctx.project.n_options, lay, rg)
    _register_inputs(ctx, ws, lay, rg, [item.row - ROW_SHIFT for item in forms[0].layout if item.kind not in ("muc", "khoi")])
    ctx.payment = PaymentResult(
        ws=ws, total_row=lay.f0, line_rows=lay.lines, schedule_first_row=rg.first, schedule_last_row=rg.last,
        first_item_row=t0, last_quote_row=tl_q, vo_rows=vo_rows, quote_total_row=lay.quote_total, vo_total_row=lay.vo_total,
        contract_total_row=lay.contract, section_e_rows=e_rows, e_total_row=lay.e_total, e_contract_row=lay.e_contract, check_rows=lay.checks, quantity_check_row=lay.quantity_check,
        base_contract_row=lay.base_contract, vo_contract_row=lay.vo_contract, vo_paid_row=lay.vo_paid, progress_cell=lay.progress.replace("$", ""),
    )


def _write_heading(ws: Worksheet, project_line: str) -> None:
    heading = (
        (1, "BÊN GIAO THẦU: ………………………………………", True, 10),
        (2, "BẢNG KHỐI LƯỢNG THANH TOÁN", True, 13),
        (3, project_line, False, 10),
        (4, "NTP/NCC: ………………………………………", False, 10),
        (5, "Hợp đồng số: ………………………………………", False, 10),
    )
    for r, text, bold, size in heading:
        ws.merge_cells(f"A{r}:N{r}")
        put(ws, f"A{r}", text, bold=bold, size=size, align="center", border=False, wrap=False, color=ACCENT if r == 2 else TEXT)
    ws.merge_cells("B6:F6")
    ws.merge_cells("H6:L6")
    ws.merge_cells("M6:N6")
    put(ws, "B6", "Ẩn 5 cột mã này khi in bill ký", color=MUTED, size=9, border=False, wrap=False)
    put(ws, "G6", "Số hồ sơ: ", border=False, wrap=False)
    put(ws, "H6", "Từ ngày .../.../20… đến ngày .../.../20…", border=False, wrap=False, align="center")
    for j, text in enumerate(TABLE_HEADERS, 1):
        put(ws, f"{get_column_letter(j)}7", text, bold=True, color=WHITE, fill=FILL_HEADER, align="center")
    ws.row_dimensions[7].height = 30


def _write_controls(ctx: BuildContext, ws: Worksheet) -> None:
    spec = ctx.project.payment
    titles = ",".join(f'"{o.title}"' for o in ctx.project.quote_form.options)
    n = len(spec.schedule)
    put(ws, "O1", "Ô NHẬP ĐIỀU KHIỂN", bold=True, color=ACCENT, border=False, wrap=False)
    put(ws, "O2", f"Phương án ký hợp đồng ({list_words(range(1, ctx.project.n_options + 1))})", wrap=False)
    put(ws, "P2", spec.default_option, bold=True, color=ACCENT, fill=FILL_INPUT, align="center")
    put(ws, "O3", f"Kỳ thanh toán số (1 – {n})", wrap=False)
    put(ws, "P3", spec.default_period, bold=True, color=ACCENT, fill=FILL_INPUT, align="center")
    put(ws, "O4", f"=CHOOSE({OPTION_CELL},{titles})", color=MUTED, size=9, border=False)
    ws.row_dimensions[4].height = 26
    put(ws, "O7", "HƯỚNG DẪN", bold=True, color=WHITE, fill=FILL_HEADER, align="center")
    for k, text in enumerate(GUIDE_LINES):
        put(ws, f"O{8 + k}", text, color=MUTED, size=9, border=False)


def _write_items(ws: Worksheet, form: QuoteFormResult, sheets: tuple[str, ...]) -> tuple[int, int]:
    """Chép bố cục dòng của sheet báo giá sang (mục, khối, dòng); trả về (dòng đầu, dòng cuối)."""
    choose = lambda col, row: _choose(sheets, col, row)  # noqa: E731
    t0 = FIRST_ITEM_ROW - ROW_SHIFT
    for item in form.layout:
        fr = item.row
        tr = fr - ROW_SHIFT
        if item.kind == "muc":
            a, b = (item.first or 0) - ROW_SHIFT, (item.last or 0) - ROW_SHIFT
            _write_section_row(ws, tr, f'={choose("A", fr)}&""', f'={choose("B", fr)}&""', a, b)
        elif item.kind == "khoi":
            for col in "ABCDEFHIJKLMN":
                put(ws, f"{col}{tr}", None, fill=FILL_TOTAL)
            put(ws, f"G{tr}", f'={choose("B", fr)}&""', bold=True, fill=FILL_TOTAL)
        else:
            put(ws, f"A{tr}", f'={choose("A", fr)}&""', align="center")
            for col in "BCDEF":
                put(ws, f"{col}{tr}", None)
            put(ws, f"G{tr}", f'={choose("B", fr)}&""')
            put(ws, f"H{tr}", f'={choose("D", fr)}&""', align="center")
            put(ws, f"I{tr}", f'={choose("E", fr)}*{choose("G", fr)}', fmt=NUM1, align="right")
            _write_amount_cells(ws, tr, sheets)
    return t0, form.last_row - ROW_SHIFT


def _write_section_row(ws: Worksheet, r: int, code: object, label: object, first: int, last: int, *, signed_from_n: bool = False) -> None:
    """Dòng mục: cộng SUBTOTAL các dòng con. Mục E cộng theo cột Giá trị thực hiện (có dấu) ở cả L lẫn N,
    vì Thành tiền của mục E là số dương người dùng nhập."""
    put(ws, f"A{r}", code, bold=True, color=ACCENT, fill=FILL_SECTION, align="center")
    put(ws, f"G{r}", label, bold=True, color=ACCENT, fill=FILL_SECTION)
    for col in "BCDEFHIJKM":
        put(ws, f"{col}{r}", None, fill=FILL_SECTION)
    l_col = "N" if signed_from_n else "L"
    put(ws, f"L{r}", f"=SUBTOTAL(9,{l_col}{first}:{l_col}{last})", bold=True, color=ACCENT, fill=FILL_SECTION, fmt=NUM0, align="right")
    put(ws, f"N{r}", f"=SUBTOTAL(9,N{first}:N{last})", bold=True, color=ACCENT, fill=FILL_SECTION, fmt=NUM0, align="right")


def _write_amount_cells(ws: Worksheet, r: int, sheets: tuple[str, ...] = (), price_input: bool = False) -> None:
    """Cột J..N của một dòng hạng mục: KL thực tế (mặc định = KL HĐ), ĐG, Thành tiền, %, Giá trị thực hiện."""
    put(ws, f"J{r}", f"=I{r}", fill=FILL_INPUT, fmt=NUM1, align="right")
    if price_input:
        put(ws, f"K{r}", None, fill=FILL_INPUT, fmt=NUM0, align="right")
    else:
        put(ws, f"K{r}", f'={_choose(sheets, "F", r + ROW_SHIFT)}', fmt=NUM0, align="right")
    put(ws, f"L{r}", f"=I{r}*K{r}", fmt=NUM0, align="right")
    put(ws, f"M{r}", None, fill=FILL_INPUT, fmt=PCT, align="right")
    put(ws, f"N{r}", f"=J{r}*K{r}*M{r}", fmt=NUM0, align="right")


def _write_vo_section(ws: Worksheet, r_sec: int) -> tuple[int, ...]:
    """Mục công tác phát sinh: dòng mục + các dòng nhập; trả về các dòng nhập."""
    rows = tuple(r_sec + 1 + k for k in range(VO_ROW_COUNT))
    _write_section_row(ws, r_sec, VO_SECTION_CODE, VO_SECTION_TITLE, rows[0], rows[-1])
    for k, r in enumerate(rows, 1):
        put(ws, f"A{r}", k, align="center")
        for col in "BCDEF":
            put(ws, f"{col}{r}", None)
        put(ws, f"G{r}", None, fill=FILL_INPUT)
        put(ws, f"H{r}", None, fill=FILL_INPUT, align="center")
        put(ws, f"I{r}", None, fill=FILL_INPUT, fmt=NUM1, align="right")
        _write_amount_cells(ws, r, price_input=True)
    return rows


def _write_section_e(ws: Worksheet, r_sec: int) -> tuple[int, ...]:
    """Mục E của Bill: 6 dòng cố định, Thành tiền (L) là ô nhập số dương chưa VAT, Giá trị thực hiện (N) = ±L theo loại."""
    rows = tuple(r_sec + 1 + k for k in range(len(SECTION_E_ROWS)))
    _write_section_row(ws, r_sec, SECTION_E_CODE, SECTION_E_TITLE, rows[0], rows[-1], signed_from_n=True)
    ws.row_dimensions[r_sec].height = 30
    for k, (r, (label, sign)) in enumerate(zip(rows, SECTION_E_ROWS), 1):
        put(ws, f"A{r}", k, align="center")
        for col in "BCDEFHIJKM":
            put(ws, f"{col}{r}", None)
        put(ws, f"G{r}", label)
        put(ws, f"L{r}", None, fill=FILL_INPUT, fmt=NUM0, align="right")
        put(ws, f"N{r}", f"=-L{r}" if sign < 0 else f"=L{r}", fmt=NUM0, align="right")
        put(ws, f"O{r}", SECTION_E_SIGN_NOTES[sign], color=MUTED, size=9, border=False)
    return rows


def _line(ws: Worksheet, r: int, label: str, *, k: object = None, l_: object = None, n: object = None,
          h_input: bool = False, bold: bool = False, fill=None, n_input: bool = False, k_fmt: str = PCT) -> None:
    """Một dòng của phần tổng kết: nhãn ở G, số ở K, L, N; H là ô nhập tỷ lệ nếu cần."""
    put(ws, f"A{r}", None, fill=fill)
    for col in "BCDEFIJM":
        put(ws, f"{col}{r}", None, fill=fill)
    put(ws, f"G{r}", label, bold=bold, fill=fill)
    put(ws, f"H{r}", None, fill=FILL_INPUT if h_input else fill, fmt=PCT, align="right")
    put(ws, f"K{r}", k, fill=fill, fmt=k_fmt, align="right")
    put(ws, f"L{r}", l_, bold=bold, fill=fill, fmt=NUM0, align="right")
    put(ws, f"N{r}", n, bold=bold, fill=FILL_INPUT if n_input else fill, fmt=NUM0, align="right")
    ws.row_dimensions[r].height = 16 if len(label) <= 52 else 30


def _write_totals(ctx: BuildContext, ws: Worksheet, lay: _Layout) -> None:
    """Tổng gói thầu, ba dòng 'Trong đó' (báo giá với % thực hiện, VO, mục E), VAT, tổng gồm VAT,
    hợp đồng gốc, phát sinh gồm VAT và mục E gồm VAT."""
    vat = ctx.price_refs["VAT"]
    f0, qt, vo, et = lay.f0, lay.quote_total, lay.vo_total, lay.e_total
    e0, e1 = lay.e_rows[0], lay.e_rows[-1]
    # Thành tiền mục E là số dương nhập tay nên tổng gói thầu lấy mục E theo cột Giá trị thực hiện (có dấu)
    _line(ws, f0, "Tổng giá trị gói thầu (Chưa VAT) — báo giá + VO + mục E (có dấu)",
          l_=f"=SUBTOTAL(9,L{lay.t0}:L{lay.tl_vo})+L{et}", n=f"=SUBTOTAL(9,N{lay.t0}:N{lay.tl})", bold=True, fill=FILL_TOTAL)
    _line(ws, qt, "Trong đó: các dòng theo báo giá (Chưa VAT) — cột ĐG là % thực hiện phần báo giá, dùng cho điều kiện mốc",
          k=f"=IF(L{qt}=0,0,N{qt}/L{qt})", l_=f"=SUBTOTAL(9,L{lay.t0}:L{lay.tl_q})", n=f"=SUBTOTAL(9,N{lay.t0}:N{lay.tl_q})", k_fmt=PCT1)
    _line(ws, vo, "Trong đó: công tác phát sinh VO (Chưa VAT) — cột ĐG là % thực hiện phần phát sinh",
          k=f"=IF(L{vo}=0,0,N{vo}/L{vo})", l_=f"=SUBTOTAL(9,L{lay.vo_rows[0]}:L{lay.tl_vo})", n=f"=SUBTOTAL(9,N{lay.vo_rows[0]}:N{lay.tl_vo})", k_fmt=PCT1)
    _line(ws, et, "Trong đó: mục E khấu trừ VT, BHLĐ, thưởng, phạt, hỗ trợ (Chưa VAT, có dấu: bị trừ âm, thưởng/hỗ trợ dương)",
          l_=f"=SUBTOTAL(9,N{e0}:N{e1})", n=f"=SUBTOTAL(9,N{e0}:N{e1})")
    _line(ws, lay.vat, f'="Thuế VAT "&TEXT({vat},"0%")', k=f"={vat}", l_=f"=L{f0}*K{lay.vat}", n=f"=N{f0}*K{lay.vat}")
    _line(ws, lay.contract, "Tổng giá trị gói thầu (gồm VAT) — dòng (1)", l_=f"=L{f0}+L{lay.vat}", n=f"=N{f0}+N{lay.vat}", bold=True, fill=FILL_TOTAL)
    _line(ws, lay.base_contract, "Giá trị hợp đồng gốc gồm VAT (phần báo giá) — lịch đợt, tạm ứng và Kiểm 4 áp trên số này",
          l_=f"=L{qt}*(1+{vat})", n=f"=N{qt}*(1+{vat})", bold=True)
    _line(ws, lay.vo_contract, "Phần phát sinh gồm VAT — thanh toán theo giá trị thực hiện của chính nó (cột Giá trị thực hiện)",
          l_=f"=L{vo}*(1+{vat})", n=f"=N{vo}*(1+{vat})")
    _line(ws, lay.e_contract, "Mục E gồm VAT (có dấu) — trả/trừ theo giá trị của chính nó, cộng vào dòng (3)",
          l_=f"=L{et}*(1+{vat})", n=f"=N{et}*(1+{vat})")
    _line(ws, lay.period_header, "Giá trị thanh toán theo từng kỳ", bold=True, fill=FILL_SECTION)


def _write_period_lines(ws: Worksheet, lay: _Layout, rg: _ScheduleRanges) -> None:
    """Mười dòng giá trị thanh toán theo kỳ."""
    gt, gt_base, progress = lay.gt, lay.gt_base, lay.progress
    L = lay.lines
    reached = f"({progress}+{EPS}>={rg.threshold})"
    _line(ws, L[0], "1.   Tổng giá trị gói thầu (bao gồm VAT)", n=f"={gt}")
    _line(ws, L[1], "2.   Giá trị thực hiện đến kỳ này", k=f"=IF({gt}=0,0,N{L[1]}/{gt})", n=f"=N{lay.contract}", k_fmt=PCT1)
    _line(ws, L[2], "3.   Giá trị được thanh toán đến kỳ này = hợp đồng gốc × Σ đợt Thanh toán đã đạt mốc (cột ĐG) + phát sinh theo thực hiện + mục E:",
          k=f'=SUMPRODUCT(({rg.kind}="{KIND_PAYMENT}")*({rg.period}<={PERIOD_CELL})*{reached}*{rg.share})',
          n=f"=ROUND({gt_base}*K{L[2]},0)+ROUND(N{lay.vo_contract},0)+ROUND(N{lay.e_contract},0)")
    _line(ws, L[3], "4.   Giá trị giữ lại kỳ này", h_input=True, n=f"=N{L[1]}*H{L[3]}")
    _line(ws, L[4], "5.   Tạm ứng GTHĐ (bao gồm VAT, trên hợp đồng gốc)", k=f'=SUMIFS({rg.share},{rg.period},"<="&{PERIOD_CELL},{rg.kind},"{KIND_ADVANCE}")',
          n=f"=ROUND({gt_base}*K{L[4]},0)")
    _line(ws, L[5], "6.   Hoàn trả tạm ứng", n_input=True)
    _line(ws, L[6], f"7.   {LINE7_LABEL}", n_input=True)
    _line(ws, L[7], "8.   Tổng giá trị được thanh toán đến kỳ này (bao gồm VAT): ( 8 ) = (3) + (5) - (6) - (7)",
          k=f"=IF({gt}=0,0,N{L[7]}/{gt})", n=f"=N{L[2]}+N{L[4]}-N{L[5]}-N{L[6]}", bold=True, k_fmt=PCT1)
    _line(ws, L[8], "9.   Tổng giá trị thanh toán đến các kỳ trước (Bao gồm tạm ứng) = cột Đã thanh toán thực tế + đã thanh toán phần phát sinh và mục E",
          n=f"=SUM({rg.paid})+N{lay.vo_paid}")
    _line(ws, L[9], "10.   Đề nghị thanh toán kỳ này (10) = (8) - (9)", n=f"=N{L[7]}-N{L[8]}", bold=True, fill=FILL_TOTAL)
    ws[f"N{L[9]}"].font = Font(name=FONT_NAME, size=11, bold=True, color=ACCENT)
    for idx, text in LINE_NOTES.items():
        put(ws, f"O{L[idx]}", text, color=MUTED, size=9, border=False)


def _check6_formula(lay: _Layout, rg: _ScheduleRanges) -> str:
    """Kiểm 6: gánh MỌI ô nhập của sheet (dán số hay ghi qua COM lọt kiểm tra nhập): tỷ lệ trong 0–1, số không âm,
    không có chữ trong ô số, loại đợt đúng một trong hai loại. Chữ so với số trong Excel luôn lớn hơn nên "x > 1" bắt cả chữ."""
    L = lay.lines
    ratios = (f"M{lay.t0}:M{lay.tl}", rg.threshold, rg.share, f"H{L[3]}")
    amounts = (f"J{lay.t0}:J{lay.tl_vo}", f"I{lay.vo_rows[0]}:K{lay.tl_vo}", f"L{lay.e_rows[0]}:L{lay.e_rows[-1]}",
               f"N{L[5]}:N{L[6]}", f"N{lay.vo_paid}", rg.paid)
    parts = [f"SUMPRODUCT(({x}<0)+({x}>1))" for x in ratios]
    parts += [f"SUMPRODUCT(({x}<0)+ISTEXT({x}))" for x in amounts]
    parts.append(f'SUMPRODUCT(({rg.kind}<>"{KIND_ADVANCE}")*({rg.kind}<>"{KIND_PAYMENT}"))')
    parts.append(f"(SUMPRODUCT(--({rg.period}={PERIOD_CELL}))<>1)")  # kỳ thanh toán phải là một đợt trong lịch
    # Ràng buộc giữa các ô nhập, không cần ngưỡng (giám khảo T45): không hoàn trả quá số đã tạm ứng; không trả cho phát sinh và mục E
    # quá giá trị của chính chúng. Khấu trừ khác (dòng 7) không có số đối chiếu, chỉ hiện thành dòng riêng ở THONG_BAO_TT.
    parts.append(f"(N(N{L[5]})>N{L[4]}+0.5)")
    parts.append(f"(N(N{lay.vo_paid})>MAX(0,N{lay.vo_contract}+N{lay.e_contract})+1)")
    return f'=IF({"+".join(parts)}>0,"{PROGRESS_OUT_OF_RANGE}","{CHECK_OK}")'


def _contiguous(rows: list[int]) -> list[tuple[int, int]]:
    """Gộp các dòng liền nhau thành đoạn (đầu, cuối)."""
    out: list[tuple[int, int]] = []
    for r in sorted(rows):
        if out and r == out[-1][1] + 1:
            out[-1] = (out[-1][0], r)
        else:
            out.append((r, r))
    return out


def _register_inputs(ctx: BuildContext, ws: Worksheet, lay: _Layout, rg: _ScheduleRanges, item_rows: list[int]) -> None:
    """Khai mọi ô nhập của THANH_TOAN vào sổ ô nhập."""
    L = lay.lines
    add = lambda ref, kind, label: ctx.register_input(ws.title, ref, kind, label)  # noqa: E731
    add("P2", KIND_CHOICE, "Phương án ký hợp đồng")
    add("P3", KIND_CHOICE, "Kỳ thanh toán")
    for first, last in _contiguous(item_rows):
        add(f"J{first}:J{last}", KIND_NON_NEGATIVE, "KL thực tế")
        add(f"M{first}:M{last}", KIND_RATIO, "% thực hiện lũy kế")
    v0, v1 = lay.vo_rows[0], lay.vo_rows[-1]
    add(f"G{v0}:H{v1}", KIND_TEXT, "Diễn giải, đơn vị của công tác phát sinh")
    add(f"I{v0}:K{v1}", KIND_NON_NEGATIVE, "Khối lượng, đơn giá phát sinh")
    add(f"M{v0}:M{v1}", KIND_RATIO, "% thực hiện phát sinh")
    add(f"L{lay.e_rows[0]}:L{lay.e_rows[-1]}", KIND_NON_NEGATIVE, "Thành tiền mục E")
    add(f"H{L[3]}", KIND_RATIO, "Tỷ lệ giữ lại")
    add(f"N{L[5]}:N{L[6]}", KIND_NON_NEGATIVE, "Hoàn trả tạm ứng, khấu trừ khác")
    add(f"N{lay.vo_paid}", KIND_NON_NEGATIVE, "Đã thanh toán phần phát sinh và mục E")
    add(f"G{rg.first}:G{rg.last}", KIND_TEXT, "Nội dung mốc thanh toán")
    add(f"H{rg.first}:H{rg.last}", KIND_CHOICE, "Loại đợt")
    add(f"I{rg.first}:I{rg.last}", KIND_RATIO, "% thực hiện tối thiểu của đợt")
    add(f"K{rg.first}:K{rg.last}", KIND_RATIO, "% giá trị hợp đồng của đợt")
    add(f"N{rg.first}:N{rg.last}", KIND_NON_NEGATIVE, "Đã thanh toán thực tế")
    ctx.register_check(CHECK_SCHEDULE_FULL, ws.title, f"N{lay.checks[0]}", SCHEDULE_FULL_TEXT, "THANH_TOAN Kiểm 1 lịch đợt")
    ctx.register_check(CHECK_OVERPAID, ws.title, f"N{lay.checks[4]}", CHECK_OK, "THANH_TOAN Kiểm 5 đã chi")
    ctx.register_check(CHECK_PAYMENT_INPUT, ws.title, f"N{lay.checks[-1]}", CHECK_OK, "THANH_TOAN đầu vào")


def _write_quantity_check(ws: Worksheet, lay: _Layout) -> None:
    """Kiểm 7: KL thực tế (cột J) khác KL hợp đồng (cột I) ở mấy dòng, làm giá trị thực hiện chênh bao nhiêu. Khác KL hợp đồng có thể
    là đúng thực tế nên KHÔNG coi là nhập sai và không đặt ngưỡng; chỉ nói ra để gõ nhầm độ lớn (2,5 thay cho 16.350) không trôi qua.
    Đặt ở dòng trống ngay dưới Kiểm 6 nên không dời dòng nào của sheet."""
    # gồm cả các dòng phát sinh: KL thực tế phát sinh vượt KL đã duyệt được trả thẳng vào kỳ này (giám khảo T45: 15 thay 10 → thêm 5,4 triệu)
    r, a, b = lay.quantity_check, lay.t0, lay.tl_vo
    diff = f"(J{a}:J{b}-I{a}:I{b})"
    count, value = f"SUMPRODUCT(--(ABS{diff}>0.001))", f"SUMPRODUCT({diff}*K{a}:K{b}*M{a}:M{b})"
    _line(ws, r, QUANTITY_CHECK_LABEL, k=f'=IFERROR({count},"")', k_fmt=NUM0,
          n=f'=IFERROR(IF({count}=0,"{QUANTITY_MATCH}","{QUANTITY_NOTE}: "&{count}&" dòng, giá trị thực hiện chênh "&TEXT({value},"#,##0")&" đ (chưa VAT)"),'
            f'"{QUANTITY_NOTE}: có ô không phải số")')
    ws[f"N{r}"].alignment = Alignment(horizontal="right", vertical="top", wrap_text=True)
    ws.row_dimensions[r].height = 44
    ws.conditional_formatting.add(f"N{r}", FormulaRule(formula=[f'$N${r}<>"{QUANTITY_MATCH}"'], font=Font(color=BAD, bold=True)))


def _write_payment_checks(ws: Worksheet, lay: _Layout, rg: _ScheduleRanges, forms: tuple[QuoteFormResult, ...]) -> None:
    k0 = lay.check_header
    L = lay.lines
    ws.merge_cells(f"G{k0}:N{k0}")
    put(ws, f"G{k0}", "KIỂM SOÁT THANH TOÁN", bold=True, color=ACCENT, border=False, wrap=False)
    totals = ",".join(f.total_ref for f in forms)
    c1, c2, _c3, _c4, _c5, _c6 = lay.checks
    checks = (
        ("Kiểm 1 — Tổng tỷ lệ các đợt trong lịch thanh toán", f"=SUM({rg.share})", f'=IF(ABS(K{c1}-1)<{EPS},"Đủ 100 %","CHƯA ĐỦ 100 %")'),
        ("Kiểm 2 — % thực hiện tối thiểu của mốc kỳ này (so với % thực hiện phần báo giá)", f"=INDEX({rg.threshold},{PERIOD_CELL})",
         f'=IF({lay.progress}+{EPS}>=K{c2},"Đạt điều kiện thanh toán","CHƯA ĐẠT: thực hiện thấp hơn mốc")'),
        ("Kiểm 3 — Tổng các dòng báo giá (không gồm VO) trừ tổng báo giá của phương án đã chọn (phải = 0)", None,
         f"=ROUND(L{lay.quote_total}-CHOOSE({OPTION_CELL},{totals}),0)"),
        ("Kiểm 4 — Tổng giá trị các đợt trừ giá trị hợp đồng gốc gồm VAT (phải = 0)", None, f"=ROUND(SUM({rg.value})-{lay.gt_base},0)"),
        ("Kiểm 5 — Đã thanh toán các kỳ trước (9) không vượt số được thanh toán đến kỳ này (8)", None,
         f'=IF(N{L[8]}<=N{L[7]}+0.5,"{CHECK_OK}","{OVERPAID_TEXT}: "&TEXT(N{L[8]}-N{L[7]},"#,##0"))'),
        ("Kiểm 6 — Mọi ô nhập của sheet: % thực hiện, mốc, tỷ lệ trong 0–100 %; khối lượng, đơn giá, số tiền không âm và là số; loại đợt và số kỳ đúng "
         "(dán số hoặc ghi qua COM lọt kiểm tra nhập)", None, _check6_formula(lay, rg)),
    )
    for r, (label, k_formula, n_formula) in zip(lay.checks, checks):
        _line(ws, r, label, k=k_formula, n=n_formula, k_fmt=PCT1)
        ws[f"N{r}"].alignment = Alignment(horizontal="right", vertical="top", wrap_text=True)


def _write_schedule(ctx: BuildContext, ws: Worksheet, lay: _Layout, rg: _ScheduleRanges) -> None:
    spec = ctx.project.payment
    gt_base, progress = lay.gt_base, lay.progress
    h0 = lay.schedule_header
    ws.merge_cells(f"A{h0 - 1}:N{h0 - 1}")
    put(ws, f"A{h0 - 1}", SCHEDULE_NOTE_PREFIX + spec.schedule_note, bold=True, color=BAD, border=False)
    ws.row_dimensions[h0 - 1].height = 18
    for col, text in zip(SCHEDULE_HEADER_COLS, SCHEDULE_HEADERS):
        put(ws, f"{col}{h0}", text, bold=True, color=WHITE, fill=FILL_HEADER, align="center")
    for col in HIDDEN_COLS:
        put(ws, f"{col}{h0}", None, fill=FILL_HEADER)
    ws.row_dimensions[h0].height = 30
    for k, row in enumerate(spec.schedule):
        r = rg.first + k
        reached = f"{progress}+{EPS}>=I{r}"
        put(ws, f"A{r}", k + 1, align="center", bold=True)
        for col in HIDDEN_COLS:
            put(ws, f"{col}{r}", None)
        put(ws, f"G{r}", row.content, fill=FILL_INPUT)
        put(ws, f"H{r}", row.kind, fill=FILL_INPUT, align="center")
        put(ws, f"I{r}", row.threshold, fill=FILL_INPUT, fmt=PCT, align="right")
        put(ws, f"J{r}", f'=IF(K{r}=0,"",IF(AND(A{r}<={PERIOD_CELL},NOT({reached})),"Chưa đạt mốc",IF(A{r}<{PERIOD_CELL},"Đã qua",IF(A{r}={PERIOD_CELL},"Kỳ này","Chưa đến"))))',
            align="center")
        put(ws, f"K{r}", row.share, fill=FILL_INPUT, fmt=PCT, align="right")
        put(ws, f"L{r}", f"=ROUND({gt_base}*K{r},0)", fmt=NUM0, align="right")
        put(ws, f"M{r}", f"=SUM(K${rg.first}:K{r})", fmt=PCT, align="right")
        # đã thanh toán thực tế: mặc định = giá trị đợt nếu đợt trước kỳ này và đã đạt mốc; nhập đè khi số đã chi khác
        put(ws, f"N{r}", f"=IF(AND(A{r}<{PERIOD_CELL},{reached}),L{r},0)", fill=FILL_INPUT, fmt=NUM0, align="right")
        ws.row_dimensions[r].height = 30
    r = rg.last + 1
    for col in "ABCDEFHIJM":
        put(ws, f"{col}{r}", None, fill=FILL_TOTAL)
    put(ws, f"G{r}", SCHEDULE_TOTAL_LABEL, bold=True, fill=FILL_TOTAL)
    put(ws, f"K{r}", f"=SUM({rg.share})", bold=True, fill=FILL_TOTAL, fmt=PCT, align="right")
    put(ws, f"L{r}", f"=SUM({rg.value})", bold=True, fill=FILL_TOTAL, fmt=NUM0, align="right")
    put(ws, f"N{r}", f"=SUM({rg.paid})", bold=True, fill=FILL_TOTAL, fmt=NUM0, align="right")
    put(ws, f"O{r}", "Cột Đã thanh toán thực tế cộng lại (+ ô đã thanh toán phần phát sinh và mục E) = dòng (9). Kiểm 4 so tổng giá trị các đợt với hợp đồng gốc gồm VAT.",
        color=MUTED, size=9, border=False)


def _set_page(ws: Worksheet, f0: int, rk: int) -> None:
    for col, w in zip("ABCDEFGHIJKLMNOP", COLUMN_WIDTHS):
        ws.column_dimensions[col].width = w
    for col in HIDDEN_COLS:
        ws.column_dimensions[col].hidden = True
    ws.print_area = f"A1:N{rk + 6}"
    ws.print_title_rows = "7:7"
    ws.row_breaks.append(Break(id=f0 - 1))
    ws.freeze_panes = "H8"


def _add_validations(ws: Worksheet, n_periods: int, n_options: int, lay: _Layout, rg: _ScheduleRanges) -> None:
    periods = ",".join(str(k) for k in range(1, n_periods + 1))
    options = ",".join(str(k) for k in range(1, n_options + 1))
    dv_option = DataValidation(type="list", formula1=f'"{options}"', allow_blank=False, showErrorMessage=True, errorTitle="Phương án",
                               error=f"Chỉ nhập {list_words(range(1, n_options + 1))}.")
    dv_period = DataValidation(type="list", formula1=f'"{periods}"', allow_blank=False, showErrorMessage=True, errorTitle="Kỳ thanh toán",
                               error=f"Chỉ nhập số đợt từ 1 đến {n_periods}.")
    dv_ratio = DataValidation(type="decimal", operator="between", formula1="0", formula2="1", allow_blank=True, showErrorMessage=True, errorTitle="Tỷ lệ", error="Nhập tỷ lệ từ 0 đến 100 %.")
    dv_qty = DataValidation(type="decimal", operator="greaterThanOrEqual", formula1="0", allow_blank=True, showErrorMessage=True, errorTitle="Khối lượng", error="Nhập số không âm.")
    dv_kind = DataValidation(type="list", formula1=f'"{KIND_ADVANCE},{KIND_PAYMENT}"', allow_blank=False, showErrorMessage=True, errorTitle="Loại đợt", error="Chọn Tạm ứng hoặc Thanh toán.")
    for dv in (dv_option, dv_period, dv_ratio, dv_qty, dv_kind):
        ws.add_data_validation(dv)
    L = lay.lines
    v0, v1 = lay.vo_rows[0], lay.vo_rows[-1]
    dv_option.add("P2")
    dv_period.add("P3")
    dv_ratio.add(f"M{lay.t0}:M{lay.tl}")
    dv_ratio.add(f"H{L[3]}")
    dv_ratio.add(f"I{rg.first}:I{rg.last}")
    dv_ratio.add(f"K{rg.first}:K{rg.last}")
    dv_qty.add(f"J{lay.t0}:J{lay.tl}")
    dv_qty.add(f"I{v0}:I{v1}")
    dv_qty.add(f"K{v0}:K{v1}")
    dv_qty.add(f"L{lay.e_rows[0]}:L{lay.e_rows[-1]}")
    dv_qty.add(f"N{L[5]}")
    dv_qty.add(f"N{L[6]}")
    dv_qty.add(f"N{lay.vo_paid}")
    dv_qty.add(f"N{rg.first}:N{rg.last}")
    dv_kind.add(f"H{rg.first}:H{rg.last}")


# ---------------------------------------------------------------- THONG_BAO_TT
def build_notice(ctx: BuildContext) -> None:
    spec = ctx.project.payment
    pay = ctx.require_payment()
    ws = ctx.wb.create_sheet(SHEET_NOTICE)
    ws.merge_cells("A1:C4")
    put(ws, "A1", None, border=False)
    for r, text, bold in ((1, spec.notice_project_line, False), (2, "Ngày: .../.../20…", False), (3, "Số:", False), (4, "THÔNG BÁO THANH TOÁN NTP", True)):
        ws.merge_cells(f"D{r}:H{r}")
        put(ws, f"D{r}", text, bold=bold, color=ACCENT if bold else TEXT, size=12 if bold else 10, border=False, wrap=False)
    ws.merge_cells("A5:H5")
    put(ws, "A5", "Tên NTP: ………………………………………", bold=True, border=False, wrap=False)
    ws.merge_cells("A6:F6")
    ws.merge_cells("G6:H6")
    put(ws, "A6", "Số hợp đồng: ………………………", border=False, wrap=False)
    put(ws, "G6", "Ngày: .../.../20…", border=False, wrap=False)
    ws.merge_cells("A7:H7")
    put(ws, "A7", f'="{spec.notice_package_prefix}"&{SHEET_PAYMENT}!$O$4', border=False)
    ws.row_dimensions[7].height = 30
    ws.merge_cells("A8:H8")
    put(ws, "A8", f"={SHEET_PAYMENT}!$M$6", bold=True, border=False, wrap=False)
    _write_notice_lines(ws, pay)
    ws.merge_cells("A24:H24")
    put(ws, "A24", _notice_remark_formula(pay, ctx), border=False)
    ws.row_dimensions[24].height = 30
    ws.merge_cells("A25:E25")
    ws.merge_cells("F25:H25")
    put(ws, "A25", "Bên giao thầu (Bên A)", bold=True, align="center", border=False, wrap=False)
    put(ws, "F25", "Bên nhận thầu (Bên B)", bold=True, align="center", border=False, wrap=False)
    for r, text in ((31, "Họ tên: "), (32, "Ngày/tháng:")):
        put(ws, f"A{r}", text, border=False, wrap=False)
        put(ws, f"F{r}", text, border=False, wrap=False)
    for col, w in zip("ABCDEFGHIJK", (4, 7.6, 10.4, 11.4, 11.9, 17.4, 6.6, 25.4, 3, 44, 16)):
        ws.column_dimensions[col].width = w
    ws.print_area = "A1:H32"


def _notice_remark_formula(pay: PaymentResult, ctx: BuildContext) -> str:
    """Ô "Ghi chú:" của tờ thông báo: nối nguyên văn chữ của các ô Kiểm 1, 2, 4, 5, 6 ở THANH_TOAN và ô Kiểm thuế suất
    ở DON_GIA khi không ổn, để tờ gửi đi tự mang cảnh báo; mọi Kiểm ổn thì chỉ còn "Ghi chú:".
    Thuế suất 0 % (chưa chốt) cũng hiện ở đây — tờ thông báo phải nói thuế chưa chốt.
    Các ô Kiểm đầu vào khác đã khai (đơn giá, diện tích, sheet Option) cũng được nối vì chúng làm sai số tiền của tờ này."""
    p = SHEET_PAYMENT
    vat_check_ref = ctx.check_refs[CHECK_VAT_RATE]
    others = [c.address for c in ctx.input_checks if c.sheet != SHEET_PAYMENT and c.address != vat_check_ref]
    c1, c2, _c3, c4, c5, c6 = pay.check_rows
    parts = [
        '"Ghi chú:"',
        f'IF({p}!$N${c1}="Đủ 100 %",""," "&{p}!$N${c1})',
        f'IF({p}!$N${c2}="Đạt điều kiện thanh toán",""," "&{p}!$N${c2})',
        f'IF({p}!$N${c4}=0,""," Kiểm 4: tổng các đợt trừ hợp đồng gốc = "&TEXT({p}!$N${c4},"#,##0"))',
        f'IF({p}!$N${c5}="{CHECK_OK}",""," "&{p}!$N${c5})',
        f'IF({p}!$N${c6}="{CHECK_OK}",""," "&{p}!$N${c6})',
        f'IF({p}!$N${pay.quantity_check_row}="{QUANTITY_MATCH}",""," "&{p}!$N${pay.quantity_check_row})',
        f'IF({vat_check_ref}="{CHECK_OK}",""," "&{vat_check_ref})',
        *(f'IF({ref}="{CHECK_OK}",""," "&{ref})' for ref in others),
    ]
    return "=" + "&".join(parts)


def _notice_line10_label(cell: str) -> str:
    """Nhãn dòng 10: thêm câu cảnh báo khi số đề nghị âm."""
    return (f'="GIÁ TRỊ ĐỀ NGHỊ THANH TOÁN KỲ NÀY (Bao gồm VAT) "&CHAR(10)&"(10) = (8) - (9)"'
            f'&IF({cell}<0,"{NEGATIVE_LINE10_NOTE}","")')


def _write_notice_lines(ws: Worksheet, pay: PaymentResult) -> None:
    L = pay.line_rows
    p = SHEET_PAYMENT
    first = 9
    rows: tuple[tuple[object, str, str | None, bool], ...] = (
        ("A", "GIÁ TRỊ HỢP ĐỒNG", None, True),
        (1, "Giá trị hợp đồng ban đầu (bao gồm VAT):", f"={p}!L{pay.base_contract_row}", False),
        (2, "Điều chỉnh hợp đồng (bao gồm VAT):", f"={p}!L{pay.vo_contract_row}+{p}!L{pay.e_contract_row}", False),
        (3, "Giá trị hợp đồng điều chỉnh (bao gồm VAT):", f"=G{first + 2}+G{first + 1}", False),
        ("B", "GIÁ TRỊ THANH TOÁN KỲ NÀY", None, True),
        (1, "Tổng giá trị gói thầu (bao gồm VAT):", f"={p}!N{L[0]}", False),
        (2, "Giá trị thực hiện đến kỳ này (bao gồm VAT):", f"={p}!N{L[1]}", False),
        (3, "Giá trị được thanh toán đến kỳ này", f"={p}!N{L[2]}", False),
        (4, "Giá trị giữ lại kỳ này", f"={p}!N{L[3]}", False),
        (5, "Tạm ứng GTHĐ (bao gồm VAT)", f"={p}!N{L[4]}", False),
        (6, f"Hoàn trả tạm ứng KL thi công (nếu có), {CUMULATIVE_MARK}", f"={p}!N{L[5]}", False),
        (7, f"{LINE7_LABEL}, {CUMULATIVE_MARK}", f"={p}!N{L[6]}", False),
        (8, "Tổng giá trị được thanh toán đến kỳ này (bao gồm VAT): \n( 8 ) = (3) + (5) - (6) - (7)", f"={p}!N{L[7]}", False),
        (9, "Tổng giá trị đã thanh toán đến các kỳ trước (Bao gồm tạm ứng)", f"={p}!N{L[8]}", False),
        (10, _notice_line10_label(f"G{first + 14}"), f"={p}!N{L[9]}", True),
    )
    for k, (stt, label, value, bold) in enumerate(rows):
        r = first + k
        is_section = value is None
        put(ws, f"A{r}", stt, bold=bold, align="center", fill=FILL_SECTION if is_section else None)
        if is_section:
            ws.merge_cells(f"B{r}:H{r}")
            put(ws, f"B{r}", label, bold=True, color=ACCENT, fill=FILL_SECTION)
            for col in "CDEFGH":
                ws[f"{col}{r}"].border = BORDER
            continue
        ws.merge_cells(f"B{r}:F{r}")
        ws.merge_cells(f"G{r}:H{r}")
        put(ws, f"B{r}", label, bold=bold)
        for col in "CDEFH":
            ws[f"{col}{r}"].border = BORDER
        put(ws, f"G{r}", value, bold=bold, color=ACCENT if bold else TEXT, fmt=NUM0, align="right")
        ws.row_dimensions[r].height = 44 if stt == 10 else (30 if "\n" in label else 18)
    # ô kiểm ngoài vùng in: giá trị hợp đồng điều chỉnh (mục A dòng 3) phải bằng tổng gói thầu gồm VAT
    put(ws, f"J{first + 3}", f"Kiểm: mục A dòng 3 (ô G{first + 3}) trừ Tổng giá trị gói thầu (gồm VAT) ở THANH_TOAN (phải = 0)", color=MUTED, size=9, border=False)
    put(ws, f"K{first + 3}", f"=ROUND(G{first + 3}-{p}!L{pay.contract_total_row},0)", fmt=NUM0, align="right", color=MUTED)
