# -*- coding: utf-8 -*-
"""Sheet SO_SANH: giải trình chênh lệch giữa các phương án. Bảng 1 tiền từng hạng mục và chênh giữa hai phương án liền nhau (công thức
trỏ thẳng sheet báo giá), bảng 2 phạm vi, bảng 3 lý do từng bước. Ô khác phương án liền trước được tô FILL_DIFF."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from ..context import BuildContext
from ..names import SHEET_COMPARE
from ..project import FormSection, OptionSpec
from ..styles import ACCENT, BORDER, FILL_DIFF, FILL_TOTAL, MUTED, NUM0, fit_height, header, put, title, widths
from .quote_form import CLASH_ROW_MARK, COMBINE_ROW_MARK, FIRST_ITEM_ROW, TECH_ROOM_MARK, Differences, option_differences

NOTE_TECH_ROOM, NOTE_CLASH, NOTE_COMBINE = "phong_kt", "xung_dot", "combine"  # khoá ghi chú của ba dòng gom từ nhiều mục; dòng còn lại dùng mã mục của form
INCLUDED_TEXT = "Đã gồm trong đơn giá"
SAME_TEXT, DIFFERENT_TEXT = "Như nhau", "Khác"
FIRST_OPTION = 3  # cột C
FIRST_ROW = 5
OPTION_WIDTH, DELTA_WIDTH, NOTE_WIDTH = 27, 20, 62


@dataclass(frozen=True)
class _PriceRow:
    note_key: str
    name: str
    formulas: tuple[str, ...]  # một công thức mỗi phương án
    changed: tuple[bool, ...]  # bước k (phương án k → k+1) có đổi dòng này không


def build(ctx: BuildContext) -> None:
    n = ctx.project.n_options
    ws = ctx.wb.create_sheet(SHEET_COMPARE)
    note = _note_col(n)
    title(ws, "SO SÁNH CÁC PHƯƠNG ÁN", "Tiền chưa VAT, lấy thẳng từ sheet báo giá từng phương án. Ô có nền xanh lá: khác với phương án liền trước.", note)
    r = _write_prices(ctx, ws, FIRST_ROW - 1)
    r = _write_scope(ctx, ws, r + 2)
    _write_steps(ctx, ws, r + 2)
    widths(ws, (5, 40, *([OPTION_WIDTH] * n), *([DELTA_WIDTH] * (n - 1)), NOTE_WIDTH))
    ws.freeze_panes = f"C{FIRST_ROW}"


def _option_cols(n: int) -> list[str]:
    return [get_column_letter(FIRST_OPTION + k) for k in range(n)]


def _delta_cols(n: int) -> list[str]:
    return [get_column_letter(FIRST_OPTION + n + k) for k in range(n - 1)]


def _note_col(n: int) -> str:
    return get_column_letter(FIRST_OPTION + 2 * n - 1)


# ---------------------------------------------------------------- bảng 1: tiền
def _steps(ctx: BuildContext) -> list[Differences]:
    options: Sequence[OptionSpec] = ctx.project.options
    return [option_differences(ctx, k, k + 1) for k in range(1, len(options))]


def _price_rows(ctx: BuildContext) -> list[_PriceRow]:
    """Các mục của form theo thứ tự; dòng phòng kỹ thuật, xung đột, bản vẽ combine nằm rải trong các mục cơ điện nên tách ra và gom thành ba dòng riêng."""
    forms, steps, sections = ctx.require_quote_forms(), _steps(ctx), ctx.project.quote_form.sections
    ranges = [(f"'{f.ws.title}'!$B${FIRST_ITEM_ROW}:$B${f.last_row}", f"'{f.ws.title}'!$H${FIRST_ITEM_ROW}:$H${f.last_row}") for f in forms]

    def total_of(mark: str) -> tuple[str, ...]:
        return tuple(f'SUMIF({names},"*{mark}*",{money})' for names, money in ranges)

    def section_formula(k: int, code: str, is_mep: bool) -> str:
        form = forms[k]
        first = form.section_rows[code]
        base = f"='{form.ws.title}'!$H${first}"
        if not is_mep:
            return base
        last = min([r for r in form.section_rows.values() if r > first], default=form.last_row + 1) - 1
        names, money = (f"'{form.ws.title}'!${col}${first + 1}:${col}${last}" for col in "BH")
        return base + "".join(f'-SUMIF({names},"*{mark}*",{money})' for mark in (TECH_ROOM_MARK, CLASH_ROW_MARK, COMBINE_ROW_MARK))

    mep_rows: list[_PriceRow] = []
    before: list[_PriceRow] = []
    after: list[_PriceRow] = []
    for section in sections:
        kinds = {b.kind for b in section.blocks} or {"mep"}
        is_mep = section.block is not None or bool(section.from_tower_groups)
        changed = tuple(_section_changed(d, section, kinds, is_mep) for d in steps)
        row = _PriceRow(section.code, section.short_name, tuple(section_formula(k, section.code, is_mep) for k in range(len(forms))), changed)
        (mep_rows if is_mep else after if mep_rows else before).append(row)
    rated = {s.block for s in sections for b in s.blocks if b.room_rate_code and s.block}
    combine = _PriceRow(NOTE_COMBINE, "Bản vẽ combine MEPF đệ trình", tuple(f"={f}" for f in total_of(COMBINE_ROW_MARK)),
                        tuple(d.services or bool(d.service_blocks) or (bool(d.scope_blocks) and ctx.project.options[k].has_services) for k, d in enumerate(steps)))  # cùng có bản vẽ combine nhưng khác khối được dựng thì tiền vẫn khác
    rooms = _PriceRow(NOTE_TECH_ROOM, "Phòng kỹ thuật tính thêm", tuple(f"={f}" for f in total_of(TECH_ROOM_MARK)),
                      tuple(bool(rated) and (d.services or any(d.mep(b) or b in d.service_blocks for b in rated)) for d in steps))
    included = not ctx.project.is_priced_separately("XD") and not ctx.project.is_left_out("XD")
    clash = _PriceRow(NOTE_CLASH, "Xử lý xung đột (kiểm tra va chạm, báo cáo, sửa mô hình)",
                      tuple(f'=IF({f}=0,"{INCLUDED_TEXT}",{f})' if included else f"={f}" for f in total_of(CLASH_ROW_MARK)),
                      tuple(not included and (d.services or bool(d.service_blocks)) for d in steps))
    return [*before, *mep_rows, rooms, clash, combine, *after]


def _section_changed(d: Differences, section: FormSection, kinds: set[str], is_mep: bool) -> bool:
    """Một mục của form có đổi giữa hai phương án liền nhau không: cơ điện theo khối, xây dựng theo phạm vi khối, gói, trục đứng, còn lại theo phối hợp."""
    if is_mep:
        return d.mep(section.block or "")
    if "xd" in kinds:
        return bool(d.scope_blocks)
    if "goi" in kinds:
        return d.packages
    return d.riser if "td" in kinds else d.services


def _write_prices(ctx: BuildContext, ws: Worksheet, r: int) -> int:
    n, notes = ctx.project.n_options, ctx.project.comparison.price_notes
    cols, deltas, note = _option_cols(n), _delta_cols(n), _note_col(n)
    names = [f"Option {k}\n{o.short_name}" for k, o in enumerate(ctx.project.quote_form.options, 1)]
    put(ws, f"A{r - 1}", "BẢNG 1 — TIỀN TỪNG HẠNG MỤC (đ, chưa VAT)", bold=True, color=ACCENT, border=False, wrap=False)
    header(ws, r, ("STT", "Hạng mục", *names, *(f"Chênh\nOption {k + 1} − Option {k}" for k in range(1, n)), "Giải trình"))
    ws.row_dimensions[r].height = 44
    for k, row in enumerate(_price_rows(ctx), 1):
        r += 1
        put(ws, f"A{r}", k, align="center")
        put(ws, f"B{r}", row.name, bold=True)
        for col, formula in zip(cols, row.formulas):
            put(ws, f"{col}{r}", formula, fmt=NUM0, align="right")
        for j, col in enumerate(deltas):
            put(ws, f"{col}{r}", f"=N({cols[j + 1]}{r})-N({cols[j]}{r})", fmt=NUM0, align="right", fill=FILL_DIFF if row.changed[j] else None)
            if row.changed[j]:
                ws[f"{cols[j + 1]}{r}"].fill = FILL_DIFF
        text = notes.get(row.note_key)
        put(ws, f"{note}{r}", text)
        fit_height(ws, r, [row.name, text], [40, NOTE_WIDTH])
    last = r
    totals = (("TỔNG CHƯA VAT", "=SUM({c}%d:{c}%d)" % (FIRST_ROW, last)), ("Thuế GTGT", "={c}%d*%s" % (last + 1, ctx.price_refs["VAT"])),
              ("TỔNG GỒM VAT", "={c}%d+{c}%d" % (last + 1, last + 2)))
    for label, formula in totals:
        r += 1
        put(ws, f"A{r}", None, fill=FILL_TOTAL)
        put(ws, f"B{r}", label, bold=True, fill=FILL_TOTAL)
        for col in (*cols, *deltas):
            put(ws, f"{col}{r}", formula.format(c=col), bold=True, color=ACCENT, fill=FILL_TOTAL, fmt=NUM0, align="right")
        put(ws, f"{note}{r}", None, fill=FILL_TOTAL)
    r += 1
    put(ws, f"A{r}", None)
    put(ws, f"B{r}", "Kiểm: trừ dòng TỔNG của sheet báo giá (phải = 0)", color=MUTED, size=9)
    for col, form in zip(cols, ctx.require_quote_forms()):
        put(ws, f"{col}{r}", f"=ROUND({col}{last + 1}-{form.total_ref},0)", fmt=NUM0, align="right", color=MUTED)
    return r


# ---------------------------------------------------------------- bảng 2: phạm vi
def _write_scope(ctx: BuildContext, ws: Worksheet, r: int) -> int:
    """Phạm vi từng phương án (cùng dữ liệu với TONG_HOP, bỏ cột căn cứ); ô khác phương án liền trước thì tô."""
    n = ctx.project.n_options
    cols, deltas, note = _option_cols(n), _delta_cols(n), _note_col(n)
    put(ws, f"A{r}", "BẢNG 2 — PHẠM VI", bold=True, color=ACCENT, border=False, wrap=False)
    r += 1
    header(ws, r, ("STT", "Hạng mục", *(f"Option {k}" for k in range(1, n + 1)), *(f"Option {k + 1} so với Option {k}" for k in range(1, n)), ""))
    for k, (name, *cells) in enumerate(ctx.project.summary.scope_rows, 1):
        r += 1
        texts = cells[:n]
        put(ws, f"A{r}", k, align="center")
        put(ws, f"B{r}", name, bold=True)
        for col, text in zip(cols, texts):
            put(ws, f"{col}{r}", text)
        for j, col in enumerate(deltas):
            differs = texts[j] != texts[j + 1]
            put(ws, f"{col}{r}", DIFFERENT_TEXT if differs else SAME_TEXT, align="center", fill=FILL_DIFF if differs else None)
            if differs:
                ws[f"{cols[j + 1]}{r}"].fill = FILL_DIFF
        put(ws, f"{note}{r}", None)
        fit_height(ws, r, [name, *texts], [40, *([OPTION_WIDTH] * n)])
    return r


# ---------------------------------------------------------------- bảng 3: lý do từng bước
def _write_steps(ctx: BuildContext, ws: Worksheet, r: int) -> None:
    steps = ctx.project.comparison.steps
    if not steps:
        return
    n = ctx.project.n_options
    deltas, note = _delta_cols(n), _note_col(n)
    total_row = next(x for x in range(FIRST_ROW, ws.max_row + 1) if ws[f"B{x}"].value == "TỔNG CHƯA VAT")
    put(ws, f"A{r}", "BẢNG 3 — LÝ DO THAY ĐỔI GIÁ GIỮA CÁC PHƯƠNG ÁN", bold=True, color=ACCENT, border=False, wrap=False)
    for k, text in enumerate(steps, 1):
        r += 1
        put(ws, f"A{r}", k, align="center")
        put(ws, f"B{r}", f"Từ Option {k} lên Option {k + 1}: chênh (đ, chưa VAT)", bold=True)
        put(ws, f"C{r}", f"={deltas[k - 1]}{total_row}", bold=True, color=ACCENT, fmt=NUM0, align="right", fill=FILL_DIFF)
        ws.merge_cells(f"D{r}:{note}{r}")
        put(ws, f"D{r}", text)
        for j in range(FIRST_OPTION + 2, FIRST_OPTION + 2 * n):
            ws[f"{get_column_letter(j)}{r}"].border = BORDER
        fit_height(ws, r, [text, "x" * 60], [OPTION_WIDTH * (n - 1) + DELTA_WIDTH * (n - 1) + NOTE_WIDTH, 40])
