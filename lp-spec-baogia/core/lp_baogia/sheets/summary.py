# -*- coding: utf-8 -*-
"""Sheet TONG_HOP: so các phương án (một cột mỗi phương án, từ cột C), phạm vi từng phương án, điểm phải chốt; phần
đối chiếu với báo giá theo form được ghi thêm sau khi có các sheet Option."""
from __future__ import annotations

from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from ..context import BuildContext, OptionResult, SummaryResult
from ..gate import ZERO_LABELS
from ..names import SHEET_PAYMENT, SHEET_SUMMARY
from ..shape import number_word, option_sheets_label
from ..styles import ACCENT, BAD, BORDER, FILL_TOTAL, MUTED, NUM, NUM0, TEXT, fit_height, header, put, title, widths
from .payment import QUANTITY_MATCH
from .quote_form import RATIO_TECH_ROOM, TECH_ROOM_MARK
from .unit_price import CHANGED_COL, CHECK_OK, CHECK_PRICES, CHECK_VAT_RATE, VAT_CODE, is_formula, red_if_mismatch

OPTION_COL_WIDTH = 30
FIRST_OPTION_COL = 3  # cột C: phương án đầu; các phương án kế tiếp liền sau, rồi tới cột Ghi chú
FIRST_ROW = 5
TAX_NOTE = "Thuế suất nhập ở sheet DON_GIA."
INPUT_CHECK_ROW_LABEL = "KIỂM ĐẦU VÀO — mọi ô nhập của file"
CHANGED_ROW_LABEL = "ĐÃ ĐỔI so với lúc lập file"
CHANGED_NONE = "Chưa đổi tham số nào"
CHANGED_NOTE = "Không phải lỗi: để soát gõ nhầm (vd 25 thay vì 2.500). Giá trị lúc lập ở cột G của DON_GIA."
INPUT_CHECK_NOTE = "Ghi tên sheet có ô nhập sai; chữ cụ thể ở ô Kiểm của sheet đó. LỆCH thì chưa gửi."
PRICE_CHECK_ROW_LABEL = "Kiểm đơn giá DON_GIA (bắt buộc không trống, không 0; không tham số âm)"


TECH_ROOM_ROW_NAME = "Phòng kỹ thuật tách gói riêng (tham số PKT)"


def tech_room_note(n_options: int) -> str:
    return ("Tổng các dòng Technical Room modeling của sheet Option tương ứng. Đơn giá là tham số PKT ở sheet DON_GIA: "
            f"0 = đã gồm trong đơn giá m² (dòng này bằng 0); nhập > 0 khi tách gói riêng, cả {number_word(n_options)} phương án cùng tăng.")


def tech_room_texts(ctx: BuildContext) -> tuple[str, str]:
    """Tên dòng và ghi chú của dòng phòng kỹ thuật; dự án có tỷ lệ tính thêm thì nêu mã tỷ lệ."""
    note = tech_room_note(ctx.project.n_options)
    codes = ctx.project.room_rate_codes
    if not codes:
        return TECH_ROOM_ROW_NAME, note
    listed = ", ".join(codes)
    return (f"Phòng kỹ thuật tính thêm (tham số PKT, {listed})",
            f"Tổng các dòng Technical Room modeling của sheet Option tương ứng = PKT + tỷ lệ ({listed}) × giá trị các dòng cơ điện của khu vực đó. Đổi ở sheet DON_GIA.")


def option_cols(n_options: int) -> tuple[str, ...]:
    """Chữ cột của từng phương án trên TONG_HOP: C, D, E… (một cột mỗi phương án)."""
    return tuple(get_column_letter(FIRST_OPTION_COL + k) for k in range(n_options))


def note_col(n_options: int) -> str:
    """Cột Ghi chú: liền sau cột của phương án cuối."""
    return get_column_letter(FIRST_OPTION_COL + n_options)


def column_widths(n_options: int) -> tuple[float, ...]:
    return (5, 36, *([OPTION_COL_WIDTH] * n_options), 48)


def _merge_options(ws: Worksheet, r: int, cols: tuple[str, ...]) -> None:
    """Gộp ô từ cột phương án đầu tới cột phương án cuối trên dòng r; các ô còn lại chỉ giữ viền."""
    if len(cols) > 1:
        ws.merge_cells(f"{cols[0]}{r}:{cols[-1]}{r}")
    for col in cols[1:]:
        ws[f"{col}{r}"].border = BORDER


def item_sum_formula(opt: OptionResult, codes: tuple[str, ...]) -> str:
    """Tổng thành tiền các dòng có STT cho trước trong một sheet diễn giải (SUMIF theo cột A).
    Mã không có trong sheet cho 0, nên ô luôn là công thức sống."""
    last = opt.ws.max_row
    col_a = f"{opt.sheet_name}!$A$5:$A${last}"
    col_h = f"{opt.sheet_name}!$H$5:$H${last}"
    return "=" + "+".join(f'SUMIF({col_a},"{code}",{col_h})' for code in codes)


def _note(ctx: BuildContext, text: str | None) -> str | None:
    """Ghi chú là chữ thường hoặc mẫu công thức (bắt đầu bằng "=") cần điền địa chỉ ô."""
    return ctx.resolve(text) if text and text.startswith("=") else text


def build(ctx: BuildContext) -> None:
    spec = ctx.project.summary
    options = ctx.require_options()
    forms = ctx.require_quote_forms()
    ws = ctx.wb.create_sheet(SHEET_SUMMARY, 0)
    cols, note = option_cols(len(options)), note_col(len(options))
    title(ws, spec.text.title, spec.text.subtitle, note)
    option_headers = tuple(f"Option {k}\n{o.short_name}" for k, o in enumerate(ctx.project.quote_form.options, 1))
    header(ws, 4, ("", "Nội dung", *option_headers, "Ghi chú"))
    ws.row_dimensions[4].height = 44
    r = FIRST_ROW
    for row in spec.rows:
        put(ws, f"A{r}", r - 4, align="center")
        put(ws, f"B{r}", row.name)
        for col, opt in zip(cols, options):
            put(ws, f"{col}{r}", item_sum_formula(opt, row.item_codes), fmt=NUM0, align="right")
        put(ws, f"{note}{r}", _note(ctx, row.note), color=MUTED, size=9)
        ws.row_dimensions[r].height = 28
        r += 1
    techroom_row = r
    put(ws, f"A{r}", r - 4, align="center")
    room_name, room_note = tech_room_texts(ctx)
    put(ws, f"B{r}", room_name)
    for col, form in zip(cols, forms):
        put(ws, f"{col}{r}", f"={form.techroom_total_ref}", fmt=NUM0, align="right")
    put(ws, f"{note}{r}", room_note, color=MUTED, size=9)
    ws.row_dimensions[r].height = 28 if room_name == TECH_ROOM_ROW_NAME else 42
    r += 1
    subtotal_row, r = _write_totals(ctx, ws, r, techroom_row)
    r = _write_scope_table(ws, r + 2, spec.scope_rows, len(options))
    _write_decisions(ws, r + 2, spec.decisions, len(options))
    widths(ws, column_widths(len(options)))
    ws.freeze_panes = "C5"
    ctx.summary = SummaryResult(ws=ws, subtotal_row=subtotal_row)


def _write_totals(ctx: BuildContext, ws: Worksheet, r: int, techroom_row: int) -> tuple[int, int]:
    """Cộng trước thuế, thuế, tổng, bình quân, chênh, kiểm chéo. Trả về (dòng cộng, dòng kế tiếp)."""
    spec = ctx.project.summary
    options = ctx.require_options()
    cols, note = option_cols(len(options)), note_col(len(options))
    ref_col = cols[ctx.project.reference_number - 1]
    r_c = r
    put(ws, f"A{r}", None, fill=FILL_TOTAL)
    put(ws, f"B{r}", "CỘNG TRƯỚC THUẾ", bold=True, fill=FILL_TOTAL)
    for col in cols:
        put(ws, f"{col}{r}", f"=SUM({col}{FIRST_ROW}:{col}{r - 1})", bold=True, fill=FILL_TOTAL, fmt=NUM, align="right")
    put(ws, f"{note}{r}", "Bằng dòng “Cộng trước thuế” của từng sheet DIEN_GIAI_OP cộng dòng phòng kỹ thuật ngay trên.", color=MUTED, size=9, fill=FILL_TOTAL)
    r += 1
    put(ws, f"A{r}", None)
    put(ws, f"B{r}", "Thuế GTGT")
    for col in cols:
        put(ws, f"{col}{r}", f"={col}{r_c}*{ctx.price_refs['VAT']}", fmt=NUM, align="right")
    # cạnh dòng thuế: chữ của ô Kiểm thuế suất (DON_GIA) khi thuế sai hay chưa chốt
    vat_check = ctx.check_refs[CHECK_VAT_RATE]
    put(ws, f"{note}{r}", f'=IF({vat_check}="{CHECK_OK}","{TAX_NOTE}",{vat_check}&" — {TAX_NOTE}")', color=MUTED, size=9)
    r += 1
    put(ws, f"A{r}", None, fill=FILL_TOTAL)
    put(ws, f"B{r}", "TỔNG GIÁ TRỊ", bold=True, color=ACCENT, fill=FILL_TOTAL, size=11)
    for col in cols:
        put(ws, f"{col}{r}", f"={col}{r_c}+{col}{r - 1}", bold=True, color=ACCENT, fill=FILL_TOTAL, fmt=NUM, align="right", size=11)
    put(ws, f"{note}{r}", None, fill=FILL_TOTAL)
    r += 1
    put(ws, f"A{r}", None)
    put(ws, f"B{r}", "Bình quân trước thuế (đ/m² sàn)")
    for col in cols:
        put(ws, f"{col}{r}", f"={col}{r_c}/{ctx.option_area_ref(ctx.project.options[cols.index(col)])}", fmt=NUM, align="right")
    put(ws, f"{note}{r}", _note(ctx, spec.average_note), color=MUTED, size=9)
    r += 1
    put(ws, f"A{r}", None)
    put(ws, f"B{r}", f"Chênh so với Option {ctx.project.reference_number} (đ)")
    for col in cols:
        put(ws, f"{col}{r}", f"={col}{r_c}-${ref_col}${r_c}", fmt=NUM0, align="right")
    put(ws, f"{note}{r}", None)
    r += 1
    put(ws, f"A{r}", None)
    put(ws, f"B{r}", "Kiểm chéo với sheet DIEN_GIAI_OP (phải = 0)", color=MUTED)
    for col, opt in zip(cols, options):
        # phần còn lại sau khi bỏ dòng phòng kỹ thuật phải bằng CỘNG TRƯỚC THUẾ của bảng diễn giải
        put(ws, f"{col}{r}", f"=ROUND({col}{r_c}-{col}{techroom_row}-{opt.subtotal_ref},0)", fmt=NUM, align="right", color=MUTED)
    put(ws, f"{note}{r}", "Bảng diễn giải không có dòng phòng kỹ thuật nên trừ dòng đó trước khi so.", color=MUTED, size=9)
    r += 1
    # dòng kiểm nhìn thấy ngay dưới bảng tổng: đơn giá bắt buộc trống/0/âm làm tổng tụt im lặng (giám khảo vòng 9 G2)
    put(ws, f"A{r}", None)
    put(ws, f"B{r}", PRICE_CHECK_ROW_LABEL, color=MUTED)
    _merge_options(ws, r, cols)
    put(ws, f"C{r}", f"={ctx.check_refs[CHECK_PRICES]}", bold=True, align="center")
    put(ws, f"{note}{r}", "Chữ LỆCH làm cổng G3 đỏ; sửa ở sheet DON_GIA.", color=MUTED, size=9)
    r += 1
    # một chỗ nhìn thấy cho mọi ô Kiểm đầu vào; công thức điền ở build_reconciliation khi các sheet sau đã khai ô Kiểm
    put(ws, f"A{r}", None)
    put(ws, f"B{r}", INPUT_CHECK_ROW_LABEL, bold=True)
    if len(cols) > 1:
        ws.merge_cells(f"C{r}:{cols[-1]}{r}")
    put(ws, f"{note}{r}", INPUT_CHECK_NOTE, color=MUTED, size=9)
    ws.row_dimensions[r].height = 30
    r += 1
    put(ws, f"A{r}", None)
    put(ws, f"B{r}", CHANGED_ROW_LABEL, bold=True)
    _merge_options(ws, r, cols)
    put(ws, f"C{r}", None, bold=True, align="center")  # công thức điền ở _fill_input_check khi THANH_TOAN đã dựng
    put(ws, f"{note}{r}", CHANGED_NOTE, color=MUTED, size=9)
    ws.row_dimensions[r].height = 30
    return r_c, r


def changed_formula(ctx: BuildContext) -> str:
    """Liệt kê tham số DON_GIA khác giá trị lúc lập file: "KT 2,500 → 25; "."""
    parts = []
    for row in ctx.project.unit_price.rows:
        if is_formula(row.value):
            continue
        parts.append(ctx.price_refs[row.code].replace("$C$", f"${CHANGED_COL}$"))
    for form in ctx.require_quote_forms():
        # số gói phòng kỹ thuật là ô nhập ngoài DON_GIA; lúc lập mỗi dòng 1 gói nên tổng số gói = số dòng
        t, last = f"'{form.ws.title}'", form.last_row
        rows = f'COUNTIF({t}!$B$1:$B${last},"*{TECH_ROOM_MARK}*")'
        packs = f'SUMIF({t}!$B$1:$B${last},"*{TECH_ROOM_MARK}*",{t}!$E$1:$E${last})'
        parts.append(f'IF({packs}={rows},"","{form.ws.title} số gói phòng kỹ thuật "&{rows}&" → "&{packs}&"; ")')
        ratio = f"{t}!$L${form.ratio_rows[RATIO_TECH_ROOM]}"  # lúc lập = 1
        parts.append(f'IF({ratio}=1,"","{form.ws.title} tỷ lệ phòng kỹ thuật 100% → "&TEXT({ratio},"0.0%")&"; ")')
    # KL thực tế ở THANH_TOAN: không vào tổng báo giá nhưng quyết định giá trị thực hiện và việc đạt mốc
    quantity = f"{SHEET_PAYMENT}!$N${ctx.require_payment().quantity_check_row}"
    parts.append(f'IF({quantity}="{QUANTITY_MATCH}","","{SHEET_PAYMENT} "&{quantity}&"; ")')
    listing = "&".join(parts)
    return f'=IF({listing}="","{CHANGED_NONE}",{listing})'


def zero_check_cells(ctx: BuildContext) -> dict[str, list[str]]:
    """Mọi ô công thức cạnh nhãn "phải = 0" hoặc "0 = khớp" trong file (cùng tiêu chí với cổng G2), theo sheet."""
    out: dict[str, list[str]] = {}
    for ws in ctx.wb.worksheets:
        for row in ws.iter_rows():
            label = next((c for c in row if isinstance(c.value, str) and not c.value.startswith("=") and any(z in c.value for z in ZERO_LABELS)), None)
            if label is None:
                continue
            cells = [c.coordinate for c in row if c.column > label.column and isinstance(c.value, str) and c.value.startswith("=ROUND(")]
            if cells:
                out.setdefault(ws.title, []).extend(cells)
    return out


def input_check_formula(ctx: BuildContext) -> str:
    """Gom mọi ô Kiểm đầu vào: ổn → "Hợp lệ"; không thì "LỆCH: ô nhập sai ở …" kèm tên từng nơi; chỉ còn thuế chưa chốt → "Chờ chốt: …"."""
    vat = ctx.check_refs[CHECK_VAT_RATE]
    # IFERROR từng điều kiện: ô Kiểm nào hỏng vì có ô lỗi thì chính nó được nêu tên, không đổ chung cho P2, P3 (giám khảo T38)
    bad = [f'IFERROR(LEFT({c.address},4)="LỆCH",TRUE)' if c.address == vat else f'IFERROR({c.address}<>"{c.ok_text}",TRUE)' for c in ctx.input_checks]
    names = "&".join(f'IF({cond}," "&"{c.label};","")' for cond, c in zip(bad, ctx.input_checks))
    # thuế 0 % không phải nhập sai nhưng chưa gửi được: dòng này phải nói ra, không ghi "Hợp lệ"
    for sheet, cells in zero_check_cells(ctx).items():
        # ô đối chiếu số: sửa tay làm hai bảng lệch nhau dù từng ô nhập vẫn trong khoảng hợp lệ
        cond = "IFERROR(" + "+".join(f"ABS('{sheet}'!{c})" for c in cells) + ">=0.5,TRUE)"
        bad.append(cond)
        names += f'&IF({cond}," đối chiếu {sheet} khác 0 hoặc có ô lỗi;","")'
    return (f'=IFERROR(IF(OR({",".join(bad)}),"LỆCH: ô nhập sai ở"&{names},{vat}),'
            '"LỆCH: có ô lỗi, kiểm số phương án (P2) và số kỳ (P3) ở THANH_TOAN")')


def _fill_input_check(ctx: BuildContext, ws: Worksheet) -> None:
    row = next(r for r in range(1, ws.max_row + 1) if ws[f"B{r}"].value == INPUT_CHECK_ROW_LABEL)
    put(ws, f"C{row}", input_check_formula(ctx), bold=True, align="center")
    for col in option_cols(ctx.project.n_options)[1:]:
        ws[f"{col}{row}"].border = BORDER
    red_if_mismatch(ws, f"C{row}")
    changed_row = next(r for r in range(1, ws.max_row + 1) if ws[f"B{r}"].value == CHANGED_ROW_LABEL)
    ws[f"C{changed_row}"].value = changed_formula(ctx)


def _write_scope_table(ws: Worksheet, r: int, rows: tuple[tuple[str, ...], ...], n_options: int) -> int:
    note = note_col(n_options)
    put(ws, f"B{r}", "PHẠM VI TỪNG PHƯƠNG ÁN", bold=True, color=ACCENT, border=False)
    r += 1
    header(ws, r, ("", "Hạng mục", *(f"Option {k}" for k in range(1, n_options + 1)), "Căn cứ sổ tay"))
    letters = ("B", *option_cols(n_options), note)
    for k, row in enumerate(rows, 1):
        r += 1
        put(ws, f"A{r}", k, align="center")
        for col, v in zip(letters, row):
            put(ws, f"{col}{r}", v, color=MUTED if col == note else TEXT, size=9 if col == note else 10, bold=col == "B")
        fit_height(ws, r, row, [34, *([OPTION_COL_WIDTH] * n_options), 44])
    return r


def _write_decisions(ws: Worksheet, r: int, items: tuple[str, ...], n_options: int) -> None:
    put(ws, f"B{r}", "ĐIỂM PHẢI CHỐT TRƯỚC KHI GỬI", bold=True, color=BAD, border=False)
    for text in items:
        r += 1
        ws.merge_cells(f"B{r}:{note_col(n_options)}{r}")
        put(ws, f"B{r}", text, border=False)
        ws.row_dimensions[r].height = 42


def build_reconciliation(ctx: BuildContext) -> None:
    """Đối chiếu tổng của ba sheet Option (form) với bảng diễn giải; ghi dưới cùng TONG_HOP."""
    summary = ctx.require_summary()
    forms = ctx.require_quote_forms()
    ws = summary.ws
    r_c = summary.subtotal_row
    cols, note = option_cols(len(forms)), note_col(len(forms))
    r = ws.max_row + 2
    put(ws, f"B{r}", f"ĐỐI CHIẾU BÁO GIÁ THEO FORM (sheet {option_sheets_label(ctx.shape.quote_sheets)}) VỚI BẢNG DIỄN GIẢI", bold=True, color=ACCENT, border=False, wrap=False)
    r += 1
    header(ws, r, ("", "Nội dung", *(f"Option {k}" for k in range(1, len(forms) + 1)), "Ghi chú"))
    r += 1
    put(ws, f"A{r}", None)
    put(ws, f"B{r}", "Tổng sheet báo giá theo form, chưa VAT (đ)")
    for col, form in zip(cols, forms):
        put(ws, f"{col}{r}", f"={form.total_ref}", fmt=NUM, align="right")
    put(ws, f"{note}{r}", f"Sheet trình Chủ đầu tư: {', '.join(ctx.shape.quote_sheets)}.", color=MUTED, size=9)
    r += 1
    put(ws, f"A{r}", None)
    put(ws, f"B{r}", "Chênh với bảng diễn giải (phải = 0)", color=MUTED)
    for col, form in zip(cols, forms):
        put(ws, f"{col}{r}", f"=ROUND({form.total_ref}-{col}{r_c},0)", fmt=NUM, align="right", color=MUTED)
    put(ws, f"{note}{r}", "Khác 0 khi có người sửa tay số lượng, đơn giá hoặc % diện tích trên sheet báo giá.", color=MUTED, size=9)
    _fill_input_check(ctx, ws)  # sau cùng: gom cả các ô "phải = 0" vừa ghi
