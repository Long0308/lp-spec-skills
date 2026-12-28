# -*- coding: utf-8 -*-
"""Đọc bảng NHÂN LỰC của sheet LO_TRINH trong file Excel báo giá, trả về bộ số đúng dạng
tệp nhân lực JSON của scripts/xep_lich.py (du_an/<mã>_nhan_luc.json).

Ô được tìm theo SỔ Ô NHẬP (sheet ẩn O_NHAP) và nhãn của ô, không theo địa chỉ gõ cứng, nên
dựng lại file với bảng dời dòng thì vẫn đọc đúng. Nhãn dùng chung giữa nơi ghi (sheets/roadmap.py)
và nơi đọc (tệp này) nên chỉ định nghĩa một lần ở đây.

Không tự điền: ô để trống đọc ra None; nơi gọi quyết định thiếu trường nào thì dừng."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter, range_boundaries
from openpyxl.utils.datetime import from_excel

from .names import SHEET_INPUTS, SHEET_ROADMAP

# ---------------------------------------------------------------- nhãn ô nhập (khớp sổ O_NHAP)
LABEL_START = "Ngày bắt đầu lộ trình"
LABEL_HOLIDAYS = "Ngày nghỉ lễ, Tết"
LABEL_REPEAT = "Hệ số lặp tầng điển hình (0–1)"
LABEL_RISER = "Ngày công cho một gói trục đứng"
PRODUCTIVITY_PREFIX = "Năng suất bộ môn "
PEOPLE_PREFIX = "Số người bộ môn "
CODE_PATTERN = re.compile(r"^(Năng suất|Số người) bộ môn ([^:\s]+):")
REGISTER_FIRST_ROW = 5  # dòng đầu của sổ O_NHAP (khớp sheets/finalize.py)
EXCEL_DATE_MIN = 36526  # 01/01/2000, cùng ngưỡng kiểm tra nhập ngày của LO_TRINH

# tên trường trong tệp nhân lực JSON (xep_lich dùng đúng các tên này khi liệt kê trường thiếu)
FIELD_PRODUCTIVITY = "nang_suat_m2_nguoi_ngay"
FIELD_PEOPLE = "so_nguoi"
FIELD_START = "ngay_bat_dau"
FIELD_HOLIDAYS = "ngay_nghi"
FIELD_REPEAT = "he_so_lap"
FIELD_RISER = "truc_dung_ngay_cong"


def productivity_label(code: str, name: str) -> str:
    """Nhãn sổ ô nhập cho năng suất của một bộ môn; đọc ngược mã bằng CODE_PATTERN."""
    return f"{PRODUCTIVITY_PREFIX}{code}: {name} (m² sàn mỗi người mỗi ngày)"


def people_label(code: str, name: str) -> str:
    return f"{PEOPLE_PREFIX}{code}: {name}"


@dataclass(frozen=True)
class ExcelStaffing:
    """Số nhân lực đọc từ Excel, giữ nguyên giá trị ô (None = để trống). Chưa kiểm hợp lệ: gọi `problems`."""

    productivity: Mapping[str, Any]  # mã bộ môn -> năng suất
    people: Mapping[str, Any]  # mã bộ môn -> số người
    start: Any
    holidays: tuple[Any, ...]  # chỉ các ô có giá trị
    repeat_factor: Any
    riser_person_days: Any
    cells: Mapping[str, str] = field(default_factory=dict)  # tên trường JSON -> địa chỉ ô (để chỉ chỗ nhập)

    @property
    def has_table(self) -> bool:
        """False khi file dựng bằng bản mã cũ, chưa có bảng NHÂN LỰC."""
        return bool(self.productivity or self.people)

    def to_raw(self) -> dict[str, Any]:
        """Dạng dict của tệp nhân lực JSON; ô trống = None. Vùng ngày nghỉ để trống = [] (không trừ ngày lễ nào), đúng nghĩa
        ghi trên sheet: WORKDAY của sheet cũng không trừ gì khi vùng này trống, nên lịch chi tiết và sheet nói cùng một điều."""
        dates = [_as_date(v) for v in self.holidays]
        return {
            FIELD_PRODUCTIVITY: dict(self.productivity), FIELD_PEOPLE: dict(self.people),
            FIELD_START: _iso(self.start), FIELD_HOLIDAYS: [d.isoformat() for d in dates if d],
            FIELD_REPEAT: self.repeat_factor, FIELD_RISER: self.riser_person_days, "quan_he_them": [],
        }

    def where(self, field_name: str) -> str:
        """Địa chỉ ô của một trường (ví dụ "nang_suat_m2_nguoi_ngay.KT" -> "LO_TRINH!D20"); không biết thì chuỗi rỗng."""
        return self.cells.get(field_name, "")

    def problems(self, codes: Sequence[str] | None = None, need_riser: bool = True) -> list[str]:
        """Giá trị đã nhập nhưng sai (chữ, ≤ 0, số người lẻ, hệ số ngoài 0–1…); ô trống không tính. `codes` giới hạn bộ môn cần xét."""
        out: list[str] = []
        wanted = set(codes) if codes is not None else None
        for code, value in self.productivity.items():
            if (wanted is None or code in wanted) and value is not None and not (_is_number(value) and value > 0):
                out.append(f"{FIELD_PRODUCTIVITY}.{code}: phải là số > 0, đang là {value!r}")
        for code, value in self.people.items():
            if (wanted is None or code in wanted) and value is not None and not (_is_number(value) and value >= 1 and float(value) == int(value)):
                out.append(f"{FIELD_PEOPLE}.{code}: phải là số nguyên ≥ 1, đang là {value!r}")
        if self.start is not None and _as_date(self.start) is None:
            out.append(f"{FIELD_START}: phải là ngày, đang là {self.start!r}")
        out += [f"{FIELD_HOLIDAYS}: ô {v!r} không phải ngày" for v in self.holidays if _as_date(v) is None]
        if self.repeat_factor is not None and not (_is_number(self.repeat_factor) and 0 <= self.repeat_factor <= 1):
            out.append(f"{FIELD_REPEAT}: phải trong 0–1, đang là {self.repeat_factor!r}")
        if need_riser and self.riser_person_days is not None and not (_is_number(self.riser_person_days) and self.riser_person_days >= 0):
            out.append(f"{FIELD_RISER}: phải là số ≥ 0, đang là {self.riser_person_days!r}")
        return out


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _as_date(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if _is_number(value) and value > EXCEL_DATE_MIN:
        return from_excel(value).date()
    return None


def _iso(value: Any) -> Any:
    """Ngày -> "YYYY-MM-DD"; ô trống -> None; giá trị lạ giữ nguyên để `problems` báo."""
    d = _as_date(value)
    return d.isoformat() if d else value


def _cells_of(ref: str) -> list[str]:
    c0, r0, c1, r1 = range_boundaries(ref)
    return [f"{get_column_letter(c)}{r}" for r in range(r0, r1 + 1) for c in range(c0, c1 + 1)]


def extract_staffing(register: Iterable[Sequence[Any]], cell_value: Callable[[str, str], Any]) -> ExcelStaffing:
    """Hàm thuần: `register` là các dòng (sheet, ô, loại, nhãn) của sổ O_NHAP; `cell_value(sheet, địa chỉ)` trả giá trị ô."""
    productivity: dict[str, Any] = {}
    people: dict[str, Any] = {}
    holidays: list[Any] = []
    cells: dict[str, str] = {}
    scalars: dict[str, Any] = {FIELD_START: None, FIELD_REPEAT: None, FIELD_RISER: None}
    scalar_labels = {LABEL_START: FIELD_START, LABEL_REPEAT: FIELD_REPEAT, LABEL_RISER: FIELD_RISER}
    for row in register:
        sheet, ref, label = (row[0], row[1], row[3]) if len(row) >= 4 else (None, None, None)
        if sheet != SHEET_ROADMAP or not ref or not isinstance(label, str):
            continue
        where = f"{sheet}!{ref}"
        match = CODE_PATTERN.match(label)
        if match:
            kind, code = match.groups()
            target, key = (productivity, FIELD_PRODUCTIVITY) if kind == "Năng suất" else (people, FIELD_PEOPLE)
            target[code] = cell_value(sheet, ref)
            cells[f"{key}.{code}"] = where
        elif label in scalar_labels:
            scalars[scalar_labels[label]] = cell_value(sheet, ref)
            cells[scalar_labels[label]] = where
        elif label == LABEL_HOLIDAYS:
            holidays += [v for v in (cell_value(sheet, c) for c in _cells_of(ref)) if v is not None]
            cells[FIELD_HOLIDAYS] = where
    return ExcelStaffing(productivity, people, scalars[FIELD_START], tuple(holidays), scalars[FIELD_REPEAT], scalars[FIELD_RISER], cells)


def read_staffing_excel(path: str | Path) -> ExcelStaffing:
    """Mở file Excel (nên là bản đã qua Excel tính lại và lưu) và đọc bảng NHÂN LỰC của LO_TRINH. Thiếu sheet thì báo rõ."""
    wb = load_workbook(Path(path), data_only=True)
    try:
        missing = [s for s in (SHEET_INPUTS, SHEET_ROADMAP) if s not in wb.sheetnames]
        if missing:
            raise ValueError(f"{path}: không có sheet {missing}; đây không phải file báo giá do lap_bao_gia.py dựng")
        register = list(wb[SHEET_INPUTS].iter_rows(min_row=REGISTER_FIRST_ROW, max_col=4, values_only=True))
        return extract_staffing(register, lambda sheet, ref: wb[sheet][ref].value)
    finally:
        wb.close()
