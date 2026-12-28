# -*- coding: utf-8 -*-
"""Thuế mặc định 8 % (anh Long chốt 22/12/2026) là Ô NHẬP đổi được; dòng KIỂM ĐẦU VÀO gom mọi ô đối chiếu số."""
from __future__ import annotations

from pathlib import Path

import openpyxl

from lp_baogia import build_workbook, default_logo_path, load_project
from lp_baogia.gate import has_input_fill
from lp_baogia.sheets.summary import INPUT_CHECK_ROW_LABEL


def test_vat_is_editable_input_and_zero_checks_are_collected(tmp_path: Path) -> None:
    wb = openpyxl.load_workbook(build_workbook(load_project("da1"), tmp_path / "a.xlsx", default_logo_path()))
    ws = wb["DON_GIA"]
    cell = next(ws[f"C{r}"] for r in range(5, ws.max_row + 1) if ws[f"A{r}"].value == "VAT")
    assert cell.value == 0.08 and has_input_fill(cell)
    total = wb["TONG_HOP"]
    formula = next(total[f"C{r}"].value for r in range(1, total.max_row + 1) if total[f"B{r}"].value == INPUT_CHECK_ROW_LABEL)
    assert len(formula) < 8192
    for sheet in ("TONG_HOP", "Option 01", "THANH_TOAN", "DON_GIA", "LO_TRINH", "CHI_TIET_KHU_VUC", "THONG_BAO_TT"):
        assert f"đối chiếu {sheet} khác 0" in formula, sheet
