# -*- coding: utf-8 -*-
"""Phương án chỉ dựng một số khối (OptionSpec.block_scope) và số lượng gói riêng (package_quantities)."""
from __future__ import annotations

import dataclasses
import re
from pathlib import Path

import openpyxl
import pytest

from lp_baogia import build_workbook, default_logo_path, load_project
from lp_baogia.project import Project

EXCEL_FORMULA_MAX = 8192


@pytest.fixture(scope="module")
def project() -> Project:
    return load_project("da1")


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> openpyxl.Workbook:
    out = tmp_path_factory.mktemp("scope") / "da1.xlsx"
    return openpyxl.load_workbook(build_workbook(load_project("da1"), out, default_logo_path()))


def _ratios(wb: openpyxl.Workbook, sheet: str) -> dict[str, object]:
    ws = wb[sheet]
    return {ws[f"K{r}"].value: ws[f"L{r}"].value for r in range(29, 40) if ws[f"K{r}"].value}


def test_out_of_scope_blocks_have_zero_ratio_and_hidden_rows(built: openpyxl.Workbook) -> None:
    ratios = _ratios(built, "Option 01")
    assert [v for k, v in ratios.items() if k.startswith("Kiến trúc, kết cấu: ")] == [1, 0, 0, 1]
    assert (ratios["Tầng hầm B1 - B3"], ratios["Khối đế, tầng 1 - 6"], ratios["Khối tháp, tầng 7 - 27"], ratios["Tầng kỹ thuật mái"]) == (1, 0, 0, 1)
    ws = built["Option 01"]
    for r in range(13, 214):
        name = str(ws[f"B{r}"].value or "")
        if name.startswith(("T1 -", "T1-T6 -", "T7-T27 -")):
            assert ws.row_dimensions[r].hidden, name
        if name.startswith(("B1 - Layout", "B1-B3 -", "RF - Layout")):
            assert not ws.row_dimensions[r].hidden, name


def test_full_option_keeps_every_block(built: openpyxl.Workbook) -> None:
    ratios = _ratios(built, "Option 03")
    assert all(v == 1 for k, v in ratios.items() if not k.startswith("Combine trục đứng"))


def test_breakdown_quantities_follow_the_scope(built: openpyxl.Workbook) -> None:
    ws = built["DIEN_GIAI_OP1"]
    rows = {ws[f"A{r}"].value: str(ws[f"F{r}"].value) for r in range(5, 20)}
    assert rows["A1"].count("DIEN_TICH!") == 2 and rows["B1"].count("DIEN_TICH!") == 1  # hầm + mái; bốn hệ giá chung chỉ còn mái
    assert rows["B5"].count("DIEN_TICH!") == 1  # hầm dùng đơn giá riêng


def test_option_text_says_what_is_left_out(built: openpyxl.Workbook) -> None:
    texts = [str(c.value) for row in built["Option 01"].iter_rows(max_col=9) for c in row if c.value is not None]
    assert "- Không dựng mô hình ở khối đế, khối tháp: các phần này không thuộc phương án và chưa nằm trong giá." in texts
    assert not any("Không dựng mô hình ở" in str(c.value) for row in built["Option 03"].iter_rows(max_col=9) for c in row)


def test_conditions_name_area_and_people_per_option(built: openpyxl.Workbook) -> None:
    """Giám khảo 25/12/2026: điều kiện chung còn ghi một số người, một diện tích cho mọi phương án."""
    texts = [str(c.value) for row in built["DIEU_KIEN"].iter_rows() for c in row if c.value is not None]
    people = next(t for t in texts if "11. Giá đã gồm" in t)
    area = next(t for t in texts if "1. Giá trị từng phương án" in t)
    rows = {built["DON_GIA"][f"A{r}"].value: r for r in range(5, 60)}
    assert f"$C${rows['SL_PCPM_1']}" in people and f"$C${rows['SL_PCPM']}" in people and "Option 1 là" in people
    assert area.count("DIEN_TICH!") == 3 and "Option 1" in area


def test_no_formula_exceeds_the_excel_limit(built: openpyxl.Workbook) -> None:
    """Quá 8.192 ký tự thì Excel từ chối mở cả file (đo 25/12/2026 khi thêm một tham số ở DON_GIA)."""
    longest = max(len(c.value) for ws in built for row in ws.iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("="))
    assert longest < EXCEL_FORMULA_MAX


@pytest.mark.parametrize(("change", "message"), [
    ({"block_scope": ("Hầm lạ",)}, "không có trong AREA.blocks"),
    ({"package_quantities": {"SL_PCPM": "KHONG_CO"}}, "không có ở DON_GIA"),
    ({"package_quantities": {"KT": "SL_PCPM_1"}}, "không phải mã số lượng gói"),
])
def test_wrong_scope_is_refused(project: Project, change: dict[str, object], message: str) -> None:
    first = dataclasses.replace(project.options[0], **change)
    with pytest.raises(ValueError, match=message):
        dataclasses.replace(project, options=(first, *project.options[1:]))


def test_reference_option_must_cover_every_block(project: Project) -> None:
    last = dataclasses.replace(project.options[2], block_scope=("Mái",), has_services=False, has_riser=False)
    with pytest.raises(ValueError, match="phương án gốc 3 phải dựng mọi khối"):
        dataclasses.replace(project, options=(*project.options[:2], last))


def test_scope_with_deductions_is_refused(project: Project) -> None:
    with pytest.raises(ValueError, match="chưa hỗ trợ"):
        dataclasses.replace(project.options[1], block_scope=("Mái",))


def test_scope_with_riser_is_refused_but_combine_drawing_is_allowed(project: Project) -> None:
    """Trục đứng là gói theo tháp nên chưa đi cùng phạm vi khối; bản vẽ combine thì tính trên các khối trong phạm vi."""
    with pytest.raises(ValueError, match="combine trục đứng"):
        dataclasses.replace(project.options[0], has_riser=True)
    assert project.options[0].has_services and not project.options[0].includes_riser


def test_scoped_option_prices_combine_drawing_only_on_its_blocks(built: openpyxl.Workbook) -> None:
    """Anh chốt 25/12/2026: bản vẽ combine ở cả ba phương án; Option 1 chỉ trên hầm và mái, dòng của đế và tháp ẩn và tỷ lệ 0; không có trục đứng."""
    ws = built["Option 01"]
    ratios = _ratios(built, "Option 01")
    assert ratios["Bản vẽ combine (1 = thuộc phương án; xung đột đã gồm sẵn)"] == 1 and ratios["Combine trục đứng (1 = thuộc phương án)"] == 0
    drawing = {str(ws[f"B{r}"].value): r for r in range(13, ws.max_row + 1) if str(ws[f"B{r}"].value).endswith("MEPF combine drawing submission")}
    assert len(drawing) == 23
    for name, r in drawing.items():
        in_scope = name.startswith(("B1 -", "B2 -", "B3 -", "RF -"))
        assert ws.row_dimensions[r].hidden == (not in_scope), name
        assert re.fullmatch(r"=IF\(\$L\$\d+=0,0,\$L\$\d+\)", str(ws[f"G{r}"].value)), name  # tỷ lệ khối = 0 thì bản vẽ combine của khối cũng 0
    riser = next(r for r in range(13, ws.max_row + 1) if str(ws[f"B{r}"].value).startswith("Combine trục đứng"))
    assert ws.row_dimensions[riser].hidden and ws[f"G{riser}"].value.startswith("=$L$")
    texts = [str(c.value) for row in ws.iter_rows(max_col=9) for c in row if c.value is not None]
    assert any(t.startswith("- Dòng combine trục đứng không thuộc phương án này") for t in texts)


def test_scoped_breakdown_counts_combine_drawing_on_the_scope_area(built: openpyxl.Workbook) -> None:
    """Sheet diễn giải của phương án theo khối: khối lượng bản vẽ combine = diện tích các khối trong phạm vi, không có dòng trục đứng."""
    ws = built["DIEN_GIAI_OP1"]
    rows = {ws[f"A{r}"].value: r for r in range(5, 40) if ws[f"A{r}"].value}
    assert "C1" in rows and "C2" in rows and "C3" not in rows
    assert ws[f"F{rows['C2']}"].value == ws[f"F{rows['A1']}"].value and str(ws[f"F{rows['C2']}"].value).count("DIEN_TICH!") == 2  # hầm + mái
    assert str(ws[f"C{rows['C2']}"].value).startswith("Khu vực dựng: Tầng hầm, Mái.")
    full = built["DIEN_GIAI_OP3"]
    assert "C3" in {full[f"A{r}"].value for r in range(5, 40)}
