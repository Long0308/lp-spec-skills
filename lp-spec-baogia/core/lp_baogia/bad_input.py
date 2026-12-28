# -*- coding: utf-8 -*-
"""Cổng thử sai mọi ô nhập (phần không cần Excel): đọc sổ O_NHAP của file đã dựng, lập danh sách
phép thử và các công thức cờ. Phần điều khiển Excel nằm ở scripts/kiem_nhap_sai.py.

Luật: đặt một giá trị SAI vào MỘT ô nhập số thì phải có ít nhất một ô Kiểm chuyển sang báo lệch,
hoặc số tiền ra ô lỗi. Không cờ nào bật = "im lặng" = đỏ, dù tiền có đổi trong kịch bản đang xét hay không."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import openpyxl
from openpyxl.utils import get_column_letter, range_boundaries

from .context import KIND_CHOICE, KIND_DATE, KIND_NON_NEGATIVE, KIND_POSITIVE, KIND_RATIO, KIND_TAX
from .gate import ZERO_LABELS
from .names import SHEET_AREA, SHEET_INPUTS, SHEET_PAYMENT, SHEET_SUMMARY, SHEET_UNIT_PRICE
from .shape import shape_of_workbook

TEXT_PROBE = "abc"
PROBES: dict[str, tuple[object, ...]] = {
    KIND_POSITIVE: (0, -1, TEXT_PROBE, None),
    KIND_NON_NEGATIVE: (-1, TEXT_PROBE),
    KIND_RATIO: (-0.5, 2, TEXT_PROBE),
    KIND_TAX: (-0.05, 1, 10, TEXT_PROBE),
    KIND_CHOICE: (0, 99, TEXT_PROBE),
    # ô ngày: chữ, số âm, số lẻ giờ (giám khảo T38 vòng 1: chữ lọt; vòng 2: ngày bắt đầu = −5 làm 17 ô lỗi mà Kiểm vẫn hợp lệ)
    KIND_DATE: (TEXT_PROBE, -5, 46000.5),
}
FIRST_ROW = 5
QUANTITY_LABEL = "KL thực tế"
QUANTITY_PROBE = 2.5  # giá trị giám khảo T38 dùng: hợp lệ nhưng sai độ lớn
SOURCE_SHIFT = 100  # cộng thêm vào từng số nguồn của DIEN_TICH


@dataclass(frozen=True)
class Probe:
    sheet: str
    cell: str
    kind: str
    label: str
    value: object  # None = xoá trống


@dataclass(frozen=True)
class ProbePlan:
    probes: tuple[Probe, ...]
    input_cells: int
    exempt_cells: int  # ô chữ: không thử
    flags: tuple[str, ...]  # công thức Excel (không có "="), mỗi cái ra 1 khi báo, 0 khi ổn
    money: tuple[str, ...]  # địa chỉ các ô tiền theo dõi
    scenario: tuple[tuple[str, str, object], ...]  # (sheet, vùng, giá trị) đặt trước khi thử


def _address(sheet: str, cell: str) -> str:
    return f"'{sheet}'!{cell}"


def _cells(ref: str) -> list[str]:
    c0, r0, c1, r1 = range_boundaries(ref)
    return [f"{get_column_letter(c)}{r}" for r in range(r0, r1 + 1) for c in range(c0, c1 + 1)]


def _row_starting(ws, col: str, prefix: str) -> int:
    for r in range(1, ws.max_row + 1):
        v = ws[f"{col}{r}"].value
        if isinstance(v, str) and v.startswith(prefix):
            return r
    raise ValueError(f"{ws.title}: không thấy ô {col} bắt đầu bằng {prefix!r}")


def _read_inputs(wb) -> list[tuple[str, str, str, str]]:
    rows = wb[SHEET_INPUTS].iter_rows(min_row=FIRST_ROW, max_col=4, values_only=True)
    return [(s, cell, kind, label) for s, ref, kind, label in rows if s and ref for cell in _cells(ref)]


def _flag_formulas(wb) -> list[str]:
    """Cờ = mọi ô Kiểm đã khai trong O_NHAP khác chữ khi ổn, và mọi ô số cạnh nhãn "phải = 0"."""
    flags: list[str] = []
    for sheet, cell, ok in wb[SHEET_INPUTS].iter_rows(min_row=FIRST_ROW, min_col=6, max_col=8, values_only=True):
        if sheet and cell:
            a = _address(sheet, cell)
            flags.append(f'IF(ISERROR({a}),1,--({a}<>"{ok}"))')
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            label = next((c for c in row if isinstance(c.value, str) and not c.value.startswith("=") and any(z in c.value for z in ZERO_LABELS)), None)
            if label is None:
                continue
            for c in row:
                if c.column > label.column and isinstance(c.value, str) and c.value.startswith("="):
                    a = _address(ws.title, c.coordinate)
                    flags.append(f"IF(ISERROR({a}),1,IF(ISNUMBER({a}),--(ABS({a})>=0.5),0))")
    return flags


def _shifted(kind: str, value: object) -> float:
    """Một giá trị HỢP LỆ khác giá trị đang có."""
    v = float(value) if isinstance(value, (int, float)) else 0.0
    if kind in (KIND_RATIO, KIND_TAX):
        return v - 0.05 if v >= 0.05 else v + 0.05
    return v * 1.1 if v >= 10 else v + 1


def build_change_plan(path: str | Path) -> tuple[Probe, ...]:
    """Lượt hai: đổi từng ô nhập sang giá trị hợp lệ khác. THANH_TOAN không vào tổng báo giá, chỉ thử cột KL thực tế (vào giá trị thực hiện)."""
    wb = openpyxl.load_workbook(path)
    pay = wb[SHEET_PAYMENT]
    quantities = tuple(Probe(s, c, k, label, QUANTITY_PROBE) for s, c, k, label in _read_inputs(wb)
                       if s == SHEET_PAYMENT and label == QUANTITY_LABEL and isinstance(pay[c].value, str))
    return tuple(Probe(s, c, k, label, _shifted(k, wb[s][c].value)) for s, c, k, label in _read_inputs(wb)
                 if s != SHEET_PAYMENT and k in (KIND_POSITIVE, KIND_NON_NEGATIVE, KIND_RATIO, KIND_TAX)) + quantities


def progress_value_cell(path: str | Path) -> str:
    """Ô giá trị thực hiện của phần báo giá ở THANH_TOAN (cột N): lượt hai theo dõi cùng các tổng."""
    pay = openpyxl.load_workbook(path)[SHEET_PAYMENT]
    return _address(SHEET_PAYMENT, f"N{_row_starting(pay, 'G', 'Trong đó: các dòng theo báo giá')}")


def summary_cells(path: str | Path) -> tuple[str, str]:
    """Địa chỉ dòng KIỂM ĐẦU VÀO và dòng ĐÃ ĐỔI ở TONG_HOP."""
    ws = openpyxl.load_workbook(path)[SHEET_SUMMARY]
    return tuple(f"C{_row_starting(ws, 'B', p)}" for p in ("KIỂM ĐẦU VÀO", "ĐÃ ĐỔI"))  # type: ignore[return-value]


def build_plan(path: str | Path) -> ProbePlan:
    wb = openpyxl.load_workbook(path)
    if SHEET_INPUTS not in wb.sheetnames:
        raise ValueError(f"{path}: không có sheet {SHEET_INPUTS} (file dựng trước cổng G6) — dựng lại bằng lap_bao_gia.py")
    inputs = _read_inputs(wb)
    probes = [Probe(s, c, k, label, v) for s, c, k, label in inputs for v in PROBES.get(k, ())]
    # số nguồn: giá trị dương hợp lệ nhưng LỆCH tờ nguồn cũng phải bị bắt (giám khảo vòng 11: E8 + 100 m²)
    source = wb[SHEET_AREA]
    probes += [Probe(s, c, k, f"{label} (+{SOURCE_SHIFT})", source[c].value + SOURCE_SHIFT) for s, c, k, label in inputs
               if s == SHEET_AREA and isinstance(source[c].value, (int, float)) and source[c].value > 0]
    pay = wb[SHEET_PAYMENT]
    line10 = _row_starting(pay, "G", "10.   ")
    shape = shape_of_workbook(wb)
    totals = [_address(n, f"H{_row_starting(wb[n], 'A', 'TỔNG ')}") for n in shape.quote_sheets]
    money = (*totals, _address(SHEET_PAYMENT, f"N{line10}"))
    flags = _flag_formulas(wb) + [f"--ISERROR({a})" for a in money]
    vat_row = _row_starting(wb[SHEET_UNIT_PRICE], "A", "VAT")
    pct = [ref for s, ref, kind, label in wb[SHEET_INPUTS].iter_rows(min_row=FIRST_ROW, max_col=4, values_only=True)
           if s == SHEET_PAYMENT and ref.startswith("M") and kind == KIND_RATIO]
    # kịch bản nền: thuế 8 %, ký theo phương án CUỐI, kỳ 2, mọi % thực hiện = 100 % (số phương án là của dự án, không gõ cứng)
    scenario = ((SHEET_UNIT_PRICE, f"C{vat_row}", 0.08), (SHEET_PAYMENT, "P2", shape.n_options), (SHEET_PAYMENT, "P3", 2), *((SHEET_PAYMENT, ref, 1) for ref in pct))
    return ProbePlan(tuple(probes), len(inputs), sum(1 for i in inputs if i[2] not in PROBES), tuple(flags), money, scenario)
