# -*- coding: utf-8 -*-
"""Logic thanh toán theo kỳ dưới dạng hàm thuần, cùng công thức với sheet THANH_TOAN.
Dùng để kiểm bằng số trước khi tin các ô Excel.

Quyết định của người điều phối 22/12/2026 (tách hợp đồng gốc và phát sinh):
- GT gốc = phần báo giá gồm VAT; lịch đợt, tạm ứng, Kiểm 4 áp trên GT gốc.
- % thực hiện phần báo giá quyết định mốc; phần phát sinh (VO) thanh toán theo giá trị
  thực hiện của chính nó (gồm VAT) và cộng vào dòng (3).
- (9) = Σ đã thanh toán thực tế các đợt + đã thanh toán phần phát sinh và mục E ở các kỳ trước.
- Kiểm 5: (9) không vượt (8).

Sửa theo giám khảo vòng 9 (T25, đối chiếu file Bill gốc):
- Mục E "KHẤU TRỪ VT, BHLĐ, THƯỞNG, PHẠT, HỖ TRỢ" là 6 dòng trong thân bảng (số dương chưa VAT,
  dấu theo loại), vào Tổng giá trị gói thầu, Giá trị thực hiện và dòng (3) như phần phát sinh.
- Dòng (7) "Khấu trừ khác (tiền phạt, tiện ích, …)" là MỘT ô nhập ≥ 0.

Quy ước: tỷ lệ là số 0..1; mốc được coi là đạt khi `progress + 1e-6 >= threshold`."""
from __future__ import annotations

from dataclasses import dataclass, field

EPS = 1e-6
KIND_ADVANCE = "Tạm ứng"
KIND_PAYMENT = "Thanh toán"
OVERPAID_TEXT = "ĐÃ THANH TOÁN VƯỢT"


def round_vnd(x: float) -> int:
    """Làm tròn tới đồng như ROUND(x, 0) của Excel (nửa lên, chặn sai số nhị phân như lõi JS)."""
    scaled = round(x * 1e4) / 1e4
    return int(scaled + 0.5) if scaled >= 0 else -int(-scaled + 0.5)


@dataclass(frozen=True)
class Installment:
    no: int
    kind: str  # "Tạm ứng" | "Thanh toán"
    threshold: float  # % thực hiện tối thiểu (0..1)
    share: float  # % giá trị hợp đồng gốc (0..1)

    def reached(self, progress: float) -> bool:
        return progress + EPS >= self.threshold


@dataclass(frozen=True)
class SectionE:
    """Mục E của Bill — 6 dòng trong thân bảng THANH_TOAN, nhập số DƯƠNG chưa VAT; dấu theo loại:
    khấu trừ vật tư phụ, BHLĐ, phạt, phí quản lý bị TRỪ (−); thưởng, hỗ trợ được CỘNG (+)."""

    materials_deduction: float = 0.0  # 1. Khấu trừ Vật tư phụ (−)
    ppe_deduction: float = 0.0  # 2. Khấu trừ BHLĐ (R8200) (−)
    bonus: float = 0.0  # 3. Thưởng (R8300) (+)
    penalty: float = 0.0  # 4. Phạt tiến độ, chất lượng (R8301) (−)
    support: float = 0.0  # 5. Hỗ trợ (R8302) (+)
    management_fee: float = 0.0  # 6. Phí quản lý (X) (R8303) (−)

    @property
    def signed_total(self) -> float:
        """Giá trị thực hiện mục E chưa VAT, có dấu (= cột Giá trị thực hiện của 6 dòng cộng lại)."""
        return (self.bonus + self.support) - (self.materials_deduction + self.ppe_deduction + self.penalty + self.management_fee)


@dataclass(frozen=True)
class PaymentInputs:
    base_value: float  # GT gốc: phần báo giá gồm VAT
    schedule: tuple[Installment, ...]
    period: int
    progress: float  # % thực hiện PHẦN BÁO GIÁ (0..1)
    vo_value: float = 0.0  # giá trị phát sinh gồm VAT
    vo_executed: float = 0.0  # giá trị thực hiện phần phát sinh gồm VAT
    vo_paid_before: float = 0.0  # đã thanh toán cho phần phát sinh và mục E ở các kỳ trước
    retention_rate: float = 0.0  # dòng (4), chỉ hiển thị
    advance_repayment: float = 0.0  # dòng (6)
    other_deductions: float = 0.0  # dòng (7): khấu trừ khác (tiền phạt, tiện ích, …) — một ô nhập ≥ 0
    section_e: SectionE = SectionE()  # mục E, số chưa VAT
    vat_rate: float = 0.0  # thuế suất áp cho mục E (0,08 = 8 %); phần báo giá và VO đã gồm VAT ở các tham số trên
    # tên cũ (trước T25) — tương đương mục E dòng 4 (phạt), 3 (thưởng), 5 (hỗ trợ); giữ để lõi cũ gọi được
    penalties: float = 0.0
    bonuses: float = 0.0
    supports: float = 0.0
    paid_override: dict[int, float] = field(default_factory=dict)  # đợt -> số đã thanh toán thực tế nhập đè

    @property
    def section_e_net(self) -> float:
        """Mục E chưa VAT, có dấu, gồm cả ba tên cũ."""
        return self.section_e.signed_total + (self.bonuses + self.supports) - self.penalties

    @property
    def section_e_value(self) -> float:
        """Mục E gồm VAT, có dấu — dòng 'Mục E gồm VAT' của THANH_TOAN."""
        return self.section_e_net * (1 + self.vat_rate)

    @property
    def contract_value(self) -> float:
        """Dòng (1): tổng gói thầu gồm VAT, kể cả phát sinh và mục E (như SUBTOTAL của Bill)."""
        return self.base_value + self.vo_value + self.section_e_value


@dataclass(frozen=True)
class PaymentResultValues:
    values: dict[int, float]  # dòng 1..10
    ratio_paid: float  # K của dòng (3)
    ratio_advance: float  # K của dòng (5)
    paid_by_installment: dict[int, float]  # cột Đã thanh toán thực tế
    sum_share: float
    milestone_required: float
    progress: float
    statuses: dict[int, str]
    section_e_value: float = 0.0  # mục E gồm VAT, có dấu

    @property
    def sum_ok(self) -> bool:
        return abs(self.sum_share - 1) < EPS

    @property
    def milestone_ok(self) -> bool:
        return self.progress + EPS >= self.milestone_required

    @property
    def overpaid(self) -> float:
        """Số tiền (9) vượt (8); 0 nếu hợp lệ (Kiểm 5)."""
        excess = self.values[9] - self.values[8]
        return excess if excess > 0.5 else 0.0

    @property
    def check5_text(self) -> str:
        return "Hợp lệ" if not self.overpaid else f"{OVERPAID_TEXT}: {self.overpaid:,.0f}"


def installment_value(gt_base: float, d: Installment) -> int:
    return round_vnd(gt_base * d.share)


def default_paid(gt_base: float, d: Installment, period: int, progress: float) -> int:
    """Công thức mặc định của cột Đã thanh toán thực tế: đợt trước kỳ này và đã đạt mốc."""
    return installment_value(gt_base, d) if d.no < period and d.reached(progress) else 0


def status_of(d: Installment, period: int, progress: float) -> str:
    if d.share == 0:
        return ""
    if d.no <= period and not d.reached(progress):
        return "Chưa đạt mốc"
    if d.no < period:
        return "Đã qua"
    return "Kỳ này" if d.no == period else "Chưa đến"


def compute_payment(inp: PaymentInputs) -> PaymentResultValues:
    gt_base = max(0.0, inp.base_value)
    ky = max(1, int(inp.period))
    pct = min(1.0, max(0.0, inp.progress))
    e_value = inp.section_e_value
    r3 = sum(d.share for d in inp.schedule if d.kind == KIND_PAYMENT and d.no <= ky and d.reached(pct))
    r5 = sum(d.share for d in inp.schedule if d.kind == KIND_ADVANCE and d.no <= ky)
    paid = {d.no: inp.paid_override.get(d.no, default_paid(gt_base, d, ky, pct)) for d in inp.schedule}
    v = {1: inp.contract_value, 2: gt_base * pct + inp.vo_executed + e_value}
    v[3] = round_vnd(gt_base * r3) + round_vnd(inp.vo_executed) + round_vnd(e_value)
    v[4] = v[2] * max(0.0, inp.retention_rate)
    v[5] = round_vnd(gt_base * r5)
    v[6] = inp.advance_repayment
    v[7] = max(0.0, inp.other_deductions)
    v[8] = v[3] + v[5] - v[6] - v[7]
    v[9] = sum(paid.values()) + inp.vo_paid_before
    v[10] = v[8] - v[9]
    current = next((d for d in inp.schedule if d.no == ky), None)
    return PaymentResultValues(
        values=v, ratio_paid=r3, ratio_advance=r5, paid_by_installment=paid,
        sum_share=sum(d.share for d in inp.schedule), milestone_required=current.threshold if current else 0.0, progress=pct,
        statuses={d.no: status_of(d, ky, pct) for d in inp.schedule}, section_e_value=e_value,
    )
