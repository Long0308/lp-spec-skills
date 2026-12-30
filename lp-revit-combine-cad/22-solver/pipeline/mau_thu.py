"""Căn giả định để tự kiểm: toạ độ tự đặt, không lấy từ dự án nào. Đáp án tính tay nằm trong tu_kiem.py."""
# Đoạn đầu WP-0 (600) cố ý ngắn hơn đoạn xiên của WP-1 (707): chọn ống chính theo độ dài thay vì theo hướng là ra sai.


def can(**doi):
    """Trục SP (0,0) · VP (300,0) · WP (600,0) · RP (900,0). Thoát nước chảy về y = 0. `doi` sửa từng phần để dựng ca hỏng."""
    N, E, so = [], [], [0]

    def nut(loai_, **k):
        so[0] += 1
        n = dict({"id": "%s-%03d" % (loai_, so[0]), "type": loai_}, **k)
        N.append(n)
        return n["id"]

    def canh(loai, a, b, **k):
        E.append(dict({"id": "%s-%d" % (loai, len(E)), "type": loai, "from": a, "to": b}, **k))

    truc = {he: nut("truc_riser", he=he, xy=[x, 0.0], cum=1) for he, x in (("SP", 0.0), ("VP", 300.0), ("WP", 600.0), ("RP", 900.0))}
    pheu = {ma: nut("pheu", ma=ma, he="WP", xy=list(map(float, xy)), kieu="FT", co_bay=True, duoi_bay=list(map(float, d))) for ma, xy, d in (("P1", (2100, 1000), (1925, 1000)), ("P2", (-500, 1800), (-325, 1800)))}

    def tuyen(ten, he, diem, vai, dn, ve, nguoc=False):
        ids = []
        for a, b in zip(diem, diem[1:]):
            a, b = [float(v) for v in a], [float(v) for v in b]
            ids.append(nut("doan_tuyen", he=he, bo_mon="THOAT", tuyen=ten, a=b if nguoc else a, b=a if nguoc else b, huong_chay="b_toi_a" if nguoc else "a_toi_b", vai=vai, dn_thiet_ke=None if ten in doi.get("goi_y", ()) else dn, dn_goi_y={"dn": dn, "nguon": "ca thử: cùng vai", "do_chac": "suy"} if ten in doi.get("goi_y", ()) else None, net_ve="N%d" % so[0], ve_dau=ve))
        for a, b in zip(ids, ids[1:]):
            canh("chay_ve", a, b)
        return ids
    ve = lambda he: {"loai": "truc", "id": truc[he]}
    ong_wp, tam = ("ong_chinh_wp", 80), ("bon_tam_ve_ong_chinh", 50)
    wp0 = tuyen("WP-0", "WP", [(600, 3600), (600, 3000), (600, 1400), (600, 700), (600, 0)], *ong_wp, ve("WP"))
    wp1 = tuyen("WP-1", "WP", [(2600, 3500), (1100, 3500), (600, 3000)], *tam, ve("WP"), nguoc=True)
    wp2 = tuyen("WP-2", "WP", [(-325, 1800), (200, 1800), (600, 1400)], "pheu_tam_ve_ong_chinh", 80, ve("WP"))
    wp3 = tuyen("WP-3", "WP", [(1925, 1000), (900, 1000), (600, 700)], "pheu_ve_ong_chinh", 50, ve("WP"))
    wp31 = tuyen("WP-3.1", "WP", [(3600, 800), (3400, 1000), (2100, 1000)], "lavabo_ve_pheu", 40, {"loai": "pheu", "id": pheu["P1"]})
    canh("chay_ve", wp1[-1], wp0[1]); canh("chay_ve", wp2[-1], wp0[2]); canh("chay_ve", wp3[-1], wp0[3])
    canh("pheu_do_ra", pheu["P1"], wp3[0]); canh("pheu_do_ra", pheu["P2"], wp2[0]); canh("do_vao_pheu", wp31[-1], pheu["P1"])
    sp0 = tuyen("SP-0", "SP", [(0, 3500), (0, 3000), (0, 0)], "ong_sp", 100, ve("SP"))
    vp0 = tuyen("VP-0", "VP", [(300, 2500), (300, 170), (300, 30)], "thong_hoi", 50, ve("VP"))
    va = tuyen("VP-0", "VP", [(0, 2500), (300, 2500)], "thong_hoi", 50, ve("VP"))
    vb = tuyen("VP-0", "VP", [(600, 2500), (300, 2500)], "thong_hoi", 50, ve("VP"))
    canh("chay_ve", va[0], vp0[0]); canh("chay_ve", vb[0], vp0[0])
    for he, d in (("SP", sp0), ("VP", vp0), ("WP", wp0)):
        canh("dau_ong_noi_doan", truc[he], d[-1])
    for xy, ds, a in (((0, 2500), sp0[1], va[0]), ((600, 2500), wp0[1], vb[0])):
        k = nut("ky_hieu", loai="thong_hoi", he="VP", xy=list(map(float, xy)))
        canh("thong_hoi_trich_tu", k, ds); canh("thong_hoi_ve", k, a)
    canh("thong_hoi_ve", nut("ky_hieu", loai="thong_hoi", he="VP", xy=[300.0, 170.0]), vp0[1])
    for xy, d in (((600, 3600), wp0[0]), ((0, 3500), sp0[0])):
        if not (doi.get("bo_co_wp") and xy[0] == 600):
            canh("ky_hieu_tren_doan", nut("ky_hieu", loai="thong_tac", xy=list(map(float, xy))), d)
    for cua, xy, ds in (("bon_cau", (0, 3000), sp0[:2]), ("bon_tam", (2600, 3500), wp1[:1]), ("lavabo", (3600, 800), wp31[:1])):
        k = nut("dau_ong", he="SP" if cua == "bon_cau" else "WP", xy=list(map(float, xy)), cua=cua)
        for d in ds:
            canh("dau_ong_noi_doan", k, d)
        t = nut("thiet_bi", loai=cua, bb=[xy[0] - 250.0, xy[1] - 250.0, xy[0] + 250.0, xy[1] + 250.0], xy=list(map(float, xy)), tim_cach_tuong_mm=doi.get("cach_tuong", 300.0) if cua == "bon_cau" else None)
        canh("thiet_bi_noi_dau_ong", t, k)
    if doi.get("mo_coi"):
        nut("pheu", ma="P9", he="WP", xy=[5000.0, 5000.0], kieu="FD", co_bay=False, duoi_bay=None)
    if doi.get("cum_2"):
        t2 = {he: nut("truc_riser", he=he, xy=[x, -4000.0], cum=2) for he, x in (("SP", 0.0), ("WP", 600.0))}
        tuyen("WPb-0", "WP", [(600, -3000), (600, -4000)], None, None, {"loai": "truc", "id": t2["WP"]})
    if doi.get("ve_kem"):                                  # nét của căn kề vẽ kèm: bộ đọc gắn thuoc_can
        i = tuyen("WPk-0", "WP", [(5000, 3000), (5200, 3200)], None, None, None)[0]
        next(n for n in N if n["id"] == i)["thuoc_can"] = "CAN-KE"
    if doi.get("nhanh_dau_ho"):
        x = tuyen("WP-4", "WP", [(2600, 2000), (1100, 2000), (600, 1500)], None, None, ve("WP"))
        canh("chay_ve", x[-1], wp0[1])
    hop = nut("hop_truc", bb=[-150.0, -150.0, 1050.0, 150.0], so_truc=4)
    for t in truc.values():
        canh("truc_trong_hop", t, hop)
    hinh = [[-1000.0, -500.0], [4500.0, -500.0], [4500.0, 4500.0], [-1000.0, 4500.0]]
    p, v = nut("phong", ten="phòng tắm giả định", hinh=hinh), nut("vung_tran", hinh=hinh, tran_z=None)
    canh("tran_cua_phong", v, p)
    nut("tuong", hinh=[[-1200.0, -500.0], [-1000.0, -500.0], [-1000.0, 4500.0], [-1200.0, 4500.0]])
    khung = nut("khung", bo_mon="THOAT", goc=[0.0, 0.0])
    c = nut("can", ma="CAN-GIA-DINH")
    canh("doi_ve_goc", khung, c, doi=[1000.0, 300.0], goc_revit=None)
    pw = {"ten": "PW DN20", "he": "PW", "bo_mon": "CAP", "od_mm": 25, "am_nen": False, "tim": [{"id": "pw-1", "a": [590.0, 500.0], "b": [590.0, 1300.0], "z": None}, {"id": "pw-2", "a": [400.0, 3300.0], "b": [1500.0, 3300.0], "z": None}]}
    am = {"ten": "HW DN15", "he": "HW", "bo_mon": "CAP", "od_mm": 20, "am_nen": True, "tim": [{"id": "hw-1", "a": [600.0, 500.0], "b": [600.0, 1300.0], "z": None}]}
    return {"schema": "lp-spec-qltk/mat-bang", "schema_version": "1.0.0", "khoa_doc": "gia-dinh", "key": {"du_an": "GIA-DINH", "can": "CAN-GIA-DINH", "tang": 5}, "nodes": N, "edges": E,
            "khoang_ho": {"tang": 5, "thoat_dung_chung": not doi.get("khong_dien_hinh"), "thoat_nguon": "ca thử", "vat_lieu_gia_dinh": "pp", "tuyen": [pw, am], "vat_the": [],
                          "trung_lan": [{"a": "WP-0", "b": "PW DN20", "quang": [{"doan": [wp0[2], "pw-1"]}]}],
                          "giao_cat": [{"a": "WP-0", "b": "PW DN20", "p": [600.0, 3300.0], "doan": [wp0[0], "pw-2"], "chenh_tim_toi_thieu_mm": 83}]}}


THONG_SO = {
    "vat_lieu": {"WP": "PP", "SP": "PP"}, "level_quet_id": 11, "level_ong_id": 12, "z_quet_mm": 0,
    "kieu_ong": {"WP": 201, "SP": 201, "VP": 202}, "he_ong": {"WP": 301, "SP": 302, "VP": 303}, "od_truc": {"SP": 110, "VP": 90, "WP": 110, "RP": 110},
    "chan_loi": {"90": [28, 85]}, "phep_doi": {"goc_mm": [5000.0, 7000.0], "truc_x": [0.0, 1.0], "truc_y": [-1.0, 0.0]}}


def cao_do(tl, tran=2300.0):
    return {"nguon": "ca thử", "day_san_tren_z": 3000.0, "day_dam_z": [], "mat_tren_tran_z": tran, "dau_cho": {n["id"]: 3400.0 for n in tl["nodes"] if n.get("cua") == "lavabo"}}
