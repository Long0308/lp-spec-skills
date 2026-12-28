# -*- coding: utf-8 -*-
"""Tên sheet và thứ tự sheet của file báo giá. Tên giữ nguyên tiếng Việt vì
người dùng và công thức Excel tham chiếu tới chúng."""
from __future__ import annotations

from typing import Sequence

SHEET_SUMMARY = "TONG_HOP"
SHEET_GUIDE = "HUONG_DAN"
SHEET_UNIT_PRICE = "DON_GIA"
SHEET_AREA = "DIEN_TICH"
SHEET_AREA_DETAIL = "CHI_TIET_KHU_VUC"
SHEET_QUESTIONS = "CAU_HOI"
SHEET_PROCESS = "QUY_TRINH"
SHEET_COORDINATION = "KE_HOACH_PHOI_HOP"
SHEET_CHECK_KTKC = "KIEM_KTKC"
SHEET_DRAWINGS = "HO_SO_BAN_VE"
SHEET_CONDITIONS = "DIEU_KIEN"
SHEET_PRICE_REFS = "THAM_CHIEU_GIA"
SHEET_PAYMENT = "THANH_TOAN"
SHEET_NOTICE = "THONG_BAO_TT"
SHEET_SCOPE = "PHAM_VI"
SHEET_COMPARE = "SO_SANH"  # đứng SAU PHAM_VI: các sheet giữa HUONG_DAN và PHAM_VI là sheet báo giá
SHEET_ROADMAP = "LO_TRINH"
SHEET_INPUTS = "O_NHAP"  # sheet ẩn: sổ đăng ký ô nhập (sheet, ô, loại, ý nghĩa) cho cổng G6 thử sai

QUOTE_SHEET_PREFIX = "Option"  # quy ước tên sheet báo giá theo form; số phương án và tên cụ thể do dự án khai (xem shape.py)


def default_quote_sheet_name(number: int) -> str:
    """Tên sheet báo giá mặc định của phương án thứ `number` (1, 2, …): "Option 01", "Option 02"…"""
    return f"{QUOTE_SHEET_PREFIX} {number:02d}"


def sheet_order(quote_sheets: Sequence[str], breakdown_sheets: Sequence[str]) -> tuple[str, ...]:
    """Thứ tự sheet trong file cuối cùng (finalize sắp lại theo đây): số sheet báo giá và sheet diễn giải theo số phương án của dự án."""
    return (
        SHEET_SUMMARY, SHEET_GUIDE, *quote_sheets, SHEET_SCOPE, SHEET_COMPARE, SHEET_PAYMENT, SHEET_NOTICE, SHEET_ROADMAP,
        SHEET_UNIT_PRICE, SHEET_AREA, SHEET_AREA_DETAIL,
        *breakdown_sheets,
        SHEET_QUESTIONS, SHEET_PROCESS, SHEET_COORDINATION, SHEET_CHECK_KTKC, SHEET_DRAWINGS, SHEET_CONDITIONS, SHEET_PRICE_REFS,
        SHEET_INPUTS,
    )


def main_sheets(quote_sheets: Sequence[str]) -> frozenset[str]:
    """Sheet trình Chủ đầu tư: tab màu đậm; các sheet còn lại tab màu nhạt."""
    return frozenset((SHEET_SUMMARY, SHEET_GUIDE, *quote_sheets, SHEET_SCOPE, SHEET_COMPARE, SHEET_PAYMENT, SHEET_NOTICE, SHEET_ROADMAP))


# Sheet dữ liệu nguồn / chữ: cổng G5 không đếm số gõ sẵn ở các sheet này.
DATA_SHEETS: frozenset[str] = frozenset(
    (SHEET_UNIT_PRICE, SHEET_AREA, SHEET_DRAWINGS, SHEET_PRICE_REFS, SHEET_QUESTIONS, SHEET_PROCESS,
     SHEET_CHECK_KTKC, SHEET_CONDITIONS, SHEET_SCOPE, SHEET_GUIDE, SHEET_INPUTS)
)
TAB_MAIN = "0B4FD9"
TAB_OTHER = "5B9BF5"
