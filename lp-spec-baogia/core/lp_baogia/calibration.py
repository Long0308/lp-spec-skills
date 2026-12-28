# -*- coding: utf-8 -*-
"""Cân chỉnh đơn giá: chọn đơn giá theo bộ môn (tuỳ chọn theo khối) sao cho tổng một phương án
đạt TỔNG MỤC TIÊU ± dung sai, mỗi đơn giá nằm trong biên [thấp, cao], là bội số của bước làm
tròn, và lệch ít nhất so với đơn giá hiện tại (tối thiểu tổng lệch tuyệt đối có trọng số).

Hai phần, đều là hàm thuần (không đọc tệp, không số liệu dự án):
1. Mô hình tổng: tổng chưa VAT của một phương án theo quy tắc form báo giá (giống lõi JS
   `web/core/bao-gia-core.js`): mục A = S_khối × (KT + KC); mục B–E = S_khối × đơn giá hệ × tỷ lệ
   khối; phương án CÓ PHỐI HỢP thêm XD, CB mọi tầng và SL_TD × TD; phương án CÓ GIẢM TRỪ trừ khối đế
   (TMDV × K_THUE) và khối tháp (LOAI_CAN × GIA_CAN + SL_COPY × COPY_CAN); mỗi khu vực cơ điện
   1 gói PKT. Số phương án, quy tắc từng phương án (`QuoteData.options`) và các mã hệ cơ điện
   (`QuoteData.mep_codes`) là DỮ LIỆU của dự án, không gõ cứng ở đây. Tổng là hàm AFFINE của
   đơn giá (giảm trừ tháp là một số trừ thẳng), nên được biểu diễn bằng `LinearTotal` = Σ hệ số × đơn giá + hằng số.
2. MILP (scipy HiGHS): biến nguyên n_i = số bước làm tròn (đơn giá_i = bước × n_i), biến lệch
   d⁺_i, d⁻_i ≥ 0; min Σ w_i (d⁺_i + d⁻_i) với ràng buộc tổng ∈ [mục tiêu − dung sai, mục tiêu + dung sai].
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping, Sequence

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

CONSTRUCTION_CODES: tuple[str, ...] = ("KT", "KC")
COMBINE_CODES: tuple[str, ...] = ("XD", "CB")


@dataclass(frozen=True)
class OptionRule:
    """Quy tắc một phương án (giống OPTION_RULES của lõi JS)."""

    combine: bool  # có XD, CB ở mọi tầng cơ điện
    vertical: bool  # có mục F = SL_TD × TD
    deduct: bool  # giảm trừ khối đế / khối tháp
    blocks: tuple[str, ...] = ()  # chỉ dựng các khối này; rỗng = mọi khối
    package_quantities: tuple[tuple[str, str], ...] = ()  # (mã số lượng gói chung, mã riêng của phương án)
    services_by_ratio: bool = False  # XD, CB nhân cùng tỷ lệ khối với cơ điện (OptionSpec.services_by_ratio)


@dataclass(frozen=True)
class BlockArea:
    """Một khối: tổng diện tích sàn, diện tích thương mại dịch vụ, số khu vực (nhóm mặt bằng) cơ điện."""

    name: str
    area: float
    tmdv: float
    zones: int


@dataclass(frozen=True)
class RoomRate:
    """Phòng kỹ thuật của một khu vực tính thêm = tỷ lệ (mã K_*) × giá trị các dòng cơ điện của khu vực đó."""

    block: str
    area: float
    rate_code: str


@dataclass(frozen=True)
class QuoteData:
    """Dữ liệu để dựng tổng: các khối theo thứ tự, mọi mã đơn giá số của dự án, tên khối đế và khối tháp,
    mã từng hệ cơ điện của dự án và quy tắc từng phương án (số phương án = số phần tử của `options`)."""

    blocks: tuple[BlockArea, ...]
    prices: Mapping[str, float]
    podium_block: str
    tower_block: str
    mep_codes: tuple[str, ...]
    options: Mapping[int, OptionRule]
    block_codes: Mapping[str, Mapping[str, str]] = field(default_factory=dict)  # khối -> {mã hệ: mã đơn giá riêng}
    room_rates: tuple["RoomRate", ...] = ()  # khu vực có phòng kỹ thuật tính thêm theo tỷ lệ
    packages: tuple[tuple[str, str], ...] = ()  # chi phí theo gói, mọi phương án: (mã số lượng, mã giá gói)

    def __post_init__(self) -> None:
        names = [b.name for b in self.blocks]
        if len(set(names)) != len(names):
            raise ValueError(f"Tên khối trùng: {names}")
        if not self.options:
            raise ValueError("Dự án phải có ít nhất một phương án (QuoteData.options)")
        for code in (*CONSTRUCTION_CODES, *self.mep_codes):
            if code not in self.prices:
                raise ValueError(f"Thiếu đơn giá {code!r} trong dữ liệu")


@dataclass(frozen=True)
class LinearTotal:
    """Tổng chưa VAT của một phương án = Σ coef[mã biến] × giá[mã biến] + constant."""

    option: int
    coef: Mapping[str, float]
    constant: float

    def evaluate(self, prices: Mapping[str, float]) -> float:
        missing = sorted(set(self.coef) - set(prices))
        if missing:
            raise KeyError(f"Thiếu giá cho các mã: {missing}")
        return sum(c * prices[k] for k, c in self.coef.items()) + self.constant


def own_price_fields(project: Any) -> dict[str, Any]:
    """Đơn giá riêng theo khối và phòng kỹ thuật tính theo tỷ lệ của một Project, dạng tham số cho QuoteData."""
    blocks = {bp.block: {code: bp.code_of(code) for code in project.system_codes} for bp in project.unit_price.block_prices}
    rooms = tuple(RoomRate(section.block, sum(f.total for f in project.area.floors if block.area.key in (f.name, f.block)), block.room_rate_code)
                  for section in project.quote_form.sections for block in section.blocks if block.room_rate_code)
    return {"block_codes": blocks, "room_rates": rooms, "packages": project.package_price_codes}


def var_key(code: str, block: str | None) -> str:
    """Mã biến: `code` khi dùng chung, `code|khối` khi theo khối."""
    return code if block is None else f"{code}|{block}"


def tower_deduction(prices: Mapping[str, float]) -> float:
    """Tiền cơ điện trong căn hộ không dựng: loại căn × giá một loại + gói sao chép × giá gói."""
    return prices.get("LOAI_CAN", 0.0) * prices.get("GIA_CAN", 0.0) + prices.get("SL_COPY", 0.0) * prices.get("COPY_CAN", 0.0)


def _services_area(data: QuoteData, rule: OptionRule, block: BlockArea, mep_area: float, mep_rate: float | None) -> float:
    """Diện tích tính xung đột, bản vẽ combine của một khối. Khối tháp giảm theo tỷ lệ 1 − D/(S × đơn giá các hệ), tức S − D/đơn giá: KHÔNG tuyến tính theo đơn giá
    cơ điện, nên lấy đơn giá `mep_rate` cho trước (mặc định giá hiện tại); người gọi tính lại khi đơn giá đổi (xem totals_for)."""
    if not (rule.services_by_ratio and rule.deduct):
        return block.area
    if block.name == data.tower_block:
        rate = tower_mep_rate(data) if mep_rate is None else mep_rate
        return block.area - tower_deduction(data.prices) / rate if rate else block.area
    return mep_area


def _contributions(data: QuoteData, option: int, mep_rate: float | None = None) -> list[tuple[str, str | None, float]]:
    """Mọi số hạng tuyến tính (mã đơn giá, khối hoặc None, hệ số) và các số hạng cố định (mã None).
    Trả danh sách (mã, khối, hệ số); mã "" là hằng số thuần (hệ số = giá trị tiền)."""
    rule = data.options.get(option)
    if rule is None:
        raise ValueError(f"Phương án {option} không có quy tắc (dự án có các phương án {sorted(data.options)})")
    p = data.prices
    out: list[tuple[str, str | None, float]] = []
    for b in (x for x in data.blocks if not rule.blocks or x.name in rule.blocks):
        for code in CONSTRUCTION_CODES:
            out.append((code, b.name, b.area))
        mep_area = b.area
        if rule.deduct and b.name == data.podium_block and b.area > 0:
            mep_area = b.area - b.tmdv * p.get("K_THUE", 0.0)  # tỷ lệ đế = 1 − TMDV×K/S ⇒ S×tỷ lệ
        own = data.block_codes.get(b.name, {})
        for code in data.mep_codes:
            out.append((own.get(code, code), b.name, mep_area))
        for room in (x for x in data.room_rates if x.block == b.name):
            # khu vực thuộc khối có giảm trừ thì phần dựng của khu vực đó cũng giảm theo tỷ lệ khối; mô hình này chỉ nhận khối không giảm trừ
            if rule.deduct and b.name in (data.podium_block, data.tower_block):
                raise ValueError(f"Phòng kỹ thuật tính theo tỷ lệ ở khối có giảm trừ {b.name!r}: chưa hỗ trợ")
            for code in (*(own.get(c, c) for c in data.mep_codes), *(COMBINE_CODES if rule.combine else ())):
                out.append((code, b.name, room.area * p[room.rate_code]))
        if rule.deduct and b.name == data.tower_block:
            out.append(("", None, -tower_deduction(p)))  # tỷ lệ tháp = 1 − D/(S×MEP) ⇒ S×MEP − D
        if rule.combine:
            for code in COMBINE_CODES:
                out.append((code, b.name, _services_area(data, rule, b, mep_area, mep_rate)))
        if "PKT" in p:
            out.append(("", None, b.zones * p["PKT"]))
    if rule.vertical:
        out.append(("TD", None, p.get("SL_TD", 0.0)))
    own_quantity = dict(rule.package_quantities)
    out += [(price, None, p[own_quantity.get(qty, qty)]) for qty, price in data.packages]
    return out


def _variable_key(data: QuoteData, code: str, block: str | None, variable_codes: Sequence[str], by_block: bool, tie_own: bool) -> str | None:
    """Mã biến của một số hạng; None = hằng số. `tie_own`: đơn giá riêng của khối (P_HAM…) đi theo biến của hệ gốc khi đang bằng giá chung,
    hoặc thành biến của chính khối đó khi mỗi khối một giá."""
    if code in variable_codes:
        return var_key(code, block if by_block else None)
    if not tie_own or block is None:
        return None
    base = next((b for b, own in data.block_codes.get(block, {}).items() if own == code), None)
    if base in variable_codes and (by_block or data.prices[code] == data.prices[base]):
        return var_key(base, block if by_block else None)
    return None


def tower_mep_rate(data: QuoteData, prices: Mapping[str, float] | None = None, variable_codes: Sequence[str] = (), by_block: bool = False, tie_own: bool = False) -> float:
    """Đơn giá các hệ cơ điện (đ/m²) của khối tháp theo bộ giá biến `prices`; không truyền thì theo giá hiện tại."""
    own = data.block_codes.get(data.tower_block, {})
    rate = 0.0
    for code in (own.get(c, c) for c in data.mep_codes):
        key = _variable_key(data, code, data.tower_block, variable_codes, by_block, tie_own) if prices is not None else None
        rate += data.prices[code] if key is None or prices is None else prices[key]
    return rate


def linear_total(data: QuoteData, option: int, variable_codes: Sequence[str], by_block: bool = False, tie_own: bool = False,
                 mep_rate: float | None = None) -> LinearTotal:
    """Tổng phương án `option` theo các mã trong `variable_codes` (biến); mã khác nhân giá hiện tại vào hằng số.
    `mep_rate`: đơn giá các hệ cơ điện của khối tháp dùng cho phần không tuyến tính (`_services_area`).
    `by_block`: mỗi mã biến tách thành một biến cho từng khối (`mã|khối`); mã không gắn khối (TD) giữ nguyên."""
    coef: dict[str, float] = {}
    constant = 0.0
    for code, block, value in _contributions(data, option, mep_rate):
        if code == "":
            constant += value
            continue
        key = _variable_key(data, code, block, variable_codes, by_block, tie_own)
        if key is not None:
            coef[key] = coef.get(key, 0.0) + value
        else:
            if code not in data.prices:
                raise ValueError(f"Mã {code!r} không có trong đơn giá dự án")
            constant += value * data.prices[code]
    return LinearTotal(option, coef, constant)


def expand_prices(data: QuoteData, variable_codes: Sequence[str], by_block: bool, tie_own: bool = False) -> dict[str, float]:
    """Giá hiện tại theo mã biến (nhân bản cho từng khối khi `by_block`)."""
    out: dict[str, float] = {}
    for code in variable_codes:
        if by_block and code != "TD":
            for b in data.blocks:
                own = data.block_codes.get(b.name, {}).get(code, code) if tie_own else code
                out[var_key(code, b.name)] = float(data.prices[own])
        else:
            out[code] = float(data.prices[code])
    return out


def totals_for(data: QuoteData, prices: Mapping[str, float], variable_codes: Sequence[str], by_block: bool = False, tie_own: bool = False) -> dict[int, float]:
    """Tổng chưa VAT của mọi phương án của dự án với bộ giá biến `prices` (mã biến), làm tròn tới đồng."""
    rate = tower_mep_rate(data, prices, variable_codes, by_block, tie_own)
    return {opt: round(linear_total(data, opt, variable_codes, by_block, tie_own, rate).evaluate(prices)) for opt in sorted(data.options)}


# ---------------------------------------------------------------- bài cân chỉnh
class CalibrationStatus(str, Enum):
    OPTIMAL = "tối ưu đã chứng minh"
    FEASIBLE = "khả thi, chưa chứng minh tối ưu"
    INFEASIBLE = "không khả thi"
    TIMEOUT_NO_SOLUTION = "hết giờ, bộ giải chưa có lời giải"


@dataclass(frozen=True)
class PriceVar:
    """Một đơn giá cần cân chỉnh: giá hiện tại, biên [low, high], trọng số lệch (≥ 0)."""

    code: str
    current: float
    low: float
    high: float
    weight: float = 1.0
    label: str = ""

    def __post_init__(self) -> None:
        if self.low > self.high:
            raise ValueError(f"{self.code}: biên thấp {self.low} lớn hơn biên cao {self.high}")
        if self.weight < 0:
            raise ValueError(f"{self.code}: trọng số phải ≥ 0")


@dataclass(frozen=True)
class CalibrationProblem:
    variables: tuple[PriceVar, ...]
    total: LinearTotal
    target: float
    tolerance: float
    step: float

    def __post_init__(self) -> None:
        if self.step <= 0:
            raise ValueError("Bước làm tròn phải > 0")
        if self.tolerance < 0:
            raise ValueError("Dung sai phải ≥ 0")
        codes = [v.code for v in self.variables]
        if len(set(codes)) != len(codes):
            raise ValueError(f"Mã biến trùng: {sorted({c for c in codes if codes.count(c) > 1})}")
        unknown = sorted(set(self.total.coef) - set(codes))
        if unknown:
            raise ValueError(f"Tổng có hệ số cho mã không phải biến: {unknown}")
        for v in self.variables:
            lo, hi = step_range(v, self.step)
            if lo > hi:
                raise ValueError(f"{v.code}: không có bội số nào của {self.step:g} trong [{v.low:g}, {v.high:g}]")


@dataclass(frozen=True)
class CalibrationResult:
    status: CalibrationStatus
    prices: Mapping[str, float]  # rỗng khi không có lời giải
    total: float | None
    deviation: float | None  # Σ trọng số × |mới − cũ|
    binding_low: tuple[str, ...]
    binding_high: tuple[str, ...]
    achievable_min: float
    achievable_max: float
    solve_seconds: float
    solver_status: int
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class VerifyResult:
    ok: bool
    errors: tuple[str, ...]


def step_range(var: PriceVar, step: float) -> tuple[int, int]:
    """(n nhỏ nhất, n lớn nhất) sao cho bước × n nằm trong [low, high]."""
    return math.ceil(var.low / step - 1e-9), math.floor(var.high / step + 1e-9)


def achievable_range(problem: CalibrationProblem) -> tuple[float, float]:
    """Tổng nhỏ nhất và lớn nhất đạt được khi mỗi đơn giá chạy trong biên (bội số của bước)."""
    lo_total = hi_total = problem.total.constant
    for v in problem.variables:
        c = problem.total.coef.get(v.code, 0.0)
        n_lo, n_hi = step_range(v, problem.step)
        lo_price, hi_price = n_lo * problem.step, n_hi * problem.step
        lo_total += c * (lo_price if c >= 0 else hi_price)
        hi_total += c * (hi_price if c >= 0 else lo_price)
    return lo_total, hi_total


def _infeasibility_note(problem: CalibrationProblem, lo: float, hi: float) -> str:
    if problem.target + problem.tolerance < lo or problem.target - problem.tolerance > hi:
        return (f"Mục tiêu {problem.target:,.0f} ± {problem.tolerance:,.0f} nằm ngoài khoảng tổng đạt được trong biên "
                f"[{lo:,.0f}, {hi:,.0f}]; nới biên hoặc đổi mục tiêu.")
    jumps = sorted(abs(c) * problem.step for c in problem.total.coef.values() if c != 0)
    smallest = jumps[0] if jumps else 0.0
    return (f"Mục tiêu nằm trong khoảng đạt được [{lo:,.0f}, {hi:,.0f}] nhưng không tổ hợp bội số nào rơi vào ± {problem.tolerance:,.0f}; "
            f"một bước {problem.step:g} đ của đơn giá đổi tổng ít nhất {smallest:,.0f} đ — tăng dung sai hoặc giảm bước làm tròn.")


def solve_calibration(problem: CalibrationProblem, time_limit: float = 30.0) -> CalibrationResult:
    """Giải MILP cân chỉnh. Biến: n_i nguyên (số bước), d⁺_i, d⁻_i ≥ 0. Ràng buộc:
    bước·n_i − d⁺_i + d⁻_i = giá hiện tại_i; mục tiêu − dung sai ≤ Σ coef_i·bước·n_i + hằng ≤ mục tiêu + dung sai."""
    vars_ = problem.variables
    m = len(vars_)
    step = problem.step
    lo_total, hi_total = achievable_range(problem)
    if m == 0:
        raise ValueError("Không có đơn giá nào để cân chỉnh")
    # cột: [n_0..n_{m-1}, dplus_0.., dminus_0..]
    c = np.concatenate([np.zeros(m), np.array([v.weight for v in vars_]), np.array([v.weight for v in vars_])])
    rows: list[np.ndarray] = []
    lo: list[float] = []
    hi: list[float] = []
    for i, v in enumerate(vars_):
        row = np.zeros(3 * m)
        row[i], row[m + i], row[2 * m + i] = step, -1.0, 1.0
        rows.append(row)
        lo.append(v.current)
        hi.append(v.current)
    total_row = np.zeros(3 * m)
    for i, v in enumerate(vars_):
        total_row[i] = problem.total.coef.get(v.code, 0.0) * step
    rows.append(total_row)
    lo.append(problem.target - problem.tolerance - problem.total.constant)
    hi.append(problem.target + problem.tolerance - problem.total.constant)
    n_bounds = [step_range(v, step) for v in vars_]
    lower = np.array([float(b[0]) for b in n_bounds] + [0.0] * (2 * m))
    upper = np.array([float(b[1]) for b in n_bounds] + [np.inf] * (2 * m))
    integrality = np.array([1] * m + [0] * (2 * m))
    t0 = time.perf_counter()
    res = milp(c, constraints=LinearConstraint(np.vstack(rows), np.array(lo), np.array(hi)), integrality=integrality,
               bounds=Bounds(lower, upper), options={"disp": False, "time_limit": float(time_limit), "mip_rel_gap": 1e-9})
    seconds = time.perf_counter() - t0
    if res.status == 2:
        return CalibrationResult(CalibrationStatus.INFEASIBLE, {}, None, None, (), (), lo_total, hi_total, seconds, 2,
                                 (_infeasibility_note(problem, lo_total, hi_total),))
    if res.x is None:
        if res.status == 1:
            return CalibrationResult(CalibrationStatus.TIMEOUT_NO_SOLUTION, {}, None, None, (), (), lo_total, hi_total, seconds, 1,
                                     (f"Hết {time_limit:g} giây chưa có lời giải.",))
        raise RuntimeError(f"Bộ giải trả trạng thái {res.status}: {res.message}")
    prices = {v.code: round(res.x[i]) * step for i, v in enumerate(vars_)}
    total = problem.total.evaluate(prices)
    deviation = sum(v.weight * abs(prices[v.code] - v.current) for v in vars_)
    at_low = tuple(v.code for v in vars_ if abs(prices[v.code] - step_range(v, step)[0] * step) < 1e-9)
    at_high = tuple(v.code for v in vars_ if abs(prices[v.code] - step_range(v, step)[1] * step) < 1e-9)
    status = CalibrationStatus.OPTIMAL if res.status == 0 else CalibrationStatus.FEASIBLE
    notes = () if status is CalibrationStatus.OPTIMAL else (f"Hết {time_limit:g} giây; lời giải khả thi, chưa chứng minh tối ưu.",)
    return CalibrationResult(status, prices, total, deviation, at_low, at_high, lo_total, hi_total, seconds, int(res.status), notes)


def verify_calibration(problem: CalibrationProblem, prices: Mapping[str, float]) -> VerifyResult:
    """Kiểm độc lập: đủ mã, trong biên, bội số của bước, tổng trong mục tiêu ± dung sai."""
    errors: list[str] = []
    for v in problem.variables:
        if v.code not in prices:
            errors.append(f"Thiếu giá {v.code!r}")
            continue
        value = prices[v.code]
        if value < v.low - 1e-9 or value > v.high + 1e-9:
            errors.append(f"{v.code}: {value:g} ngoài biên [{v.low:g}, {v.high:g}]")
        ratio = value / problem.step
        if abs(ratio - round(ratio)) > 1e-6:
            errors.append(f"{v.code}: {value:g} không phải bội số của bước {problem.step:g}")
    extra = sorted(set(prices) - {v.code for v in problem.variables})
    if extra:
        errors.append(f"Giá cho mã lạ: {extra}")
    if not errors:
        total = problem.total.evaluate(prices)
        if abs(total - problem.target) > problem.tolerance + 1e-6:
            errors.append(f"Tổng {total:,.0f} lệch mục tiêu {problem.target:,.0f} quá dung sai {problem.tolerance:,.0f}")
    return VerifyResult(not errors, tuple(errors))


__all__ = [
    "BlockArea",
    "COMBINE_CODES",
    "CONSTRUCTION_CODES",
    "CalibrationProblem",
    "CalibrationResult",
    "CalibrationStatus",
    "LinearTotal",
    "OptionRule",
    "PriceVar",
    "QuoteData",
    "VerifyResult",
    "achievable_range",
    "expand_prices",
    "linear_total",
    "solve_calibration",
    "step_range",
    "totals_for",
    "var_key",
    "verify_calibration",
]
