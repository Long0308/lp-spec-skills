# -*- coding: utf-8 -*-
"""Chạy các luật rút từ lời sửa tay của chủ dự án (core/lp_baogia/rules.py) trên một file
báo giá đã dựng và trên cây mã skill.

  py -3.13 kiem_luat.py "<xlsx>" [--skill <thư mục skill>] [--toi S5] [--luat S1,S4]
  py -3.13 kiem_luat.py --bang-luat            # in bảng luật (Markdown) để ghi references/luat-tu-sua-tay.md

In từng luật XANH/ĐỎ/KHÔNG ĐO kèm số đo; exit 1 nếu có luật đỏ."""
import argparse
import io
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "core"))

from lp_baogia.rules import CheckContext, format_results, rules_markdown, run_rules  # noqa: E402

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("xlsx", nargs="?", help="file báo giá đã dựng (bỏ trống khi chỉ in bảng luật)")
    parser.add_argument("--skill", default=str(SKILL_ROOT), help="thư mục skill (mặc định: thư mục chứa scripts/)")
    parser.add_argument("--toi", dest="upto", help="dừng sau luật này (vòng lặp thêm từng luật)")
    parser.add_argument("--luat", dest="only", help="chỉ chạy các luật, cách nhau bằng dấu phẩy")
    parser.add_argument("--bang-luat", dest="table", action="store_true", help="in bảng luật Markdown rồi thoát")
    args = parser.parse_args(argv)
    if args.table:
        print(rules_markdown())
        return 0
    if not args.xlsx:
        parser.error("cần đường dẫn file báo giá (hoặc --bang-luat)")
    ctx = CheckContext(args.xlsx, args.skill)
    only = tuple(x.strip() for x in args.only.split(",")) if args.only else None
    results = run_rules(ctx, upto=args.upto, only=only)
    for line in format_results(results):
        print(line)
    return 1 if any(r.passed is False for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
