# -*- coding: utf-8 -*-
"""Tuyến 3D đã giải → danh sách lệnh dựng có thứ tự (REST, MCP, CLI cùng tên op), theo đúng các bước của modules/workflow/so-do.json.

Mỗi lệnh nêu rõ `thieu`: tham số phải lấy từ model (ElementId loại ống, hệ, Level…). Không đoán id. Riêng thoát nước dùng lap_ke_hoach.py đã có.
"""
import json
import math
import os

import ho_so_loai
import lap_ke_hoach

DAY = os.path.dirname(os.path.abspath(__file__))
HE_NUOC = {"PW": "PW", "CW": "CW", "HW": "HWS", "HWS": "HWS", "HWR": "HWR"}


def _nut_doan(ong, no=5.0):
    """Đoạn 3D cùng hệ → nút và đoạn không trùng; đầu nhánh chạm giữa thân thì cắt thân tại đó."""
    nut, doan = [], []

    def ma(p):
        for i, q in enumerate(nut):
            if math.dist(p, q) <= no:
                return i
        nut.append(list(p))
        return len(nut) - 1
    for o in ong:
        for a, b in zip(o["diem"], o["diem"][1:]):
            i, j = ma(a), ma(b)
            if i != j:
                doan.append((i, j, o["dn"]))
    ra = []
    for i, j, dn in doan:
        a, b = nut[i], nut[j]
        L2 = sum((b[k] - a[k]) ** 2 for k in range(3))
        giua = []
        for m, p in enumerate(nut):
            if m in (i, j):
                continue
            t = sum((p[k] - a[k]) * (b[k] - a[k]) for k in range(3)) / L2
            if 0 < t < 1 and math.dist(p, [a[k] + (b[k] - a[k]) * t for k in range(3)]) <= no:
                giua.append((t, m))
        chuoi = [i] + [m for _, m in sorted(giua)] + [j]
        ra += [(x, y, dn) for x, y in zip(chuoi, chuoi[1:])]
    ra = list(dict.fromkeys(ra))
    for m in range(len(nut)):                              # hai nét nối đuôi thẳng hàng cùng cỡ là một ống: bỏ nút giữa
        k = [r for r in ra if m in r[:2]]
        if len(k) == 2 and k[0][2] == k[1][2]:
            i, j = (r[0] if r[1] == m else r[1] for r in k)
            u, v = ([nut[m][c] - nut[t][c] for c in range(3)] for t in (i, j))
            if i != j and sum(x * y for x, y in zip(u, v)) < -0.9998 * math.hypot(*u) * math.hypot(*v):
                ra = [r for r in ra if r not in k] + [(i, j, k[0][2])]
    dung = {m for r in ra for m in r[:2]}
    return {"n%d" % i: [round(v, 1) for v in p] for i, p in enumerate(nut) if i in dung}, [{"a": "n%d" % i, "b": "n%d" % j, "dn": d} for i, j, d in ra]


def _keo_khit(doan, no=35.0):
    """Đầu hai đoạn cùng nút mà còn hở (≤ no): kéo cả hai về giao điểm hai đường tim, để phụ kiện đặt đúng góc. doan = [[a, b]], sửa tại chỗ."""
    for i, d in enumerate(doan):
        for e in doan[i + 1:]:
            for m in (0, 1):
                for n in (0, 1):
                    p, q = d[m], e[n]
                    if not 0.5 < math.dist(p, q) <= no or abs(p[2] - q[2]) > 1:
                        continue
                    u, v = ([x - y for x, y in zip(k[t], k[1 - t])] for k, t in ((d, m), (e, n)))
                    den = u[0] * v[1] - u[1] * v[0]
                    if abs(den) < 0.05 * math.hypot(u[0], u[1]) * math.hypot(v[0], v[1]):
                        g = list(q)                                  # gần song song: lấy đầu của đoạn kia
                    else:
                        t = ((q[0] - p[0]) * v[1] - (q[1] - p[1]) * v[0]) / den
                        g = [p[0] + u[0] * t, p[1] + u[1] * t, p[2]]
                        if math.dist(g, p) > 3 * no:
                            g = list(q)
                    d[m], e[n] = list(g), list(g)
    return doan


def _vat_can(kq, bo_he):
    """Mọi thứ KHÁC hệ đang dựng, làm vật cản cho lệnh dựng."""
    ra = [{"kind": "pipe", "a": a, "b": b, "od_mm": o["od"], "insulation_mm": o["bo"], "system": HE_NUOC.get(o["he"], o["he"]), "name": o["tuyen"]} for o in kq["ong"] if o["he"] != bo_he for a, b in zip(o["diem"], o["diem"][1:])]
    for k in kq["khoi"]:
        x, y = [p[0] for p in k["hinh"]], [p[1] for p in k["hinh"]]
        h = k["nc"] + k["bo"]
        ra.append({"kind": "box", "u0": min(x), "v0": min(y), "u1": max(x), "v1": max(y), "z0": k["z"] - h, "z1": k["z"] + h, "name": k["id"]})
    return ra


def ve_revit(khung):
    """(u, v, z) cục bộ → toạ độ Revit, mm."""
    if not khung:
        return None
    ox, oy = khung["origin_mm"]
    g = math.radians(khung.get("angle_deg", 0))
    return lambda p: [round(ox + p[0] * math.cos(g) - p[1] * math.sin(g), 2), round(oy + p[0] * math.sin(g) + p[1] * math.cos(g), 2)] + [round(z, 2) for z in p[2:3]]


def _dau_cho_lon(ong):
    """Đầu tự do của ống lớn nhất: đầu chờ mạng chữa cháy."""
    to = [o for o in ong if o["dn"] == max(x["dn"] or 0 for x in ong)]
    dau = [p for o in to for p in (o["diem"][0], o["diem"][-1])]
    tu_do = [p for p in dau if sum(math.dist(p[:2], q[:2]) < 60 for o in ong for q in (o["diem"][0], o["diem"][-1])) == 1]
    return tu_do[0] if len(tu_do) == 1 else None


def _chuoi(ong):
    """Các đoạn của một tuyến nối đuôi thành một chuỗi điểm, từ đầu cao (xa) về đầu thấp (trục). Rẽ nhánh hoặc đứt thì trả None."""
    con = [list(map(tuple, o["diem"])) for o in ong]
    P = con.pop(0)
    while con:
        for d in con:
            if math.dist(P[-1][:2], d[0][:2]) < 30:
                P = P + d[1:]
            elif math.dist(P[-1][:2], d[-1][:2]) < 30:
                P = P + d[::-1][1:]
            elif math.dist(P[0][:2], d[-1][:2]) < 30:
                P = d[:-1] + P
            elif math.dist(P[0][:2], d[0][:2]) < 30:
                P = d[::-1][:-1] + P
            else:
                continue
            con.remove(d)
            break
        else:
            return None
    return P if P[0][2] >= P[-1][2] else P[::-1]


def lap(tl, kq, ts, ho_so=None, co_san=None):
    with open(os.path.join(DAY, "..", "modules", "workflow", "so-do.json"), encoding="utf-8") as f:
        so_do = json.load(f)
    san = {}

    hs = ho_so_loai.HoSo(ho_so, ts.get("level_id")) if ho_so else None
    cs = ho_so_loai.CoSan(co_san)

    def them(buoc, op, tham_so, thieu=(), ten="", he=None):
        con, ghi = ho_so_loai.dien(op, he, tham_so, list(thieu), hs) if he else (list(thieu), [])
        n = cs.so_doan(he, "duct" if op.startswith("acmv.air") else "pipe") if he and op.split(".")[1] in ("route_build", "network_build", "unit_build", "create", "air_route_build") else 0
        if n:
            ghi.append("trong khung căn đã có %d đoạn hệ %s: kiểm trước, không dựng chồng" % (n, he))
        san.setdefault(buoc, []).append({"op": op, "ten": ten, "tham_so": tham_so, "thieu": con, **({"ghi_chu": ghi} if ghi else {})})
    khung = ts.get("khung_toa_do")                      # {origin_mm, angle_deg} khi căn xoay
    fr = {"frame": khung} if khung else {}
    rv, can = ve_revit(khung), tl["key"]["can"]
    doi, can_khung = rv or (lambda q: q), [] if rv else ["thong_so.khung_toa_do"]
    def dung_doan(he, buoc, ong, p, ten=""):
        """Đoạn đã giải → route.create (xem trước rồi dựng), phụ kiện theo Routing Preferences của loại ống."""
        ten_he = p["system_types"][0]["name"] if p else he
        tim = [(o, a, b) for o in ong for a, b in zip(o["diem"], o["diem"][1:])]
        ds = [("%s-%d" % (o["id"], i), o) for o in ong for i in range(len(o["diem"]) - 1)]
        dd = {"kind": "pipe", "source": "segments", "default_system": ten_he, "segments": [{"id": k, "a": doi(a), "b": doi(b), "dn_mm": ho_so_loai.chon_dn(p, o["od"]) if he in ("CD", "VP") and p else o["dn"], "system": ten_he} for (k, o), (a, b) in zip(ds, _keo_khit([[list(a), list(b)] for _, a, b in tim]))], **({"type_name": p["types"][0]["name"]} if p else {})}
        for op, viec in (("route.create_preview", "xem trước"), ("route.create", "dựng")):
            them(buoc, op, dict(dd), ([] if p else ["type_name"]) + can_khung, "%s %s" % (viec, ten or he), he if op == "route.create" else None)

    # chia làn
    them("B26", "clash.top_lane_solve", {"unit_file": kq.get("tep_can") or ts.get("tep_can"), "insulation_by_system": ts.get("bao_on", {})}, [] if kq.get("tep_can") or ts.get("tep_can") else ["unit_file"], "chia làn mép–mép")
    # thoát nước: bộ lập kế hoạch đã có
    if (ts.get("thoat") or {}).get("vat_lieu"):
        kh = lap_ke_hoach.lap(tl, ts["thoat"], ts.get("cao_do_revit"))
        nhom = {"W4": "B08", "W5": "B09", "W6": "B10"}
        for b in kh["buoc"]:
            if b["lenh"] and b["lenh"]["ghi"]:
                them(nhom.get(b["chang"], "B09"), b["lenh"]["op"] if "." in b["lenh"]["op"] else "drainage." + b["lenh"]["op"], b["tham_so"], [t["truong"] for t in b["thieu"]] + [c["ma"] for c in kh["can_nguoi_chot"]], b["viec"])
    else:
        for he, buoc in (("VP", "B08"), ("WP", "B09"), ("SP", "B10")):
            for t in dict.fromkeys(o["tuyen"] for o in kq["ong"] if o["he"] == he):
                ong = [o for o in kq["ong"] if o["tuyen"] == t]
                P, p = _chuoi(ong), hs.tim(he) if hs else None
                if P is None and he == "VP":                                        # thông hơi rẽ nhánh: ống ngang 0 %, nối bằng co và tê ⇒ dựng cả mạng một lệnh
                    dung_doan(he, buoc, ong, p, t)
                    continue
                dn = ho_so_loai.chon_dn(p, ong[0]["od"])
                dd = {"name": "%s|%s" % (can, t), "points": [dict(zip(("x_mm", "y_mm", "z_mm"), doi(q))) for q in P] if P else None, "diameter_mm": dn}
                vl = "uPVC" if he == "VP" else (ts.get("vat_lieu_thoat") or {}).get(he)          # PP hay uPVC do người dùng chọn, không đoán theo tên loại ống
                dd.update({"material": vl} if vl else {})
                them(buoc, "drainage.route_build", dd, ["pipe_type_id", "system_type_id", "level_id"] + ([] if vl else ["material (thong_so.vat_lieu_thoat.%s)" % he]) + ([] if P else ["points (tuyến rẽ nhánh)"]) + ([] if dn else ["diameter_mm"]) + can_khung, t, he)
    # cấp nước
    for he in ("CW", "PW", "HW", "HWS", "HWR"):
        ong = [o for o in kq["ong"] if o["he"] == he]
        if not ong:
            continue
        n, d = _nut_doan(ong)
        dd = {"system": HE_NUOC[he], "nodes": n, "segments": d, "obstacles": _vat_can(kq, he), "pipe_insulation_mm": ong[0]["bo"], **fr}
        them("B18", "water.network_plan", {**dd, "lanes": True}, ten="kiểm mạng %s" % he)
        te = ts.get("te_vao_truc", {}).get(he) or cs.te_vao_truc(he, n, d)
        dd = {**dd, "label": "%s|N-%s" % (can, HE_NUOC[he]), **({"taps": te} if te else {})}
        them("B18", "water.network_build", dd, ["template_pipe_id", "level_id"] + ([] if te else ["taps (route.unit_existing)"]), "dựng mạng %s" % he, he)
        cho = [o["diem"][-1] for o in ong if o.get("dau_cho")]
        if cho:                                                 # WT-06: gắn đầu chờ ở lượt riêng, sau khi mạng đã ghi
            them("B18", "water.end_caps_attach", {"system": HE_NUOC[he], "label": dd["label"], "ends": [[round(v, 1) for v in p] for p in cho], **fr}, ["cap_source_id (đầu chờ mẫu)"], "gắn %d đầu chờ %s theo chi tiết thiết bị" % (len(cho), he))
    # chữa cháy
    ong = [o for o in kq["ong"] if o["he"] in ("SPK", "FP")]
    if ong:
        to = max(o["dn"] or 0 for o in ong)
        dp = {"heads_mm": ts["dau_phun"]} if ts.get("dau_phun") else cs.dau_phun([p["tai"] for p in kq.get("phu_kien", []) if p["loai"] == "dau_phun"])
        tuyen = [{"name": "%s-%d" % (o["tuyen"], i), "kind": "main" if (o["dn"] or 0) > 25 else "branch", "dn": o["dn"], "points_mm": [p[:2] for p in (o["diem"][0], o["diem"][-1])]} for i, o in enumerate(ong)]
        dd = {"routes": tuyen, "main_z_mm": kq["cao_do"][ong[0]["he"]], "od_by_dn": {str(o["dn"]): o["od"] for o in ong}, "obstacles": [{"id": v["name"], "x_min": v["u0"], "x_max": v["u1"], "y_min": v["v0"], "y_max": v["v1"], "z_min": v["z0"], "z_max": v["z1"]} for v in _vat_can(kq, "SPK") if v["kind"] == "box"], **dp, **fr}
        cho = _dau_cho_lon(ong)
        dd.update({"stub_mm": cho} if cho else {})
        dau = [] if dp else ["heads_mm hoặc head_ids (route.unit_existing)"]
        them("B17", "fp.unit_plan", dd, ([] if cho else ["stub_id hoặc stub_mm"]) + dau, "lập mạng chữa cháy, ống lớn nhất DN%s" % to)
        them("B17", "fp.unit_build", dict(dd), ([] if cho else ["stub_id hoặc stub_mm"]) + ["pipe_type_id", "system_type_id", "level_id"] + dau, "dựng mạng chữa cháy", "FP")
    # nước lạnh máy, nước ngưng: đoạn đã giải → route.create
    for he, buoc in (("CHWS", "B16"), ("CHWR", "B16"), ("CD", "B12")):
        ong = [o for o in kq["ong"] if o["he"] == he]
        if ong:
            dung_doan(he, buoc, ong, hs.tim(he) if hs else None)
    # gió tươi, gió thải tự tìm tuyến
    for g in kq.get("tuyen_gio", []):
        P = [g["doan"][0]["a"]]
        for d in g["doan"]:
            if abs(P[-1][2] - d["a"][2]) > 0.5:               # đổi cao độ giữa hai khúc: đứng tại chỗ gãy
                P.append(d["a"])
            P.append(d["b"])
        them("B15" if g["he"] == "FA" else "B14", "acmv.air_route_build", {"points": [doi(p) for p in P], "sizes": ["%dx%d" % (g["rong"], g["cao"])]}, ["system_id", "duct_type_id", "level_id"] + can_khung, g["tuyen"], g["he"])
    # ống gió, máy
    tim = {t["tuyen"] for t in kq.get("tuyen_gio", [])}
    for k in kq["khoi"]:
        if any("@%s#" % t in k["id"] for t in tim):
            continue
        x, y = [p[0] for p in k["hinh"]], [p[1] for p in k["hinh"]]
        dd = {"tam_mm": [round((min(x) + max(x)) / 2, 1), round((min(y) + max(y)) / 2, 1), k["z"]], "co_mm": [round(max(x) - min(x)), round(max(y) - min(y)), round(2 * k["nc"])]}
        if k["he"] in ("FCU", "QUAT"):
            may, khai = cs.may_tai(k["hinh"]), (ts.get("thiet_bi") or {}).get(k["id"].split("@")[0], {})
            if may:                                                                 # máy đã đặt: ghi id để các bước sau nối vào cổng, không đặt chồng
                them("B05", "cad_reader.devices_place", {"da_co": may["id"], **dd}, ["đã có: %s %s" % (may["family"], may["id"])], k["id"])
                continue
            dong = {"key": "%s|%s" % (can, k["id"]), **dict(zip(("x_mm", "y_mm"), doi(dd["tam_mm"][:2]))), "z_mm": khai.get("z_mm", k["z"]), **{t: khai[t] for t in ("symbol_id", "level_id", "rotation_deg", "mirror") if t in khai}}
            them("B05", "cad_reader.devices_place", {"devices": [dong], "phase_name": ts.get("phase_name")}, [t for t in ("symbol_id", "level_id", "rotation_deg") if t not in khai] + ([] if ts.get("phase_name") else ["phase_name"]) + can_khung, k["id"])
        else:
            w, l = max(x) - min(x), max(y) - min(y)
            m = ((min(x) + max(x)) / 2, (min(y) + max(y)) / 2)
            P = [[min(x), m[1], k["z"]], [max(x), m[1], k["z"]]] if w >= l else [[m[0], min(y), k["z"]], [m[0], max(y), k["z"]]]
            them("B15" if k["he"] == "FA" else "B13", "acmv.air_route_build", {"points": [doi(p) for p in P], "sizes": ["%dx%d" % (round(min(w, l)), round(2 * k["nc"]))]}, ["system_id", "duct_type_id", "level_id"] + can_khung, k["id"], k["he"])
    ra, dem = [], {}
    for b in so_do["buoc"]:
        co = san.get(b["id"], [])
        da = {c["op"] for c in co}
        for c in co + [{"op": o, "ten": b["ten"], "tham_so": {}, "thieu": ["tham số lấy lúc chạy"]} for o in b.get("ops", []) if o not in da]:
            tt = "da_co" if c["tham_so"].get("da_co") else "san_sang" if not c["thieu"] else "co_tuyen" if c["tham_so"] else "luc_chay"
            dem[tt] = dem.get(tt, 0) + 1
            ra.append({"stt": len(ra) + 1, "buoc": b["id"], "khu": b["khu"], "cua": b.get("cua"), "trang_thai": tt, **c})
    P = [p for o in kq["ong"] for p in o["diem"]] + [[*p, k["z"]] for k in kq["khoi"] for p in k["hinh"]]
    hoi = {"op": "route.unit_existing", "tham_so": {"box_mm": [round(min(p[0] for p in P)) - 400, round(min(p[1] for p in P)) - 400, round(max(p[0] for p in P)) + 400, round(max(p[1] for p in P)) + 400], "z_mm": [ts.get("cot_san", min(p[2] for p in P) - 3000), ts.get("day_san", max(p[2] for p in P)) + 400], **fr}} if P else None
    chua = sorted({n["ma"] for n in tl["nodes"] if n["type"] == "he"} - {o["he"] for o in kq["ong"]} - {k["he"] for k in kq["khoi"]})
    return {"schema": "lp-revit-combine-cad/lenh-dung", "schema_version": "1.0.0", "can": tl["key"], "khoa_doc": tl.get("khoa_doc"), "hoi_co_san": hoi, "tom_tat": {"so_lenh": len(ra), **dem, "he_khong_co_tuyen": chua}, "lenh": ra}
