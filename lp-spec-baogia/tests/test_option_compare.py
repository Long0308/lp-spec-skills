# -*- coding: utf-8 -*-
"""Tô màu phần khác nhau giữa hai phương án (QUOTE_FORM.compare): đúng dòng ở form báo giá, đúng ô ở PHAM_VI, phương án khác không tô."""
from __future__ import annotations

import dataclasses
from pathlib import Path

import openpyxl
import pytest

from lp_baogia import build_workbook, default_logo_path, load_project
from lp_baogia.project import ComparisonSpec, OptionCompare
from lp_baogia.styles import FILL_DIFF

GREEN = FILL_DIFF.fgColor.rgb


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> openpyxl.Workbook:
    return openpyxl.load_workbook(build_workbook(load_project("da1"), tmp_path_factory.mktemp("so") / "da1.xlsx", default_logo_path()))


def _tinted(wb: openpyxl.Workbook, sheet: str) -> list[str]:
    ws = wb[sheet]
    return [str(ws[f"B{r}"].value) for r in range(13, ws.max_row + 1) if ws[f"B{r}"].fill.fgColor.rgb == GREEN and ws[f"B{r}"].value]


def test_only_the_two_compared_options_are_tinted(built: openpyxl.Workbook) -> None:
    assert _tinted(built, "Option 01") == []
    two, three = _tinted(built, "Option 02"), _tinted(built, "Option 03")
    assert two[:-1] == three[:-1] and "khác với Option 3" in two[-1] and "khác với Option 2" in three[-1]


def test_tinted_rows_are_the_scope_that_differs(built: openpyxl.Workbook) -> None:
    rows = _tinted(built, "Option 03")[:-1]
    assert not any("Architecture" in t or "Structure" in t or "clash detection" in t or t.startswith("Gói phần cứng") for t in rows)
    assert not any(t.startswith(("B1 - Layout", "B2 - Layout", "B3 - Layout", "RF - Layout")) for t in rows)  # hầm và mái như nhau
    assert sum(t.startswith("T1 - Layout") for t in rows) == 4 and sum(t.startswith("T7 - Layout") for t in rows) == 4
    drawings = [t for t in rows if t.endswith("MEPF combine drawing submission")]  # Option 2 chỉ tính trên phần có dựng (26/12/2026): 6 tầng khối đế, 13 nhóm khối tháp
    assert len(drawings) == 19 and not any(t.startswith(("B1 ", "B2 ", "B3 ", "RF ")) for t in drawings)
    assert not any("Technical Room" in t for t in rows)  # ba hầm và mái như nhau (cùng dòng bản vẽ combine)
    assert not any(t.startswith("Combine trục đứng") for t in rows)  # Option 2 và 3 đều có trục đứng


def test_scope_sheet_tints_both_option_columns(built: openpyxl.Workbook) -> None:
    ws = built["PHAM_VI"]
    tinted = {c.coordinate for row in ws.iter_rows() for c in row if c.fill.fgColor.rgb == GREEN}
    assert tinted == {f"{col}{r}" for r in (8, 9, 10, 11, 12) for col in "GH"}  # ba hầm (5–7), mái (13) và trục đứng (14) như nhau


def test_clash_rows_are_visible_in_every_option(built: openpyxl.Workbook) -> None:
    """Anh Long 25/12/2026: phải bảo đảm việc xử lý xung đột; dòng này hiện ở mọi khối cơ điện mà phương án có dựng, kèm chữ "Đã gồm"."""
    for sheet, zones in (("Option 01", 4), ("Option 02", 23), ("Option 03", 23)):
        ws = built[sheet]
        rows = [r for r in range(13, ws.max_row + 1) if "MEPF clash detection" in str(ws[f"B{r}"].value) and not ws.row_dimensions[r].hidden]
        assert len(rows) == zones and all("Đã gồm trong đơn giá dựng mô hình" in ws[f"I{r}"].value for r in rows), sheet


def _compare_rows(wb: openpyxl.Workbook) -> dict[str, int]:
    ws = wb["SO_SANH"]
    return {str(ws[f"B{r}"].value): r for r in range(5, ws.max_row + 1) if ws[f"B{r}"].value}


def _price_rows(wb: openpyxl.Workbook) -> dict[str, int]:
    """Chỉ bảng 1 (tiền): dừng ở dòng TỔNG CHƯA VAT, vì bảng 2 (phạm vi) lặp tên dòng "Bản vẽ combine MEPF đệ trình"."""
    ws = wb["SO_SANH"]
    out: dict[str, int] = {}
    for r in range(5, ws.max_row + 1):
        if ws[f"B{r}"].value == "TỔNG CHƯA VAT":
            break
        if ws[f"B{r}"].value:
            out[str(ws[f"B{r}"].value)] = r
    return out


def test_comparison_sheet_marks_what_changes_between_neighbours(built: openpyxl.Workbook) -> None:
    ws, rows = built["SO_SANH"], _price_rows(built)
    marks = {name: tuple(ws[f"{col}{rows[name]}"].fill.fgColor.rgb == GREEN for col in "FG") for name in list(rows)[:10]}
    # A: 1→2 thêm đế, tháp; C, D: đổi ở cả hai bước; phòng kỹ thuật, xung đột: như nhau; bản vẽ combine: 1→2 đổi vì Option 1 chỉ có hầm và mái, 2→3 đổi vì Option 2 chỉ tính trên phần có dựng;
    # F trục đứng và G gói: chỉ 1→2
    assert list(marks.values()) == [(True, False), (False, False), (True, True), (True, True), (False, False), (False, False), (False, False), (True, True), (True, False), (True, False)]
    notes = [ws[f"H{r}"].value for r in range(5, 15)]
    assert all(notes) and "Cả ba phương án đều có" in notes[6]
    assert "Đã gồm trong đơn giá" in ws[f"C{rows['Xử lý xung đột (kiểm tra va chạm, báo cáo, sửa mô hình)']}"].value


def test_comparison_total_is_checked_against_the_quote_sheets(built: openpyxl.Workbook) -> None:
    ws, rows = built["SO_SANH"], _compare_rows(built)
    r = rows["Kiểm: trừ dòng TỔNG của sheet báo giá (phải = 0)"]
    assert all("'Option 0" in ws[f"{col}{r}"].value for col in "CDE")
    assert "đối chiếu SO_SANH" in str(built["TONG_HOP"][f"C{next(x for x in range(5, 40) if str(built['TONG_HOP'][f'B{x}'].value).startswith('KIỂM ĐẦU VÀO'))}"].value)


def test_wrong_comparison_texts_are_refused() -> None:
    project = load_project("da1")
    with pytest.raises(ValueError, match="comparison.steps có 1 câu, cần 2"):
        dataclasses.replace(project, comparison=ComparisonSpec(steps=("a",)))
    with pytest.raises(ValueError, match="comparison.price_notes"):
        dataclasses.replace(project, comparison=ComparisonSpec(price_notes={"Z": "a"}))


def test_project_without_comparison_has_no_tint(tmp_path: Path) -> None:
    wb = openpyxl.load_workbook(build_workbook(load_project("mau"), tmp_path / "mau.xlsx", default_logo_path()))
    assert not any(c.fill.fgColor.rgb == GREEN for ws in wb if ws.title != "SO_SANH" for row in ws.iter_rows() for c in row)


@pytest.mark.parametrize("options", [(2, 2), (0, 3), (2, 4)])
def test_wrong_pair_is_refused(options: tuple[int, int]) -> None:
    project = load_project("da1")
    form = dataclasses.replace(project.quote_form, compare=OptionCompare(options, ("a", "b")))
    with pytest.raises(ValueError, match="QUOTE_FORM.compare.options"):
        dataclasses.replace(project, quote_form=form)


def test_long_notes_get_enough_height(built: openpyxl.Workbook) -> None:
    """Ghi chú cuối trang là ô gộp nên Excel không tự giãn: 26/12/2026 ghi chú phạm vi Option 02 dài ba dòng bị cắt dòng cuối khi in."""
    for sheet in ("Option 01", "Option 02", "Option 03"):
        ws = built[sheet]
        notes = [(r, str(ws[f"B{r}"].value)) for r in range(13, ws.max_row + 1) if str(ws[f"B{r}"].value).startswith("- ")]
        assert len(notes) > 8 and all(ws.row_dimensions[r].height >= 15 * -(-len(t) // 185) for r, t in notes), sheet
