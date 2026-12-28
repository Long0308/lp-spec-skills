# -*- coding: utf-8 -*-
"""Đối chiếu tổng từng phương án giữa file nội bộ, bản gửi Chủ đầu tư và web; kiểm luôn dữ liệu web đang dùng có cũ không.

  py -3.13 doi_chieu_tong.py --du-an da1 --noi-bo <xlsx đã tính lại> --ban-gui <xlsx> --du-lieu-web <js vừa xuất> [--trang-web <html một tệp>]

Mã thoát: 0 mọi nơi khớp · 1 có chỗ lệch hoặc dữ liệu web cũ · 2 thiếu, hỏng đầu vào."""
import argparse
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "core"))

from lp_baogia import load_project  # noqa: E402
from lp_baogia.shape import shape_of_project  # noqa: E402
from lp_baogia.totals_check import check_bundle_contains, check_export_current, check_web_data_fresh, compare_totals, excel_totals, web_totals  # noqa: E402
from lp_baogia.web_export import export_project, render_js  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--du-an", dest="code", required=True)
    parser.add_argument("--noi-bo", dest="internal", required=True)
    parser.add_argument("--ban-gui", dest="client", required=True)
    parser.add_argument("--du-lieu-web", dest="web_data", required=True)
    parser.add_argument("--trang-web", dest="bundle")
    args = parser.parse_args(argv)
    project = load_project(args.code)
    sheets = shape_of_project(project).quote_sheets
    try:
        base = excel_totals(Path(args.internal), sheets)
        others = {"bản gửi": excel_totals(Path(args.client), sheets), "web": web_totals(SKILL_ROOT / "web" / "core" / "bao-gia-core.js", Path(args.web_data))}
        lines = compare_totals("file nội bộ", base, others)
        lines.append(check_export_current(Path(args.web_data), render_js(export_project(project)), args.code))
        lines.append(check_web_data_fresh(Path(args.web_data), SKILL_ROOT / "web" / "data" / f"{args.code}.js", args.code))
        if args.bundle:
            lines.append(check_bundle_contains(Path(args.bundle), Path(args.web_data)))
    except (OSError, ValueError) as e:
        print(f"LỖI ĐẦU VÀO: {e}")
        return 2
    for i, (subtotal, vat, total) in enumerate(base, 1):
        print(f"PA{i}: chưa VAT {subtotal:,.0f} · VAT {vat:,.0f} · gồm VAT {total:,.0f}")
    for line in lines:
        print(("XANH  " if line.ok else "ĐỎ    ") + line.text)
    passed = all(line.ok for line in lines)
    print("KẾT QUẢ: ĐẠT" if passed else "KẾT QUẢ: ĐỎ")
    return 0 if passed else 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
