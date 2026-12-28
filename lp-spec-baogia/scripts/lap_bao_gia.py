# -*- coding: utf-8 -*-
"""Lập file báo giá công tác BIM từ dữ liệu một dự án (du_an/<mã>.py).

  py -3.13 lap_bao_gia.py --du-an da1 --ra "<đường dẫn xlsx ra>"

Mọi thành tiền là công thức; ô xanh nhạt là ô nhập. Logo thương hiệu lấy ở
assets/logo-ngang.png của skill (đổi bằng biến môi trường LP_LOGO); thiếu logo thì
dừng và báo đường dẫn. Dự án mới: thêm một tệp du_an/<mã>.py có biến PROJECT."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))

from lp_baogia import build_workbook, load_project, resolve_logo_path  # noqa: E402
from lp_baogia.names import sheet_order  # noqa: E402
from lp_baogia.shape import shape_of_project  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--du-an", dest="project_code", required=True, help="mã dự án, trùng tên tệp trong du_an/")
    parser.add_argument("--ra", dest="out_path", required=True, help="đường dẫn tệp .xlsx ghi ra")
    args = parser.parse_args(argv)
    try:
        project = load_project(args.project_code)
        out = build_workbook(project, args.out_path, resolve_logo_path())
    except (FileNotFoundError, AttributeError, ImportError, KeyError, ValueError, RuntimeError) as e:
        sys.exit(str(e))
    shape = shape_of_project(project)
    print("da ghi", out, "| sheet:", list(sheet_order(shape.quote_sheets, shape.breakdown_sheets)))
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
