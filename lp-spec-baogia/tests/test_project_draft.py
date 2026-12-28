# -*- coding: utf-8 -*-
"""Sinh nháp số liệu dự án từ bản trích Excel (core/lp_baogia/project_draft.py, scripts/sinh_du_an.py).

Mọi workbook tự dựng bằng openpyxl trong tmp_path (không công thức, không dùng tệp Excel thật của dự án).
Số liệu "gõ tay" để đối chiếu cũng tự gõ trong tệp này, độc lập với bản sinh."""
from __future__ import annotations

import importlib.util
import json
import py_compile
from pathlib import Path
from typing import Any

import openpyxl
import pytest

from lp_baogia.extract_excel import extract_project
from lp_baogia.project import BlockRow, FloorRow
from lp_baogia.project_draft import (
    NO_SOURCE_MARK,
    DraftError,
    HandCoded,
    build_draft,
    compare_with_hand,
    format_compare_report,
    plan_key,
    render_module,
)

SKILL_ROOT = Path(__file__).resolve().parents[1]

# (tên tầng, khối, nhóm KT, nhóm KC, TMDV, căn hộ, PCCC, m² sàn, cột Số căn)
FLOOR_DATA: list[tuple[Any, ...]] = [
    ("Tầng hầm 1", "Tầng hầm", "MẶT BẰNG TẦNG HẦM 1", "Hầm 1 (DD-20)", 0, 0, 0, 100, None),
    ("Tầng 1", "Khối đế", "TẦNG 1", "T1", 30, 20, 10, 60, None),
    ("Tầng 2", "Khối tháp", "TẦNG ĐIỂN HÌNH 2, 3", "T2", 5, 40, 5, 50, 5),
    ("Tầng 3", "Khối tháp", "TẦNG ĐIỂN HÌNH 2, 3", "T3", 5, 40, 5, 50, 5),
    ("Tầng 4", "Khối tháp", "TẦNG 4", "T4", 5, 35, 5, 45, 4),
    ("Tầng 5", "Khối tháp", "TẦNG 5", "T5", 0, 40, 5, 45, None),
    ("Tầng chuyển (chỉ kết cấu)", "Khối đế", "— (không có mặt bằng KT)", "DD-21-06", None, None, None, None, None),
]
FIELD_COLUMN = {"khoi": 3, "kt": 4, "kc": 5, "tmdv": 6, "can_ho": 7, "pccc": 8, "san": 9, "so_can": 10}
FIELD_INDEX = {"khoi": 1, "kt": 2, "kc": 3, "tmdv": 4, "can_ho": 5, "pccc": 6, "san": 7, "so_can": 8}
# (tầng, Tháp A, Tháp B, Tổng, DUPLEX, A1)
MIX_DATA: list[tuple[Any, ...]] = [
    ("Tầng 2", 3, 2, 5, 2, 3),
    ("Tầng 3", 3, 2, 5, 2, 3),
    ("Tầng 4", 2, 2, 4, 1, 3),
    ("Tầng 5", 0, 0, 0, 0, 0),
]
# (nhóm tầng, P, M, F, E, XD, CB)
TIER_DATA = [("OFF1", 4000, 3000, 4000, 2000, 2500, 2000), ("OFF2", 4000, 3000, 4000, 2000, 2500, 2000),
             ("OFF3", 5000, 5000, 4000, 4000, 3500, 2000), ("OFF4", 5000, 5000, 4000, 4000, 3500, 3000)]
TIER_LABELS = ["Layout - Plumping modeling", "Layout - MVAC modeling", "Layout - Firefighting modeling", "Layout - Electrical modeling",
               "Fixed-Clash", "MEPF combine drawing submission"]
LINE_TEMPLATE: dict[str, Any] = {
    "sheet": "Dot 1",
    "neo_tieu_de": ["Stt", "Diễn Giải", "Đvt", "Đơn Giá", "Thành Tiền"],
    "cot": {"ten": "Diễn Giải", "don_vi": "Đvt", "so_luong": "KL HĐ", "don_gia": "Đơn Giá", "thanh_tien": "Thành Tiền"},
    "cot_tuy_chon": {"stt": "Stt"},
    "neo_cuoi": "TỔNG GIÁ TRỊ (Chưa VAT)",
}


def build_book(path: Path, *, floor_edits: dict[tuple[str, str], Any] | None = None,
               mix_edits: dict[tuple[str, int], Any] | None = None) -> None:
    """Workbook thử ba sheet. `floor_edits[(tầng, trường)]` đổi một ô bảng tầng; `mix_edits[(tầng, cột 1-based)]` đổi ô cơ cấu căn hộ."""
    edits, mix_edit = floor_edits or {}, mix_edits or {}
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Báo giá"
    ws["A1"], ws["C1"] = "Đơn giá kiến trúc (đ/m²)", 2500
    ws["A2"], ws["C2"] = "Đơn giá kết cấu (đ/m²)", 1500
    ws["A3"], ws["C3"] = "Thuế GTGT (%)", 8
    heads = ["STT", "Tầng", "Khối", "Mặt bằng KT (nhóm tầng)", "Mặt bằng KC (nhóm tầng)", "DT TMDV (m²)", "DT căn hộ (m²)", "DT PCCC (m²)",
             "Tổng DT sàn xây dựng (m²)", "Số căn"]
    for col, text in enumerate(heads, start=1):
        ws.cell(5, col, text)
    for i, row in enumerate(FLOOR_DATA, start=1):
        values = list(row)
        for (name, field), v in edits.items():
            if name == row[0]:
                values[FIELD_INDEX[field]] = v
        ws.cell(5 + i, 1, i)
        ws.cell(5 + i, 2, values[0])
        for field, col in FIELD_COLUMN.items():
            if values[FIELD_INDEX[field]] is not None:
                ws.cell(5 + i, col, values[FIELD_INDEX[field]])
    ws.cell(5 + len(FLOOR_DATA) + 1, 2, "TỔNG CỘNG")
    mix = wb.create_sheet("Cơ cấu")
    for col, text in enumerate(["Tầng", "Mặt bằng KT", "Tháp A", "Tháp B", "Tổng", "DUPLEX\nThông tầng", "A1\n1PN"], start=1):
        mix.cell(2, col, text)
    for i, row in enumerate(MIX_DATA, start=1):
        for col, v in enumerate([row[0], "TẦNG", *row[1:]], start=1):
            v = mix_edit.get((row[0], col), v)
            if v is not None:
                mix.cell(2 + i, col, v)
    mix.cell(2 + len(MIX_DATA) + 1, 1, "TỔNG")
    lines = wb.create_sheet("Dot 1")
    for col, text in enumerate(["Stt", "Diễn Giải", "Đvt", "KL HĐ", "Đơn Giá", "Thành Tiền"], start=1):
        lines.cell(3, col, text)
    r = 4
    for group, *prices in TIER_DATA:
        for label, price in zip(TIER_LABELS, prices):
            for col, v in enumerate([r - 3, f"{group} - {label}", "m2", 100, price, 100 * price], start=1):
                lines.cell(r, col, v)
            r += 1
    for name, money in [("Combine trục đứng từ tầng 11 đến mái", 40_000_000), ("Copy typical rooms for all floors", 18_000_000)]:
        for col, v in enumerate([r - 3, name, "gói", 1, money, money], start=1):
            lines.cell(r, col, v)
        r += 1
    lines.cell(r, 2, "TỔNG GIÁ TRỊ (Chưa VAT)")
    wb.save(path)


def make_spec(path: Path) -> dict[str, Any]:
    prices = [
        {"khoa": "KT", "lay": {"kieu": "don_le", "bang": "b.don_gia", "khoa": "KT"}, "bat_buoc": True},
        {"khoa": "KC", "lay": {"kieu": "don_le", "bang": "b.don_gia", "khoa": "KC"}, "bat_buoc": True},
        {"khoa": "VAT", "lay": {"kieu": "don_le", "bang": "b.don_gia", "khoa": "VAT"}, "he_so": 0.01, "bat_buoc": False},
        {"khoa": "LOAI_CAN", "lay": {"kieu": "so_loai_can"}, "bat_buoc": True},
        {"khoa": "P", "lay": {"kieu": "bac", "bang": "b.bac_gia", "bac": 1, "truong": "P"}},
        {"khoa": "CB", "lay": {"kieu": "bac", "bang": "b.bac_gia", "bac": 1, "truong": "CB"}},
        {"khoa": "CB_BAC2", "lay": {"kieu": "bac", "bang": "b.bac_gia", "bac": 2, "truong": "CB"}},
        {"khoa": "TD", "lay": {"kieu": "gia_nhan", "bang": "b.goi", "nhan": "truc_dung"}},
        {"khoa": "COPY_CAN", "lay": {"kieu": "gia_nhan", "bang": "b.goi", "nhan": "sao_chep_phong"}},
    ]
    tables = [
        {"id": "dien_tich_tang", "loai": "dien_tich_tang", "sheet": "Báo giá",
         "neo_tieu_de": ["STT", "Tầng", "Khối", "Tổng DT sàn xây dựng"],
         "cot": {"ten": "Tầng", "khoi": "Khối", "dt_tmdv": "DT TMDV (m²)", "dt_can_ho": "DT căn hộ (m²)", "dt_pccc": "DT PCCC (m²)",
                 "dt_san": "Tổng DT sàn xây dựng (m²)"},
         "cot_tuy_chon": {"stt": "STT", "mat_bang_kt": "Mặt bằng KT (nhóm tầng)", "mat_bang_kc": "Mặt bằng KC (nhóm tầng)", "so_can": "Số căn"},
         "truong_so": ["dt_tmdv", "dt_can_ho", "dt_pccc", "dt_san", "so_can"],
         "nhom_mat_bang": ["mat_bang_kt", "mat_bang_kc"], "neo_cuoi": "TỔNG CỘNG"},
        {"id": "co_cau_can_ho", "loai": "co_cau_can_ho", "sheet": "Cơ cấu", "neo_tieu_de": ["Tầng", "Mặt bằng KT", "Tháp A", "Tháp B", "Tổng"],
         "cot": {"ten": "Tầng", "mat_bang": "Mặt bằng KT"}, "cot_thap": {"A": "Tháp A", "B": "Tháp B"}, "cot_tong": "Tổng", "neo_tong": "TỔNG"},
        {"id": "don_gia", "loai": "don_gia_don_le", "sheet": "Báo giá",
         "muc": [{"khoa": "KT", "nhan": "Đơn giá kiến trúc"}, {"khoa": "KC", "nhan": "Đơn giá kết cấu"}, {"khoa": "VAT", "nhan": "Thuế GTGT (%)"}]},
        {"id": "bac_gia", "loai": "bac_gia", "mau": "dong_gia", "mau_ten": r"^(?P<nhom>\S+)\s*-\s*(?P<hang_muc>.+)$",
         "truong": [{"khop": "plumping", "truong": "P"}, {"khop": "mvac", "truong": "M"}, {"khop": "firefighting", "truong": "F"},
                    {"khop": "electrical", "truong": "E"}, {"khop": "fixed-clash", "truong": "XD"}, {"khop": "mepf combine", "truong": "CB"}],
         "khoa_bac": ["P", "M", "F", "E"], "phu": ["XD", "CB"]},
        {"id": "goi", "loai": "goi", "mau": "dong_gia", "don_vi_goi": ["gói"],
         "nhan": [{"ma": "truc_dung", "khop": "trục đứng"}, {"ma": "sao_chep_phong", "khop": "copy typical"}]},
    ]
    return {"ma_du_an": "thu", "nguon": [{"id": "b", "tep": str(path), "mau": {"dong_gia": LINE_TEMPLATE}, "bang": tables}],
            "bang_chinh": {"dien_tich": "b.dien_tich_tang", "can_ho": "b.co_cau_can_ho", "don_gia": "b.don_gia"},
            "doi_chieu_go_tay": {"don_gia": prices}}


def make_trich(tmp_path: Path, name: str = "thu.xlsx", **edits: Any) -> tuple[dict[str, Any], dict[str, Any], Path]:
    path = tmp_path / name
    build_book(path, **edits)
    spec = make_spec(path)
    return extract_project(spec), spec, path


def hand_coded() -> HandCoded:
    """Số liệu "gõ tay" của dự án thử: khớp nguồn về số, khác nguồn ở nhóm mặt bằng (4 & 5 gom chung) và VAT."""
    floors = (
        FloorRow("Tầng hầm 1", "Tầng hầm", "Hầm 1", (0, 0, 0), 100, None),
        FloorRow("Tầng 1", "Khối đế", "Tầng 1", (30, 20, 10), 60, None),
        FloorRow("Tầng 2", "Khối tháp", "Tầng 2, 3", (5, 40, 5), 50, 5),
        FloorRow("Tầng 3", "Khối tháp", "Tầng 2, 3", (5, 40, 5), 50, 5),
        FloorRow("Tầng 4", "Khối tháp", "Tầng 4, 5", (5, 35, 5), 45, 4),
        FloorRow("Tầng 5", "Khối tháp", "Tầng 4, 5", (0, 40, 5), 45, None),
    )
    return HandCoded(floors, {"Tầng 2": (3, 2), "Tầng 3": (3, 2), "Tầng 4": (2, 2), "Tầng 5": (0, 0)}, ("A", "B"), "Khối tháp",
                     (BlockRow("Tầng hầm", 1), BlockRow("Khối đế", 1), BlockRow("Khối tháp", 2)),
                     {"KT": 2500, "KC": 1500, "VAT": 0.08, "LOAI_CAN": 2, "P": 4000, "CB": 2000, "TD": 40_000_000, "COPY_CAN": 18_000_000,
                      "MEP": "=SUM(C7:C10)"})


def load_script() -> Any:
    spec = importlib.util.spec_from_file_location("sinh_du_an_script", SKILL_ROOT / "scripts" / "sinh_du_an.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------------------
# Sinh nháp
# ---------------------------------------------------------------------------
def test_floors_come_from_trich_with_source_cells(tmp_path: Path) -> None:
    trich, spec, _ = make_trich(tmp_path)
    draft = build_draft(trich, spec)
    assert [f.name for f in draft.floors] == ["Tầng hầm 1", "Tầng 1", "Tầng 2", "Tầng 3", "Tầng 4", "Tầng 5"]
    f2 = draft.floors[2]
    assert (f2.block, f2.sub_areas, f2.total, f2.units) == ("Khối tháp", (5, 40, 5), 50, 5)
    assert f2.plan_kt == "TẦNG ĐIỂN HÌNH 2, 3" and f2.plan_kc == "T2"  # nhóm theo cột KT, đúng chữ nguồn, không chuẩn hoá
    assert f2.ref("dt_san").label() == "thu.xlsx · Báo giá!I8" and f2.ref("mat_bang_kt").o == "D8" and f2.ref("dt_tmdv").o == "F8"
    assert sum(f.total for f in draft.floors) == 350


def test_row_without_area_is_not_a_floor_and_is_listed(tmp_path: Path) -> None:
    trich, spec, _ = make_trich(tmp_path)
    draft = build_draft(trich, spec)
    assert all("chuyển" not in f.name for f in draft.floors)
    assert any(g.where == "FLOORS" and "Tầng chuyển" in g.what for g in draft.gaps)


def test_units_prefer_floor_table_then_mix_sheet_else_none(tmp_path: Path) -> None:
    trich, spec, _ = make_trich(tmp_path)
    by = {f.name: f for f in build_draft(trich, spec).floors}
    assert by["Tầng 2"].units == 5 and by["Tầng 2"].ref("so_can").sheet == "Báo giá"
    assert by["Tầng 5"].units == 0 and by["Tầng 5"].ref("so_can").sheet == "Cơ cấu"  # cột Số căn trống, sheet cơ cấu ghi 0
    assert by["Tầng hầm 1"].units is None and by["Tầng hầm 1"].ref("so_can") is None  # không có ở đâu: để None, không đoán 0


def test_towers_blocks_and_tower_block(tmp_path: Path) -> None:
    trich, spec, _ = make_trich(tmp_path)
    draft = build_draft(trich, spec)
    assert draft.tower_names == ("A", "B") and draft.tower_block == "Khối tháp"
    assert [(tu.floor, tu.counts) for tu in draft.tower_units] == [("Tầng 2", (3, 2)), ("Tầng 3", (3, 2)), ("Tầng 4", (2, 2)), ("Tầng 5", (0, 0))]
    assert draft.tower_units[0].refs[1].label() == "thu.xlsx · Cơ cấu!D3"
    assert [(b.name, b.plan_count) for b in draft.blocks] == [("Tầng hầm", 1), ("Khối đế", 1), ("Khối tháp", 3)]


def test_unit_price_rows_from_mapping(tmp_path: Path) -> None:
    trich, spec, _ = make_trich(tmp_path)
    by = {p.code: p for p in build_draft(trich, spec).prices}
    assert (by["KT"].value, by["KC"].value, by["LOAI_CAN"].value) == (2500, 1500, 2)
    assert by["KT"].source.label() == "thu.xlsx · Báo giá!C1" and by["KT"].label == "Đơn giá kiến trúc (đ/m²)"
    assert by["VAT"].value == pytest.approx(0.08) and "x 0.01" in by["VAT"].how  # Excel ghi 8 (%), mã dùng tỷ lệ
    assert (by["P"].value, by["CB"].value, by["TD"].value, by["COPY_CAN"].value) == (4000, 2000, 40_000_000, 18_000_000)
    assert by["TD"].source.sheet == "Dot 1"


def test_own_price_mapping_overrides_gate_mapping(tmp_path: Path) -> None:
    trich, spec, _ = make_trich(tmp_path)
    own = {**spec, "sinh_du_an": {"don_gia": [{"khoa": "KC", "lay": {"kieu": "don_le", "bang": "b.don_gia", "khoa": "KC"}}]}}
    assert [p.code for p in build_draft(trich, own).prices] == ["KC"]  # có khai báo riêng thì không dùng mục của cổng
    bare = {k: v for k, v in spec.items() if k != "doi_chieu_go_tay"}
    draft = build_draft(trich, bare)
    assert draft.prices == () and any(g.where == "UNIT_PRICE_ROWS" and "ánh xạ" in g.why for g in draft.gaps)


def test_conflicting_unit_counts_are_reported_and_floor_table_wins(tmp_path: Path) -> None:
    trich, spec, _ = make_trich(tmp_path, floor_edits={("Tầng 2", "so_can"): 6})  # sheet cơ cấu căn hộ ghi tổng 5
    draft = build_draft(trich, spec)
    assert next(f for f in draft.floors if f.name == "Tầng 2").units == 6
    conflict = [g for g in draft.gaps if g.where == "FLOORS.units" and "Tầng 2" in g.what and "≠" in g.what]
    assert len(conflict) == 1 and "Báo giá!J8" in conflict[0].what and "Cơ cấu!E3" in conflict[0].what


def test_ambiguous_tier_price_is_none_not_a_guess(tmp_path: Path) -> None:
    trich, spec, _ = make_trich(tmp_path)
    draft = build_draft(trich, spec)
    price = next(p for p in draft.prices if p.code == "CB_BAC2")
    assert price.value is None and "2.000" in price.how and "3.000" in price.how
    assert any(g.where == "UNIT_PRICE_ROWS · CB_BAC2" for g in draft.gaps)


def test_blank_cell_stays_none_and_is_marked_not_invented(tmp_path: Path) -> None:
    trich, spec, _ = make_trich(tmp_path, floor_edits={("Tầng 4", "pccc"): None}, mix_edits={("Tầng 4", 4): None})
    draft = build_draft(trich, spec)
    f4 = next(f for f in draft.floors if f.name == "Tầng 4")
    assert f4.sub_areas == (5, 35, None)
    assert next(tu for tu in draft.tower_units if tu.floor == "Tầng 4").counts == (2, None)
    text = render_module(draft)
    sub_line = next(ln for ln in text.splitlines() if ln.strip().startswith("(5, 35, None)"))
    assert NO_SOURCE_MARK in sub_line and "PCCC" in sub_line
    tower_line = next(ln for ln in text.splitlines() if ln.strip().startswith('"Tầng 4": (2, None)'))
    assert NO_SOURCE_MARK in tower_line
    assert any("Tầng 4" in g.what and g.where == "FLOORS.sub_areas" for g in draft.gaps)


def test_plan_group_is_ka_column_and_flagged_for_mep_drawing_review(tmp_path: Path) -> None:
    trich, spec, _ = make_trich(tmp_path)
    draft = build_draft(trich, spec)
    assert any(g.where == "FLOORS.mep_plan" and "bản vẽ cơ điện" in g.why and "không đoán" in g.why for g in draft.gaps)
    text = render_module(draft)
    assert text.count("cần soát theo bản vẽ cơ điện") == len(draft.floors)  # mỗi dòng nhóm đều mang dấu
    assert '"TẦNG ĐIỂN HÌNH 2, 3",' in text and "Tầng 2, 3" not in text


def test_uncovered_project_blocks_are_listed(tmp_path: Path) -> None:
    trich, spec, _ = make_trich(tmp_path)
    gaps = {g.where: g for g in build_draft(trich, spec).gaps}
    project_rest = gaps["Project"].what.split(", ")
    assert {"questions", "payment", "quote_form"} <= set(project_rest) and not {"area", "unit_price"} & set(project_rest)
    area_rest = gaps["AreaSpec"].what.split(", ")
    assert {"notes", "headers"} <= set(area_rest) and not {"floors", "units_by_tower"} & set(area_rest)


def test_missing_main_table_raises_with_key(tmp_path: Path) -> None:
    trich, spec, _ = make_trich(tmp_path)
    with pytest.raises(DraftError, match="bang_chinh.dien_tich"):
        build_draft(trich, {k: v for k, v in spec.items() if k != "bang_chinh"})
    with pytest.raises(DraftError, match="b.khong_co"):
        build_draft(trich, {**spec, "bang_chinh": {"dien_tich": "b.khong_co"}})


# ---------------------------------------------------------------------------
# Tệp Python nháp
# ---------------------------------------------------------------------------
def test_rendered_module_compiles_imports_and_matches_draft(tmp_path: Path) -> None:
    trich, spec, _ = make_trich(tmp_path)
    draft = build_draft(trich, spec)
    out = tmp_path / "thu_nhap.py"
    out.write_text(render_module(draft), encoding="utf-8", newline="\n")
    py_compile.compile(str(out), cfile=str(tmp_path / "thu_nhap.pyc"), doraise=True)
    module_spec = importlib.util.spec_from_file_location("thu_nhap", out)
    mod = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(mod)
    assert len(mod.FLOORS) == 6 and sum(f.total for f in mod.FLOORS) == 350
    assert mod.FLOORS[2] == FloorRow("Tầng 2", "Khối tháp", "TẦNG ĐIỂN HÌNH 2, 3", (5, 40, 5), 50, 5)
    assert mod.UNITS_BY_TOWER["Tầng 4"] == (2, 2) and mod.TOWER_NAMES == ("A", "B") and mod.TOWER_BLOCK == "Khối tháp"
    assert [b.plan_count for b in mod.BLOCKS] == [1, 1, 3]
    assert next(r for r in mod.UNIT_PRICE_ROWS if r.code == "KT").value == 2500
    assert any("Tầng chuyển" in line for line in mod.NO_SOURCE) and len(mod.NO_SOURCE) == len(draft.gaps)
    assert mod.SOURCE_FILES[0][0] == "b" and len(mod.SOURCE_FILES[0][2]) == 64


def test_every_none_is_marked_and_every_value_line_has_a_source(tmp_path: Path) -> None:
    trich, spec, _ = make_trich(tmp_path)
    lines = render_module(build_draft(trich, spec)).splitlines()
    for ln in lines:
        stripped = ln.strip()
        if stripped.startswith(("None,", "name=None", "unit=None", "status=None", "source=None")):
            assert f"# {NO_SOURCE_MARK}" in ln, ln
    floor_block = lines[lines.index("FLOORS = (") + 1:lines.index(")", lines.index("FLOORS = ("))]
    value_lines = [ln for ln in floor_block if ln.startswith("        ")]
    assert len(value_lines) == 6 * 6 and all(" # " in ln for ln in value_lines)  # 6 tầng x 6 trường, mỗi dòng có chú thích
    unsourced = [ln for ln in value_lines if "thu.xlsx · " not in ln]
    assert len(unsourced) == 2 and all(NO_SOURCE_MARK in ln for ln in unsourced)  # chỉ số căn của Tầng hầm 1 và Tầng 1: không có ô nguồn


def test_render_is_deterministic_and_string_safe(tmp_path: Path) -> None:
    trich, spec, _ = make_trich(tmp_path)
    trich["bang"]["b.dien_tich_tang"]["du_lieu"]["tang"][0]["mat_bang_kt"]["gia_tri"] = 'Hầm "1"\\x\nxuống dòng'
    draft = build_draft(trich, spec)
    text = render_module(draft)
    assert text == render_module(draft)
    namespace: dict[str, Any] = {}
    exec(compile(text, "thu_nhap.py", "exec"), namespace)  # noqa: S102 - chuỗi do chính test dựng
    assert namespace["FLOORS"][0].mep_plan == 'Hầm "1"\\x\nxuống dòng'


# ---------------------------------------------------------------------------
# Đối chiếu
# ---------------------------------------------------------------------------
def test_plan_key_equal_for_same_group_written_differently() -> None:
    assert plan_key("Hầm 3") == plan_key("MẶT BẰNG TẦNG HẦM 3")
    assert plan_key("Tầng 8, 11") == plan_key("TẦNG ĐIỂN HÌNH 8, 11")
    assert plan_key("Tầng kỹ thuật mái") == plan_key("TẦNG KỸ THUẬT MÁI (DD-10-121)")
    assert plan_key("Tầng 15, 18, 19, 22") != plan_key("TẦNG 15")
    assert plan_key("Tầng 1") != plan_key("Hầm 1")


def test_compare_numbers_match_and_only_plan_group_differs(tmp_path: Path) -> None:
    trich, spec, _ = make_trich(tmp_path)
    report = compare_with_hand(build_draft(trich, spec), hand_coded())
    assert report.hard_diffs == ()
    plan = [c for c in report.diffs if c.family == "nhom_mat_bang"]
    assert sorted(c.where for c in plan) == ["Khối tháp", "Tầng 4", "Tầng 5"]  # Tầng 4 và 5 gõ tay gom chung, nguồn KT tách riêng
    assert all(not c.hard for c in plan)
    d4 = next(c for c in plan if c.where == "Tầng 4")
    assert d4.hand == "Tầng 4, 5" and d4.draft == "TẦNG 4" and d4.source == "thu.xlsx · Báo giá!D10" and "T4" in d4.extra
    assert [c for c in report.diffs if c.family == "don_gia"] == []  # VAT: Excel 8 (%) x 0,01 = 0,08 = gõ tay
    assert any("Tầng 5" in n and "coi là cùng nghĩa" in n for n in report.notes)  # None (gõ tay) = 0 (nguồn)


def test_compare_price_required_is_hard_and_optional_is_note_only(tmp_path: Path) -> None:
    trich, spec, _ = make_trich(tmp_path)
    hand = hand_coded()
    hand = HandCoded(hand.floors, hand.units_by_tower, hand.tower_names, hand.tower_block, hand.blocks, {**hand.prices, "KT": 3000, "VAT": 0.1})
    report = compare_with_hand(build_draft(trich, spec), hand)
    assert [(c.where, c.hand, c.draft) for c in report.hard_diffs] == [("KT", 3000, 2500)]  # KT bắt buộc: lệch là đỏ
    soft = [c for c in report.diffs if c.family == "don_gia" and not c.hard]
    assert [(c.where, c.hand) for c in soft] == [("VAT", 0.1)] and "Báo giá!C3" in soft[0].source


def test_compare_skips_hand_formula_prices_and_names_unmatched_codes(tmp_path: Path) -> None:
    trich, spec, _ = make_trich(tmp_path)
    hand = hand_coded()
    hand = HandCoded(hand.floors, hand.units_by_tower, hand.tower_names, hand.tower_block, hand.blocks,
                     {**hand.prices, "KT": "=SUM(C7:C10)", "COPY_CAN": 1})
    report = compare_with_hand(build_draft(trich, spec), hand)
    assert any("KT" in n and "công thức" in n for n in report.notes)
    assert [c.where for c in report.hard_diffs] == []  # COPY_CAN không bắt buộc nên chỉ chú ý
    assert [c.where for c in report.diffs if c.family == "don_gia" and c.where == "COPY_CAN"] == ["COPY_CAN"]
    assert any("CB_BAC2" in n for n in report.notes)  # nguồn không cho giá trị duy nhất, và gõ tay không có dòng này


@pytest.mark.parametrize(("edit", "family", "where", "field_part", "cell"), [
    ({("Tầng 4", "san"): 46}, "m2_san", "Tầng 4", "total", "I10"),
    ({("Tầng 3", "tmdv"): 9}, "dt_thanh_phan", "Tầng 3", "dt_tmdv", "F9"),
    ({("Tầng 2", "can_ho"): 41}, "dt_thanh_phan", "Tầng 2", "dt_can_ho", "G8"),
    ({("Tầng 1", "pccc"): 11}, "dt_thanh_phan", "Tầng 1", "dt_pccc", "H7"),
    ({("Tầng 2", "so_can"): 6}, "so_can_tang", "Tầng 2", "units", "J8"),
])
def test_compare_catches_one_changed_floor_cell_with_source_cell(tmp_path: Path, edit: dict[tuple[str, str], Any], family: str, where: str,
                                                                  field_part: str, cell: str) -> None:
    trich, spec, _ = make_trich(tmp_path, floor_edits=edit)
    report = compare_with_hand(build_draft(trich, spec), hand_coded())
    hard = report.hard_diffs
    assert [(c.family, c.where) for c in hard] == [(family, where)]
    assert field_part in hard[0].field and hard[0].source == f"thu.xlsx · Báo giá!{cell}"
    text = "\n".join(format_compare_report("thu", report))
    assert "[LỆCH]" in text and f"Báo giá!{cell}" in text and "KẾT QUẢ: LỆCH (1 chỗ bắt buộc)" in text


def test_compare_catches_changed_tower_count_and_tower_total(tmp_path: Path) -> None:
    trich, spec, _ = make_trich(tmp_path, mix_edits={("Tầng 3", 4): 5})  # Tháp B tầng 3: 2 -> 5
    report = compare_with_hand(build_draft(trich, spec), hand_coded())
    got = {(c.where, c.field): c for c in report.hard_diffs}
    assert set(got) == {("Tầng 3", "số căn tháp B"), ("tháp B", "tổng số căn")}
    assert got[("Tầng 3", "số căn tháp B")].source == "thu.xlsx · Cơ cấu!D4"
    assert got[("tháp B", "tổng số căn")].draft == 9 and got[("tháp B", "tổng số căn")].hand == 6


def test_compare_catches_missing_and_extra_floor(tmp_path: Path) -> None:
    trich, spec, _ = make_trich(tmp_path)
    hand = hand_coded()
    hand = HandCoded(hand.floors + (FloorRow("Tầng 99", "Khối tháp", "Tầng 99", (0, 0, 0), 1, None),), hand.units_by_tower, hand.tower_names,
                     hand.tower_block, hand.blocks, hand.prices)
    report = compare_with_hand(build_draft(trich, spec), hand)
    assert {(c.where, c.field) for c in report.hard_diffs} == {("toàn bộ", "số tầng"), ("Tầng 99", "tầng")}


def test_none_and_zero_units_are_the_same_meaning_but_blank_area_is_not_zero(tmp_path: Path) -> None:
    trich, spec, _ = make_trich(tmp_path, floor_edits={("Tầng 4", "pccc"): None})
    report = compare_with_hand(build_draft(trich, spec), hand_coded())
    assert [(c.where, c.field) for c in report.hard_diffs] == [("Tầng 4", "dt_pccc (PCCC)")]  # ô trống ≠ số 5 gõ tay; không coi là 0
    assert report.count("so_can_tang") == (6, 0)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def test_resolve_output_never_overwrites_project_file_or_existing_draft(tmp_path: Path) -> None:
    script = load_script()
    project_py = tmp_path / "du_an" / "thu.py"
    project_py.parent.mkdir()
    project_py.write_text("# số liệu thật\n", encoding="utf-8")
    for overwrite in (False, True):
        with pytest.raises(script.InputError, match="số liệu thật"):
            script.resolve_output(project_py, project_py, overwrite)
    assert project_py.read_text(encoding="utf-8") == "# số liệu thật\n"
    existing = tmp_path / "nhap.py"
    existing.write_text("cũ", encoding="utf-8")
    with pytest.raises(script.InputError, match="--ghi-de"):
        script.resolve_output(existing, project_py, False)
    assert script.resolve_output(existing, project_py, True) == existing.resolve()
    assert script.resolve_output(tmp_path / "moi.py", project_py, False) == (tmp_path / "moi.py").resolve()


def test_cli_writes_draft_refuses_overwrite_and_needs_an_action(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    script = load_script()
    trich, spec, _ = make_trich(tmp_path)
    (tmp_path / "trich").mkdir()
    (tmp_path / "trich" / "trich.json").write_text(json.dumps(trich, ensure_ascii=False), encoding="utf-8")
    spec_path = tmp_path / "thu_nguon.json"
    spec_path.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "ra" / "thu_nhap.py"
    argv = ["--du-an", "thu", "--trich", str(tmp_path / "trich"), "--nguon", str(spec_path), "--ra", str(out)]
    assert script.main(argv) == 0 and out.is_file()
    assert "6 tầng" in capsys.readouterr().out
    before = out.read_bytes()
    assert script.main(argv) == 2 and out.read_bytes() == before  # có sẵn, thiếu --ghi-de
    assert script.main([*argv, "--ghi-de"]) == 0 and out.read_bytes() == before  # cùng đầu vào, cùng byte
    assert script.main(["--du-an", "thu", "--trich", str(tmp_path / "trich"), "--nguon", str(spec_path)]) == 2  # không --ra, không --doi-chieu
    assert script.main(["--du-an", "thu", "--trich", str(tmp_path / "khong_co"), "--nguon", str(spec_path), "--ra", str(tmp_path / "x.py")]) == 2
    assert not (tmp_path / "x.py").exists()
