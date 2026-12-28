# -*- coding: utf-8 -*-
"""Sheet DIEN_TICH: diện tích sàn theo tầng, bảng tổng hợp theo khối, ghi chú.

T27 (giám khảo vòng 10): diện tích từng tầng là số nguồn có thể bị sửa (H7 = 0 làm hai phương án tụt tiền mà
không ô nào báo) nên có dòng Kiểm diện tích: mỗi tầng là số > 0, diện tích thành phần và số căn không âm,
TỔNG CỘNG bằng tham số DT_CHOT ở DON_GIA. Các ô số nguồn được khai vào sổ ô nhập cho cổng G6."""
from __future__ import annotations

from ..context import KIND_NON_NEGATIVE, KIND_POSITIVE, BuildContext
from ..names import SHEET_AREA
from ..styles import ACCENT, FILL_TOTAL, MUTED, NUM, header, put, title, widths
from .unit_price import AREA_TOTAL_CODE, CHECK_OK, red_if_mismatch

WIDTHS = (6, 20, 12, 26, 13, 14, 13, 16, 10)
FIRST_ROW = 5
BLOCK_HEADERS_PREFIX = ("", "Khối", "Số tầng", "Số mặt bằng MEP khác nhau")
CHECK_AREA = "AREA"  # khoá trong ctx.check_refs
AREA_MISMATCH_PREFIX = "LỆCH: diện tích tầng trống, ≤ 0, số âm, thành phần cộng khác m² sàn hoặc tổng khác số chốt "  # + TEXT(DT_CHOT)
CHECK_AREA_LABEL = "Kiểm diện tích: mỗi tầng là số > 0; diện tích thành phần cộng bằng m² sàn, số căn không âm; TỔNG CỘNG = DT_CHOT (DON_GIA)"


def build(ctx: BuildContext) -> None:
    spec = ctx.project.area
    ws = ctx.wb.create_sheet(SHEET_AREA)
    title(ws, spec.text.title, spec.text.subtitle, "I")
    header(ws, 4, spec.headers)
    total_row = _write_floors(ctx, ws)
    r = _write_blocks(ctx, ws, total_row + 2)
    r = _write_area_check(ctx, ws, r)
    _write_notes(ws, r + 2, spec.notes)
    widths(ws, WIDTHS)
    ws.freeze_panes = "C5"


def _write_floors(ctx: BuildContext, ws) -> int:
    """Bảng từng tầng + dòng TỔNG CỘNG; ghi các mốc dòng vào ctx. Trả về dòng tổng."""
    floors = ctx.project.area.floors
    for i, fl in enumerate(floors):
        r = FIRST_ROW + i
        put(ws, f"A{r}", i + 1, align="center")
        put(ws, f"B{r}", fl.name)
        put(ws, f"C{r}", fl.block)
        put(ws, f"D{r}", fl.mep_plan)
        for col, v in zip("EFGH", (*fl.sub_areas, fl.total)):
            put(ws, f"{col}{r}", v, fmt=NUM, align="right")
        put(ws, f"I{r}", fl.units, fmt=NUM, align="right")
    d0 = FIRST_ROW
    d1 = FIRST_ROW + len(floors) - 1
    rt = d1 + 1
    put(ws, f"B{rt}", "TỔNG CỘNG", bold=True, fill=FILL_TOTAL)
    for col in "ACD":
        put(ws, f"{col}{rt}", None, fill=FILL_TOTAL)
    for col in "EFGHI":
        put(ws, f"{col}{rt}", f"=SUM({col}{d0}:{col}{d1})", bold=True, fill=FILL_TOTAL, fmt=NUM, align="right")
    ctx.floor_first_row, ctx.floor_last_row, ctx.floor_total_row = d0, d1, rt
    ctx.total_area_ref = f"{SHEET_AREA}!$H${rt}"
    # số nguồn (không nền xanh) nhưng người dùng sửa được → khai cho cổng G6 thử sai
    ctx.register_input(SHEET_AREA, f"E{d0}:G{d1}", KIND_NON_NEGATIVE, "Diện tích thành phần từng tầng (TMDV, căn hộ, PCCC)")
    ctx.register_input(SHEET_AREA, f"H{d0}:H{d1}", KIND_POSITIVE, "Diện tích sàn từng tầng (m²), vào tiền mọi phương án")
    ctx.register_input(SHEET_AREA, f"I{d0}:I{d1}", KIND_NON_NEGATIVE, "Số căn từng tầng")
    return rt


def _write_blocks(ctx: BuildContext, ws, r: int) -> int:
    """Bảng TỔNG HỢP THEO KHỐI bằng công thức; ghi dòng từng khối vào ctx.block_rows.
    Trả về dòng kế tiếp sau dòng Cộng."""
    spec = ctx.project.area
    d0, d1 = ctx.floor_first_row, ctx.floor_last_row
    put(ws, f"B{r}", "TỔNG HỢP THEO KHỐI", bold=True, color=ACCENT, border=False)
    header(ws, r + 1, BLOCK_HEADERS_PREFIX + tuple(spec.headers[4:]))
    for k, blk in enumerate(spec.blocks):
        rr = r + 2 + k
        put(ws, f"A{rr}", None)
        put(ws, f"B{rr}", blk.name)
        put(ws, f"C{rr}", f"=COUNTIF($C${d0}:$C${d1},B{rr})", fmt=NUM, align="right")
        put(ws, f"D{rr}", f"=SUMPRODUCT(($C${d0}:$C${d1}=$B{rr})/COUNTIFS($C${d0}:$C${d1},$C${d0}:$C${d1},$D${d0}:$D${d1},$D${d0}:$D${d1}))",
            fmt=NUM, align="right")
        for col in "EFGHI":
            put(ws, f"{col}{rr}", f"=SUMIF($C${d0}:$C${d1},$B{rr},{col}${d0}:{col}${d1})", fmt=NUM, align="right")
        ctx.block_rows[blk.name] = rr
    rr = r + 2 + len(spec.blocks)
    put(ws, f"B{rr}", "Cộng", bold=True, fill=FILL_TOTAL)
    put(ws, f"A{rr}", None, fill=FILL_TOTAL)
    for col in "CDEFGHI":
        put(ws, f"{col}{rr}", f"=SUM({col}{r + 2}:{col}{rr - 1})", bold=True, fill=FILL_TOTAL, fmt=NUM, align="right")
    return rr + 2


def area_check_formula(ctx: BuildContext) -> str:
    """LỆCH khi có tầng trống/không phải số/≤ 0 ở cột m² sàn, số âm ở diện tích thành phần hay số căn,
    hoặc TỔNG CỘNG khác DT_CHOT (khi dự án có tham số này)."""
    d0, d1, rt = ctx.floor_first_row, ctx.floor_last_row, ctx.floor_total_row
    total = f"H{d0}:H{d1}"
    conds = [f"SUMPRODUCT(--ISNUMBER({total}))<ROWS({total})", f"MIN({total})<=0", f"MIN(E{d0}:G{d1})<0", f"MIN(I{d0}:I{d1})<0",
             f"SUMPRODUCT(--ISTEXT(E{d0}:I{d1}))>0",
             # tầng có số thành phần (TMDV, căn hộ, PCCC) thì ba số đó phải cộng đúng bằng m² sàn: TMDV vào tiền phương án giảm trừ
             f"SUMPRODUCT((E{d0}:E{d1}+F{d0}:F{d1}+G{d0}:G{d1}<>0)*(E{d0}:E{d1}+F{d0}:F{d1}+G{d0}:G{d1}<>H{d0}:H{d1}))>0"]
    target = ctx.price_refs.get(AREA_TOTAL_CODE)
    if target:
        conds.append(f"ROUND(H{rt}-{target},0)<>0")
        mismatch = f'"{AREA_MISMATCH_PREFIX}"&TEXT({target},"#,##0")'
    else:
        mismatch = f'"{AREA_MISMATCH_PREFIX.rstrip()}"'
    return f'=IF(IFERROR(OR({",".join(conds)}),TRUE),{mismatch},"{CHECK_OK}")'


def _write_area_check(ctx: BuildContext, ws, r: int) -> int:
    put(ws, f"B{r}", CHECK_AREA_LABEL, color=MUTED)
    ws.merge_cells(f"C{r}:I{r}")
    put(ws, f"C{r}", area_check_formula(ctx), bold=True)
    ctx.register_check(CHECK_AREA, SHEET_AREA, f"C{r}", CHECK_OK, "Kiểm diện tích")
    red_if_mismatch(ws, f"C{r}")
    ws.row_dimensions[r].height = 30
    return r


def _write_notes(ws, r: int, notes: tuple[str, ...]) -> None:
    for k, text in enumerate(notes):
        ws.merge_cells(f"B{r + k}:I{r + k}")
        put(ws, f"B{r + k}", text, color=MUTED, size=9, border=False)
        ws.row_dimensions[r + k].height = 28
