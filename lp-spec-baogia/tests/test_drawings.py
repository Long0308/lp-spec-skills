# -*- coding: utf-8 -*-
"""Đọc mã tờ từ tên DWG và kê khai một gói hồ sơ nhỏ."""
from __future__ import annotations

from pathlib import Path

from lp_baogia.drawings import build_register, render_markdown, sheet_codes_from_name


def test_range_expands_to_eight_codes() -> None:
    assert sheet_codes_from_name("BMS-001~003,101~105.dwg") == [
        "BMS-001", "BMS-002", "BMS-003", "BMS-101", "BMS-102", "BMS-103", "BMS-104", "BMS-105",
    ]


def test_last_code_in_name_wins() -> None:
    assert sheet_codes_from_name("DA1-FF-BMS-201.dwg") == ["BMS-201"]


def test_plain_code_and_lowercase() -> None:
    assert sheet_codes_from_name("pd-101.DWG") == ["PD-101"]


def test_name_without_code_gives_empty() -> None:
    assert sheet_codes_from_name("XREF FRAME - A1.dwg") == []
    assert sheet_codes_from_name("DA1-DD-BIA.dwg") == []  # "DD-BIA" không phải mã dạng CHỮ-3SỐ


def test_register_counts_small_package(tmp_path: Path) -> None:
    pkg = tmp_path / "goi"
    (pkg / "01. BMS").mkdir(parents=True)
    (pkg / "01. BMS" / "BMS-001~002.dwg").write_bytes(b"")
    (pkg / "01. BMS" / "X-BMS-201.dwg").write_bytes(b"")
    (pkg / "01. BMS" / "khung.dwg").write_bytes(b"")
    (pkg / "01. BMS" / "ghi_chu.txt").write_bytes(b"")
    (pkg / "02. RVT").mkdir()
    (pkg / "02. RVT" / "mo_hinh.rvt").write_bytes(b"")
    (pkg / "tep_roi.pdf").write_bytes(b"")  # tệp ở gốc không thuộc bộ môn nào

    register = build_register(str(pkg))

    assert [b["thu_muc"] for b in register["bo_mon"]] == ["01. BMS", "02. RVT"]
    bms = register["bo_mon"][0]
    assert bms["so_dwg"] == 3
    assert bms["so_ma_dwg"] == 3  # BMS-001, BMS-002, BMS-201
    assert bms["dwg_khong_ma"] == ["01. BMS/khung.dwg"]
    assert bms["so_khac"] == 1
    assert register["tong"] == {"so_pdf": 0, "so_trang_pdf": 0, "so_dwg": 3, "so_rvt": 1, "so_khac": 1}
    md = render_markdown(register)
    assert "| **Cộng** | 0 | 0 | 3 |  | 1 | 1 |  |  |" in md
    assert any("DWG không đọc được mã tờ từ tên" in line for line in md)
