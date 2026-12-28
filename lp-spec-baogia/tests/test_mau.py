# -*- coding: utf-8 -*-
"""Dự án MẪU (du_an/mau.py, T29): chạy được qua lõi dù khác DA1 ở mọi chỗ lõi từng gắn cứng (tên khối, số tầng, số đợt thanh toán,
câu chữ bản gửi), và tổng khớp số TÍNH TAY viết thẳng trong tệp này.

Số tính tay (HAND_*) không đọc từ du_an/mau.py hay mau_kich_ban.json: ba nguồn (tính tay ở đây, dữ liệu dự án, kịch bản JSON) phải
đối chiếu được với nhau. Ca chạy trên Excel thật nằm ở scripts/kiem_kich_ban.py; ở đây chỉ chạy Excel khi đặt LP_TEST_EXCEL=1
(mở một phiên Excel riêng và tự đóng nó; thêm `-p no:faulthandler` để pytest không in dấu vết lỗi COM lúc Excel thoát)."""
from __future__ import annotations

import importlib.util
import json
import os
import sys
from dataclasses import fields, is_dataclass, replace
from pathlib import Path
from types import ModuleType
from typing import Iterator, Mapping

import openpyxl
import pytest

from lp_baogia import build_workbook, default_logo_path, load_project
from lp_baogia.client_edition import CORE_REWRITES, INTERNAL_WORDS, find_blockers, rewrite_text
from lp_baogia.names import sheet_order
from lp_baogia.shape import shape_of_project
from lp_baogia.payment_logic import Installment, PaymentInputs, SectionE, compute_payment
from lp_baogia.project import STATUS_ASSUMED, Project
from lp_baogia.rules import RULES, CheckContext, run_rules
from lp_baogia.sheets.payment import SCHEDULE_TOTAL_LABEL
from lp_baogia.sheets.quote_form import NOTE_HIDDEN, NOTE_HIDDEN_CLASH_INCLUDED, NOTE_PAYMENT, TECH_ROOM_MARK

SKILL_ROOT = Path(__file__).resolve().parents[1]
TOLERANCE = 0.5

# ---------------------------------------------------------------- số tính tay
HAND_AREA = {"Hầm": 1000, "Chân đế": 1500, "Thân tháp": 1250, "Mái kỹ thuật": 250}  # m² sàn; cộng 4.000
HAND_TMDV_PODIUM = 900  # m² thương mại dịch vụ của khối chân đế (500 + 400)
HAND_TECH_ROOMS = 6  # dòng Technical Room trên form: hầm 1, tầng 1, tầng 2, hai nhóm tháp, mái
HAND_PRICES = {"KT": 2000, "KC": 1000, "P": 3000, "M": 3000, "F": 2000, "E": 2000, "XD": 1000, "CB": 500, "TD": 10_000_000, "SL_TD": 2,
               "LOAI_CAN": 2, "GIA_CAN": 500_000, "COPY_CAN": 750_000, "SL_COPY": 2, "K_THUE": 0.5}
HAND_VAT = 0.1
HAND_SCHEDULE = ((1, "Tạm ứng", 0.0, 0.3), (2, "Thanh toán", 0.5, 0.4), (3, "Thanh toán", 1.0, 0.2), (4, "Thanh toán", 1.0, 0.1))
HAND_TOTALS = {1: 78_000_000, 2: 45_000_000, 3: 52_000_000}  # chưa VAT, viết tay: xem mô tả trong mau_kich_ban.json
DA1_BLOCK_NAMES = {"Tầng hầm", "Khối đế", "Khối tháp", "Mái"}


def hand_totals(prices: Mapping[str, float], tech_room_price: float = 0.0) -> dict[int, float]:
    """Tổng ba phương án chưa VAT bằng số học thẳng, không qua mô hình của lõi."""
    area = sum(HAND_AREA.values())
    mep = sum(prices[c] for c in "PMFE")
    option3 = area * (prices["KT"] + prices["KC"] + mep) + tech_room_price * HAND_TECH_ROOMS
    option1 = option3 + area * (prices["XD"] + prices["CB"]) + prices["SL_TD"] * prices["TD"]
    deduction = prices["LOAI_CAN"] * prices["GIA_CAN"] + prices["SL_COPY"] * prices["COPY_CAN"] + HAND_TMDV_PODIUM * mep * prices["K_THUE"]
    return {1: option1, 2: option3 - deduction, 3: option3}


def hand_model(dat: Mapping[str, float]) -> dict[str, float]:
    """Số mong đợi của các ô một kịch bản đặt (tên ô như kiem_kich_ban.py): ba tổng, tổng gồm VAT, mười dòng thanh toán."""
    prices = {**HAND_PRICES, **{k: v for k, v in dat.items() if k in HAND_PRICES}}
    vat = dat.get("VAT", HAND_VAT)
    totals = hand_totals(prices, dat.get("PKT", 0))
    out: dict[str, float] = {}
    for k, total in totals.items():
        out[f"TONG{k}"] = total
        out[f"GOMVAT{k}"] = total * (1 + vat)
    schedule = tuple(Installment(no, kind, thr, dat.get(f"DOT{no}_TY_LE", share)) for no, kind, thr, share in HAND_SCHEDULE)
    vo_value = dat.get("VO1_KL", 0) * dat.get("VO1_DG", 0) * (1 + vat)
    paid = {2: dat["DOT2_DA_TRA"]} if "DOT2_DA_TRA" in dat else {}
    result = compute_payment(PaymentInputs(
        base_value=totals[int(dat.get("PA", 3))] * (1 + vat), schedule=schedule, period=int(dat.get("KY", 1)), progress=dat.get("PCT", 0.0),
        vo_value=vo_value, vo_executed=vo_value * dat.get("VO1_PCT", 0.0), other_deductions=dat.get("L7", 0.0),
        section_e=SectionE(bonus=dat.get("E_THUONG", 0.0)), vat_rate=vat, paid_override=paid))
    out.update({f"L{n}": value for n, value in result.values.items()})
    return out


# ---------------------------------------------------------------- tiện ích
def _load_script(name: str) -> ModuleType:
    path = SKILL_ROOT / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"{name}_mau_test", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _strings(obj: object) -> Iterator[str]:
    """Mọi chuỗi nằm trong một Project (dataclass lồng nhau, tuple, dict)."""
    if isinstance(obj, str):
        yield obj
    elif is_dataclass(obj) and not isinstance(obj, type):
        for f in fields(obj):
            yield from _strings(getattr(obj, f.name))
    elif isinstance(obj, Mapping):
        for key, value in obj.items():
            yield from _strings(key)
            yield from _strings(value)
    elif isinstance(obj, (tuple, list)):
        for item in obj:
            yield from _strings(item)


@pytest.fixture(scope="module")
def sample() -> Project:
    return load_project("mau")


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return build_workbook(load_project("mau"), tmp_path_factory.mktemp("mau") / "mau.xlsx", default_logo_path())


# ---------------------------------------------------------------- dữ liệu dự án mẫu
def test_sample_is_labelled_and_has_no_real_names(sample: Project) -> None:
    text = "\n".join(_strings(sample))
    assert "DỰ ÁN MẪU" in sample.name and "DỰ ÁN MẪU" in sample.unit_price.text.subtitle
    real = (*load_project("da1").confidential_names, "DA1", "DD-00-103", "Tân Mỹ")
    assert [w for w in real if w.lower() in text.lower()] == []


def test_every_unit_price_is_marked_assumed(sample: Project) -> None:
    statuses = {r.code: r.status for r in sample.unit_price.rows}
    assert {c for c, s in statuses.items() if s != STATUS_ASSUMED} == {"VAT_MAX"}  # chỉ ngưỡng quy ước, không phải đơn giá


def test_sample_shape_differs_from_da1_where_core_used_to_hardcode(sample: Project) -> None:
    area = sample.area
    assert not {b.name for b in area.blocks} & DA1_BLOCK_NAMES and area.podium_block == "Chân đế" and area.tower_block == "Thân tháp"
    by_block = {b.name: sum(1 for f in area.floors if f.block == b.name) for b in area.blocks}
    assert list(by_block.values()) == [1, 2, 3, 1] and area.tower_names == ("A", "B")  # hầm, đế, tháp (3 tầng), mái; 2 tháp
    tower_plans = [f.mep_plan for f in area.floors if f.block == area.tower_block]
    assert len(tower_plans) == 3 and len(set(tower_plans)) == 2  # hai tầng cùng một nhóm mặt bằng
    assert len(sample.payment.schedule) == 4 != 6  # DA1 khai 6 đợt


def test_sample_data_agrees_with_hand_numbers(sample: Project) -> None:
    by_block: dict[str, float] = {}
    for f in sample.area.floors:
        by_block[f.block] = by_block.get(f.block, 0) + f.total
        assert sum(f.sub_areas) in (0, f.total)  # thành phần cộng đúng m² sàn khi có khai
    assert list(by_block.values()) == list(HAND_AREA.values())
    assert sum(f.sub_areas[0] for f in sample.area.floors if f.block == sample.area.podium_block) == HAND_TMDV_PODIUM
    rows = {r.code: r.value for r in sample.unit_price.rows}
    assert {k: rows[k] for k in HAND_PRICES} == HAND_PRICES and rows["VAT"] == HAND_VAT
    assert rows["DT_CHOT"] == sum(HAND_AREA.values()) and rows["MEP_CHOT"] == sum(rows[c] for c in "PMFE")
    assert [(i + 1, s.kind, s.threshold, s.share) for i, s in enumerate(sample.payment.schedule)] == list(HAND_SCHEDULE)
    assert sum(s.share for s in sample.payment.schedule) == pytest.approx(1)
    units = sum(sum(v) for v in sample.area.units_by_tower.values())
    assert units == sum(f.units or 0 for f in sample.area.floors) == 18


# ---------------------------------------------------------------- tổng tính tay
def test_hand_totals_are_the_documented_numbers() -> None:
    assert hand_totals(HAND_PRICES) == HAND_TOTALS
    # Option 3 = 4.000 × (2.000 + 1.000 + 10.000) = 52.000.000; Option 2 trừ 1.000.000 + 1.500.000 + 900 × 10.000 × 0,5 = 7.000.000
    assert HAND_TOTALS[3] == 4000 * 13000 and HAND_TOTALS[3] - HAND_TOTALS[2] == 1_000_000 + 1_500_000 + 4_500_000
    assert HAND_TOTALS[1] - HAND_TOTALS[3] == 4000 * 1500 + 2 * 10_000_000


def test_calibration_model_reproduces_hand_totals_for_the_sample() -> None:
    """Cân chỉnh đọc tên khối đế từ dự án: trước T29 gõ cứng "Khối đế" nên Option 2 của dự án mẫu ra 49.500.000 (mất khoản giảm trừ 4.500.000)."""
    from lp_baogia import calibration as cal

    cli = _load_script("can_chinh_gia")
    data, source = cli.load_quote_data("mau")
    codes = ("KT", "KC", "P", "M", "F", "E")
    assert source == "du_an/mau.py" and data.podium_block == "Chân đế" and data.tower_block == "Thân tháp"
    assert cal.totals_for(data, cal.expand_prices(data, codes, False), codes, False) == HAND_TOTALS
    assert cal.totals_for(data, cal.expand_prices(data, codes, True), codes, True) == HAND_TOTALS
    assert cli.load_quote_data("da1")[0].podium_block == "Khối đế"  # DA1 khai podium_block, kết quả cũ không đổi


# ---------------------------------------------------------------- kịch bản JSON đối chiếu số tính tay
def _scenarios() -> list[dict]:
    return json.loads((SKILL_ROOT / "du_an" / "mau_kich_ban.json").read_text(encoding="utf-8"))["kich_ban"]


def test_scenario_file_has_the_required_kinds() -> None:
    names = [s["ten"] for s in _scenarios()]
    assert len(names) >= 6 and len(set(names)) == len(names)
    default = next(s for s in _scenarios() if not s["dat"])
    assert {k: default["mong"][k] for k in ("TONG1", "TONG2", "TONG3")} == {"TONG1": 78_000_000, "TONG2": 45_000_000, "TONG3": 52_000_000}
    assert any("VAT" in s["dat"] and 0 < s["dat"]["VAT"] < HAND_VAT for s in _scenarios())  # VAT đổi
    assert any(s["dat"].get("KY") == 2 and s["dat"].get("PCT") for s in _scenarios())  # một kỳ thanh toán
    assert sum("NHẬP SAI" in s["ten"] for s in _scenarios()) >= 1  # ca nhập sai phải báo
    assert any(isinstance(v, str) and ("LỆCH" in v or "VƯỢT" in v) for s in _scenarios() for v in s["mong"].values())


@pytest.mark.parametrize("scenario", _scenarios(), ids=lambda s: s["ten"][:40])
def test_scenario_numbers_equal_independent_hand_model(scenario: dict) -> None:
    model = hand_model(scenario["dat"])
    # LT_*: mốc ngày của LO_TRINH (T34) có mô hình tính tay riêng ở tests/test_roadmap_staffing.py, không thuộc mô hình tiền này
    numeric = {k: v for k, v in scenario["mong"].items() if isinstance(v, (int, float)) and not k.startswith("LT_")}
    unknown = [k for k in numeric if k not in model]
    assert unknown == [], f"mô hình tính tay chưa có ô {unknown}"
    wrong = {k: (v, model[k]) for k, v in numeric.items() if abs(v - model[k]) > TOLERANCE}
    assert wrong == {}, f"JSON khác số tính tay (JSON, tính tay): {wrong}"


# ---------------------------------------------------------------- dựng qua lõi
def test_build_sheet_order_and_shapes(built: Path, sample: Project) -> None:
    wb = openpyxl.load_workbook(built)
    shape = shape_of_project(sample)
    assert tuple(wb.sheetnames) == sheet_order(shape.quote_sheets, shape.breakdown_sheets)
    option = wb["Option 01"]
    assert sum(1 for r in range(1, option.max_row + 1) if TECH_ROOM_MARK in str(option[f"B{r}"].value)) == HAND_TECH_ROOMS
    pay = wb["THANH_TOAN"]
    header = next(r for r in range(1, pay.max_row + 1) if pay[f"G{r}"].value == "Nội dung mốc thanh toán")
    total = next(r for r in range(header, pay.max_row + 1) if pay[f"G{r}"].value == SCHEDULE_TOTAL_LABEL)
    assert total - header - 1 == len(sample.payment.schedule) == 4
    area = wb["DIEN_TICH"]
    assert [area[f"H{r}"].value for r in range(5, 12)] == [f.total for f in sample.area.floors]


def test_kich_ban_name_map_follows_the_sample_not_da1(built: Path) -> None:
    names = _load_script("kiem_kich_ban").name_map(built)
    assert "DOT4_TY_LE" in names and "DOT5_TY_LE" not in names  # lịch 4 đợt
    assert "DT_TANG7" in names and "DT_TANG8" not in names  # 7 tầng
    assert names["DOT1_TY_LE"][0] == "THANH_TOAN" and names["TONG3"][0] == "Option 03"


def test_excel_scope_rules_are_green_on_the_sample(built: Path) -> None:
    excel_rules = tuple(r.rule_id for r in RULES if r.scope == "excel")
    results = run_rules(CheckContext(built, SKILL_ROOT), only=excel_rules)
    assert [r.rule_id for r in results] == list(excel_rules)
    assert [(r.rule_id, r.measured, r.detail) for r in results if r.passed is not True] == []


def test_s6_reads_block_names_from_the_project_and_still_catches_a_missing_block(built: Path, tmp_path: Path) -> None:
    wb = openpyxl.load_workbook(built)
    ws = wb["CHI_TIET_KHU_VUC"]
    cell = next(c for c in ws["B"] if c.value == "Chân đế")
    cell.value = "Chân đế (đổi tên)"
    broken = tmp_path / "s6.xlsx"
    wb.save(broken)
    [result] = run_rules(CheckContext(broken, SKILL_ROOT), only=("S6",))
    assert result.passed is False and any("Chân đế" in d for d in result.detail)


@pytest.mark.parametrize("code", ["PKT", "VAT_MAX", "XD"])
def test_missing_core_price_code_is_named_not_a_bare_keyerror(sample: Project, tmp_path: Path, code: str) -> None:
    up = sample.unit_price
    variant = replace(sample, unit_price=replace(up, rows=tuple(r for r in up.rows if r.code != code)))
    with pytest.raises(ValueError, match=rf"thiếu mã đơn giá lõi đòi.*{code}"):
        build_workbook(variant, tmp_path / "x.xlsx", default_logo_path())


@pytest.mark.parametrize("towers", [("A",), ("A", "B", "C")], ids=["1 tháp", "3 tháp"])
def test_s6_does_not_assume_two_towers(sample: Project, tmp_path: Path, towers: tuple[str, ...]) -> None:
    """Biến thể của dự án mẫu có 1 hoặc 3 tháp: cột "Căn tháp <tên>" khớp bằng mẫu, không gõ cứng A và B."""
    units = {name: (v + (1,) * len(towers))[: len(towers)] for name, v in sample.area.units_by_tower.items()}
    floors = tuple(replace(f, units=sum(units[f.name])) if f.name in units else f for f in sample.area.floors)
    variant = replace(sample, area=replace(sample.area, tower_names=towers, units_by_tower=units, floors=floors))
    path = build_workbook(variant, tmp_path / "v.xlsx", default_logo_path())
    [result] = run_rules(CheckContext(path, SKILL_ROOT), only=("S6",))
    assert result.passed is True, result.detail


def test_s10_accepts_assumed_label_but_still_refuses_the_confirmed_label(built: Path, tmp_path: Path) -> None:
    [ok] = run_rules(CheckContext(built, SKILL_ROOT), only=("S10",))
    assert ok.passed is True and ok.measured == "nhãn đúng 4/4"
    wb = openpyxl.load_workbook(built)
    wb["DON_GIA"]["F7"] = "Đã chốt"
    bad = tmp_path / "s10.xlsx"
    wb.save(bad)
    [red] = run_rules(CheckContext(bad, SKILL_ROOT), only=("S10",))
    assert red.passed is False


# ---------------------------------------------------------------- bản gửi: quy tắc lõi và quy tắc dự án
def test_core_rewrites_cover_only_core_generated_sentences() -> None:
    assert rewrite_text(NOTE_PAYMENT) == "- Thanh toán theo đợt: tỷ lệ từng đợt ở sheet DIEU_KIEN."
    assert rewrite_text(NOTE_HIDDEN) == "- Kiểm soát xung đột, bản vẽ combine MEPF và combine trục đứng không thuộc phương án này."
    assert rewrite_text(NOTE_HIDDEN_CLASH_INCLUDED) == "- Bản vẽ combine MEPF và combine trục đứng chưa gồm trong phương án này, báo riêng khi có yêu cầu."
    assert rewrite_text("Khớp sheet DIEN_TICH") is None
    for text in ("lấy ở sheet TONG_HOP", "- Đơn giá từng hệ và giá gói lấy từ sheet DON_GIA", " Gói hồ sơ 09/12 KHÔNG có bản vẽ"):
        assert rewrite_text(text) == text  # câu do dự án viết: lõi không đụng
    assert all("DA1" not in pattern + str(new) for pattern, new in CORE_REWRITES)


def test_payment_clause_number_comes_from_the_project() -> None:
    assert "điều 8" in rewrite_text(NOTE_PAYMENT, load_project("mau").client_rewrites)  # dự án mẫu: điều thanh toán là điều 8
    assert "điều 10" in rewrite_text(NOTE_PAYMENT, load_project("da1").client_rewrites)  # DA1: điều 10, như bản gửi cũ
    assert "điều" not in rewrite_text(NOTE_PAYMENT)  # lõi không đoán số điều


def test_sample_client_sentences_need_and_get_their_rewrite(sample: Project) -> None:
    """Câu điều 1 nhắc sheet nội bộ: không có quy tắc dự án thì cổng bản gửi chặn, có thì sạch."""
    items = [t for t in sample.conditions.items if not t.startswith("=")] + ["1. Giá trị từng phương án lấy ở sheet TONG_HOP."]
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "DIEU_KIEN"
    for r, text in enumerate(items, 1):
        ws[f"A{r}"] = rewrite_text(text, sample.client_rewrites) or ""
    assert find_blockers(wb, sample.confidential_names) == []
    ws["A99"] = rewrite_text("1. Giá trị từng phương án lấy ở sheet TONG_HOP.")  # chỉ quy tắc lõi
    assert [b for b in find_blockers(wb, sample.confidential_names) if "TONG_HOP" in b]


def test_raw_text_of_client_sheets_has_no_internal_words_after_rewrite(built: Path, sample: Project) -> None:
    """Mọi ô chữ (không phải công thức) của ba sheet Option, PHAM_VI, DIEU_KIEN, CAU_HOI sau khi viết lại không chứa chữ nội bộ."""
    wb = openpyxl.load_workbook(built)
    shape = shape_of_project(sample)
    hidden = [s for s in sheet_order(shape.quote_sheets, shape.breakdown_sheets) if s not in (*shape.quote_sheets, "PHAM_VI", "DIEU_KIEN", "CAU_HOI")]
    words = (*INTERNAL_WORDS, *sample.confidential_names, *hidden)
    leaks = []
    for name in ("Option 01", "Option 02", "Option 03", "PHAM_VI", "DIEU_KIEN", "CAU_HOI"):
        for row in wb[name].iter_rows(max_col=9):
            for c in row:
                if isinstance(c.value, str) and not c.value.startswith("="):
                    text = rewrite_text(c.value, sample.client_rewrites)
                    if text and name == "CAU_HOI" and c.column_letter in "DE":
                        continue  # hai cột phân tích nội bộ bị xoá nguyên cột ở bản gửi
                    leaks += [f"{name}!{c.coordinate}: {w}" for w in words if text and w.lower() in text.lower()]
    assert leaks == [], leaks[:5]


# ---------------------------------------------------------------- Excel thật (chỉ khi LP_TEST_EXCEL=1)
@pytest.mark.skipif(os.environ.get("LP_TEST_EXCEL") != "1", reason="đặt LP_TEST_EXCEL=1 để chạy các kịch bản trên Excel thật (mở một phiên Excel riêng)")
def test_scenarios_on_real_excel(built: Path) -> None:
    pytest.importorskip("win32com.client")
    script = _load_script("kiem_kich_ban")
    results = script.run(built.resolve(), _scenarios())
    assert [(name, bad) for name, bad in results if bad] == []
