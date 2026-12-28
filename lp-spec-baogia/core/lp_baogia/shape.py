# -*- coding: utf-8 -*-
"""Hình dạng của một file báo giá: có bao nhiêu phương án, sheet báo giá và sheet diễn giải tên gì, có những hệ cơ điện nào.

Hai nơi cần biết hình dạng và phải ra cùng một kết quả:
- lúc DỰNG (`shape_of_project`): đọc từ dữ liệu dự án (`Project`);
- lúc KIỂM (`shape_of_workbook`): chỉ có file Excel trong tay, đọc ngược từ chính file (vị trí sheet, sổ ô nhập O_NHAP).
Không có hằng "3 phương án" hay "4 hệ cơ điện" ở đâu trong core: mọi con số này đến từ dữ liệu dự án."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence

from openpyxl.workbook.workbook import Workbook

from .input_kinds import KIND_POSITIVE
from .names import SHEET_AREA, SHEET_AREA_DETAIL, SHEET_GUIDE, SHEET_INPUTS, SHEET_QUESTIONS, SHEET_SCOPE, SHEET_UNIT_PRICE, default_quote_sheet_name
from .project import Project

BASE_PRICE_CODES = ("KT", "KC")  # đơn giá xây dựng (kiến trúc, kết cấu); các mã bắt buộc còn lại là hệ cơ điện
REGISTER_FIRST_ROW = 5  # dòng đầu của sổ O_NHAP (khớp sheets/finalize.py)
_NUMBER_WORDS = {1: "một", 2: "hai", 3: "ba", 4: "bốn", 5: "năm", 6: "sáu", 7: "bảy", 8: "tám", 9: "chín", 10: "mười"}


@dataclass(frozen=True)
class ProjectShape:
    """Số phương án và hệ cơ điện của một file báo giá."""

    quote_sheets: tuple[str, ...]  # sheet báo giá theo form, theo thứ tự phương án
    breakdown_sheets: tuple[str, ...]  # sheet diễn giải của từng phương án, cùng thứ tự
    system_codes: tuple[str, ...]  # mã đơn giá từng hệ cơ điện, theo thứ tự ở DON_GIA (đọc từ file) hoặc trên form (đọc từ dự án)

    @property
    def n_options(self) -> int:
        return len(self.quote_sheets)

    @property
    def required_codes(self) -> tuple[str, ...]:
        """Đơn giá bắt buộc phải có số dương: kiến trúc, kết cấu và từng hệ cơ điện."""
        return (*BASE_PRICE_CODES, *self.system_codes)

    def problems(self) -> list[str]:
        """Chỗ file tự mâu thuẫn về số phương án (thiếu hay thừa một sheet)."""
        out: list[str] = []
        if not self.quote_sheets:
            out.append("không có sheet báo giá nào giữa HUONG_DAN và PHAM_VI")
        if len(self.breakdown_sheets) != len(self.quote_sheets):
            out.append(f"{len(self.quote_sheets)} sheet báo giá nhưng {len(self.breakdown_sheets)} sheet diễn giải")
        return out


def number_word(n: int) -> str:
    """Số đếm bằng chữ (1 → "một", 4 → "bốn"); quá 10 thì giữ chữ số."""
    return _NUMBER_WORDS.get(n, str(n))


def list_words(items: Sequence[object], last_joiner: str = "hoặc") -> str:
    """"1, 2 hoặc 3"; một phần tử thì chỉ phần tử đó; hai phần tử "1 hoặc 2"."""
    texts = [str(x) for x in items]
    if len(texts) <= 1:
        return "".join(texts)
    return f"{', '.join(texts[:-1])} {last_joiner} {texts[-1]}"


def quote_sheet_names(project: Project) -> tuple[str, ...]:
    """Tên sheet báo giá của từng phương án: tên dự án khai, trống thì "Option 01", "Option 02"…"""
    return tuple(o.sheet_name or default_quote_sheet_name(k) for k, o in enumerate(project.quote_form.options, 1))


def shape_of_project(project: Project) -> ProjectShape:
    return ProjectShape(quote_sheets=quote_sheet_names(project), breakdown_sheets=tuple(o.sheet_name for o in project.options),
                        system_codes=project.system_codes)


# ---------------------------------------------------------------- đọc ngược từ file
def _between(names: Sequence[str], first: str, last: str) -> tuple[str, ...]:
    if first not in names or last not in names or names.index(first) >= names.index(last):
        return ()
    return tuple(names[names.index(first) + 1: names.index(last)])


def _required_codes_of(wb: Workbook) -> tuple[str, ...]:
    """Mã đơn giá bắt buộc dương theo sổ O_NHAP: dòng của DON_GIA có loại `bat_buoc_duong`, nhãn dạng "<mã>: <tên>"."""
    if SHEET_INPUTS not in wb.sheetnames:
        return ()
    rows = wb[SHEET_INPUTS].iter_rows(min_row=REGISTER_FIRST_ROW, max_col=4, values_only=True)
    return tuple(str(label).split(":", 1)[0] for sheet, _ref, kind, label in rows
                 if sheet == SHEET_UNIT_PRICE and kind == KIND_POSITIVE and isinstance(label, str) and ":" in label)


def shape_of_workbook(wb: Workbook) -> ProjectShape:
    """Hình dạng đọc từ chính file: sheet báo giá nằm giữa HUONG_DAN và PHAM_VI, sheet diễn giải giữa DIEN_TICH và CAU_HOI (trừ CHI_TIET_KHU_VUC)
    (thứ tự do finalize sắp), hệ cơ điện là các đơn giá bắt buộc của sổ O_NHAP ngoài KT, KC."""
    names = list(wb.sheetnames)
    required = _required_codes_of(wb)
    breakdown = tuple(n for n in _between(names, SHEET_AREA, SHEET_QUESTIONS) if n != SHEET_AREA_DETAIL)
    # đơn giá riêng theo khối (P_HAM) cũng là số bắt buộc dương nhưng không phải một hệ mới
    systems = tuple(c for c in required if c not in BASE_PRICE_CODES and c.rsplit("_", 1)[0] not in set(required) - {c})
    return ProjectShape(quote_sheets=_between(names, SHEET_GUIDE, SHEET_SCOPE), breakdown_sheets=breakdown, system_codes=systems)


def _split_numbered(names: Sequence[str]) -> tuple[str, list[str]] | None:
    """Tách tiền tố chung và đuôi số của các tên ("Option 01", "Option 02" → "Option ", ["01", "02"]); None khi không có dạng đó."""
    parts = [re.fullmatch(r"(.*?)(\d+)", n) for n in names]
    if not names or any(m is None for m in parts) or len({m.group(1) for m in parts if m}) != 1:
        return None
    return parts[0].group(1), [m.group(2) for m in parts if m]


def option_sheets_label(names: Sequence[str]) -> str:
    """Nhãn gộp các sheet báo giá: "Option 01, 02, 03"; tên không theo dạng đánh số thì liệt kê đủ."""
    split = _split_numbered(names)
    return f"{split[0]}{', '.join(split[1])}" if split else ", ".join(names)


def breakdown_range_label(names: Sequence[str]) -> str:
    """Nhãn dải sheet diễn giải: "DIEN_GIAI_OP1..3"; một sheet thì tên sheet; không đánh số liên tục thì liệt kê đủ."""
    split = _split_numbered(names)
    if len(names) == 1:
        return names[0]
    if split and [int(x) for x in split[1]] == list(range(int(split[1][0]), int(split[1][0]) + len(names))):
        return f"{split[0]}{split[1][0]}..{split[1][-1]}"
    return ", ".join(names)


__all__ = ["BASE_PRICE_CODES", "ProjectShape", "breakdown_range_label", "list_words", "number_word", "option_sheets_label", "quote_sheet_names",
           "shape_of_project", "shape_of_workbook"]
