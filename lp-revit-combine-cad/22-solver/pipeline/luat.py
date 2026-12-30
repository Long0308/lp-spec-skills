"""Bản offline của các công thức trong modules/drainage/DrainageRules.cs, đơn vị mm.

Nguồn chuẩn là DrainageRules.cs. Khi chạy trong Revit, kế hoạch gọi lệnh xem trước tương ứng;
bản này chỉ để lập kế hoạch khi chưa có Revit. `tu_kiem.py` so từng hàm với số trong selftest của
module, `doi_chieu_cs.py` biên dịch DrainageRules.cs trong bộ nhớ và so trên các ca ngẫu nhiên.
"""
import math

COS45 = math.sqrt(0.5)
DOC = 1.0                    # % (DesignSlopePercent)
HO_TREN = 50.0               # đỉnh ống tới đáy sàn hoặc đáy đà (SoffitTopClearanceMm, VentClearanceMm)
HO_TRAN = 80.0               # đáy ống tới mặt trên trần (CeilingBottomClearanceMm)
KHE_GIAO_CAT = 25.0          # khong-gian-va-ban-ve-top.md mục 3
NGUONG_VENT = 150.0          # 03.26 threshold_mm, không nới xuống dưới
KEP_VENT = 100.0             # VentDrainClampMm
MIN_L_TRUC = 200.0           # 03.21 min_l_mm theo thiết lập Riser
MIN_ONG = 4.8                # ShortestPipeSeenMm
BAY_CAO_THEM = 53.3          # TrapOutletAboveInletMm
SAI_GOC = 2.0                # FittingAngleToleranceDeg
THU_TU_TRUC = ("SP", "VP", "WP", "RP")

HE_CUA_VAI = {
    "lavabo_ve_pheu": "WP", "pheu_ve_ong_chinh": "WP", "pheu_tam_ve_ong_chinh": "WP", "pheu_ve_pheu": "WP",
    "bon_tam_ve_ong_chinh": "WP", "ong_chinh_wp": "WP", "ong_sp": "SP", "thong_hoi": "VP", "nuoc_mua": "RP",
}


class LoiLuat(ValueError):
    def __init__(self, ma, chu, lua_chon=None):
        super().__init__(chu)
        self.ma, self.lua_chon = ma, lua_chon or []


# ── cao độ ──────────────────────────────────────────────────────────────────────────────
def cao_do_thong_hoi(day_san, day_da, od, ho_san=HO_TREN, ho_da=HO_TREN):
    """VentElevationFrom: V01 căn không đà, V02 căn có đà. day_da = [] nghĩa là đã đọc và không có đà."""
    if od <= 0:
        raise LoiLuat("bad_argument", "đường kính ngoài phải > 0")
    if day_da:
        luat, khong_che, ho = "V02", min(min(day_da), day_san), ho_da
    else:
        luat, khong_che, ho = "V01", day_san, ho_san
    dinh = khong_che - ho
    return {"luat": luat, "khong_che": khong_che, "dinh": dinh, "tim": dinh - od / 2, "day": dinh - od}


def khoang_tran(khong_che, tran, od, dai, doc=DOC, ho_tren=HO_TREN, ho_tran=HO_TRAN):
    """CeilingZone: đầu xa cao nhất có thể, dốc về trục, đáy ống ở đầu trục cách trần ≥ ho_tran."""
    them = dai * doc / 100
    xa = khong_che - ho_tren - od / 2
    truc = xa - them
    day = truc - od / 2
    return {"cao_them": them, "tim_dau_xa": xa, "tim_dau_truc": truc, "day_dau_truc": day,
            "can": ho_tren + od + them + ho_tran, "co": khong_che - tran, "lot": day - tran >= ho_tran - 1e-9}


def tang_phuc_vu(he, tang_tran):
    return tang_tran + 1 if he in ("WP", "SP", "VP") else tang_tran


def chenh_tim(od1, od2, khe=KHE_GIAO_CAT, bao_on=0.0):
    return od1 / 2 + od2 / 2 + khe + bao_on


# ── cỡ theo vật liệu ────────────────────────────────────────────────────────────────────
def so_dn(chu):
    chu = str(chu or "").upper()
    i = chu.find("DN")
    so = ""
    for k in chu[i + 2:] if i >= 0 else "":
        if not k.isdigit():
            break
        so += k
    return float(so) if so else None


def tra_co(bang, vai, vat_lieu, dn=None):
    """LookupSize. Trả {dn, od, vat_lieu}; od=None nghĩa là phải đọc từ PipeType."""
    he = HE_CUA_VAI.get(vai)
    if he is None:
        raise LoiLuat("bad_role", "vai '%s' không có trong bảng vai" % vai)
    vl = (vat_lieu or "").strip().upper()
    if vl not in ("", "PP", "UPVC"):
        raise LoiLuat("bad_material", "vật liệu '%s' không hợp lệ" % vat_lieu, ["PP", "uPVC"])
    luon_upvc = he in ("VP", "RP")
    if luon_upvc and vl == "PP":
        raise LoiLuat("bad_material", "hệ %s luôn là uPVC" % he, ["uPVC"])
    if not luon_upvc and not vl:
        raise LoiLuat("material_required", "hệ %s chưa chọn vật liệu: PP hoặc uPVC" % he, ["PP", "uPVC"])
    dong = next((d for d in bang if d["role"] == vai), None)
    dn = dn if dn is not None else (so_dn(dong["design_dn"]) if dong else None)
    if luon_upvc or vl == "UPVC":
        if dn is None:
            raise LoiLuat("design_dn_required", "uPVC giữ DN thiết kế: thiếu DN của vai '%s'" % vai)
        khop = luon_upvc and dong and abs(so_dn(dong["design_dn"]) - dn) < 0.5
        return {"dn": dn, "od": float(dong["od_mm"]) if khop else None, "vat_lieu": "uPVC"}
    if dong is None or abs(so_dn(dong["design_dn"]) - dn) > 0.5:
        raise LoiLuat("size_not_in_table", "bảng cỡ PP không có dòng cho vai '%s' DN%g" % (vai, dn or 0))
    return {"dn": so_dn(dong["dn_pp"]), "od": float(dong["od_mm"]), "vat_lieu": "PP"}


def chan_loi(od, vat_lieu="PP", them=None):
    """(ngắn, dài) của lơi 45°, hoặc None khi chưa có số đo. `them` là số người dùng đo: {"90": [ngắn, dài]}."""
    if them and str(int(od)) in them:
        return tuple(them[str(int(od))])
    if vat_lieu == "PP":
        for moc, chan in ((50, (17.0, 65.0)), (75, (22.0, 75.0)), (110, (33.0, 96.0))):
            if abs(od - moc) <= 1:
                return chan
    return None


# ── chi tiết ────────────────────────────────────────────────────────────────────────────
def _don_vi(dx, dy):
    n = math.hypot(dx, dy)
    if n < 0.5e-6:
        raise LoiLuat("bad_argument", "hướng phải khác 0")
    return dx / n, dy / n


def tha_hai_loi(dinh, huong, tong_ha, xien, ngang, doc, chan, min_ong=MIN_ONG):
    """LavaboDrop: ống đứng, lơi 45°, ống xiên, lơi 45° − góc dốc, ống ngang."""
    loi = []
    if chan is None:
        return {"loi": ["chưa có chân lơi cho cỡ ống này"]}
    ux, uy = _don_vi(*huong)
    h = (xien + chan[0] + chan[1]) * COS45
    dung = tong_ha - h
    b1 = (dinh[0], dinh[1], dinh[2] - dung)
    b2 = (dinh[0] + ux * h, dinh[1] + uy * h, b1[2] - h)
    cuoi = (b2[0] + ux * ngang, b2[1] + uy * ngang, b2[2] - ngang * doc / 100)
    ong_dung, ong_ngang = dung - chan[1], ngang - chan[0]
    if doc <= 0:
        loi.append("ống ngang phải dốc về trục")
    if xien < min_ong:
        loi.append("ống xiên ngắn hơn %.1f" % min_ong)
    if ong_dung < min_ong:
        loi.append("tổng hạ %.1f không đủ, cần ≥ %.1f" % (tong_ha, h + chan[1] + min_ong))
    if ong_ngang < min_ong:
        loi.append("ống ngang còn %.1f, cần ngang ≥ %.1f" % (ong_ngang, chan[0] + min_ong))
    return {"loi_1": b1, "loi_2": b2, "cuoi": cuoi, "lech": h, "ong_dung": ong_dung, "ong_ngang": ong_ngang,
            "ha_toi_thieu": h + chan[1] + min_ong, "goc_loi_2": 45 - math.degrees(math.atan(doc / 100)), "loi": loi}


def thong_tac(a, b, chan, min_ong=MIN_ONG):
    """Cleanout: lơi ở đầu cao, miệng ngẩng đúng 45°."""
    if chan is None:
        return {"loi": ["chưa có chân lơi cho cỡ ống này"]}
    if abs(a[2] - b[2]) <= 0.5:
        return {"loi": ["ống chính phẳng"]}
    cao, thap = (a, b) if a[2] > b[2] else (b, a)
    ux, uy = _don_vi(cao[0] - thap[0], cao[1] - thap[1])
    con = math.dist(cao, thap) - chan[1]
    return {"tam": cao, "mat_bit": tuple(cao[i] + (ux, uy, 1)[i] * COS45 * chan[0] for i in range(3)), "ong_con": con,
            "loi": [] if con >= min_ong else ["ống chính còn %.1f sau khi trừ chân lơi" % con]}


def y_tam_giac(m0, m1, b0, b1):
    """WyeIsosceles (03.25): ep = đầu thấp của nhánh, Y đặt hạ lưu chân vuông góc một đoạn D."""
    dai = math.dist(m0, m1)
    if abs(m0[2] - m1[2]) < 1e-9:
        return {"loi": ["ống chính phẳng"]}
    u = [(m1[i] - m0[i]) / dai for i in range(3)]
    chieu = 1 if m1[2] < m0[2] else -1
    ep, xa = (b0, b1) if b0[2] <= b1[2] else (b1, b0)
    t = sum((ep[i] - m0[i]) * u[i] for i in range(3))
    hc = [m0[i] + u[i] * t for i in range(3)]
    d = math.dist(ep, hc)
    if d < 1:
        return {"loi": ["đầu thấp của nhánh nằm trên tim ống chính"]}
    td = t + chieu * d
    y = tuple(m0[i] + u[i] * td for i in range(3))
    loi = [] if 5 <= td <= dai - 5 else ["điểm đặt Y (%.0f) ngoài ống chính dài %.0f" % (td, dai)]
    v1, v2 = [xa[i] - ep[i] for i in range(3)], [y[i] - ep[i] for i in range(3)]
    cos = sum(p * q for p, q in zip(v1, v2)) / (math.hypot(*v1) * math.hypot(*v2))
    goc = 180 - math.degrees(math.acos(max(-1.0, min(1.0, cos))))
    return {"ep": ep, "y": y, "d": d, "goc_co": goc, "loi": loi}


def noi_truc(truc, b0, b1):
    """RiserTap (03.21): P1 đầu thấp của nhánh, Y trên trục thấp hơn P1 đúng L."""
    p1, xa = (b0, b1) if b0[2] <= b1[2] else (b1, b0)
    l = math.hypot(p1[0] - truc[0], p1[1] - truc[1])
    ux, uy = _don_vi(b1[0] - b0[0], b1[1] - b0[1])
    lech = abs((truc[0] - b0[0]) * uy - (truc[1] - b0[1]) * ux)
    return {"l": l, "p3": (truc[0], truc[1], p1[2] - l), "lech_tam": lech,
            "loi": [] if l >= MIN_L_TRUC else ["L %.1f < %.0f" % (l, MIN_L_TRUC)]}


def noi_vent(m0, m1, v0, v1, nguong=NGUONG_VENT):
    """VentConnectClassify (03.26), chỉ ca Y2: tê trên lưng ống thoát, ống đứng đi lên, co vào ống thông hơi."""
    f = _don_vi(m1[0] - m0[0], m1[1] - m0[1])
    v = _don_vi(v1[0] - v0[0], v1[1] - v0[1])
    if abs(f[0] * v[0] + f[1] * v[1]) > 0.95:
        return {"loi": ["ống thông hơi song song ống thoát"]}

    def cach(p):
        return abs((p[0] - m0[0]) * f[1] - (p[1] - m0[1]) * f[0])
    ep, xa = (v0, v1) if cach(v0) <= cach(v1) else (v1, v0)
    v = _don_vi(ep[0] - xa[0], ep[1] - xa[1])
    det = v[0] * -f[1] + f[0] * v[1]
    t = (-(m0[0] - ep[0]) * f[1] + f[0] * (m0[1] - ep[1])) / det
    hc = (ep[0] + v[0] * t, ep[1] + v[1] * t, ep[2])
    dai_xy = math.hypot(m1[0] - m0[0], m1[1] - m0[1])
    s = ((hc[0] - m0[0]) * f[0] + (hc[1] - m0[1]) * f[1]) / dai_xy
    te = tuple(m0[i] + (m1[i] - m0[i]) * s for i in range(3))
    lm = math.dist(m0, m1)
    kc, ha, vi_tri = math.dist(hc, ep), hc[2] - te[2], s * lm
    loi = []
    if vi_tri < KEP_VENT or vi_tri > lm - KEP_VENT:
        loi.append("tê ở %.0f dọc ống dài %.0f, phải cách hai đầu ≥ %.0f" % (vi_tri, lm, KEP_VENT))
    if kc < nguong:
        loi.append("đầu ống thông hơi cách ống thoát %.1f < %.0f" % (kc, nguong))
    if abs(ha) < nguong:
        loi.append("chênh cao %.1f < %.0f" % (ha, nguong))
    if ha <= 0:
        loi.append("ống thông hơi không nằm trên ống thoát")
    return {"hc": hc, "te": te, "kc": kc, "ha": ha, "loi": loi}


def pheu_do_pheu(tu, nhan_xy, mieng_bay_z, dinh_z, doc, y_duoi, y_tren, y_nhanh, od_nhanh, od_bay=75.0, chan_dai_bay=75.0, min_ong=MIN_ONG):
    """FunnelToFunnel (03.44): nhánh nhập ngang vào ống đứng của phễu nhận, phía trên bẫy."""
    dai = math.dist(tu[:2], nhan_xy)
    z = tu[2] - dai * doc / 100
    thap, cao = mieng_bay_z + y_duoi + min_ong, dinh_z - y_tren - min_ong
    nuoc = mieng_bay_z + BAY_CAO_THEM + chan_dai_bay * COS45 - od_bay / 2      # đáy trong ống SAU bẫy, không phải ống nhánh
    loi = []
    if z < thap:
        loi.append("nhập ở %.1f, cần ≥ %.1f" % (z, thap))
    if z > cao:
        loi.append("nhập ở %.1f, cần ≤ %.1f" % (z, cao))
    if dai < y_nhanh + min_ong:
        loi.append("hai phễu cách nhau %.1f, cần ≥ %.1f" % (dai, y_nhanh + min_ong))
    return {"z": z, "thap": thap, "cao": cao, "nuoc_dong": nuoc, "dong_nguoc": z - od_nhanh / 2 < nuoc, "loi": loi}


def cong_vao_bay(z_ong_ra, chan_dai=75.0):
    """Cao độ cổng vào của bẫy P OD75 theo tim ống ngang sau bẫy (hai số của FunnelToFunnel). Thân bẫy còn thấp hơn, chưa có số đo."""
    return z_ong_ra - BAY_CAO_THEM - chan_dai * COS45


# Y nhánh ngang trên ống đứng PP: (OD đứng, OD nhánh) -> chân dưới, chân trên, chân nhánh (SamplePpWyeOnVertical)
Y_DUNG_PP = {(75, 75): (95.0, 49.0, 49.0), (75, 50): (82.0, 35.0, 45.0)}


def vent_len_truc(truc, e, z_tang_tren, nang=1200.0):
    """VentToRiser (03.24): ống đứng lên Level kế trên + nâng, Y 135° cao hơn đúng H."""
    h = math.hypot(e[0] - truc[0], e[1] - truc[1])
    dinh = z_tang_tren + nang
    return {"h": h, "dinh": dinh, "z_y": dinh + h}
