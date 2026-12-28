# -*- coding: utf-8 -*-
"""Tiến độ combine căn hộ theo cặp và trục riser: dựng bảng Excel có công thức sống, rồi đối chiếu với phép tính độc lập.

  py -3.13 scripts/tien_do_can_ho.py --so-lieu du_an/<mã>_tien_do_can.json --ra "<xlsx mới>"
  py -3.13 scripts/tien_do_can_ho.py --so-lieu <json> --vao "<xlsx tiến độ có sẵn>" --sheet Sheet1 --dong 99 [--den-dong 110] --ra "<xlsx mới>"
  powershell -NoProfile -File scripts/tinh_lai.ps1 -Path "<xlsx mới>" -Luu
  py -3.13 scripts/tien_do_can_ho.py --so-lieu <json> --kiem "<xlsx mới đã tính lại>"

Luật (references/tien-do-can-ho-truc.md): hai căn một cặp làm song song; cặp chung trục riser xếp trước, cặp không chung
trục xếp cuối; cặp sau bắt đầu ngày làm việc kế tiếp; trục bắt đầu ngày làm việc kế tiếp sau khi CẢ HAI căn xong và chạy
song song với cặp sau. Vướng Chủ nhật hay ngày lễ thì cộng thêm ngày. Khác LO_TRINH (thứ hai–thứ sáu): ở đây làm cả thứ bảy.

--vao không sửa file gốc: đọc, chép định dạng dòng --dong (tiêu đề) và dòng kế (hạng mục), ghi ra --ra. Vùng ghi đè đang có
chữ thì phải khai --den-dong đúng dòng cuối của danh sách cũ.
Mã thoát: 0 đạt | 1 --kiem lệch | 2 thiếu hoặc sai đầu vào (không ghi tệp).
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.worksheet import Worksheet

EXIT_MISMATCH = 1
EXIT_BAD_INPUT = 2
SETTINGS = "NGÀY NGHỈ"
HOLIDAY_FIRST, HOLIDAY_LAST = 10, 31
CALENDAR = f"'{SETTINGS}'!$B$6,'{SETTINGS}'!$A${HOLIDAY_FIRST}:$A${HOLIDAY_LAST}"
REQUIRED = ("tieu_de_can", "tieu_de_truc", "ngay_bat_dau", "so_ngay_cap", "so_ngay_truc", "nghi_chu_nhat", "ngay_nghi", "cap")


class InputError(ValueError):
    """Đầu vào thiếu hoặc sai: dừng, không tự điền."""


@dataclass(frozen=True)
class Task:
    name: str
    pair: int  # chỉ số cặp, từ 0
    is_riser: bool
    start: date
    finish: date
    days: int


def load_spec(path: Path) -> dict[str, Any]:
    spec = json.loads(path.read_text(encoding="utf-8"))
    missing = [k for k in REQUIRED if spec.get(k) in (None, "", [])]
    if missing:
        raise InputError(f"thiếu trường: {', '.join(missing)} (không tự điền, hỏi người giao việc)")
    for key in ("so_ngay_cap", "so_ngay_truc"):
        if isinstance(spec[key], bool) or not isinstance(spec[key], int) or spec[key] < 1:
            raise InputError(f"{key} phải là số nguyên từ 1")
    if not isinstance(spec["nghi_chu_nhat"], bool):
        raise InputError("nghi_chu_nhat phải là true hoặc false")
    try:
        date.fromisoformat(spec["ngay_bat_dau"])
        holidays = [date.fromisoformat(h[0]) for h in spec["ngay_nghi"]]
    except (TypeError, ValueError, IndexError) as exc:
        raise InputError(f"ngày phải có dạng yyyy-mm-dd: {exc}") from exc
    if len(set(holidays)) != len(holidays) or len(holidays) > HOLIDAY_LAST - HOLIDAY_FIRST + 1:
        raise InputError(f"ngày nghỉ bị lặp hoặc quá {HOLIDAY_LAST - HOLIDAY_FIRST + 1} ngày")
    rooms = [room for pair in spec["cap"] for room in pair["can"]]
    if len(set(rooms)) != len(rooms):
        raise InputError("có căn bị lặp (hai phòng cùng loại phải ghi kèm số phòng, vd CH06-K và CH08-K)")
    seen_separate = False
    for number, pair in enumerate(spec["cap"], 1):
        shared = isinstance(pair["truc"], str)
        if len(pair["can"]) not in (1, 2) or not pair["truc"]:
            raise InputError(f"cặp {number}: cần 1 hoặc 2 căn và tên trục")
        if shared and len(pair["can"]) != 2:
            raise InputError(f"cặp {number}: trục chung phải có đúng 2 căn")
        if not shared and len(pair["truc"]) != len(pair["can"]):
            raise InputError(f"cặp {number}: trục riêng thì mỗi căn một trục, đúng thứ tự")
        if shared and seen_separate:
            raise InputError(f"cặp {number} chung trục phải xếp trước các cặp không chung trục")
        seen_separate = seen_separate or not shared
    return spec


def riser_names(pair: dict[str, Any]) -> list[str]:
    if isinstance(pair["truc"], str):
        return [f"Combine trục riser {pair['truc']}: {pair['can'][0]} với {pair['can'][1]}"]
    return [f"Combine trục riser {riser}: {room}" for riser, room in zip(pair["truc"], pair["can"])]


def schedule(spec: dict[str, Any]) -> list[Task]:
    """Phép tính độc lập với Excel, dùng để đối chiếu."""
    holidays = {date.fromisoformat(h[0]) for h in spec["ngay_nghi"]}

    def is_off(day: date) -> bool:
        return day in holidays or (spec["nghi_chu_nhat"] and day.weekday() == 6)

    def next_workday(day: date) -> date:
        day += timedelta(days=1)
        while is_off(day):
            day += timedelta(days=1)
        return day

    def finish_of(start: date, days: int) -> date:
        for _ in range(days - 1):
            start = next_workday(start)
        return start

    rooms: list[Task] = []
    risers: list[Task] = []
    previous = date.fromisoformat(spec["ngay_bat_dau"]) - timedelta(days=1)
    for index, pair in enumerate(spec["cap"]):
        start = next_workday(previous)
        previous = finish_of(start, spec["so_ngay_cap"])
        rooms += [Task(f"Combine căn hộ {r}", index, False, start, previous, spec["so_ngay_cap"]) for r in pair["can"]]
        begin = next_workday(previous)
        end = finish_of(begin, spec["so_ngay_truc"])
        risers += [Task(n, index, True, begin, end, spec["so_ngay_truc"]) for n in riser_names(pair)]
    return rooms + risers


def write_settings(book: openpyxl.Workbook, spec: dict[str, Any]) -> None:
    ws = book.create_sheet(SETTINGS)
    side = Side(style="thin")
    border = Border(side, side, side, side)

    def put(row: int, col: int, value: Any, is_input: bool = False, bold: bool = False) -> None:
        cell = ws.cell(row, col, value)
        cell.font = Font(name="Tahoma", size=11, bold=bold, color="0000FF" if is_input else "000000")
        cell.border = border
        cell.alignment = Alignment(horizontal="left" if col != 2 or row >= HOLIDAY_FIRST - 1 else "center", vertical="center", wrap_text=True)

    ws["A1"] = "CÀI ĐẶT TIẾN ĐỘ CĂN HỘ VÀ TRỤC RISER (sửa ô chữ xanh, ngày tự tính lại)"
    ws["A1"].font = Font(name="Tahoma", size=11, bold=True)
    notes = spec.get("ghi_chu", {})
    rows = (
        ("Số ngày cho 1 cặp căn (2 căn làm song song)", spec["so_ngay_cap"], notes.get("so_ngay_cap", "")),
        ("Số ngày combine 1 trục riser", spec["so_ngay_truc"], notes.get("so_ngay_truc", "")),
        ("Nghỉ Chủ nhật? (CÓ / KHÔNG)", "CÓ" if spec["nghi_chu_nhat"] else "KHÔNG", "Vướng Chủ nhật hoặc ngày lễ thì tự cộng thêm ngày"),
        ("Mã ngày nghỉ tuần (tự tính)", '=IF(B5="CÓ","0000001","0000000")', "Không sửa ô này"),
        ("Ngày bắt đầu cặp đầu tiên", date.fromisoformat(spec["ngay_bat_dau"]), notes.get("ngay_bat_dau", "")),
    )
    for row, (label, value, note) in enumerate(rows, 3):
        put(row, 1, label)
        put(row, 2, value, is_input=row != 6)
        put(row, 3, note)
    ws["B7"].number_format = "d/m/yyyy"
    check = DataValidation(type="list", formula1='"CÓ,KHÔNG"', allow_blank=False)
    ws.add_data_validation(check)
    check.add("B5")
    for col, label in enumerate(("Ngày nghỉ lễ, Tết", "Tên ngày nghỉ", "Nguồn"), 1):
        put(HOLIDAY_FIRST - 1, col, label, bold=True)
        ws.cell(HOLIDAY_FIRST - 1, col).fill = PatternFill("solid", fgColor="DCE9FB")
    for offset in range(HOLIDAY_LAST - HOLIDAY_FIRST + 1):
        item = spec["ngay_nghi"][offset] if offset < len(spec["ngay_nghi"]) else (None, None, None)
        put(HOLIDAY_FIRST + offset, 1, date.fromisoformat(item[0]) if item[0] else None, is_input=True)
        put(HOLIDAY_FIRST + offset, 2, item[1] if len(item) > 1 else None)
        put(HOLIDAY_FIRST + offset, 3, item[2] if len(item) > 2 else None)
        ws.cell(HOLIDAY_FIRST + offset, 1).number_format = "d/m/yyyy"
    for col, width in zip("ABC", (46, 30, 62)):
        ws.column_dimensions[col].width = width


def write_schedule(ws: Worksheet, first: int, spec: dict[str, Any], tasks: list[Task]) -> int:
    """Ghi hai khối (căn hộ, trục riser) từ dòng `first`; trả về dòng cuối."""
    rooms = [t for t in tasks if not t.is_riser]
    risers = [t for t in tasks if t.is_riser]
    room_rows: dict[int, list[int]] = {}
    for row, task in enumerate(rooms, first + 1):
        room_rows.setdefault(task.pair, []).append(row)
    riser_head = first + len(rooms) + 1
    last = riser_head + len(risers)
    styles = {k: [copy.copy(ws.cell(first + k, c)._style) for c in range(1, ws.max_column + 1)] for k in (0, 1)}
    heights = {k: ws.row_dimensions[first + k].height for k in (0, 1)}
    percent = spec.get("phan_tram", {})

    def after(expr: str) -> str:
        return f"=WORKDAY.INTL({expr},1,{CALENDAR})"

    def line(row: int, kind: int, number: Any, name: str, start: str, finish: str) -> None:
        for col, style in enumerate(styles[kind], 1):
            ws.cell(row, col)._style = copy.copy(style)
        ws.row_dimensions[row].height = heights[kind]
        for col, value in enumerate((number, name, start, finish, f"=NETWORKDAYS.INTL(C{row},D{row},{CALENDAR})"), 1):
            ws.cell(row, col, value)
        ws.cell(row, 3).number_format = ws.cell(row, 4).number_format = "d/m/yyyy"

    section = spec.get("stt_khoi", "")
    line(first, 0, section, spec["tieu_de_can"], f"=MIN(C{first + 1}:C{riser_head - 1})", f"=MAX(D{first + 1}:D{riser_head - 1})")
    for number, task in enumerate(rooms, 1):
        row, block = first + number, room_rows[task.pair]
        if row != block[0]:
            start = f"=C{block[0]}"
        elif task.pair == 0:
            start = after(f"'{SETTINGS}'!$B$7-1")
        else:
            start = after(f"D{block[0] - 1}")
        line(row, 1, number, task.name, start, f"=WORKDAY.INTL(C{row}-1,'{SETTINGS}'!$B$3,{CALENDAR})")
        ws.cell(row, 9).value = percent.get(task.name.removeprefix("Combine căn hộ "))
    line(riser_head, 0, section, spec["tieu_de_truc"], f"=MIN(C{riser_head + 1}:C{last})", f"=MAX(D{riser_head + 1}:D{last})")
    for number, task in enumerate(risers, 1):
        row, block = riser_head + number, room_rows[task.pair]
        line(row, 1, number, task.name, after(f"MAX(D{block[0]}:D{block[-1]})"), f"=WORKDAY.INTL(C{row}-1,'{SETTINGS}'!$B$4,{CALENDAR})")
        ws.cell(row, 9).value = None
    return last


def new_sheet(book: openpyxl.Workbook) -> tuple[Worksheet, int]:
    ws = book.active
    ws.title = "TIEN_DO"
    side = Side(style="thin")
    heads = ("STT", "HẠNG MỤC CÔNG VIỆC", "NGÀY BẮT ĐẦU", "NGÀY KẾT THÚC", "TỔNG NGÀY LÀM", "CAM KẾT LẠI", "NGÀY SỬA COMMENT", "KẾT THÚC THỰC TẾ", "% HOÀN THÀNH", "GHI CHÚ")
    for col, (text, width) in enumerate(zip(heads, (8, 62, 16, 16, 12, 14, 14, 14, 14, 50)), 1):
        ws.cell(1, col, text)
        ws.column_dimensions[ws.cell(1, col).column_letter].width = width
        for row in (1, 2, 3):
            cell = ws.cell(row, col)
            cell.font = Font(name="Tahoma", size=11, bold=row < 3)
            cell.border = Border(side, side, side, side)
            cell.alignment = Alignment(horizontal="left" if col in (2, 10) and row > 1 else "center", vertical="center", wrap_text=True)
        ws.cell(1, col).fill = ws.cell(2, col).fill = PatternFill("solid", fgColor="DCE9FB")
        if col == 9:
            ws.cell(2, col).number_format = ws.cell(3, col).number_format = "0%"
    ws.freeze_panes = "C2"
    return ws, 2


def build(spec: dict[str, Any], args: argparse.Namespace) -> None:
    out = Path(args.ra)
    if out.exists():
        raise InputError(f"tệp ra đã có, không ghi đè: {out}")
    tasks = schedule(spec)
    if args.vao:
        if not args.sheet or not args.dong:
            raise InputError("--vao cần --sheet và --dong (dòng tiêu đề khối căn hộ)")
        book = openpyxl.load_workbook(args.vao, rich_text=True)
        if args.sheet not in book.sheetnames:
            raise InputError(f"không có sheet {args.sheet!r}; đang có {book.sheetnames}")
        if SETTINGS in book.sheetnames:
            raise InputError(f"file đã có sheet {SETTINGS!r}: sửa ngày ở sheet đó, không dựng lại")
        ws, first = book[args.sheet], args.dong
        last = first + len(tasks) + 1
        allowed = args.den_dong or first - 1
        busy = [r for r in range(allowed + 1, max(ws.max_row, last) + 1) if r <= last and any(c.value is not None for c in ws[r])]
        if busy:
            raise InputError(f"dòng {busy[0]}–{busy[-1]} đang có dữ liệu ngoài vùng cho ghi đè: khai --den-dong đúng dòng cuối danh sách cũ, hoặc chèn thêm dòng trống")
        merged = [str(m) for m in ws.merged_cells.ranges if m.max_row >= first and m.min_row <= max(last, allowed)]
        if merged:
            raise InputError(f"vùng ghi có ô gộp {merged}: bỏ gộp trước")
    else:
        book = openpyxl.Workbook()
        ws, first = new_sheet(book)
    write_settings(book, spec)
    last = write_schedule(ws, first, spec, tasks)
    for row in range(last + 1, (args.den_dong or 0) + 1):  # danh sách cũ dài hơn danh sách mới
        for cell in ws[row]:
            cell.value = None
    book.save(out)
    print(f"da ghi {out} | dòng {first}–{last} | {len(tasks)} hạng mục | chạy tinh_lai.ps1 -Luu rồi --kiem")


def verify(spec: dict[str, Any], path: Path) -> int:
    book = openpyxl.load_workbook(path, data_only=True)
    found: dict[str, tuple[Any, Any, Any]] = {}
    for ws in book:
        for row in ws.iter_rows(min_col=2, max_col=5, values_only=True):
            if isinstance(row[0], str) and row[0].startswith(("Combine căn hộ ", "Combine trục riser ")):
                found[row[0]] = row[1:]
    tasks = schedule(spec)
    wrong = 0
    for task in tasks:
        raw = found.pop(task.name, None)
        got = tuple(v.date() if isinstance(v, datetime) else v for v in raw) if raw else None
        good = got == (task.start, task.finish, task.days)
        wrong += not good
        print(f"{'khớp' if good else 'LỆCH'} | {task.name} | {task.start:%d/%m/%Y} – {task.finish:%d/%m/%Y}" + ("" if good else f" | Excel: {got}"))
    extra = [name for name in found if name not in (spec["tieu_de_can"], spec["tieu_de_truc"])]
    print(f"hạng mục: {len(tasks)}, lệch: {wrong}, dòng lạ trong Excel: {extra}")
    good = not wrong and not extra
    print("KẾT QUẢ: ĐẠT" if good else "KẾT QUẢ: KHÔNG ĐẠT (chưa chạy tinh_lai.ps1 -Luu thì ô ngày còn trống)")
    return 0 if good else EXIT_MISMATCH


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Tiến độ căn hộ theo cặp và trục riser")
    parser.add_argument("--so-lieu", required=True)
    parser.add_argument("--ra")
    parser.add_argument("--vao")
    parser.add_argument("--sheet")
    parser.add_argument("--dong", type=int)
    parser.add_argument("--den-dong", type=int)
    parser.add_argument("--kiem")
    args = parser.parse_args(argv)
    try:
        spec = load_spec(Path(args.so_lieu))
        if args.kiem:
            return verify(spec, Path(args.kiem))
        if not args.ra:
            raise InputError("cần --ra (dựng) hoặc --kiem (đối chiếu)")
        build(spec, args)
    except (InputError, OSError, json.JSONDecodeError, KeyError) as exc:
        print(f"DỪNG: {exc}", file=sys.stderr)
        return EXIT_BAD_INPUT
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
