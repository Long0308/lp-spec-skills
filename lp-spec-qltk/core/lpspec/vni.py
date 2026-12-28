# -*- coding: utf-8 -*-
"""Nạp bảng giải mã VNI từ CHỖ DUY NHẤT (lpopenbim-ai/core/vni.py).

Không giữ bảng tra thứ hai ở đây. Thứ tự nạp: nguồn gốc -> bản sao nguyên byte trong vendor/.
Nếu cả hai đều thiếu thì KHÔNG giải mã và gắn cờ, tuyệt đối không đoán.
"""
from __future__ import annotations

import importlib.util
import re
from functools import lru_cache

from .config import VNI_SOURCE, VNI_VENDORED

_AUTOCAD_CODES = (
    (re.compile(r"%%[uUoO]"), ""),      # %%U gạch chân, %%O gạch trên
    (re.compile(r"%%[cC]"), "Ø"),       # %%C ký hiệu đường kính
    (re.compile(r"%%[dD]"), "°"),
    (re.compile(r"%%[pP]"), "±"),
    (re.compile(r"%%%"), "%"),
)


@lru_cache(maxsize=1)
def _module():
    for path in (VNI_SOURCE, VNI_VENDORED):
        if path.is_file():
            spec = importlib.util.spec_from_file_location("lpspec_vni_impl", path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod, str(path)
    return None, ""


def source_path() -> str:
    return _module()[1]


def strip_autocad_codes(s: str) -> str:
    for pat, rep in _AUTOCAD_CODES:
        s = pat.sub(rep, s)
    return s


def decode(s: str) -> tuple[str, bool]:
    """Trả (chuỗi đã giải mã, còn_sót). còn_sót=True nghĩa là phải đưa người duyệt."""
    s = strip_autocad_codes(s)
    mod, _ = _module()
    if mod is None:
        return s, False
    if not mod.co_ve_la_vni(s):
        return s, False
    out = mod.giai_ma(s)
    return out, bool(mod.con_sot(out))
