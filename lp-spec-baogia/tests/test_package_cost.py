# -*- coding: utf-8 -*-
"""Chi phí theo gói (loại mục "goi": số lượng × giá gói, không theo m²): dòng form, diễn giải, tổng hợp và cổng chặn dữ liệu mâu thuẫn."""
from __future__ import annotations

import dataclasses
from pathlib import Path

import openpyxl
import pytest

from lp_baogia import build_workbook, default_logo_path, load_project
from lp_baogia.project import Project


@pytest.fixture(scope="module")
def project() -> Project:
    return load_project("da1")


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> openpyxl.Workbook:
    return openpyxl.load_workbook(build_workbook(load_project("da1"), tmp_path_factory.mktemp("goi") / "a.xlsx", default_logo_path()))


def _cell_of(wb: openpyxl.Workbook, code: str) -> str:
    ws = wb["DON_GIA"]
    return next(f"DON_GIA!$C${r}" for r in range(5, ws.max_row + 1) if ws[f"A{r}"].value == code)


@pytest.mark.parametrize("sheet", ["Option 01", "Option 02", "Option 03"])
def test_every_option_has_one_live_package_row(built: openpyxl.Workbook, sheet: str) -> None:
    ws = built[sheet]
    price, quantity = f"={_cell_of(built, 'PCPM')}", f"={_cell_of(built, 'SL_PCPM_1' if sheet == 'Option 01' else 'SL_PCPM')}"
    rows = [r for r in range(12, ws.max_row + 1) if ws[f"F{r}"].value == price]
    assert len(rows) == 1 and ws[f"E{rows[0]}"].value == quantity  # số người và giá gói trỏ về DON_GIA, không gõ cứng


@pytest.mark.parametrize("sheet", ["Option 01", "Option 02", "Option 03"])
def test_notes_say_what_the_package_covers(built: openpyxl.Workbook, sheet: str) -> None:
    text = " ".join(str(c.value) for row in built[sheet].iter_rows() for c in row if isinstance(c.value, str)).lower()
    assert "cde" in text and "phần mềm cho chủ đầu tư" in text


def test_package_without_form_section_is_reported(project: Project) -> None:
    form = project.quote_form
    kept = tuple(s for s in form.sections if all(b.kind != "goi" for b in s.blocks))
    assert len(kept) == len(form.sections) - 1
    with pytest.raises(ValueError, match="khối kiểu 'goi'"):
        dataclasses.replace(project, quote_form=dataclasses.replace(form, sections=kept))


def test_typed_number_instead_of_price_code_is_refused(project: Project) -> None:
    item = dataclasses.replace(project.breakdown.package_items[0], quantity=4)
    with pytest.raises(ValueError, match="phải có dạng"):
        dataclasses.replace(project, breakdown=dataclasses.replace(project.breakdown, package_items=(item,)))
