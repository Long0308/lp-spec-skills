# -*- coding: utf-8 -*-
"""Các phép đo của T24 (giám khảo vòng 8): địa chỉ ô nêu trong HUONG_DAN phải trỏ tới ô có nội dung;
nguồn PKT đếm dòng Technical Room bằng công thức; THONG_BAO_TT tự mang cảnh báo; có Kiểm 6.
T25 (giám khảo vòng 9): Kiểm thuế suất và kiểm tra nhập VAT; Kiểm đơn giá bắt buộc; mục E 6 dòng đúng Bill,
(7) một ô nhập; Kiểm 6 bắt số âm ở VO và mục E."""
from __future__ import annotations

import re
from pathlib import Path

import openpyxl
import pytest

from lp_baogia import build_workbook, default_logo_path, load_project
from lp_baogia.gate import has_input_fill
from lp_baogia.names import SHEET_GUIDE, SHEET_NOTICE, SHEET_PAYMENT, SHEET_UNIT_PRICE
from lp_baogia.sheets.payment import CUMULATIVE_MARK, LINE7_LABEL, PROGRESS_OUT_OF_RANGE, SECTION_E_MARK, SECTION_E_ROWS, VO_SECTION_TITLE
from lp_baogia.sheets.quote_form import TECH_ROOM_MARK
from lp_baogia.sheets.unit_price import PRICE_MISSING_TEXT, VAT_OUT_OF_RANGE_PREFIX, VAT_UNSET_TEXT

CELL_REF = re.compile(r"(?:(?P<sheet>[A-Z_]+)!)?(?<![A-Za-z_\d])\$?(?P<col>[A-Z]{1,2})\$?(?P<row>\d{1,3})(?![\w])")
GATE_NAME = re.compile(r"cổng\s+G\d|G1–G5")  # tên cổng kiểm, không phải ô
SHEET_ALIASES = {"Option 01, 02, 03": "Option 01", "DIEN_GIAI_OP1..3": "DIEN_GIAI_OP1"}


@pytest.fixture(scope="module")
def wb(tmp_path_factory: pytest.TempPathFactory):
    out = tmp_path_factory.mktemp("t24") / "DA1_t24.xlsx"
    build_workbook(load_project("da1"), out, default_logo_path())
    return openpyxl.load_workbook(out)


def _has_content(cell) -> bool:
    return cell.value is not None or has_input_fill(cell)


def guide_references(wb) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """(địa chỉ kiểm được, địa chỉ hỏng) cho mọi ô địa chỉ nêu trong HUONG_DAN; sheet lấy từ cột A (hoặc đầu cột B)."""
    guide = wb[SHEET_GUIDE]
    checked: list[tuple[str, str]] = []
    broken: list[tuple[str, str]] = []
    for r in range(1, guide.max_row + 1):
        a = guide[f"A{r}"].value
        b = guide[f"B{r}"].value
        sheet = SHEET_ALIASES.get(a, a) if isinstance(a, str) else None
        if isinstance(b, str) and sheet not in wb.sheetnames:
            head = b.split(" ")[0]
            sheet = SHEET_ALIASES.get(head, head)
        if sheet not in wb.sheetnames:
            continue
        for text in (b, guide[f"C{r}"].value):
            if not isinstance(text, str):
                continue
            text = GATE_NAME.sub(" ", text)
            for m in CELL_REF.finditer(text):
                target = m.group("sheet") if m.group("sheet") in wb.sheetnames else sheet
                ref = f"{m.group('col')}{m.group('row')}"
                (checked if _has_content(wb[target][ref]) else broken).append((target, ref))
    return checked, broken


def test_every_cell_address_in_guide_points_to_a_filled_cell(wb) -> None:
    checked, broken = guide_references(wb)
    assert len(checked) >= 40, f"quét quá ít địa chỉ: {len(checked)}"
    assert broken == [], f"địa chỉ trỏ ô trống: {broken} (kiểm {len(checked) + len(broken)})"


def test_pkt_source_counts_tech_room_rows_by_formula(wb) -> None:
    ws = wb[SHEET_UNIT_PRICE]
    row = next(r for r in range(5, ws.max_row + 1) if ws[f"A{r}"].value == "PKT")
    source = ws[f"E{row}"].value
    assert source.startswith("=") and source.count(f'COUNTIF(\'Option 01\'!$B$13:$B$400,"*{TECH_ROOM_MARK}*")') == 3
    assert "Golden Palace" in source and "12000000" in source
    option = wb["Option 01"]
    rows = sum(1 for r in range(13, option.max_row + 1) if isinstance(option[f"B{r}"].value, str) and TECH_ROOM_MARK in option[f"B{r}"].value)
    assert rows == 23  # 3 hầm + 6 khối đế + 13 nhóm tháp + 1 mái


def test_notice_remark_and_line10_carry_warnings(wb) -> None:
    ws = wb[SHEET_NOTICE]
    pay = wb[SHEET_PAYMENT]
    check_rows = [r for r in range(1, pay.max_row + 1) if isinstance(pay[f"G{r}"].value, str) and pay[f"G{r}"].value.startswith("Kiểm ")]
    assert len(check_rows) == 7
    remark = ws["A24"].value
    assert remark.startswith('="Ghi chú:"')
    for k in (0, 1, 3, 4, 5, 6):  # Kiểm 1, 2, 4, 5, 6, 7
        assert f"{SHEET_PAYMENT}!$N${check_rows[k]}" in remark
    assert f"{SHEET_PAYMENT}!$N${check_rows[2]}" not in remark  # Kiểm 3 là số, không nối chữ
    label = ws["B23"].value
    assert label.startswith("=") and "số âm" in label and "G23<0" in label
    assert "mục A dòng 3 (ô G12)" in ws["J12"].value


def _row_starting(ws, col: str, prefix: str) -> int:
    return next(r for r in range(1, ws.max_row + 1) if isinstance(ws[f"{col}{r}"].value, str) and ws[f"{col}{r}"].value.startswith(prefix))


def test_check_6_flags_progress_out_of_range_and_negative_inputs(wb) -> None:
    """T25 G5: Kiểm 6 bắt cả khối lượng/đơn giá VO âm (I213 = −5) và Thành tiền mục E âm, ngoài % ngoài 0–100 %."""
    pay = wb[SHEET_PAYMENT]
    vo_first = _row_starting(pay, "G", VO_SECTION_TITLE) + 1
    e_first = _row_starting(pay, "G", SECTION_E_MARK) + 1
    e_last = e_first + len(SECTION_E_ROWS) - 1
    f = pay[f"N{_row_starting(pay, 'G', 'Kiểm 6')}"].value
    assert f.startswith(f"=IF(SUMPRODUCT((M8:M{e_last}<0)+(M8:M{e_last}>1))+")
    assert f"(I{vo_first}:K{vo_first + 2}<0)" in f and f"(L{e_first}:L{e_last}<0)" in f
    assert PROGRESS_OUT_OF_RANGE in f and "số tiền âm" in PROGRESS_OUT_OF_RANGE


# ---------------------------------------------------------------- T25 (giám khảo vòng 9)
def test_section_e_follows_bill_and_line_7_is_single_input(wb) -> None:
    """G3: mục E 6 dòng nguyên văn Bill trong thân bảng, Thành tiền là ô nhập, Giá trị thực hiện ±L; (7) một ô nhập, nhãn Bill ở cả hai sheet."""
    pay = wb[SHEET_PAYMENT]
    head = _row_starting(pay, "G", SECTION_E_MARK)
    assert pay[f"A{head}"].value == "E"
    for k, (label, sign) in enumerate(SECTION_E_ROWS, 1):
        r = head + k
        assert pay[f"G{r}"].value == label and has_input_fill(pay[f"L{r}"]) and pay[f"L{r}"].value is None
        assert pay[f"N{r}"].value == (f"=-L{r}" if sign < 0 else f"=L{r}")
    row7 = _row_starting(pay, "G", "7.   ")
    assert pay[f"G{row7}"].value == f"7.   {LINE7_LABEL}" and has_input_fill(pay[f"N{row7}"]) and pay[f"N{row7}"].value is None
    row3 = _row_starting(pay, "G", "3.   ")
    e_contract = _row_starting(pay, "G", "Mục E gồm VAT")
    vo_contract = _row_starting(pay, "G", "Phần phát sinh gồm VAT")
    assert pay[f"N{row3}"].value.endswith(f"+ROUND(N{vo_contract},0)+ROUND(N{e_contract},0)")
    total = _row_starting(pay, "G", "Tổng giá trị gói thầu (Chưa VAT)")
    e_total = _row_starting(pay, "G", "Trong đó: mục E")
    assert pay[f"L{total}"].value == f"=SUBTOTAL(9,L8:L{head - 1})+L{e_total}"
    notice = wb[SHEET_NOTICE]
    assert notice["B20"].value == f"{LINE7_LABEL}, {CUMULATIVE_MARK}"
    assert CUMULATIVE_MARK in notice["B19"].value and "hàng kỳ" not in notice["B19"].value
    assert notice["G11"].value == f"={SHEET_PAYMENT}!L{vo_contract}+{SHEET_PAYMENT}!L{e_contract}"
    assert "ADJUSTMENT" not in " ".join(str(pay[f"G{r}"].value) for r in range(1, pay.max_row + 1) if pay[f"G{r}"].value)
    assert not any(isinstance(pay[f"G{r}"].value, str) and pay[f"G{r}"].value.startswith("KHẤU TRỪ, THƯỞNG") for r in range(1, pay.max_row + 1))


def test_vat_rate_check_in_don_gia_and_mirrors(wb) -> None:
    """G1: kiểm tra nhập VAT 0…VAT_MAX; dòng Kiểm thuế suất; chữ hiện ở Option (ghi chú dòng thuế), TONG_HOP và A24."""
    dg = wb[SHEET_UNIT_PRICE]
    vat_row, max_row = _row_starting(dg, "A", "VAT"), _row_starting(dg, "A", "VAT_MAX")
    assert dg[f"C{max_row}"].value == 0.2 and "%" in dg[f"C{max_row}"].number_format
    check_row = _row_starting(dg, "B", "Kiểm thuế suất")
    f = dg[f"C{check_row}"].value
    assert f == (f'=IF(OR({SHEET_UNIT_PRICE}!$C${vat_row}<0,{SHEET_UNIT_PRICE}!$C${vat_row}>{SHEET_UNIT_PRICE}!$C${max_row}),'
                 f'"{VAT_OUT_OF_RANGE_PREFIX}"&TEXT({SHEET_UNIT_PRICE}!$C${max_row},"0 %"),IF({SHEET_UNIT_PRICE}!$C${vat_row}=0,"{VAT_UNSET_TEXT}","Hợp lệ"))')
    dv = next(d for d in dg.data_validations.dataValidation if f"C{vat_row}" in str(d.sqref).split())
    assert (dv.type, dv.operator, str(dv.formula1), str(dv.formula2)) == ("decimal", "between", "0", f"$C${max_row}")
    ref = f"{SHEET_UNIT_PRICE}!$C${check_row}"
    for name in ("Option 01", "Option 02", "Option 03"):
        ws = wb[name]
        r = _row_starting(ws, "A", "THUẾ GTGT")
        assert ws[f"I{r}"].value == f'=IF({ref}="Hợp lệ","",{ref})'
    summary = wb["TONG_HOP"]
    tax = _row_starting(summary, "B", "Thuế GTGT")
    assert ref in summary[f"F{tax}"].value
    assert ref in wb[SHEET_NOTICE]["A24"].value


def test_required_price_check_in_don_gia_and_tong_hop(wb) -> None:
    """G2: đơn giá bắt buộc trống/0 hoặc tham số âm → dòng Kiểm đơn giá LỆCH; TONG_HOP hiện ngay dưới bảng tổng."""
    dg = wb[SHEET_UNIT_PRICE]
    row = _row_starting(dg, "B", "Kiểm đơn giá")
    last = max(r for r in range(5, row) if isinstance(dg[f"A{r}"].value, str))
    cell_of = {dg[f"A{r}"].value: f"C{r}" for r in range(5, last + 1)}
    blocks = ",".join(f"N({cell_of[c]})<=0" for c in ("P_HAM", "M_HAM", "F_HAM", "E_HAM"))  # giá riêng tầng hầm cũng là giá bắt buộc
    ratios = ",".join(cell_of[c] for c in ("K_PKT_B1", "K_PKT_B2", "K_PKT_B3", "K_PKT_MAI", "K_THUE", "VAT_MAX"))
    assert dg[f"C{row}"].value == (f"=IF(OR(SUMPRODUCT(--ISNUMBER(C5:C10))<ROWS(C5:C10),MIN(C5:C10)<=0,MIN(C5:C{last})<0,"
                                   f'SUMPRODUCT(--ISTEXT(C5:C{last}))>0,{blocks},MIN({ratios})<0,MAX({ratios})>1),"{PRICE_MISSING_TEXT}","Hợp lệ")')
    assert [dg[f"A{r}"].value for r in range(5, 11)] == ["KT", "KC", "P", "M", "F", "E"]
    summary = wb["TONG_HOP"]
    r = _row_starting(summary, "B", "Kiểm đơn giá DON_GIA")
    assert summary[f"C{r}"].value == f"={SHEET_UNIT_PRICE}!$C${row}"
    assert r == _row_starting(summary, "B", "Kiểm chéo với sheet DIEN_GIAI_OP") + 1
