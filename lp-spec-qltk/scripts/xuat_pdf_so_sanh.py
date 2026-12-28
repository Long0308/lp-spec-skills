# -*- coding: utf-8 -*-
"""Xuất PDF SO SÁNH HAI BÊN cho mọi cặp của một job. Lõi nằm ở lpspec.products.build_split.

Dùng:  python scripts/xuat_pdf_so_sanh.py --job <tên job hoặc thư mục job> [--only <khoá,khoá>] [--workers 6] [--force]
Tương đương:  python -m lpspec --job <tên job> hai-ben
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))

from lpspec import products  # noqa: E402
from lpspec.config import OUT_DIR  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True)
    ap.add_argument("--only", default="")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    job = Path(a.job) if Path(a.job).is_dir() else OUT_DIR / a.job
    try:
        r = products.build_split(job, a.workers, [k.strip() for k in a.only.split(",") if k.strip()] or None, a.force)
    except (FileNotFoundError, KeyError) as exc:
        print("LỖI:", exc)
        return 2
    return 1 if r["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
