# -*- coding: utf-8 -*-
"""kiem_mail.py: số trong mail phải có trong file đính kèm hoặc tính ra được từ file."""
import sys
from pathlib import Path

import openpyxl
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import kiem_mail  # noqa: E402


@pytest.fixture
def book(tmp_path: Path) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Tổng", 3000000, -1200000])
    ws.append(["Bỏ bản vẽ combine còn 2.500.000 đ"])
    hidden = wb.create_sheet("AN")
    hidden.append([7777777])
    hidden.sheet_state = "hidden"
    path = tmp_path / "gui.xlsx"
    wb.save(path)
    return path


def run(tmp_path: Path, book: Path, body: str, *extra: str) -> int:
    mail = tmp_path / "mail.html"
    mail.write_text(f"<style>p{{margin:9.999.999}}</style><p>{body}</p>", encoding="utf-8")
    return kiem_mail.main(["--mail", str(mail), "--file", str(book), *extra])


def test_amounts_in_cells_and_in_text_match(tmp_path, book):
    assert run(tmp_path, book, "Tổng <b>3.000.000</b> đ, trừ 1.200.000 đ, còn 2.500.000 đ.") == 0


def test_old_price_is_reported(tmp_path, book, capsys):
    assert run(tmp_path, book, "Tổng 3.000.001 đ") == 1
    assert "3.000.001" in capsys.readouterr().out


def test_amount_only_on_a_hidden_sheet_does_not_count(tmp_path, book):
    assert run(tmp_path, book, "7.777.777 đ") == 1


def test_derived_amount_needs_a_correct_formula(tmp_path, book):
    body = "Phần chung 1.800.000 đ"
    assert run(tmp_path, book, body) == 1
    assert run(tmp_path, book, body, "--tinh", "1.800.000=3.000.000-1.200.000") == 0
    assert run(tmp_path, book, body, "--tinh", "1800000=3000000-1100000") == 2
    assert run(tmp_path, book, body, "--tinh", "1800000=3000000-1200001") == 2


def test_blank_blocks_sending_but_not_drafting(tmp_path, book):
    body = "3.000.000 đ, trước ngày &lt;cần bổ sung: dd/mm/yyyy&gt;"
    assert run(tmp_path, book, body) == 1
    assert run(tmp_path, book, body, "--nhap") == 0


@pytest.mark.parametrize("wrong", ["3500000 đ", "3500000đ", "3500000VND", "3500000", "35000 đ", "3,500,000 đ", "3 500 000 đ", "3,5 tỷ", "500 triệu", "500tr", "3,5tr"])
def test_wrong_amount_is_reported_however_it_is_written(tmp_path, book, wrong):
    assert run(tmp_path, book, f"3.000.000 đ, {wrong}") == 1


@pytest.mark.parametrize("right", ["3000000đ", "3,000,000 đ", "3 000 000 đ", "3 triệu", "1,2tr"])
def test_right_amount_passes_however_it_is_written(tmp_path, book, right):
    assert run(tmp_path, book, right) == 0


@pytest.mark.parametrize(
    "words",
    ["file GIA_20261226.xlsx, ngày 26/12/2026, 249 căn", "0901234567", "+84903123456", "TCVN 11823", "Có 2 tỷ lệ cần nêu", "Option 2 tỷ lệ giảm 9 %"],
)
def test_ordinary_words_are_not_amounts(tmp_path, book, words):
    assert run(tmp_path, book, f"3.000.000 đ. {words}") == 0


def test_inline_tags_do_not_split_an_amount(tmp_path, book):
    assert run(tmp_path, book, "<span>3.000</span><b>.000</b> đ") == 0
    assert run(tmp_path, book, "3.000.000 đ và 3.500.00<b>0</b> đ") == 1


def test_adjacent_table_cells_stay_separate(tmp_path, book):
    assert run(tmp_path, book, "<table><tr><td>3.000.000</td><td>1.200.000</td><td>13</td><td>249</td><td>100</td></tr></table>") == 0


@pytest.mark.parametrize("blank", ["<cần bổ sung: ngày>", "Cần bổ sung", "cần bổ\nsung", "cần&nbsp;bổ sung", "cần <b>bổ sung</b>"])
def test_blank_is_found_however_it_is_written(tmp_path, book, blank):
    assert run(tmp_path, book, f"3.000.000 đ {blank}") == 1


def test_hidden_rows_and_columns_do_not_count(tmp_path, book):
    wb = openpyxl.load_workbook(book)
    ws = wb.active
    ws["A5"], ws["F1"] = 9999000, 8888000
    ws.row_dimensions[5].hidden = True
    ws.column_dimensions["F"].hidden = True
    wb.save(book)
    assert run(tmp_path, book, "9.999.000 đ") == 1
    assert run(tmp_path, book, "8.888.000 đ") == 1


def test_workbook_never_recalculated_or_broken_cannot_be_checked(tmp_path, book):
    wb = openpyxl.load_workbook(book)
    wb.active["A9"] = "=B1+C1"
    wb.save(book)
    assert run(tmp_path, book, "3.000.000 đ") == 2
    book.write_bytes(b"hong")
    assert run(tmp_path, book, "3.000.000 đ") == 2


def test_derived_amount_cannot_use_small_quantities(tmp_path, book):
    assert run(tmp_path, book, "3.000.249 đ", "--tinh", "3000249=3000000+249") == 2


def test_mail_without_any_amount_fails(tmp_path, book):
    assert run(tmp_path, book, "Kính gửi anh") == 1
