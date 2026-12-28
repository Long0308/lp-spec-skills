# -*- coding: utf-8 -*-
"""Tiến độ căn hộ theo cặp và trục riser: ngày so với bảng gõ tay từ lịch 2026–2027, đầu vào sai phải bị từ chối."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import openpyxl
import pytest

SKILL_ROOT = Path(__file__).resolve().parents[1]
SAMPLE = SKILL_ROOT / "du_an" / "mau_tien_do_can.json"
_spec = importlib.util.spec_from_file_location("tien_do_can_ho", SKILL_ROOT / "scripts" / "tien_do_can_ho.py")
td = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = td
_spec.loader.exec_module(td)

# Tra lịch bằng tay: 28/12/2026 là thứ hai; nghỉ 01/01/2027 và các Chủ nhật 03, 10, 17, 24/01.
ROOMS_SUNDAY_OFF = [("28/12", "31/12"), ("02/01", "06/01"), ("07/01", "11/01"), ("12/01", "15/01"), ("16/01", "20/01"), ("21/01", "25/01")]
RISERS_SUNDAY_OFF = [("02/01", "04/01"), ("07/01", "08/01"), ("12/01", "13/01"), ("16/01", "18/01"), ("21/01", "22/01"), ("26/01", "27/01"), ("26/01", "27/01")]
ROOMS_SUNDAY_ON = [("28/12", "31/12"), ("02/01", "05/01"), ("06/01", "09/01"), ("10/01", "13/01"), ("14/01", "17/01"), ("18/01", "21/01")]


def _spans(tasks: list) -> list[tuple[str, str]]:
    return [(f"{t.start:%d/%m}", f"{t.finish:%d/%m}") for t in tasks]


def _raw() -> dict:
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


def _write(tmp_path: Path, data: dict) -> Path:
    path = tmp_path / "so_lieu.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def test_dates_with_sunday_off() -> None:
    tasks = td.schedule(td.load_spec(SAMPLE))
    rooms = [t for t in tasks if not t.is_riser]
    assert _spans(rooms[::2]) == _spans(rooms[1::2]) == ROOMS_SUNDAY_OFF
    assert _spans([t for t in tasks if t.is_riser]) == RISERS_SUNDAY_OFF


def test_dates_with_sunday_working(tmp_path: Path) -> None:
    tasks = td.schedule(td.load_spec(_write(tmp_path, {**_raw(), "nghi_chu_nhat": False})))
    assert _spans([t for t in tasks if not t.is_riser][::2]) == ROOMS_SUNDAY_ON


def test_schedule_jumps_over_tet(tmp_path: Path) -> None:
    tasks = td.schedule(td.load_spec(_write(tmp_path, {**_raw(), "ngay_bat_dau": "2027-02-02"})))
    assert _spans(tasks[:1]) == [("02/02", "12/02")]  # 02, 03, rồi nghỉ 04–10, làm 11, 12


@pytest.mark.parametrize("change, words", [
    ({"so_ngay_truc": None}, "so_ngay_truc"),
    ({"ngay_nghi": []}, "ngay_nghi"),
    ({"so_ngay_cap": 0}, "so_ngay_cap"),
    ({"ngay_bat_dau": "28/12/2026"}, "yyyy-mm-dd"),
    ({"cap": [{"can": ["A", "B"], "truc": "H1"}, {"can": ["A", "C"], "truc": "H2"}]}, "lặp"),
    ({"cap": [{"can": ["A", "B"], "truc": ["H1", "H2"]}, {"can": ["C", "D"], "truc": "H3"}]}, "xếp trước"),
])
def test_bad_input_is_refused_without_writing(tmp_path: Path, capsys: pytest.CaptureFixture[str], change: dict, words: str) -> None:
    out = tmp_path / "ra.xlsx"
    assert td.main(["--so-lieu", str(_write(tmp_path, {**_raw(), **change})), "--ra", str(out)]) == td.EXIT_BAD_INPUT
    assert words in capsys.readouterr().err
    assert not out.exists()


def test_insert_keeps_other_rows_and_guards_existing_data(tmp_path: Path) -> None:
    source, out = tmp_path / "goc.xlsx", tmp_path / "ra.xlsx"
    book = openpyxl.Workbook()
    for row in range(1, 16):
        book.active.cell(row, 2, f"cũ {row}")
    book.save(source)
    before = source.read_bytes()
    base = ["--so-lieu", str(SAMPLE), "--vao", str(source), "--sheet", "Sheet", "--dong", "5", "--ra", str(out)]
    assert td.main(base) == td.EXIT_BAD_INPUT and not out.exists()
    assert td.main([*base, "--den-dong", "15"]) == 0
    ws = openpyxl.load_workbook(out)["Sheet"]
    assert [ws.cell(r, 2).value for r in range(1, 5)] == ["cũ 1", "cũ 2", "cũ 3", "cũ 4"]
    assert ws["B6"].value == "Combine căn hộ CH05-DK2" and ws["B25"].value == "Combine trục riser H10: CH05A-DD"
    assert source.read_bytes() == before


def test_verify_rejects_a_file_without_computed_values(tmp_path: Path) -> None:
    out = tmp_path / "ra.xlsx"
    assert td.main(["--so-lieu", str(SAMPLE), "--ra", str(out)]) == 0
    assert td.main(["--so-lieu", str(SAMPLE), "--kiem", str(out)]) == td.EXIT_MISMATCH


def test_verify_accepts_right_values_and_catches_a_wrong_or_extra_row(tmp_path: Path) -> None:
    spec = td.load_spec(SAMPLE)
    book = openpyxl.Workbook()
    book.active.append([None, spec["tieu_de_truc"], None, None, None])  # dòng tiêu đề khối không phải dòng lạ
    for task in td.schedule(spec):
        book.active.append([1, task.name, task.start, task.finish, task.days])
    path = tmp_path / "gia_tri.xlsx"
    book.save(path)
    assert td.verify(spec, path) == 0
    book.active["E2"] = 5
    book.save(path)
    assert td.verify(spec, path) == td.EXIT_MISMATCH
    book.active["E2"] = 4
    book.active.append([1, "Combine căn hộ CH99-X", None, None, None])
    book.save(path)
    assert td.verify(spec, path) == td.EXIT_MISMATCH
