# -*- coding: utf-8 -*-
"""Cổng kiểm file báo giá SAU KHI Excel đã tính lại.

G1  không ô nào mang giá trị lỗi (#REF!, #DIV/0!, #VALUE!, #NAME?, #N/A…)
G2  mọi dòng có nhãn “phải = 0” hoặc “0 = khớp”: các ô số bên phải nhãn đều bằng 0
G3  không ô nào báo “LỆCH…”, “CHƯA ĐỦ 100 %” hoặc “ĐÃ THANH TOÁN VƯỢT”
G4  file đã được Excel tính lại (ô công thức có giá trị lưu kèm)
G5  ở các sheet tính toán (không thuộc nhóm dữ liệu/chữ), không ô nào ngoài cột A chứa SỐ GÕ SẴN
    mà không có nền ô nhập (DCEBFF): mọi con số phải là công thức hoặc ô nhập
G6  mọi ô có nền ô nhập đều đã khai loại trong sheet ẩn O_NHAP (kiem_nhap_sai.py thử giá trị sai vào từng ô đó)
Chỉ báo, không làm đỏ: số ô GIẢ ĐỊNH, số chỗ ngoặc vuông chưa điền, ô “CHƯA ĐẠT” (tuỳ kỳ)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import openpyxl
from openpyxl.utils import range_boundaries

from .names import DATA_SHEETS, SHEET_INPUTS
from .project import STATUS_ASSUMED

ZERO_LABELS = ("phải = 0", "0 = khớp")
ERROR_VALUES = ("#REF", "#DIV/0", "#VALUE", "#NAME", "#N/A", "#NUM", "#NULL")
MISMATCH_PREFIX = "LỆCH"
NOT_FULL_TEXT = "CHƯA ĐỦ 100"
OVERPAID_TEXT = "ĐÃ THANH TOÁN VƯỢT"  # Kiểm 5 của THANH_TOAN
NOT_MET_TEXT = "CHƯA ĐẠT"
BLANK_BRACKET = "[ ]"
ZERO_TOLERANCE = 0.5
MAX_DETAILS = 20
INPUT_FILL_RGB = "DCEBFF"  # nền ô nhập (styles.FILL_INPUT)


def has_input_fill(cell) -> bool:
    """Ô có nền ô nhập DCEBFF (openpyxl lưu ARGB, ví dụ 00DCEBFF)."""
    fill = cell.fill
    if fill is None or fill.fill_type != "solid":
        return False
    rgb = getattr(fill.fgColor, "rgb", None)
    return isinstance(rgb, str) and rgb[-6:].upper() == INPUT_FILL_RGB


def is_plain_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


@dataclass(frozen=True)
class GateItem:
    code: str
    passed: bool
    summary: str
    details: tuple[str, ...] = ()


@dataclass(frozen=True)
class GateReport:
    gates: tuple[GateItem, ...]
    assumption_cells: int
    blank_brackets: int
    not_met_cells: tuple[str, ...]

    @property
    def failed(self) -> int:
        return sum(1 for g in self.gates if not g.passed)

    @property
    def passed(self) -> bool:
        return self.failed == 0

    def gate(self, code: str) -> GateItem:
        for g in self.gates:
            if g.code == code:
                return g
        raise KeyError(f"Không có cổng {code!r}")


class _Scan:
    """Bộ đếm gom trong một lượt duyệt mọi ô."""

    def __init__(self) -> None:
        self.errors: list[str] = []
        self.nonzero: list[str] = []
        self.warnings: list[str] = []
        self.zero_checks: list[str] = []
        self.not_met: list[str] = []
        self.hardcoded: list[str] = []
        self.unregistered: list[str] = []  # ô nền ô nhập chưa khai trong O_NHAP
        self.input_cells = 0
        self.formulas = 0
        self.formulas_empty = 0
        self.assumptions = 0
        self.brackets = 0


def _is_error_value(v: str) -> bool:
    return v.startswith("#") and v.rstrip("!?").upper() in ERROR_VALUES


def _numbers_right_of(row, cell) -> list:
    return [x for x in row if x.column > cell.column and isinstance(x.value, (int, float)) and not isinstance(x.value, bool)]


def _scan_text_cell(scan: _Scan, sheet: str, row, cell, text: str, is_formula: bool) -> None:
    where = f"{sheet}!{cell.coordinate}"
    if _is_error_value(text):
        scan.errors.append(f"{where} = {text}")
    if text.startswith(MISMATCH_PREFIX) or NOT_FULL_TEXT in text or OVERPAID_TEXT in text:
        scan.warnings.append(f"{where} = {text[:60]}")
    if NOT_MET_TEXT in text:
        scan.not_met.append(where)
    if STATUS_ASSUMED in text:
        scan.assumptions += 1
    scan.brackets += text.count(BLANK_BRACKET)
    if any(label in text for label in ZERO_LABELS) and not is_formula:
        numbers = _numbers_right_of(row, cell)
        if not numbers:
            return
        scan.zero_checks.append(where)
        for x in numbers:
            if abs(x.value) >= ZERO_TOLERANCE:
                scan.nonzero.append(f"{sheet}!{x.coordinate} = {x.value:,.0f}  (nhãn: {text[:50]})")


def registered_input_ranges(wb) -> dict[str, list[tuple[int, int, int, int]]]:
    """Đọc sổ ô nhập O_NHAP: sheet -> các vùng (cột đầu, dòng đầu, cột cuối, dòng cuối)."""
    out: dict[str, list[tuple[int, int, int, int]]] = {}
    if SHEET_INPUTS not in wb.sheetnames:
        return out
    for sheet, ref in wb[SHEET_INPUTS].iter_rows(min_row=5, max_col=2, values_only=True):
        if sheet and ref:
            out.setdefault(sheet, []).append(range_boundaries(ref))
    return out


def _is_registered(ranges: list[tuple[int, int, int, int]], cell) -> bool:
    return any(c0 <= cell.column <= c1 and r0 <= cell.row <= r1 for c0, r0, c1, r1 in ranges)


def scan_workbook(path: str | Path) -> _Scan:
    values = openpyxl.load_workbook(path, data_only=True)
    formulas = openpyxl.load_workbook(path, data_only=False)
    scan = _Scan()
    registered = registered_input_ranges(formulas)
    for ws in values.worksheets:
        ranges = registered.get(ws.title, [])
        wf = formulas[ws.title]
        computed_sheet = ws.title not in DATA_SHEETS
        for row in ws.iter_rows():
            for cell in row:
                v = cell.value
                source = wf[cell.coordinate]
                f = source.value
                if has_input_fill(source):
                    scan.input_cells += 1
                    if not _is_registered(ranges, source):
                        scan.unregistered.append(f"{ws.title}!{cell.coordinate}")
                is_formula = isinstance(f, str) and f.startswith("=")
                if is_formula:
                    scan.formulas += 1
                    if v is None:
                        scan.formulas_empty += 1
                elif computed_sheet and cell.column > 1 and is_plain_number(f) and not has_input_fill(source):
                    scan.hardcoded.append(f"{ws.title}!{cell.coordinate} = {f}")
                if isinstance(v, str):
                    _scan_text_cell(scan, ws.title, row, cell, v, is_formula)
    return scan


def check_workbook(path: str | Path) -> GateReport:
    """Chạy các cổng G1–G6 trên một file đã được Excel tính lại."""
    s = scan_workbook(path)
    computed = s.formulas > 0 and s.formulas_empty < s.formulas * 0.5
    gates = (
        GateItem("G1", not s.errors, f"ô lỗi: {len(s.errors)}", tuple(s.errors)),
        GateItem("G2", not s.nonzero and bool(s.zero_checks), f"dòng kiểm chéo: {len(s.zero_checks)}, ô khác 0: {len(s.nonzero)}", tuple(s.nonzero)),
        GateItem("G3", not s.warnings, f"ô báo lệch, chưa đủ hoặc thanh toán vượt: {len(s.warnings)}", tuple(s.warnings)),
        GateItem("G4", computed, f"ô công thức: {s.formulas}, chưa có giá trị lưu: {s.formulas_empty}" + ("" if computed else " — chạy tinh_lai.ps1 -Luu trước")),
        GateItem("G5", not s.hardcoded, f"ô số gõ sẵn ngoài ô nhập ở sheet tính toán: {len(s.hardcoded)}", tuple(s.hardcoded)),
        GateItem("G6", not s.unregistered and s.input_cells > 0, f"ô nhập: {s.input_cells}, chưa khai loại trong {SHEET_INPUTS}: {len(s.unregistered)}", tuple(s.unregistered)),
    )
    return GateReport(gates=gates, assumption_cells=s.assumptions, blank_brackets=s.brackets, not_met_cells=tuple(s.not_met))


def format_report(report: GateReport) -> list[str]:
    """Các dòng in ra màn hình, đúng dạng của cổng gốc."""
    lines: list[str] = []
    for g in report.gates:
        lines.append(("XANH " if g.passed else "ĐỎ   ") + g.code + "  " + g.summary)
        lines.extend("        " + d for d in g.details[:MAX_DETAILS])
    not_met = list(report.not_met_cells)
    lines.append(f"GHI NHẬN  ô có chữ {STATUS_ASSUMED}: {report.assumption_cells}; chỗ ngoặc vuông chưa điền: {report.blank_brackets}; "
                 f"ô {NOT_MET_TEXT} (tuỳ kỳ): {len(not_met)} {not_met[:5]}")
    lines.append("KẾT QUẢ: " + ("ĐẠT" if report.passed else f"CHƯA ĐẠT — {report.failed} cổng đỏ"))
    return lines
