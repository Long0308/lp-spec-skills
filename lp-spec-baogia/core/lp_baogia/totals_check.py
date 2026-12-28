# -*- coding: utf-8 -*-
"""Đối chiếu tổng từng phương án giữa file nội bộ, bản gửi Chủ đầu tư và lõi web; báo cả khi dữ liệu web đang dùng đã cũ so với số liệu dự án.
Ba nơi cùng một báo giá nhưng tính bằng ba đường khác nhau, nên lệch ở đâu là biết ngay file nào chưa dựng lại."""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Sequence

import openpyxl

from .client_edition import TOTAL_LABEL

TOLERANCE = 0.5  # đồng; tổng Excel là số chưa làm tròn
ROW_NAMES = ("chưa VAT", "VAT", "gồm VAT")
NODE_SCRIPT = (
    "const core=require(process.argv[1]);const d=require(process.argv[2]);"
    "console.log(JSON.stringify(core.computeAllOptions(d).map(q=>[q.subtotal,q.vat,q.total])));"
)

Totals = tuple[tuple[float, float, float], ...]  # mỗi phương án: chưa VAT, VAT, gồm VAT


@dataclass(frozen=True)
class CheckLine:
    ok: bool
    text: str


def excel_totals(path: Path, quote_sheets: Sequence[str]) -> Totals:
    """Ba dòng tổng của từng sheet báo giá (giá trị đã lưu). Ô trống nghĩa là file chưa qua Excel tính lại."""
    wb = openpyxl.load_workbook(path, data_only=True, read_only=False)
    out = []
    for name in quote_sheets:
        if name not in wb.sheetnames:
            raise ValueError(f"{path.name}: không có sheet {name!r}")
        ws = wb[name]
        first = next((r for r in range(1, ws.max_row + 1) if str(ws[f"A{r}"].value or "").startswith(TOTAL_LABEL)), None)
        values = [ws[f"H{first + k}"].value for k in range(3)] if first else []
        if len(values) != 3 or not all(isinstance(v, (int, float)) for v in values):
            raise ValueError(f"{path.name}, sheet {name}: không đọc được ba dòng tổng (file chưa tính lại?)")
        out.append((float(values[0]), float(values[1]), float(values[2])))
    return tuple(out)


def web_totals(core_js: Path, data_js: Path) -> Totals:
    """Tổng do lõi JS tính với đơn giá mặc định của tệp dữ liệu web."""
    done = subprocess.run(["node", "-e", NODE_SCRIPT, str(core_js.resolve()), str(data_js.resolve())], capture_output=True, text=True, encoding="utf-8",
                          timeout=60, check=False)
    if done.returncode != 0:
        raise ValueError(f"lõi web không chạy được với {data_js.name}: {done.stderr.strip().splitlines()[-1] if done.stderr.strip() else 'không có thông báo'}")
    return tuple((float(a), float(b), float(c)) for a, b, c in json.loads(done.stdout))


def compare_totals(base_name: str, base: Totals, others: Mapping[str, Totals]) -> list[CheckLine]:
    """So từng phương án, từng dòng tổng của các nơi khác với `base`."""
    lines = []
    for name, totals in others.items():
        if len(totals) != len(base):
            lines.append(CheckLine(False, f"{name}: {len(totals)} phương án, {base_name} có {len(base)}"))
            continue
        wrong = [f"PA{i} {label}: {got:,.0f} ≠ {want:,.0f}" for i, (a, b) in enumerate(zip(base, totals), 1)
                 for label, want, got in zip(ROW_NAMES, a, b) if abs(want - got) > TOLERANCE]
        lines.append(CheckLine(not wrong, f"{name} = {base_name} ở cả {len(base)} phương án" if not wrong else f"{name} lệch {base_name}: " + "; ".join(wrong)))
    return lines


def _normalized(path: Path) -> str:
    return path.read_text(encoding="utf-8").replace("\r\n", "\n").strip()


def check_export_current(exported: Path, fresh: str, code: str) -> CheckLine:
    """Tệp dữ liệu web đưa vào phải trùng bản sinh ngay lúc này từ du_an/<mã>.py (chạy lệnh rời thì tệp có thể đã cũ)."""
    same = _normalized(exported) == fresh.replace("\r\n", "\n").strip()
    return CheckLine(same, f"{exported.name} (bản xuất) đúng với du_an/{code}.py" if same else f"{exported.name} (bản xuất) đã cũ so với du_an/{code}.py: xuất lại")


def check_web_data_fresh(exported: Path, in_use: Path, code: str) -> CheckLine:
    """web/data/<mã>.js mà trang đang mở phải trùng bản vừa xuất từ du_an/<mã>.py."""
    if not in_use.is_file():
        return CheckLine(False, f"chưa có {in_use.name} trong web/data: chạy scripts/xuat_web.py --du-an {code}")
    if _normalized(exported) == _normalized(in_use):
        return CheckLine(True, f"web/data/{in_use.name} trùng số liệu dự án hiện tại")
    return CheckLine(False, f"web/data/{in_use.name} đã cũ so với du_an/{code}.py: chạy scripts/xuat_web.py --du-an {code}")


def check_bundle_contains(bundle: Path, exported: Path) -> CheckLine:
    """Trang một tệp phải nhúng đúng bản dữ liệu vừa xuất."""
    embedded = _normalized(exported).replace("</script", "<\\/script") in _normalized(bundle)
    return CheckLine(embedded, f"{bundle.name} nhúng đúng dữ liệu vừa xuất" if embedded else f"{bundle.name} nhúng dữ liệu khác bản vừa xuất: đóng gói lại")
