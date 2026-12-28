# -*- coding: utf-8 -*-
"""Dự án MẪU 2 (du_an/mau2.py, T37): HAI phương án, NĂM hệ cơ điện mã CT TG CC DI DN, tên sheet báo giá tự đặt, MỘT tháp, năm mục A–E,
ba đợt thanh toán. Bằng chứng thường trực rằng lõi không còn gắn cứng "đúng ba phương án" và "đúng bốn hệ P M F E".

Số tính tay (HAND_*) viết thẳng trong tệp này, không đọc từ du_an/mau2.py hay mau2_kich_ban.json: ba nguồn (tính tay ở đây, dữ liệu dự án,
kịch bản JSON) phải đối chiếu được với nhau. Ca chạy trên Excel thật chỉ chạy khi đặt LP_TEST_EXCEL=1 (mở một phiên Excel riêng; xem tests/test_mau.py).
Các biến thể V1–V5 của dự án mẫu (2 hay 4 phương án; 5, 4 hệ; mã hệ khác hẳn) dựng bằng dataclasses.replace và qua mọi luật Excel."""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from dataclasses import fields, is_dataclass, replace
from pathlib import Path
from types import ModuleType
from typing import Iterator, Mapping

import openpyxl
import pytest

from lp_baogia import build_workbook, default_logo_path, load_project
from lp_baogia.client_edition import INTERNAL_WORDS, client_sheets, find_blockers, hidden_sheet_names, rewrite_text
from lp_baogia.names import sheet_order
from lp_baogia.payment_logic import Installment, PaymentInputs, SectionE, compute_payment
from lp_baogia.project import STATUS_ASSUMED, Discipline, Project, UnitPriceRow
from lp_baogia.rules import RULES, CheckContext, run_rules
from lp_baogia.shape import ProjectShape, shape_of_project, shape_of_workbook
from lp_baogia.sheets.payment import SCHEDULE_TOTAL_LABEL
from lp_baogia.sheets.quote_form import TECH_ROOM_MARK

SKILL_ROOT = Path(__file__).resolve().parents[1]
TOLERANCE = 0.5
OLD_CODES = {"P", "M", "F", "E"}

# ---------------------------------------------------------------- số tính tay
HAND_AREA = {"Hầm": 600, "Thương mại": 400, "Văn phòng": 600}  # m² sàn; cộng 1.600
HAND_TMDV_COMMERCE = 300  # m² thương mại của khối thương mại
HAND_TECH_ROOMS = 3  # dòng Technical Room trên form: hầm 1, tầng 1, một nhóm tháp (tầng 2 và 3 cùng mặt bằng)
HAND_SYSTEMS = {"CT": 800, "TG": 700, "CC": 600, "DI": 900, "DN": 400}
HAND_PRICES = {"KT": 1000, "KC": 500, **HAND_SYSTEMS, "XD": 300, "CB": 200, "TD": 2_000_000, "SL_TD": 1,
               "LOAI_CAN": 1, "GIA_CAN": 200_000, "COPY_CAN": 150_000, "SL_COPY": 1, "K_THUE": 0.5}
HAND_VAT = 0.08
HAND_SCHEDULE = ((1, "Tạm ứng", 0.0, 0.4), (2, "Thanh toán", 0.6, 0.4), (3, "Thanh toán", 1.0, 0.2))
HAND_TOTALS = {1: 7_840_000, 2: 9_780_000}  # chưa VAT, viết tay: xem mô tả trong mau2_kich_ban.json


def hand_totals(prices: Mapping[str, float], tech_room_price: float = 0.0) -> dict[int, float]:
    """Tổng hai phương án chưa VAT bằng số học thẳng, không qua mô hình của lõi."""
    area = sum(HAND_AREA.values())
    mep = sum(prices[c] for c in HAND_SYSTEMS)
    option1 = area * (prices["KT"] + prices["KC"] + mep) + tech_room_price * HAND_TECH_ROOMS
    deduction = prices["LOAI_CAN"] * prices["GIA_CAN"] + prices["SL_COPY"] * prices["COPY_CAN"] + HAND_TMDV_COMMERCE * mep * prices["K_THUE"]
    option2 = option1 + area * (prices["XD"] + prices["CB"]) + prices["SL_TD"] * prices["TD"] - deduction
    return {1: option1, 2: option2}


def hand_model(dat: Mapping[str, float]) -> dict[str, float]:
    """Số mong đợi của các ô một kịch bản đặt (tên ô như kiem_kich_ban.py): hai tổng, tổng gồm VAT, mười dòng thanh toán."""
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
        base_value=totals[int(dat.get("PA", 2))] * (1 + vat), schedule=schedule, period=int(dat.get("KY", 1)), progress=dat.get("PCT", 0.0),
        vo_value=vo_value, vo_executed=vo_value * dat.get("VO1_PCT", 0.0), other_deductions=dat.get("L7", 0.0),
        section_e=SectionE(bonus=dat.get("E_THUONG", 0.0)), vat_rate=vat, paid_override=paid))
    out.update({f"L{n}": value for n, value in result.values.items()})
    return out


# ---------------------------------------------------------------- tiện ích
def _load_script(name: str) -> ModuleType:
    path = SKILL_ROOT / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"{name}_mau2_test", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _run_cli(script: str, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run([sys.executable, str(SKILL_ROOT / "scripts" / script), *args], capture_output=True, text=True, encoding="utf-8",
                          env=env, cwd=str(SKILL_ROOT), timeout=180, check=False)


@pytest.fixture(scope="module")
def sample() -> Project:
    return load_project("mau2")


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return build_workbook(load_project("mau2"), tmp_path_factory.mktemp("mau2") / "mau2.xlsx", default_logo_path())


def _scenarios() -> list[dict]:
    return json.loads((SKILL_ROOT / "du_an" / "mau2_kich_ban.json").read_text(encoding="utf-8"))["kich_ban"]


# ---------------------------------------------------------------- dữ liệu dự án mẫu 2: khác DA1 và mẫu 1 ở mọi chỗ lõi từng gắn cứng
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


def test_sample2_is_labelled_and_has_no_real_names(sample: Project) -> None:
    text = "\n".join(_strings(sample))
    assert "DỰ ÁN MẪU 2" in sample.name and "DỰ ÁN MẪU 2" in sample.unit_price.text.subtitle
    real = (*load_project("da1").confidential_names, "DA1", "DD-00-103", "Tân Mỹ")
    assert [w for w in real if w.lower() in text.lower()] == []


def test_every_unit_price_is_marked_assumed(sample: Project) -> None:
    statuses = {r.code: r.status for r in sample.unit_price.rows}
    assert {c for c, s in statuses.items() if s != STATUS_ASSUMED} == {"VAT_MAX"}  # chỉ ngưỡng quy ước, không phải đơn giá


def test_shape_differs_from_da1_and_mau_where_core_used_to_hardcode(sample: Project) -> None:
    assert sample.n_options == 2 and len(sample.options) == 2 and len(sample.quote_form.options) == 2  # không phải ba
    assert len(sample.mep_systems) == 5 and not OLD_CODES & {d.code for d in sample.mep_systems}  # năm hệ, không có mã P M F E nào
    assert sample.system_codes == ("CT", "TG", "CC", "DI", "DN") and sample.reference_number == 1  # gốc tính chênh không phải phương án cuối
    assert [o.sheet_name for o in sample.quote_form.options] == ["Phuong an 1", "Phuong an 2"]  # tên sheet báo giá do dự án đặt
    assert [s.code for s in sample.quote_form.sections] == list("ABCDE")  # năm mục, không có mục F
    assert len(sample.payment.schedule) == 3 and sample.area.tower_names == ("N",) and len(sample.area.floors) == 4
    assert [o.has_services for o in sample.options] == [False, True] and [bool(o.deductions) for o in sample.options] == [False, True]


def test_sample2_data_agrees_with_hand_numbers(sample: Project) -> None:
    by_block: dict[str, float] = {}
    for f in sample.area.floors:
        by_block[f.block] = by_block.get(f.block, 0) + f.total
        assert sum(f.sub_areas) in (0, f.total)
    assert by_block == HAND_AREA
    assert sum(f.sub_areas[0] for f in sample.area.floors if f.block == sample.area.podium_block) == HAND_TMDV_COMMERCE
    rows = {r.code: r.value for r in sample.unit_price.rows}
    assert {k: rows[k] for k in HAND_PRICES} == HAND_PRICES and rows["VAT"] == HAND_VAT
    assert rows["DT_CHOT"] == sum(HAND_AREA.values()) and rows["MEP_CHOT"] == sum(HAND_SYSTEMS.values())
    assert [(i + 1, s.kind, s.threshold, s.share) for i, s in enumerate(sample.payment.schedule)] == list(HAND_SCHEDULE)
    assert sum(s.share for s in sample.payment.schedule) == pytest.approx(1)


# ---------------------------------------------------------------- tổng tính tay
def test_hand_totals_are_the_documented_numbers() -> None:
    assert hand_totals(HAND_PRICES) == HAND_TOTALS
    assert HAND_TOTALS[1] == 1600 * (1000 + 500 + 3400)
    assert HAND_TOTALS[2] - HAND_TOTALS[1] == 1600 * 500 + 2_000_000 - (200_000 + 150_000) - 300 * 3400 * 0.5  # +800.000 +2.000.000 −350.000 −510.000


@pytest.mark.parametrize("scenario", _scenarios(), ids=lambda s: s["ten"][:40])
def test_scenario_numbers_equal_independent_hand_model(scenario: dict) -> None:
    model = hand_model(scenario["dat"])
    # LT_*: mốc ngày của LO_TRINH có mô hình tính tay riêng ở tests/test_roadmap_staffing.py, không thuộc mô hình tiền này
    numeric = {k: v for k, v in scenario["mong"].items() if isinstance(v, (int, float)) and not k.startswith("LT_")}
    unknown = [k for k in numeric if k not in model]
    assert unknown == [], f"mô hình tính tay chưa có ô {unknown}"
    wrong = {k: (v, model[k]) for k, v in numeric.items() if abs(v - model[k]) > TOLERANCE}
    assert wrong == {}, f"JSON khác số tính tay (JSON, tính tay): {wrong}"


def test_scenario_file_has_the_required_kinds() -> None:
    names = [s["ten"] for s in _scenarios()]
    assert len(names) >= 10 and len(set(names)) == len(names)
    assert sum("NHẬP SAI" in n for n in names) >= 2  # ít nhất hai ca cố ý sai
    default = next(s for s in _scenarios() if not s["dat"] and "TONG1" in s["mong"])
    assert {k: default["mong"][k] for k in ("TONG1", "TONG2")} == {"TONG1": 7_840_000, "TONG2": 9_780_000}
    assert any(s["dat"].get("KY") == 2 and s["dat"].get("PCT") for s in _scenarios())


def test_calibration_model_reproduces_hand_totals_with_five_systems(sample: Project) -> None:
    """Mô hình cân chỉnh đọc mã hệ và quy tắc phương án từ dự án: cũ chỉ cộng P M F E nên bỏ sót cả năm hệ này (hoặc raise 'Thiếu đơn giá P')."""
    from lp_baogia import calibration as cal

    cli = _load_script("can_chinh_gia")
    data, source = cli.load_quote_data("mau2")
    codes = cli.calibration_codes(data)
    assert source == "du_an/mau2.py" and data.mep_codes == ("CT", "TG", "CC", "DI", "DN") and codes == ("KT", "KC", *data.mep_codes)
    assert sorted(data.options) == [1, 2] and data.options[2] == cal.OptionRule(combine=True, vertical=True, deduct=True)
    assert data.options[1] == cal.OptionRule(combine=False, vertical=False, deduct=False)
    assert cal.totals_for(data, cal.expand_prices(data, codes, False), codes, False) == HAND_TOTALS
    assert cal.totals_for(data, cal.expand_prices(data, codes, True), codes, True) == HAND_TOTALS
    assert cli.input_from_raw(cli.trial_raw(data), codes, data.options).option in data.options


# ---------------------------------------------------------------- hình dạng đọc từ dự án = hình dạng đọc ngược từ file
def test_shape_of_project_equals_shape_read_back_from_the_workbook(built: Path, sample: Project) -> None:
    from_project = shape_of_project(sample)
    from_file = shape_of_workbook(openpyxl.load_workbook(built))
    assert from_project == from_file == ProjectShape(("Phuong an 1", "Phuong an 2"), ("DIEN_GIAI_OP1", "DIEN_GIAI_OP2"), ("CT", "TG", "CC", "DI", "DN"))
    assert from_file.problems() == [] and from_file.required_codes == ("KT", "KC", "CT", "TG", "CC", "DI", "DN")


def test_build_sheet_order_and_shapes(built: Path, sample: Project) -> None:
    wb = openpyxl.load_workbook(built)
    shape = shape_of_project(sample)
    assert tuple(wb.sheetnames) == sheet_order(shape.quote_sheets, shape.breakdown_sheets)
    assert wb.sheetnames[2:4] == ["Phuong an 1", "Phuong an 2"] and "Option 01" not in wb.sheetnames and "DIEN_GIAI_OP3" not in wb.sheetnames
    option = wb["Phuong an 1"]
    assert sum(1 for r in range(1, option.max_row + 1) if TECH_ROOM_MARK in str(option[f"B{r}"].value)) == HAND_TECH_ROOMS
    pay = wb["THANH_TOAN"]
    header = next(r for r in range(1, pay.max_row + 1) if pay[f"G{r}"].value == "Nội dung mốc thanh toán")
    total = next(r for r in range(header, pay.max_row + 1) if pay[f"G{r}"].value == SCHEDULE_TOTAL_LABEL)
    assert total - header - 1 == len(sample.payment.schedule) == 3
    assert [wb["DIEN_TICH"][f"H{r}"].value for r in range(5, 9)] == [f.total for f in sample.area.floors]


def test_option_count_reaches_every_sheet_that_used_to_assume_three(built: Path) -> None:
    wb = openpyxl.load_workbook(built)
    summary = wb["TONG_HOP"]
    assert [summary.cell(4, c).value.split("\n")[0] for c in (3, 4)] == ["Option 1", "Option 2"] and summary.cell(4, 5).value == "Ghi chú"  # cột phương án rồi cột Ghi chú
    texts = [str(c.value) for row in summary.iter_rows() for c in row if isinstance(c.value, str)]
    assert any(t == "Chênh so với Option 1 (đ)" for t in texts)  # phương án gốc là phương án 1 (reference_option), không phải "Option 3"
    pay = wb["THANH_TOAN"]
    assert pay["O2"].value == "Phương án ký hợp đồng (1 hoặc 2)" and pay["P2"].value == 2
    option_validation = next(dv for dv in pay.data_validations.dataValidation if "P2" in str(dv.sqref))
    assert option_validation.formula1 == '"1,2"' and "1 hoặc 2" in option_validation.error
    chooses = [c.value for row in pay.iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("=CHOOSE($P$2,'")]  # bỏ ô O4 (CHOOSE tiêu đề phương án)
    assert chooses and all("'Phuong an 1'!" in f and "'Phuong an 2'!" in f and "'Option" not in f for f in chooses)
    scope = wb["PHAM_VI"]
    assert [scope.cell(4, c).value for c in (6, 7)] == ["Option 1", "Option 2"] and scope.cell(4, 8).value is None


# ---------------------------------------------------------------- luật Excel đọc hình dạng từ file, không từ hằng
def test_excel_scope_rules_are_green_on_the_sample(built: Path) -> None:
    excel_rules = tuple(r.rule_id for r in RULES if r.scope == "excel")
    results = run_rules(CheckContext(built, SKILL_ROOT), only=excel_rules)
    assert [r.rule_id for r in results] == list(excel_rules)
    assert [(r.rule_id, r.measured, r.detail) for r in results if r.passed is not True] == []
    measured = {r.rule_id: r.measured for r in results}
    assert measured["S1"].startswith("tiêu đề đúng 18/18") and "mục SUBTOTAL 10/10" in measured["S1"]  # 2 sheet × 9 cột; 5 mục × 2 sheet
    assert measured["S2"].startswith("logo ở A1: 2/2")
    assert measured["S4"].startswith("ô nhập 8/8") and "16/16" in measured["S4"]  # KT, KC, 5 hệ, VAT; mỗi mã được 2 sheet báo giá trỏ về
    assert measured["S10"] == "nhãn đúng 5/5"  # cả năm hệ, kể cả hệ thứ năm mà luật cũ không biết


def test_s10_and_s4_see_the_fifth_system_not_only_the_first_four(built: Path, tmp_path: Path) -> None:
    wb = openpyxl.load_workbook(built)
    prices = wb["DON_GIA"]
    row = next(r for r in range(5, prices.max_row + 1) if prices[f"A{r}"].value == "DN")  # hệ thứ năm
    prices[f"F{row}"] = "Đã chốt"
    prices[f"C{row}"] = "=500"  # không còn là ô nhập số
    broken = tmp_path / "pha_dn.xlsx"
    wb.save(broken)
    by_rule = {r.rule_id: r for r in run_rules(CheckContext(broken, SKILL_ROOT), only=("S4", "S10"))}
    assert by_rule["S10"].passed is False and any("DN" in d for d in by_rule["S10"].detail)
    assert by_rule["S4"].passed is False and any("DN" in d for d in by_rule["S4"].detail)


def test_rule_without_a_target_returns_not_measured_not_red_or_green(built: Path, tmp_path: Path) -> None:
    """Dự án không khai hệ cơ điện nào thì S10 không có đối tượng: KHÔNG ĐO, không xanh giả, không đỏ giả. Sổ O_NHAP mất thì S4, S21 cũng KHÔNG ĐO."""
    wb = openpyxl.load_workbook(built)
    book = wb["O_NHAP"]
    for r in range(book.max_row, 4, -1):
        if book[f"A{r}"].value == "DON_GIA" and str(book[f"D{r}"].value).split(":")[0] in {"CT", "TG", "CC", "DI", "DN"}:
            book.delete_rows(r)
    no_systems = tmp_path / "khong_he.xlsx"
    wb.save(no_systems)
    by_rule = {r.rule_id: r for r in run_rules(CheckContext(no_systems, SKILL_ROOT), only=("S4", "S10", "S21"))}
    assert by_rule["S10"].passed is None and "KHÔNG ĐO" in by_rule["S10"].measured
    wb2 = openpyxl.load_workbook(built)
    del wb2["O_NHAP"]
    no_book = tmp_path / "khong_so.xlsx"
    wb2.save(no_book)
    by_rule = {r.rule_id: r for r in run_rules(CheckContext(no_book, SKILL_ROOT), only=("S4", "S21"))}
    assert by_rule["S4"].passed is None and by_rule["S21"].passed is None


def test_s1_notices_a_missing_option_sheet(built: Path, tmp_path: Path) -> None:
    wb = openpyxl.load_workbook(built)
    del wb["DIEN_GIAI_OP2"]  # số sheet báo giá (2) khác số sheet diễn giải (1): file tự mâu thuẫn
    path = tmp_path / "thieu_dien_giai.xlsx"
    wb.save(path)
    [result] = run_rules(CheckContext(path, SKILL_ROOT), only=("S1",))
    assert result.passed is False and any("2 sheet báo giá nhưng 1 sheet diễn giải" in d for d in result.detail)


def test_bad_input_plan_sets_the_scenario_to_the_last_option_and_watches_every_total(built: Path) -> None:
    from lp_baogia.bad_input import build_plan

    plan = build_plan(built)
    assert ("THANH_TOAN", "P2", 2) in plan.scenario and ("THANH_TOAN", "P2", 3) not in plan.scenario  # phương án cuối của dự án, không phải "3"
    assert len(plan.money) == 3 and plan.money[0].startswith("'Phuong an 1'!") and plan.money[1].startswith("'Phuong an 2'!")
    assert {p.cell for p in plan.probes if p.sheet == "DON_GIA" and p.label.startswith("DN:")}  # hệ thứ năm có phép thử sai riêng


# ---------------------------------------------------------------- dữ liệu dự án mâu thuẫn bị chặn từ đầu bằng thông báo rõ
def test_inconsistent_project_data_is_refused_with_a_message_naming_the_cause(sample: Project) -> None:
    with pytest.raises(ValueError, match="OPTIONS có 1 phương án nhưng QUOTE_FORM.options có 2"):
        replace(sample, options=sample.options[:1])
    with pytest.raises(ValueError, match=r"PAYMENT.default_option = 3 ngoài khoảng 1..2"):
        replace(sample, payment=replace(sample.payment, default_option=3))
    with pytest.raises(ValueError, match=r"SUMMARY.scope_rows dòng 1 có 3 ô, cần 4"):
        replace(sample, summary=replace(sample.summary, scope_rows=(("a", "b", "c"),) + sample.summary.scope_rows[1:]))
    with pytest.raises(ValueError, match=r"không cộng các dòng diễn giải \['B6'\]"):  # thêm hệ thứ 6 vào mep_systems mà quên dòng tổng hợp
        extra = Discipline("XX", "Hệ thứ sáu", "", "")
        replace(sample, mep_systems=(*sample.mep_systems, extra))
    with pytest.raises(ValueError, match="mã hệ cơ điện không khớp"):
        replace(sample, quote_form=replace(sample.quote_form, systems=sample.quote_form.systems[:-1]))
    with pytest.raises(ValueError, match=r"không hợp lệ: 1–31 ký tự"):  # tên sheet báo giá quá dài hay chứa ký tự Excel cấm
        replace(sample, quote_form=replace(sample.quote_form, options=(replace(sample.quote_form.options[0], sheet_name="x" * 32), sample.quote_form.options[1])))
    with pytest.raises(ValueError, match="trùng tên sheet cố định của lõi"):
        replace(sample, quote_form=replace(sample.quote_form, options=(replace(sample.quote_form.options[0], sheet_name="TONG_HOP"), sample.quote_form.options[1])))
    with pytest.raises(ValueError, match="bị lặp"):
        replace(sample, quote_form=replace(sample.quote_form, options=tuple(replace(o, sheet_name="Phuong an 1") for o in sample.quote_form.options)))


def test_missing_core_price_code_for_a_system_is_named(sample: Project, tmp_path: Path) -> None:
    up = sample.unit_price
    variant = replace(sample, unit_price=replace(up, rows=tuple(r for r in up.rows if r.code != "DN")))
    with pytest.raises(ValueError, match=r"thiếu mã đơn giá lõi đòi.*DN"):
        build_workbook(variant, tmp_path / "x.xlsx", default_logo_path())


# ---------------------------------------------------------------- bản gửi: sheet phương án theo dự án, không lộ chữ nội bộ
def test_client_edition_sheets_follow_the_project_and_raw_text_has_no_internal_words(built: Path, sample: Project) -> None:
    shape = shape_of_project(sample)
    keep = client_sheets(shape.quote_sheets)
    assert keep == ("Phuong an 1", "Phuong an 2", "PHAM_VI", "SO_SANH", "DIEU_KIEN", "CAU_HOI")
    hidden = hidden_sheet_names(shape.quote_sheets, shape.breakdown_sheets)
    assert "DIEN_GIAI_OP1" in hidden and "DIEN_GIAI_OP2" in hidden and "Phuong an 1" not in hidden and "TONG_HOP" in hidden
    wb = openpyxl.load_workbook(built)
    words = (*INTERNAL_WORDS, *sample.confidential_names, *hidden)
    leaks = []
    for name in keep:
        for row in wb[name].iter_rows(max_col=9):
            for c in row:
                if isinstance(c.value, str) and not c.value.startswith("="):
                    text = rewrite_text(c.value, sample.client_rewrites)
                    if text and name == "CAU_HOI" and c.column_letter in "DE":
                        continue  # hai cột phân tích nội bộ bị xoá nguyên cột ở bản gửi
                    leaks += [f"{name}!{c.coordinate}: {w}" for w in words if text and w.lower() in text.lower()]
    assert leaks == [], leaks[:5]
    probe = openpyxl.Workbook()
    probe.active.title = "Phuong an 1"
    probe.active["A1"] = "xem sheet DIEN_GIAI_OP2"
    assert any("DIEN_GIAI_OP2" in b for b in find_blockers(probe, (), hidden))  # tên sheet diễn giải của dự án bị coi là chữ nội bộ


# ---------------------------------------------------------------- lệnh có --phuong-an nhận đúng dải phương án của dự án
def test_option_range_comes_from_the_project(tmp_path: Path) -> None:
    out = tmp_path / "ra"
    refused = _run_cli("xep_lich.py", "--du-an", "mau2", "--phuong-an", "3", "--thu", "--ra", str(out))
    assert refused.returncode == 2 and "có 2 phương án (1..2)" in refused.stdout and "--phuong-an 3" in refused.stdout and not out.exists()
    for bad in ("0", "-1", "9"):
        assert _run_cli("xep_lich.py", "--du-an", "mau2", "--phuong-an", bad, "--thu", "--ra", str(out)).returncode == 2
    plan = _run_cli("chay_workflow.py", "--du-an", "mau2", "--ra", str(tmp_path / "run"), "--phuong-an", "3", "--ke-hoach")
    assert plan.returncode == 64 and "có 2 phương án (1..2)" in plan.stderr and not (tmp_path / "run").exists()
    ok = _run_cli("chay_workflow.py", "--du-an", "mau2", "--ra", str(tmp_path / "run"), "--phuong-an", "2", "--ke-hoach")
    assert ok.returncode in (0, 2) and "| lich |" in ok.stdout  # 2 = bước quet bị chặn vì không có --ho-so


def test_xep_lich_plan_has_the_five_systems_and_services_only_in_option_two() -> None:
    xep_lich = _load_script("xep_lich")
    plan = xep_lich.load_plan("mau2")
    assert plan.mep == ("CT", "TG", "CC", "DI", "DN") and plan.construction == ("KT", "KC") and plan.n_options == 2 and plan.service_options == frozenset({2})
    assert plan.riser_options == frozenset({2}) and plan.has_riser(2) and not plan.has_riser(1)  # has_riser không khai thì theo has_services
    assert xep_lich.required_codes(1, plan) == ["KT", "KC", "CT", "TG", "CC", "DI", "DN"]
    assert xep_lich.required_codes(2, plan) == ["KT", "KC", "CT", "TG", "CC", "DI", "DN", "XD"]
    raw = xep_lich.trial_raw(plan)
    assert set(raw["so_nguoi"]) >= set(xep_lich.required_codes(2, plan)) and xep_lich.missing_fields(raw, 2, plan) == []
    staffing = xep_lich.staffing_from_raw(raw, 2, plan)
    floors, towers, _source = xep_lich.load_floors("mau2")
    zones = xep_lich.zones_from_floors(floors, staffing.repeat_factor)
    one = xep_lich.build_problem(zones, xep_lich.staffing_from_raw(raw, 1, plan), 1, towers, plan)
    two = xep_lich.build_problem(zones, staffing, 2, towers, plan)
    assert len(zones) == 3 and len(one.tasks) == 3 * 7  # 3 khu vực × (KT, KC, 5 hệ), không XD, không trục đứng
    assert len(two.tasks) == 3 * 8 + 1  # thêm XD mỗi khu vực và một gói trục đứng cho tháp N
    assert any(t.discipline == "DN" for t in one.tasks)  # hệ thứ năm được xếp lịch


def test_xep_lich_cli_runs_both_options_on_trial_numbers(tmp_path: Path) -> None:
    for option in ("1", "2"):
        out = tmp_path / f"lich{option}"
        r = _run_cli("xep_lich.py", "--du-an", "mau2", "--phuong-an", option, "--thu", "--gioi-han-giay", "10", "--ra", str(out))
        assert r.returncode == 0, r.stdout + r.stderr
        report = json.loads((out / "lich.json").read_text(encoding="utf-8"))
        assert report["phuong_an"] == int(option) and report["kiem_doc_lap"]["dat"] is True and report["nhan"].startswith("SỐ THỬ")
        assert {g["bo_mon"] for g in report["goi"]} >= {"KT", "KC", "CT", "TG", "CC", "DI", "DN"}


# ---------------------------------------------------------------- biến thể của dự án mẫu (không thêm tệp vào du_an/): 2 hoặc 4 phương án; 3, 4, 5 hệ; mã hệ khác hẳn
def _variants(base: Project) -> dict[str, Project]:
    """Biến thể dựng bằng dataclasses.replace từ dự án mẫu `mau` (3 phương án, 4 hệ P M F E)."""
    up = base.unit_price
    o1, o2, o3 = base.options
    q1, q2, q3 = base.quote_form.options
    out: dict[str, Project] = {}
    no_g = tuple(r for r in base.summary.rows if not any(c.startswith("G") for c in r.item_codes))
    out["2 phương án"] = replace(
        base, options=(o1, replace(o3, sheet_name="DIEN_GIAI_OP2")), quote_form=replace(base.quote_form, options=(q1, q3), ratio_option=0),
        summary=replace(base.summary, rows=no_g, scope_rows=tuple((r[0], r[1], r[3], r[4]) for r in base.summary.scope_rows)),
        scope=replace(base.scope, texts_by_kind={k: (v[0], v[2]) for k, v in base.scope.texts_by_kind.items()}, riser_row=(*base.scope.riser_row[:3], base.scope.riser_row[4])),
        payment=replace(base.payment, default_option=2))
    out["4 phương án"] = replace(
        base, options=(o1, o2, o3, replace(o3, sheet_name="DIEN_GIAI_OP4")), quote_form=replace(base.quote_form, options=(q1, q2, q3, replace(q3, short_name="Bản sao"))),
        summary=replace(base.summary, scope_rows=tuple((*r[:4], r[3], r[4]) for r in base.summary.scope_rows)),
        scope=replace(base.scope, texts_by_kind={k: (*v, v[2]) for k, v in base.scope.texts_by_kind.items()}, riser_row=(*base.scope.riser_row, base.scope.riser_row[4])))
    plain = replace(base.roadmap, staffing=(), rows=tuple(replace(r, staffing_codes=()) for r in base.roadmap.rows))
    five = [*up.rows[:6], UnitPriceRow("L", "MEP – Điện nhẹ (ELV)", 1000, "đ/m² sàn", "DỰ ÁN MẪU — số minh hoạ.", STATUS_ASSUMED), *up.rows[6:]]
    five = [replace(r, value="=SUM(C7:C11)") if r.code == "MEP" else (replace(r, value=11000) if r.code == "MEP_CHOT" else r) for r in five]
    out["5 hệ"] = replace(
        base, unit_price=replace(up, rows=tuple(five)), mep_systems=(*base.mep_systems, Discipline("L", "Điện nhẹ (ELV)", "Thiết bị điện nhẹ.", "Hồ sơ minh hoạ.")),
        quote_form=replace(base.quote_form, systems=(*base.quote_form.systems, ("L", "Layout - ELV modeling"))),
        area_detail=replace(base.area_detail, system_columns=(*base.area_detail.system_columns, ("L", "Điện nhẹ (đ)"))),
        summary=replace(base.summary, rows=tuple(replace(r, item_codes=(*r.item_codes, "B5")) if r.item_codes[:1] == ("B1",) else r for r in base.summary.rows)),
        roadmap=plain)
    rows3 = [r for r in up.rows if r.code != "F"]
    rows3 = [replace(r, value="=SUM(C7:C9)") if r.code == "MEP" else (replace(r, value=8000) if r.code == "MEP_CHOT" else r) for r in rows3]
    out["3 hệ"] = replace(
        base, unit_price=replace(up, rows=tuple(rows3)), mep_systems=tuple(d for d in base.mep_systems if d.code != "F"),
        quote_form=replace(base.quote_form, systems=tuple(s for s in base.quote_form.systems if s[0] != "F")),
        area_detail=replace(base.area_detail, system_columns=tuple(c for c in base.area_detail.system_columns if c[0] != "F")),
        summary=replace(base.summary, rows=tuple(replace(r, item_codes=("B1", "B2", "B3")) if r.item_codes[:1] == ("B1",) else r for r in base.summary.rows)),
        roadmap=plain)
    ren = {"P": "CTN", "M": "DHKK", "F": "CC", "E": "DIEN"}
    out["mã hệ khác hẳn"] = replace(
        base, unit_price=replace(up, rows=tuple(replace(r, code=ren[r.code]) if r.code in ren else r for r in up.rows)),
        mep_systems=tuple(replace(d, code=ren[d.code]) for d in base.mep_systems),
        quote_form=replace(base.quote_form, systems=tuple((ren[c], label) for c, label in base.quote_form.systems)),
        area_detail=replace(base.area_detail, system_columns=tuple((ren.get(c, c), label) for c, label in base.area_detail.system_columns)), roadmap=plain)
    return out


@pytest.mark.parametrize("name", ["2 phương án", "4 phương án", "5 hệ", "3 hệ", "mã hệ khác hẳn"])
def test_variants_of_the_first_sample_build_and_pass_every_excel_rule(name: str, tmp_path: Path) -> None:
    variant = _variants(load_project("mau"))[name]
    path = build_workbook(variant, tmp_path / "v.xlsx", default_logo_path())
    shape = shape_of_project(variant)
    assert shape == shape_of_workbook(openpyxl.load_workbook(path))  # hai cách đọc hình dạng cho cùng một kết quả
    excel_rules = tuple(r.rule_id for r in RULES if r.scope == "excel")
    results = run_rules(CheckContext(path, SKILL_ROOT), only=excel_rules)
    assert [(r.rule_id, r.measured, r.detail) for r in results if r.passed is not True] == []


def test_four_options_show_four_columns_on_the_summary_and_none_is_dropped(tmp_path: Path) -> None:
    """V2: bản cũ chỉ ghi 3 cột 'CDE' nên phương án thứ tư bị đè bởi cột Ghi chú mà không cổng nào báo."""
    path = build_workbook(_variants(load_project("mau"))["4 phương án"], tmp_path / "v4.xlsx", default_logo_path())
    summary = openpyxl.load_workbook(path)["TONG_HOP"]
    assert [str(summary.cell(4, c).value).split("\n")[0] for c in range(3, 8)] == ["Option 1", "Option 2", "Option 3", "Option 4", "Ghi chú"]
    assert str(summary["F5"].value).startswith("=SUMIF(DIEN_GIAI_OP4!") and str(summary["G5"].value).startswith("=TEXT(")


# ---------------------------------------------------------------- Excel thật (chỉ khi LP_TEST_EXCEL=1)
@pytest.mark.skipif(os.environ.get("LP_TEST_EXCEL") != "1", reason="đặt LP_TEST_EXCEL=1 để chạy các kịch bản trên Excel thật (mở một phiên Excel riêng)")
def test_scenarios_on_real_excel(built: Path) -> None:
    pytest.importorskip("win32com.client")
    script = _load_script("kiem_kich_ban")
    results = script.run(built.resolve(), _scenarios())
    assert [(name, bad) for name, bad in results if bad] == []


def test_kich_ban_name_map_follows_the_sample_not_da1(built: Path) -> None:
    names = _load_script("kiem_kich_ban").name_map(built)
    assert "DOT3_TY_LE" in names and "DOT4_TY_LE" not in names  # lịch 3 đợt
    assert "DT_TANG4" in names and "DT_TANG5" not in names  # 4 tầng
    assert names["TONG1"][0] == "Phuong an 1" and names["TONG2"][0] == "Phuong an 2" and "TONG3" not in names and "GOMVAT3" not in names
    assert {"CT", "TG", "CC", "DI", "DN"} <= set(names) and not OLD_CODES & set(names)
    assert "LT_NANG_SUAT_DN" in names and "LT_SO_NGUOI_XD" in names
