# -*- coding: utf-8 -*-
"""Logic thanh toán theo kỳ (hàm thuần) so với các số mốc của thư nghiệm thu T05/T22."""
from __future__ import annotations

import pytest

from lp_baogia.payment_logic import Installment, PaymentInputs, SectionE, compute_payment, round_vnd

PA1, PA2, PA3 = 1_695_467_000, 1_041_133_000, 1_277_346_000


def schedule(third: float = 0.1) -> tuple[Installment, ...]:
    return (
        Installment(1, "Tạm ứng", 0, 0.3),
        Installment(2, "Thanh toán", 1, 0.6),
        Installment(3, "Thanh toán", 1, third),
        Installment(4, "Thanh toán", 0, 0),
        Installment(5, "Thanh toán", 0, 0),
        Installment(6, "Thanh toán", 0, 0),
    )


def test_round_vnd_kills_binary_noise_like_js_core() -> None:
    assert round_vnd(0.5) == 1
    assert round_vnd(-1.5) == -2
    assert round_vnd(624_679_799.99999994) == 624_679_800
    assert round_vnd(1_041_133_000 * 0.6) == 624_679_800


def test_a_pa3_period_1_only_advance() -> None:
    r = compute_payment(PaymentInputs(PA3, schedule(), period=1, progress=0))
    assert r.values[3] == 0 and r.values[5] == 383_203_800 and r.values[9] == 0
    assert r.values[10] == 383_203_800
    assert r.milestone_ok and r.check5_text == "Hợp lệ"


def test_b_pa3_period_2_without_progress_pays_nothing() -> None:
    r = compute_payment(PaymentInputs(PA3, schedule(), period=2, progress=0))
    assert r.values[3] == 0 and r.values[9] == 383_203_800 and r.values[10] == 0
    assert not r.milestone_ok
    assert r.statuses[2] == "Chưa đạt mốc"


def test_c_pa2_period_2_full_progress() -> None:
    r = compute_payment(PaymentInputs(PA2, schedule(), period=2, progress=1))
    assert (r.values[3], r.values[5], r.values[8], r.values[9], r.values[10]) == (624_679_800, 312_339_900, 937_019_700, 312_339_900, 624_679_800)
    assert r.sum_ok and r.milestone_ok


def test_d_pa1_period_3_with_other_deduction_in_line_7_and_short_schedule() -> None:
    """d: khấu trừ khác 5.000.000 nhập ở ô (7) — một ô nhập ≥ 0 đúng form Bill."""
    r = compute_payment(PaymentInputs(PA1, schedule(third=0.05), period=3, progress=1, other_deductions=5_000_000))
    assert (r.values[7], r.values[8], r.values[9], r.values[10]) == (5_000_000, 1_605_693_650, 1_525_920_300, 79_773_350)
    assert not r.sum_ok


def test_e_vo_executed_adds_to_line_3_not_to_advance() -> None:
    """e': VO 10 × 1.000.000 thực hiện 100 % — gói thầu gồm VO, (3) cộng VO theo thực hiện, (5) theo hợp đồng gốc."""
    r = compute_payment(PaymentInputs(PA3, schedule(), period=2, progress=1, vo_value=10_000_000, vo_executed=10_000_000))
    assert r.values[1] == 1_287_346_000
    assert (r.values[3], r.values[5], r.values[8], r.values[9], r.values[10]) == (776_407_600, 383_203_800, 1_159_611_400, 383_203_800, 776_407_600)


def test_r3_vo_not_executed_does_not_block_or_inflate() -> None:
    """R3': VO 500 triệu chưa thực hiện không chặn đợt 2 và không làm tạm ứng tăng."""
    r = compute_payment(PaymentInputs(PA3, schedule(), period=2, progress=1, vo_value=500_000_000, vo_executed=0))
    assert (r.values[3], r.values[5], r.values[10]) == (766_407_600, 383_203_800, 766_407_600)
    assert r.milestone_ok


def test_r4_overpaid_is_flagged_by_check_5() -> None:
    """R4': mọi dòng 50 %, nhập đè đã thanh toán đợt 2 → (10) âm và Kiểm 5 báo vượt."""
    r = compute_payment(PaymentInputs(PA3, schedule(), period=2, progress=0.5, paid_override={2: 766_407_600}))
    assert r.values[8] == 383_203_800 and r.values[9] == 1_149_611_400 and r.values[10] == -766_407_600
    assert r.overpaid == 766_407_600
    assert r.check5_text == "ĐÃ THANH TOÁN VƯỢT: 766,407,600"


def test_vo_paid_before_enters_line_9() -> None:
    r = compute_payment(PaymentInputs(PA3, schedule(), period=2, progress=1, vo_value=10_000_000, vo_executed=10_000_000, vo_paid_before=4_000_000))
    assert r.values[9] == 383_203_800 + 4_000_000
    assert r.values[10] == 776_407_600 - 4_000_000


def test_bonus_in_section_e_adds_to_line_3_not_line_7() -> None:
    """Giám khảo vòng 9 G3: thưởng 1.000.000 (VAT 0) → (7) = 0, (3) và (10) tăng đúng 1.000.000; (1), (2) cũng gồm mục E."""
    base = compute_payment(PaymentInputs(PA3, schedule(), period=2, progress=1))
    r = compute_payment(PaymentInputs(PA3, schedule(), period=2, progress=1, section_e=SectionE(bonus=1_000_000)))
    assert r.values[7] == 0
    assert r.values[3] - base.values[3] == 1_000_000 and r.values[10] - base.values[10] == 1_000_000
    assert r.values[1] - base.values[1] == 1_000_000 and r.values[2] - base.values[2] == 1_000_000


def test_penalty_in_section_e_reduces_line_3() -> None:
    base = compute_payment(PaymentInputs(PA3, schedule(), period=2, progress=1))
    r = compute_payment(PaymentInputs(PA3, schedule(), period=2, progress=1, section_e=SectionE(penalty=3_000_000)))
    assert base.values[3] - r.values[3] == 3_000_000 and r.values[7] == 0


def test_section_e_sign_convention_and_vat() -> None:
    e = SectionE(materials_deduction=1, ppe_deduction=2, bonus=40, penalty=4, support=50, management_fee=8)
    assert e.signed_total == 90 - 15
    r = compute_payment(PaymentInputs(PA3, schedule(), period=1, progress=0, section_e=SectionE(bonus=1_000_000), vat_rate=0.08))
    assert r.section_e_value == pytest.approx(1_080_000)
    assert r.values[3] == 1_080_000  # kỳ 1 chưa có đợt Thanh toán đạt mốc: (3) chỉ còn mục E gồm VAT


def test_legacy_names_map_into_section_e() -> None:
    old = compute_payment(PaymentInputs(PA2, schedule(), period=2, progress=1, penalties=2_000_000, bonuses=500_000, supports=300_000))
    new = compute_payment(PaymentInputs(PA2, schedule(), period=2, progress=1, section_e=SectionE(penalty=2_000_000, bonus=500_000, support=300_000)))
    assert old.values == new.values and old.values[7] == 0
    assert old.section_e_value == -1_200_000


def test_line_7_never_negative() -> None:
    r = compute_payment(PaymentInputs(PA2, schedule(), period=2, progress=1, other_deductions=-5))
    assert r.values[7] == 0


@pytest.mark.parametrize("progress, expected3", [(0.5, 0), (0.999999, 624_679_800), (1.0, 624_679_800)])
def test_milestone_tolerance(progress: float, expected3: int) -> None:
    r = compute_payment(PaymentInputs(PA2, schedule(), period=2, progress=progress))
    assert r.values[3] == expected3
