# -*- coding: utf-8 -*-
"""T34: bảng NHÂN LỰC của LO_TRINH (năng suất, số người, ngày bắt đầu → lịch nhảy theo) và `xep_lich.py --tu-excel`.

Phần không cần Excel: cấu trúc bảng và công thức trên file openpyxl dựng, sổ ô nhập, đọc ngược bằng
`core/lp_baogia/staffing_excel.py`, CLI, và mô hình tính tay độc lập đối chiếu số trong các kịch bản JSON.
Công thức chạy thật trên Excel do scripts/kiem_kich_ban.py (hoặc LP_TEST_EXCEL=1 ở cuối tệp này)."""
from __future__ import annotations

import dataclasses
import importlib.util
import json
import math
import os
import re
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from types import ModuleType

import openpyxl
import pytest

from lp_baogia import build_workbook, default_logo_path, load_project
from lp_baogia.names import SHEET_INPUTS, SHEET_ROADMAP, SHEET_SUMMARY
from lp_baogia.project import RoadmapRow, RoadmapSpec, StaffingDiscipline
from lp_baogia.sheets.roadmap import (
    COL_COMPUTED, COL_MANUAL, COL_SOURCE, COL_USED, HOLIDAY_COUNT, HOLIDAY_FIRST_ROW, HOLIDAYS_COL, MAX_COMPUTED_DAYS, START_CELL, STAFFING_CHECK_SHORT,
    STAFFING_TITLE, staffing_layout,
)
from lp_baogia.sheets.summary import INPUT_CHECK_ROW_LABEL
from lp_baogia.staffing_excel import (
    CODE_PATTERN, ExcelStaffing, LABEL_HOLIDAYS, LABEL_REPEAT, LABEL_RISER, LABEL_START, extract_staffing, people_label, productivity_label,
    read_staffing_excel,
)

SKILL_ROOT = Path(__file__).resolve().parents[1]
CODES = ("mau", "da1")
EPOCH = date(1899, 12, 30)


def _load_script(name: str) -> ModuleType:
    path = SKILL_ROOT / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"{name}_staffing_test", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


xep_lich = _load_script("xep_lich")


@pytest.fixture(scope="module", params=CODES)
def built(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> tuple[str, Path]:
    code = request.param
    return code, build_workbook(load_project(code), tmp_path_factory.mktemp(f"nl_{code}") / f"{code}.xlsx", default_logo_path())


def _register(wb: openpyxl.Workbook) -> list[tuple[str, str, str, str]]:
    return [row for row in wb[SHEET_INPUTS].iter_rows(min_row=5, max_col=4, values_only=True) if row[0]]


def _ref(wb: openpyxl.Workbook, label: str) -> str:
    """Ô nhập của LO_TRINH theo NHÃN trong sổ O_NHAP (không theo địa chỉ gõ cứng)."""
    refs = [ref for sheet, ref, _k, lab in _register(wb) if sheet == SHEET_ROADMAP and lab == label]
    assert len(refs) == 1, (label, refs)
    return refs[0]


def _fill(path: Path, out: Path, numbers: dict[str, object]) -> Path:
    """Đặt giá trị vào các ô nhập của LO_TRINH theo nhãn rồi lưu bản sao. `numbers`: nhãn -> giá trị (ô một ô)."""
    wb = openpyxl.load_workbook(path)
    for label, value in numbers.items():
        wb[SHEET_ROADMAP][_ref(wb, label)].value = value
    wb.save(out)
    return out


def _trial_numbers(project) -> dict[str, object]:
    """Số thử đặt vào ô lúc kiểm (không lưu vào file gốc, không phải năng suất thật)."""
    out: dict[str, object] = {LABEL_START: datetime(2027, 1, 11), LABEL_REPEAT: 0.6, LABEL_RISER: 8}
    for k, d in enumerate(project.roadmap.staffing):
        out[productivity_label(d.code, d.name)] = 300 + 10 * k
        out[people_label(d.code, d.name)] = 2 + k % 2
    return out


def _fill_with_holidays(path: Path, out: Path, numbers: dict[str, object], holidays: list[datetime]) -> Path:
    wb = openpyxl.load_workbook(path)
    for label, value in numbers.items():
        wb[SHEET_ROADMAP][_ref(wb, label)].value = value
    first = int(_ref(wb, LABEL_HOLIDAYS).split(":")[0][1:])
    for k, d in enumerate(holidays):
        wb[SHEET_ROADMAP][f"{HOLIDAYS_COL}{first + k}"].value = d
    wb.save(out)
    return out


# ---------------------------------------------------------------- cấu trúc bảng và sổ ô nhập
def test_staffing_table_follows_project_data_and_starts_blank(built: tuple[str, Path]) -> None:
    code, path = built
    project = load_project(code)
    lay = staffing_layout(project.roadmap)
    assert lay is not None
    ws = openpyxl.load_workbook(path)[SHEET_ROADMAP]
    assert [ws[f"C{r}"].value for r in sorted(lay.code_rows.values())] == [d.code for d in project.roadmap.staffing]
    assert [d.code for d in project.roadmap.staffing] == ["KT", "KC", "P", "M", "F", "E", "XD"]
    for r in (*lay.code_rows.values(), lay.repeat_row, lay.riser_row):
        for col in ("D", "E") if r in lay.code_rows.values() else ("D",):
            cell = ws[f"{col}{r}"]
            assert cell.value is None and cell.fill.fgColor.rgb.endswith("DCEBFF"), cell.coordinate  # mặc định ĐỂ TRỐNG, nền ô nhập
    headers = {str(c.value) for c in ws[4] if c.value}
    assert {"Số ngày tính từ nhân lực", "Số ngày đang dùng", "Nguồn số ngày"} <= headers


def test_inputs_and_check_are_registered_with_parseable_labels(built: tuple[str, Path]) -> None:
    code, path = built
    project = load_project(code)
    wb = openpyxl.load_workbook(path)
    rows = [r for r in _register(wb) if r[0] == SHEET_ROADMAP]
    kinds = {lab: kind for _s, _ref_, kind, lab in rows}
    for d in project.roadmap.staffing:
        assert kinds[productivity_label(d.code, d.name)] == "khong_am" and kinds[people_label(d.code, d.name)] == "khong_am"
        assert CODE_PATTERN.match(productivity_label(d.code, d.name)).group(2) == d.code  # đọc ngược mã từ nhãn
    assert kinds[LABEL_REPEAT] == "ty_le_0_1" and kinds[LABEL_RISER] == "khong_am" and kinds[LABEL_START] == "ngay" and kinds[LABEL_HOLIDAYS] == "ngay"
    checks = [c for c in wb[SHEET_INPUTS].iter_rows(min_row=5, min_col=6, max_col=9, values_only=True) if c[0] == SHEET_ROADMAP]
    assert STAFFING_CHECK_SHORT in [c[3] for c in checks]  # ô Kiểm nhân lực được khai
    summary = wb[SHEET_SUMMARY]
    row = next(r for r in range(1, summary.max_row + 1) if summary[f"B{r}"].value == INPUT_CHECK_ROW_LABEL)
    check_cell = next(c[1] for c in checks if c[3] == STAFFING_CHECK_SHORT)
    assert f"{SHEET_ROADMAP}!{check_cell}" in summary[f"C{row}"].value.replace("$", "") and STAFFING_CHECK_SHORT in summary[f"C{row}"].value


def test_check_formula_covers_each_wrong_value_kind(built: tuple[str, Path]) -> None:
    code, path = built
    lay = staffing_layout(load_project(code).roadmap)
    ws = openpyxl.load_workbook(path)[SHEET_ROADMAP]
    f = ws[f"F{lay.check_row}"].value
    p, n = f"D{lay.first_code_row}:D{lay.last_code_row}", f"E{lay.first_code_row}:E{lay.last_code_row}"
    assert f"({p}>0)" in f and f"({n}>0)" in f and f"{n}=INT({n})" in f  # năng suất > 0; số người > 0 và nguyên
    assert f"D{lay.repeat_row}>=0" in f and f"D{lay.repeat_row}<=1" in f  # hệ số lặp 0–1
    assert f"D{lay.riser_row}>=0" in f and "IFERROR(" in f  # ngày công không âm; chữ gây lỗi cũng là sai
    assert f.count('"Hợp lệ"') == 1 and "LỆCH" in f


# ---------------------------------------------------------------- công thức số ngày
FIRST_STEP_ROW = 5


def _row_of(ws, project, prefix: str) -> int:
    return FIRST_STEP_ROW + next(k for k, r in enumerate(project.roadmap.rows) if r.name.startswith(prefix))


def test_days_formulas_use_the_right_cells(built: tuple[str, Path]) -> None:
    code, path = built
    project = load_project(code)
    lay = staffing_layout(project.roadmap)
    ws = openpyxl.load_workbook(path)[SHEET_ROADMAP]
    a, b, f_row = (_row_of(ws, project, p) for p in ("A.", "B.", "F."))
    fa, fb, ff = (ws[f"{COL_COMPUTED}{r}"].value for r in (a, b, f_row))
    # bước A: chỉ KT, KC, mỗi bộ môn một phép chia riêng, lấy số lớn nhất
    assert "MAX(" in fa and "ROUNDUP(ROUND(" in fa
    for c in ("KT", "KC"):
        assert f"D{a}/({lay.productivity(c)}*{lay.people(c)})" in fa
    assert lay.productivity("P") not in fa and lay.people("XD") not in fa
    # bước B: bốn hệ cơ điện, không có KT, KC
    assert all(f"{lay.productivity(c)}*{lay.people(c)}" in fb for c in ("P", "M", "F", "E")) and lay.productivity("KT") not in fb
    # bước trục đứng: số gói × ngày công ÷ số người XD, không dùng năng suất
    assert f"D{f_row}*{lay.riser_cell}/{lay.people('XD')}" in ff and lay.productivity("XD") not in ff
    for f in (fa, fb, ff):
        assert f.startswith("=IFERROR(IF(AND(ISNUMBER(D") and f.endswith('""),"")') and str(MAX_COMPUTED_DAYS) in f
    # bước không gắn bộ môn thì không có công thức tính
    assert ws[f"{COL_COMPUTED}{FIRST_STEP_ROW}"].value is None


def test_dates_total_and_source_use_the_effective_days(built: tuple[str, Path]) -> None:
    code, path = built
    project = load_project(code)
    ws = openpyxl.load_workbook(path)[SHEET_ROADMAP]
    last = FIRST_STEP_ROW + len(project.roadmap.rows) - 1
    for r in range(FIRST_STEP_ROW, last + 1):
        assert ws[f"{COL_USED}{r}"].value == f'=IF({COL_MANUAL}{r}<>"",{COL_MANUAL}{r},IF({COL_COMPUTED}{r}<>"",{COL_COMPUTED}{r},""))'
        assert f'{COL_USED}{r}-1' in ws[f"J{r}"].value and f"{COL_MANUAL}{r}" not in ws[f"J{r}"].value  # ngày kết thúc dùng số hiệu lực
        src = ws[f"{COL_SOURCE}{r}"].value
        assert "nhập tay" in src and "tính từ nhân lực" in src and "chưa có số ngày" in src
    total = ws[f"G{last + 1}"].value
    assert total == f"=SUM({COL_USED}{FIRST_STEP_ROW}:{COL_USED}{last})" and ws[f"{COL_USED}{last + 1}"].value == total
    assert ws[f"{COL_MANUAL}{FIRST_STEP_ROW}"].fill.fgColor.rgb.endswith("DCEBFF")  # cột G vẫn là ô nhập tay


def test_money_sheets_never_read_the_roadmap(built: tuple[str, Path]) -> None:
    """Nhân lực đổi lịch nhưng KHÔNG đổi tổng tiền: không ô công thức nào ở các sheet tính tiền trỏ về LO_TRINH."""
    _code, path = built
    wb = openpyxl.load_workbook(path)
    leaks = []
    for name in ("Option 01", "Option 02", "Option 03", "THANH_TOAN", "THONG_BAO_TT", "DIEN_GIAI_OP1", "DIEN_GIAI_OP2", "DIEN_GIAI_OP3", "DON_GIA", "DIEN_TICH"):
        leaks += [f"{name}!{c.coordinate}" for row in wb[name].iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("=") and SHEET_ROADMAP in c.value]
    assert leaks == []
    summary = wb[SHEET_SUMMARY]
    for row in summary.iter_rows(min_row=5, max_row=12, min_col=3, max_col=5):  # các dòng tổng tiền
        assert not any(isinstance(c.value, str) and SHEET_ROADMAP in c.value for c in row)


# ---------------------------------------------------------------- dữ liệu dự án, dự án cũ không vỡ
def test_project_without_staffing_keeps_the_old_sheet() -> None:
    project = load_project("mau")
    legacy_rows = tuple(dataclasses.replace(r, staffing_codes=()) for r in project.roadmap.rows)
    legacy = dataclasses.replace(project, roadmap=dataclasses.replace(project.roadmap, rows=legacy_rows, staffing=()))
    assert staffing_layout(legacy.roadmap) is None
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        ws = openpyxl.load_workbook(build_workbook(legacy, Path(tmp) / "cu.xlsx", default_logo_path()))[SHEET_ROADMAP]
        assert ws["O4"].value is None and ws["J6"].value == '=IF(OR(I6="",G6=""),"",WORKDAY(I6,G6-1,$M$5:$M$24))'
        assert ws["G14"].value == "=SUM(G5:G13)" and all(c.value != STAFFING_TITLE for row in ws.iter_rows() for c in row)


def test_roadmap_spec_rejects_unknown_codes_duplicates_and_missing_quantity() -> None:
    base = load_project("mau").roadmap
    step = RoadmapRow("x", "y", "{DT_TONG}", "m²", None, None, None, ("ZZ",))
    with pytest.raises(ValueError, match="ZZ"):
        RoadmapSpec(base.text, (step,), (), staffing=base.staffing)
    with pytest.raises(ValueError, match="lặp"):
        RoadmapSpec(base.text, (), (), staffing=(StaffingDiscipline("KT", "a"), StaffingDiscipline("KT", "b")))
    with pytest.raises(ValueError, match="khối lượng"):
        RoadmapSpec(base.text, (RoadmapRow("x", "y", None, None, None, None, None, ("KT",)),), (), staffing=base.staffing)


# ---------------------------------------------------------------- đọc ngược bằng staffing_excel
def test_blank_workbook_reads_as_all_missing(built: tuple[str, Path]) -> None:
    code, path = built
    data = read_staffing_excel(path)
    assert data.has_table and set(data.productivity) == set(data.people) == {"KT", "KC", "P", "M", "F", "E", "XD"}
    assert all(v is None for v in (*data.productivity.values(), *data.people.values(), data.start, data.repeat_factor, data.riser_person_days))
    assert data.holidays == () and data.problems() == []
    raw = data.to_raw()
    assert raw["ngay_nghi"] == []  # vùng ngày nghỉ trống = không trừ ngày lễ nào, đúng nghĩa ghi trên sheet (không tính là thiếu)
    plan = xep_lich.load_plan(code)  # T37: bộ môn và phương án lấy từ dự án
    for option in (1, 2, 3):  # 14 = 6 + 6 + ngày bắt đầu + hệ số lặp; phương án có phối hợp cần thêm tổ XD, có trục đứng cần thêm ngày công trục đứng
        missing = set(xep_lich.missing_fields(raw, option, plan))
        extra = {"nang_suat_m2_nguoi_ngay.XD", "so_nguoi.XD", "truc_dung_ngay_cong"}
        want = ({"nang_suat_m2_nguoi_ngay.XD", "so_nguoi.XD"} if plan.has_services(option) or plan.has_riser(option) else set()) | ({"truc_dung_ngay_cong"} if plan.has_riser(option) else set())
        assert "ngay_nghi" not in missing and missing & extra == want
        assert len(missing) == 14 + len(missing & extra), option
    assert data.where("so_nguoi.KT").startswith("LO_TRINH!E") and data.where("ngay_nghi") == f"LO_TRINH!{HOLIDAYS_COL}{HOLIDAY_FIRST_ROW}:{HOLIDAYS_COL}{HOLIDAY_FIRST_ROW + HOLIDAY_COUNT - 1}"


def test_filled_workbook_round_trips_every_field(built: tuple[str, Path], tmp_path: Path) -> None:
    code, path = built
    project = load_project(code)
    numbers = _trial_numbers(project)
    holidays = [datetime(2027, 2, 8), datetime(2027, 2, 9), datetime(2027, 2, 10)]
    filled = _fill_with_holidays(path, tmp_path / "THU.xlsx", numbers, holidays)
    data = read_staffing_excel(filled)
    raw = data.to_raw()
    for k, d in enumerate(project.roadmap.staffing):
        assert raw["nang_suat_m2_nguoi_ngay"][d.code] == 300 + 10 * k and raw["so_nguoi"][d.code] == 2 + k % 2
    assert raw["ngay_bat_dau"] == "2027-01-11" and raw["he_so_lap"] == 0.6 and raw["truc_dung_ngay_cong"] == 8
    assert raw["ngay_nghi"] == ["2027-02-08", "2027-02-09", "2027-02-10"]
    plan = xep_lich.load_plan(code)
    assert data.problems() == [] and xep_lich.missing_fields(raw, 1, plan) == []
    staffing = xep_lich.staffing_from_raw(raw, 1, plan)
    assert staffing.start == date(2027, 1, 11) and staffing.repeat_factor == 0.6 and staffing.riser_person_days == 8 and len(staffing.holidays) == 3


def test_wrong_values_are_reported_not_filled_in(built: tuple[str, Path], tmp_path: Path) -> None:
    code, path = built
    project = load_project(code)
    kt, kc, p = (project.roadmap.staffing[i] for i in (0, 1, 2))
    bad = {productivity_label(kt.code, kt.name): 0, people_label(kt.code, kt.name): 2.5, productivity_label(kc.code, kc.name): "abc",
           people_label(p.code, p.name): -1, LABEL_REPEAT: 1.5, LABEL_RISER: -3, LABEL_START: "không phải ngày"}
    data = read_staffing_excel(_fill(path, tmp_path / "sai.xlsx", bad))
    fields = {s.split(":")[0] for s in data.problems()}
    assert fields == {"nang_suat_m2_nguoi_ngay.KT", "so_nguoi.KT", "nang_suat_m2_nguoi_ngay.KC", "so_nguoi.P", "he_so_lap", "truc_dung_ngay_cong", "ngay_bat_dau"}
    assert {s.split(":")[0] for s in data.problems(codes=["KT"], need_riser=False)} == {"nang_suat_m2_nguoi_ngay.KT", "so_nguoi.KT", "he_so_lap", "ngay_bat_dau"}


def test_extract_staffing_is_pure_over_register_and_values() -> None:
    register = [
        ("LO_TRINH", "D20", "khong_am", "Năng suất bộ môn KT: Kiến trúc (m² sàn mỗi người mỗi ngày)"), ("LO_TRINH", "E20", "khong_am", "Số người bộ môn KT: Kiến trúc"),
        ("LO_TRINH", "C3", "ngay", LABEL_START), ("LO_TRINH", "M5:M7", "ngay", LABEL_HOLIDAYS), ("LO_TRINH", "D27", "ty_le_0_1", LABEL_REPEAT),
        ("LO_TRINH", "D28", "khong_am", LABEL_RISER), ("KHAC", "D20", "khong_am", "Năng suất bộ môn ZZ: bỏ qua vì sai sheet"), (None, None, None, None),
    ]
    values = {"D20": 250.5, "E20": 3, "C3": 46391, "M5": datetime(2027, 2, 8), "M6": None, "M7": 46427, "D27": 0.5, "D28": 10}
    data = extract_staffing(register, lambda sheet, ref: values[ref])
    assert data.productivity == {"KT": 250.5} and data.people == {"KT": 3} and data.repeat_factor == 0.5 and data.riser_person_days == 10
    raw = data.to_raw()
    assert raw["ngay_bat_dau"] == "2027-01-04" and raw["ngay_nghi"] == ["2027-02-08", "2027-02-09"]  # ô số 46427 = 09/02/2027
    assert data.problems() == [] and "ZZ" not in data.productivity


def test_staffing_excel_dataclass_is_frozen() -> None:
    data = ExcelStaffing({}, {}, None, (), None, None)
    with pytest.raises(dataclasses.FrozenInstanceError):
        data.start = 1  # type: ignore[misc]


# ---------------------------------------------------------------- CLI xep_lich.py --tu-excel
def _run_cli(*args: str, out: Path) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}
    cmd = [sys.executable, str(SKILL_ROOT / "scripts" / "xep_lich.py"), *args, "--ra", str(out)]
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", env=env, cwd=str(SKILL_ROOT), timeout=180, check=False)


def test_cli_blank_excel_exits_2_lists_every_missing_field_and_creates_nothing(built: tuple[str, Path], tmp_path: Path) -> None:
    code, path = built
    out = tmp_path / "ra_moi"
    r = _run_cli("--du-an", code, "--phuong-an", "3", "--tu-excel", str(path), out=out)
    assert r.returncode == 2, r.stdout + r.stderr
    missing = re.findall(r"thiếu (\S+)", r.stdout)
    options = load_project(code).options  # phương án có phối hợp cần thêm năng suất, số người XD; có trục đứng cần thêm ngày công trục đứng
    team = {"so_nguoi.XD", "nang_suat_m2_nguoi_ngay.XD"}
    want = lambda o: (team if o.has_services or o.includes_riser else set()) | ({"truc_dung_ngay_cong"} if o.includes_riser else set())  # noqa: E731
    assert len(missing) == 14 + len(want(options[2])) and "nang_suat_m2_nguoi_ngay.KT" in missing and "so_nguoi.E" in missing and {"ngay_bat_dau", "he_so_lap"} <= set(missing)
    assert "ngay_nghi" not in missing  # vùng ngày nghỉ trống là hợp lệ: không trừ ngày lễ nào
    assert set(missing) & (team | {"truc_dung_ngay_cong"}) == want(options[2])
    assert "LO_TRINH!D" in r.stdout and not out.exists()
    r1 = _run_cli("--du-an", code, "--phuong-an", "1", "--tu-excel", str(path), out=out)
    assert r1.returncode == 2 and len(re.findall(r"thiếu (\S+)", r1.stdout)) == 14 + len(want(options[0]))
    assert ("truc_dung_ngay_cong" in r1.stdout) == options[0].includes_riser and not out.exists()


def test_cli_wrong_value_in_excel_exits_2_without_creating_directory(built: tuple[str, Path], tmp_path: Path) -> None:
    code, path = built
    project = load_project(code)
    numbers = _trial_numbers(project)
    d = project.roadmap.staffing[0]
    numbers[people_label(d.code, d.name)] = 0
    out = tmp_path / "ra_sai"
    r = _run_cli("--du-an", code, "--phuong-an", "3", "--tu-excel", str(_fill_with_holidays(path, tmp_path / "s.xlsx", numbers, [datetime(2027, 2, 8)])), out=out)
    assert r.returncode == 2 and "sai so_nguoi.KT" in r.stdout and not out.exists()


def test_cli_rejects_two_sources_and_missing_file(tmp_path: Path) -> None:
    out = tmp_path / "x"
    both = _run_cli("--du-an", "mau", "--phuong-an", "3", "--tu-excel", str(tmp_path / "a.xlsx"), "--thu", out=out)
    assert both.returncode == 2 and "mỗi lần chỉ một nguồn" in both.stdout and not out.exists()
    gone = _run_cli("--du-an", "mau", "--phuong-an", "3", "--tu-excel", str(tmp_path / "khong_co.xlsx"), out=out)
    assert gone.returncode == 2 and "Không thấy file Excel" in gone.stdout and not out.exists()


def test_cli_filled_excel_produces_schedule_whose_staffing_equals_the_cells(built: tuple[str, Path], tmp_path: Path) -> None:
    code, path = built
    project = load_project(code)
    option = 1 if code == "mau" else 3  # DA1 phương án 1 chạy lâu hơn: đã đo tay trong báo cáo
    numbers = _trial_numbers(project)
    filled = _fill_with_holidays(path, tmp_path / f"{code}_THU.xlsx", numbers, [datetime(2027, 2, 8), datetime(2027, 2, 9)])
    out = tmp_path / "ra"
    r = _run_cli("--du-an", code, "--phuong-an", str(option), "--tu-excel", str(filled), "--gioi-han-giay", "20", out=out)
    assert r.returncode == 0, r.stdout + r.stderr
    report = json.loads((out / "lich.json").read_text(encoding="utf-8"))
    nl = report["nhan_luc"]
    needed = xep_lich.required_codes(option, xep_lich.load_plan(code))
    assert set(nl["so_nguoi"]) == set(needed) and set(nl["nang_suat_m2_nguoi_ngay"]) == set(needed)
    for k, d in enumerate(project.roadmap.staffing):
        if d.code in needed:
            assert nl["nang_suat_m2_nguoi_ngay"][d.code] == 300 + 10 * k and nl["so_nguoi"][d.code] == 2 + k % 2
    assert nl["ngay_bat_dau"] == "2027-01-11" and nl["ngay_nghi"] == ["2027-02-08", "2027-02-09"] and nl["he_so_lap"] == 0.6 and nl["truc_dung_ngay_cong"] == 8
    assert report["nhan"] is None and report["nguon_nhan_luc"].startswith(f"Excel: {code}_THU.xlsx") and report["kiem_doc_lap"]["dat"] is True
    assert report["ngay_bat_dau"] == "2027-01-11"


# ---------------------------------------------------------------- mô hình tính tay độc lập đối chiếu kịch bản JSON
def _serial(d: date) -> int:
    return (d - EPOCH).days


def _workday(start: date, n: int, holidays: set[date]) -> date:
    day = start
    while n > 0:
        day += timedelta(days=1)
        n -= day.weekday() < 5 and day not in holidays
    return day


def _quantity(project, template: str) -> float:
    floors = project.area.floors
    if template == "{DT_TONG}":
        return sum(f.total for f in floors)
    block = re.fullmatch(r"\{DT_KHOI\[(.+)\]\}", template)
    if block:
        return sum(f.total for f in floors if f.block == block.group(1))
    code = re.fullmatch(r"\{DG\[(.+)\]\}", template).group(1)  # type: ignore[union-attr]
    return next(r.value for r in project.unit_price.rows if r.code == code)  # số gói của đơn giá


def schedule_model(code: str, dat: dict[str, object]) -> dict[str, object]:
    """Tính tay theo đúng chữ của yêu cầu: ngày = làm tròn lên(khối lượng ÷ (năng suất × số người)), bộ môn song song lấy lớn nhất; trục đứng = gói × ngày công ÷ số người."""
    project = load_project(code)
    rows = project.roadmap.rows

    def num(key: str) -> float | None:
        v = dat.get(key)
        return v if isinstance(v, (int, float)) else None

    def computed(row: RoadmapRow) -> int | None:
        if not row.staffing_codes:
            return None
        qty = _quantity(project, row.quantity or "")
        parts = []
        for c in row.staffing_codes:
            people = num(f"LT_SO_NGUOI_{c}")
            if people is None or people <= 0 or people != int(people):
                return None
            if row.workload == "package":
                riser = num("LT_NGAY_CONG_TD")
                if riser is None or riser < 0:
                    return None
                parts.append(math.ceil(round(qty * riser / people, 9)))
            else:
                prod = num(f"LT_NANG_SUAT_{c}")
                if prod is None or prod <= 0:
                    return None
                parts.append(math.ceil(round(qty / (prod * people), 9)))
        days = max(parts)
        return days if 1 <= days <= MAX_COMPUTED_DAYS else None

    start = date.fromordinal(EPOCH.toordinal() + int(dat["LT_NGAY_BAT_DAU"])) if "LT_NGAY_BAT_DAU" in dat else None
    holidays = {date.fromordinal(EPOCH.toordinal() + int(v)) for k, v in dat.items() if k.startswith("LT_NGAY_LE_")}
    out: dict[str, object] = {}
    starts: dict[int, date | None] = {}
    ends: dict[int, date | None] = {}
    total = 0
    for k, row in enumerate(rows, 1):
        manual = num(f"LT_NGAY_NHAP_{k}")
        calc = computed(row)
        used = int(manual) if manual is not None else calc
        total += used or 0
        pred = row.predecessor
        s = start if pred is None else (_workday(ends[pred], 1, holidays) if ends.get(pred) else None)
        s = s if start else None
        starts[k], ends[k] = s, (_workday(s, used - 1, holidays) if s and used else None)
        out.update({f"LT_NGAY_TINH_{k}": calc, f"LT_NGAY_DUNG_{k}": used, f"LT_BAT_DAU_{k}": starts[k] and _serial(starts[k]),
                    f"LT_KET_THUC_{k}": ends[k] and _serial(ends[k])})
    finished = [e for e in ends.values() if e]
    out["LT_TONG_NGAY"] = total
    out["LT_KET_THUC_CHUNG"] = _serial(max(finished)) if finished else None
    return out


def _lo_trinh_scenarios(code: str) -> list[dict]:
    data = json.loads((SKILL_ROOT / "du_an" / f"{code}_kich_ban.json").read_text(encoding="utf-8"))["kich_ban"]
    return [s for s in data if s["ten"].startswith("LO_TRINH")]


@pytest.mark.parametrize("code", CODES)
def test_scenario_file_has_the_required_staffing_cases(code: str) -> None:
    scenarios = _lo_trinh_scenarios(code)
    text = " ".join(s["ten"] for s in scenarios)
    assert len(scenarios) >= 12
    for needle in ("để trống", "chỉ nhập tay", "nhập năng suất và số người", "đổi ngày bắt đầu", "đè số tính", "ngày nghỉ", "trục đứng", "NHẬP SAI"):
        assert needle in text, needle
    assert any(s["mong"].get("LT_KIEM_NHAN_LUC") == "LỆCH" and s["mong"].get("KIEM_DAU_VAO") == "LO_TRINH nhân lực" for s in scenarios)  # kiểm đầu vào nêu
    blank = next(s for s in scenarios if not s["dat"])  # để trống nhân lực: tổng ngày 0, mọi số tính trống
    assert blank["mong"]["LT_TONG_NGAY"] == 0 and blank["mong"]["LT_NGAY_TINH_2"] == "="


@pytest.mark.parametrize("code", CODES)
def test_scenario_numbers_equal_independent_schedule_model(code: str) -> None:
    for scenario in _lo_trinh_scenarios(code):
        model = schedule_model(code, scenario["dat"])
        for key, expected in scenario["mong"].items():
            if key not in model:  # chữ (nguồn, ô Kiểm) do kịch bản Excel đo, không thuộc mô hình số/ngày
                continue
            if expected == "=":
                assert model[key] is None, (scenario["ten"][:30], key, model[key])
            elif isinstance(expected, (int, float)):
                assert model[key] == expected, (scenario["ten"][:30], key, expected, model[key])


def test_scenario_names_resolve_on_the_built_workbook(built: tuple[str, Path]) -> None:
    code, path = built
    names = _load_script("kiem_kich_ban").name_map(path)
    for scenario in _lo_trinh_scenarios(code):
        unknown = [k for k in (*scenario["dat"], *scenario["mong"]) if k not in names]
        assert unknown == [], (scenario["ten"][:30], unknown)
    n_steps = len(load_project(code).roadmap.rows)
    for key in ("LT_NGAY_NHAP", "LT_NGAY_TINH", "LT_NGAY_DUNG", "LT_NGUON", "LT_BAT_DAU", "LT_KET_THUC"):
        assert names[f"{key}_1"][0] == SHEET_ROADMAP and f"{key}_{n_steps}" in names and f"{key}_{n_steps + 1}" not in names
    assert names["LT_NGAY_BAT_DAU"] == (SHEET_ROADMAP, START_CELL) and names["LT_NANG_SUAT_KT"][1].startswith("D") and names["LT_SO_NGUOI_XD"][1].startswith("E")


def test_hand_model_is_not_vacuous() -> None:
    """Mô hình tính tay phải tách được: đổi một số đầu vào thì kết quả đổi (không phải hàm hằng)."""
    base = {"LT_NGAY_BAT_DAU": 46391, "LT_NGAY_NHAP_1": 2, "LT_NANG_SUAT_KT": 800, "LT_SO_NGUOI_KT": 2, "LT_NANG_SUAT_KC": 500, "LT_SO_NGUOI_KC": 2}
    one = schedule_model("mau", base)
    assert one["LT_NGAY_TINH_2"] == 4 and one["LT_KET_THUC_2"] == _serial(date(2027, 1, 11)) and one["LT_NGAY_TINH_3"] is None
    assert schedule_model("mau", {**base, "LT_SO_NGUOI_KC": 4})["LT_NGAY_TINH_2"] == 3
    assert schedule_model("mau", {**base, "LT_NGAY_NHAP_2": 9})["LT_NGAY_DUNG_2"] == 9
    assert schedule_model("mau", {**base, "LT_SO_NGUOI_KC": 0})["LT_NGAY_TINH_2"] is None


# ---------------------------------------------------------------- Excel thật (chỉ khi LP_TEST_EXCEL=1)
@pytest.mark.skipif(os.environ.get("LP_TEST_EXCEL") != "1", reason="đặt LP_TEST_EXCEL=1 để chạy kịch bản LO_TRINH trên Excel thật (mở một phiên Excel riêng)")
def test_lo_trinh_scenarios_on_real_excel(built: tuple[str, Path]) -> None:
    pytest.importorskip("win32com.client")
    code, path = built
    results = _load_script("kiem_kich_ban").run(path.resolve(), _lo_trinh_scenarios(code))
    assert [(name, bad) for name, bad in results if bad] == []
