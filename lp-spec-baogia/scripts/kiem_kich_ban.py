# -*- coding: utf-8 -*-
"""Nghiệm thu file báo giá bằng kịch bản trên Excel thật (một phiên COM, KHÔNG lưu).

  py -3.13 kiem_kich_ban.py --du-an da1 "<xlsx>"

Kịch bản ở du_an/<mã>_kich_ban.json: đặt ô theo TÊN, so với số tính tay hoặc chữ phải có
("=chữ" là bằng đúng, còn lại là có chứa). Địa chỉ ô dò theo nhãn trong file nên sửa mã làm dời dòng không làm hỏng kịch bản.
Mã thoát 0 mọi kịch bản đạt · 1 có kịch bản lệch."""
import argparse
import io
import json
import sys
import time
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core"))

from lp_baogia.names import SHEET_AREA, SHEET_INPUTS, SHEET_NOTICE, SHEET_PAYMENT, SHEET_ROADMAP, SHEET_SUMMARY, SHEET_UNIT_PRICE  # noqa: E402
from lp_baogia.shape import shape_of_workbook  # noqa: E402
from lp_baogia.sheets.roadmap import FIRST_ROW as ROADMAP_FIRST_ROW, STAFFING_CHECK_SHORT  # noqa: E402
from lp_baogia.staffing_excel import CODE_PATTERN, LABEL_HOLIDAYS, LABEL_REPEAT, LABEL_RISER, LABEL_START  # noqa: E402
from lp_baogia.sheets.area import FIRST_ROW as AREA_FIRST_ROW  # noqa: E402
from lp_baogia.sheets.payment import SCHEDULE_TOTAL_LABEL, SECTION_E_MARK, SECTION_E_ROWS, VO_PAID_LABEL, VO_ROW_COUNT, VO_SECTION_TITLE  # noqa: E402

TOLERANCE = 0.5


def _row(ws, col: str, prefix: str, start: int = 1) -> int:
    for r in range(start, ws.max_row + 1):
        v = ws[f"{col}{r}"].value
        if isinstance(v, str) and v.startswith(prefix):
            return r
    raise KeyError(f"{ws.title}: không thấy ô {col} bắt đầu bằng {prefix!r}")


def name_map(path: Path) -> dict[str, tuple[str, str]]:
    """Tên dùng trong kịch bản → (sheet, ô hoặc vùng)."""
    wb = openpyxl.load_workbook(path)
    pay, prices, summary, area = wb[SHEET_PAYMENT], wb[SHEET_UNIT_PRICE], wb[SHEET_SUMMARY], wb[SHEET_AREA]
    out: dict[str, tuple[str, str]] = {"PA": (SHEET_PAYMENT, "P2"), "KY": (SHEET_PAYMENT, "P3"), "GHI_CHU": (SHEET_NOTICE, "A24")}
    vo = _row(pay, "G", VO_SECTION_TITLE)
    first_item = next(r for r in range(1, vo) if pay[f"M{r}"].fill.fill_type == "solid")
    out["PCT"] = (SHEET_PAYMENT, f"M{first_item}:M{vo - 1}")
    item = next(r for r in range(first_item, vo) if pay[f"J{r}"].value == f"=I{r}")
    out["KL_TT_1"] = (SHEET_PAYMENT, f"J{item}")  # KL thực tế của dòng hạng mục đầu tiên (mặc định = KL hợp đồng)
    for k in range(1, VO_ROW_COUNT + 1):
        out.update({f"VO{k}_KL": (SHEET_PAYMENT, f"I{vo + k}"), f"VO{k}_DG": (SHEET_PAYMENT, f"K{vo + k}"), f"VO{k}_PCT": (SHEET_PAYMENT, f"M{vo + k}"),
                    f"VO{k}_KL_TT": (SHEET_PAYMENT, f"J{vo + k}")})
    e = _row(pay, "G", SECTION_E_MARK)
    for k, key in enumerate(("E_VAT_TU", "E_BHLD", "E_THUONG", "E_PHAT", "E_HO_TRO", "E_PHI_QL")[: len(SECTION_E_ROWS)], 1):
        out[key] = (SHEET_PAYMENT, f"L{e + k}")
    for n in range(1, 11):
        out[f"L{n}"] = (SHEET_PAYMENT, f"N{_row(pay, 'G', f'{n}.   ')}")
    for n in range(1, 8):
        out[f"K{n}"] = (SHEET_PAYMENT, f"N{_row(pay, 'G', f'Kiểm {n} ')}")
    out["DA_TRA_PS"] = (SHEET_PAYMENT, f"N{_row(pay, 'G', VO_PAID_LABEL)}")  # ô nhập: đã thanh toán phần phát sinh và mục E
    sched = _row(pay, "G", "Nội dung mốc thanh toán") + 1
    n_periods = _row(pay, "G", SCHEDULE_TOTAL_LABEL, sched) - sched  # số đợt của lịch do dự án khai, không gõ cứng
    for k in range(1, n_periods + 1):
        out.update({f"DOT{k}_TY_LE": (SHEET_PAYMENT, f"K{sched + k - 1}"), f"DOT{k}_MOC": (SHEET_PAYMENT, f"I{sched + k - 1}"),
                    f"DOT{k}_DA_TRA": (SHEET_PAYMENT, f"N{sched + k - 1}")})
    for r in range(5, prices.max_row + 1):
        code = prices[f"A{r}"].value
        if isinstance(code, str) and code.isupper() and prices[f"C{r}"].value is not None:
            out[code] = (SHEET_UNIT_PRICE, f"C{r}")
    out["KIEM_DAU_VAO"] = (SHEET_SUMMARY, f"C{_row(summary, 'B', 'KIỂM ĐẦU VÀO')}")
    out["DA_DOI"] = (SHEET_SUMMARY, f"C{_row(summary, 'B', 'ĐÃ ĐỔI')}")
    for k, name in enumerate(shape_of_workbook(wb).quote_sheets, 1):  # TONG<k>, GOMVAT<k>: một cặp cho mỗi phương án của file
        total = _row(wb[name], "A", "TỔNG ( CHƯA")
        out[f"TONG{k}"] = (name, f"H{total}")
        out[f"GOMVAT{k}"] = (name, f"H{_row(wb[name], 'A', 'TỔNG ( ĐÃ')}")
    row = AREA_FIRST_ROW
    while isinstance(area[f"A{row}"].value, int):  # dòng tầng có STT số ở cột A; dòng TỔNG CỘNG không có
        out[f"DT_TANG{row - AREA_FIRST_ROW + 1}"] = (SHEET_AREA, f"H{row}")
        row += 1
    out.update(roadmap_names(wb))
    return out


def roadmap_names(wb) -> dict[str, tuple[str, str]]:
    """Tên ô của LO_TRINH, dò theo NHÃN trong sổ O_NHAP và theo chữ tiêu đề cột (không theo địa chỉ gõ cứng):
    LT_NANG_SUAT_<mã>, LT_SO_NGUOI_<mã>, LT_HE_SO_LAP, LT_NGAY_CONG_TD, LT_NGAY_BAT_DAU, LT_NGAY_LE_<k>, LT_KIEM_NHAN_LUC,
    và theo từng bước k (1, 2, …): LT_NGAY_NHAP_k, LT_NGAY_TINH_k, LT_NGAY_DUNG_k, LT_NGUON_k, LT_BAT_DAU_k, LT_KET_THUC_k; LT_TONG_NGAY, LT_KET_THUC_CHUNG."""
    out: dict[str, tuple[str, str]] = {}
    scalar = {LABEL_START: "LT_NGAY_BAT_DAU", LABEL_REPEAT: "LT_HE_SO_LAP", LABEL_RISER: "LT_NGAY_CONG_TD"}
    for sheet, ref, _kind, label in wb[SHEET_INPUTS].iter_rows(min_row=5, max_col=4, values_only=True):
        if sheet != SHEET_ROADMAP or not ref or not isinstance(label, str):
            continue
        match = CODE_PATTERN.match(label)
        if match:
            out[("LT_NANG_SUAT_" if match.group(1) == "Năng suất" else "LT_SO_NGUOI_") + match.group(2)] = (sheet, ref)
        elif label in scalar:
            out[scalar[label]] = (sheet, ref)
        elif label == LABEL_HOLIDAYS:
            col, first, last = ref[0], int(ref.split(":")[0][1:]), int(ref.split(":")[1][1:])
            out.update({f"LT_NGAY_LE_{k + 1}": (sheet, f"{col}{r}") for k, r in enumerate(range(first, last + 1))})
    for sheet, ref, ok, label in wb[SHEET_INPUTS].iter_rows(min_row=5, min_col=6, max_col=9, values_only=True):
        if sheet == SHEET_ROADMAP and label == STAFFING_CHECK_SHORT:
            out["LT_KIEM_NHAN_LUC"] = (sheet, ref)
    ws = wb[SHEET_ROADMAP]
    cols = {str(c.value): c.column_letter for c in ws[ROADMAP_FIRST_ROW - 1] if c.value}
    wanted = {"LT_NGAY_NHAP": "Số ngày làm việc", "LT_NGAY_TINH": "Số ngày tính từ nhân lực", "LT_NGAY_DUNG": "Số ngày đang dùng",
              "LT_NGUON": "Nguồn số ngày", "LT_BAT_DAU": "Ngày bắt đầu", "LT_KET_THUC": "Ngày kết thúc"}
    letters = {key: next((col for text, col in cols.items() if text.startswith(prefix)), None) for key, prefix in wanted.items()}
    row = ROADMAP_FIRST_ROW
    while isinstance(ws[f"A{row}"].value, int):
        out.update({f"{key}_{row - ROADMAP_FIRST_ROW + 1}": (SHEET_ROADMAP, f"{col}{row}") for key, col in letters.items() if col})
        row += 1
    out["LT_TONG_NGAY"] = (SHEET_ROADMAP, f"G{row}")  # dòng Cộng ngay dưới bước cuối
    out["LT_KET_THUC_CHUNG"] = (SHEET_ROADMAP, f"{letters['LT_KET_THUC']}{row}")
    return out


def matches(expected: object, got: object) -> bool:
    if isinstance(expected, str):
        text = "" if got is None else str(got)
        return text.strip() == expected[1:] if expected.startswith("=") else expected in text
    return isinstance(got, (int, float)) and abs(got - expected) <= TOLERANCE if got is not None else expected == 0


def run(path: Path, scenarios: list[dict]) -> list[tuple[str, list[str]]]:
    import win32com.client  # noqa: PLC0415

    names = name_map(path)
    xl = win32com.client.DispatchEx("Excel.Application")
    xl.Visible = xl.DisplayAlerts = xl.ScreenUpdating = False
    results: list[tuple[str, list[str]]] = []
    try:
        wb = xl.Workbooks.Open(str(path), ReadOnly=True)
        cell = lambda key: wb.Worksheets(names[key][0]).Range(names[key][1])  # noqa: E731
        for sc in scenarios:
            unknown = [k for k in (*sc["dat"], *sc["mong"]) if k not in names]
            if unknown:
                results.append((sc["ten"], [f"tên không có trong file: {unknown}"]))
                continue
            saved = [(key, cell(key).Formula) for key in sc["dat"]]
            for key, value in sc["dat"].items():
                cell(key).Value2 = value
            bad = []
            for key, expected in sc["mong"].items():
                got = cell(key).Value2
                if not matches(expected, got):
                    bad.append(f"{key} ({names[key][0]}!{names[key][1]}): mong {expected!r}, đo {got!r}")
            for key, formula in reversed(saved):
                cell(key).Formula = formula
            results.append((sc["ten"], bad))
        wb.Close(False)
    finally:
        xl.Quit()
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Nghiệm thu bằng kịch bản trên Excel thật")
    parser.add_argument("--du-an", dest="code", required=True)
    parser.add_argument("xlsx")
    args = parser.parse_args(argv)
    spec = json.loads((ROOT / "du_an" / f"{args.code}_kich_ban.json").read_text(encoding="utf-8"))
    t0 = time.perf_counter()
    results = run(Path(args.xlsx).resolve(), spec["kich_ban"])
    failed = 0
    for name, bad in results:
        failed += bool(bad)
        print(("ĐỎ   " if bad else "XANH ") + name)
        for line in bad:
            print("       " + line)
    print(f"KẾT QUẢ: {'ĐẠT' if not failed else f'CHƯA ĐẠT — {failed} kịch bản lệch'} ({len(results)} kịch bản, {time.perf_counter() - t0:.0f} giây)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    sys.exit(main())
