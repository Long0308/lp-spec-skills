# -*- coding: utf-8 -*-
"""Bản xuất web từ du_an/da1.py so sánh sâu (bằng node) với web/data/da1.js hiện có.

Số liệu và cấu trúc phải trùng. Khác biệt CÓ CHỦ ĐÍCH được liệt kê trong ALLOWED_PREFIXES
và báo cáo trong handoff; tệp web/data/da1.js KHÔNG bị ghi đè bởi test này."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from lp_baogia import load_project
from lp_baogia.web_export import export_project, render_js, write_web_data

# Khoá chỉ có ở bản xuất (tham số mới của DON_GIA) — web không cần, lõi JS bỏ qua khoá lạ.
NEW_PRICE_CODES = ("PKT", "SO_LAN_SUA", "MEP_CHOT", "VAT_MAX", "DT_CHOT")
# Trường chữ mà web đang giữ bản rút gọn viết tay; số và cấu trúc vẫn phải trùng.
ALLOWED_PREFIXES = (
    re.compile(r"^don_gia\.[A-Z_]+\.ten$"),
    re.compile(r"^phuong_an\[\d+\]\.(ten|mo_ta)$"),
)

node = shutil.which("node")
pytestmark = pytest.mark.skipif(node is None, reason="không có node để so sánh sâu")


def _deep_diff(skill_root: Path, a: Path, b: Path, env: dict[str, str]) -> list[dict[str, object]]:
    result = subprocess.run([node or "node", str(skill_root / "tests" / "deep_equal.js"), str(a), str(b)],
                            capture_output=True, text=True, encoding="utf-8", env=env, check=False)
    assert result.returncode in (0, 1), result.stderr
    return json.loads(result.stdout)["diffs"]


def _is_new_code(path: str) -> bool:
    return any(path.startswith(f"don_gia.{code}") for code in NEW_PRICE_CODES)


def test_export_has_required_keys_and_ratio_vat() -> None:
    data = export_project(load_project("da1"))
    assert list(data) == ["ma", "ten", "dia_diem", "lod", "nguon_dien_tich", "khoi", "thap", "tang", "he_co_dien", "gia_rieng_khoi", "don_gia", "muc", "ty_le_phong_kt", "ten_muc", "chi_phi_goi",
                          "phuong_an", "phuong_an_goc", "lich_thanh_toan", "ghi_chu_lich", "ranh_gioi", "lo_trinh"]  # T41: trường hình dạng; T46: đơn giá riêng theo khối, tỷ lệ phòng kỹ thuật, ranh giới, chi phí theo gói (chỉ khi dự án khai)
    assert data["don_gia"]["VAT"] == {"ten": "Thuế GTGT", "gia_tri": 0.08, "dvt": "tỷ lệ", "trang_thai": "Anh đã nêu"}
    assert "MEP" not in data["don_gia"]  # công thức trong DON_GIA, lõi JS tự cộng
    assert set(NEW_PRICE_CODES) <= set(data["don_gia"])
    assert list(data["ten_muc"]) == ["A", "B", "C", "D", "E", "F", "G"]
    assert len(data["tang"]) == 31 and sum(t["dt_san"] for t in data["tang"]) == 75138
    assert [d["dot"] for d in data["lich_thanh_toan"]] == [1, 2, 3]


def test_render_js_is_loadable_module_shape() -> None:
    js = render_js(export_project(load_project("da1")))
    assert js.startswith("// ") and "module.exports = d;" in js and "g.LP_DU_AN[d.ma] = d;" in js


def test_export_matches_web_data_except_known_text(skill_root: Path, tmp_path: Path, utf8_env: dict[str, str]) -> None:
    exported = write_web_data(load_project("da1"), tmp_path / "da1_xuat.js")
    diffs = _deep_diff(skill_root, skill_root / "web" / "data" / "da1.js", exported, utf8_env)
    unexpected = [d for d in diffs if not _is_new_code(str(d["path"])) and not any(p.match(str(d["path"])) for p in ALLOWED_PREFIXES)]
    assert unexpected == [], "Khác biệt ngoài danh sách chủ đích:\n" + "\n".join(f"{d['path']}: web={d['a']!r} | xuất={d['b']!r}" for d in unexpected)


# ---------------------------------------------------------------- khối lộ trình (T39b)
BANNED_ROADMAP_KEYS = {"nang_suat", "so_nguoi", "ngay_bat_dau", "ngay_nghi", "ngay_cong", "so_ngay", "productivity", "people", "startDate", "holidays"}


def _keys(node: object) -> set[str]:
    if isinstance(node, dict):
        return set(node) | {k for v in node.values() for k in _keys(v)}
    if isinstance(node, list):
        return {k for v in node for k in _keys(v)}
    return set()


@pytest.mark.parametrize("code", ["da1", "mau", "mau2"])
def test_roadmap_block_follows_the_project_and_carries_no_invented_numbers(code: str) -> None:
    project = load_project(code)
    plan = export_project(project)["lo_trinh"]
    rows = project.roadmap.rows
    assert [s["ten"] for s in plan["buoc"]] == [r.name for r in rows]
    assert [s["bo_mon"] for s in plan["buoc"]] == [list(r.staffing_codes) for r in rows]
    assert [s["buoc_truoc"] for s in plan["buoc"]] == [r.predecessor for r in rows]
    assert [s["dot_thanh_toan"] for s in plan["buoc"]] == [None if r.payment_index is None else r.payment_index + 1 for r in rows]
    assert [d["ma"] for d in plan["bo_mon"]] == [d.code for d in project.roadmap.staffing]
    assert [s["loai_kl"] for s in plan["buoc"]] == [r.workload if r.quantity else None for r in rows]
    assert not (_keys(plan) & BANNED_ROADMAP_KEYS), "không được xuất năng suất, số người, ngày: các ô đó để trống"
    blocks = {fl.block for fl in project.area.floors}
    for step in plan["buoc"]:
        source = step["nguon_kl"]
        assert (source is None) == (step["loai_kl"] is None)
        if source and source["loai"] == "dt_khoi":
            assert source["khoi"] in blocks


def test_roadmap_quantity_sources_of_da1() -> None:
    steps = export_project(load_project("da1"))["lo_trinh"]["buoc"]
    assert [s["nguon_kl"] for s in steps] == [
        None, {"loai": "tong_dt"}, {"loai": "dt_khoi", "khoi": "Tầng hầm"}, {"loai": "dt_khoi", "khoi": "Khối đế"},
        {"loai": "dt_khoi", "khoi": "Khối tháp"}, {"loai": "dt_khoi", "khoi": "Mái"}, {"loai": "don_gia", "ma": "SL_TD"}, None, None]
    assert steps[6]["loai_kl"] == "package" and steps[6]["bo_mon"] == ["XD"]


def test_max_holidays_equals_the_sheet_limit() -> None:
    from lp_baogia.sheets.roadmap import HOLIDAY_COUNT
    from lp_baogia.web_export import MAX_HOLIDAYS

    assert MAX_HOLIDAYS == HOLIDAY_COUNT
    assert export_project(load_project("da1"))["lo_trinh"]["ngay_nghi_toi_da"] == HOLIDAY_COUNT


@pytest.mark.parametrize("bad_quantity", ["{DT_TONG}*2", "{DT_KHOI[Không có]}", "{DG[KHONG_CO]}", "{DG[MEP]}", "=1"])
def test_roadmap_export_refuses_a_quantity_it_cannot_resolve(bad_quantity: str) -> None:
    from dataclasses import replace

    project = load_project("da1")
    rows = list(project.roadmap.rows)
    rows[1] = replace(rows[1], quantity=bad_quantity)
    broken = replace(project, roadmap=replace(project.roadmap, rows=tuple(rows)))
    with pytest.raises(ValueError, match="LO_TRINH"):
        export_project(broken)


@pytest.mark.parametrize("code", ["mau", "mau2"])
def test_export_of_the_sample_projects_matches_their_web_data(code: str, skill_root: Path, tmp_path: Path, utf8_env: dict[str, str]) -> None:
    exported = write_web_data(load_project(code), tmp_path / f"{code}_xuat.js")
    assert _deep_diff(skill_root, skill_root / "web" / "data" / f"{code}.js", exported, utf8_env) == []


def test_da1_web_data_has_every_new_shape_field_exactly_as_exported(skill_root: Path, tmp_path: Path, utf8_env: dict[str, str]) -> None:
    """T41: tệp web/data/da1.js giữ chữ viết tay cũ, còn mọi trường hình dạng mới phải trùng đúng bản xuất (không có khác biệt nào ngoài danh sách chữ cho phép)."""
    exported = write_web_data(load_project("da1"), tmp_path / "da1_xuat.js")
    diffs = _deep_diff(skill_root, skill_root / "web" / "data" / "da1.js", exported, utf8_env)
    shape = [d for d in diffs if re.match(r"^(khoi|thap|he_co_dien|muc|phuong_an_goc|phuong_an\[\d+\]\.(phoi_hop|giam_tru|truc_dung))", str(d["path"]))]
    assert shape == [], shape


def test_riser_flag_is_exported_only_when_the_project_declares_it() -> None:
    """`truc_dung` chỉ có khi OptionSpec.has_riser được khai; không khai thì lõi JS lấy theo `phoi_hop` (dự án mẫu không đổi tệp)."""
    da1 = export_project(load_project("da1"))["phuong_an"]
    assert [(pa["phoi_hop"], pa["truc_dung"]) for pa in da1] == [(True, False), (True, True), (True, True)]
    assert da1[0]["khoi"] == ["Tầng hầm", "Mái"]  # phương án theo khối vẫn có bản vẽ combine (phoi_hop) nhưng không có trục đứng
    for code in ("mau", "mau2"):
        assert all("truc_dung" not in pa for pa in export_project(load_project(code))["phuong_an"])


# ---------------------------------------------------------------- chi phí theo gói (mọi phương án)
def test_da1_exports_the_package_section_and_its_lines_from_the_project() -> None:
    project = load_project("da1")
    data = export_project(project)
    block = next(b for s in project.quote_form.sections for b in s.blocks if b.kind == "goi")
    items = project.breakdown.package_items
    pack = data["chi_phi_goi"]
    assert list(pack) == ["ten", "dong"] and pack["ten"] == block.name
    assert [(d["ten"], d["dvt"]) for d in pack["dong"]] == [(i.name, i.unit) for i in items]
    assert [(d["ma_sl"], d["ma_gia"]) for d in pack["dong"]] == list(project.package_price_codes)
    assert all(list(d) == ["ten", "dvt", "ma_sl", "ma_gia"] for d in pack["dong"])
    assert all(d["ma_sl"] in data["don_gia"] and d["ma_gia"] in data["don_gia"] for d in pack["dong"])  # hai mã là số ở DON_GIA nên có trong dữ liệu
    section = next(s for s in project.quote_form.sections if any(b.kind == "goi" for b in s.blocks))
    assert [(m["ma"], m["loai"], m["ten"]) for m in data["muc"] if m["loai"] == "goi"] == [(section.code, "goi", section.title)]
    assert data["ten_muc"][section.code] == section.title
    # ghi chú và ranh giới đi theo dữ liệu (common_notes, boundaries), không viết riêng cho gói
    assert data["ranh_gioi"]["ghi_chu"] == [n.removeprefix("- ") for n in project.quote_form.common_notes]


@pytest.mark.parametrize("code", ["mau", "mau2"])
def test_projects_without_a_package_have_no_package_key_or_section(code: str) -> None:
    data = export_project(load_project(code))
    assert "chi_phi_goi" not in data
    assert "goi" not in {m["loai"] for m in data["muc"]}


@pytest.mark.parametrize("code", ["mau", "mau2"])
def test_projects_without_a_package_export_byte_for_byte_as_the_committed_file(code: str, skill_root: Path, tmp_path: Path) -> None:
    """Dự án không khai gói: tệp dữ liệu ra y hệt từng byte so với web/data/<mã>.js đã có (thêm tính năng không được làm đổi tệp)."""
    exported = write_web_data(load_project(code), tmp_path / f"{code}.js")
    assert exported.read_bytes() == (skill_root / "web" / "data" / f"{code}.js").read_bytes()
