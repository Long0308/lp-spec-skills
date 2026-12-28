# -*- coding: utf-8 -*-
"""Cổng kiểm file báo giá SAU KHI Excel đã tính lại (chạy tinh_lai.ps1 -Luu trước).

  py -3.13 kiem_bao_gia.py "<xlsx>"

G1  không ô nào mang giá trị lỗi (#REF!, #DIV/0!, #VALUE!, #NAME?, #N/A…)
G2  mọi dòng có nhãn “phải = 0” hoặc “0 = khớp”: các ô số bên phải nhãn đều bằng 0
G3  không ô nào báo “LỆCH…” hoặc “CHƯA ĐỦ 100 %”
G4  file đã được Excel tính lại (ô công thức có giá trị lưu kèm)
Chỉ báo, không làm đỏ: số ô GIẢ ĐỊNH, số chỗ ngoặc vuông chưa điền, ô “CHƯA ĐẠT” (tuỳ kỳ).
Exit 1 nếu có cổng đỏ. Logic nằm ở core/lp_baogia/gate.py."""
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))

from lp_baogia import check_workbook, format_report  # noqa: E402

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")


def main(path: str) -> int:
    report = check_workbook(path)
    for line in format_report(report):
        print(line)
    return 1 if report.failed else 0


if __name__ == "__main__":
    if sys.argv[1:] in (["-h"], ["--help"]):
        print(__doc__)
        sys.exit(0)
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
