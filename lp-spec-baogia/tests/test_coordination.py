# -*- coding: utf-8 -*-
"""Sheet KE_HOACH_PHOI_HOP: vị trí, bảng trích sổ tay nguyên văn, ô nhập, công thức ngày họp.
Phép kiểm nguyên văn đọc thẳng dữ liệu sổ tay (bỏ qua nếu máy không có thư mục dữ liệu)."""
from __future__ import annotations

import json
from pathlib import Path

import openpyxl
import pytest

from lp_baogia import build_workbook, default_logo_path, load_project
from lp_baogia.gate import has_input_fill
from lp_baogia.names import SHEET_COORDINATION, SHEET_PROCESS, sheet_order
from lp_baogia.shape import shape_of_project
from lp_baogia.sheets.coordination import FLOWCHART_EDGES, FLOWCHART_NODES, HANDBOOK_HEADER, HANDBOOK_ROWS, ROUND_ROWS

HANDBOOK_DIR = Path(r"D:\61.SetupAgent-cde\Data Governance\So_Tay_BIM_HST_AI")
TABLE_ID = "sotay-bim-hst-2026.12.22::B53"
FLOW_ID = "sotay-bim-hst-2026.12.22::B54::LD"


def _records(path: Path):
    with path.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("phoi_hop") / "DA1_phoi_hop.xlsx"
    return build_workbook(load_project("da1"), out, default_logo_path())


@pytest.fixture(scope="module")
def ws(built: Path):
    return openpyxl.load_workbook(built)[SHEET_COORDINATION]


def _find(ws, col: str, prefix: str) -> int:
    for r in range(1, ws.max_row + 1):
        v = ws[f"{col}{r}"].value
        if isinstance(v, str) and v.startswith(prefix):
            return r
    raise AssertionError(f"không thấy {col} bắt đầu bằng {prefix!r}")


def test_sheet_placed_right_after_quy_trinh(built: Path) -> None:
    wb = openpyxl.load_workbook(built, read_only=True)
    names = wb.sheetnames
    assert names.index(SHEET_COORDINATION) == names.index(SHEET_PROCESS) + 1
    shape = shape_of_project(load_project("da1"))  # T37: thứ tự sheet theo số phương án của dự án
    assert tuple(names) == sheet_order(shape.quote_sheets, shape.breakdown_sheets)


def test_handbook_table_written_verbatim(ws) -> None:
    r = _find(ws, "A", "BẢNG 1")
    assert tuple(ws.cell(row=r + 1, column=j).value for j in range(1, 6)) == HANDBOOK_HEADER
    for k, row in enumerate(HANDBOOK_ROWS):
        got = tuple(ws.cell(row=r + 2 + k, column=j).value or "" for j in range(1, 6))
        assert got == row
        assert "Bảng 53, tr.158" in ws.cell(row=r + 2 + k, column=6).value


def test_project_plan_inputs_and_formulas(ws) -> None:
    r = _find(ws, "A", "BẢNG 2")
    start, cycle, rounds = ws[f"C{r + 1}"], ws[f"C{r + 2}"], ws[f"C{r + 3}"]
    assert has_input_fill(start) and has_input_fill(cycle) and has_input_fill(rounds)
    assert start.value == '=IF(LO_TRINH!$C$3="","",LO_TRINH!$C$3)'
    assert cycle.value is None and rounds.value is None  # Chờ chốt, không tự điền
    assert ws[f"D{r + 2}"].value == "Chờ chốt" and ws[f"D{r + 3}"].value == "Chờ chốt"
    h = r + 5
    first = ws[f"D{h + 1}"].value
    assert first.startswith("=IF(OR(") and "WORKDAY(" in first and "LO_TRINH!$M$5:$M$24" in first and f"$C${r + 1}" in first
    assert ws[f"A{h + ROUND_ROWS}"].value == ROUND_ROWS
    project_rounds = load_project("da1").coordination.rounds
    assert ws[f"B{h + 1}"].value == project_rounds[0].area
    blank = h + len(project_rounds) + 1
    assert ws[f"B{blank}"].value is None and has_input_fill(ws[f"B{blank}"])


def test_flowchart_table_has_eight_steps_and_warning(ws) -> None:
    r = _find(ws, "A", "BẢNG 3")
    assert ws[f"A{r + 1}"].value.startswith("LƯU ĐỒ DO AI ĐỌC ẢNH, CHƯA CÓ NGƯỜI DUYỆT")
    for k, (node_id, _kind, text, tt, owner) in enumerate(FLOWCHART_NODES):
        rr = r + 3 + k
        assert (ws[f"A{rr}"].value, ws[f"C{rr}"].value, ws[f"D{rr}"].value, ws[f"E{rr}"].value) == (node_id, text, tt, owner)
    assert "Không đạt → n5" in ws[f"F{r + 6}"].value and "Đạt → n8" in ws[f"F{r + 6}"].value


@pytest.mark.skipif(not (HANDBOOK_DIR / "sotay_tables.jsonl").is_file(), reason="không có dữ liệu sổ tay trên máy")
def test_handbook_rows_match_source_data() -> None:
    table = next(r for r in _records(HANDBOOK_DIR / "sotay_tables.jsonl") if r["id"] == TABLE_ID)
    seg = table["segments"][0]
    assert tuple(seg["header"]) == HANDBOOK_HEADER
    source_rows = [tuple(row) for row in seg["rows"]]
    matched = sum(1 for row in HANDBOOK_ROWS if row in source_rows)
    assert matched == len(HANDBOOK_ROWS) == len(source_rows) == 13
    assert (table["page_start"], table["no"], table["section_id"]) == (158, 53, "5.3.1/b/s~5")


@pytest.mark.skipif(not (HANDBOOK_DIR / "sotay_flowcharts.jsonl").is_file(), reason="không có dữ liệu sổ tay trên máy")
def test_flowchart_matches_source_data() -> None:
    flow = next(r for r in _records(HANDBOOK_DIR / "sotay_flowcharts.jsonl") if r["id"] == FLOW_ID)
    nodes = [(n["id"], n["kind"], n["text"], n["tt"], n["owner"]) for n in flow["nodes"]]
    edges = [(e["from"], e["to"], e["label"]) for e in flow["edges"]]
    assert nodes == list(FLOWCHART_NODES) and len(nodes) == 8
    assert edges == list(FLOWCHART_EDGES) and len(edges) == 8
    assert flow["source"] == "ai_doc_anh" and flow["pages"] == [159]
