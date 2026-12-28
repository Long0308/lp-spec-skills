# -*- coding: utf-8 -*-
"""MILP cân giá ra Excel: giá riêng của khối đi cùng giá chung, số chốt đổi theo, bản đề xuất ghi rõ chưa chốt."""
from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from lp_baogia import calibration as cal
from lp_baogia import default_logo_path, load_project
from lp_baogia.builder import EXCEL_FORMULA_MAX, build_context, check_formula_lengths

from lp_baogia.price_proposal import PROPOSED_STATUS, apply_prices, price_changes
from lp_baogia.project import Project

CODES = ("KT", "KC", "P", "M", "F", "E")


@pytest.fixture(scope="module")
def project() -> Project:
    return load_project("da1")


@pytest.fixture(scope="module")
def data(project: Project) -> cal.QuoteData:
    area = project.area
    blocks = tuple(cal.BlockArea(b.name, sum(f.total for f in area.floors if f.block == b.name), sum(f.sub_areas[0] for f in area.floors if f.block == b.name),
                                 len({f.mep_plan for f in area.floors if f.block == b.name})) for b in area.blocks)
    prices = {r.code: float(r.value) for r in project.unit_price.rows if not isinstance(r.value, str)}
    rules = {k: cal.OptionRule(o.has_services, o.includes_riser, bool(o.deductions), o.block_scope, tuple(o.package_quantities.items()), o.services_by_ratio) for k, o in enumerate(project.options, 1)}
    return cal.QuoteData(blocks, prices, area.podium_block, area.tower_block, project.system_codes, rules, **cal.own_price_fields(project))


def test_tied_own_prices_enter_the_coefficients(data: cal.QuoteData) -> None:
    """Hầm 16.350 m² đang bằng giá chung nên thuộc hệ số của P; phòng kỹ thuật hầm và mái +30 % (16.584 m²).
    Hằng số = gói 2 license + bản vẽ combine trên hầm và mái (CB không phải biến; 25/12/2026 cả ba phương án có bản vẽ combine), không có trục đứng."""
    free = cal.linear_total(data, 1, CODES)
    tied = cal.linear_total(data, 1, CODES, tie_own=True)
    assert free.coef["P"] == pytest.approx(234 * 1.3) and tied.coef["P"] == pytest.approx(16584 * 1.3)
    assert tied.constant == pytest.approx(340_000_000 + 16584 * 4500 * 1.3)
    now = cal.expand_prices(data, CODES, False)
    assert cal.totals_for(data, now, CODES) == cal.totals_for(data, now, CODES, tie_own=True)


def test_own_price_that_differs_stays_constant_unless_by_block(data: cal.QuoteData) -> None:
    other = dataclasses.replace(data, prices={**data.prices, "P_HAM": 9000.0})
    assert cal.linear_total(other, 1, CODES, tie_own=True).coef["P"] == pytest.approx(234 * 1.3)
    by_block = cal.expand_prices(other, CODES, True, tie_own=True)
    assert by_block["P|Tầng hầm"] == 9000 and by_block["P|Mái"] == 7500
    assert cal.totals_for(other, by_block, CODES, True, tie_own=True) == cal.totals_for(other, cal.expand_prices(other, CODES, False), CODES)


def test_changes_carry_own_prices_and_locks(project: Project) -> None:
    changes = price_changes(project, {"KT": 4000, "KC": 1500, "P": 7700, "M": 7500, "F": 5000, "E": 5000})
    assert changes == {"P": 7700, "P_HAM": 7700, "MEP_CHOT": 25200, "MEP_HAM_CHOT": 25200}


def test_by_block_prices_go_to_the_block_row_or_are_refused(project: Project) -> None:
    flat = {f"P|{b.name}": 7500 for b in project.area.blocks}
    assert price_changes(project, {**flat, "P|Tầng hầm": 9000}) == {"P_HAM": 9000, "MEP_HAM_CHOT": 26500}
    with pytest.raises(ValueError, match="khác nhau giữa các khối dùng chung một dòng"):
        price_changes(project, {**flat, "P|Mái": 8000})


def test_proposal_is_labelled_and_leaves_the_project_untouched(project: Project) -> None:
    before = {r.code: r.value for r in project.unit_price.rows}
    out = apply_prices(project, {"P": 7700}, "SỐ THỬ")
    row = next(r for r in out.unit_price.rows if r.code == "P")
    assert row.value == 7700 and row.status == PROPOSED_STATUS and "7.500 → 7.700, chưa chốt" in row.source
    assert out.summary.text.subtitle.startswith("BẢN ĐỀ XUẤT CÂN CHỈNH GIÁ, CHƯA CHỐT — SỐ THỬ")
    assert out.quote_form.heading.startswith(project.quote_form.heading) and out.quote_form.heading.endswith("CHƯA CHỐT — SỐ THỬ")
    assert {r.code: r.value for r in project.unit_price.rows} == before


def test_builder_refuses_a_formula_excel_cannot_open(project: Project) -> None:
    wb = build_context(project, Path(default_logo_path())).wb
    check_formula_lengths(wb)
    wb["TONG_HOP"]["B99"] = "=" + "+".join(["1"] * EXCEL_FORMULA_MAX)
    with pytest.raises(ValueError, match=r"TONG_HOP!B99 \(\d+ ký tự\)"):
        check_formula_lengths(wb)
