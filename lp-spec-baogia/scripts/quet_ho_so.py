# -*- coding: utf-8 -*-
"""Quét một gói hồ sơ bản vẽ → sổ đăng ký (JSON + Markdown).

  py -3.13 quet_ho_so.py "<thư mục gói hồ sơ>" --ra "<thư mục ra>" [--truoc "<so_dang_ky.json lần trước>"]

Mỗi thư mục con cấp 1 là một bộ môn. Với từng bộ môn: đếm PDF (số trang), DWG, RVT, tệp khác;
lấy mã tờ từ tên DWG (vd PD-101, BMS-201, dải BMS-001~003,101~105) và tìm cùng họ mã trong chữ của PDF;
báo mã có trong PDF mà thiếu DWG và ngược lại. Có --truoc thì so với lần quét trước (thêm, mất, đổi).
Chỉ đọc; không sửa gói hồ sơ. Exit 0 luôn; đây là công cụ kê khai, không phải cổng.
Logic nằm ở core/lp_baogia/drawings.py."""
import argparse
import io
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))

from lp_baogia import build_register, write_register  # noqa: E402

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("goi")
    parser.add_argument("--ra", required=True)
    parser.add_argument("--truoc")
    args = parser.parse_args(argv)
    if not os.path.isdir(args.goi):
        sys.exit(f"Không thấy thư mục gói hồ sơ: {args.goi}")
    register = build_register(args.goi, args.truoc)
    lines = write_register(register, args.ra)
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
