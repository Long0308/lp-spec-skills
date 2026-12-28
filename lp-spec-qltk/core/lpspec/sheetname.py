# -*- coding: utf-8 -*-
"""Tách số hiệu bản vẽ từ tên file và từ chuỗi bất kỳ.

Mẫu đã gặp thật trong hai bộ phát hành (đo 22/12/2026):
  PRJ-E-00003-GEN-1 · PRJ-E-00402.1-GEN-0 · M-00001-GEN-00 · M-001301-GEN · M-10107.1-ZNA
  PRJ-R-10110-ZNA-1 Level 23 · R-11124-ZNA-1 Technical roof_FHC · PRJ-P-10102-ZNA.O-1
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass

# bộ môn - số (có thể .1) - khu (có thể .O) - lần phát hành (tuỳ chọn)
_CORE = r"(?:(PRJ)-)?([A-Z])-(\d{5,6}(?:\.\d+)?)-([A-Z]{2,4}(?:\.[A-Z])?)(?:-(\d{1,2}))?"
FILE_RE = re.compile(r"^" + _CORE + r"(?:[ _]+(.*))?$")
ANY_RE = re.compile(r"(?<![A-Z0-9-])" + _CORE + r"(?![A-Z0-9])")

DISCIPLINE_BY_LETTER = {"E": "Điện / ELV", "M": "HVAC", "P": "Cấp thoát nước", "R": "Chữa cháy / Báo cháy"}

# thư mục -> nhóm hệ thống (chuẩn hoá tên hai bộ phát hành về cùng một nhãn)
GROUP_BY_FOLDER = {
    "electrical": "Điện",
    "elv": "ELV",
    "fire": "Chữa cháy",
    "fire and gas": "Chữa cháy",
    "hvac": "HVAC",
    "plumbing": "Cấp thoát nước",
}


@dataclass
class SheetId:
    raw: str            # tên gốc (không đuôi)
    prefix: str         # "PRJ" hoặc ""
    letter: str         # E / M / P / R
    number: str         # "10108.1"
    zone: str           # GEN / ZNA / ZNB / BAS / ZNA.O
    rev: str            # "1", "00", "" nếu tên file không ghi
    suffix: str         # phần chữ sau số hiệu ("Level 23", "Technical roof_FHC")
    key: str            # khoá ghép cặp: "M-10108.1-ZNA"
    ok: bool            # tên file có đúng mẫu không

    def to_dict(self) -> dict:
        return asdict(self)


def parse_filename(stem: str) -> SheetId:
    m = FILE_RE.match(stem.strip())
    if not m:
        return SheetId(stem, "", "", "", "", "", "", stem.upper(), False)
    prefix, letter, number, zone, rev, suffix = m.groups()
    key = f"{letter}-{number}-{zone}"
    return SheetId(stem, prefix or "", letter, number, zone, rev or "", (suffix or "").strip(), key, True)


def find_all(text: str) -> list[str]:
    """Mọi số hiệu bản vẽ xuất hiện trong một chuỗi, trả về dạng khoá ghép cặp."""
    out = []
    for m in ANY_RE.finditer(text.upper()):
        _, letter, number, zone, _ = m.groups()
        out.append(f"{letter}-{number}-{zone}")
    return out


def group_of(rel_path: str) -> str:
    parts = [p.lower() for p in rel_path.replace("\\", "/").split("/")]
    for p in parts:
        if p in GROUP_BY_FOLDER:
            return GROUP_BY_FOLDER[p]
    return "Khác"
