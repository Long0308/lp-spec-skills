# -*- coding: utf-8 -*-
"""Sheet PHAM_VI: bảng 1 phạm vi theo khu vực và phương án; bảng 2 đối tượng mô
hình theo bộ môn; bảng 3 (nếu dự án khai) ranh giới công việc: đã gồm, không gồm."""
from __future__ import annotations

from collections.abc import Sequence

from openpyxl.utils import get_column_letter

from ..context import BuildContext
from ..names import SHEET_AREA, SHEET_SCOPE
from ..styles import ACCENT, BORDER, FILL_DIFF, FILL_TOTAL, MUTED, NUM, NUM0, fit_height, header, put, title, widths

FIRST_OPTION_COL = 6  # cột F: phương án đầu; các phương án kế tiếp liền sau
TABLE1_FIXED_HEADERS = ("STT", "Khu vực", "m² sàn", "Số căn", "Phòng kỹ thuật, trục, khu vực đọc trên mặt bằng cơ điện")
TABLE2_FIXED_HEADERS = ("STT", "Bộ môn", "Đơn giá (đ/m²)", "", "Đối tượng mô hình")
DOCUMENTS_HEADER = "Hồ sơ đầu vào, căn cứ"
MEP_LOD_PREFIX = "Mức chi tiết cơ điện — "
BOUNDARY_HEADERS = ("STT", "Hạng mục", "Đã gồm trong giá", "", "", "Không gồm", "Căn cứ")
BOUNDARY_WIDTHS = (24, 93, 44, 50)


def option_cols(n_options: int) -> tuple[str, ...]:
    return tuple(get_column_letter(FIRST_OPTION_COL + k) for k in range(n_options))


def table1_headers(n_options: int) -> tuple[str, ...]:
    return (*TABLE1_FIXED_HEADERS, *(f"Option {k}" for k in range(1, n_options + 1)))


def table2_headers(n_options: int) -> tuple[str, ...]:
    """Cột "Hồ sơ đầu vào, căn cứ" trải qua mọi cột phương án (gộp ô)."""
    return (*TABLE2_FIXED_HEADERS, DOCUMENTS_HEADER, *([""] * (n_options - 1)))


def column_widths(n_options: int) -> tuple[float, ...]:
    """Cột phương án rộng 44; cột phương án thứ hai (thường là phương án rút gọn, chữ dài nhất) rộng 50."""
    return (6, 24, 14, 9, 70, *(50 if k == 1 else 44 for k in range(n_options)))


def _merge_documents(ws, r: int, n_options: int) -> None:
    cols = option_cols(n_options)
    if len(cols) > 1:
        ws.merge_cells(f"{cols[0]}{r}:{cols[-1]}{r}")


def build(ctx: BuildContext) -> None:
    spec = ctx.project.scope
    n = ctx.project.n_options
    ws = ctx.wb.create_sheet(SHEET_SCOPE)
    title(ws, spec.text.title, spec.text.subtitle, option_cols(n)[-1])
    put(ws, "A3", spec.table1_title, bold=True, color=ACCENT, border=False, wrap=False)
    header(ws, 4, table1_headers(n))
    r = _write_regions(ctx, ws, 5)
    r = _write_total(ctx, ws, r)
    r = _write_disciplines(ctx, ws, r + 2)
    if spec.boundaries:
        _write_boundaries(ctx, ws, r + 2)
    widths(ws, column_widths(n))
    ws.freeze_panes = "C5"


def _write_regions(ctx: BuildContext, ws, r: int) -> int:
    """Một dòng một khu vực (theo danh sách phòng máy ở HO_SO_BAN_VE) + dòng trục đứng."""
    spec = ctx.project.scope
    rooms = ctx.project.drawings.rooms
    regions = {rg.name: rg for rg in spec.regions}
    if [rm.floor for rm in rooms] != list(regions):
        raise ValueError(f"Dự án {ctx.project.code}: khu vực của PHAM_VI phải trùng danh sách phòng máy ở HO_SO_BAN_VE")
    for k, room in enumerate(rooms, 1):
        region = regions[room.floor]
        a = ctx.floor_row(region.floors[0])
        b = ctx.floor_row(region.floors[-1])
        texts = spec.texts_by_kind[region.kind]
        put(ws, f"A{r}", k, align="center")
        put(ws, f"B{r}", room.floor, bold=True)
        put(ws, f"C{r}", f"=SUM({SHEET_AREA}!$H${a}:$H${b})", fmt=NUM, align="right")
        put(ws, f"D{r}", f"=SUM({SHEET_AREA}!$I${a}:$I${b})", fmt=NUM0, align="right")
        put(ws, f"E{r}", room.rooms)
        for col, v in zip(option_cols(ctx.project.n_options), texts):
            put(ws, f"{col}{r}", v)
        _mark_differences(ctx, ws, r, texts)
        fit_height(ws, r, [room.rooms, texts[min(1, len(texts) - 1)]], [64, 40])
        r += 1
    name, desc, *option_texts = spec.riser_row
    put(ws, f"A{r}", len(rooms) + 1, align="center")
    put(ws, f"B{r}", name, bold=True)
    put(ws, f"C{r}", None)
    put(ws, f"D{r}", None)
    put(ws, f"E{r}", desc)
    for col, text in zip(option_cols(ctx.project.n_options), option_texts):
        put(ws, f"{col}{r}", text)
    _mark_differences(ctx, ws, r, option_texts)
    ws.row_dimensions[r].height = 30
    return r + 1


def _mark_differences(ctx: BuildContext, ws, r: int, texts: Sequence[str]) -> None:
    """Tô ô của hai phương án được so (QUOTE_FORM.compare) khi câu phạm vi khác nhau."""
    pair = ctx.project.quote_form.compare
    if pair and texts[pair.options[0] - 1] != texts[pair.options[1] - 1]:
        for k in pair.options:
            ws[f"{option_cols(ctx.project.n_options)[k - 1]}{r}"].fill = FILL_DIFF


def _write_total(ctx: BuildContext, ws, r: int) -> int:
    put(ws, f"A{r}", None, fill=FILL_TOTAL)
    put(ws, f"B{r}", "Cộng", bold=True, fill=FILL_TOTAL)
    put(ws, f"C{r}", f"=SUM(C5:C{r - 1})", bold=True, fill=FILL_TOTAL, fmt=NUM, align="right")
    put(ws, f"D{r}", f"=SUM(D5:D{r - 1})", bold=True, fill=FILL_TOTAL, fmt=NUM, align="right")
    put(ws, f"E{r}", f'=IF(AND(C{r}={ctx.total_area_ref},D{r}={SHEET_AREA}!$I${ctx.floor_total_row}),"Khớp sheet DIEN_TICH","LỆCH so với sheet DIEN_TICH")',
        color=MUTED, size=9, fill=FILL_TOTAL)
    for col in option_cols(ctx.project.n_options):
        put(ws, f"{col}{r}", None, fill=FILL_TOTAL)
    return r


def _write_disciplines(ctx: BuildContext, ws, r: int) -> int:
    """Bảng 2: bộ môn, đơn giá (tham chiếu DON_GIA), đối tượng mô hình, hồ sơ căn cứ."""
    spec = ctx.project.scope
    disciplines = (*ctx.project.construction, *ctx.project.mep_systems)
    n = ctx.project.n_options
    cols = option_cols(n)
    put(ws, f"A{r}", spec.table2_title, bold=True, color=ACCENT, border=False, wrap=False)
    r += 1
    own = ctx.project.unit_price.block_prices
    if len(own) > 1:
        raise ValueError("PHAM_VI chỉ có một cột cho đơn giá riêng theo khối; dự án khai nhiều hơn một khối thì phải thêm cột")
    headers = table2_headers(n)
    header(ws, r, (*headers[:3], f"Riêng {own[0].block[:1].lower()}{own[0].block[1:]}", *headers[4:]) if own else headers)
    _merge_documents(ws, r, n)
    for k, d in enumerate(disciplines, 1):
        r += 1
        put(ws, f"A{r}", k, align="center")
        put(ws, f"B{r}", d.name, bold=True)
        put(ws, f"C{r}", f"={ctx.price_refs[d.code]}", fmt=NUM, align="right")
        own_price = f"={ctx.price_refs[own[0].code_of(d.code)]}" if own and d.code in ctx.shape.system_codes else None
        put(ws, f"D{r}", own_price, fmt=NUM, align="right")
        put(ws, f"E{r}", d.scope)
        _merge_documents(ws, r, n)
        put(ws, f"{cols[0]}{r}", d.documents, color=MUTED, size=9)
        for col in cols[1:]:
            ws[f"{col}{r}"].border = BORDER
        fit_height(ws, r, [d.scope, d.documents], [64, 110])
    r += 1
    ws.merge_cells(f"B{r}:{cols[-1]}{r}")
    put(ws, f"B{r}", MEP_LOD_PREFIX + ctx.project.breakdown.lod_mep, color=MUTED, size=9, border=False)
    ws.row_dimensions[r].height = 30
    return r


def _write_boundaries(ctx: BuildContext, ws, r: int) -> int:
    """Bảng 3: mỗi dòng một ranh giới; cột phương án đầu chứa phần không gồm, các cột sau gộp thành căn cứ."""
    spec = ctx.project.scope
    cols = option_cols(ctx.project.n_options)
    excluded, basis = cols[0], cols[1] if len(cols) > 1 else get_column_letter(FIRST_OPTION_COL + 1)
    put(ws, f"A{r}", spec.table3_title, bold=True, color=ACCENT, border=False, wrap=False)
    r += 1
    header(ws, r, (*BOUNDARY_HEADERS, *([""] * (len(cols) - 2))))
    ws.merge_cells(f"C{r}:E{r}")
    if len(cols) > 2:
        ws.merge_cells(f"{basis}{r}:{cols[-1]}{r}")
    for k, row in enumerate(spec.boundaries, 1):
        r += 1
        put(ws, f"A{r}", k, align="center")
        put(ws, f"B{r}", row.item, bold=True)
        ws.merge_cells(f"C{r}:E{r}")
        put(ws, f"C{r}", row.included)
        for col in "DE":
            ws[f"{col}{r}"].border = BORDER
        put(ws, f"{excluded}{r}", row.excluded)
        if len(cols) > 2:
            ws.merge_cells(f"{basis}{r}:{cols[-1]}{r}")
            for col in cols[2:]:
                ws[f"{col}{r}"].border = BORDER
        put(ws, f"{basis}{r}", row.basis, color=MUTED, size=9)
        fit_height(ws, r, [row.item, row.included, row.excluded, row.basis], list(BOUNDARY_WIDTHS))
    return r
