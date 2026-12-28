# -*- coding: utf-8 -*-
"""Sheet LO_TRINH: các gói việc theo Sổ tay BIM, giá trị theo phương án đã chọn,
ngày bắt đầu/kết thúc tính bằng WORKDAY từ ô nhập.

Khi dự án khai bảng nhân lực (RoadmapSpec.staffing), sheet có thêm bảng NHÂN LỰC (năng suất và số người
từng bộ môn, hệ số lặp, ngày công trục đứng) và ba cột bên phải: số ngày tính từ nhân lực, số ngày đang dùng
(nhập tay đè số tính), nguồn số ngày. Ngày bắt đầu/kết thúc và dòng Cộng dùng số ngày đang dùng."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from openpyxl.worksheet.datavalidation import DataValidation

from ..context import KIND_DATE, KIND_NON_NEGATIVE, KIND_RATIO, BuildContext
from ..names import SHEET_PAYMENT, SHEET_ROADMAP
from ..project import RoadmapRow, RoadmapSpec
from ..staffing_excel import LABEL_HOLIDAYS, LABEL_REPEAT, LABEL_RISER, LABEL_START, people_label, productivity_label
from ..styles import BAD, DATE, FILL_HEADER, FILL_INPUT, FILL_TOTAL, MUTED, NUM, NUM0, WHITE, header, put, title, widths
from .unit_price import CHECK_OK, red_if_mismatch

HEADERS = ("STT", "Gói việc", "Căn cứ Sổ tay BIM", "Khối lượng", "ĐVT", "Giá trị theo phương án đã chọn (đ)", "Số ngày làm việc (nhập)",
           "Bắt đầu sau bước số (nhập)", "Ngày bắt đầu", "Ngày kết thúc", "Mốc thanh toán liên quan")
MANUAL_DAYS_HEADER = "Số ngày làm việc (nhập tay, đè số tính)"
STAFFING_HEADERS = ("Số ngày tính từ nhân lực", "Số ngày đang dùng", "Nguồn số ngày")
WIDTHS = (6, 58, 30, 13, 8, 20, 14, 14, 14, 14, 46, 3, 14)
STAFFING_WIDTHS = (3, 16, 14, 18)  # cột N (đệm), O, P, Q
FIRST_ROW = 5
START_CELL = "C3"  # ô nhập ngày bắt đầu
HOLIDAYS_COL = "M"  # cột nhập ngày nghỉ lễ, Tết (ngoài bảng)
HOLIDAY_COUNT = 20
HOLIDAY_FIRST_ROW = 5
HOLIDAY_RANGE = f"${HOLIDAYS_COL}${HOLIDAY_FIRST_ROW}:${HOLIDAYS_COL}${HOLIDAY_FIRST_ROW + HOLIDAY_COUNT - 1}"
COL_MANUAL, COL_COMPUTED, COL_USED, COL_SOURCE = "G", "O", "P", "Q"  # số ngày nhập tay · tính từ nhân lực · đang dùng · nguồn
SOURCE_MANUAL, SOURCE_COMPUTED, SOURCE_NONE = "nhập tay", "tính từ nhân lực", "chưa có số ngày"
MAX_COMPUTED_DAYS = 36500  # quá số này (khoảng 140 năm làm việc) coi là nhập sai năng suất: ô để trống, không để WORKDAY báo lỗi
CHECK_ROADMAP_INPUT = "ROADMAP_INPUT"  # khoá trong ctx.check_refs
CHECK_ROADMAP_STAFFING = "ROADMAP_STAFFING"
STAFFING_CHECK_SHORT = "LO_TRINH nhân lực"  # tên ô Kiểm trong sổ O_NHAP và dòng KIỂM ĐẦU VÀO của TONG_HOP
ROADMAP_INPUT_LABEL = "Kiểm đầu vào: ngày bắt đầu và ngày nghỉ là ngày hợp lệ (không chữ, không âm, không lẻ giờ); số ngày là số nguyên từ 1; bước đứng trước là số thứ tự một bước trong bảng"
START_MISSING_NOTE = "← chưa nhập ngày bắt đầu: các bước chưa có ngày"

ROADMAP_INPUT_MISMATCH = "LỆCH: ngày bắt đầu, ngày nghỉ, số ngày hoặc bước đứng trước nhập sai"
STAFFING_TITLE = "BẢNG NHÂN LỰC (nhập) — để trống tới khi có năng suất và số người đo của nhóm thực hiện"
STAFFING_TABLE_HEADERS = ("Bộ môn", "Mã", "Năng suất (m² sàn mỗi người mỗi ngày)", "Số người")
STAFFING_CHECK_LABEL = "Kiểm nhân lực: năng suất > 0; số người nguyên ≥ 1; hệ số lặp trong 0–1; ngày công trục đứng ≥ 0 (để trống được)"
STAFFING_MISMATCH = "LỆCH: năng suất, số người, hệ số lặp hoặc ngày công trục đứng nhập sai"
REPEAT_HINT = "Tầng đầu mỗi nhóm mặt bằng tính đủ, các tầng lặp lại nhân hệ số này; dùng cho lịch chi tiết (xep_lich --tu-excel)."
RISER_HINT = "Số ngày công của một gói combine trục đứng (một tháp); số người lấy ở dòng XD."
HOLIDAY_NOTE = (f"5. Ngày nghỉ lễ, Tết nhập ở cột {HOLIDAYS_COL} (tối đa {HOLIDAY_COUNT} ngày) và được WORKDAY trừ ra ở cả ngày bắt đầu lẫn ngày kết thúc; "
                "lịch nghỉ chưa nhập thì ngày tính ra chưa trừ lễ.")
STAFFING_NOTES = (
    "6. Bảng NHÂN LỰC (nhập, để trống tới khi có số đo của nhóm thực hiện): năng suất tính theo m² sàn mỗi người mỗi ngày làm việc; số người là số nguyên từ 1. "
    f"Cột {COL_COMPUTED} là số ngày tính từ nhân lực: bước theo m² = mỗi bộ môn của bước làm tròn lên(khối lượng ÷ (năng suất × số người)), các bộ môn làm song song nên lấy số lớn nhất, "
    "bước trục đứng = làm tròn lên(số gói × ngày công một gói ÷ số người XD). Thiếu một ô nhân lực cần cho bước đó, ô nhập sai, kết quả bằng 0 (khối lượng hay ngày công bằng 0) hoặc quá 36.500 ngày thì ô này để trống, không ra 0.",
    f"7. Số ngày đang dùng (cột {COL_USED}) = số nhập tay ở cột {COL_MANUAL} nếu có, không thì số tính ở cột {COL_COMPUTED}; cột {COL_SOURCE} ghi bước nào đang dùng số nào. "
    "Ngày bắt đầu, ngày kết thúc và dòng Cộng đều dùng số này. Bước không gắn khối lượng (khởi động, kiểm tra, chỉnh sửa…) không có số tính: nhập số ngày tay ở cột G; "
    "chưa nhập thì ngày của bước đó và các bước nối sau để trống. Nhân lực chỉ đổi lịch, không đổi giá trị tiền.",
    "8. Đây là ước lượng thô theo từng bước: coi khối lượng chia đều cho mọi người, chưa giảm theo hệ số lặp tầng điển hình. Hệ số lặp, ngày công trục đứng, năng suất, số người, ngày bắt đầu và ngày nghỉ "
    f"(cột {HOLIDAYS_COL}) cũng là đầu vào của lịch chi tiết theo khu vực: scripts/xep_lich.py --tu-excel đọc đúng các ô này.",
)


@dataclass(frozen=True)
class StaffingLayout:
    """Vị trí bảng NHÂN LỰC trên LO_TRINH: dưới ba dòng Cộng/Kiểm của bảng bước. Tính thuần từ dữ liệu dự án."""

    title_row: int
    header_row: int
    code_rows: Mapping[str, int]  # mã bộ môn -> dòng (năng suất cột D, số người cột E)
    repeat_row: int
    riser_row: int
    check_row: int

    @property
    def first_code_row(self) -> int:
        return min(self.code_rows.values())

    @property
    def last_code_row(self) -> int:
        return max(self.code_rows.values())

    def productivity(self, code: str) -> str:
        return f"$D${self.code_rows[code]}"

    def people(self, code: str) -> str:
        return f"$E${self.code_rows[code]}"

    @property
    def repeat_cell(self) -> str:
        return f"$D${self.repeat_row}"

    @property
    def riser_cell(self) -> str:
        return f"$D${self.riser_row}"


def staffing_layout(spec: RoadmapSpec) -> StaffingLayout | None:
    """None khi dự án chưa khai bảng nhân lực. Cộng = dòng l1+1, hai dòng Kiểm kế tiếp, một dòng trống, rồi tiêu đề bảng."""
    if not spec.staffing:
        return None
    last_step = FIRST_ROW + len(spec.rows) - 1
    title_row = last_step + 5
    first_code = title_row + 2
    rows = {d.code: first_code + k for k, d in enumerate(spec.staffing)}
    repeat_row = first_code + len(spec.staffing)
    return StaffingLayout(title_row, title_row + 1, rows, repeat_row, repeat_row + 1, repeat_row + 2)


def build(ctx: BuildContext) -> None:
    spec = ctx.project.roadmap
    lay = staffing_layout(spec)
    ws = ctx.wb.create_sheet(SHEET_ROADMAP)
    title(ws, spec.text.title, spec.text.subtitle, "K")
    put(ws, "B3", "Ngày bắt đầu (nhập)", bold=True, border=False, wrap=False)
    put(ws, START_CELL, None, fill=FILL_INPUT, fmt=DATE, align="center")
    header(ws, 4, (*HEADERS[:6], MANUAL_DAYS_HEADER if lay else HEADERS[6], *HEADERS[7:]))
    ws.row_dimensions[4].height = 44
    l0 = FIRST_ROW
    l1 = l0 + len(spec.rows) - 1
    # Đã có số ngày mà chưa nhập ngày bắt đầu thì bảng ngày trống: nhắc ngay cạnh ô nhập (giám khảo T38), không tính là nhập sai.
    days_col = COL_USED if lay else COL_MANUAL
    put(ws, "D3", f'=IF(AND(${START_CELL[0]}${START_CELL[1:]}="",SUM({days_col}{l0}:{days_col}{l1})>0),"{START_MISSING_NOTE}","")',
        bold=True, color=BAD, border=False, wrap=False)
    ctx.register_input(SHEET_ROADMAP, START_CELL, KIND_DATE, LABEL_START)
    ctx.register_input(SHEET_ROADMAP, f"G{l0}:G{l1}", KIND_NON_NEGATIVE, "Số ngày làm việc từng bước (nguyên ≥ 1)")
    ctx.register_input(SHEET_ROADMAP, f"H{l0}:H{l1}", KIND_NON_NEGATIVE, "Bước đứng trước (số thứ tự, để trống nếu không có)")
    ctx.register_input(SHEET_ROADMAP, HOLIDAY_RANGE, KIND_DATE, LABEL_HOLIDAYS)
    for k, row in enumerate(spec.rows):
        _write_row(ctx, ws, l0 + k, row, l0, l1, lay)
    r = _write_total(ctx, ws, l0, l1, lay)
    notes = (*spec.notes, HOLIDAY_NOTE, *(STAFFING_NOTES if lay else ()))
    if lay:
        _write_staffing_table(ctx, ws, spec, lay)
        r = lay.check_row
        _write_staffing_columns_header(ws)
    _write_notes(ws, r + 2, notes)
    _write_holidays(ws)
    widths(ws, (*WIDTHS, *(STAFFING_WIDTHS if lay else ())))
    ws.freeze_panes = "C5"
    _add_validations(ws, l0, l1, len(spec.rows), lay)


def _write_holidays(ws) -> None:
    """Vùng nhập ngày nghỉ lễ, Tết ngoài bảng; để trống thì WORKDAY không trừ ngày nào."""
    col = HOLIDAYS_COL
    put(ws, f"{col}{HOLIDAY_FIRST_ROW - 1}", "Ngày nghỉ lễ, Tết (nhập)", bold=True, color="FFFFFF", fill=FILL_HEADER, align="center")
    ws.row_dimensions[HOLIDAY_FIRST_ROW - 1].height = 44
    for k in range(HOLIDAY_COUNT):
        put(ws, f"{col}{HOLIDAY_FIRST_ROW + k}", None, fill=FILL_INPUT, fmt=DATE, align="center")


def _write_staffing_columns_header(ws) -> None:
    for col, text in zip((COL_COMPUTED, COL_USED, COL_SOURCE), STAFFING_HEADERS):
        put(ws, f"{col}4", text, bold=True, color=WHITE, fill=FILL_HEADER, align="center")


# ---------------------------------------------------------------- công thức số ngày tính từ nhân lực
def _valid_pair(productivity: str, people: str) -> str:
    """Năng suất > 0 và số người nguyên > 0; chữ hay ô trống thì FALSE (IF chỉ tính INT khi cả hai là số, nên không sinh lỗi)."""
    return f"IF(AND(ISNUMBER({productivity}),ISNUMBER({people})),AND({productivity}>0,{people}>0,{people}=INT({people})),FALSE)"


def _valid_people(people: str) -> str:
    return f"IF(ISNUMBER({people}),AND({people}>0,{people}=INT({people})),FALSE)"


def _round_up(expr: str) -> str:
    """Làm tròn lên bền với sai số dấu phẩy động: làm tròn 9 chữ số thập phân trước (3,0000000000004 → 3, không ra 4)."""
    return f"ROUNDUP(ROUND({expr},9),0)"


def computed_days_formula(r: int, row: RoadmapRow, lay: StaffingLayout) -> str | None:
    """Số ngày tính từ nhân lực của một bước; None khi bước không gắn bộ môn nào. Rỗng ("") khi thiếu hay sai một ô cần cho bước,
    khi kết quả bằng 0 (khối lượng hay ngày công bằng 0: nhập tay số ngày từ 1) hoặc vượt MAX_COMPUTED_DAYS."""
    if not row.staffing_codes:
        return None
    qty = f"D{r}"
    if row.workload == "package":
        riser = lay.riser_cell
        valid = [f"IF(ISNUMBER({riser}),{riser}>=0,FALSE)", *(_valid_people(lay.people(c)) for c in row.staffing_codes)]
        parts = [_round_up(f"{qty}*{riser}/{lay.people(c)}") for c in row.staffing_codes]
    else:
        valid = [_valid_pair(lay.productivity(c), lay.people(c)) for c in row.staffing_codes]
        parts = [_round_up(f"{qty}/({lay.productivity(c)}*{lay.people(c)})") for c in row.staffing_codes]
    longest = f'MAX({",".join(parts)})'  # các bộ môn của bước làm song song: số ngày lớn nhất
    return f'=IFERROR(IF(AND(ISNUMBER({qty}),{",".join(valid)}),IF(OR({longest}<1,{longest}>{MAX_COMPUTED_DAYS}),"",{longest}),""),"")'


def _write_staffing_cells(ws, r: int, row: RoadmapRow, lay: StaffingLayout) -> None:
    put(ws, f"{COL_COMPUTED}{r}", computed_days_formula(r, row, lay), fmt=NUM, align="right")
    put(ws, f"{COL_USED}{r}", f'=IF({COL_MANUAL}{r}<>"",{COL_MANUAL}{r},IF({COL_COMPUTED}{r}<>"",{COL_COMPUTED}{r},""))', fmt=NUM, align="right")
    put(ws, f"{COL_SOURCE}{r}", (f'=IF({COL_MANUAL}{r}<>"","{SOURCE_MANUAL}",IF({COL_COMPUTED}{r}<>"","{SOURCE_COMPUTED}","{SOURCE_NONE}"))'),
        color=MUTED, size=9, align="center")


def _write_row(ctx: BuildContext, ws, r: int, row: RoadmapRow, l0: int, l1: int, lay: StaffingLayout | None) -> None:
    forms = ctx.require_quote_forms()
    pay = ctx.require_payment()
    put(ws, f"A{r}", r - l0 + 1, align="center")
    put(ws, f"B{r}", row.name, bold=row.section_code is not None)
    put(ws, f"C{r}", row.basis, color=MUTED, size=9)
    put(ws, f"D{r}", f"={ctx.resolve(row.quantity)}" if row.quantity else None, fmt=NUM, align="right")
    put(ws, f"E{r}", row.unit, align="center")
    if row.section_code:
        rk = forms[0].section_control_rows[row.section_code]
        choose = ",".join(f"'{t}'!$L${rk}" for t in ctx.shape.quote_sheets)
        put(ws, f"F{r}", f"=CHOOSE({SHEET_PAYMENT}!$P$2,{choose})", fmt=NUM0, align="right")
    else:
        put(ws, f"F{r}", None)
    put(ws, f"G{r}", None, fill=FILL_INPUT, fmt=NUM, align="right")
    put(ws, f"H{r}", row.predecessor, fill=FILL_INPUT, align="center")
    days = f"{COL_USED}{r}" if lay else f"{COL_MANUAL}{r}"  # số ngày dùng để tính ngày kết thúc
    start = f"${START_CELL[0]}${START_CELL[1:]}"
    prev_end = f"INDEX($J${l0}:$J${l1},H{r})"
    put(ws, f"I{r}", f'=IF({start}="","",IF(H{r}="",{start},IF({prev_end}="","",WORKDAY({prev_end},1,{HOLIDAY_RANGE}))))', fmt=DATE, align="center")
    put(ws, f"J{r}", f'=IF(OR(I{r}="",{days}=""),"",WORKDAY(I{r},{days}-1,{HOLIDAY_RANGE}))', fmt=DATE, align="center")
    if row.payment_index is not None:
        put(ws, f"K{r}", f'="Đợt {row.payment_index + 1} — "&{SHEET_PAYMENT}!$G${pay.schedule_first_row + row.payment_index}', color=MUTED, size=9)
    else:
        put(ws, f"K{r}", None, color=MUTED, size=9)
    if lay:
        _write_staffing_cells(ws, r, row, lay)
    ws.row_dimensions[r].height = 30


def _write_total(ctx: BuildContext, ws, l0: int, l1: int, lay: StaffingLayout | None) -> int:
    pay = ctx.require_payment()
    r = l1 + 1
    for col in "ACDEHIK" + (f"{COL_COMPUTED}{COL_SOURCE}" if lay else ""):
        put(ws, f"{col}{r}", None, fill=FILL_TOTAL)
    put(ws, f"B{r}", "Cộng", bold=True, fill=FILL_TOTAL)
    put(ws, f"F{r}", f"=SUM(F{l0}:F{l1})", bold=True, fill=FILL_TOTAL, fmt=NUM0, align="right")
    days_col = COL_USED if lay else COL_MANUAL  # dòng Cộng cộng số ngày đang dùng (nhập tay hoặc tính từ nhân lực)
    put(ws, f"G{r}", f"=SUM({days_col}{l0}:{days_col}{l1})", bold=True, fill=FILL_TOTAL, fmt=NUM, align="right")
    if lay:
        put(ws, f"{COL_USED}{r}", f"=SUM({COL_USED}{l0}:{COL_USED}{l1})", bold=True, fill=FILL_TOTAL, fmt=NUM, align="right")
    put(ws, f"J{r}", f'=IF(COUNT(J{l0}:J{l1})=0,"",MAX(J{l0}:J{l1}))', bold=True, fill=FILL_TOTAL, fmt=DATE, align="center")
    r += 1
    quote_total_row = pay.quote_total_row or pay.total_row  # tổng các dòng báo giá (không gồm phát sinh)
    put(ws, f"B{r}", "Kiểm: cộng giá trị trừ tổng các dòng báo giá ở sheet THANH_TOAN (phải = 0)", color=MUTED)
    put(ws, f"F{r}", f"=ROUND(F{r - 1}-{SHEET_PAYMENT}!$L${quote_total_row},0)", fmt=NUM0, align="right", color=MUTED)
    r += 1
    # Kiểm đầu vào (T27): số ngày nhập tay là số nguyên ≥ 1; bước đứng trước là số thứ tự trong bảng (để trống được).
    # Giám khảo T38: ô ngày bắt đầu và ô ngày nghỉ có chữ thì bảng lấy chữ làm ngày (hoặc ra lỗi) mà không ai báo → thêm hai điều kiện.
    days, steps = f"G{l0}:G{l1}", f"H{l0}:H{l1}"
    start = f"${START_CELL[0]}${START_CELL[1:]}"
    # Vòng 2 của giám khảo: ngày bắt đầu = −5 làm 17 ô lỗi mà Kiểm vẫn hợp lệ → ngày phải là SỐ NGUYÊN TỪ 1 (ô ngày bắt đầu và từng ô ngày nghỉ).
    bad_dates = (f'AND({start}<>"",IFERROR(OR(NOT(ISNUMBER({start})),{start}<1,{start}<>INT({start})),TRUE)),'
                 f'COUNTA({HOLIDAY_RANGE})<>COUNT({HOLIDAY_RANGE}),AND(COUNT({HOLIDAY_RANGE})>0,MIN({HOLIDAY_RANGE})<1),'
                 f'SUMPRODUCT(--({HOLIDAY_RANGE}<>INT({HOLIDAY_RANGE})))>0')
    put(ws, f"B{r}", ROADMAP_INPUT_LABEL, color=MUTED)
    # IFERROR: chữ trong ô số làm INT() lỗi → cũng là nhập sai
    put(ws, f"F{r}", (f"=IF(IFERROR(OR({bad_dates},AND(COUNT({days})>0,MIN({days})<1),SUMPRODUCT(--({days}<>INT({days})))>0,"
                      f"AND(COUNT({steps})>0,MIN({steps})<1),MAX({steps})>ROWS({steps}),SUMPRODUCT(--({steps}<>INT({steps})))>0),TRUE),"
                      f'"{ROADMAP_INPUT_MISMATCH}","{CHECK_OK}")'), bold=True)
    ws.row_dimensions[r].height = 30
    ctx.register_check(CHECK_ROADMAP_INPUT, SHEET_ROADMAP, f"F{r}", CHECK_OK, "LO_TRINH đầu vào")
    red_if_mismatch(ws, f"F{r}")
    return r


# ---------------------------------------------------------------- bảng NHÂN LỰC
def staffing_check_formula(lay: StaffingLayout) -> str:
    """LỆCH khi ô đã nhập sai: năng suất ≤ 0 hay chữ, số người ≤ 0, lẻ hay chữ, hệ số lặp ngoài 0–1, ngày công trục đứng âm. Ô trống không sai."""
    p = f"D{lay.first_code_row}:D{lay.last_code_row}"
    n = f"E{lay.first_code_row}:E{lay.last_code_row}"
    f, g = f"D{lay.repeat_row}", f"D{lay.riser_row}"
    conds = (
        f'SUMPRODUCT(({p}<>"")*(1-ISNUMBER({p})*({p}>0)))>0',
        f'SUMPRODUCT(({n}<>"")*(1-ISNUMBER({n})*({n}>0)*({n}=INT({n}))))>0',  # chữ làm INT() lỗi → IFERROR coi là sai
        f'AND({f}<>"",NOT(IF(ISNUMBER({f}),AND({f}>=0,{f}<=1),FALSE)))',
        f'AND({g}<>"",NOT(IF(ISNUMBER({g}),{g}>=0,FALSE)))',
    )
    return f'=IF(IFERROR(OR({",".join(conds)}),TRUE),"{STAFFING_MISMATCH}","{CHECK_OK}")'


def _header_cells(ws, row: int, cols: str, labels: tuple[str, ...]) -> None:
    for col, text in zip(cols, labels):
        put(ws, f"{col}{row}", text, bold=True, color=WHITE, fill=FILL_HEADER, align="center")
    ws.row_dimensions[row].height = 58


def _write_staffing_table(ctx: BuildContext, ws, spec: RoadmapSpec, lay: StaffingLayout) -> None:
    put(ws, f"B{lay.title_row}", STAFFING_TITLE, bold=True, border=False, wrap=False)
    _header_cells(ws, lay.header_row, "BCDE", STAFFING_TABLE_HEADERS)
    for d in spec.staffing:
        r = lay.code_rows[d.code]
        put(ws, f"B{r}", d.name)
        put(ws, f"C{r}", d.code, color=MUTED, align="center")
        put(ws, f"D{r}", None, fill=FILL_INPUT, align="right")
        put(ws, f"E{r}", None, fill=FILL_INPUT, align="center")
        ctx.register_input(SHEET_ROADMAP, f"D{r}", KIND_NON_NEGATIVE, productivity_label(d.code, d.name))
        ctx.register_input(SHEET_ROADMAP, f"E{r}", KIND_NON_NEGATIVE, people_label(d.code, d.name))
    for r, label, hint, kind in ((lay.repeat_row, LABEL_REPEAT, REPEAT_HINT, KIND_RATIO), (lay.riser_row, LABEL_RISER, RISER_HINT, KIND_NON_NEGATIVE)):
        put(ws, f"B{r}", label, bold=True)
        put(ws, f"C{r}", hint, color=MUTED, size=9)
        put(ws, f"D{r}", None, fill=FILL_INPUT, align="right")
        ws.row_dimensions[r].height = 40
        ctx.register_input(SHEET_ROADMAP, f"D{r}", kind, label)
    r = lay.check_row
    put(ws, f"B{r}", STAFFING_CHECK_LABEL, color=MUTED)
    ws.merge_cells(f"F{r}:K{r}")
    put(ws, f"F{r}", staffing_check_formula(lay), bold=True)
    ws.row_dimensions[r].height = 30
    ctx.register_check(CHECK_ROADMAP_STAFFING, SHEET_ROADMAP, f"F{r}", CHECK_OK, STAFFING_CHECK_SHORT)
    red_if_mismatch(ws, f"F{r}")


def _write_notes(ws, r: int, notes: tuple[str, ...]) -> None:
    for k, text in enumerate(notes):
        ws.merge_cells(f"B{r + k}:K{r + k}")
        put(ws, f"B{r + k}", text, color=MUTED, size=9, border=False)
        ws.row_dimensions[r + k].height = 26 if len(text) < 260 else 40


def _add_validations(ws, l0: int, l1: int, n_rows: int, lay: StaffingLayout | None) -> None:
    dv_days = DataValidation(type="whole", operator="greaterThanOrEqual", formula1="1", allow_blank=True, showErrorMessage=True, errorTitle="Số ngày",
                             error="Nhập số ngày làm việc nguyên, từ 1 trở lên.")
    dv_step = DataValidation(type="whole", operator="between", formula1="1", formula2=str(n_rows), allow_blank=True, showErrorMessage=True,
                             errorTitle="Bước đứng trước", error="Nhập số thứ tự một bước trong bảng.")
    dv_date = DataValidation(type="date", operator="greaterThan", formula1="36526", allow_blank=True, showErrorMessage=True, errorTitle="Ngày bắt đầu",
                             error="Nhập ngày dạng dd/mm/yyyy.")
    for dv in (dv_days, dv_step, dv_date):
        ws.add_data_validation(dv)
    dv_days.add(f"G{l0}:G{l1}")
    dv_step.add(f"H{l0}:H{l1}")
    dv_date.add(START_CELL)
    dv_date.add(HOLIDAY_RANGE.replace("$", ""))
    if lay:
        _add_staffing_validations(ws, lay)


def _add_staffing_validations(ws, lay: StaffingLayout) -> None:
    """Kiểm tra nhập cho bảng NHÂN LỰC (dán số hay ghi qua COM lọt thì ô Kiểm nhân lực bắt)."""
    a, b = lay.first_code_row, lay.last_code_row
    specs = (
        (DataValidation(type="decimal", operator="greaterThan", formula1="0", allow_blank=True, showErrorMessage=True, errorTitle="Năng suất",
                        error="Nhập năng suất là số lớn hơn 0 (m² sàn mỗi người mỗi ngày)."), f"D{a}:D{b}"),
        (DataValidation(type="whole", operator="greaterThanOrEqual", formula1="1", allow_blank=True, showErrorMessage=True, errorTitle="Số người",
                        error="Nhập số người nguyên, từ 1 trở lên."), f"E{a}:E{b}"),
        (DataValidation(type="decimal", operator="between", formula1="0", formula2="1", allow_blank=True, showErrorMessage=True, errorTitle="Hệ số lặp",
                        error="Nhập hệ số từ 0 đến 1 (1 = các tầng lặp lại tính đủ)."), f"D{lay.repeat_row}"),
        (DataValidation(type="decimal", operator="greaterThanOrEqual", formula1="0", allow_blank=True, showErrorMessage=True, errorTitle="Ngày công",
                        error="Nhập số ngày công không âm cho một gói trục đứng."), f"D{lay.riser_row}"),
    )
    for dv, ref in specs:
        ws.add_data_validation(dv)
        dv.add(ref)
