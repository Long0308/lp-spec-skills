# -*- coding: utf-8 -*-
"""Bảng màu, định dạng số và các hàm ghi ô dùng chung cho mọi sheet.

Màu theo bảng Blue Web của hệ thống; mọi sheet đều đi qua `put` để font, căn
lề và viền thống nhất.
"""
from __future__ import annotations

from typing import Sequence

from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

# ---------------------------------------------------------------- màu chữ
TEXT = "0A2540"
MUTED = "5C6795"
ACCENT = "0B4FD9"
BAD = "D00000"
GOOD = "3E8914"
WHITE = "FFFFFF"
DIM = "A9B4C8"  # chữ xám cho dòng ngoài phạm vi (định dạng có điều kiện)

# ---------------------------------------------------------------- nền
FILL_HEADER = PatternFill("solid", fgColor="0B4FD9")
FILL_SECTION = PatternFill("solid", fgColor="EAF2FE")
FILL_INPUT = PatternFill("solid", fgColor="DCEBFF")
FILL_TOTAL = PatternFill("solid", fgColor="F7FAFD")
FILL_DIFF = PatternFill("solid", fgColor="DDF5D0")  # xanh lá nhạt: phần khác nhau giữa hai phương án được so (QUOTE_FORM.compare)

# ---------------------------------------------------------------- viền
THIN = Side(style="thin", color="C9D6EA")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

# ---------------------------------------------------------------- định dạng số
NUM = "#,##0"
NUM2 = "#,##0.00"
NUM0 = "#,##0;-#,##0;0"
NUM1 = "#,##0.0;-#,##0.0;0"
PCT = "0%"
PCT1 = "0.0%"
PCT2 = "0.00%"
DATE = "dd/mm/yyyy"

FONT_NAME = "Arial"


def put(
    ws: Worksheet,
    ref: str,
    value: object = None,
    *,
    bold: bool = False,
    color: str = TEXT,
    fill: PatternFill | None = None,
    fmt: str | None = None,
    align: str = "left",
    border: bool = True,
    size: int = 10,
    italic: bool = False,
    wrap: bool = True,
):
    """Ghi một ô: giá trị (nếu có) + font + căn lề + nền + định dạng số + viền."""
    cell = ws[ref]
    if value is not None:
        cell.value = value
    cell.font = Font(name=FONT_NAME, size=size, bold=bold, color=color, italic=italic)
    cell.alignment = Alignment(horizontal=align, vertical="top" if wrap else "center", wrap_text=wrap)
    if fill:
        cell.fill = fill
    if fmt:
        cell.number_format = fmt
    if border:
        cell.border = BORDER
    return cell


def title(ws: Worksheet, text: str, subtitle: str | None = None, last_col: str = "I") -> None:
    """Tiêu đề sheet ở dòng 1 (và dòng phụ ở dòng 2), gộp ô từ A tới `last_col`."""
    ws.merge_cells(f"A1:{last_col}1")
    put(ws, "A1", text, bold=True, color=ACCENT, size=14, border=False, wrap=False)
    ws.row_dimensions[1].height = 24
    if subtitle:
        ws.merge_cells(f"A2:{last_col}2")
        put(ws, "A2", subtitle, color=MUTED, size=9, border=False)
        ws.row_dimensions[2].height = 30


def header(ws: Worksheet, row: int, labels: Sequence[str]) -> None:
    """Dòng tiêu đề bảng: chữ trắng đậm trên nền xanh, bắt đầu từ cột A."""
    for j, text in enumerate(labels, 1):
        put(ws, f"{get_column_letter(j)}{row}", text, bold=True, color=WHITE, fill=FILL_HEADER, align="center")
    ws.row_dimensions[row].height = 30


def widths(ws: Worksheet, values: Sequence[float]) -> None:
    """Đặt bề rộng cột theo thứ tự từ cột A."""
    for j, w in enumerate(values, 1):
        ws.column_dimensions[get_column_letter(j)].width = w


def fit_height(ws: Worksheet, row: int, texts: Sequence[object], col_widths: Sequence[float]) -> None:
    """Ước chiều cao dòng theo ô dài nhất (số dòng chữ × 13,5 + 4; tối đa 400)."""
    lines = 1
    for text, w in zip(texts, col_widths):
        if text is None:
            continue
        s = str(text)
        n = sum(max(1, -(-len(x) // max(int(w * 1.15), 8))) for x in s.split("\n"))
        lines = max(lines, n)
    ws.row_dimensions[row].height = min(max(15, 13.5 * lines + 4), 400)


def cols(first: int, last: int) -> list[str]:
    """Danh sách chữ cột từ chỉ số `first` tới `last` (1 = A), kể cả hai đầu."""
    return [get_column_letter(j) for j in range(first, last + 1)]
