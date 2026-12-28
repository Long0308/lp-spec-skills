# -*- coding: utf-8 -*-
"""Xuất chữ và số của một file Excel ra văn bản (mỗi sheet một tệp) và so hai file theo từng ô, để người và giám khảo đọc hết mà không cần mở Excel."""
from __future__ import annotations

from pathlib import Path

import openpyxl

HIDDEN_MARK = " [ẩn]"
Cells = dict[str, dict[str, str]]  # tên sheet -> {địa chỉ ô (kèm dấu dòng ẩn): nội dung}


def read_cells(path: Path) -> Cells:
    """Giá trị đã lưu của mọi ô không trống (file phải qua Excel tính lại); xuống dòng trong ô ghi thành \\n để mỗi ô một dòng."""
    wb = openpyxl.load_workbook(path, data_only=True)
    return {ws.title: {c.coordinate + (HIDDEN_MARK if ws.row_dimensions[c.row].hidden else ""): str(c.value).replace("\n", "\\n")
                       for row in ws.iter_rows() for c in row if c.value is not None} for ws in wb}


def write_dump(path: Path, folder: Path) -> tuple[Path, ...]:
    """Ghi mỗi sheet một tệp .txt, mỗi dòng "ô TAB nội dung"; trả về các tệp đã ghi."""
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for sheet, cells in read_cells(path).items():
        target = folder / f"{sheet.replace(' ', '_')}.txt"
        target.write_text("\n".join(f"{ref}\t{value}" for ref, value in cells.items()) + "\n", encoding="utf-8", newline="\n")
        out.append(target)
    return tuple(out)


def diff_cells(old: Cells, new: Cells) -> tuple[str, ...]:
    """Các ô khác nhau, dạng "Sheet!ô: cũ → mới"; ô chỉ có một bên thì bên kia ghi (trống)."""
    lines = []
    for sheet in dict.fromkeys((*old, *new)):
        a, b = old.get(sheet, {}), new.get(sheet, {})
        lines += [f"{sheet}!{ref}: {a.get(ref, '(trống)')} → {b.get(ref, '(trống)')}" for ref in dict.fromkeys((*a, *b)) if a.get(ref) != b.get(ref)]
    return tuple(lines)
