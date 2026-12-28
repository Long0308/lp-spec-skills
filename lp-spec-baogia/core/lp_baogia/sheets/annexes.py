# -*- coding: utf-8 -*-
"""Các sheet phụ lục: CAU_HOI, QUY_TRINH, KIEM_KTKC, HO_SO_BAN_VE, DIEU_KIEN, THAM_CHIEU_GIA."""
from __future__ import annotations

from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from ..context import KIND_TEXT, BuildContext
from ..names import SHEET_AREA, SHEET_CHECK_KTKC, SHEET_CONDITIONS, SHEET_DRAWINGS, SHEET_PRICE_REFS, SHEET_PROCESS, SHEET_QUESTIONS
from ..project import CheckRow, PackageSection, PlanSheetTable, ProcessRow, QuestionRow
from ..styles import ACCENT, BAD, BORDER, FILL_INPUT, FILL_SECTION, FILL_TOTAL, GOOD, MUTED, NUM, TEXT, fit_height, header, put, title, widths

QUESTION_HEADERS = ("TT", "Nội dung", "Câu hỏi làm rõ", "Vì sao phải hỏi (quan sát từ hồ sơ)", "Ảnh hưởng tới giá", "Giả định đang dùng nếu chưa có trả lời", "Căn cứ sổ tay", "Chủ đầu tư trả lời")
QUESTION_WIDTHS = (5, 22, 52, 44, 34, 40, 24, 46)
ANSWER_COL = "H"  # ô nhập: câu trả lời của Chủ đầu tư
PROCESS_HEADERS = ("Bước", "Việc phải làm", "Nội dung theo sổ tay", "Sản phẩm", "Ai làm", "Mục sổ tay")
PROCESS_WIDTHS = (12, 26, 70, 34, 30, 20)
CHECK_HEADERS = ("TT", "Hạng mục kiểm", "Kết quả", "Chi tiết", "Việc đề nghị")
CHECK_WIDTHS = (5, 24, 13, 80, 50)
CHECK_GOOD = ("ĐẠT", "DÙNG ĐƯỢC")
CHECK_BAD = "THIẾU"
DRAWING_HEADERS = ("Bộ hồ sơ", "Số tờ PDF", "Số DWG", "Sơ đồ nguyên lý", "Mặt bằng", "Chi tiết căn hộ", "Chi tiết lắp đặt", "Nhận xét")
DRAWING_WIDTHS = (30, 11, 10, 13, 11, 13, 13, 92)
REMARK_MISSING_PREFIX = "KHÔNG CÓ"
PLAN_HEADER = "Nhóm mặt bằng (tầng)"
PLAN_REMARK_HEADER = "Loại mặt bằng (đếm ở DIEN_TICH cột D) và ghi chú"
PLAN_SHEET_MISSING = "THIẾU"
ROOMS_HEADER = "Phòng kỹ thuật, trục, khu vực có trên mặt bằng"
CONDITION_WIDTHS = (80, 80)
PRICE_REF_WIDTHS = (30, 46, 9, 15, 15, 16, 62)
TIER_BOLD_PREFIXES = ("Cộng", "Bình quân")


def build(ctx: BuildContext) -> None:
    """Các phụ lục không phụ thuộc sheet khác. DIEU_KIEN dựng riêng (build_conditions)
    sau THANH_TOAN vì có công thức lấy tỷ lệ các đợt."""
    build_questions(ctx)
    build_process(ctx)
    build_check_ktkc(ctx)
    build_drawings(ctx)
    build_price_refs(ctx)


# ---------------------------------------------------------------- CAU_HOI
def build_questions(ctx: BuildContext) -> None:
    spec = ctx.project.questions
    ws = ctx.wb.create_sheet(SHEET_QUESTIONS)
    title(ws, spec.text.title, spec.text.subtitle, ANSWER_COL)
    header(ws, 4, QUESTION_HEADERS)
    r, group = 4, ""
    for k, row in enumerate(spec.rows, 1):
        assert isinstance(row, QuestionRow)
        r += 1
        if row.group != group:
            group = row.group
            for col in "BCDEFGH":
                put(ws, f"{col}{r}", None, fill=FILL_SECTION)
            put(ws, f"A{r}", group, bold=True, color=ACCENT, fill=FILL_SECTION, wrap=False)
            r += 1
        values = (row.topic, row.question, row.reason, row.impact, row.assumption, row.basis)
        put(ws, f"A{r}", k, align="center")
        for col, v in zip("BCDEFG", values):
            put(ws, f"{col}{r}", v, bold=col == "B", color=MUTED if col == "G" else TEXT, size=9 if col == "G" else 10)
        put(ws, f"{ANSWER_COL}{r}", None, fill=FILL_INPUT)
        ctx.register_input(SHEET_QUESTIONS, f"{ANSWER_COL}{r}", KIND_TEXT, f"Trả lời của Chủ đầu tư: {row.topic}")
        fit_height(ws, r, values, QUESTION_WIDTHS[1:-1])
    widths(ws, QUESTION_WIDTHS)
    ws.freeze_panes = "C5"


# ---------------------------------------------------------------- QUY_TRINH
def build_process(ctx: BuildContext) -> None:
    spec = ctx.project.process
    ws = ctx.wb.create_sheet(SHEET_PROCESS)
    title(ws, spec.text.title, spec.text.subtitle, "F")
    header(ws, 4, PROCESS_HEADERS)
    for k, row in enumerate(spec.rows):
        assert isinstance(row, ProcessRow)
        r = 5 + k
        values = (row.step, row.task, row.content, row.product, row.actor, row.reference)
        for col, v in zip("ABCDEF", values):
            put(ws, f"{col}{r}", v, bold=col in "AB", color=MUTED if col == "F" else TEXT, size=9 if col == "F" else 10)
        fit_height(ws, r, values, PROCESS_WIDTHS)
    widths(ws, PROCESS_WIDTHS)
    ws.freeze_panes = "C5"


# ---------------------------------------------------------------- KIEM_KTKC
def build_check_ktkc(ctx: BuildContext) -> None:
    spec = ctx.project.check_ktkc
    ws = ctx.wb.create_sheet(SHEET_CHECK_KTKC)
    title(ws, spec.text.title, spec.text.subtitle, "E")
    header(ws, 4, CHECK_HEADERS)
    for k, row in enumerate(spec.rows, 1):
        assert isinstance(row, CheckRow)
        r = 4 + k
        values = (row.item, row.result, row.detail, row.action)
        put(ws, f"A{r}", k, align="center")
        for col, v in zip("BCDE", values):
            color = TEXT
            if col == "C":
                color = GOOD if v in CHECK_GOOD else (BAD if v == CHECK_BAD else ACCENT)
            put(ws, f"{col}{r}", v, bold=col in "BC", color=color, align="center" if col == "C" else "left")
        fit_height(ws, r, values, [24, 12, 80, 50])
    widths(ws, CHECK_WIDTHS)
    ws.freeze_panes = "C5"


# ---------------------------------------------------------------- HO_SO_BAN_VE
def build_drawings(ctx: BuildContext) -> None:
    spec = ctx.project.drawings
    ws = ctx.wb.create_sheet(SHEET_DRAWINGS)
    title(ws, spec.text.title, spec.text.subtitle, "H")
    header(ws, 4, DRAWING_HEADERS)
    for k, row in enumerate(spec.rows):
        r = 5 + k
        values = (row.name, row.pdf_sheets, row.dwg, row.diagrams, row.plans, row.unit_details, row.install_details, row.remark)
        for j, v in enumerate(values):
            col = get_column_letter(j + 1)
            is_num = 1 <= j <= 6
            color = BAD if (j == 7 and str(v).startswith(REMARK_MISSING_PREFIX)) else TEXT
            put(ws, f"{col}{r}", v, bold=j == 0, fmt=NUM if is_num else None, align="right" if is_num else "left", color=color)
        fit_height(ws, r, [row.name, row.remark], [30, 90])
    r = 5 + len(spec.rows)
    put(ws, f"A{r}", spec.sum_label, bold=True, fill=FILL_TOTAL)
    for col in "BCDEFG":
        put(ws, f"{col}{r}", f"=SUM({col}5:{col}{5 + spec.sum_count - 1})", bold=True, fill=FILL_TOTAL, fmt=NUM, align="right")
    put(ws, f"H{r}", spec.sum_note, fill=FILL_TOTAL, color=MUTED, size=9)
    _write_rooms(ws, r + 2, spec.rooms_title, spec.rooms)
    if spec.plan_sheets is not None:
        _write_plan_sheets(ctx, ws, r + 2 + len(spec.rooms) + 3, spec.plan_sheets)
    widths(ws, DRAWING_WIDTHS)
    ws.freeze_panes = "B5"


def _write_rooms(ws: Worksheet, r: int, heading: str, rooms) -> None:
    put(ws, f"A{r}", heading, bold=True, color=ACCENT, border=False)
    r += 1
    header(ws, r, ("Tầng", "", "", "", "", "", "", ROOMS_HEADER))
    for k, room in enumerate(rooms):
        rr = r + 1 + k
        put(ws, f"A{rr}", room.floor, bold=True)
        ws.merge_cells(f"B{rr}:H{rr}")
        put(ws, f"B{rr}", room.rooms)
        for col in "CDEFGH":
            ws[f"{col}{rr}"].border = BORDER
        ws.row_dimensions[rr].height = max(15, 13.5 * (-(-len(room.rooms) // 150)) + 4)


def _write_plan_sheets(ctx: BuildContext, ws: Worksheet, r: int, table: PlanSheetTable) -> None:
    """Bảng nhóm mặt bằng ↔ số hiệu bản vẽ từng bộ. Nhóm phải khớp cột D của DIEN_TICH; số tầng của nhóm là công thức đếm ở đó."""
    plans = {floor.mep_plan for floor in ctx.project.area.floors}
    listed = [row.plan for row in table.rows]
    if set(listed) != plans or len(listed) != len(plans):
        raise ValueError(f"Dự án {ctx.project.code}: bảng số hiệu bản vẽ lệch nhóm mặt bằng của DIEN_TICH: {sorted(plans.symmetric_difference(listed))}")
    put(ws, f"A{r}", table.title, bold=True, color=ACCENT, border=False)
    r += 1
    sets = (*table.sets, *("",) * (6 - len(table.sets)))
    header(ws, r, (PLAN_HEADER, *sets, PLAN_REMARK_HEADER))
    d0, d1 = ctx.floor_first_row, ctx.floor_last_row
    for k, row in enumerate(table.rows):
        rr = r + 1 + k
        put(ws, f"A{rr}", row.plan, bold=True)
        for j in range(6):
            code = row.sheets[j] if j < len(row.sheets) else None
            missing = code == ""
            put(ws, f"{get_column_letter(2 + j)}{rr}", PLAN_SHEET_MISSING if missing else code, align="center", color=BAD if missing else TEXT)
        count = f"COUNTIF({SHEET_AREA}!$D${d0}:$D${d1},A{rr})"
        tail = f'&". {row.remark}"' if row.remark else ""
        put(ws, f"H{rr}", f'=IF({count}>1,"Điển hình ("&{count}&" tầng)","Tầng riêng"){tail}')
    for k, note in enumerate(table.notes):
        put(ws, f"A{r + 1 + len(table.rows) + k}", note, border=False, color=MUTED, size=9)


# ---------------------------------------------------------------- DIEU_KIEN
def build_conditions(ctx: BuildContext) -> None:
    spec = ctx.project.conditions
    ws = ctx.wb.create_sheet(SHEET_CONDITIONS)
    title(ws, spec.text.title, spec.text.subtitle, "B")
    for k, text in enumerate(spec.items):
        r = 4 + k
        ws.merge_cells(f"A{r}:B{r}")
        # mục bắt đầu bằng "=" là mẫu công thức ghép chữ với số sống (DON_GIA, THANH_TOAN)
        put(ws, f"A{r}", ctx.resolve(text) if text.startswith("=") else text, border=False)
        ws.row_dimensions[r].height = max(18, 13.5 * (-(-len(text) // 150)) + 6)
    widths(ws, CONDITION_WIDTHS)


# ---------------------------------------------------------------- THAM_CHIEU_GIA
def build_price_refs(ctx: BuildContext) -> None:
    spec = ctx.project.price_refs
    ws = ctx.wb.create_sheet(SHEET_PRICE_REFS)
    title(ws, spec.text.title, spec.text.subtitle, "G")
    last = _write_tier_table(ws, 4, spec)
    for section in spec.package_sections:
        last = _write_package_section(ws, last + 2, section)
    widths(ws, PRICE_REF_WIDTHS)
    ws.freeze_panes = "C6"


def _write_tier_table(ws: Worksheet, r: int, spec) -> int:
    """Bảng đơn giá theo bậc; trả về dòng cuối đã ghi."""
    put(ws, f"A{r}", spec.tier_title, bold=True, color=ACCENT, border=False)
    header(ws, r + 1, spec.tier_headers)
    first = r + 2
    for k, row in enumerate(spec.tier_rows):
        rr = first + k
        values = (row.source, row.item, row.unit, row.tier1, row.tier2, row.tier3, row.note)
        for j, v in enumerate(values):
            col = get_column_letter(j + 1)
            is_num = 3 <= j <= 5
            put(ws, f"{col}{rr}", v, bold=j == 1 and str(v).startswith(TIER_BOLD_PREFIXES), fmt=NUM if is_num else None,
                align="right" if is_num else "left", color=MUTED if j in (0, 6) else TEXT, size=9 if j in (0, 6) else 10)
        fit_height(ws, rr, [row.item, row.note], [44, 60])
    return first + len(spec.tier_rows) - 1


def _write_package_section(ws: Worksheet, r0: int, section: PackageSection) -> int:
    """Bảng gói trọn (giá × số lượng) + dòng cộng + chú thích; trả về dòng cuối đã ghi."""
    put(ws, f"A{r0}", section.title, bold=True, color=ACCENT, border=False)
    header(ws, r0 + 1, section.headers)
    first = r0 + 2
    for k, row in enumerate(section.rows):
        r = first + k
        put(ws, f"A{r}", row.source, color=MUTED, size=9)
        put(ws, f"B{r}", row.item)
        put(ws, f"C{r}", row.unit, align="center")
        put(ws, f"D{r}", row.price, fmt=NUM, align="right")
        put(ws, f"E{r}", row.qty, fmt=NUM, align="right")
        put(ws, f"F{r}", f"=D{r}*E{r}", fmt=NUM, align="right")
        put(ws, f"G{r}", row.note, color=MUTED, size=9)
        fit_height(ws, r, [row.source, row.item, row.note], [30, 44, 60])
    total_row = first + len(section.rows)
    put(ws, f"B{total_row}", section.total_label, bold=True, fill=FILL_TOTAL)
    for col in "ACDEG":
        put(ws, f"{col}{total_row}", None, fill=FILL_TOTAL)
    put(ws, f"F{total_row}", f"=SUM(F{first + section.total_from_index}:F{total_row - 1})", bold=True, fill=FILL_TOTAL, fmt=NUM, align="right")
    if not section.footnote:
        return total_row
    ws.merge_cells(f"B{total_row + 1}:G{total_row + 1}")
    put(ws, f"B{total_row + 1}", section.footnote, color=MUTED, size=9, border=False)
    ws.row_dimensions[total_row + 1].height = 28
    return total_row + 1
