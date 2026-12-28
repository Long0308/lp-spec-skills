# -*- coding: utf-8 -*-
"""Xuất chữ Excel ra văn bản và so từng ô."""
from __future__ import annotations

from pathlib import Path

import openpyxl

from lp_baogia.text_dump import diff_cells, read_cells, write_dump


def _book(path: Path, price: int, hidden: bool = False) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Option 01"
    ws["A1"], ws["B2"] = "Tổng", price
    ws.row_dimensions[2].hidden = hidden
    wb.save(path)
    return path


def test_dump_marks_hidden_rows_and_writes_one_file_per_sheet(tmp_path: Path) -> None:
    files = write_dump(_book(tmp_path / "a.xlsx", 5, hidden=True), tmp_path / "chu")
    assert [f.name for f in files] == ["Option_01.txt"]
    assert files[0].read_text(encoding="utf-8") == "A1\tTổng\nB2 [ẩn]\t5\n"


def test_line_breaks_inside_a_cell_stay_on_one_line(tmp_path: Path) -> None:
    wb = openpyxl.Workbook()
    wb.active["A1"] = "dòng một\ndòng hai"
    wb.save(tmp_path / "n.xlsx")
    assert write_dump(tmp_path / "n.xlsx", tmp_path / "chu")[0].read_text(encoding="utf-8") == "A1\tdòng một\\ndòng hai\n"


def test_diff_lists_changed_added_and_removed_cells(tmp_path: Path) -> None:
    old, new = read_cells(_book(tmp_path / "a.xlsx", 5)), read_cells(_book(tmp_path / "b.xlsx", 6))
    assert diff_cells(old, old) == ()
    assert diff_cells(old, new) == ("Option 01!B2: 5 → 6",)
    assert diff_cells(old, {}) == ("Option 01!A1: Tổng → (trống)", "Option 01!B2: 5 → (trống)")
