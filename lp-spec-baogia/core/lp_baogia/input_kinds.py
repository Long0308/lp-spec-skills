# -*- coding: utf-8 -*-
"""Các loại ô nhập khai trong sổ O_NHAP (cổng G6 và máy thử sai đọc). Tách riêng để shape.py (đọc ngược hình dạng file) và
context.py (trạng thái dựng) cùng dùng mà không nhập vòng."""
from __future__ import annotations

KIND_POSITIVE = "bat_buoc_duong"  # phải là số > 0 (đơn giá bắt buộc, diện tích tầng)
KIND_NON_NEGATIVE = "khong_am"  # số ≥ 0 (PKT, phát sinh, mục E, khấu trừ, số căn, số ngày…)
KIND_RATIO = "ty_le_0_1"  # 0..1 (% thực hiện, mốc, tỷ lệ đợt, hệ số giảm, bảng tỷ lệ Option)
KIND_TAX = "thue"  # 0..VAT_MAX
KIND_DATE = "ngay"  # ngày; không vào tiền
KIND_CHOICE = "chon"  # danh sách (phương án, kỳ, loại đợt)
KIND_TEXT = "chu"  # văn bản tự do
INPUT_KINDS: tuple[str, ...] = (KIND_POSITIVE, KIND_NON_NEGATIVE, KIND_RATIO, KIND_TAX, KIND_DATE, KIND_CHOICE, KIND_TEXT)
NUMERIC_KINDS: frozenset[str] = frozenset((KIND_POSITIVE, KIND_NON_NEGATIVE, KIND_RATIO, KIND_TAX))
