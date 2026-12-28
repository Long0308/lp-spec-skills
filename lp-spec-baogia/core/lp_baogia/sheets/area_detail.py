# -*- coding: utf-8 -*-
"""Sheet CHI_TIET_KHU_VUC: tiền dựng mô hình từng hệ theo tầng (phương án gốc: dựng toàn bộ),
tổng hợp theo khối và theo nhóm mặt bằng khối tháp."""
from __future__ import annotations

from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from ..context import KIND_NON_NEGATIVE, BuildContext
from ..names import SHEET_AREA, SHEET_AREA_DETAIL
from ..styles import ACCENT, FILL_INPUT, FILL_TOTAL, MUTED, NUM, cols, header, put, title, widths

SHEET_INDEX = 3  # vị trí tạm khi tạo; thứ tự cuối do finalize quyết định
FIRST_ROW = 5
UNITS_FIRST_COL = 7  # cột G: số căn tháp đầu tiên
TOWER_GROUPS_TITLE = "NHÓM MẶT BẰNG KHỐI THÁP — HÀNH LANG ĐIỂN HÌNH"
TOWER_GROUPS_TOTAL = "Cộng khối tháp"
TYPICAL = "Hành lang điển hình"
SINGLE = "Hành lang riêng"


class Columns:
    """Chữ cột của bảng theo số tháp và số cột giá của dự án."""

    def __init__(self, n_towers: int, n_systems: int) -> None:
        self.units = cols(UNITS_FIRST_COL, UNITS_FIRST_COL + n_towers - 1)  # G, H
        self.units_total = get_column_letter(UNITS_FIRST_COL + n_towers)  # I
        price0 = UNITS_FIRST_COL + n_towers + 1  # J
        self.prices = cols(price0, price0 + n_systems - 1)  # J..O
        self.mep = self.prices[2:]  # L..O (bỏ 2 cột xây dựng)
        self.mep_total = get_column_letter(price0 + n_systems)  # P
        self.row_total = get_column_letter(price0 + n_systems + 1)  # Q
        self.area = "F"
        # mọi cột số từ m² sàn tới cột cộng cuối
        self.numeric = cols(6, price0 + n_systems + 1)  # F..Q


def _headers(ctx: BuildContext, first: tuple[str, ...], last_label: str, area_label: str, suffix: str = "") -> tuple[str, ...]:
    spec = ctx.project.area_detail
    towers = tuple(f"Căn tháp {t}{suffix}" for t in ctx.project.area.tower_names)
    systems = tuple(label for _code, label in spec.system_columns)
    n_mep = len(spec.system_columns) - 2
    return first + (area_label, *towers, "Tổng căn", *systems, f"Cộng {n_mep} hệ cơ điện (đ)", last_label)


def price_code_at(ctx: BuildContext, code: str, block: str) -> str:
    """Mã đơn giá của một cột tại một khối: hệ cơ điện có thể có đơn giá riêng theo khối, kiến trúc và kết cấu thì không."""
    return ctx.project.system_price_code(code, block) if code in ctx.shape.system_codes else code


def build(ctx: BuildContext) -> None:
    spec = ctx.project.area_detail
    area = ctx.project.area
    c = Columns(len(area.tower_names), len(spec.system_columns))
    ws = ctx.wb.create_sheet(SHEET_AREA_DETAIL, SHEET_INDEX)
    title(ws, spec.text.title, spec.text.subtitle, c.row_total)
    header(ws, 4, _headers(ctx, ("STT", "Tầng", "Khối", "Nhóm mặt bằng cơ điện", "Loại mặt bằng"), "Cộng tầng (đ)", "m² sàn"))
    ws.row_dimensions[4].height = 44
    last, total_row = _write_floors(ctx, ws, c)
    r = _write_checks(ctx, ws, c, total_row)
    r = _write_blocks(ctx, ws, c, r + 2, last)
    r = _write_tower_groups(ctx, ws, c, r + 2, last)
    _write_notes(ws, r + 2, spec.notes, c.row_total)
    widths(ws, (6, 18, 11, 22, 20, 12, 9, 9, 9, 15, 15, 16, 16, 15, 16, 17, 17))
    ws.freeze_panes = "C5"


def _write_floors(ctx: BuildContext, ws: Worksheet, c: Columns) -> tuple[int, int]:
    """Một dòng một tầng + dòng TỔNG CỘNG. Trả về (dòng tầng cuối, dòng tổng)."""
    area = ctx.project.area
    spec = ctx.project.area_detail
    d0, d1 = ctx.floor_first_row, ctx.floor_last_row
    for i, fl in enumerate(area.floors):
        r = FIRST_ROW + i
        rd = d0 + i
        put(ws, f"A{r}", i + 1, align="center")
        put(ws, f"B{r}", f"={SHEET_AREA}!B{rd}")
        put(ws, f"C{r}", f"={SHEET_AREA}!C{rd}")
        put(ws, f"D{r}", f"={SHEET_AREA}!D{rd}")
        count = f"COUNTIF({SHEET_AREA}!$D${d0}:$D${d1},{SHEET_AREA}!D{rd})"
        put(ws, f"E{r}", f'=IF({count}>1,"Điển hình ("&{count}&" tầng)","Riêng")')
        put(ws, f"{c.area}{r}", f"={SHEET_AREA}!H{rd}", fmt=NUM, align="right")
        units = area.units_by_tower.get(fl.name)
        for j, col in enumerate(c.units):
            # số căn từng tháp là dữ liệu nguồn (bảng cơ cấu căn hộ) nên là ô nhập
            put(ws, f"{col}{r}", units[j] if units else None, fill=FILL_INPUT, fmt=NUM, align="right")
        # một tháp thì "=G5" cho chữ chạy xuyên qua (gõ chữ vào số căn không ra lỗi, máy thử sai thấy IM LẶNG); thêm "+0" để chữ ra #VALUE! như nhiều tháp
        put(ws, f"{c.units_total}{r}", "=" + "+".join(f"{col}{r}" for col in c.units) + ("+0" if len(c.units) == 1 else ""), fmt=NUM, align="right")
        for col, (code, _label) in zip(c.prices, spec.system_columns):
            put(ws, f"{col}{r}", f"=${c.area}{r}*{ctx.price_refs[price_code_at(ctx, code, fl.block)]}", fmt=NUM, align="right")
        put(ws, f"{c.mep_total}{r}", f"=SUM({c.mep[0]}{r}:{c.mep[-1]}{r})", fmt=NUM, align="right")
        put(ws, f"{c.row_total}{r}", f"={c.prices[0]}{r}+{c.prices[1]}{r}+{c.mep_total}{r}", bold=True, fmt=NUM, align="right")
    last = FIRST_ROW + len(area.floors) - 1
    ctx.register_input(ws.title, f"{c.units[0]}{FIRST_ROW}:{c.units[-1]}{last}", KIND_NON_NEGATIVE, "Số căn từng tháp mỗi tầng (đối chiếu, không vào tiền)")
    total_row = last + 1
    put(ws, f"B{total_row}", "TỔNG CỘNG", bold=True, fill=FILL_TOTAL)
    for col in "ACDE":
        put(ws, f"{col}{total_row}", None, fill=FILL_TOTAL)
    for col in c.numeric:
        put(ws, f"{col}{total_row}", f"=SUM({col}{FIRST_ROW}:{col}{last})", bold=True, fill=FILL_TOTAL, fmt=NUM, align="right")
    return last, total_row


def _write_checks(ctx: BuildContext, ws: Worksheet, c: Columns, total_row: int) -> int:
    """Dòng kiểm chéo với phương án gốc (Project.reference_number: dựng đủ, không giảm trừ) và với số căn ở DIEN_TICH. Bảng chỉ cộng phần dựng mô hình
    nên cộng trả lại các khoản không theo tầng của phương án gốc: chi phí theo gói, phối hợp và trục đứng (nếu phương án gốc có)."""
    full_option = ctx.require_options()[ctx.project.reference_number - 1]
    r = total_row + 1
    packages = "".join(f"+{ctx.price_refs[qty]}*{ctx.price_refs[price]}" for qty, price in ctx.project.package_price_codes)
    services = ctx.project.service_items_of(ctx.project.options[ctx.project.reference_number - 1])
    packages += "".join(f"+({str(ctx.resolve(it.quantity)).lstrip('=')})*({str(ctx.resolve(it.price)).lstrip('=')})" for it in services)
    left_out = [name for name, present in (("chi phí theo gói", ctx.project.package_price_codes), ("bản vẽ combine, trục đứng", services)) if present]
    aside = f" không kể {', '.join(left_out)}" if left_out else ""
    put(ws, f"B{r}", f"Kiểm: cộng bảng này trừ tổng Option {ctx.project.reference_number}{aside} (phải = 0)", color=MUTED)
    put(ws, f"{c.row_total}{r}", f"=ROUND({c.row_total}{total_row}-{full_option.subtotal_ref}{packages},0)", fmt=NUM, align="right", color=MUTED)
    put(ws, f"{c.units[-1]}{r}", "Kiểm số căn với DIEN_TICH (phải = 0)", color=MUTED, border=False, wrap=False)
    put(ws, f"{c.units_total}{r}", f"=ROUND({c.units_total}{total_row}-{SHEET_AREA}!I{ctx.floor_total_row},0)", fmt=NUM, align="right", color=MUTED)
    return r


def _write_blocks(ctx: BuildContext, ws: Worksheet, c: Columns, r: int, last: int) -> int:
    """TỔNG HỢP THEO KHỐI bằng SUMIF theo cột Khối. Trả về dòng Cộng."""
    blocks = ctx.project.area.blocks
    put(ws, f"B{r}", "TỔNG HỢP THEO KHỐI", bold=True, color=ACCENT, border=False)
    r += 1
    header(ws, r, _headers(ctx, ("", "Khối", "Số tầng", "Số mặt bằng khác nhau", ""), "Cộng khối (đ)", "m² sàn"))
    ws.row_dimensions[r].height = 44
    k0 = r + 1
    for k, blk in enumerate(blocks):
        rr = k0 + k
        put(ws, f"A{rr}", None)
        put(ws, f"B{rr}", blk.name, bold=True)
        put(ws, f"C{rr}", f"={SHEET_AREA}!C{ctx.block_rows[blk.name]}", fmt=NUM, align="right")
        put(ws, f"D{rr}", f"={SHEET_AREA}!D{ctx.block_rows[blk.name]}", fmt=NUM, align="right")
        put(ws, f"E{rr}", None)
        for col in c.numeric:
            put(ws, f"{col}{rr}", f"=SUMIF($C${FIRST_ROW}:$C${last},$B{rr},{col}${FIRST_ROW}:{col}${last})", fmt=NUM, align="right")
    rr = k0 + len(blocks)
    put(ws, f"B{rr}", "Cộng", bold=True, fill=FILL_TOTAL)
    for col in "AE":
        put(ws, f"{col}{rr}", None, fill=FILL_TOTAL)
    for col in ["C", "D", *c.numeric]:
        put(ws, f"{col}{rr}", f"=SUM({col}{k0}:{col}{rr - 1})", bold=True, fill=FILL_TOTAL, fmt=NUM, align="right")
    return rr


def _write_tower_groups(ctx: BuildContext, ws: Worksheet, c: Columns, r: int, last: int) -> int:
    """Nhóm mặt bằng khối tháp: số tầng, loại hành lang, m² và số căn cả nhóm. Trả về dòng cuối."""
    groups = ctx.tower_groups()
    towers = tuple(f"Căn tháp {t} (cả nhóm)" for t in ctx.project.area.tower_names)
    put(ws, f"B{r}", TOWER_GROUPS_TITLE, bold=True, color=ACCENT, border=False)
    r += 1
    header(ws, r, ("", "Nhóm mặt bằng", "Số tầng", "Loại", "", "m² sàn cả nhóm", *towers, "Tổng căn"))
    ws.row_dimensions[r].height = 44
    n0 = r + 1
    sum_cols = [c.area, *c.units, c.units_total]
    for k, group in enumerate(groups):
        rr = n0 + k
        put(ws, f"A{rr}", k + 1, align="center")
        put(ws, f"B{rr}", group, bold=True)
        put(ws, f"C{rr}", f"=COUNTIF($D${FIRST_ROW}:$D${last},$B{rr})", fmt=NUM, align="right")
        put(ws, f"D{rr}", f'=IF(C{rr}>1,"{TYPICAL}","{SINGLE}")')
        put(ws, f"E{rr}", None)
        for col in sum_cols:
            put(ws, f"{col}{rr}", f"=SUMIF($D${FIRST_ROW}:$D${last},$B{rr},{col}${FIRST_ROW}:{col}${last})", fmt=NUM, align="right")
    rr = n0 + len(groups)
    put(ws, f"B{rr}", TOWER_GROUPS_TOTAL, bold=True, fill=FILL_TOTAL)
    for col in "ADE":
        put(ws, f"{col}{rr}", None, fill=FILL_TOTAL)
    for col in ["C", *sum_cols]:
        put(ws, f"{col}{rr}", f"=SUM({col}{n0}:{col}{rr - 1})", bold=True, fill=FILL_TOTAL, fmt=NUM, align="right")
    r = rr + 1
    put(ws, f"B{r}", "Số nhóm điển hình / số nhóm riêng", color=MUTED)
    put(ws, f"C{r}", f'=COUNTIF(D{n0}:D{rr - 1},"{TYPICAL}")&" / "&COUNTIF(D{n0}:D{rr - 1},"{SINGLE}")', align="right", color=MUTED)
    return r


def _write_notes(ws: Worksheet, r: int, notes: tuple[str, ...], last_col: str) -> None:
    for k, text in enumerate(notes):
        ws.merge_cells(f"B{r + k}:{last_col}{r + k}")
        put(ws, f"B{r + k}", text, color=MUTED, size=9, border=False)
        ws.row_dimensions[r + k].height = 26
