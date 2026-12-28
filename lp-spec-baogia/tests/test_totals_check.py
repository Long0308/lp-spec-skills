# -*- coding: utf-8 -*-
"""Đối chiếu tổng ba nơi và dữ liệu web cũ (lỗi thật 23/12/2026: đổi giá xong mà trang web vẫn giá cũ, không lệnh nào báo)."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import openpyxl
import pytest

from lp_baogia.totals_check import check_bundle_contains, check_export_current, check_web_data_fresh, compare_totals, excel_totals

BASE = ((100.0, 8.0, 108.0), (50.0, 4.0, 54.0))


def test_equal_totals_pass_and_each_wrong_figure_is_named() -> None:
    assert [x.ok for x in compare_totals("nội bộ", BASE, {"web": BASE})] == [True]
    wrong = compare_totals("nội bộ", BASE, {"web": ((100.0, 8.0, 108.0), (51.0, 4.0, 55.0))})[0]
    assert not wrong.ok and "PA2 chưa VAT: 51 ≠ 50" in wrong.text and "PA2 gồm VAT" in wrong.text and "PA1" not in wrong.text
    assert not compare_totals("nội bộ", BASE, {"web": BASE[:1]})[0].ok  # thiếu một phương án


def test_stale_web_data_and_bundle_are_reported(tmp_path: Path) -> None:
    new, used, page = tmp_path / "moi.js", tmp_path / "c.js", tmp_path / "t.html"
    new.write_bytes(b"gia = 4000;\n")
    used.write_bytes(b"gia = 4000;\r\n")
    page.write_bytes(b"<script>\ngia = 4000;\n</script>")
    assert check_web_data_fresh(new, used, "c").ok and check_bundle_contains(page, new).ok  # khác kiểu xuống dòng không phải là cũ
    used.write_bytes(b"gia = 2500;\n")
    page.write_bytes(b"<script>\ngia = 2500;\n</script>")
    stale = check_web_data_fresh(new, used, "c")
    assert not stale.ok and "xuat_web.py --du-an c" in stale.text
    assert not check_bundle_contains(page, new).ok
    assert not check_web_data_fresh(new, tmp_path / "khong-co.js", "c").ok


def test_uncalculated_workbook_is_refused(tmp_path: Path) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Option 01"
    ws["A5"], ws["H5"], ws["H6"], ws["H7"] = "TỔNG ( CHƯA BAO GỒM VAT)", 100, 8, 108
    path = tmp_path / "a.xlsx"
    wb.save(path)
    assert excel_totals(path, ["Option 01"]) == ((100.0, 8.0, 108.0),)
    ws["H6"] = "=H5*0.08"
    wb.save(path)
    with pytest.raises(ValueError, match="chưa tính lại"):
        excel_totals(path, ["Option 01"])


@pytest.mark.parametrize(("typed", "kind"), [(4000, "ĐẠT"), (3999, "ĐỎ"), (2500, "ĐỎ")])
def test_agreed_price_replaces_the_source_price_but_is_still_checked(skill_root: Path, typed: int, kind: str) -> None:
    """Giá chốt khác file nguồn: chỉ đúng giá chốt mới đạt; quay về giá nguồn cũ cũng đỏ."""
    import sys

    spec = importlib.util.spec_from_file_location("kiem_trich_test", skill_root / "scripts" / "kiem_trich.py")
    assert spec is not None and spec.loader is not None
    gate = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = gate
    spec.loader.exec_module(gate)
    gate.lay_value = lambda *_a: 2500
    cfg = {"doi_chieu_go_tay": {"don_gia": [{"khoa": "KT", "lay": {}, "bat_buoc": True, "gia_chot": {"gia_tri": 4000, "ly_do": "chốt"}}]}}
    checks = gate.check_prices_vs_hand({}, cfg, {"don_gia": {"KT": {"gia_tri": typed}}})
    assert [getattr(c, "kind", None) or next(v for v in vars(c).values() if v in ("ĐẠT", "ĐỎ", "CHÚ Ý")) for c in checks] == [kind]


def test_exported_data_is_compared_with_the_project_itself(tmp_path: Path) -> None:
    exported = tmp_path / "c.js"
    exported.write_bytes(b"gia = 4000;\r\n")
    assert check_export_current(exported, "gia = 4000;\n", "c").ok
    old = check_export_current(exported, "gia = 4500;\n", "c")
    assert not old.ok and "xuất lại" in old.text
