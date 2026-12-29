# -*- coding: utf-8 -*-
"""Phần dùng chung của máy: tìm AutoCAD, chia việc theo bộ nhớ. Chỉ gọi lại lõi lpspec, không có bản riêng."""
from __future__ import annotations

from pathlib import Path

from ..parallel import pool, safe_workers


def accoreconsole() -> Path | None:
    """accoreconsole.exe theo bộ tìm của lõi (biến LPSPEC_ACCORECONSOLE, không thì bản AutoCAD mới nhất)."""
    from ..cad_shopdrawing_sheet import converter
    return converter()


def pmap(fn, items: list, want: int = 8, each_gb: float = 2.5) -> list:
    """Chạy fn trên từng phần tử trong tiến trình con, giữ thứ tự. Một phần tử thì chạy thẳng."""
    items = list(items)
    if len(items) < 2:
        return [fn(x) for x in items]
    with pool(min(want, len(items)), each_gb) as ex:
        return list(ex.map(fn, items))


__all__ = ["accoreconsole", "pmap", "pool", "safe_workers"]
