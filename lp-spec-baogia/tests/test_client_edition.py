# -*- coding: utf-8 -*-
"""Bản gửi Chủ đầu tư: chỉ sheet cho phép, không công thức, không chữ nội bộ, tổng giữ nguyên.
File nguồn dựng bằng openpyxl chưa có giá trị tính sẵn nên test dựng một workbook giả có giá trị."""
from __future__ import annotations

import re
from pathlib import Path

import openpyxl
import pytest

from lp_baogia import build_workbook, default_logo_path, load_project
from lp_baogia.client_edition import client_sheets, find_blockers, make_client_workbook, quote_totals, rewrite_text

QUOTE_SHEET_NAMES = ("Option 01", "Option 02", "Option 03")  # T37: số phương án và tên sheet do dự án khai; ca thử này dựng ba phương án mặc định
CLIENT_SHEETS = client_sheets(QUOTE_SHEET_NAMES)


def _source(path: Path, *, note: str = "Ghi chú sạch", total: float | None = 1041132999.9999989) -> Path:
    wb = openpyxl.Workbook()
    wb.active.title = "DON_GIA"
    wb["DON_GIA"]["A1"] = "Hợp đồng TB Home"
    for name in CLIENT_SHEETS:
        ws = wb.create_sheet(name)
        ws["A1"] = name if name in QUOTE_SHEET_NAMES else "Tiêu đề"
        if name in QUOTE_SHEET_NAMES:
            ws["A20"], ws["H20"], ws["B21"] = "TỔNG ( CHƯA BAO GỒM VAT)", total, note
            ws["B15"], ws["F15"], ws["H15"] = "MEPF clash detection", 2500, 0
            ws.row_dimensions[15].hidden = True
            ws["K12"], ws["L13"] = "KIỂM SOÁT GIÁ (ngoài vùng in)", 123
    wb["CAU_HOI"]["D5"] = "Phân tích nội bộ"
    wb.save(path)
    return path


def test_only_client_sheets_and_control_block_removed(tmp_path: Path) -> None:
    wb = make_client_workbook(_source(tmp_path / "a.xlsx"), quote_sheets=QUOTE_SHEET_NAMES)
    assert tuple(wb.sheetnames) == CLIENT_SHEETS
    assert wb["Option 01"].max_column <= 9 and wb["CAU_HOI"]["D5"].value is None
    assert wb["Option 02"]["F15"].value is None  # đơn giá ở dòng ẩn không được lộ
    assert quote_totals(wb) == (1041133000,) * 3
    assert find_blockers(wb, ("TB Home",)) == []


@pytest.mark.parametrize("note", ["Theo hợp đồng TB Home", "đơn giá ở sheet DON_GIA", "số này là GIẢ ĐỊNH", "Chờ chốt: thuế suất đang 0 %", "=1+1", "mức ' + CDE_LEVEL + ' chốt sau"])
def test_internal_text_is_blocked(tmp_path: Path, note: str) -> None:
    wb = make_client_workbook(_source(tmp_path / "b.xlsx"), quote_sheets=QUOTE_SHEET_NAMES)
    wb["Option 02"]["B21"] = note
    assert len(find_blockers(wb, ("TB Home",))) == 1


def test_uncalculated_source_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="tinh_lai"):
        make_client_workbook(_source(tmp_path / "c.xlsx", total=None), quote_sheets=QUOTE_SHEET_NAMES)


def test_rewrites_drop_references_to_missing_sheets() -> None:
    # hai câu dưới là chữ riêng của dự án DA1 nên quy tắc nằm ở Project.client_rewrites, không ở lõi (T29)
    da1 = load_project("da1").client_rewrites
    assert rewrite_text("- Đơn giá từng hệ và giá gói lấy từ sheet DON_GIA; đổi ở đó", da1) is None
    assert "THANH_TOAN" not in (rewrite_text("10. Thanh toán theo lịch đợt ở sheet THANH_TOAN: tạm ứng 30%", da1) or "")
    assert rewrite_text("- Đơn giá từng hệ và giá gói lấy từ sheet DON_GIA; đổi ở đó") == "- Đơn giá từng hệ và giá gói lấy từ sheet DON_GIA; đổi ở đó"  # lõi không biết câu này


@pytest.mark.parametrize("code", ["da1", "mau", "mau2"])
def test_floor_title_hides_zero_unit_count(code: str, tmp_path: Path) -> None:
    """Tiêu đề tầng chỉ nêu số căn khi lớn hơn 0; bản gửi không được có câu "0 căn"."""
    wb = openpyxl.load_workbook(build_workbook(load_project(code), tmp_path / "x.xlsx", default_logo_path()))
    titles = [
        str(cell.value)
        for ws in wb.worksheets
        for row in ws.iter_rows()
        for cell in row
        if isinstance(cell.value, str) and '&" căn"' in cell.value
    ]
    assert titles
    assert all(re.search(r'&IF\(SUMIF\(.+\)>0,", "&SUMIF\(.+\)&" căn",""\)&"\)"$', t) for t in titles)
