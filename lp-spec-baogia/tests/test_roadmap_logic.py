# -*- coding: utf-8 -*-
"""Lõi tính lộ trình (hàm thuần) so với phép tính tay trên lịch thật và một mô hình đối chứng chạy từng ngày.

Mọi mốc ngày dưới đây tính tay từ lịch thật (thứ trong tuần kiểm lại bằng datetime ở test_calendar_premises).
Bản JavaScript có bộ ca tính tay y hệt ở web/core/bao-gia-roadmap.test.js."""
from __future__ import annotations

import dataclasses
import math
import random
from datetime import date, timedelta

import pytest

from lp_baogia.roadmap_logic import (
    KIND_AREA,
    KIND_PACKAGE,
    MAX_DAYS,
    Labor,
    RoadmapInput,
    RoadmapStep,
    add_workdays,
    ceil_robust,
    compute_roadmap,
    roadmap_input_from_dict,
    roadmap_result_to_dict,
)


def run(start: str | None, steps: tuple[RoadmapStep, ...], holidays: tuple[str, ...] = (), labor: dict[str, Labor] | None = None,
        vertical: object = None):
    return compute_roadmap(RoadmapInput(start_date=start, holidays=holidays, steps=steps, labor=labor or {}, vertical_days_per_package=vertical))


def manual(days: object, predecessor: object = None) -> RoadmapStep:
    return RoadmapStep(manual_days=days, predecessor=predecessor)


def ends(result) -> list[str | None]:
    return [s.end for s in result.steps]


def codes(result) -> list[str]:
    return [e.code for e in result.errors]


# ---------------------------------------------------------------- tiền đề lịch của các ca tính tay
def test_calendar_premises() -> None:
    """Thứ trong tuần dùng ở các ca tính tay là thật (0 = thứ hai … 4 = thứ sáu, 5 = thứ bảy)."""
    facts = {
        (2026, 12, 25): 4, (2026, 12, 26): 5, (2026, 12, 28): 0, (2026, 12, 30): 2, (2027, 1, 1): 4,
        (2028, 2, 25): 4, (2028, 2, 28): 0, (2028, 2, 29): 1, (2027, 2, 26): 4,
        (2027, 2, 3): 2, (2027, 2, 4): 3, (2027, 2, 8): 0, (2027, 2, 12): 4, (2027, 2, 15): 0,
        (2027, 3, 1): 0, (2027, 3, 4): 3, (2027, 3, 26): 4,
    }
    for (y, m, d), weekday in facts.items():
        assert date(y, m, d).weekday() == weekday, (y, m, d)


# ---------------------------------------------------------------- d) ca tính tay bằng lịch thật
def test_hand_friday_three_days_ends_tuesday() -> None:
    # Bắt đầu thứ sáu 25/12/2026. Ngày 1 = thứ sáu 25, ngày 2 = thứ hai 28 (bỏ thứ bảy 26, chủ nhật 27), ngày 3 = thứ ba 29.
    r = run("2026-12-25", (manual(3),))
    assert (r.steps[0].start, r.steps[0].end) == ("2026-12-25", "2026-12-29")
    assert r.finish_date == "2026-12-29"
    assert (date(2026, 12, 29).weekday()) == 1  # thứ ba


def test_hand_holiday_in_the_middle_pushes_the_end() -> None:
    # Bắt đầu thứ hai 28/12/2026, 5 ngày, nghỉ thứ tư 30/12: ngày 1 = T2 28, 2 = T3 29, (T4 30 nghỉ), 3 = T5 31,
    # 4 = T6 01/01/2027, (T7, CN), 5 = T2 04/01/2027.
    assert run("2026-12-28", (manual(5),), ("2026-12-30",)).steps[0].end == "2027-01-04"
    # không có ngày nghỉ: ngày 3 = T4 30, 4 = T5 31, 5 = T6 01/01/2027
    assert run("2026-12-28", (manual(5),)).steps[0].end == "2027-01-01"


def test_hand_start_on_saturday_follows_the_excel_formula() -> None:
    # Công thức ô I của LO_TRINH chỉ lấy ô ngày bắt đầu, nên bước đầu bắt đầu đúng thứ bảy 26/12/2026.
    # Ô J = WORKDAY(thứ bảy, số ngày − 1): WORKDAY(ngày, 0) trả chính ngày đó (1 ngày: kết thúc thứ bảy);
    # 2 ngày: WORKDAY(T7, 1) = T2 28; 3 ngày: WORKDAY(T7, 2) = T3 29.
    assert run("2026-12-26", (manual(1),)).steps[0].end == "2026-12-26"
    assert run("2026-12-26", (manual(2),)).steps[0].end == "2026-12-28"
    assert run("2026-12-26", (manual(3),)).steps[0].end == "2026-12-29"
    # bước sau bước 1 ngày bắt đầu ở ngày làm việc kế tiếp sau thứ bảy 26: thứ hai 28
    chain = run("2026-12-26", (manual(1), manual(1, 1)))
    assert [(s.start, s.end) for s in chain.steps] == [("2026-12-26", "2026-12-26"), ("2026-12-28", "2026-12-28")]


def test_hand_leap_day_29_february_2028() -> None:
    # 2028 nhuận. Bắt đầu thứ sáu 25/02/2028, 3 ngày: T6 25, T2 28, T3 29/02 (có thật) → kết thúc 29/02/2028.
    assert run("2028-02-25", (manual(3),)).steps[0].end == "2028-02-29"
    # 4 ngày: ngày 4 = T4 01/03/2028
    assert run("2028-02-25", (manual(4),)).steps[0].end == "2028-03-01"
    # đối chứng năm thường 2027 (không có 29/02): T6 26/02, T2 01/03, T3 02/03 → 02/03/2027
    assert run("2027-02-26", (manual(3),)).steps[0].end == "2027-03-02"
    # 29/02 chỉ hợp lệ ở năm nhuận
    assert codes(run("2027-02-29", (manual(1),))) == ["START_DATE_INVALID"]
    assert codes(run("2028-02-29", (manual(1),))) == []


def test_hand_tet_five_consecutive_days_including_weekend() -> None:
    # Nghỉ 5 ngày lịch liền: T6 05/02 đến T3 09/02/2027 (có cả T7 06, CN 07). Bắt đầu thứ tư 03/02, 4 ngày:
    # ngày 1 = T4 03, 2 = T5 04, (T6 05 nghỉ, T7, CN, T2 08 nghỉ, T3 09 nghỉ), 3 = T4 10, 4 = T5 11/02/2027.
    tet = ("2027-02-05", "2027-02-06", "2027-02-07", "2027-02-08", "2027-02-09")
    r = run("2027-02-03", (manual(4), manual(1, 1)), tet)
    assert r.steps[0].end == "2027-02-11"
    assert r.steps[1].start == "2027-02-12"  # ngày làm việc kế tiếp sau T5 11 là T6 12


def test_hand_tet_five_weekdays_in_a_row() -> None:
    # Nghỉ T2 08 đến T6 12/02/2027 (5 ngày làm việc liền). Bắt đầu thứ năm 04/02, 4 ngày:
    # ngày 1 = T5 04, 2 = T6 05, (T7, CN, rồi cả tuần 08–12 nghỉ), 3 = T2 15, 4 = T3 16/02/2027.
    week = ("2027-02-08", "2027-02-09", "2027-02-10", "2027-02-11", "2027-02-12")
    assert run("2027-02-04", (manual(4),), week).steps[0].end == "2027-02-16"
    # không nghỉ: ngày 3 = T2 08, 4 = T3 09
    assert run("2027-02-04", (manual(4),)).steps[0].end == "2027-02-09"


def test_hand_chain_of_three_steps() -> None:
    # Bắt đầu T5 04/03/2027. Bước 1 (3 ngày): T5 04, T6 05, T2 08 → kết thúc T2 08/03.
    # Bước 2 (2 ngày, sau bước 1): bắt đầu T3 09, ngày 2 = T4 10 → kết thúc 10/03.
    # Bước 3 (4 ngày, sau bước 2): bắt đầu T5 11, T6 12, T2 15, T3 16 → kết thúc T3 16/03.
    r = run("2027-03-04", (manual(3), manual(2, 1), manual(4, 2)))
    assert [(s.start, s.end) for s in r.steps] == [("2027-03-04", "2027-03-08"), ("2027-03-09", "2027-03-10"), ("2027-03-11", "2027-03-16")]
    assert r.finish_date == "2027-03-16"
    assert r.total_days == 3 + 2 + 4
    assert r.span_calendar_days == 13  # 04/03 đến 16/03 gồm hai đầu


def test_hand_branches() -> None:
    # Bắt đầu T2 01/03/2027. Bước 1 (2 ngày): T2 01, T3 02 → kết thúc 02/03.
    # Bước 2 (3 ngày, sau 1): bắt đầu T4 03 → T4 03, T5 04, T6 05 → kết thúc 05/03.
    # Bước 3 (5 ngày, sau 1): bắt đầu T4 03 → 03, 04, 05, T2 08, T3 09 → kết thúc 09/03.
    # Bước 4 (1 ngày, sau 2): bắt đầu ngày làm việc sau T6 05 = T2 08 → kết thúc 08/03.
    r = run("2027-03-01", (manual(2), manual(3, 1), manual(5, 1), manual(1, 2)))
    assert [(s.start, s.end) for s in r.steps] == [
        ("2027-03-01", "2027-03-02"), ("2027-03-03", "2027-03-05"), ("2027-03-03", "2027-03-09"), ("2027-03-08", "2027-03-08")]
    assert r.finish_date == "2027-03-09"  # nhánh dài nhất, không phải bước cuối
    assert r.total_days == 11 and r.span_calendar_days == 9


def test_hand_forward_reference_is_allowed() -> None:
    # Bước 1 đứng sau bước 2 (số thứ tự lớn hơn) như INDEX trong Excel: bước 2 bắt đầu 01/03 (3 ngày: T2, T3, T4 → 03/03),
    # bước 1 bắt đầu T5 04/03 (2 ngày: T5 04, T6 05).
    r = run("2027-03-01", (manual(2, 2), manual(3)))
    assert [(s.start, s.end) for s in r.steps] == [("2027-03-04", "2027-03-05"), ("2027-03-01", "2027-03-03")]


# ---------------------------------------------------------------- số ngày từ nhân lực
LABOR = {
    "arch": Labor(productivity=100, people=3),
    "struct": Labor(productivity=80, people=2),
    "vert": Labor(productivity=None, people=3),
}


def area_step(quantity: object, *disciplines: str, manual_days: object = None, predecessor: object = None) -> RoadmapStep:
    return RoadmapStep(quantity=quantity, quantity_kind=KIND_AREA, disciplines=tuple(disciplines), manual_days=manual_days, predecessor=predecessor)


def test_area_days_from_labor() -> None:
    # 6000 / (100 × 3) = 20 ngày; từ T2 01/03/2027, 20 ngày làm việc = đúng 4 tuần, ngày 20 = T6 26/03/2027
    r = run("2027-03-01", (area_step(6000, "arch"),), labor=LABOR)
    s = r.steps[0]
    assert (s.days_from_labor, s.days_effective, s.days_source, s.end) == (20, 20, "computed", "2027-03-26")


def test_parallel_disciplines_take_the_largest() -> None:
    # arch: 6000 / (100 × 3) = 20; struct: 6000 / (80 × 2) = 37,5 → 38; song song nên lấy 38
    # 38 ngày làm việc từ T2 01/03: 7 tuần đủ (35 ngày) đến T6 16/04, rồi T2 19, T3 20, T4 21/04 → 21/04/2027
    r = run("2027-03-01", (area_step(6000, "arch", "struct"),), labor=LABOR)
    assert (r.steps[0].days_from_labor, r.steps[0].end) == (38, "2027-04-21")


def test_vertical_package_days() -> None:
    # 12 gói × 2,5 ngày công / 3 người = 10 ngày; 4 người: 30 / 4 = 7,5 → 8 ngày
    pkg = RoadmapStep(quantity=12, quantity_kind=KIND_PACKAGE, disciplines=("vert",))
    assert run("2027-03-01", (pkg,), labor=LABOR, vertical=2.5).steps[0].days_from_labor == 10
    four = {"vert": Labor(productivity=None, people=4)}
    assert run("2027-03-01", (pkg,), labor=four, vertical=2.5).steps[0].days_from_labor == 8


def test_ceil_is_robust_to_floating_point_noise() -> None:
    assert 6000 / (100 * 3) == 20.0 and ceil_robust(6000 / (100 * 3)) == 20
    # 21 / 0,7 = 30,000000000000004 trong dấu phẩy động: phép chia thô ra 31, đúng phải là 30
    assert 21 / (0.7 * 1) > 30
    assert ceil_robust(21 / (0.7 * 1)) == 30
    r = run("2027-03-01", (area_step(21, "x"),), labor={"x": Labor(0.7, 1)})
    assert r.steps[0].days_from_labor == 30
    # 9 / (0,3 × 3) = 10,000000000000002 → 10; đúng số lẻ thật thì vẫn lên: 6001 / 300 = 20,003 → 21
    assert run("2027-03-01", (area_step(9, "x"),), labor={"x": Labor(0.3, 3)}).steps[0].days_from_labor == 10
    assert run("2027-03-01", (area_step(6001, "arch"),), labor=LABOR).steps[0].days_from_labor == 21
    # vượt số nguyên một lượng thật thì vẫn lên; chỉ nhiễu dưới nửa đơn vị ở chữ số thập phân thứ 9 (ROUND(x, 9)) mới coi là số nguyên
    assert ceil_robust(0) == 0 and ceil_robust(0.0000001) == 1 and ceil_robust(7.0000000000001) == 7 and ceil_robust(7.00001) == 8
    # ranh giới đúng như ROUNDUP(ROUND(x, 9), 0): dư 4e-10 (làm tròn 9 chữ số về 20) còn 6e-10 (thành 20,000000001) thì lên 21
    assert ceil_robust(20.0000000004) == 20 and ceil_robust(20.0000000006) == 21
    assert ceil_robust(1e300) == math.ceil(1e300)  # không tràn khi x quá lớn


def test_missing_number_gives_blank_not_zero() -> None:
    steps = (
        area_step(None, "arch"),  # không có khối lượng
        area_step(500, "arch", "ghost"),  # bộ môn không có trong bảng nhân lực
        area_step(500, "vert"),  # thiếu năng suất
        area_step(500),  # không có bộ môn
        RoadmapStep(quantity=3, quantity_kind=KIND_PACKAGE, disciplines=("arch",)),  # thiếu ngày công trục đứng
    )
    r = run("2027-03-01", steps, labor=LABOR)
    assert [s.days_from_labor for s in r.steps] == [None] * 5
    assert [s.days_source for s in r.steps] == ["missing"] * 5
    assert [s.end for s in r.steps] == [None] * 5
    assert r.total_days is None and r.finish_date is None
    assert r.errors == ()  # thiếu số không phải lỗi nhập sai


def test_manual_days_override_the_computed_ones_and_both_are_reported() -> None:
    r = run("2027-03-01", (area_step(6000, "arch", manual_days=5),), labor=LABOR)
    s = r.steps[0]
    assert (s.days_from_labor, s.days_effective, s.days_source, s.end) == (20, 5, "manual", "2027-03-05")


def test_missing_step_blocks_every_successor_dates_but_not_its_own_start() -> None:
    # bước 2 không có số ngày: nó vẫn có ngày bắt đầu (như ô I của Excel), không có ngày kết thúc; bước 3 sau nó không có ngày
    r = run("2027-03-01", (manual(2), RoadmapStep(predecessor=1), manual(3, 2)))
    assert [(s.start, s.end) for s in r.steps] == [("2027-03-01", "2027-03-02"), ("2027-03-03", None), (None, None)]
    assert r.finish_date == "2027-03-02"


def test_blank_start_date_gives_no_dates() -> None:
    r = run(None, (manual(2),))
    assert (r.steps[0].start, r.steps[0].end, r.finish_date, r.span_calendar_days) == (None, None, None, None)
    assert r.steps[0].days_effective == 2 and r.total_days == 2 and r.errors == ()


# ---------------------------------------------------------------- b) lỗi đầu vào: trả danh sách, không ném, không tự sửa
@pytest.mark.parametrize("bad", [2.5, 0, -3, "abc", True, MAX_DAYS + 1, float("nan"), float("inf"), []])
def test_bad_manual_days_report_and_leave_the_step_without_days(bad: object) -> None:
    r = run("2027-03-01", (RoadmapStep(quantity=6000, quantity_kind=KIND_AREA, disciplines=("arch",), manual_days=bad), manual(2, 1)), labor=LABOR)
    assert codes(r) == ["MANUAL_DAYS_INVALID"]
    assert r.errors[0].field == "steps[0].manualDays" and r.errors[0].step == 1
    # không lặng lẽ lùi về số tính (20): bước không có số ngày, bước sau không có ngày
    assert r.steps[0].days_effective is None and r.steps[0].days_source == "missing" and r.steps[0].end is None
    assert r.steps[0].days_from_labor == 20
    assert r.steps[1].start is None


def test_good_manual_days_forms_are_accepted() -> None:
    for good in (3, 3.0, "3", " 3 ", "3.0"):
        assert run("2027-03-01", (manual(good),)).steps[0].days_effective == 3
    assert run("2027-03-01", (manual(" "),)).steps[0].days_source == "missing"  # chuỗi trắng là trống, không phải lỗi


@pytest.mark.parametrize("pred,expect", [(9, "PREDECESSOR_MISSING"), (0, "PREDECESSOR_MISSING"), (-1, "PREDECESSOR_MISSING"),
                                         (1.5, "PREDECESSOR_MISSING"), ("x", "PREDECESSOR_MISSING"), (2, "PREDECESSOR_SELF")])
def test_bad_predecessor(pred: object, expect: str) -> None:
    r = run("2027-03-01", (manual(1), manual(2, pred), manual(1, 2)))
    assert codes(r) == [expect]
    assert r.errors[0].field == "steps[1].predecessor" and r.errors[0].step == 2
    assert r.steps[0].end == "2027-03-01"  # bước đứng ngoài không bị ảnh hưởng
    assert (r.steps[1].start, r.steps[1].end, r.steps[2].start, r.steps[2].end) == (None, None, None, None)


def test_predecessor_cycle() -> None:
    # 1 → sau 3, 2 → sau 1, 3 → sau 2 là vòng; bước 4 treo vào bước 2 (không nằm trong vòng); bước 5 độc lập
    steps = (manual(1, 3), manual(1, 1), manual(1, 2), manual(1, 2), manual(2))
    r = run("2027-03-01", steps)
    assert codes(r) == ["PREDECESSOR_CYCLE"] * 3
    assert [e.step for e in r.errors] == [1, 2, 3]  # bước 4 chỉ không có ngày, không bị báo vòng
    assert [(s.start, s.end) for s in r.steps] == [(None, None)] * 4 + [("2027-03-01", "2027-03-02")]


def test_two_step_cycle_and_self_are_different_errors() -> None:
    assert codes(run("2027-03-01", (manual(1, 2), manual(1, 1)))) == ["PREDECESSOR_CYCLE", "PREDECESSOR_CYCLE"]
    assert codes(run("2027-03-01", (manual(1, 1),))) == ["PREDECESSOR_SELF"]


def test_bad_labor_entries() -> None:
    labor = {
        "a": Labor(productivity=0, people=3),
        "b": Labor(productivity=-5, people=3),
        "c": Labor(productivity=100, people=2.5),
        "d": Labor(productivity=100, people=0),
        "e": Labor(productivity="abc", people="x"),
        "ok": Labor(productivity=100, people=3),
    }
    r = run("2027-03-01", (area_step(600, "a"), area_step(600, "ok")), labor=labor)
    assert [(e.code, e.field) for e in r.errors] == [
        ("PRODUCTIVITY_INVALID", "labor.a.productivity"), ("PRODUCTIVITY_INVALID", "labor.b.productivity"),
        ("PEOPLE_INVALID", "labor.c.people"), ("PEOPLE_INVALID", "labor.d.people"),
        ("PRODUCTIVITY_INVALID", "labor.e.productivity"), ("PEOPLE_INVALID", "labor.e.people"),
    ]
    assert r.steps[0].days_from_labor is None  # năng suất 0 không bị coi là "vô hạn" hay chia cho 0
    assert r.steps[1].days_from_labor == 2


@pytest.mark.parametrize("bad", [-1, -0.5, "abc", float("nan")])
def test_negative_vertical_days_is_an_error(bad: object) -> None:
    pkg = RoadmapStep(quantity=12, quantity_kind=KIND_PACKAGE, disciplines=("vert",))
    r = run("2027-03-01", (pkg,), labor=LABOR, vertical=bad)
    assert codes(r) == ["VERTICAL_DAYS_INVALID"] and r.steps[0].days_from_labor is None
    assert run("2027-03-01", (pkg,), labor=LABOR, vertical=0).steps[0].days_from_labor == 0  # 0 hợp lệ; ra 0 ngày thì xem DAYS_ZERO


def test_zero_computed_days_is_reported_not_scheduled() -> None:
    r = run("2027-03-01", (area_step(0, "arch"), area_step(0, "arch", manual_days=2)), labor=LABOR)
    assert codes(r) == ["DAYS_ZERO"] and r.errors[0].step == 1
    assert (r.steps[0].days_from_labor, r.steps[0].days_effective, r.steps[0].end) == (0, None, None)
    assert (r.steps[1].days_effective, r.steps[1].end) == (2, "2027-03-02")  # nhập tay thì không còn gì phải báo


def test_too_large_computed_days_is_reported() -> None:
    r = run("2027-03-01", (area_step(1e12, "arch"),), labor={"arch": Labor(1, 1)})
    assert codes(r) == ["DAYS_TOO_LARGE"] and r.steps[0].days_from_labor is None and r.steps[0].end is None
    huge = run("2027-03-01", (area_step(1e300, "arch"),), labor={"arch": Labor(1e-300, 1)})
    assert codes(huge) == ["DAYS_TOO_LARGE"]


def test_bad_quantity_and_quantity_kind() -> None:
    steps = (area_step(-5, "arch"), area_step("abc", "arch"), RoadmapStep(quantity=10, quantity_kind="sqm", disciplines=("arch",)),
             RoadmapStep(quantity=10, disciplines=("arch",)), RoadmapStep(quantity=None, quantity_kind="sqm"))
    r = run("2027-03-01", steps, labor=LABOR)
    assert codes(r) == ["QUANTITY_INVALID", "QUANTITY_INVALID", "QUANTITY_KIND_INVALID", "QUANTITY_KIND_INVALID"]
    assert [e.step for e in r.errors] == [1, 2, 3, 4]  # bước 5 không có khối lượng nên loại sai không là lỗi


def test_bad_dates_are_reported_and_dropped() -> None:
    r = run("27/02/2027", (manual(1),), holidays=("2027-02-30", "x", "2027-03-02", ""))
    assert [(e.code, e.field) for e in r.errors] == [("START_DATE_INVALID", "startDate"), ("HOLIDAY_INVALID", "holidays[0]"), ("HOLIDAY_INVALID", "holidays[1]")]
    assert r.steps[0].start is None
    ok = run("2027-03-01", (manual(3),), holidays=("2027-02-30", "2027-03-02"))
    assert ok.steps[0].end == "2027-03-04"  # nghỉ T3 02/03 hợp lệ vẫn có tác dụng: 01, (02 nghỉ), 03, 04
    assert codes(ok) == ["HOLIDAY_INVALID"]
    assert codes(run("1899-12-31", (manual(1),))) == ["START_DATE_INVALID"]  # trước năm 1900


def test_holiday_details() -> None:
    # ngày bắt đầu trùng ngày nghỉ không bị dời, và như WORKDAY(ngày, 1) nó vẫn là ngày 1: ngày 2 = T3 02/03
    assert run("2027-03-01", (manual(2),), ("2027-03-01",)).steps[0].start == "2027-03-01"
    assert run("2027-03-01", (manual(2),), ("2027-03-01",)).steps[0].end == "2027-03-02"
    sat = ("2027-03-06", "2027-03-07")  # nghỉ trùng cuối tuần: không đổi gì
    assert run("2027-03-04", (manual(3),), sat).steps[0].end == run("2027-03-04", (manual(3),)).steps[0].end == "2027-03-08"
    dup = ("2027-03-02", "2027-03-02", " 2027-03-02 ")
    assert run("2027-03-01", (manual(3),), dup).steps[0].end == "2027-03-04"  # trùng không trừ hai lần


def test_date_beyond_year_9999_is_an_error_not_a_crash() -> None:
    r = run("9999-12-29", (manual(1), manual(5, 1)))
    assert codes(r) == ["DATE_OUT_OF_RANGE"] and r.errors[0].step == 2
    assert r.steps[0].end == "9999-12-29" and r.steps[1].end is None


def test_garbage_never_raises() -> None:
    rng = random.Random(7)
    pool: list[object] = [None, "", " ", "abc", 0, 1, -1, 2.5, 1e30, float("nan"), float("inf"), True, "2027-03-01", "3", [], {}, 10**400]
    for _ in range(400):
        steps = tuple(
            RoadmapStep(quantity=rng.choice(pool), quantity_kind=rng.choice([None, "area", "package", "x"]),
                        disciplines=tuple(rng.choice(["arch", "vert", "zz"]) for _ in range(rng.randint(0, 3))),
                        manual_days=rng.choice(pool), predecessor=rng.choice(pool + [2, 3, 4]))
            for _ in range(rng.randint(0, 6)))
        labor = {"arch": Labor(rng.choice(pool), rng.choice(pool)), "vert": Labor(rng.choice(pool), rng.choice(pool))}
        r = compute_roadmap(RoadmapInput(start_date=rng.choice(pool), holidays=tuple(rng.choice(pool) for _ in range(4)), steps=steps,
                                         labor=labor, vertical_days_per_package=rng.choice(pool)))
        assert len(r.steps) == len(steps)


# ---------------------------------------------------------------- hàm WORKDAY: so với mô hình chạy từng ngày
def excel_workday(start: date, count: int, holidays: set[date]) -> date:
    """WORKDAY của Excel viết thô: đi từng ngày, chỉ đếm thứ hai–thứ sáu không nằm trong ngày nghỉ."""
    day = start
    remaining = count
    while remaining > 0:
        day += timedelta(days=1)
        if day.weekday() < 5 and day not in holidays:
            remaining -= 1
    return day


def test_add_workdays_matches_day_by_day_model() -> None:
    rng = random.Random(20261222)
    base = date(2026, 1, 1)
    for _ in range(2000):
        start = base + timedelta(days=rng.randint(0, 1500))
        count = rng.randint(0, 120)
        holidays = {start + timedelta(days=rng.randint(-5, 200)) for _ in range(rng.randint(0, 25))}
        got = add_workdays(start.isoformat(), count, [h.isoformat() for h in holidays])
        assert got == excel_workday(start, count, holidays).isoformat(), (start, count, sorted(holidays))


def test_add_workdays_edge_cases() -> None:
    assert add_workdays("2026-12-25", 0) == "2026-12-25"
    assert add_workdays("2026-12-26", 0) == "2026-12-26"  # WORKDAY(thứ bảy, 0) = chính nó
    assert add_workdays("2026-12-26", 1) == "2026-12-28"
    assert add_workdays("2026-12-27", 1) == "2026-12-28"
    assert add_workdays("2026-12-25", 1) == "2026-12-28"
    assert add_workdays("not a date", 1) is None
    with pytest.raises(ValueError):
        add_workdays("2026-12-25", -1)


def reference_schedule(start: date, holidays: set[date], days: list[int | None], preds: list[int | None]) -> list[tuple[date | None, date | None]]:
    """Công thức ô I và J của LO_TRINH tính theo thứ tự phụ thuộc (không có vòng)."""
    out: list[tuple[date | None, date | None] | None] = [None] * len(days)

    def solve(k: int) -> tuple[date | None, date | None]:
        cached = out[k]
        if cached is not None:
            return cached
        p = preds[k]
        if p is None:
            first: date | None = start
        else:
            prev_end = solve(p)[1]
            first = None if prev_end is None else excel_workday(prev_end, 1, holidays)
        last = None if first is None or days[k] is None else excel_workday(first, days[k] - 1, holidays)  # type: ignore[operator]
        out[k] = (first, last)
        return out[k]  # type: ignore[return-value]

    return [solve(k) for k in range(len(days))]


def test_roadmap_matches_the_sheet_formulas_on_random_valid_inputs() -> None:
    rng = random.Random(39)
    labor = {"a": Labor(100, 3), "b": Labor(80, 2), "v": Labor(None, 3)}
    for _ in range(400):
        start = date(2026, 1, 1) + timedelta(days=rng.randint(0, 1000))
        holidays = {start + timedelta(days=rng.randint(0, 150)) for _ in range(rng.randint(0, 12))}
        n = rng.randint(1, 10)
        order = list(range(n))
        rng.shuffle(order)  # thứ tự phụ thuộc; bước đứng trước có thể có số thứ tự lớn hơn (tham chiếu tiến)
        preds: list[int | None] = [None] * n
        for pos, k in enumerate(order):
            if pos and rng.random() < 0.7:
                preds[k] = order[rng.randrange(pos)]
        steps: list[RoadmapStep] = []
        days: list[int | None] = []
        for k in range(n):
            roll = rng.random()
            predecessor = None if preds[k] is None else preds[k] + 1
            if roll < 0.45:
                d = rng.randint(1, 30)
                steps.append(RoadmapStep(manual_days=d, predecessor=predecessor))
                days.append(d)
            elif roll < 0.8:
                qty, disc = rng.choice([(6000, ("a",)), (4300, ("a", "b")), (990, ("b",))])
                steps.append(RoadmapStep(quantity=qty, quantity_kind=KIND_AREA, disciplines=disc, predecessor=predecessor))
                days.append(max(math.ceil(qty / (labor[d].productivity * labor[d].people)) for d in disc))  # type: ignore[operator]
            else:
                steps.append(RoadmapStep(predecessor=predecessor))  # thiếu số ngày
                days.append(None)
        got = run(start.isoformat(), tuple(steps), tuple(h.isoformat() for h in holidays), labor)
        want = reference_schedule(start, holidays, days, preds)
        assert got.errors == ()
        for k, (first, last) in enumerate(want):
            assert got.steps[k].start == (None if first is None else first.isoformat()), (k, start, holidays)
            assert got.steps[k].end == (None if last is None else last.isoformat()), (k, start, holidays)


# ---------------------------------------------------------------- khuôn dữ liệu
def test_dataclasses_are_frozen_and_input_is_not_mutated() -> None:
    labor = {"arch": Labor(100, 3)}
    inp = RoadmapInput(start_date="2027-03-01", steps=(area_step(6000, "arch"),), labor=labor)
    before = (dataclasses.asdict(inp), dict(labor))
    result = compute_roadmap(inp)
    assert (dataclasses.asdict(inp), labor) == (before[0], before[1])
    with pytest.raises(dataclasses.FrozenInstanceError):
        inp.start_date = "2027-04-01"  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.steps[0].end = "x"  # type: ignore[misc]
    assert compute_roadmap(inp) == result  # cùng đầu vào, cùng kết quả


def test_dict_round_trip_has_the_json_shape_shared_with_javascript() -> None:
    raw = {
        "startDate": "2027-03-04", "holidays": ["2027-03-09"],
        "steps": [{"quantity": 6000, "quantityKind": "area", "disciplines": ["arch"]}, {"manualDays": 2, "predecessor": 1}],
        "labor": {"arch": {"productivity": 100, "people": 3}}, "verticalDaysPerPackage": 2.5,
    }
    out = roadmap_result_to_dict(compute_roadmap(roadmap_input_from_dict(raw)))
    assert set(out) == {"steps", "finishDate", "totalDays", "spanCalendarDays", "errors"}
    assert set(out["steps"][0]) == {"no", "daysFromLabor", "daysEffective", "daysSource", "start", "end"}  # type: ignore[index]
    assert out["steps"][0]["daysFromLabor"] == 20  # type: ignore[index]
    # 20 ngày từ T5 04/03/2027 có nghỉ T3 09/03, đếm từng ngày: 04(1) 05(2) 08(3) [09 nghỉ] 10(4) 11(5) 12(6)
    # 15–19 (7–11) 22–26 (12–16) 29(17) 30(18) 31(19) rồi T5 01/04 là ngày 20
    assert out["steps"][0]["end"] == "2027-04-01"  # type: ignore[index]
    assert out["steps"][1]["start"] == "2027-04-02"  # type: ignore[index]  # ngày làm việc kế tiếp sau T5 01/04 là T6 02/04
    assert out["errors"] == []
    empty = roadmap_result_to_dict(compute_roadmap(roadmap_input_from_dict({})))
    assert empty["steps"] == [] and empty["finishDate"] is None and empty["totalDays"] is None


# ---------------------------------------------------------------- phần thêm cho trang web (T39b)
# Bản JavaScript có bộ ca y hệt ở web/core/bao-gia-roadmap-web.test.js.
@pytest.mark.parametrize("raw", [None, "", "  ", 0, 1, 0.5, "0.25", "1", " 0 "])
def test_repeat_factor_accepts_blank_and_values_in_zero_one(raw: object) -> None:
    from lp_baogia.roadmap_logic import BLANK, VALID, check_repeat_factor

    check = check_repeat_factor(raw)
    assert check.error is None
    assert check.state == (BLANK if raw is None or str(raw).strip() == "" else VALID)


@pytest.mark.parametrize("raw", [1.5, 1.01, -0.01, -1, "abc", "1,5", True, float("nan"), float("inf"), [], {}])
def test_repeat_factor_rejects_everything_else(raw: object) -> None:
    from lp_baogia.roadmap_logic import BAD, ERR_REPEAT_FACTOR, check_repeat_factor

    check = check_repeat_factor(raw)
    assert check.state == BAD and check.value is None
    assert check.error is not None and check.error.code == ERR_REPEAT_FACTOR and check.error.field == "repeatFactor"


def test_format_date_and_calendar_days_between() -> None:
    from lp_baogia.roadmap_logic import calendar_days_between, format_date

    assert format_date("2027-01-04") == "04/01/2027" and format_date(" 2028-02-29 ") == "29/02/2028"
    assert [format_date(x) for x in (None, "", "2027-02-30", "04/01/2027", 5, "1899-12-31")] == [""] * 6
    assert calendar_days_between("2027-01-04", "2027-01-04") == 0
    assert calendar_days_between("2027-01-04", "2027-03-17") == 72
    assert calendar_days_between("2027-03-17", "2027-01-04") == -72
    assert calendar_days_between("2028-02-28", "2028-03-01") == 2  # năm nhuận
    assert calendar_days_between(None, "2027-01-04") is None and calendar_days_between("2027-01-04", "x") is None


def test_roadmap_quantity_resolves_from_exported_project_data() -> None:
    from lp_baogia import load_project
    from lp_baogia.roadmap_logic import roadmap_quantity
    from lp_baogia.web_export import export_project

    for code, blocks in (("da1", {"Tầng hầm": 16350, "Khối đế": None, "Khối tháp": None, "Mái": None}), ("mau", {"Hầm": 1000, "Chân đế": 1500, "Thân tháp": 1250, "Mái kỹ thuật": 250})):
        project = load_project(code)
        data = export_project(project)
        floors = data["tang"]
        prices = {k: v["gia_tri"] for k, v in data["don_gia"].items()}
        total = sum(fl.total for fl in project.area.floors)
        assert roadmap_quantity({"loai": "tong_dt"}, floors, prices) == total
        for block, expected in blocks.items():
            by_project = sum(fl.total for fl in project.area.floors if fl.block == block)
            assert roadmap_quantity({"loai": "dt_khoi", "khoi": block}, floors, prices) == by_project
            if expected is not None:
                assert by_project == expected
        assert roadmap_quantity({"loai": "don_gia", "ma": "SL_TD"}, floors, prices) == 2
        assert roadmap_quantity(None, floors, prices) is None
    assert total == 4000 and roadmap_quantity({"loai": "tong_dt"}, export_project(load_project("da1"))["tang"], {}) == 75138


@pytest.mark.parametrize("source", [{"loai": "dt_khoi", "khoi": "Không có"}, {"loai": "don_gia", "ma": "KHONG_CO"}, {"loai": "don_gia"}, {"loai": "la"}, {}])
def test_roadmap_quantity_refuses_unknown_sources(source: dict[str, object]) -> None:
    from lp_baogia.roadmap_logic import roadmap_quantity

    with pytest.raises(ValueError):
        roadmap_quantity(source, [{"khoi": "A", "dt_san": 10}], {"SL_TD": 2})
