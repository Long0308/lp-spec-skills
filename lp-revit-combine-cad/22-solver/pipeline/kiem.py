"""Các phép kiểm trước khi dựng. Mức: loi (chặn), cho (thiếu số), canh_bao, dat."""
import math
import itertools

import cao_do as cd
import luat
from mang import cach_doan, cham, huong, trong


def diem_trong(hinh):
    """Một điểm chắc chắn nằm trong đa giác: trung điểm quãng dài nhất trên vài đường ngang."""
    ys = sorted({p[1] for p in hinh})
    tot = None
    for y0, y1 in zip(ys, ys[1:]):
        y = (y0 + y1) / 2
        xs = sorted((b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0] for a, b in zip(hinh, hinh[1:] + hinh[:1]) if (a[1] > y) != (b[1] > y))
        for x0, x1 in zip(xs[::2], xs[1::2]):
            d = min(x1 - x0, y1 - y0)
            if tot is None or d > tot[0]:
                tot = (d, ((x0 + x1) / 2, y))
    return tot[1]


def tran_tai(kh, p):
    """Mặt trên trần tại p; None khi chưa đọc hoặc không có vùng trần bên dưới."""
    t = kh.cao.get("mat_tren_tran_z")
    vung = next((n for n in kh.m.tl["nodes"] if n["type"] == "vung_tran" and trong(p, n["hinh"])), None)
    if isinstance(t, dict):
        return t.get(vung["id"]) if vung else None
    return t


def tran_thap(kh):
    t = kh.cao.get("mat_tren_tran_z")
    if isinstance(t, dict):
        t = [v for v in t.values() if v is not None]
        return max(t) if t else None
    return t


def trong_hop_truc(kh, p):
    ids = {e["to"] for e in kh.m.cua("truc_trong_hop")}
    return any(n["bb"][0] <= p[0] <= n["bb"][2] and n["bb"][1] <= p[1] <= n["bb"][3] for n in kh.m.tl["nodes"] if n["type"] == "hop_truc" and n["id"] in ids)


def kiem_tham_so(op, ts):
    """So tham số với JSON Schema trong catalog; bỏ qua giá trị null và tham chiếu $."""
    loi, sch = [], op["input_schema"].get("properties", {})
    kieu = {"number": (int, float), "integer": int, "string": str, "boolean": bool, "array": list, "object": dict}
    for k, v in ts.items():
        if k not in sch:
            loi.append("tham số '%s' không có trong catalog của %s" % (k, op["op"]))
        elif v is not None and not (isinstance(v, dict) and any(x.startswith("$") for x in v)):
            t = sch[k].get("type")
            if t in kieu and (not isinstance(v, kieu[t]) or (isinstance(v, bool) and t != "boolean")):
                loi.append("tham số '%s' phải là %s" % (k, t))
            if sch[k].get("enum") and v not in sch[k]["enum"]:
                loi.append("tham số '%s' = %r không thuộc %s" % (k, v, sch[k]["enum"]))
    return loi


def lan(a, b, c, d):
    """Quãng chung của hai đoạn cùng song song trục X hoặc cùng trục Y: (tim–tim, dài) hoặc None."""
    for i in (0, 1):
        if abs(a[1 - i] - b[1 - i]) < 2 and abs(c[1 - i] - d[1 - i]) < 2:
            lo, hi = max(min(a[i], b[i]), min(c[i], d[i])), min(max(a[i], b[i]), max(c[i], d[i]))
            return (abs((a[1 - i] + b[1 - i]) / 2 - (c[1 - i] + d[1 - i]) / 2), hi - lo) if hi - lo >= 60 else None
    return None



def phu_kien_doc_ong(kh):
    """Cận dưới khoảng chiếm chỗ của phụ kiện theo chiều chảy.

    Các số PP lấy từ bo-mau-pp-va-truc-riser.json, các Y cũng có trong
    DrainageRules.SamplePpWye45. Chân ngắn tê 37 là cận dưới khi chưa biết chiều.
    """
    m, add = kh.m, kh.them_kiem
    wye = {(110, 75): (113.0, 71.0, 122.0), (110, 110): (138.0, 108.0, 138.0),
           (50, 50): (64.0, 71.0, 71.0)}
    for o in kh.ong:
        if o.he not in ("WP", "SP"):
            continue
        c = kh.co_chu_im(o)
        if c["vat_lieu"] != "PP" or c["od"] is None:
            add("K10", "cho", "%s chưa có bảng chân phụ kiện dọc ống cho vật liệu/cỡ này" % o.ten)
            continue
        p = o.diem
        dai = [0.0]
        for a, b in zip(p, p[1:]):
            dai.append(dai[-1] + math.dist(a, b))

        def vi_tri(q):
            kc, t, i = min(((*cach_doan(q, a, b), j) for j, (a, b) in enumerate(zip(p, p[1:]))),
                           key=lambda v: v[0])
            return dai[i] + t * math.dist(p[i], p[i + 1])

        ds = []
        chan = luat.chan_loi(c["od"], c["vat_lieu"], kh.ts.get("chan_loi"))
        if chan:
            if o.dau_loai == "thong_tac":
                ds.append((0.0, 0.0, chan[1], "lơi CO", False))
            if o.cuoi_loai == "truc":
                ds.append((dai[-1] - kh.l_truc, min(chan), min(chan), "lơi vào trục", True))
            for i, q in enumerate(p[1:-1], 1):
                ds.append((dai[i], min(chan), min(chan), "lơi", True))
        for n in m.thiet_bi_giua(o):
            if n.get("cua") != "bon_cau":
                continue
            y = wye.get((round(c["od"]), round(c["od"])))
            if not y or not chan:
                add("K10", "cho", "%s thiếu chân Y/lơi để kiểm chỗ nhập bồn cầu" % o.ten)
                continue
            dich = (y[2] + chan[0] + luat.MIN_ONG) * luat.COS45
            ds.append((vi_tri(n["xy"]) + dich, y[0], y[1], "Y bồn cầu", False))
        for n, d, v in m.diem_trich():
            if d.ong is not o or d.id in kh.bo:
                continue
            if abs(c["od"] - 110) <= 1 and abs((kh.co_chu_im(v).get("od") or 0) - 60) <= 1:
                ds.append((vi_tri(cd.cat(d, n["xy"])), 37.0, 37.0, "tê thông hơi", True))
            else:
                add("K10", "cho", "%s thiếu chân tê thông hơi theo cỡ thực" % o.ten)
        for nhanh in kh.ong:
            if nhanh.cuoi_loai != "ong" or nhanh.nhap_vao.ong is not o or nhanh.he == "VP":
                continue
            cb = kh.co_chu_im(nhanh)
            y = wye.get((round(c["od"]), round(cb.get("od") or 0)))
            if y is None:
                add("K10", "cho", "%s thiếu chân Y nhận %s" % (o.ten, nhanh.ten))
                continue
            ds.append((vi_tri(kh.nhap(nhanh)["y"]), y[0], y[1], "Y " + nhanh.ten, False))
        ds.sort()
        for a, b in itertools.combinations(ds, 2):
            can, co = a[2] + luat.MIN_ONG + b[1], b[0] - a[0]
            # Dùng chân tối thiểu nên thiếu ở đây là lỗi chắc chắn theo bảng mẫu.
            if co < can - 1e-6:
                add("K10", "loi", "%s: %s và %s cách %.1f, cần ít nhất %.1f, thiếu %.1f mm" %
                    (o.ten, a[3], b[3], co, can, can - co),
                    phu_kien=[a[3], b[3]], vi_tri_mm=[round(a[0], 3), round(b[0], 3)],
                    thieu_mm=round(can - co, 3), chan_la_can_duoi=a[4] or b[4])
        if any(x[4] for x in ds):
            add("K10", "cho", "%s kiểm chồng theo chân tối thiểu của mẫu, cần đo chiều lắp thực để chứng nhận đủ chỗ" % o.ten)
        kh.phu_kien_doc_ong = getattr(kh, "phu_kien_doc_ong", {})
        kh.phu_kien_doc_ong[o.ten] = [{"vi_tri_mm": round(s, 3), "chan_truoc": a, "chan_sau": b,
                                      "loai": ten, "can_duoi": can_duoi}
                                     for s, a, b, ten, can_duoi in ds]


def kiem_het(kh):
    m, add = kh.m, kh.them_kiem
    cd.cap_nhat_khoang(kh, kh.giai)
    if hasattr(kh, "giai_khac"):
        cd.cap_nhat_khoang(kh, kh.giai_khac)
    ong = kh.ong
    doan = [d for o in ong for d in o.doan]
    khoang = m.tl.get("khoang_ho") or {}

    for g in m.ghi_chu:
        add("K02", "canh_bao", g)
    # K01 vật liệu, K02 CO ở ống chính
    add("K01", "dat", "vật liệu người dùng chọn: WP %s, SP %s; VP uPVC" % (kh.vl["WP"], kh.vl["SP"]))
    for o in ong:
        if o.cuoi_loai == "truc" and o.he in ("WP", "SP"):
            add("K02", *(("dat", "%s kết thúc ở CO" % o.ten) if o.dau_loai == "thong_tac" else ("loi", "ống chính %s không có CO ở đầu cao" % o.ten)))
    for o in ong:
        if o.cuoi_loai == "ong":
            u, v = huong(o.nhap_vao.a, o.nhap_vao.b), huong(o.doan[-1].a, o.doan[-1].b)
            if cham(u, v) > 0.99:
                add("K02", "loi", "%s nhập thẳng hàng vào %s: không rõ ống nào là chính" % (o.ten, o.nhap_vao.ong.ten))

    # K03 thiết bị về được trục
    dung, sot = 0, []
    for n in m.tl["nodes"]:
        if n["type"] in ("pheu", "dau_ong"):
            canh = [e["to"] for t in ("pheu_do_ra", "dau_ong_noi_doan") for e in m.cua(t) if e["from"] == n["id"]]
            tot = [i for i in canh if i in m.doan and m.truc_cua(m.doan[i].ong)]
            ten = n.get("ma") or n.get("cua")
            if tot and any(i not in kh.bo for i in tot):
                dung += 1
            elif n.get("cua") != "chua_ro":
                sot.append(ten)
                add("K03", "loi", "%s tại (%.0f, %.0f) không về được trục nào trong kế hoạch" % (ten, *n["xy"]))
            else:
                add("K03", "cho", "đầu ống tại (%.0f, %.0f) chưa rõ của thiết bị nào%s" % (*n["xy"], " (nét này trùng với căn %s)" % kh.trung_ke[canh[0]] if canh and canh[0] in kh.trung_ke else ""))
    if not sot:
        add("K03", "dat", "%d thiết bị và phễu đều về được trục" % dung)
    loai = {n.get("loai") for n in m.tl["nodes"] if n["type"] == "thiet_bi"}
    if "may_giat" not in loai:
        add("K03", "cho", "bộ đọc CAD không trả thiết bị máy giặt: chưa rõ căn có hay không")

    # K04 ống chính không nhỏ hơn ống phụ
    for o in ong:
        if o.cuoi_loai == "ong":
            a, b = kh.co[o.doan[-1].id], kh.co[o.nhap_vao.id]
            k = "od" if a["od"] and b["od"] else "dn"
            if a[k] and b[k]:
                if a[k] > b[k] + 1:
                    add("K04", "loi", "%s (%s %g) lớn hơn ống nhận %s (%g)" % (o.ten, k.upper(), a[k], o.nhap_vao.ong.ten, b[k]))
            else:
                add("K04", "cho", "chưa đủ cỡ để so %s với %s" % (o.ten, o.nhap_vao.ong.ten))
    if not any(k["ma"] == "K04" for k in kh.kiem):
        add("K04", "dat", "không ống phụ nào lớn hơn ống nhận nó")

    # K05 trùng làn: tính lại từ đoạn CAD, độc lập với bộ đọc
    khac = [(t, d) for t in khoang.get("tuyen", []) if t["bo_mon"] != "THOAT" and not t["am_nen"] for d in t["tim"]]
    gop, thieu_od = {}, 0
    ds = [(d.ong.ten, d.he, d.a, d.b, kh.od.get(d.id)) for d in doan]
    cap = [(x, y) for i, x in enumerate(ds) for y in ds[:i] if x[0] != y[0]]
    cap += [(x, (t["ten"], t["he"], d["a"], d["b"], t["od_mm"])) for x in ds for t, d in khac]
    for x, y in cap:
        r = lan(x[2], x[3], y[2], y[3])
        if r and (x[4] is None or y[4] is None):
            thieu_od += 1
        elif r and r[0] < (x[4] + y[4]) / 2:
            g = gop.setdefault((x[0], y[0], y[1]), [1e9, 0])
            g[0], g[1] = min(g[0], r[0]), g[1] + r[1]
    kh.trung_lan = []
    for (a, b, he), (tt, dai) in sorted(gop.items()):
        thoat = he in ("WP", "SP", "VP", "RP")
        kh.trung_lan.append({"giu": a, "nhuong": b, "he": he, "tim_tim": round(tt, 1), "dai_mm": round(dai, 1)})
        add("K05", "loi" if thoat else "canh_bao", "trùng làn %s với %s: tim–tim %.0f, dài %.0f mm; %s" % (a, b, tt, dai, "hai ống thoát, phải tách" if thoat else "%s nhường, ống thoát giữ tuyến" % b))
    if thieu_od:
        add("K05", "cho", "%d cặp chạy song song chưa so được vì thiếu đường kính ngoài" % thieu_od)
    if not gop and not thieu_od:
        add("K05", "dat", "không tuyến nào trùng làn")
    if khoang.get("vat_lieu_gia_dinh") == "pp" and kh.vl["WP"] == kh.vl["SP"] == "PP":      # bộ đọc luôn tính theo cỡ PP
        doc = sum(1 for t in khoang.get("trung_lan", []) if not ({x for q in t["quang"] for x in q["doan"]} & kh.bo))
        if doc != len(gop):
            add("K05", "canh_bao", "bộ đọc CAD báo %d cặp trùng làn, kế hoạch tính ra %d: kiểm lại" % (doc, len(gop)))

    # K06 giao cắt
    if "z" in kh.giai:
        for g in kh.giai["giao_cat"]:
            muc = "dat" if g["chenh"] >= g["can"] - 0.05 else "loi"
            if g["song_song"]:
                muc = "loi"
            add("K06", muc, "%s trên %s tại (%.0f, %.0f): chênh tim %.0f, cần %.0f" % (g["tren"], g["duoi"], *g["p"], g["chenh"], g["can"]))
        nhom = {}
        for x in khoang.get("giao_cat", []):
            ids = [i for i in x["doan"] if i in m.doan and i not in kh.bo]
            nt = [t for t in (x["a"], x["b"]) if t.split("-")[0].rstrip("bcd") not in ("WP", "SP", "VP")]
            if ids and nt and x.get("chenh_tim_toi_thieu_mm"):
                d = m.doan[ids[0]]
                z = kh.giai["z"](d, x["p"])
                nhom.setdefault(nt[0], []).append({"ong": d.ong.ten, "p": [round(v, 1) for v in x["p"]], "tren_toi_thieu": round(z + x["chenh_tim_toi_thieu_mm"], 1), "duoi_toi_da": round(z - x["chenh_tim_toi_thieu_mm"], 1)})
        kh.giao_khac = nhom
        for k, v in sorted(nhom.items()):
            add("K06", "cho", "%s cắt ống thoát %d chỗ: tại mỗi chỗ phải nằm ngoài dải cao độ ghi kèm" % (k, len(v)), dai_cam=v)
        g, s = kh.giai, kh.doc / 100
        for d in doan:                           # cùng mặt phẳng dốc mà cắt nhau ngoài chỗ nối
            for e in doan:
                if d.id < e.id and d.he != "VP" and d.he == e.he and m.mat_phang(d) == m.mat_phang(e) and d.ong is not e.ong and d.ke is not e and e.ke is not d and d.ke is not e.ke:
                    k, p = cd.gan_nhat(d.a, d.b, e.a, e.b)
                    if k < (kh.od[d.id] + kh.od[e.id]) / 2 and min(math.dist(p, q) for q in (d.b, e.b)) > 150:
                        add("K06", "loi", "%s và %s cùng mặt phẳng dốc, chồng thân tại (%.0f, %.0f)" % (d.ong.ten, e.ong.ten, *p))

    # K07 cao độ và khoang trần
    if kh.thieu_z:
        add("K07", "cho", "chưa có cao độ tuyệt đối: cần %s" % "; ".join("%s (%s)" % (t["truong"], t["doc_tu"]) for t in kh.thieu_z))
    if "z" in kh.giai:
        for he, v in kh.giai["khoang_can"].items():
            sau = kh.giai["sau_nhat"][he]
            add("K07", "dat" if kh.c0 is not None and tran_thap(kh) is not None and kh.giai.get("khoang_day_du") else "cho", "%s cần mặt trên trần thấp hơn mặt khống chế ít nhất %.0f mm; chi phối bởi %s của %s%s" % (he, v, sau["loai"], sau["ong"], "; cận dưới, thân bẫy hoặc hộp trục chưa đủ số đo" if not kh.giai.get("khoang_day_du") else ""))
        kh.bay = kh.can_bay(kh.giai)
        for o in ong:
            if o.dau_loai != "pheu" or not o.dau_nut.get("co_bay"):
                continue
            c, z = kh.co_chu_im(o), kh.giai["z"](o.doan[0], o.doan[0].a)
            if o.dau_nut["ma"] not in kh.bay:
                add("K07", "cho", "phễu %s: chưa có số đo bẫy %s OD%s" % (o.dau_nut["ma"], c["vat_lieu"], c["od"]))
                continue
            mieng = luat.cong_vao_bay(z)
            for v in ong:                        # nhánh nhập ống đứng phễu phải nằm trên bẫy
                if v.cuoi_nut is o.dau_nut:
                    y = luat.Y_DUNG_PP.get((75, int(round(kh.co_chu_im(v)["od"] or 0))))
                    if y:
                        ze = kh.giai["z"](v.doan[-1], v.doan[-1].b)
                        thap = mieng + y[0] + luat.MIN_ONG
                        nuoc = z - c["od"] / 2           # đáy trong ống sau bẫy = mực nước đọng
                        if ze - kh.co_chu_im(v)["od"] / 2 < nuoc:
                            add("K10", "canh_bao", "%s nhập phễu %s thấp hơn mực nước đọng của bẫy: nước đọng ngược trong nhánh" % (v.ten, o.dau_nut["ma"]))
                        add("K10", "dat" if ze >= thap else "loi", "%s nhập phễu %s cao hơn cổng bẫy %.0f, cần ≥ %.0f" % (v.ten, o.dau_nut["ma"], ze - mieng, thap - mieng))
        if kh.bay:
            k = max(kh.bay, key=kh.bay.get)
            add("K07", "cho", "bẫy phễu %s cần mặt trên trần thấp hơn mặt khống chế HƠN %.0f mm: số này mới tới cổng vào, thân bẫy còn thấp hơn mà chưa có số đo%s" % (k, kh.bay[k], "" if kh.bay[k] < max(kh.giai["khoang_can"].values()) else "; đây là chỗ thấp nhất của căn"))
    if kh.c0 is not None and "z" in kh.giai:
        for ma, can in (kh.bay or {}).items():
            f = next(f for f in m.pheu if f["ma"] == ma)
            tz = tran_tai(kh, f["xy"])
            if tz is not None and kh.c0 - tz <= can:
                add("K07", "loi", "phễu %s: khoang trần %.0f, bẫy cần hơn %.0f" % (ma, kh.c0 - tz, can))
        xet, hong, khong_tran = 0, {}, set()
        for o in ong:
            for d in o.doan:
                n = max(1, int(d.dai // 100))
                for i in range(n + 1):
                    p = (d.a[0] + (d.b[0] - d.a[0]) * i / n, d.a[1] + (d.b[1] - d.a[1]) * i / n)
                    t = tran_tai(kh, p)
                    if t is None:
                        if kh.cao.get("mat_tren_tran_z") is not None and not trong_hop_truc(kh, p):
                            khong_tran.add(o.ten)
                        continue
                    xet += 1
                    ho = kh.c0 + kh.giai["z"](d, p) - kh.od[d.id] / 2 - t
                    if ho < luat.HO_TRAN - 1e-6 and not trong_hop_truc(kh, p) and ho < hong.get(o.ten, (1e9,))[0]:
                        hong[o.ten] = (ho, p)
        for k, (ho, p) in sorted(hong.items()):
            add("K07", "loi", "%s: đáy ống cách trần %.0f tại (%.0f, %.0f), cần ≥ %.0f, thiếu %.0f" % (k, ho, *p, luat.HO_TRAN, luat.HO_TRAN - ho))
        if khong_tran:
            add("K07", "cho", "chưa xác nhận mặt trần dưới %s" % ", ".join(sorted(khong_tran)))
        if xet and not hong:
            add("K07", "dat", "đáy ống cách trần ≥ %.0f ở cả %d điểm đo" % (luat.HO_TRAN, xet))

    # K09 dốc: đọc lại từ toạ độ của bước, không từ công thức
    sai = 0
    for b in kh.buoc:
        if b["doc_phan_tram"] and len(b["diem"]) > 1 and b["chi_tiet"] == "ong_tuyen":
            for p, q in zip(b["diem"], b["diem"][1:]):
                if p["cao_hon_truc"] is None or q["cao_hon_truc"] is None:
                    continue
                dai, ha = math.dist(p["xy"], q["xy"]), p["cao_hon_truc"] - q["cao_hon_truc"]
                if abs(ha - dai * kh.doc / 100) > 0.35:
                    sai += 1
                    add("K09", "loi", "%s: quãng %.0f mm hạ %.1f, phải là %.1f" % (b["id"], dai, ha, dai * kh.doc / 100))
    if not sai:
        add("K09", "dat", "mọi đoạn ống thoát dốc %.0f %% về trục" % kh.doc)

    # K10 chỗ cho phụ kiện
    for o in ong:
        if o.he == "VP":
            if getattr(o, "con_trich", None) is not None and o.con_trich < 100:
                add("K10", "canh_bao", "%s: sau khi chừa %.0f mm cho 03.26 chỉ còn %.0f mm tới %s; chân tê uPVC chưa có số đo nên chưa chắc đủ chỗ" % (o.ten, luat.NGUONG_VENT, o.con_trich, o.nhap_vao.ong.ten if o.nhap_vao else "chỗ gãy"))
            continue
        c = kh.co_chu_im(o)
        chan = luat.chan_loi(c["od"], c["vat_lieu"], kh.ts.get("chan_loi")) if c["od"] else None
        p = o.diem
        gay = p[1:-1]
        if gay and chan is None:
            add("K10", "cho", "%s có %d lơi nhưng chưa có số đo chân lơi OD%s: chưa kiểm được chỗ đặt" % (o.ten, len(gay), "%g" % c["od"] if c["od"] else " chưa rõ"))
            continue
        for a, b in zip(gay, gay[1:]):
            can = sum(chan) + luat.MIN_ONG
            if math.dist(a, b) < can:
                add("K10", "loi", "%s: hai lơi tại (%.0f, %.0f) cách nhau %.0f, cần ≥ %.0f" % (o.ten, *a, math.dist(a, b), can))
    for k, d, v in m.diem_trich():
        if d.id in kh.bo:
            continue
        o = d.ong
        p = cd.cat(d, k["xy"])
        thang = [q for q in o.diem]
        for a, b in zip(thang, thang[1:]):
            kc, t = cach_doan(p, a, b)
            if kc < 5:
                l = math.dist(a, b)
                gan = min(t * l, (1 - t) * l)
                if gan < luat.KEP_VENT:
                    add("K10", "loi", "chỗ trích thông hơi trên %s cách đầu đoạn thẳng %.0f, 03.26 cần ≥ %.0f" % (o.ten, gan, luat.KEP_VENT))
                break
    phu_kien_doc_ong(kh)
    # K11 bồn cầu
    for n in m.tl["nodes"]:
        if n.get("loai") == "bon_cau" and n.get("tim_cach_tuong_mm") is not None:
            lech = abs(n["tim_cach_tuong_mm"] - 300)
            add("K11", "dat" if lech <= 10 else "canh_bao", "tim thoát bồn cầu cách tường %.0f (luật 300)" % n["tim_cach_tuong_mm"])

    # K12 nhập trục
    for o in ong:
        if o.cuoi_loai == "truc" and o.he in ("WP", "SP"):
            t, p = o.cuoi_nut["xy"], o.diem
            u, l = huong(p[-2], p[-1]), math.dist(p[-2], t)
            lech = abs((t[0] - p[-2][0]) * u[1] - (t[1] - p[-2][1]) * u[0])
            c = kh.co_chu_im(o)
            chan = luat.chan_loi(c["od"], c["vat_lieu"], kh.ts.get("chan_loi")) if c["od"] else None
            can = kh.l_truc + (sum(chan) if chan else 0) + luat.MIN_ONG
            if lech > 30:
                add("K12", "loi", "%s lệch tâm trục %.0f, 03.21 cho tối đa 30" % (o.ten, lech))
            add("K12", "dat" if l >= can else "loi", "%s: đoạn thẳng cuối dài %.0f, cần ≥ %.0f để đặt đoạn xiên L %.0f" % (o.ten, l, can, kh.l_truc))
            ngoai = next((x for x in range(0, int(kh.l_truc) + 1, 1) if not trong_hop_truc(kh, (t[0] - u[0] * x, t[1] - u[1] * x))), None)
            if ngoai is not None and ngoai < kh.l_truc:
                ha = kh.l_truc - ngoai
                can_mep = next((v for v in kh.giai.get("chi_tiet_khoang", []) if v["loai"] == "mep_hop_truc" and v["ong"] == o.ten), None)
                add("K12", "canh_bao", "%s: đoạn xiên vào trục ló ra ngoài hộp trục %.0f mm và hạ thêm tới %.0f mm; đã tính bán kính tiết diện xiên vào khoang trần" % (o.ten, ha, ha), can_mep=can_mep)
                if can_mep and kh.c0 is not None:
                    tran = tran_tai(kh, can_mep["p"])
                    if tran is not None and kh.c0 - tran < can_mep["can_mm"] - 1e-6:
                        add("K12", "loi", "%s: khoang trần sát hộp %.1f, cần ít nhất %.1f" % (o.ten, kh.c0 - tran, can_mep["can_mm"]))
