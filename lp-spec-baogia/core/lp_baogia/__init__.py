# -*- coding: utf-8 -*-
"""lp_baogia — core lập, kiểm và kê khai hồ sơ cho báo giá công tác BIM.

Ba tầng: dữ liệu dự án (`du_an/<mã>.py`, kiểu `Project`) · core (gói này) · CLI mỏng
trong `scripts/`. Hàm chính:

- `load_project(code)`  nạp dữ liệu dự án
- `build_workbook(project, out_path, logo_path)`  dựng file Excel
- `check_workbook(path)`  cổng kiểm file sau khi Excel tính lại
- `build_register(root)`  quét gói hồ sơ bản vẽ thành sổ đăng ký
"""
from .builder import build_workbook, default_logo_path, resolve_logo_path
from .drawings import build_register, render_markdown, scan_package, sheet_codes_from_name, write_register
from .gate import GateItem, GateReport, check_workbook, format_report
from .project import Project, load_project, skill_root

__all__ = [
    "GateItem",
    "GateReport",
    "Project",
    "build_register",
    "build_workbook",
    "check_workbook",
    "default_logo_path",
    "format_report",
    "load_project",
    "render_markdown",
    "resolve_logo_path",
    "scan_package",
    "sheet_codes_from_name",
    "skill_root",
    "write_register",
]
