# -*- coding: utf-8 -*-
"""Đơn giá cơ điện riêng theo khối (tầng hầm), phòng kỹ thuật tính thêm theo tỷ lệ, bảng ranh giới công việc và cột trả lời của CAU_HOI."""
from __future__ import annotations

import dataclasses
from pathlib import Path

import openpyxl
import pytest

from lp_baogia import build_workbook, calibration, default_logo_path, load_project
from lp_baogia.project import BlockPrice, Project, consistency_problems
from lp_baogia.sheets.annexes import ANSWER_COL

BASEMENT_ROWS = {"B1": 5450, "B2": 5450, "B3": 5450}


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> openpyxl.Workbook:
    out = tmp_path_factory.mktemp("gia_khoi") / "da1.xlsx"
    build_workbook(load_project("da1"), out, default_logo_path())
    return openpyxl.load_workbook(out)


def _price_cells(wb: openpyxl.Workbook) -> dict[str, str]:
    ws = wb["DON_GIA"]
    return {str(ws[f"A{r}"].value): f"DON_GIA!$C${r}" for r in range(5, ws.max_row + 1) if ws[f"A{r}"].value}


def _quote_rows(ws, prefix: str) -> dict[str, int]:
    return {str(ws[f"B{r}"].value): r for r in range(12, ws.max_row + 1) if str(ws[f"B{r}"].value or "").startswith(f"{prefix} - ")}


@pytest.mark.parametrize("sheet", ["Option 01", "Option 02", "Option 03"])
def test_basement_rows_use_basement_prices_and_other_blocks_do_not(built: openpyxl.Workbook, sheet: str) -> None:
    ws, cells = built[sheet], _price_cells(built)
    for prefix in BASEMENT_ROWS:
        rows = _quote_rows(ws, prefix)
        got = [ws[f"F{r}"].value for name, r in rows.items() if "Layout" in name]
        assert sorted(got) == sorted(f"={cells[c]}" for c in ("P_HAM", "M_HAM", "F_HAM", "E_HAM"))
    tower = [ws[f"F{r}"].value for name, r in _quote_rows(ws, "T7").items() if "Layout" in name]
    assert sorted(tower) == sorted(f"={cells[c]}" for c in ("P", "M", "F", "E"))


def test_technical_room_sums_exactly_the_rows_of_its_own_floor(built: openpyxl.Workbook) -> None:
    ws, cells = built["Option 01"], _price_cells(built)
    rows = _quote_rows(ws, "B1")
    room = next(r for name, r in rows.items() if "Technical Room" in name)
    others = [r for name, r in rows.items() if "Technical Room" not in name]
    assert len(others) == 6  # 4 hệ + xung đột + combine
    assert ws[f"F{room}"].value == f"={cells['PKT']}+{cells['K_PKT_B1']}*SUM(H{min(others)}:H{max(others)})"
    podium_room = next(r for name, r in _quote_rows(ws, "T1").items() if "Technical Room" in name)
    assert ws[f"F{podium_room}"].value == f"={cells['PKT']}"


def test_own_price_fields_list_basement_codes_and_room_rates() -> None:
    """Ba tổng tiền so với số tính tay ở test_calibration.py (EXPECTED_TOTALS); ở đây chỉ xét đúng mã giá và đúng tầng."""
    project = load_project("da1")
    fields = calibration.own_price_fields(project)
    assert fields["block_codes"] == {"Tầng hầm": {"P": "P_HAM", "M": "M_HAM", "F": "F_HAM", "E": "E_HAM"}}
    assert [(r.area, r.rate_code) for r in fields["room_rates"]] == [(5450, "K_PKT_B1"), (5450, "K_PKT_B2"), (5450, "K_PKT_B3"), (234, "K_PKT_MAI")]


def _with_blocks(project: Project, *blocks: BlockPrice) -> Project:
    return dataclasses.replace(project, unit_price=dataclasses.replace(project.unit_price, block_prices=blocks))


@pytest.mark.parametrize(("block", "suffix", "words"), [
    ("Khối tháp", "HAM", "giảm trừ"), ("Khối lạ", "HAM", "không có trong AREA.blocks"), ("Tầng hầm", "SAI", "thiếu mã"),
])
def test_wrong_block_price_is_reported(block: str, suffix: str, words: str) -> None:
    """Dự án tự kiểm lúc dựng: khai sai là dừng ngay, không ra file."""
    with pytest.raises(ValueError, match=words):
        _with_blocks(load_project("da1"), BlockPrice(block, suffix, "MEP_HAM"))


def test_projects_without_block_prices_are_unchanged() -> None:
    for code in ("mau", "mau2"):
        project = load_project(code)
        assert project.unit_price.block_prices == () and project.room_rate_codes == () and consistency_problems(project) == []


# ---------------------------------------------------------------- phạm vi, câu hỏi (anh Long nêu 23/12/2026)
def test_work_boundaries_are_stated_in_every_place_the_client_reads(built: openpyxl.Workbook) -> None:
    def text(sheet: str) -> str:
        return "\n".join(str(c.value) for row in built[sheet].iter_rows() for c in row if c.value is not None)

    for sheet in ("Option 01", "Option 02", "Option 03", "PHAM_VI", "DIEU_KIEN", "CAU_HOI"):
        body = text(sheet)
        for phrase in ("conduit", "vị trí điển hình, phức tạp của hành lang, phòng kỹ thuật và tầng hầm", "hop drawing chi tiết từng hệ", "file CAD (.dwg)"):
            assert phrase in body, (sheet, phrase)
    assert "nhỏ hơn 50 mm, đèn" not in text("DIEU_KIEN") + text("PHAM_VI")


def test_every_question_has_a_group_and_an_answer_cell(built: openpyxl.Workbook) -> None:
    project, ws = load_project("da1"), built["CAU_HOI"]
    topics = [q.topic for q in project.questions.rows]
    assert len(topics) == len(set(topics)) and all(q.group for q in project.questions.rows)
    assert {"Phần mềm triển khai", "CDE", "Yêu cầu LOD 350", "Giá đỡ (support)", "Shop drawing cơ điện và file CAD"} <= set(topics)
    inputs = {(s, ref) for s, ref in built["O_NHAP"].iter_rows(min_row=5, max_col=2, values_only=True) if s}
    numbered = [r for r in range(5, ws.max_row + 1) if isinstance(ws[f"A{r}"].value, int)]
    assert [ws[f"A{r}"].value for r in numbered] == list(range(1, len(topics) + 1))
    assert all(("CAU_HOI", f"{ANSWER_COL}{r}") in inputs for r in numbered)
