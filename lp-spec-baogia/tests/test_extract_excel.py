# -*- coding: utf-8 -*-
"""Bước trích Excel (core/lp_baogia/extract_excel.py) và cổng scripts/kiem_trich.py.

Mọi workbook tự tạo trong thư mục tạm bằng openpyxl; ô công thức được chèn giá trị đã tính vào XML
(openpyxl không tự tính) để giống file Excel đã lưu. Không đụng file nguồn thật của dự án."""
from __future__ import annotations

import hashlib
import importlib.util
import re
import sys
import zipfile
from pathlib import Path
from typing import Any

import openpyxl
import pytest

from lp_baogia.extract_excel import (
    ExtractError,
    extract_floor_area_table,
    extract_package_lines,
    extract_project,
    extract_single_values,
    extract_tier_prices,
    extract_totals,
    extract_unit_mix,
    format_number_vn,
    normalize_text,
    open_workbook,
    render_markdown,
)

LINE_TEMPLATE: dict[str, Any] = {
    "sheet": "Dot 1",
    "neo_tieu_de": ["Stt", "Diễn Giải", "Đvt", "Đơn Giá", "Thành Tiền"],
    "cot": {"ten": "Diễn Giải", "don_vi": "Đvt", "so_luong": "KL HĐ", "don_gia": "Đơn Giá", "thanh_tien": "Thành Tiền"},
    "cot_tuy_chon": {"stt": "Stt"},
    "neo_cuoi": "TỔNG GIÁ TRỊ (Chưa VAT)",
}
AREA_SPEC: dict[str, Any] = {
    "neo_tieu_de": ["STT", "Tầng", "Khối", "Tổng DT sàn xây dựng"],
    "cot": {"ten": "Tầng", "khoi": "Khối", "dt_san": "Tổng DT sàn xây dựng (m²)"},
    "cot_tuy_chon": {"mat_bang_kt": "Mặt bằng KT (nhóm tầng)", "so_can": "Số căn"},
    "truong_so": ["dt_san", "so_can"],
    "nhom_mat_bang": ["mat_bang_kt"],
    "neo_cuoi": "TỔNG CỘNG",
}
MIX_SPEC: dict[str, Any] = {
    "neo_tieu_de": ["Tầng", "Mặt bằng KT", "Tháp A", "Tháp B", "Tổng"],
    "cot": {"ten": "Tầng", "mat_bang": "Mặt bằng KT"},
    "cot_thap": {"A": "Tháp A", "B": "Tháp B"},
    "cot_tong": "Tổng",
    "neo_tong": "TỔNG",
    "neo_tham_chieu": "Bảng tổng",
}
SINGLE_SPEC: dict[str, Any] = {"muc": [{"khoa": "KT", "nhan": "Đơn giá kiến trúc"}, {"khoa": "KC", "nhan": "Đơn giá kết cấu"},
                                       {"khoa": "VAT", "nhan": "Thuế GTGT (%)"}]}
TIER_SPEC: dict[str, Any] = {
    **LINE_TEMPLATE,
    "mau_ten": r"^(?P<nhom>\S+)\s*-\s*(?P<hang_muc>.+)$",
    "truong": [{"khop": "plumping", "truong": "P"}, {"khop": "mvac", "truong": "M"}, {"khop": "firefighting", "truong": "F"},
               {"khop": "electrical", "truong": "E"}, {"khop": "fixed-clash", "truong": "XD"}, {"khop": "mepf combine", "truong": "CB"}],
    "khoa_bac": ["P", "M", "F", "E"],
    "phu": ["XD", "CB"],
}
PACK_SPEC: dict[str, Any] = {
    **LINE_TEMPLATE,
    "don_vi_goi": ["gói"],
    "nhan": [{"ma": "truc_dung", "khop": "trục đứng"}, {"ma": "sao_chep", "khop": "copy typical"},
             {"ma": "phong_ky_thuat", "khop": "PKT"}, {"ma": "phong_dien_hinh", "khop": r"\btype$"}],
}
TOTAL_SPEC: dict[str, Any] = {**LINE_TEMPLATE, "muc": [{"khoa": "chua_vat", "neo": "TỔNG GIÁ TRỊ (Chưa VAT)", "cot": "thanh_tien"}]}


# ---------------------------------------------------------------------------
# Dựng workbook thử
# ---------------------------------------------------------------------------
def _price_lines() -> list[tuple[str, str, int, int | None, int]]:
    """(tên, đvt, số lượng, đơn giá hoặc None, thành tiền)."""
    rows: list[tuple[str, str, int, int | None, int]] = []
    for group, (p, m, f, e, xd, cb) in {"OFF1": (4000, 3000, 4000, 2000, 2500, 2000), "OFF2": (4000, 3000, 4000, 2000, 2500, 2000),
                                        "OFF3": (5000, 5000, 4000, 4000, 3500, 2000), "OFF4": (5000, 5000, 4000, 4000, 3500, 3000)}.items():
        for label, price in [("Layout - Plumping modeling", p), ("Layout - MVAC modeling", m), ("Layout - Firefighting modeling", f),
                             ("Layout - Electrical modeling", e), ("Fixed-Clash", xd), ("MEPF combine drawing submission", cb)]:
            rows.append((f"{group} - {label}", "m2", 100, price, 100 * price))
    rows += [("Combine trục đứng từ tầng 11 đến mái", "gói", 1, 40_000_000, 40_000_000),
             ("Copy typical rooms for all floors", "gói", 1, 18_000_000, 18_000_000),
             ("KING type", "gói", 1, 5_000_000, 5_000_000),
             ("Mô hình PKT điện nước", "Gói", 1, None, 12_000_000),
             ("Mô hình tầng 4 tháp HH2", "Gói", 1404, 13_500, 18_954_000)]
    return rows


def _inject_cached(path: Path, values: dict[int, dict[str, Any]]) -> None:
    """Chèn giá trị đã tính vào ô công thức (số thứ tự sheet -> {ô: giá trị})."""
    with zipfile.ZipFile(path) as z:
        items = [(info, z.read(info.filename)) for info in z.infolist()]
    out: list[tuple[zipfile.ZipInfo, bytes]] = []
    for info, data in items:
        m = re.fullmatch(r"xl/worksheets/sheet(\d+)\.xml", info.filename)
        if m and int(m.group(1)) in values:
            xml = data.decode("utf-8")
            for ref, v in values[int(m.group(1))].items():
                xml, n = re.subn(rf'(<c r="{ref}"[^>]*>\s*<f>[^<]*</f>)\s*(?:<v\s*/>|<v></v>)', rf"\g<1><v>{v}</v>", xml)
                assert n == 1, f"không chèn được giá trị cho {ref}"
            data = xml.encode("utf-8")
        out.append((info, data))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for info, data in out:
            z.writestr(info, data)


def _fill_area_sheet(ws: Any, o: int, drop_mat_bang: bool) -> int:
    ws.cell(1 + o, 1, "Đơn giá kiến trúc (đ/m²)"), ws.cell(1 + o, 3, 2500)
    ws.cell(2 + o, 1, "Đơn giá kết cấu (đ/m²)"), ws.cell(2 + o, 3, 1500)
    ws.cell(3 + o, 1, "Thuế GTGT (%) — nhập theo hợp đồng"), ws.cell(3 + o, 3, 0)
    h = 5 + o
    heads = {1: "STT", 2: "Tầng", 3: "Khối", 5: "Tổng DT sàn xây dựng (m²)", 6: "Số căn"}
    if not drop_mat_bang:
        heads[4] = "Mặt bằng KT (nhóm tầng)"
    for col, text in heads.items():
        ws.cell(h, col, text)
    floors = [("Tầng 1", "Khối đế", "TẦNG 1", 100, None), ("Tầng 2", "Khối tháp", "TẦNG ĐIỂN HÌNH 2, 3", 200, 5),
              ("Tầng 3", "Khối tháp", "TẦNG ĐIỂN HÌNH 2, 3", 200, 5), ("Tầng chuyển (chỉ kết cấu)", "Khối đế", None, None, None)]
    for i, (name, khoi, group, area, units) in enumerate(floors, start=1):
        for col, v in {1: i, 2: name, 3: khoi, 5: area, 6: units}.items():
            ws.cell(h + i, col, v)
        if group is not None and not drop_mat_bang:
            ws.cell(h + i, 4, group)
    ws.cell(h + 5, 2, "TỔNG CỘNG")
    ws.cell(h + 5, 5, f"=SUM(E{h + 1}:E{h + 4})")
    ws.cell(h + 5, 6, f"=SUM(F{h + 1}:F{h + 4})")
    return h


def _fill_mix_sheet(ws: Any, o: int) -> int:
    mh = 2 + o
    for col, text in enumerate(["Tầng", "Mặt bằng KT", "Tháp A", "Tháp B", "Tổng", "DUPLEX\nThông 2 tầng", "A1\n1PN"], start=1):
        ws.cell(mh, col, text)
    for i in (1, 2):
        for col, v in enumerate([f"Tầng {i + 1}", "TẦNG ĐIỂN HÌNH 2, 3", 3, 2, 5, 1, 4], start=1):
            ws.cell(mh + i, col, v)
    ws.cell(mh + 3, 1, "TỔNG")
    for col in "CDEFG":
        ws[f"{col}{mh + 3}"] = f"=SUM({col}{mh + 1}:{col}{mh + 2})"
    ws.cell(mh + 4, 1, "Bảng tổng DD")
    for col, v in zip("CDEFG", [6, 4, 10, 2, 8]):
        ws[f"{col}{mh + 4}"] = v
    return mh


def _fill_line_sheet(ws: Any, o: int) -> tuple[int, int, int]:
    dh = 3 + o
    for col, text in enumerate(["Stt", "Diễn Giải", "Đvt", "KL HĐ", "Đơn Giá", "Thành Tiền"], start=1):
        ws.cell(dh, col, text)
    ws.cell(dh + 1, 1, "A"), ws.cell(dh + 1, 2, "CÔNG TÁC THEO HĐ"), ws.cell(dh + 1, 6, 99)
    r = dh + 2
    lines = _price_lines()
    for i, (name, unit, qty, price, money) in enumerate(lines, start=1):
        for col, v in enumerate([i, name, unit, qty, price, money], start=1):
            if v is not None:
                ws.cell(r, col, v)
        r += 1
    ws.cell(r, 2, "TỔNG GIÁ TRỊ (Chưa VAT)")
    ws.cell(r, 6, f"=SUM(F{dh + 2}:F{r - 1})")
    return dh, r, sum(line[4] for line in lines)


def build_book(path: Path, offset: int = 0, *, area_total: int = 500, drop_mat_bang: bool = False, cache: bool = True) -> dict[str, int]:
    """Workbook thử ba sheet; `offset` dời mọi bảng xuống thêm vài dòng. Trả về vài số dòng để kiểm."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Báo giá"
    h = _fill_area_sheet(ws, offset, drop_mat_bang)
    mh = _fill_mix_sheet(wb.create_sheet("Cơ cấu"), offset)
    dh, total_row, money = _fill_line_sheet(wb.create_sheet("Dot 1"), offset)
    wb.save(path)
    if cache:
        _inject_cached(path, {1: {f"E{h + 5}": area_total, f"F{h + 5}": 10},
                              2: {f"{c}{mh + 3}": v for c, v in zip("CDEFG", [6, 4, 10, 2, 8])},
                              3: {f"F{total_row}": money}})
    return {"h": h, "mh": mh, "dh": dh, "total_row": total_row, "money": money}


def _view(path: Path, sheet: str) -> Any:
    return open_workbook(path).sheet(sheet)


def _spec(path: Path) -> dict[str, Any]:
    return {"ma_du_an": "thu", "nguon": [{"id": "b", "tep": str(path), "mau": {"dong_gia": LINE_TEMPLATE}, "bang": [
        {"id": "dien_tich_tang", "loai": "dien_tich_tang", "sheet": "Báo giá", **AREA_SPEC},
        {"id": "co_cau_can_ho", "loai": "co_cau_can_ho", "sheet": "Cơ cấu", **MIX_SPEC},
        {"id": "don_gia", "loai": "don_gia_don_le", "sheet": "Báo giá", **SINGLE_SPEC},
        {"id": "bac_gia", "loai": "bac_gia", "mau": "dong_gia", **{k: v for k, v in TIER_SPEC.items() if k not in LINE_TEMPLATE}},
        {"id": "goi", "loai": "goi", "mau": "dong_gia", **{k: v for k, v in PACK_SPEC.items() if k not in LINE_TEMPLATE}},
        {"id": "tong", "loai": "tong", "mau": "dong_gia", "muc": TOTAL_SPEC["muc"]}]}]}


# ---------------------------------------------------------------------------
# Chữ và bảng diện tích
# ---------------------------------------------------------------------------
def test_normalize_text_ignores_case_and_extra_spaces() -> None:
    assert normalize_text("  TỔNG ( CHƯA  BAO GỒM VAT) ") == normalize_text("Tổng (chưa bao gồm vat)")
    assert format_number_vn(40000000) == "40.000.000" and format_number_vn(42000000.00000001) == "42.000.000"


@pytest.mark.parametrize("offset", [0, 4, 13])
def test_area_table_found_by_title_even_when_moved_down(tmp_path: Path, offset: int) -> None:
    info = build_book(tmp_path / "thu.xlsx", offset)
    result = extract_floor_area_table(_view(tmp_path / "thu.xlsx", "Báo giá"), AREA_SPEC).du_lieu
    h = info["h"]
    assert result["dong_tieu_de"] == 5 + offset == h and result["dong_tong"] == h + 5
    names = [f["ten"]["gia_tri"] for f in result["tang"]]
    assert names == ["Tầng 1", "Tầng 2", "Tầng 3", "Tầng chuyển (chỉ kết cấu)"]
    first = result["tang"][0]["dt_san"]
    assert first["gia_tri"] == 100 and first["nguon"]["o"] == f"E{h + 1}" and first["nguon"]["sheet"] == "Báo giá"
    assert first["nguon"]["tep"].endswith("thu.xlsx")
    assert result["tang"][3]["dt_san"] is None  # ô trống giữ null, không bịa số
    assert result["tang"][1]["mat_bang_kt"]["gia_tri"] == "TẦNG ĐIỂN HÌNH 2, 3"


def test_formula_cell_returns_calculated_value_and_formula(tmp_path: Path) -> None:
    info = build_book(tmp_path / "thu.xlsx")
    total = extract_floor_area_table(_view(tmp_path / "thu.xlsx", "Báo giá"), AREA_SPEC).du_lieu["tong"]["dt_san"]
    h = info["h"]
    assert total["gia_tri"] == 500
    assert total["nguon"]["o"] == f"E{h + 5}" and total["nguon"]["cong_thuc"] == f"=SUM(E{h + 1}:E{h + 4})"
    plain = extract_floor_area_table(_view(tmp_path / "thu.xlsx", "Báo giá"), AREA_SPEC).du_lieu["tang"][0]["dt_san"]
    assert "cong_thuc" not in plain["nguon"]  # ô thường không có khoá công thức


def test_formula_without_saved_value_gives_none_and_warning(tmp_path: Path) -> None:
    build_book(tmp_path / "thu.xlsx", cache=False)
    result = extract_floor_area_table(_view(tmp_path / "thu.xlsx", "Báo giá"), AREA_SPEC)
    assert result.du_lieu["tong"]["dt_san"]["gia_tri"] is None
    assert any("chưa có giá trị đã tính" in w for w in result.canh_bao)


def test_missing_title_raises_with_file_sheet_and_text(tmp_path: Path) -> None:
    build_book(tmp_path / "thu_nguon.xlsx")
    spec = {**AREA_SPEC, "neo_tieu_de": ["STT", "Tầng", "Diện tích thông thủy"]}
    with pytest.raises(ExtractError) as err:
        extract_floor_area_table(_view(tmp_path / "thu_nguon.xlsx", "Báo giá"), spec)
    msg = str(err.value)
    assert "thu_nguon.xlsx" in msg and "Báo giá" in msg and "Diện tích thông thủy" in msg


def test_missing_stop_anchor_and_column_and_sheet_and_file_raise(tmp_path: Path) -> None:
    build_book(tmp_path / "thu.xlsx")
    view = _view(tmp_path / "thu.xlsx", "Báo giá")
    with pytest.raises(ExtractError, match="TỔNG KẾT"):
        extract_floor_area_table(view, {**AREA_SPEC, "neo_cuoi": "TỔNG KẾT"})
    with pytest.raises(ExtractError, match="Cột không tồn tại"):
        extract_floor_area_table(view, {**AREA_SPEC, "cot": {**AREA_SPEC["cot"], "dt_x": "Cột không tồn tại"}})
    with pytest.raises(ExtractError, match="Sheet lạ"):
        open_workbook(tmp_path / "thu.xlsx").sheet("Sheet lạ")
    with pytest.raises(ExtractError, match="khong_co.xlsx"):
        open_workbook(tmp_path / "khong_co.xlsx")


def test_optional_group_column_missing_gives_null_and_note(tmp_path: Path) -> None:
    build_book(tmp_path / "thu.xlsx", drop_mat_bang=True)
    result = extract_floor_area_table(_view(tmp_path / "thu.xlsx", "Báo giá"), AREA_SPEC)
    assert all(f["mat_bang_kt"] is None for f in result.du_lieu["tang"])
    assert result.du_lieu["nhom_mat_bang"] == {"truong": ["mat_bang_kt"], "co_trong_excel": False}
    assert any("Mặt bằng KT" in w for w in result.canh_bao)
    trich = extract_project(_spec(tmp_path / "thu.xlsx"))
    assert "không từ Excel" in render_markdown(trich) and "bản vẽ" in render_markdown(trich)


def test_text_in_numeric_area_cell_raises(tmp_path: Path) -> None:
    info = build_book(tmp_path / "thu.xlsx")
    wb = openpyxl.load_workbook(tmp_path / "thu.xlsx")
    wb["Báo giá"].cell(info["h"] + 2, 5, "hai trăm")
    wb.save(tmp_path / "hu.xlsx")
    with pytest.raises(ExtractError, match="phải là số"):
        extract_floor_area_table(_view(tmp_path / "hu.xlsx", "Báo giá"), AREA_SPEC)


# ---------------------------------------------------------------------------
# Cơ cấu căn hộ, đơn giá lẻ, bậc giá, gói, tổng
# ---------------------------------------------------------------------------
def test_unit_mix_by_tower_and_type_with_total_and_reference(tmp_path: Path) -> None:
    info = build_book(tmp_path / "thu.xlsx", 3)
    d = extract_unit_mix(_view(tmp_path / "thu.xlsx", "Cơ cấu"), MIX_SPEC).du_lieu
    assert [t["ma"] for t in d["loai_can"]] == ["DUPLEX", "A1"] and d["loai_can"][1]["mo_ta"] == "1PN"
    assert [r["ten"]["gia_tri"] for r in d["tang"]] == ["Tầng 2", "Tầng 3"]
    row = d["tang"][0]
    assert row["thap"]["A"]["gia_tri"] == 3 and row["thap"]["B"]["gia_tri"] == 2 and row["theo_loai"]["A1"]["gia_tri"] == 4
    assert row["thap"]["A"]["nguon"]["o"] == f"C{info['mh'] + 1}"
    assert d["tong"]["thap"]["A"]["gia_tri"] == 6 and d["tong"]["thap"]["A"]["nguon"]["cong_thuc"].startswith("=SUM(C")
    assert d["tham_chieu"]["tong"]["gia_tri"] == 10


def test_single_values_by_label_and_ambiguity_is_error(tmp_path: Path) -> None:
    build_book(tmp_path / "thu.xlsx", 2)
    got = extract_single_values(_view(tmp_path / "thu.xlsx", "Báo giá"), SINGLE_SPEC).du_lieu
    assert got["KT"]["gia_tri"] == 2500 and got["KT"]["nguon"]["o"] == "C3" and got["KC"]["gia_tri"] == 1500 and got["VAT"]["gia_tri"] == 0
    wb = openpyxl.load_workbook(tmp_path / "thu.xlsx")
    wb["Báo giá"]["A30"], wb["Báo giá"]["C30"] = "Đơn giá kiến trúc (khác)", 9
    wb.save(tmp_path / "mo_ho.xlsx")
    with pytest.raises(ExtractError, match="khớp nhiều ô"):
        extract_single_values(_view(tmp_path / "mo_ho.xlsx", "Báo giá"), SINGLE_SPEC)
    with pytest.raises(ExtractError, match="Không có nhãn này"):
        extract_single_values(_view(tmp_path / "thu.xlsx", "Báo giá"), {"muc": [{"khoa": "X", "nhan": "Không có nhãn này"}]})


def test_equal_price_combinations_form_one_tier(tmp_path: Path) -> None:
    build_book(tmp_path / "thu.xlsx", 5)
    result = extract_tier_prices(_view(tmp_path / "thu.xlsx", "Dot 1"), TIER_SPEC)
    tiers = result.du_lieu["bac"]
    assert result.du_lieu["so_nhom"] == 4 and [t["bac"] for t in tiers] == [1, 2]
    assert tiers[0]["gia"] == {"P": 4000, "M": 3000, "F": 4000, "E": 2000} and tiers[0]["nhom"] == ["OFF1", "OFF2"]
    assert tiers[1]["nhom"] == ["OFF3", "OFF4"] and tiers[1]["tong"] == 18000
    assert [x["gia_tri"] for x in tiers[1]["gia_phu"]["CB"]] == [2000, 3000]  # giá phụ không đồng nhất vẫn liệt kê
    assert any("giá phụ 'CB' không đồng nhất" in w for w in result.canh_bao)
    cell = tiers[0]["nhom_chi_tiet"][0]["gia"]["P"]
    assert cell["nguon"]["sheet"] == "Dot 1" and re.fullmatch(r"E\d+", cell["nguon"]["o"])


def test_package_lines_labels_effective_price_and_mislabelled_unit(tmp_path: Path) -> None:
    build_book(tmp_path / "thu.xlsx")
    result = extract_package_lines(_view(tmp_path / "thu.xlsx", "Dot 1"), PACK_SPEC)
    by_label = {g["nhan"]: g for g in result.du_lieu["dong"] if g["nhan"]}
    assert by_label["truc_dung"]["don_gia_hieu_luc"]["gia_tri"] == 40_000_000 and by_label["sao_chep"]["thanh_tien"]["gia_tri"] == 18_000_000
    assert by_label["phong_dien_hinh"]["don_gia_hieu_luc"]["gia_tri"] == 5_000_000
    pkt = by_label["phong_ky_thuat"]
    assert pkt["don_gia"] is None and pkt["don_gia_hieu_luc"] == {"gia_tri": 12_000_000, "cach": "thanh_tien/so_luong",
                                                                  "nguon": pkt["thanh_tien"]["nguon"]}
    assert result.du_lieu["so_dong"] == 5 and all(g["don_vi"]["gia_tri"].lower() == "gói" for g in result.du_lieu["dong"])
    assert any("1.404" in w and "đơn vị ghi 'Gói'" in w for w in result.canh_bao)


def test_total_cell_read_under_named_column(tmp_path: Path) -> None:
    info = build_book(tmp_path / "thu.xlsx", 2)
    got = extract_totals(_view(tmp_path / "thu.xlsx", "Dot 1"), TOTAL_SPEC).du_lieu["chua_vat"]
    assert got["gia_tri"] == info["money"] and got["nguon"]["o"] == f"F{info['total_row']}" and got["nhan"] == "TỔNG GIÁ TRỊ (Chưa VAT)"
    assert got["nguon"]["cong_thuc"].startswith("=SUM(F")


# ---------------------------------------------------------------------------
# Điều phối cả dự án, markdown, an toàn tệp nguồn
# ---------------------------------------------------------------------------
def test_extract_project_is_deterministic_hashes_sources_and_never_writes_them(tmp_path: Path) -> None:
    src = tmp_path / "thu.xlsx"
    build_book(src)
    before = hashlib.sha256(src.read_bytes()).hexdigest()
    first, second = extract_project(_spec(src)), extract_project(_spec(src))
    assert first == second
    assert first["tep_nguon"][0]["sha256"] == before == hashlib.sha256(src.read_bytes()).hexdigest()
    assert set(first["bang"]) == {f"b.{k}" for k in ("dien_tich_tang", "co_cau_can_ho", "don_gia", "bac_gia", "goi", "tong")}
    md = render_markdown(first)
    assert "## 2. Tóm tắt từng bảng" in md and "Chỗ trích không chắc" in md and "b.bac_gia" in md and "75.138" not in md


def test_thay_tep_extracts_from_copy_and_reports_new_fingerprint(tmp_path: Path) -> None:
    src, copy = tmp_path / "thu.xlsx", tmp_path / "ban_sao.xlsx"
    build_book(src)
    build_book(copy, area_total=501)  # bản sao có ô tổng khác
    base, other = extract_project(_spec(src)), extract_project(_spec(src), thay_tep={"b": str(copy)})
    assert base["tep_nguon"][0]["sha256"] != other["tep_nguon"][0]["sha256"] and other["tep_nguon"][0]["tep"] == str(copy)
    assert other["bang"]["b.dien_tich_tang"]["du_lieu"]["tong"]["dt_san"]["gia_tri"] == 501
    with pytest.raises(ExtractError, match="id lạ"):
        extract_project(_spec(src), thay_tep={"khong_co": str(copy)})


def test_error_in_one_table_names_the_table(tmp_path: Path) -> None:
    src = tmp_path / "thu.xlsx"
    build_book(src)
    spec = _spec(src)
    spec["nguon"][0]["bang"][0] = {**spec["nguon"][0]["bang"][0], "neo_cuoi": "KHÔNG CÓ DÒNG NÀY"}
    with pytest.raises(ExtractError) as err:
        extract_project(spec)
    assert "[b.dien_tich_tang]" in str(err.value) and "KHÔNG CÓ DÒNG NÀY" in str(err.value)


# ---------------------------------------------------------------------------
# Cổng scripts/kiem_trich.py
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def gate(skill_root: Path) -> Any:
    spec = importlib.util.spec_from_file_location("kiem_trich_under_test", skill_root / "scripts" / "kiem_trich.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["kiem_trich_under_test"] = module
    spec.loader.exec_module(module)
    return module


CFG: dict[str, Any] = {
    "bang_chinh": {"dien_tich": "b.dien_tich_tang", "can_ho": "b.co_cau_can_ho", "don_gia": "b.don_gia"},
    "doi_chieu_go_tay": {"truong_so": ["dt_san"], "truong_can": {"can_a": "A"}, "don_gia": []},
    "doi_chieu_tai_lieu": {"gia_le": [{"ten": "trục đứng", "dong_chua": ["Combine trục đứng"],
                                       "lay": {"kieu": "gia_nhan", "bang": "b.goi", "nhan": "truc_dung"}}]},
}


def _hand(t2_area: int = 200) -> dict[str, Any]:
    return {"tang": [{"ten": "Tầng 1", "khoi": "Khối đế", "dt_san": 100, "can_a": 0, "nhom": "TẦNG 1"},
                     {"ten": "Tầng 2", "khoi": "Khối tháp", "dt_san": t2_area, "can_a": 3, "nhom": "Tầng 2, 3"},
                     {"ten": "Tầng 3", "khoi": "Khối tháp", "dt_san": 200, "can_a": 3, "nhom": "Tầng 2, 3"}]}


def test_gate_green_when_hand_data_equals_source(tmp_path: Path, gate: Any) -> None:
    build_book(tmp_path / "thu.xlsx")
    trich = extract_project(_spec(tmp_path / "thu.xlsx"))
    checks = gate.check_area_totals(trich, CFG) + gate.check_floors_vs_hand(trich, CFG, _hand())
    assert [c for c in checks if c.ket_qua == gate.DO] == []
    assert any("Tầng chuyển" in c.noi_dung and c.ket_qua == gate.CHU_Y for c in checks)  # hàng không có số chỉ báo, không đỏ


def test_gate_red_names_the_floor_and_source_cell(tmp_path: Path, gate: Any) -> None:
    info = build_book(tmp_path / "thu.xlsx")
    trich = extract_project(_spec(tmp_path / "thu.xlsx"))
    red = [c for c in gate.check_floors_vs_hand(trich, CFG, _hand(t2_area=201)) if c.ket_qua == gate.DO]
    assert len(red) == 1
    assert "Tầng 2" in red[0].noi_dung and "dt_san" in red[0].noi_dung and f"E{info['h'] + 2}" in red[0].noi_dung and "thu.xlsx" in red[0].noi_dung


def test_gate_red_when_saved_total_differs_from_sum_of_floors(tmp_path: Path, gate: Any) -> None:
    build_book(tmp_path / "thu.xlsx", area_total=501)
    trich = extract_project(_spec(tmp_path / "thu.xlsx"))
    red = [c for c in gate.check_area_totals(trich, CFG) if c.ket_qua == gate.DO]
    assert len(red) == 1 and "dt_san" in red[0].noi_dung and "500" in red[0].noi_dung and "501" in red[0].noi_dung


def test_gate_unit_mix_cross_checks_green_then_red(tmp_path: Path, gate: Any) -> None:
    build_book(tmp_path / "thu.xlsx")
    trich = extract_project(_spec(tmp_path / "thu.xlsx"))
    assert [c for c in gate.check_counts(trich, CFG) if c.ket_qua == gate.DO] == []
    trich["bang"]["b.co_cau_can_ho"]["du_lieu"]["tong"]["thap"]["A"]["gia_tri"] = 7  # giả lập ô tổng sai
    assert any(c.ket_qua == gate.DO and "tháp A" in c.noi_dung for c in gate.check_counts(trich, CFG))


def test_gate_doc_tier_parsing_and_claims(tmp_path: Path, gate: Any) -> None:
    lines = ["| TB Home | Dựng 4 hệ cơ điện, bậc 1 (OFF11, 14, 15, 18) | P 4.000 + M 3.000 + F 4.000 + E 2.000 = 13.000 đ/m² |",
             "| như trên | Bậc 3 (OFF22, OFF22M, RTEC, RF) | 6.000 + 6.000 + 4.000 + 4.000 = 20.000 đ/m² |"]
    tiers = gate.parse_doc_tiers(lines)
    assert tiers[0] == {"bac": 1, "nhom": frozenset({"OFF11", "OFF14", "OFF15", "OFF18"}), "gia": [4000, 3000, 4000, 2000], "tong": 13000}
    assert tiers[1]["nhom"] == frozenset({"OFF22", "OFF22M", "RTEC", "RF"}) and tiers[1]["tong"] == 20000
    build_book(tmp_path / "thu.xlsx")
    trich = extract_project(_spec(tmp_path / "thu.xlsx"))
    good = gate.check_doc_claims(trich, CFG, ["| như trên | Combine trục đứng tầng 11 đến mái | 40.000.000 đ/gói |"])
    bad = gate.check_doc_claims(trich, CFG, ["| như trên | Combine trục đứng tầng 11 đến mái | 41.000.000 đ/gói |"])
    none = gate.check_doc_claims(trich, CFG, ["| không liên quan |"])
    assert [c.ket_qua for c in good] == [gate.DAT] and [c.ket_qua for c in bad] == [gate.DO] and [c.ket_qua for c in none] == [gate.DO]
