# -*- coding: utf-8 -*-
"""Xuất dữ liệu dự án từ du_an/<mã>.py sang khuôn JS của web (LP_DU_AN[<mã>] + module.exports).

  py -3.13 xuat_web.py --du-an da1 [--ra "<đường dẫn .js>"]

Mặc định ghi web/data/<mã>.js. Chỉ ghi đè tệp web/data khi đã so sánh sâu với bản hiện có
(tests/test_xuat_web.py); khi chưa chắc thì ghi ra chỗ khác bằng --ra để đối chiếu.
VAT xuất dạng tỷ lệ (0,08) với dvt "tỷ lệ", cùng quy ước với Excel."""
import argparse
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "core"))

from lp_baogia import load_project  # noqa: E402
from lp_baogia.web_export import write_web_data  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--du-an", dest="project_code", required=True)
    parser.add_argument("--ra", dest="out_path", help="đường dẫn .js ghi ra (mặc định web/data/<mã>.js)")
    args = parser.parse_args(argv)
    try:
        project = load_project(args.project_code)
    except (FileNotFoundError, AttributeError, ImportError) as e:
        sys.exit(str(e))
    out = Path(args.out_path) if args.out_path else SKILL_ROOT / "web" / "data" / f"{args.project_code}.js"
    print("da ghi", write_web_data(project, out))
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
