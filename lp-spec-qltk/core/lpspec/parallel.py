# -*- coding: utf-8 -*-
"""Chạy việc song song cho an toàn: số tiến trình theo bộ nhớ còn cấp được, và lỗi của tiến trình con về tới tiến trình gốc còn nguyên tên việc, chỗ hỏng.

Hai sự cố thật ngày 24/12/2026 là lý do có mô-đun này:
  1. Mười hai tiến trình dựng tờ trên máy còn 15 GB trống: chạy 10 phút thì MemoryError, không tệp nào ra.
  2. Một việc trong tiến trình con ném lỗi của thư viện PDF. Lỗi đó giữ đối tượng không gửi được giữa các tiến trình, nên tiến trình gốc chỉ thấy
     "cannot pickle 'SwigPyObject'", mất tên tờ và nguyên nhân; ba lượt chạy 5 đến 29 phút hỏng mà không biết vì sao.

  free_memory_gb()                     bộ nhớ còn cấp được (GB), None nếu không đo được
  safe_workers(want, free_gb, each_gb) số tiến trình không vượt bộ nhớ còn trống
  pool(max_workers, each_gb)           bộ chạy song song dùng cho MỌI bước của lõi: số tiến trình không vượt bộ nhớ, mọi việc đều đi qua guarded
  guard(fn)                            bọc một hàm cấp mô-đun để chạy trong tiến trình con: lỗi nào cũng thành RuntimeError mang tên việc, tham số đầu, chỗ hỏng;
                                       kết quả không gửi được giữa các tiến trình cũng báo rõ phần tử nào
  guarded(fn, *args)                   thân của guard, gọi thẳng được
  unportable(value)                    đường tới phần tử đầu tiên không gửi được giữa các tiến trình, hoặc None
"""
from __future__ import annotations

import functools
import os
import pickle
import traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

WORKER_GB = 2.5      # bộ nhớ dành cho một tiến trình dựng tờ (PDF có chú thích, ảnh nền, tệp nhiều layout)


def free_memory_gb() -> float | None:
    """Bộ nhớ còn cấp được (GB) trên Windows: số nhỏ hơn giữa RAM còn trống và phần cấp phát còn lại của hệ. Hệ khác hoặc không đo được thì trả None."""
    try:
        import ctypes

        class Status(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong), *((name, ctypes.c_ulonglong) for name in ("total", "avail", "total_commit", "avail_commit", "total_virtual", "avail_virtual", "extended"))]
        st = Status()
        st.length = ctypes.sizeof(Status)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
            return None
        return min(st.avail, st.avail_commit) / 2 ** 30
    except (AttributeError, OSError):
        return None


def safe_workers(want: int, free_gb: float | None = None, each_gb: float = WORKER_GB) -> int:
    """Số tiến trình chạy song song không vượt bộ nhớ còn trống: mỗi tiến trình cần `each_gb`, ít nhất một tiến trình. Không đo được bộ nhớ thì giữ số được xin."""
    free = free_memory_gb() if free_gb is None else free_gb
    return max(1, int(want)) if free is None else max(1, min(int(want), int(free // each_gb)))


def unportable(value, path: str = "kết quả", depth: int = 0) -> str | None:
    """Đường tới phần tử đầu tiên không gửi được giữa các tiến trình (không pickle được), ví dụ "kết quả['cad']['new']['axes'][0]". Gửi được hết thì trả None."""
    try:
        pickle.dumps(value)
        return None
    except Exception:
        pass
    if depth < 8:
        if isinstance(value, dict):
            for key, item in value.items():
                found = unportable(item, f"{path}[{key!r}]", depth + 1)
                if found:
                    return found
        elif isinstance(value, (list, tuple, set, frozenset)):
            for i, item in enumerate(value):
                found = unportable(item, f"{path}[{i}]", depth + 1)
                if found:
                    return found
    return f"{path} (kiểu {type(value).__name__})"


def _name(fn) -> str:
    """Tên việc: gỡ các lớp functools.partial (bộ chạy song song gói hàm thật vào partial khi chia lô)."""
    while isinstance(fn, functools.partial):
        fn = fn.args[0] if fn.args and callable(fn.args[0]) else fn.func
    return getattr(fn, "__name__", type(fn).__name__)


def _brief(args: tuple) -> str:
    """Tham số nhận diện việc: vài chuỗi, số đầu tiên tìm thấy trong tham số (kể cả nằm trong bộ, danh sách hai tầng), cắt ngắn."""
    flat = []
    for a in args:
        for x in (a if isinstance(a, (tuple, list)) else (a,)):
            flat.extend(x if isinstance(x, (tuple, list)) else (x,))
    out = [str(a)[-60:] if isinstance(a, (str, Path)) else repr(a) for a in flat if isinstance(a, (str, int, float, Path)) and not isinstance(a, bool)][:2]
    return ", ".join(out)


def guarded(fn, *args, _check: bool = True, **kwargs):
    """Gọi `fn(*args, **kwargs)` trong tiến trình con. Lỗi nào cũng đổi thành RuntimeError chỉ gồm chữ: tên hàm, tham số nhận diện, loại lỗi, nguyên văn, tệp và dòng hỏng.

    `_check`: thử gửi kết quả; nếu có phần tử không gửi được giữa các tiến trình thì báo đúng phần tử đó thay vì để bộ chạy song song báo "cannot pickle".
    """
    try:
        result = fn(*args, **kwargs)
    except Exception as exc:
        where = traceback.extract_tb(exc.__traceback__)[-1]
        raise RuntimeError(f"{_name(fn)}({_brief(args)}): {type(exc).__name__}: {exc} (tại {Path(where.filename).name}:{where.lineno}, hàm {where.name})") from None
    bad = unportable(result) if _check else None
    if bad:
        raise RuntimeError(f"{_name(fn)}({_brief(args)}): kết quả không gửi được về tiến trình gốc, phần tử {bad}")
    return result


class GuardedPool(ProcessPoolExecutor):
    """ProcessPoolExecutor mà việc nào cũng đi qua `guarded`: `submit` và `map` dùng như cũ, lỗi về tới tiến trình gốc là RuntimeError có tên việc và chỗ hỏng."""

    def submit(self, fn, /, *args, **kwargs):
        return super().submit(guarded, fn, *args, _check=False, **kwargs)     # không thử gửi kết quả hai lần: kết quả lớn (ảnh, bảng) sẽ tốn thời gian


def pool(max_workers: int | None = None, each_gb: float = WORKER_GB, **kw) -> GuardedPool:
    """Bộ chạy song song của lõi. Số tiến trình là số nhỏ hơn giữa số được xin và số bộ nhớ còn cấp được cho phép (mỗi tiến trình `each_gb`)."""
    return GuardedPool(safe_workers(max_workers or os.cpu_count() or 4, each_gb=each_gb), **kw)


def guard(fn):
    """Bọc một hàm cấp mô-đun để đưa vào ProcessPoolExecutor: `ex.map(guard(build_sheet), …)`."""
    return functools.partial(guarded, fn)
