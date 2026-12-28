# -*- coding: utf-8 -*-
"""Bảng nhóm mặt bằng ↔ số hiệu bản vẽ ở HO_SO_BAN_VE: khớp nhóm của DIEN_TICH, ô thiếu ghi THIẾU, loại mặt bằng là công thức đếm."""
from __future__ import annotations

import dataclasses
from pathlib import Path

import openpyxl
import pytest

from lp_baogia import build_workbook, default_logo_path, load_project
from lp_baogia.names import SHEET_AREA, SHEET_DRAWINGS
from lp_baogia.project import PlanSheetRow
from lp_baogia.sheets.annexes import PLAN_HEADER, PLAN_SHEET_MISSING


def _table(wb) -> list[list]:
    ws = wb[SHEET_DRAWINGS]
    first = next(r for r in range(1, ws.max_row + 1) if ws[f"A{r}"].value == PLAN_HEADER)
    rows = []
    for r in range(first + 1, ws.max_row + 1):
        if not str(ws[f"H{r}"].value or "").startswith("="):
            break
        rows.append([ws.cell(r, c).value for c in range(1, 9)])
    return rows


def test_every_plan_has_its_sheet_numbers(tmp_path: Path) -> None:
    out = tmp_path / "da1.xlsx"
    build_workbook(load_project("da1"), out, default_logo_path())
    rows = _table(openpyxl.load_workbook(out))
    assert len(rows) == 23
    codes = [c for row in rows for c in row[1:7] if c != PLAN_SHEET_MISSING]
    assert len(codes) == len(set(codes)) == 137  # 138 tờ mặt bằng, trừ PD-247 (tầng mái, ngoài diện tích tính giá)
    by_plan = {row[0]: row for row in rows}
    assert by_plan["Tầng 12"][3] == "PD-213"
    assert by_plan["Tầng 14, 23"][5] == PLAN_SHEET_MISSING
    assert all(f"COUNTIF({SHEET_AREA}!" in row[7] for row in rows)


def test_plan_not_in_area_table_is_rejected(tmp_path: Path) -> None:
    project = load_project("da1")
    table = project.drawings.plan_sheets
    wrong = dataclasses.replace(table, rows=(*table.rows[:-1], PlanSheetRow("Tầng 99", table.rows[-1].sheets)))
    bad = dataclasses.replace(project, drawings=dataclasses.replace(project.drawings, plan_sheets=wrong))
    with pytest.raises(ValueError, match="Tầng 99"):
        build_workbook(bad, tmp_path / "x.xlsx", default_logo_path())
