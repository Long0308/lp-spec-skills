# -*- coding: utf-8 -*-
"""Kết quả giải → CAD: một tệp phối hợp và từng hệ một tệp (DXF R12, mm, 1:1), để đưa sang bước shop CAD của lp-spec-qltk.

Lớp: <HỆ> hai mép ống · <HỆ>-CENTER tim · <HỆ>-PK phụ kiện · <HỆ>-TAG cỡ và cao độ · <HỆ>-GIA giá treo · KT-* nền kiến trúc, kết cấu.
Toạ độ là hệ đã giải; mọi tệp chung gốc nên chồng lại khớp nhau.
"""
import math
import os

ACI = ((255, 0, 0, 1), (255, 255, 0, 2), (0, 255, 0, 3), (0, 255, 255, 4), (0, 0, 255, 5), (255, 0, 255, 6), (255, 127, 0, 30), (255, 191, 0, 40), (0, 191, 255, 140), (0, 127, 255, 150), (127, 0, 255, 190), (191, 0, 255, 200), (76, 38, 38, 17), (64, 32, 0, 36), (255, 170, 170, 11), (0, 176, 80, 94), (128, 128, 128, 8), (192, 192, 192, 9), (0, 255, 127, 110), (234, 170, 255, 221), (135, 206, 235, 141))


def mau_aci(hexa):
    r, g, b = (int(hexa[i:i + 2], 16) for i in (1, 3, 5))
    return min(ACI, key=lambda c: (c[0] - r) ** 2 + (c[1] - g) ** 2 + (c[2] - b) ** 2)[3]


class Dxf:
    def __init__(self):
        self.lop, self.e = {}, []

    def _l(self, lop, mau, net="CONTINUOUS"):
        self.lop.setdefault(lop, (mau, net))
        return lop

    def duong(self, lop, mau, P, kin=False, net="CONTINUOUS"):
        self._l(lop, mau, net)
        self.e.append("0\nPOLYLINE\n8\n%s\n66\n1\n70\n%d\n10\n0\n20\n0\n30\n0" % (lop, 1 if kin else 0) + "".join("\n0\nVERTEX\n8\n%s\n10\n%.3f\n20\n%.3f\n30\n0" % (lop, p[0], p[1]) for p in P) + "\n0\nSEQEND\n8\n" + lop)

    def tron(self, lop, mau, c, r):
        self._l(lop, mau)
        self.e.append("0\nCIRCLE\n8\n%s\n10\n%.3f\n20\n%.3f\n30\n0\n40\n%.3f" % (lop, c[0], c[1], r))

    def chu(self, lop, mau, p, s, cao=60.0, goc=0.0):
        self._l(lop, mau)
        t = "".join(c if ord(c) < 128 else "\\U+%04X" % ord(c) for c in s)
        self.e.append("0\nTEXT\n8\n%s\n10\n%.3f\n20\n%.3f\n30\n0\n40\n%.2f\n1\n%s\n50\n%.2f\n72\n1\n11\n%.3f\n21\n%.3f\n31\n0" % (lop, p[0], p[1], cao, t, goc, p[0], p[1]))

    def ghi(self, tep):
        lop = "".join("0\nLAYER\n2\n%s\n70\n0\n62\n%d\n6\n%s\n" % (l, m, n) for l, (m, n) in sorted(self.lop.items()))
        with open(tep, "w", encoding="ascii", newline="\r\n") as f:
            f.write("0\nSECTION\n2\nHEADER\n9\n$ACADVER\n1\nAC1009\n9\n$INSUNITS\n70\n4\n0\nENDSEC\n0\nSECTION\n2\nTABLES\n0\nTABLE\n2\nLTYPE\n70\n2\n0\nLTYPE\n2\nCONTINUOUS\n70\n0\n3\nSolid\n72\n65\n73\n0\n40\n0\n0\nLTYPE\n2\nCENTER\n70\n0\n3\nCenter\n72\n65\n73\n4\n40\n200\n49\n125\n49\n-25\n49\n25\n49\n-25\n0\nENDTAB\n0\nTABLE\n2\nLAYER\n70\n%d\n%s0\nENDTAB\n0\nENDSEC\n0\nSECTION\n2\nENTITIES\n%s\n0\nENDSEC\n0\nEOF\n" % (len(self.lop), lop, "\n".join(self.e)))
        return len(self.e)


def _he(d, he, kq, pk, gia, mau, z0):
    m = mau_aci(mau(he))
    for o in (o for o in kq["ong"] if o["he"] == he):
        r = o["od"] / 2
        a, b = o["diem"][0], o["diem"][-1]
        L = math.dist(a[:2], b[:2])
        if o.get("dau_cho"):                                    # ống đứng xuống thiết bị: vòng tròn và cao độ đầu chờ so với sàn hoàn thiện
            d.tron(he, m, b, r)
            d.tron(he, m, b, r + 12)
            d.chu(he + "-TAG", m, (b[0], b[1] - r - 60), "%s DN%s FFL+%d" % (he, o["dn"], o["cao_ffl"]), cao=40.0)
            continue
        if L < 1:
            continue
        n = (-(b[1] - a[1]) / L * r, (b[0] - a[0]) / L * r)
        d.duong(he, m, [(a[0] + n[0], a[1] + n[1]), (b[0] + n[0], b[1] + n[1]), (b[0] - n[0], b[1] - n[1]), (a[0] - n[0], a[1] - n[1])], True)
        d.duong(he + "-CENTER", m, [a, b], net="CENTER")
        if L > 700:
            g = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
            g = g - 180 if g > 90 else g + 180 if g <= -90 else g
            q = [(a[k] + b[k]) / 2 for k in (0, 1)]
            d.chu(he + "-TAG", m, (q[0] - math.sin(math.radians(g)) * (r + 25), q[1] + math.cos(math.radians(g)) * (r + 25)), "%s DN%s BOP +%d" % (he, o["dn"], round((a[2] + b[2]) / 2 - r - z0)), goc=g)
    for k in (k for k in kq["khoi"] if k["he"] == he):
        d.duong(he, m, k["hinh"], True)
        x, y = [p[0] for p in k["hinh"]], [p[1] for p in k["hinh"]]
        w, l = sorted((max(x) - min(x), max(y) - min(y)))
        if l > 300:
            d.chu(he + "-TAG", m, ((min(x) + max(x)) / 2, (min(y) + max(y)) / 2), "%s %dx%d BOD +%d" % (he, round(w), round(2 * k["nc"]), round(k["z"] - k["nc"] - z0)))
    for p in (p for p in pk if p["he"] == he):
        d.tron(he + "-PK", 9, p["tai"], max(p["od"] * 0.6, 15))
    for g in (g for g in gia if g["he"] == he):
        x, y = g["tai"][:2]
        d.duong(he + "-GIA", 8, [(x - 30, y - 30), (x + 30, y + 30)])
        d.duong(he + "-GIA", 8, [(x - 30, y + 30), (x + 30, y - 30)])


def xuat(ra, ten, kq, pk, gia, kg, mau, z0):
    """→ [{tep, he, so_doi_tuong}]: PHOI-HOP + từng hệ."""
    os.makedirs(ra, exist_ok=True)
    he = list(dict.fromkeys([o["he"] for o in kq["ong"]] + [k["he"] for k in kq["khoi"]]))

    def nen(d):
        for x in kg:
            if x["loai"] in ("tuong", "cot", "dam"):
                d.duong({"tuong": "KT-TUONG", "cot": "KT-COT", "dam": "KT-DAM"}[x["loai"]], 8, x["p"], True)
    ds = []
    for t, cac in [("PHOI-HOP", he)] + [(h, [h]) for h in he]:
        d = Dxf()
        nen(d)
        for h in cac:
            _he(d, h, kq, pk, gia, mau, z0)
        tep = os.path.join(ra, "%s-%s.dxf" % (ten, t))
        ds.append({"tep": tep, "he": t, "so_doi_tuong": d.ghi(tep)})
    return ds
