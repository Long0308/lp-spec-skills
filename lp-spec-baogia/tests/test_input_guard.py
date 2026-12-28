# -*- coding: utf-8 -*-
"""T27: sổ ô nhập, dòng KIỂM ĐẦU VÀO và phép thử của cổng thử sai (phần không cần Excel).
Phần động chạy bằng scripts/kiem_nhap_sai.py trên Excel thật."""
from __future__ import annotations

from pathlib import Path

import openpyxl
import pytest

from lp_baogia import build_workbook, default_logo_path, load_project
from lp_baogia.bad_input import build_plan
from lp_baogia.context import NUMERIC_KINDS
from lp_baogia.gate import has_input_fill
from lp_baogia.sheets.summary import INPUT_CHECK_ROW_LABEL


def _vat_cell(path: Path) -> str:
    """Địa chỉ ô VAT của DON_GIA: tìm theo mã, vì dòng dời khi thêm tham số."""
    ws = openpyxl.load_workbook(path, read_only=True)["DON_GIA"]
    return next(f"C{k}" for k, row in enumerate(ws.iter_rows(min_col=1, max_col=1, values_only=True), 1) if row[0] == "VAT")


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return build_workbook(load_project("da1"), tmp_path_factory.mktemp("nhap") / "da1.xlsx", default_logo_path())


def test_every_numeric_input_is_probed(built: Path) -> None:
    plan = build_plan(built)
    probed = {(p.sheet, p.cell) for p in plan.probes}
    for cell in ("H7", "H35", "E8"):  # H7: ô giám khảo vòng 10 bắt được
        assert ("DIEN_TICH", cell) in probed
    assert {("DON_GIA", "C5"), ("DON_GIA", _vat_cell(built)), ("THANH_TOAN", "P3"), ("THANH_TOAN", "I261")} <= probed
    wb = openpyxl.load_workbook(built)
    kinds = {(s, r): k for s, r, k in wb["O_NHAP"].iter_rows(min_row=5, max_col=3, values_only=True) if s}
    assert NUMERIC_KINDS <= set(kinds.values())
    assert sum(has_input_fill(c) for ws in wb for row in ws.iter_rows() for c in row) > 600


def test_floor_areas_still_sum_to_agreed_total(built: Path) -> None:
    project = load_project("da1")
    agreed = next(r.value for r in project.unit_price.rows if r.code == "DT_CHOT")
    assert sum(f.total for f in project.area.floors) == agreed == 75138


def test_summary_row_collects_every_input_check_and_register_is_hidden(built: Path) -> None:
    wb = openpyxl.load_workbook(built)
    ws = wb["TONG_HOP"]
    row = next(r for r in range(1, ws.max_row + 1) if ws[f"B{r}"].value == INPUT_CHECK_ROW_LABEL)
    formula = ws[f"C{row}"].value.replace("$", "")
    checks = [(s, c) for s, c in wb["O_NHAP"].iter_rows(min_row=5, min_col=6, max_col=7, values_only=True) if s]
    assert len(checks) == 12 and all(c in formula for _s, c in checks)  # 12: thêm ô Kiểm nhân lực của LO_TRINH (T34)
    assert wb["O_NHAP"].sheet_state == "hidden"


def test_date_inputs_are_probed_with_text_and_guarded_by_a_check(built: Path) -> None:
    """Giám khảo T38: ô ngày bắt đầu của LO_TRINH nhận chữ "abc", bảng lấy chữ làm ngày mà ô Kiểm vẫn báo hợp lệ.
    Máy thử sai nay gõ chữ vào MỌI ô ngày; ô Kiểm của LO_TRINH và KE_HOACH_PHOI_HOP phải xét các ô đó."""
    from lp_baogia.bad_input import PROBES, TEXT_PROBE
    from lp_baogia.context import KIND_DATE
    from lp_baogia.sheets.roadmap import HOLIDAY_COUNT, HOLIDAY_RANGE, ROADMAP_INPUT_MISMATCH, START_CELL

    assert PROBES[KIND_DATE] == (TEXT_PROBE, -5, 46000.5)  # chữ, số âm, số lẻ giờ
    plan = build_plan(built)
    date_probes = {(p.sheet, p.cell) for p in plan.probes if p.kind == KIND_DATE}
    assert ("LO_TRINH", START_CELL) in date_probes
    assert {p.value for p in plan.probes if (p.sheet, p.cell) == ("LO_TRINH", START_CELL)} == {TEXT_PROBE, -5, 46000.5}
    assert sum(1 for sheet, _cell in date_probes if sheet == "LO_TRINH") == 1 + HOLIDAY_COUNT
    assert any(sheet == "KE_HOACH_PHOI_HOP" for sheet, _cell in date_probes)

    wb = openpyxl.load_workbook(built)

    def check_formula(sheet: str, needle: str) -> str:
        found = [c.value for row in wb[sheet].iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("=") and needle in c.value]
        assert len(found) == 1, f"{sheet}: cần đúng một ô Kiểm chứa {needle!r}, thấy {len(found)}"
        return found[0]

    roadmap = check_formula("LO_TRINH", ROADMAP_INPUT_MISMATCH)
    start = f"${START_CELL[0]}${START_CELL[1:]}"
    assert f'AND({start}<>"",IFERROR(OR(NOT(ISNUMBER({start})),{start}<1,{start}<>INT({start})),TRUE))' in roadmap, "ngày bắt đầu là chữ, số âm hoặc số lẻ phải làm Kiểm báo"
    assert f"MIN({HOLIDAY_RANGE})<1" in roadmap and f"{HOLIDAY_RANGE}<>INT({HOLIDAY_RANGE})" in roadmap
    assert f"COUNTA({HOLIDAY_RANGE})<>COUNT({HOLIDAY_RANGE})" in roadmap, "ô ngày nghỉ có chữ phải làm Kiểm báo"
    coordination = check_formula("KE_HOACH_PHOI_HOP", "LỆCH: ngày họp đầu tiên")
    assert "NOT(ISNUMBER(C" in coordination and "<1," in coordination and "<>INT(" in coordination


@pytest.mark.skipif(__import__("os").environ.get("LP_TEST_EXCEL") != "1", reason="đặt LP_TEST_EXCEL=1 để chạy trên Excel thật")
def test_recalc_script_takes_numbers_and_text_in_one_run_and_reports_error_cells(built: Path, tmp_path: Path) -> None:
    """Giám khảo T38: `-Dat` có cả số lẫn chữ làm tinh_lai.ps1 chết với "Specified cast is not valid" (mã 2, không nêu ô).
    Nay phải chạy xong: chữ trong ô ngày bắt đầu ⇒ ô ngày kết thúc lỗi ⇒ mã thoát 1, ô Kiểm báo LỆCH, ô lỗi in chữ hiển thị."""
    import shutil
    import subprocess

    copy = tmp_path / "thu.xlsx"
    shutil.copyfile(built, copy)
    vat = f"DON_GIA!{_vat_cell(built)}"
    script = Path(__file__).resolve().parents[1] / "scripts" / "tinh_lai.ps1"
    result = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Path", str(copy),
         "-Dat", f"LO_TRINH!G5=2;LO_TRINH!C3='abc;{vat}=0.1", "-Doc", f"LO_TRINH!I5;LO_TRINH!J5;{vat};TONG_HOP!C20"],
        capture_output=True, timeout=300, check=False)
    out = result.stdout.decode("utf-8", errors="replace") + result.stdout.decode("cp1258", errors="replace")
    assert result.returncode == 1, out
    assert "LOI_CHAY" not in out and "LO_TRINH!I5 = abc" in out and "LO_TRINH!J5 = LOI_O #VALUE!" in out and f"{vat} = 0.1" in out
    assert "LO_TRINH" in out.split("TONG_HOP!C20 = ", 1)[1].splitlines()[0]


def test_actual_quantity_that_differs_from_contract_is_reported(built: Path) -> None:
    """Giám khảo T38 vòng 3: KL thực tế gõ 2,5 thay cho 16.350 làm giá trị thực hiện tụt mà không ô nào nói.
    Kiểm 7 so cột J với cột I; chữ của nó phải vào dòng ĐÃ ĐỔI và ghi chú tờ thông báo; máy thử sai có thử cột J."""
    from lp_baogia.bad_input import QUANTITY_LABEL, QUANTITY_PROBE, build_change_plan
    from lp_baogia.sheets.payment import QUANTITY_CHECK_LABEL, QUANTITY_MATCH
    from lp_baogia.sheets.summary import CHANGED_ROW_LABEL

    wb = openpyxl.load_workbook(built)
    pay = wb["THANH_TOAN"]
    row = next(r for r in range(1, pay.max_row + 1) if pay[f"G{r}"].value == QUANTITY_CHECK_LABEL)
    assert "phải = 0" not in QUANTITY_CHECK_LABEL and QUANTITY_MATCH in pay[f"N{row}"].value and "ABS(J" in pay[f"N{row}"].value
    ref = f"THANH_TOAN!$N${row}"
    summary = wb["TONG_HOP"]
    changed = next(summary[f"C{r}"].value for r in range(1, 40) if summary[f"B{r}"].value == CHANGED_ROW_LABEL)
    assert ref in changed and len(changed) < 8192
    assert ref in wb["THONG_BAO_TT"]["A24"].value
    probes = [p for p in build_change_plan(built) if p.label == QUANTITY_LABEL]
    assert len(probes) > 100 and {p.value for p in probes} == {QUANTITY_PROBE}


def test_input_check_names_the_broken_sheet_instead_of_a_generic_hint(built: Path) -> None:
    """Từng điều kiện của dòng KIỂM ĐẦU VÀO có IFERROR riêng: ô lỗi ở sheet nào thì tên sheet đó được nêu."""
    summary = openpyxl.load_workbook(built)["TONG_HOP"]
    formula = next(summary[f"C{r}"].value for r in range(1, 40) if summary[f"B{r}"].value == INPUT_CHECK_ROW_LABEL)
    assert 'IFERROR(\'Option 02\'!$L$18<>' in formula and "ABS('Option 02'!" in formula and formula.count("IFERROR(") > 20
