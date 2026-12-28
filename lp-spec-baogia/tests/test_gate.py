# -*- coding: utf-8 -*-
"""Cổng kiểm G1–G4 trên workbook nhỏ dựng tại chỗ.

openpyxl không ghi giá trị tính sẵn cho ô công thức, nên để giả lập file đã được
Excel tính lại, test chèn `<v>…</v>` vào XML của sheet sau khi lưu."""
from __future__ import annotations

import shutil
import zipfile
from pathlib import Path

import openpyxl
from openpyxl import Workbook
from openpyxl.styles import PatternFill

from lp_baogia.gate import check_workbook, format_report

SHEET_XML = "xl/worksheets/sheet1.xml"


def _inject_cached_values(path: Path, replacements: dict[str, str]) -> None:
    """Thay `<f>công thức</f><v></v>` bằng `<f>công thức</f><v>giá trị</v>` trong XML sheet 1."""
    tmp = path.with_suffix(".tmp")
    with zipfile.ZipFile(path) as src, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            data = src.read(item.filename)
            if item.filename == SHEET_XML:
                text = data.decode("utf-8")
                for formula, value in replacements.items():
                    needle = f"<f>{formula}</f><v></v>"
                    assert needle in text, f"không thấy {needle!r} trong XML"
                    text = text.replace(needle, f"<f>{formula}</f><v>{value}</v>")
                data = text.encode("utf-8")
            dst.writestr(item, data)
    shutil.move(str(tmp), str(path))


def _make_workbook(path: Path, zero_check_value: float, *, warning: bool = False, computed: bool = True) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "KIEM"
    ws["A1"] = 10
    ws["B1"] = "=A1*2"
    ws["B3"] = "Kiểm chéo với bảng diễn giải (phải = 0)"
    ws["C3"] = zero_check_value
    ws["B4"] = "Chênh lệch (0 = khớp; khác 0 khi sửa tay)"
    ws["C4"] = 0
    for ref in ("C3", "C4"):  # số gõ sẵn của fixture là ô nhập để G5 không bắt
        ws[ref].fill = PatternFill("solid", fgColor="DCEBFF")
    book = wb.create_sheet("O_NHAP")  # sổ ô nhập: G6 đòi mọi ô nền ô nhập đã khai loại
    book["A5"], book["B5"], book["C5"] = "KIEM", "C3:C4", "khong_am"
    if warning:
        ws["D6"] = "CHƯA ĐỦ 100 %"
    wb.save(path)
    if computed:
        _inject_cached_values(path, {"A1*2": "20"})
    return path


def test_nonzero_check_row_turns_g2_red(tmp_path: Path) -> None:
    report = check_workbook(_make_workbook(tmp_path / "lech.xlsx", 1500))
    g2 = report.gate("G2")
    assert g2.passed is False
    assert g2.summary == "dòng kiểm chéo: 2, ô khác 0: 1"
    assert g2.details[0].startswith("KIEM!C3 = 1,500")
    assert not report.passed


def test_zero_check_rows_turn_g2_green(tmp_path: Path) -> None:
    report = check_workbook(_make_workbook(tmp_path / "khop.xlsx", 0))
    assert report.gate("G2").passed is True
    assert report.gate("G2").summary == "dòng kiểm chéo: 2, ô khác 0: 0"
    assert report.passed
    assert format_report(report)[-1] == "KẾT QUẢ: ĐẠT"


def test_small_rounding_is_tolerated(tmp_path: Path) -> None:
    report = check_workbook(_make_workbook(tmp_path / "lam_tron.xlsx", 0.4))
    assert report.gate("G2").passed is True


def test_not_full_text_turns_g3_red(tmp_path: Path) -> None:
    report = check_workbook(_make_workbook(tmp_path / "chua_du.xlsx", 0, warning=True))
    g3 = report.gate("G3")
    assert g3.passed is False
    assert g3.details == ("KIEM!D6 = CHƯA ĐỦ 100 %",)
    assert format_report(report)[-1] == "KẾT QUẢ: CHƯA ĐẠT — 1 cổng đỏ"


def test_overpaid_text_turns_g3_red(tmp_path: Path) -> None:
    path = _make_workbook(tmp_path / "vuot.xlsx", 0)
    wb = openpyxl.load_workbook(path)
    wb["KIEM"]["D7"] = "ĐÃ THANH TOÁN VƯỢT: 766,407,600"
    wb.save(path)
    report = check_workbook(path)
    assert report.gate("G3").passed is False
    assert report.gate("G3").details == ("KIEM!D7 = ĐÃ THANH TOÁN VƯỢT: 766,407,600",)


def test_uncomputed_file_turns_g4_red(tmp_path: Path) -> None:
    report = check_workbook(_make_workbook(tmp_path / "chua_tinh.xlsx", 0, computed=False))
    g4 = report.gate("G4")
    assert g4.passed is False
    assert "chạy tinh_lai.ps1 -Luu trước" in g4.summary


def test_computed_file_turns_g4_green(tmp_path: Path) -> None:
    report = check_workbook(_make_workbook(tmp_path / "da_tinh.xlsx", 0))
    assert report.gate("G4").passed is True
    assert report.gate("G4").summary == "ô công thức: 1, chưa có giá trị lưu: 0"


def _make_g5_workbook(path: Path, *, sheet: str, hardcoded: bool) -> Path:
    """Sheet có một số gõ sẵn ở cột C; `hardcoded=False` thì tô nền ô nhập cho số đó."""
    wb = Workbook()
    ws = wb.active
    ws.title = sheet
    ws["A3"] = 7  # cột A (STT) không bị tính
    ws["B3"] = "Khối lượng"
    ws["C3"] = 1250
    if not hardcoded:
        ws["C3"].fill = PatternFill("solid", fgColor="DCEBFF")
    ws["D3"] = "=C3*2"
    wb.save(path)
    return path


def test_plain_number_outside_input_cell_turns_g5_red(tmp_path: Path) -> None:
    report = check_workbook(_make_g5_workbook(tmp_path / "go_san.xlsx", sheet="THANH_TOAN", hardcoded=True))
    g5 = report.gate("G5")
    assert g5.passed is False
    assert g5.details == ("THANH_TOAN!C3 = 1250",)


def test_input_fill_or_formula_keeps_g5_green(tmp_path: Path) -> None:
    report = check_workbook(_make_g5_workbook(tmp_path / "o_nhap.xlsx", sheet="THANH_TOAN", hardcoded=False))
    assert report.gate("G5").passed is True


def test_data_sheets_are_exempt_from_g5(tmp_path: Path) -> None:
    report = check_workbook(_make_g5_workbook(tmp_path / "du_lieu.xlsx", sheet="DIEN_TICH", hardcoded=True))
    assert report.gate("G5").passed is True
