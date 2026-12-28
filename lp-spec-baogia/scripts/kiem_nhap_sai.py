# -*- coding: utf-8 -*-
"""Cổng thử sai mọi ô nhập: đặt lần lượt giá trị sai vào TỪNG ô nhập của file báo giá (Excel thật,
một phiên COM riêng, KHÔNG lưu) và đòi có ô Kiểm báo.

  py -3.13 kiem_nhap_sai.py "<xlsx>" [--chi-tiet]

Mã thoát: 0 không ô nào im lặng · 1 có ô im lặng · 2 kịch bản nền đã có ô Kiểm đang báo."""
import argparse
import io
import sys
import time
from collections import Counter
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))

from lp_baogia.bad_input import ProbePlan, build_change_plan, build_plan, progress_value_cell, summary_cells  # noqa: E402
from lp_baogia.names import SHEET_INPUTS, SHEET_SUMMARY, SHEET_UNIT_PRICE  # noqa: E402

BUSY_CODES = (-2147418111, -2146777998)  # Excel đang bận (phiên Excel khác chạy cùng lúc): thử lại
BUSY_RETRIES = 100
FLAG_COL = 12  # cột L của O_NHAP, chỉ ghi trong bản mở tạm


def _retry(action):
    """Chạy một lệnh COM; Excel báo bận thì chờ 0,1 giây rồi thử lại, tối đa BUSY_RETRIES lần."""
    import pywintypes  # noqa: PLC0415

    for attempt in range(BUSY_RETRIES):
        try:
            return action()
        except pywintypes.com_error as e:
            codes = {e.hresult, e.excepinfo[5] if e.excepinfo else None}
            if not codes & set(BUSY_CODES) or attempt == BUSY_RETRIES - 1:
                raise
            time.sleep(0.1)
    raise AssertionError("không tới đây")


def _put(cell, prop: str, value: object) -> None:
    _retry(lambda: setattr(cell, prop, value))


def _originals(path: Path, scenario: tuple = ()) -> dict[tuple[str, str], object]:
    """Giá trị/công thức gốc của mọi ô trong sổ ô nhập, đã áp kịch bản nền; dùng để trả ô về như cũ."""
    import openpyxl  # noqa: PLC0415
    from openpyxl.utils import get_column_letter, range_boundaries  # noqa: PLC0415

    wb = openpyxl.load_workbook(path)
    out: dict[tuple[str, str], object] = {}
    for sheet, ref in wb[SHEET_INPUTS].iter_rows(min_row=5, max_col=2, values_only=True):
        if sheet and ref:
            for row in wb[sheet][ref] if ":" in ref else ((wb[sheet][ref],),):
                for cell in row:
                    out[(sheet, cell.coordinate)] = "" if cell.value is None else cell.value
    for sheet, ref, value in scenario:
        c0, r0, c1, r1 = range_boundaries(ref)
        for row in range(r0, r1 + 1):
            for col in range(c0, c1 + 1):
                out[(sheet, f"{get_column_letter(col)}{row}")] = value
    return out


def _open():
    import win32com.client  # noqa: PLC0415  (chỉ cần khi chạy cổng này)

    xl = win32com.client.DispatchEx("Excel.Application")
    xl.Visible = False
    xl.DisplayAlerts = False
    xl.ScreenUpdating = False
    xl.EnableEvents = False
    return xl


def _book(xl, path: Path):
    """Mở file chỉ đọc trong phiên Excel đang có (hai lượt thử dùng chung một phiên, mỗi lượt một bản mở sạch)."""
    return _retry(lambda: xl.Workbooks.Open(str(path), ReadOnly=True))


def _install_flags(wb, plan: ProbePlan):
    """Ghi công thức cờ vào O_NHAP của bản mở tạm; trả về ô đọc một lần: (số cờ, các ô tiền)."""
    ws = wb.Worksheets(SHEET_INPUTS)
    for k, flag in enumerate(plan.flags):
        ws.Cells(5 + k, FLAG_COL).Formula = "=" + flag
    n = len(plan.flags)
    ws.Cells(1, FLAG_COL).Formula = f"=SUM(L5:L{4 + n})"
    for k, ref in enumerate(plan.money):
        ws.Cells(1, FLAG_COL + 1 + k).Formula = f'=IF(ISERROR({ref}),"#",{ref})'
    return ws.Range(ws.Cells(1, FLAG_COL), ws.Cells(1, FLAG_COL + len(plan.money)))


def run(xl, path: Path, plan: ProbePlan) -> tuple[tuple, list[tuple], int]:
    """Trả về (mốc, danh sách im lặng, số phép thử làm tiền đổi)."""
    wb = _book(xl, path)
    try:
        for sheet, ref, value in plan.scenario:
            wb.Worksheets(sheet).Range(ref).Value2 = value
        reader = _install_flags(wb, plan)
        xl.CalculateFull()
        base = reader.Value2[0]
        if base[0]:
            return base, [], 0
        silent, moved = [], 0
        sheets = {p.sheet: wb.Worksheets(p.sheet) for p in plan.probes}
        originals = _originals(path, plan.scenario)
        for p in plan.probes:
            cell = sheets[p.sheet].Range(p.cell)
            old = originals[(p.sheet, p.cell)]
            if p.value is None:
                _put(cell, "Formula", "")
            else:
                _put(cell, "Value2", p.value)
            now = _retry(lambda: reader.Value2)[0]
            _put(cell, "Formula", old)
            changed = now[1:] != base[1:]
            moved += changed
            if not now[0]:
                silent.append((p, now[1:] if changed else None))
        end = _retry(lambda: reader.Value2)[0]
        if end != base:
            raise RuntimeError(f"Trả ô về giá trị cũ không sạch: {base} → {end}")
        return base, silent, moved
    finally:
        _retry(lambda: wb.Close(False))


def run_changes(xl, path: Path, plan: ProbePlan) -> tuple[int, int, list]:
    """Lượt hai: giá trị hợp lệ khác. Tổng báo giá đổi mà hai dòng KIỂM ĐẦU VÀO, ĐÃ ĐỔI giữ nguyên chữ → im lặng.
    PKT đặt 1.000.000 để số gói phòng kỹ thuật có vào tiền; phương án, kỳ và % thực hiện lấy theo kịch bản nền để KL thực tế có vào
    giá trị thực hiện của THANH_TOAN (theo dõi cùng các tổng). Trả về (số phép, số phép làm tổng đổi, danh sách im lặng)."""
    probes = build_change_plan(path)
    wb = _book(xl, path)
    try:
        prices = wb.Worksheets(SHEET_UNIT_PRICE)
        row = next(r for r in range(1, 60) if prices.Cells(r, 1).Value2 == "PKT")
        prices.Cells(row, 3).Value2 = 1_000_000
        for sheet, ref, value in plan.scenario:
            wb.Worksheets(sheet).Range(ref).Value2 = value
        ws = wb.Worksheets(SHEET_INPUTS)
        texts = [f"{SHEET_SUMMARY}!{c}" for c in summary_cells(path)]
        # plan.money = tổng từng phương án rồi dòng (10) của THANH_TOAN: thay dòng (10) bằng giá trị thực hiện của phần báo giá
        money = (*plan.money[:-1], progress_value_cell(path))
        n = len(money)
        cells = [*(f"=ROUND({m},0)" for m in money), *(f'=IFERROR({t},"#")' for t in texts)]
        for k, f in enumerate(cells):
            ws.Cells(1, FLAG_COL + k).Formula = f
        reader = ws.Range(ws.Cells(1, FLAG_COL), ws.Cells(1, FLAG_COL + len(cells) - 1))
        base = _retry(lambda: reader.Value2)[0]
        silent, moved = [], 0
        originals = _originals(path, (*plan.scenario, (SHEET_UNIT_PRICE, f"C{row}", 1_000_000)))
        sheets = {p.sheet: wb.Worksheets(p.sheet) for p in probes}
        for p in probes:
            cell = sheets[p.sheet].Range(p.cell)
            old = originals[(p.sheet, p.cell)]
            _put(cell, "Value2", p.value)
            now = _retry(lambda: reader.Value2)[0]
            _put(cell, "Formula", old)
            if now[:n] != base[:n]:
                moved += 1
                if now[n:] == base[n:]:
                    silent.append(p)
        if _retry(lambda: reader.Value2)[0] != base:
            raise RuntimeError("Lượt hai: trả ô về giá trị cũ không sạch")
        return len(probes), moved, silent
    finally:
        _retry(lambda: wb.Close(False))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Thử giá trị sai vào từng ô nhập của file báo giá")
    parser.add_argument("xlsx")
    parser.add_argument("--chi-tiet", action="store_true", help="in mọi phép thử im lặng (mặc định 40 dòng đầu)")
    parser.add_argument("--sheet", action="append", help="chỉ thử ô nhập của sheet này (lặp được)")
    args = parser.parse_args(argv)
    path = Path(args.xlsx).resolve()
    plan = build_plan(path)
    if args.sheet:
        plan = replace(plan, probes=tuple(p for p in plan.probes if p.sheet in args.sheet))
    t0 = time.perf_counter()
    xl = _open()
    try:
        return _report(xl, path, plan, args.chi_tiet, t0)
    finally:
        _retry(xl.Quit)


def _report(xl, path: Path, plan: ProbePlan, verbose: bool, t0: float) -> int:
    base, silent, moved = run(xl, path, plan)
    if base[0]:
        print(f"KẾT QUẢ: KHÔNG CHẠY — kịch bản nền đã có {base[0]:.0f} ô Kiểm đang báo; chạy kiem_bao_gia.py trước")
        return 2
    print(f"ô nhập: {plan.input_cells} (ô chữ không thử: {plan.exempt_cells}); phép thử: {len(plan.probes)}; làm tiền đổi: {moved}; "
          f"ô Kiểm theo dõi: {len(plan.flags)}; {time.perf_counter() - t0:.0f} giây")
    for (sheet, label), n in Counter((p.sheet, p.label) for p, _m in silent).items():
        print(f"  IM LẶNG {n:>4} phép  {sheet}: {label}")
    for p, money in silent if verbose else silent[:40]:
        print(f"    {p.sheet}!{p.cell} = {p.value!r} → {'tiền không đổi' if money is None else 'TIỀN ĐỔI ' + str(money)}")
    try:
        count, changed, hidden = run_changes(xl, path, plan)
    except ValueError as e:  # file dựng bằng bản mã cũ, chưa có dòng KIỂM ĐẦU VÀO / ĐÃ ĐỔI
        print(f"KẾT QUẢ: CHƯA ĐẠT — không chạy được lượt hai ({e}); dựng lại file bằng lap_bao_gia.py")
        return 1
    print(f"đổi sang giá trị hợp lệ khác: {count} phép; làm tổng báo giá đổi: {changed}; không dòng nào nói ra: {len(hidden)}")
    for p in hidden[:40]:
        print(f"    {p.sheet}!{p.cell} = {p.value!r}  {p.label}")
    bad = len(silent) + len(hidden)
    print("KẾT QUẢ: " + ("ĐẠT" if not bad else f"CHƯA ĐẠT — {bad} phép thử im lặng"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    sys.exit(main())
