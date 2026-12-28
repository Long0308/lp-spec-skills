# -*- coding: utf-8 -*-
"""Sheet DON_GIA: bảng đơn giá và tham số đầu vào; mọi phương án tham chiếu về đây.

Dưới bảng là các dòng Kiểm (T25/T27, giám khảo vòng 9–10):
- Kiểm của dự án (ví dụ cộng các hệ cơ điện trừ MEP_CHOT, phải = 0);
- Kiểm thuế suất: VAT ngoài 0…VAT_MAX → "LỆCH…" (cổng G3 đỏ); = 0 → "Chờ chốt: thuế suất đang 0 %"; còn lại "Hợp lệ";
- Kiểm đơn giá: đơn giá bắt buộc (KT, KC, từng hệ cơ điện) trống, bằng 0, tham số nào âm, hệ số K_* ngoài 0–1 → "LỆCH…".
Chữ của hai ô Kiểm này được chiếu sang sheet Option (ghi chú dòng thuế), TONG_HOP và THONG_BAO_TT.
Mọi ô nhập được khai vào sổ ô nhập (ctx.register_input) cho cổng G6 thử sai."""
from __future__ import annotations

from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Font

from ..context import KIND_NON_NEGATIVE, KIND_POSITIVE, KIND_RATIO, KIND_TAX, BuildContext
from ..names import SHEET_UNIT_PRICE
from ..project import STATUS_ASSUMED, UnitPriceRow
from ..styles import ACCENT, BAD, FILL_INPUT, FONT_NAME, GOOD, MUTED, NUM, NUM2, PCT, TEXT, fit_height, header, put, title, widths

HEADERS = ("Mã", "Tham số", "Giá trị", "ĐVT", "Nguồn / căn cứ", "Trạng thái", "Lúc lập file", "Đã đổi")
WIDTHS = (10, 46, 15, 11, 84, 18, 15, 22)
BASELINE_COL = "G"  # giá trị lúc lập file, để TONG_HOP cho thấy tham số nào đã bị đổi
CHANGED_COL = "H"  # chữ "mã cũ → mới; " của từng dòng; TONG_HOP chỉ nối cột này nên công thức không vượt trần 8.192 ký tự của Excel khi thêm tham số
FIRST_ROW = 5
VAT_CODE = "VAT"
VAT_MAX_CODE = "VAT_MAX"  # thuế suất tối đa hợp lệ (tham số trong bảng, không gõ cứng trong công thức Kiểm)
AREA_TOTAL_CODE = "DT_CHOT"  # tổng diện tích sàn đã chốt theo tờ nguồn; Kiểm diện tích của DIEN_TICH so với số này
CHECK_OK = "Hợp lệ"
CHECK_VAT_RATE = "VAT_RATE"  # khoá trong ctx.check_refs
CHECK_PRICES = "PRICES"
VAT_OUT_OF_RANGE_PREFIX = "LỆCH: thuế suất ngoài 0–"  # + TEXT(VAT_MAX, "0 %")
VAT_UNSET_TEXT = "Chờ chốt: thuế suất đang 0 %"  # không chứa LỆCH: trạng thái mặc định, cổng G3 không đỏ
PRICE_MISSING_TEXT = "LỆCH: có đơn giá bắt buộc trống, bằng 0, tham số âm hoặc hệ số ngoài khoảng 0 – 1"
CHECK_VAT_LABEL = "Kiểm thuế suất VAT (0 – VAT_MAX; 0 % = chưa chốt)"
CHECK_PRICES_LABEL = "Kiểm đơn giá bắt buộc (KT, KC, từng hệ cơ điện) không trống, không 0; mọi tham số không âm; hệ số K_* trong 0–100 %"
BASE_PRICE_CODES = ("KT", "KC")
# Mã đơn giá lõi gọi thẳng (form báo giá, thuế); mã các hệ cơ điện do dự án đặt tên ở quote_form.systems, mep_systems, area_detail.system_columns.
CORE_PRICE_CODES = (*BASE_PRICE_CODES, "XD", "CB", "TD", "SL_TD", "PKT", VAT_CODE, VAT_MAX_CODE)
RED_IF_MISMATCH = 'LEFT({cell},4)="LỆCH"'


def is_formula(value: object) -> bool:
    return isinstance(value, str) and value.startswith("=")


def is_ratio_code(code: str) -> bool:
    """Mã là tỷ lệ (0..1): thuế GTGT (VAT, VAT_MAX) và các hệ số K_*."""
    return code.startswith(VAT_CODE) or code.startswith("K_")


def rounded(formula: str) -> str:
    """Bọc một công thức kiểm (bắt đầu bằng "=") trong ROUND(…, 0) để ô kiểm chéo không lệch vì số lẻ nhị phân."""
    if not is_formula(formula):
        raise ValueError(f"Công thức kiểm phải bắt đầu bằng '=': {formula!r}")
    return f"=ROUND({formula[1:]},0)"


def number_format_for(code: str) -> str:
    if code.startswith(VAT_CODE):
        return PCT
    return NUM2 if code.startswith("K_") else NUM


def missing_core_price_codes(ctx: BuildContext) -> list[str]:
    """Mã đơn giá mà lõi đòi nhưng dự án chưa khai ở DON_GIA (theo thứ tự đòi, không trùng)."""
    project = ctx.project
    wanted = [*CORE_PRICE_CODES, *(code for code, _label in project.quote_form.systems), *(d.code for d in project.mep_systems),
              *(code for code, _label in project.area_detail.system_columns)]
    have = {row.code for row in project.unit_price.rows}
    return [code for k, code in enumerate(wanted) if code not in have and code not in wanted[:k]]


def required_price_codes(ctx: BuildContext) -> tuple[str, ...]:
    """Đơn giá bắt buộc phải có số dương: kiến trúc, kết cấu và từng hệ cơ điện của form báo giá."""
    return (*BASE_PRICE_CODES, *(code for code, _label in ctx.project.quote_form.systems))


def block_price_codes(ctx: BuildContext) -> tuple[str, ...]:
    """Đơn giá riêng theo khối của từng hệ (P_HAM…): cũng phải là số dương."""
    return tuple(bp.code_of(code) for bp in ctx.project.unit_price.block_prices for code in ctx.project.system_codes)


def input_kind_of(code: str, required: tuple[str, ...]) -> str:
    """Loại ô nhập của một dòng DON_GIA theo mã (cho sổ ô nhập của cổng G6)."""
    if code in required:
        return KIND_POSITIVE
    if code == VAT_CODE:
        return KIND_TAX
    if is_ratio_code(code):
        return KIND_RATIO
    return KIND_NON_NEGATIVE


def vat_check_formula(vat_ref: str, vat_max_ref: str) -> str:
    return (f'=IF(OR({vat_ref}<0,{vat_ref}>{vat_max_ref}),"{VAT_OUT_OF_RANGE_PREFIX}"&TEXT({vat_max_ref},"0 %"),'
            f'IF({vat_ref}=0,"{VAT_UNSET_TEXT}","{CHECK_OK}"))')


def price_check_formula(required: str, all_values: str, ratio_cells: tuple[str, ...], block_cells: tuple[str, ...] = ()) -> str:
    """`required` là vùng C liên tục của các đơn giá bắt buộc; `all_values` là cả cột giá trị của bảng;
    `ratio_cells` là các ô hệ số K_* và VAT_MAX (0..1); `block_cells` là các ô đơn giá riêng theo khối (phải dương).
    Không gõ số đếm: ROWS(vùng) thay cho 6."""
    conds = [f"SUMPRODUCT(--ISNUMBER({required}))<ROWS({required})", f"MIN({required})<=0", f"MIN({all_values})<0",
             f"SUMPRODUCT(--ISTEXT({all_values}))>0"]
    conds += [f"N({cell})<=0" for cell in block_cells]  # N(): ô trống hay chữ cho 0 nên cũng bị bắt
    if ratio_cells:
        cells = ",".join(ratio_cells)
        conds += [f"MIN({cells})<0", f"MAX({cells})>1"]
    return f'=IF(OR({",".join(conds)}),"{PRICE_MISSING_TEXT}","{CHECK_OK}")'


def red_if_mismatch(ws, cell: str) -> None:
    """Chữ đỏ đậm khi ô Kiểm bắt đầu bằng LỆCH (dùng chung cho các ô Kiểm ra chữ)."""
    ws.conditional_formatting.add(cell, FormulaRule(formula=[RED_IF_MISMATCH.format(cell=cell)], font=Font(name=FONT_NAME, bold=True, color=BAD)))


def build(ctx: BuildContext) -> None:
    spec = ctx.project.unit_price
    missing = missing_core_price_codes(ctx)
    if missing:
        raise ValueError(f"Dự án {ctx.project.code} thiếu mã đơn giá lõi đòi ở DON_GIA: {missing}; thêm UnitPriceRow cho các mã này trong du_an/{ctx.project.code}.py")
    ws = ctx.wb.active
    ws.title = SHEET_UNIT_PRICE
    title(ws, spec.text.title, spec.text.subtitle, "F")
    header(ws, 4, HEADERS)
    required = (*required_price_codes(ctx), *block_price_codes(ctx))
    for i, row in enumerate(spec.rows, start=FIRST_ROW):
        _write_row(ws, i, row, spec.confirmed_status)
        ctx.unit_price_rows[row.code] = i
        ctx.price_refs[row.code] = f"{SHEET_UNIT_PRICE}!$C${i}"
        if not is_formula(row.value):
            ctx.register_input(SHEET_UNIT_PRICE, f"C{i}", input_kind_of(row.code, required), f"{row.code}: {row.name}")
    last = FIRST_ROW + len(spec.rows) - 1
    r = last + 2
    for check in (spec.check, *spec.extra_checks):
        put(ws, f"B{r}", check.label, color=MUTED)
        # công thức kiểm là mẫu: {DG[mã]} trỏ về ô của bảng, không gõ số cứng
        put(ws, f"C{r}", rounded(ctx.resolve(check.formula)), bold=True, fmt=NUM, align="right")
        r += 1
    _write_text_checks(ctx, ws, r, last)
    widths(ws, WIDTHS)
    ws.freeze_panes = "A5"


def _changed_text(code: str, i: int) -> str:
    """Rỗng khi giá trị còn như lúc lập file; khác thì "KT 2500 → 25; ". Số để nguyên (không làm tròn) để 2500 → 2500,4 cũng nhìn ra; thuế hiện %."""
    now, old = f"C{i}", f"{BASELINE_COL}{i}"
    now_text, old_text = (f'TEXT({now},"0.0%")', f'TEXT({old},"0.0%")') if code.startswith(VAT_CODE) else (now, old)
    return f'=IF({now}={old},"","{code} "&{old_text}&" → "&{now_text}&"; ")'


def _write_row(ws, i: int, row: UnitPriceRow, confirmed_status: str) -> None:
    formula = is_formula(row.value)
    put(ws, f"A{i}", row.code, bold=True)
    put(ws, f"B{i}", row.name)
    put(ws, f"C{i}", row.value, bold=True, color=TEXT if formula else ACCENT, fill=None if formula else FILL_INPUT,
        fmt=number_format_for(row.code), align="right")
    put(ws, f"D{i}", row.unit, color=MUTED)
    put(ws, f"E{i}", row.source, color=MUTED, size=9)
    put(ws, f"{BASELINE_COL}{i}", None if formula else row.value, color=MUTED, size=9, fmt=number_format_for(row.code), align="right")
    put(ws, f"{CHANGED_COL}{i}", None if formula else _changed_text(row.code, i), color=BAD, size=9)
    assumed = row.status == STATUS_ASSUMED
    status_color = BAD if assumed else (GOOD if row.status == confirmed_status else TEXT)
    put(ws, f"F{i}", row.status, bold=assumed, color=status_color, align="center")
    fit_height(ws, i, [row.name, row.source], [40, 76])


def _required_range(ctx: BuildContext) -> str:
    rows = [ctx.unit_price_rows[code] for code in required_price_codes(ctx)]
    if sorted(rows) != list(range(min(rows), max(rows) + 1)):
        raise ValueError(f"Các đơn giá bắt buộc {required_price_codes(ctx)} phải nằm liền nhau trong DON_GIA (đang ở dòng {rows})")
    return f"C{min(rows)}:C{max(rows)}"


def _write_text_checks(ctx: BuildContext, ws, r: int, last_row: int) -> None:
    """Hai dòng Kiểm ra chữ: thuế suất và đơn giá bắt buộc. Địa chỉ ô ghi vào ctx.check_refs cho các sheet khác chiếu."""
    vat_ref, vat_max_ref = ctx.price_refs[VAT_CODE], ctx.price_refs[VAT_MAX_CODE]
    ratio_cells = tuple(f"C{ctx.unit_price_rows[row.code]}" for row in ctx.project.unit_price.rows
                        if is_ratio_code(row.code) and row.code != VAT_CODE and not is_formula(row.value))
    checks = (
        (CHECK_VAT_RATE, CHECK_VAT_LABEL, vat_check_formula(vat_ref, vat_max_ref), "Kiểm thuế suất"),
        (CHECK_PRICES, CHECK_PRICES_LABEL, price_check_formula(_required_range(ctx), f"C{FIRST_ROW}:C{last_row}", ratio_cells,
                                                                   tuple(f"C{ctx.unit_price_rows[c]}" for c in block_price_codes(ctx))), "Kiểm đơn giá"),
    )
    for k, (key, label, formula, short) in enumerate(checks):
        row = r + k
        put(ws, f"B{row}", label, color=MUTED)
        ws.merge_cells(f"C{row}:F{row}")
        put(ws, f"C{row}", formula, bold=True)
        ctx.register_check(key, SHEET_UNIT_PRICE, f"C{row}", CHECK_OK, short)
        red_if_mismatch(ws, f"C{row}")
        fit_height(ws, row, [label], [40])
    # kiểm tra nhập của ô VAT (0…VAT_MAX) và các ô nhập khác đặt ở bước finalize cùng các kiểm tra nhập còn lại của DON_GIA
