# -*- coding: utf-8 -*-
"""So hai file Excel từng ô: giá trị/công thức, định dạng, ô gộp, dòng ẩn, kiểm tra nhập, vùng in, ảnh, tên vùng.
Dùng làm cổng khi sửa hoặc tách mã bộ lập: bản mới phải cho ra file giống hệt bản mốc.

  py -3.13 so_sanh_xlsx.py "<mốc.xlsx>" "<mới.xlsx>"        so hai file, exit 1 nếu khác
  py -3.13 so_sanh_xlsx.py --dau-van "<x.xlsx>"             in dấu vân SHA-256 từng sheet (ghi lại làm mốc)

So trên file do openpyxl ghi ra (chưa qua Excel lưu lại), để công thức và định dạng còn nguyên như bộ lập viết."""
import hashlib
import io
import sys

import openpyxl

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")


def mau(c) -> str:
    return "" if c is None else str(getattr(c, "rgb", None) or getattr(c, "theme", ""))


def ke(ws) -> list[str]:
    """Mô tả chuẩn hoá một sheet thành danh sách dòng chữ, thứ tự cố định."""
    d = [f"title={ws.title}", f"freeze={ws.freeze_panes}", f"print_area={ws.print_area}", f"print_rows={ws.print_title_rows}",
         f"tab={mau(ws.sheet_properties.tabColor)}", f"huong={ws.page_setup.orientation}", f"fitW={ws.page_setup.fitToWidth}", f"fitH={ws.page_setup.fitToHeight}",
         f"luoi={ws.sheet_view.showGridLines}", "gop=" + ",".join(sorted(str(m) for m in ws.merged_cells.ranges)),
         "ngat=" + ",".join(str(b.id) for b in ws.row_breaks.brk)]
    for k in sorted(ws.column_dimensions):
        cd = ws.column_dimensions[k]
        d.append(f"cot {k} rong={cd.width} an={cd.hidden}")
    for k in sorted(ws.row_dimensions):
        rd = ws.row_dimensions[k]
        if rd.height is not None or rd.hidden:
            d.append(f"dong {k} cao={rd.height} an={rd.hidden}")
    for hang in ws.iter_rows():
        for c in hang:
            co_kieu = c.has_style
            if c.value is None and not co_kieu:
                continue
            f, a, b = c.font, c.alignment, c.border
            d.append("|".join(str(x) for x in (
                c.coordinate, repr(c.value), c.number_format, f.name, f.size, f.bold, f.italic, mau(f.color), c.fill.fill_type, mau(c.fill.fgColor),
                a.horizontal, a.vertical, a.wrap_text, b.left.style, b.right.style, b.top.style, b.bottom.style)))
    for v in sorted(ws.data_validations.dataValidation, key=lambda x: str(x.sqref)):
        d.append(f"dv {v.sqref}|{v.type}|{v.operator}|{v.formula1}|{v.formula2}|{v.allow_blank}")
    for vung, luat in sorted(((str(k.sqref), v) for k, v in ws.conditional_formatting._cf_rules.items()), key=lambda x: x[0]):
        d.append(f"cf {vung}|" + ";".join(str(r.formula) for r in luat))
    for anh in ws._images:
        m = anh.anchor._from
        d.append(f"anh {m.col},{m.row} {anh.width}x{anh.height}")
    return d


def ke_file(duong: str) -> dict[str, list[str]]:
    wb = openpyxl.load_workbook(duong)
    ra = {"<workbook>": ["thu_tu=" + ",".join(wb.sheetnames)] + [f"ten {n}={wb.defined_names[n].attr_text}" for n in sorted(wb.defined_names)]}
    for ws in wb.worksheets:
        ra[ws.title] = ke(ws)
    return ra


def so_sanh(moc: str, moi: str) -> int:
    a, b = ke_file(moc), ke_file(moi)
    khac = 0
    for ten in sorted(set(a) | set(b)):
        if ten not in a or ten not in b:
            print(f"ĐỎ   {ten}: chỉ có ở {'mốc' if ten in a else 'mới'}")
            khac += 1
            continue
        la, lb = a[ten], b[ten]
        if la == lb:
            print(f"XANH {ten}: {len(la)} dòng mô tả giống hệt")
            continue
        khac += 1
        sa, sb = set(la), set(lb)
        print(f"ĐỎ   {ten}: {len(sa - sb)} dòng chỉ ở mốc, {len(sb - sa)} dòng chỉ ở mới" + ("" if sa != sb else " (khác thứ tự)"))
        for x in sorted(sa - sb)[:8]:
            print("       mốc: " + x[:200])
        for x in sorted(sb - sa)[:8]:
            print("       mới: " + x[:200])
    print("KẾT QUẢ: " + ("GIỐNG HỆT" if not khac else f"KHÁC — {khac} sheet"))
    return 1 if khac else 0


def dau_van(duong: str) -> int:
    for ten, d in ke_file(duong).items():
        print(hashlib.sha256("\n".join(d).encode("utf-8")).hexdigest()[:16], len(d), ten)
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--dau-van":
        sys.exit(dau_van(sys.argv[2]))
    if len(sys.argv) == 3:
        sys.exit(so_sanh(sys.argv[1], sys.argv[2]))
    sys.exit(__doc__)
