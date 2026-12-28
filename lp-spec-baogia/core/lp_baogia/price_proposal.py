# -*- coding: utf-8 -*-
"""Áp bộ đơn giá đề xuất (lời giải MILP của calibration) vào một bản sao của Project để dựng Excel xem trước; không sửa du_an/<mã>.py."""
from __future__ import annotations

import re
from dataclasses import replace
from typing import Mapping

from .project import Project

PROPOSED_STATUS = "Chờ chốt"
_LOCK_CHECK = re.compile(r"^=\{DG\[(\w+)\]\}-\{DG\[(\w+)\]\}$")  # dòng Kiểm "tổng các hệ trừ số chốt"


def _vnd(value: float) -> str:
    return f"{value:,.0f}".replace(",", ".")


def _shared_price(code: str, by_block: Mapping[str, float], own_blocks: set[str]) -> float:
    """Giá chung của một mã khi lời giải tách theo khối: các khối không có đơn giá riêng phải cùng một giá, vì DON_GIA chỉ có một dòng cho chúng."""
    values = {price for block, price in by_block.items() if block not in own_blocks}
    if len(values) != 1:
        raise ValueError(f"đơn giá {code} khác nhau giữa các khối dùng chung một dòng ở DON_GIA ({', '.join(f'{b} {_vnd(p)}' for b, p in by_block.items())}); "
                         "khai đơn giá riêng cho khối (UNIT_PRICE.block_prices) hoặc cân chỉnh với theo_khoi = false")
    return values.pop()


def price_changes(project: Project, prices: Mapping[str, float]) -> dict[str, float]:
    """Mã ở DON_GIA -> giá mới, gồm cả đơn giá riêng của khối và số chốt. `prices` có khoá `mã` hoặc `mã|khối`."""
    now = {r.code: float(r.value) for r in project.unit_price.rows if not isinstance(r.value, str)}
    grouped: dict[str, dict[str, float]] = {}
    for key, price in prices.items():
        code, _, block = key.partition("|")
        grouped.setdefault(code, {})[block] = float(price)
    systems = set(project.system_codes)
    new: dict[str, float] = {}
    for code, by_block in grouped.items():
        own_blocks = {bp.block for bp in project.unit_price.block_prices} if code in systems else set()
        new[code] = by_block[""] if "" in by_block else _shared_price(code, by_block, own_blocks)
        for bp in project.unit_price.block_prices if code in systems else ():
            own = bp.code_of(code)
            if bp.block in by_block:
                new[own] = by_block[bp.block]
            elif now[own] == now[code]:  # đang bằng giá chung thì đi theo giá chung
                new[own] = new[code]
    members = {bp.total_code: [bp.code_of(s) for s in project.system_codes] for bp in project.unit_price.block_prices}
    for check in (project.unit_price.check, *project.unit_price.extra_checks):
        match = _LOCK_CHECK.match(check.formula) if check else None
        if match and match[2] in now:
            new[match[2]] = sum(new.get(c, now[c]) for c in members.get(match[1], list(project.system_codes)))
    return {code: value for code, value in new.items() if value != now[code]}


def apply_prices(project: Project, prices: Mapping[str, float], label: str | None = None) -> Project:
    """Bản sao Project với giá đề xuất; dòng đổi mang trạng thái chờ chốt và ghi giá cũ → giá mới, tiêu đề TONG_HOP và đầu trang mọi form báo giá nói rõ là bản đề xuất."""
    changes = price_changes(project, prices)
    rows = tuple(
        replace(r, value=int(changes[r.code]) if float(changes[r.code]).is_integer() else changes[r.code], status=PROPOSED_STATUS,
                source=f"Đề xuất cân chỉnh giá: {_vnd(float(r.value))} → {_vnd(changes[r.code])}, chưa chốt. {r.source}")
        if r.code in changes else r for r in project.unit_price.rows)
    mark = "BẢN ĐỀ XUẤT CÂN CHỈNH GIÁ, CHƯA CHỐT" + (f" — {label}" if label else "")
    text = replace(project.summary.text, subtitle=f"{mark}. {project.summary.text.subtitle}")
    form = replace(project.quote_form, heading=f"{project.quote_form.heading} — {mark}")  # in riêng một form vẫn thấy là chưa chốt
    return replace(project, unit_price=replace(project.unit_price, rows=rows), summary=replace(project.summary, text=text), quote_form=form)
