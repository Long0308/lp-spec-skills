# -*- coding: utf-8 -*-
"""Đóng trang báo giá web thành MỘT tệp HTML mở được trên máy khác (không cần thư mục web/, không tải gì từ mạng).

  py -3.13 dong_goi_web.py --du-an da1 --ra "<đường dẫn .html>" [--du-lieu "<tệp .js xuất từ xuat_web.py>"] [--ghi-de]

Nhúng vào một tệp: web/index.html, app/app.css, vendor GSAP, dữ liệu dự án, lõi JS, giao diện và logo.
`--du-lieu` dùng tệp dữ liệu khác web/data/<mã>.js (ví dụ bản vừa xuất từ file Excel mới).
Tệp ra chứa ĐƠN GIÁ và số chào thầu của bản nội bộ: chỉ gửi cho người được xem bản nội bộ.
Từ chối (mã 1) khi trang còn tên dự án, đối tác khác khai ở Project.confidential_names.
Mã thoát: 0 xong · 1 bị từ chối · 2 lỗi đầu vào (thiếu tệp nguồn, tệp ra đã có mà thiếu --ghi-de, trang nguồn sai khuôn).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "core"))

from lp_baogia import load_project  # noqa: E402
from lp_baogia.web_bundle import BundleError, bundle_html, find_confidential  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--du-an", dest="code", required=True, help="mã dự án, vd da1")
    parser.add_argument("--ra", dest="out_path", required=True, help="tệp .html ghi ra")
    parser.add_argument("--du-lieu", dest="data_path", default=None, help="tệp dữ liệu .js khác web/data/<mã>.js")
    parser.add_argument("--ghi-de", dest="overwrite", action="store_true", help="cho ghi đè tệp ra đã có")
    args = parser.parse_args(argv)
    out_path = Path(args.out_path)
    if out_path.exists() and not args.overwrite:
        print(f"LỖI: {out_path} đã có; thêm --ghi-de nếu muốn ghi đè.")
        return 2
    try:
        data_js = Path(args.data_path).read_text(encoding="utf-8") if args.data_path else None
        bundle = bundle_html(SKILL_ROOT / "web", args.code, data_js)
        leaks = find_confidential(bundle.html, load_project(args.code).confidential_names)
    except (BundleError, OSError, AttributeError, ImportError) as error:
        print(f"LỖI: {error}")
        return 2
    if leaks:
        print("TỪ CHỐI: trang còn tên dự án, đối tác khác: " + "; ".join(leaks) + ". Viết lại câu đó ở Project.client_rewrites hoặc trong web/.")
        return 1
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(bundle.html, encoding="utf-8", newline="\n")
    size = out_path.stat().st_size
    print(f"da ghi {out_path} | {size:,} byte | nhúng {len(bundle.inlined)} tệp: {', '.join(bundle.inlined)}")
    print("Lưu ý: tệp chứa đơn giá và số chào thầu của bản nội bộ.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
