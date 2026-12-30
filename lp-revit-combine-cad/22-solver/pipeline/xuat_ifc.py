# -*- coding: utf-8 -*-
"""Kết quả giai_can.py + không gian (tường, trần, dầm, sàn) → một tệp IFC4 dạng lưới, chia theo hệ và màu template.

Chỉ dùng thư viện chuẩn. Mở được bằng viewer GLB của bộ, và là tệp IFC để link hoặc đối chiếu.
"""
import hashlib
import math
import uuid

MAU_KC = {"tuong": ("#B9C0CB", "IFCWALL", "Tường"), "tran": ("#DCE6F2", "IFCCOVERING", "Trần"), "dam": ("#8793A6", "IFCBEAM", "Dầm"), "san": ("#C6CEDA", "IFCSLAB", "Sàn"), "cot": ("#8793A6", "IFCCOLUMN", "Cột")}
TEN_64 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"


def ma_ifc(khoa):
    """GlobalId ổn định theo khoá: chạy lại cùng căn ra cùng mã, so hai lượt được."""
    n = uuid.UUID(hashlib.md5(khoa.encode("utf-8")).hexdigest()).int
    s = ""
    for _ in range(22):
        s = TEN_64[n % 64] + s
        n //= 64
    return s


def chu(s):
    ra = ""
    for c in str(s):
        ra += "''" if c == "'" else "\\\\" if c == "\\" else c if 32 <= ord(c) < 127 else "\\X2\\%04X\\X0\\" % ord(c) if ord(c) < 65536 else "?"
    return "'%s'" % ra


def ong_tru(a, b, r, n=14):
    d = [b[i] - a[i] for i in range(3)]
    l = math.sqrt(sum(x * x for x in d))
    if l < 0.5:
        return [], []
    d = [x / l for x in d]
    u = (0, 0, 1) if abs(d[2]) < 0.9 else (1, 0, 0)
    e = [d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0]]
    m = math.sqrt(sum(x * x for x in e))
    e = [x / m for x in e]
    f = [d[1] * e[2] - d[2] * e[1], d[2] * e[0] - d[0] * e[2], d[0] * e[1] - d[1] * e[0]]
    P, T = [], []
    for c in (a, b):
        for i in range(n):
            g = 2 * math.pi * i / n
            P.append([c[k] + r * (math.cos(g) * e[k] + math.sin(g) * f[k]) for k in range(3)])
    P += [list(a), list(b)]
    for i in range(n):
        j = (i + 1) % n
        T += [(i, j, n + j), (i, n + j, n + i), (2 * n, j, i), (2 * n + 1, n + i, n + j)]
    return P, T


def lang_tru(hinh, z0, z1):
    from shapely.geometry import Polygon
    from shapely import constrained_delaunay_triangles as cdt
    g = Polygon(hinh).buffer(0)
    if g.is_empty:
        return [], []
    P, T = [], []
    for q in getattr(g, "geoms", [g]):
        for t in cdt(q).geoms:
            c = list(t.exterior.coords)[:3]
            if (c[1][0] - c[0][0]) * (c[2][1] - c[0][1]) - (c[1][1] - c[0][1]) * (c[2][0] - c[0][0]) < 0:
                c.reverse()
            k = len(P)
            P += [[*p, z1] for p in c] + [[*p, z0] for p in c]
            T += [(k, k + 1, k + 2), (k + 5, k + 4, k + 3)]
        v = list(q.exterior.coords)
        if not q.exterior.is_ccw:
            v.reverse()
        for a, b in zip(v, v[1:]):
            k = len(P)
            P += [[*a, z0], [*b, z0], [*b, z1], [*a, z1]]
            T += [(k, k + 1, k + 2), (k, k + 2, k + 3)]
    return P, T


def ghi_ifc(tep, ten, vat, tang="Tầng"):
    """vat = [{ma, ten, lop, he, mau, trong, P, T, tt}] → tệp IFC4. P mm, T bộ ba chỉ số từ 0."""
    L = []

    def t(s):
        L.append("#%d=%s;" % (len(L) + 1, s))
        return "#%d" % len(L)
    goc = t("IFCAXIS2PLACEMENT3D(%s,$,$)" % t("IFCCARTESIANPOINT((0.,0.,0.))"))
    dv = t("IFCUNITASSIGNMENT((%s))" % t("IFCSIUNIT(*,.LENGTHUNIT.,.MILLI.,.METRE.)"))
    ct = t("IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-05,%s,$)" % goc)
    da = t("IFCPROJECT('%s',$,%s,$,$,$,$,(%s),%s)" % (ma_ifc(ten + "|project"), chu(ten), ct, dv))
    lp = t("IFCLOCALPLACEMENT($,%s)" % goc)
    nha = t("IFCBUILDING('%s',$,%s,$,$,%s,$,$,.ELEMENT.,$,$,$)" % (ma_ifc(ten + "|building"), chu(ten), lp))
    tg = t("IFCBUILDINGSTOREY('%s',$,%s,$,$,%s,$,$,.ELEMENT.,0.)" % (ma_ifc(ten + "|storey"), chu(tang), lp))
    t("IFCRELAGGREGATES('%s',$,$,$,%s,(%s))" % (ma_ifc(ten + "|r1"), da, nha))
    t("IFCRELAGGREGATES('%s',$,$,$,%s,(%s))" % (ma_ifc(ten + "|r2"), nha, tg))
    kieu, he, sp = {}, {}, []
    for v in vat:
        if not v["T"]:
            continue
        k = (v["mau"], v.get("trong", 0.0))
        if k not in kieu:
            r, g, b = (int(k[0][i:i + 2], 16) / 255 for i in (1, 3, 5))
            c = t("IFCCOLOURRGB($,%.4f,%.4f,%.4f)" % (r, g, b))
            kieu[k] = t("IFCSURFACESTYLE(%s,.BOTH.,(%s))" % (chu(v.get("he") or v["ten"]), t("IFCSURFACESTYLERENDERING(%s,%.2f,$,$,$,$,$,$,.NOTDEFINED.)" % (c, k[1]))))
        ds = t("IFCCARTESIANPOINTLIST3D((%s))" % ",".join("(%.2f,%.2f,%.2f)" % tuple(p) for p in v["P"]))
        luoi = t("IFCTRIANGULATEDFACESET(%s,$,.T.,(%s),$)" % (ds, ",".join("(%d,%d,%d)" % tuple(i + 1 for i in x) for x in v["T"])))
        t("IFCSTYLEDITEM(%s,(%s),$)" % (luoi, kieu[k]))
        hd = t("IFCPRODUCTDEFINITIONSHAPE($,$,(%s))" % t("IFCSHAPEREPRESENTATION(%s,'Body','Tessellation',(%s))" % (ct, luoi)))
        e = t("%s('%s',$,%s,$,%s,%s,%s,%s%s)" % (v["lop"], ma_ifc(ten + "|" + v["ma"]), chu(v["ten"]), chu(v.get("kieu") or v["ten"]), lp, hd, chu(v["ma"]), ",$"))
        sp.append(e)
        if v.get("he"):
            he.setdefault(v["he"], []).append(e)
        tt = {"Hệ": v.get("he"), **v.get("tt", {})}
        ps = [t("IFCPROPERTYSINGLEVALUE(%s,$,IFCLABEL(%s),$)" % (chu(a), chu(b))) for a, b in tt.items() if b is not None]
        if ps:
            t("IFCRELDEFINESBYPROPERTIES('%s',$,$,$,(%s),%s)" % (ma_ifc(ten + "|p|" + v["ma"]), e, t("IFCPROPERTYSET('%s',$,'LP_CombineCad',$,(%s))" % (ma_ifc(ten + "|s|" + v["ma"]), ",".join(ps)))))
    t("IFCRELCONTAINEDINSPATIALSTRUCTURE('%s',$,$,$,(%s),%s)" % (ma_ifc(ten + "|r3"), ",".join(sp), tg))
    for h, ds in he.items():
        t("IFCRELASSIGNSTOGROUP('%s',$,$,$,(%s),$,%s)" % (ma_ifc(ten + "|g|" + h), ",".join(ds), t("IFCSYSTEM('%s',$,%s,$,%s)" % (ma_ifc(ten + "|h|" + h), chu(h), chu(h)))))
    with open(tep, "w", encoding="ascii", newline="\n") as f:
        f.write("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('ViewDefinition [ReferenceView]'),'2;1');\nFILE_NAME(%s,'2026-01-01T00:00:00',(''),(''),'','lp-revit-combine-cad','');\nFILE_SCHEMA(('IFC4'));\nENDSEC;\nDATA;\n" % chu(ten))
        f.write("\n".join(L) + "\nENDSEC;\nEND-ISO-10303-21;\n")
    return len(sp), sum(len(v["T"]) for v in vat)


def vat_can(kq, mau):
    ra, dem = [], {}
    for o in kq["ong"]:
        def than(r):
            P, T = [], []
            for a, b in zip(o["diem"], o["diem"][1:]):
                p, q = ong_tru(a, b, r)
                T += [tuple(i + len(P) for i in x) for x in q]
                P += p
            return P, T
        P, T = than(o["od"] / 2)
        if o["bo"]:                                            # cách nhiệt là vỏ mờ riêng, nhìn xuyên thấy ống
            Pb, Tb = than(o["od"] / 2 + o["bo"])
            ra.append({"ma": o["id"] + "-bo", "ten": "Cách nhiệt " + o["tuyen"], "kieu": "Cách nhiệt %g" % o["bo"], "lop": "IFCCOVERING", "he": o["he"], "mau": mau(o["he"]), "trong": 0.72, "P": Pb, "T": Tb, "tt": {"Tuyến": o["tuyen"], "Dày": o["bo"]}})
        ra.append({"ma": o["id"], "ten": o["tuyen"], "kieu": "DN%s" % o["dn"] if o["dn"] else o["he"], "lop": "IFCPIPESEGMENT", "he": o["he"], "mau": mau(o["he"]), "P": P, "T": T,
                   "tt": {"Tuyến": o["tuyen"], "DN": o["dn"], "Đường kính ngoài": o["od"], "Bảo ôn": o["bo"], "Cao độ tim đầu": o["diem"][0][2], "Cao độ tim cuối": o["diem"][-1][2], "Số lần nhấc": (len(o["diem"]) - 2) // 4}})
    import phu_kien
    LOP = {"van_chan": "IFCVALVE", "cum_van": "IFCVALVE", "dau_phun": "IFCFIRESUPPRESSIONTERMINAL"}
    NHOM = {"van_chan": "VAN", "cum_van": "VAN", "dau_phun": "DAU_PHUN"}
    for i, n in enumerate(kq.get("phu_kien", [])):
        P, T = phu_kien.hinh(n)
        ra.append({"ma": "pk-%s-%d" % (n["he"], i), "ten": "%s %s" % (n["ten"], n["he"]), "kieu": n["ten"], "lop": LOP.get(n["loai"], "IFCPIPEFITTING"), "he": n["he"], "mau": mau(NHOM.get(n["loai"], "PHU_KIEN")), "P": P, "T": T, "tt": {"DN": "×".join(map(str, n["dn"])), "Góc": n.get("goc"), "Tuyến": ", ".join(n["tuyen"])}})
    for i, g in enumerate(kq.get("gia_treo", [])):
        P, T = phu_kien.hinh_gia(g)
        ra.append({"ma": "gia-%d" % i, "ten": g["loai"], "kieu": g["loai"], "lop": "IFCDISCRETEACCESSORY", "he": g["he"], "mau": mau("THIET_BI"), "P": P, "T": T, "tt": {"Tuyến": g["tuyen"], "Ty dài": g["ty_mm"]}})
    for k in kq["khoi"]:
        dem[k["he"]] = dem.get(k["he"], 0) + 1
        h = k["nc"] + k["bo"]
        P, T = lang_tru(k["hinh"], k["z"] - h, k["z"] + h)
        ra.append({"ma": k["id"], "ten": "%s %d" % (k["he"], dem[k["he"]]), "kieu": k["he"], "lop": "IFCUNITARYEQUIPMENT" if k["he"] in ("FCU", "QUAT") else "IFCDUCTSEGMENT", "he": k["he"], "mau": mau(k["he"]), "P": P, "T": T, "tt": {"Cao độ tim": k["z"], "Đáy": k["z"] - h, "Đỉnh": k["z"] + h}})
    return ra


def vat_khong_gian(kg, vung, dem=600.0):
    """Tường, trần, dầm, sàn quanh vùng có tuyến; vùng = (x0, y0, x1, y1)."""
    from shapely.geometry import Polygon, box
    b, ra = box(vung[0] - dem, vung[1] - dem, vung[2] + dem, vung[3] + dem), []
    for i, x in enumerate(kg):
        if x["loai"] not in MAU_KC or len(x["p"]) < 3:
            continue
        g = Polygon(x["p"]).buffer(0).intersection(b)
        m, lop, ten = MAU_KC[x["loai"]]
        P, T = [], []
        for q in getattr(g, "geoms", [g]):
            if q.geom_type == "Polygon" and q.area > 1:
                p, t = lang_tru(list(q.exterior.coords)[:-1], x["day"], x["dinh"])
                T += [tuple(k + len(P) for k in y) for y in t]
                P += p
        ra.append({"ma": "%s-%s" % (x["loai"], x.get("id", i)), "ten": x.get("ten") or ten, "lop": lop, "he": None, "mau": m, "trong": 0.92 if x["loai"] in ("tran", "san") else 0.86 if x["loai"] == "tuong" else 0.7, "P": P, "T": T,
                   "tt": {"Đáy": x["day"], "Đỉnh": x["dinh"]}})
    return ra
