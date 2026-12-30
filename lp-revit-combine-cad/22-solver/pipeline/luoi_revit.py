# -*- coding: utf-8 -*-
"""Lưới thật đọc từ Revit (TSV: id, category, tên, mã hệ, nhãn, filter, màu, các đỉnh) → IFC đúng màu filter của view.

  python -X utf8 luoi_revit.py --tsv luoi.tsv --ra can.ifc [--mau mau-filter.json]

Màu lấy từ filter ĐẦU TIÊN khớp trong view, đúng cách Revit tô. --mau ghi lại bảng màu theo hệ và theo nhóm để bộ giải dùng chung.
Phần tử không filter nào khớp được đếm và liệt kê, tô màu báo lỗi, không gán màu dự phòng im lặng.
"""
import argparse
import json
import sys
from collections import Counter

import xuat_ifc

LOP = {"Pipes": ("IFCPIPESEGMENT", None), "Ducts": ("IFCDUCTSEGMENT", None), "Flex Ducts": ("IFCDUCTSEGMENT", "PHU_KIEN"), "Pipe Fittings": ("IFCPIPEFITTING", "PHU_KIEN"), "Duct Fittings": ("IFCDUCTFITTING", "PHU_KIEN"),
       "Cable Trays": ("IFCCABLECARRIERSEGMENT", None), "Cable Tray Fittings": ("IFCCABLECARRIERFITTING", "PHU_KIEN"), "Pipe Accessories": ("IFCVALVE", "VAN"), "Duct Accessories": ("IFCDAMPER", "VAN"),
       "Mechanical Equipment": ("IFCUNITARYEQUIPMENT", "THIET_BI"), "Plumbing Fixtures": ("IFCSANITARYTERMINAL", "THIET_BI"), "Sprinklers": ("IFCFIRESUPPRESSIONTERMINAL", "DAU_PHUN"), "Air Terminals": ("IFCAIRTERMINAL", "THIET_BI"),
       "Pipe Insulations": ("IFCCOVERING", None), "Duct Insulations": ("IFCCOVERING", None)}
KHONG_FILTER = "#FF00FF"
NEN = {"OST_Walls": ("IFCWALL", "#B9C0CB", 0.72), "OST_Floors": ("IFCSLAB", "#C6CEDA", 0.8), "OST_Ceilings": ("IFCCOVERING", "#DCE6F2", 0.82), "OST_StructuralFraming": ("IFCBEAM", "#8793A6", 0.6), "OST_StructuralColumns": ("IFCCOLUMN", "#8793A6", 0.5),
       "OST_Columns": ("IFCCOLUMN", "#8793A6", 0.5), "OST_Doors": ("IFCDOOR", "#A9B4C4", 0.3), "OST_Windows": ("IFCWINDOW", "#A9C8E8", 0.6), "OST_CurtainWallPanels": ("IFCPLATE", "#A9C8E8", 0.7), "OST_CurtainWallMullions": ("IFCMEMBER", "#8793A6", 0.3)}


def cat_hop(P, hop):
    """Cắt từng tam giác theo hộp (x0, y0, z0, x1, y1, z1); sàn, dầm dài cả nhà chỉ còn phần quanh căn."""
    ra = []
    for i in range(0, len(P), 3):
        d = P[i:i + 3]
        for k in range(3):
            for dau, gh in ((1, hop[k]), (-1, hop[k + 3])):
                m = []
                for a, b in zip(d, d[1:] + d[:1]):
                    fa, fb = dau * (a[k] - gh), dau * (b[k] - gh)
                    if fa >= 0:
                        m.append(a)
                    if fa * fb < 0:
                        t = fa / (fa - fb)
                        m.append([a[c] + (b[c] - a[c]) * t for c in range(3)])
                d = m
                if len(d) < 3:
                    break
            if len(d) < 3:
                break
        for j in range(1, len(d) - 1):
            ra += [d[0], d[j], d[j + 1]]
    return ra


def doc_nen(tep, hop):
    """Kiến trúc, kết cấu từ các file link, cắt theo hộp."""
    ra = []
    for dong in open(tep, encoding="utf-8"):
        ma, cat, ten, _, link, _, _, dinh = dong.rstrip("\r\n").split("\t")
        s = [float(x) for x in dinh.split()]
        P = cat_hop([s[i:i + 3] for i in range(0, len(s), 3)], hop)
        lop, mau, trong = NEN.get(cat, ("IFCBUILDINGELEMENTPROXY", "#B9C0CB", 0.4))
        ra.append({"ma": ma, "ten": ten, "kieu": ten, "lop": lop, "he": None, "mau": mau, "trong": trong, "P": P, "T": [(i, i + 1, i + 2) for i in range(0, len(P), 3)], "tt": {"File link": link, "Category": cat}})
    return ra


def doc(tep):
    vat, mau, thieu = [], {}, []
    for dong in open(tep, encoding="utf-8"):
        o = dong.rstrip("\r\n").split("\t")
        if len(o) != 8:
            raise ValueError("dòng hỏng: " + dong[:80])
        ma, cat, ten, he, nhan, loc, m, dinh = o
        s = [float(x) for x in dinh.split()]
        P = [s[i:i + 3] for i in range(0, len(s), 3)]
        lop, nhom = LOP.get(cat, ("IFCBUILDINGELEMENTPROXY", "THIET_BI"))
        if m == "-":
            thieu.append((ma, cat, ten))
            m = KHONG_FILTER
        else:
            mau.setdefault(nhom or he, Counter())[m] += 1
        vat.append({"ma": ma, "ten": ten, "kieu": ten, "lop": lop, "he": he or None, "mau": m, "P": P, "T": [(i, i + 1, i + 2) for i in range(0, len(P), 3)], "tt": {"Nhãn": nhan, "Category": cat, "Filter": loc, "Màu filter": m}})
    return vat, mau, thieu


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--tsv", required=True)
    p.add_argument("--ra", required=True)
    p.add_argument("--mau")
    p.add_argument("--nen", help="TSV kiến trúc, kết cấu đọc từ file link")
    p.add_argument("--hop", type=float, nargs=6, metavar=("X0", "Y0", "Z0", "X1", "Y1", "Z1"))
    a = p.parse_args(argv)
    vat, mau, thieu = doc(a.tsv)
    nen = doc_nen(a.nen, a.hop) if a.nen else []
    n, t = xuat_ifc.ghi_ifc(a.ra, "dung-trong-revit", vat + nen)
    nhieu = {k: dict(c) for k, c in mau.items() if len(c) > 1}
    if a.mau:
        with open(a.mau, "w", encoding="utf-8", newline="\n") as f:
            json.dump({k: c.most_common(1)[0][0] for k, c in sorted(mau.items()) if k}, f, ensure_ascii=False, indent=1)
    print(json.dumps({"ok": not thieu, "vat": n, "nen": dict(Counter(v["tt"]["Category"] for v in nen if v["T"])), "tam_giac": t, "khong_filter": thieu[:20], "so_khong_filter": len(thieu), "mot_nhom_nhieu_mau": nhieu}, ensure_ascii=False))
    return 1 if thieu else 0


if __name__ == "__main__":
    sys.exit(main())
