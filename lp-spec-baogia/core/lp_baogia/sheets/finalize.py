# -*- coding: utf-8 -*-
"""Bước cuối: kiểm tra nhập cho DON_GIA, tên vùng, thứ tự sheet, màu tab, khổ in."""
from __future__ import annotations

from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation

from ..context import BuildContext
from ..names import SHEET_INPUTS, SHEET_NOTICE, SHEET_PAYMENT, SHEET_UNIT_PRICE, TAB_MAIN, TAB_OTHER, main_sheets, sheet_order
from ..styles import header, put, title, widths
from .unit_price import VAT_CODE, VAT_MAX_CODE, is_formula, is_ratio_code


def build(ctx: BuildContext) -> None:
    _add_unit_price_validation(ctx)
    _add_defined_names(ctx)
    _write_input_register(ctx)
    _reorder_sheets(ctx)
    _page_setup(ctx)


def _add_unit_price_validation(ctx: BuildContext) -> None:
    """Kiểm tra nhập DON_GIA: VAT trong 0…VAT_MAX (ô tham số, giám khảo vòng 9 G1); tỷ lệ khác 0…1; còn lại không âm.
    Dán hay ghi qua COM vẫn lọt → các dòng Kiểm của DON_GIA bắt."""
    ws = ctx.wb[SHEET_UNIT_PRICE]
    vat_max_row = ctx.unit_price_rows[VAT_MAX_CODE]
    dv_number = DataValidation(type="decimal", operator="greaterThanOrEqual", formula1="0", allow_blank=False, showErrorMessage=True, errorTitle="Đơn giá", error="Nhập số không âm.")
    dv_ratio = DataValidation(type="decimal", operator="between", formula1="0", formula2="1", allow_blank=False, showErrorMessage=True, errorTitle="Tỷ lệ",
                              error="Nhập số từ 0 đến 1 (ví dụ 0,5 hoặc 8 %).")
    dv_vat = DataValidation(type="decimal", operator="between", formula1="0", formula2=f"$C${vat_max_row}", allow_blank=False, showErrorMessage=True,
                            errorTitle="Thuế suất", error="Nhập thuế suất dạng tỷ lệ, từ 0 đến giá trị VAT_MAX (ví dụ 0,08 = 8 %).")
    for dv in (dv_number, dv_ratio, dv_vat):
        ws.add_data_validation(dv)
    for row in ctx.project.unit_price.rows:
        if is_formula(row.value):
            continue
        dv = dv_vat if row.code == VAT_CODE else (dv_ratio if is_ratio_code(row.code) else dv_number)
        dv.add(f"C{ctx.unit_price_rows[row.code]}")


def _add_defined_names(ctx: BuildContext) -> None:
    wb = ctx.wb
    for row in ctx.project.unit_price.rows:
        name = f"DG_{row.code}"
        wb.defined_names[name] = DefinedName(name, attr_text=f"{SHEET_UNIT_PRICE}!$C${ctx.unit_price_rows[row.code]}")
    wb.defined_names["PHUONG_AN"] = DefinedName("PHUONG_AN", attr_text=f"{SHEET_PAYMENT}!$P$2")
    wb.defined_names["KY_THANH_TOAN"] = DefinedName("KY_THANH_TOAN", attr_text=f"{SHEET_PAYMENT}!$P$3")


def _write_input_register(ctx: BuildContext) -> None:
    """Sheet ẩn O_NHAP: sổ mọi ô nhập (A–D) và mọi ô Kiểm đầu vào (F–I); cổng G6 và kiem_nhap_sai.py đọc sheet này."""
    ws = ctx.wb.create_sheet(SHEET_INPUTS)
    title(ws, "SỔ Ô NHẬP", "Sheet ẩn, máy đọc: mỗi ô nhập thuộc một loại; cổng thử sai đặt giá trị sai vào từng ô và đòi có ô Kiểm báo.", "I")
    header(ws, 4, ("Sheet", "Ô", "Loại", "Ý nghĩa", "", "Sheet ô Kiểm", "Ô Kiểm", "Chữ khi ổn", "Tên"))
    for k, cell in enumerate(ctx.inputs):
        for col, value in zip("ABCD", (cell.sheet, cell.ref, cell.kind, cell.label)):
            put(ws, f"{col}{5 + k}", value, size=9)
    for k, check in enumerate(ctx.input_checks):
        for col, value in zip("FGHI", (check.sheet, check.ref.replace("$", ""), check.ok_text, check.label)):
            put(ws, f"{col}{5 + k}", value, size=9)
    widths(ws, (22, 14, 16, 60, 3, 22, 10, 12, 30))
    ws.sheet_state = "hidden"


def _reorder_sheets(ctx: BuildContext) -> None:
    wb = ctx.wb
    have = sorted(ws.title for ws in wb.worksheets)
    order = sheet_order(ctx.shape.quote_sheets, ctx.shape.breakdown_sheets)
    if sorted(order) != have:
        raise RuntimeError(f"Danh sách sheet lệch với thứ tự chuẩn: {sorted(set(order) ^ set(have))}")
    wb._sheets = [wb[t] for t in order]
    wb.active = 0


def _page_setup(ctx: BuildContext) -> None:
    main = main_sheets(ctx.shape.quote_sheets)
    for ws in ctx.wb.worksheets:
        ws.sheet_view.showGridLines = False
        ws.sheet_properties.tabColor = TAB_MAIN if ws.title in main else TAB_OTHER
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
    notice = ctx.wb[SHEET_NOTICE]
    notice.page_setup.orientation = "portrait"
    notice.page_setup.fitToHeight = 1
