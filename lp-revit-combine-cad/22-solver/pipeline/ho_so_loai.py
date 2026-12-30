# -*- coding: utf-8 -*-
"""Hồ sơ loại (route.type_profile: học từ phần đã dựng trong model) → điền ElementId vào lệnh dựng, và bảo ôn mặc định từng hệ.

Chỉ dùng thứ model đang dùng. Một hệ có hơn một loại thì lấy loại dùng nhiều nhất và ghi `nhieu_loai` để người xem; hệ không có trong hồ sơ thì để thiếu, không đoán.
"""
import math

TEN_KHAC = {"HW": "HWS", "HWS": "HW", "SPK": "FP", "FP": "SPK", "EA": "TE", "CD": "CDP", "WP": "WW"}


class HoSo:
    def __init__(self, d, level=None):
        r = d.get("profile", d) if isinstance(d, dict) else d
        self.dong = {(p["system"], p["kind"], bool(p.get("round"))): p for p in r}
        self.level = level

    def tim(self, he, kind="pipe", tron=False):
        for h in (he, TEN_KHAC.get(he)):
            p = self.dong.get((h, kind, tron))
            if p:
                return p
        return None

    def id(self, p, o):
        return p[o][0]["id"] if p and p.get(o) else None

    def muc(self, p):
        return self.level or self.id(p, "levels")

    def bao_on(self, co):
        """Bề dày hay gặp nhất của từng hệ, bỏ qua hệ người dùng đã khai."""
        ra = {}
        for (he, kind, tron), p in self.dong.items():
            b = max(p["insulation_mm"].items(), key=lambda x: (x[1], float(x[0])))[0] if p.get("insulation_mm") else None
            for h in (he, {v: k for k, v in TEN_KHAC.items() if k in ("HW", "SPK")}.get(he)):
                if h and h not in co and b is not None and not tron:
                    ra[h] = float(b)
        return ra


def chon_dn(p, od):
    """Cỡ khai trong loại ống đang dùng gần đường kính ngoài nhất (ống PP khai DN75 cho OD 75, SP khai DN100 cho OD 110)."""
    if not p:
        return None
    co = [float(s[2:]) for s in p["sizes"] if s.startswith("DN")]
    g = min(co, key=lambda c: abs(c - od), default=None)
    return g if g is not None and abs(g - od) <= 0.12 * od else None


def dien(op, he, tham_so, thieu, hs):
    """Điền tại chỗ. Trả danh sách khoá còn thiếu và ghi chú."""
    if hs is None:
        return thieu, []
    gio = op.startswith("acmv.air")
    p = hs.tim(he, "duct" if gio else "pipe", bool(tham_so.get("round")))
    if p is None:
        return thieu, ["hồ sơ loại không có hệ " + he]
    co = {"system_type_id": hs.id(p, "system_types"), "system_id": hs.id(p, "system_types"), "pipe_type_id": hs.id(p, "types"), "duct_type_id": hs.id(p, "types"), "level_id": hs.muc(p), "template_pipe_id": p["sample_id"]}
    con, ghi = [], []
    for t in thieu:
        if co.get(t) is not None:
            tham_so[t] = co[t]
            if t in ("pipe_type_id", "duct_type_id") and len(p["types"]) > 1:
                ghi.append("hệ %s đang dùng %d loại, lấy loại nhiều nhất: %s" % (he, len(p["types"]), p["types"][0]["name"]))
        else:
            con.append(t)
    return con, ghi


class CoSan:
    """Kết quả route.unit_existing: trục đứng, đầu phun, thiết bị, đoạn ngang đã có trong khung căn (toạ độ cục bộ)."""

    def __init__(self, d):
        d = d or {}
        self.truc, self.dau, self.may, self.doan = d.get("risers", []), d.get("heads", []), d.get("equipment", []), d.get("runs", {})
        self.co = bool(d)

    def tru_gan(self, he, p, xa=150.0):
        """Trục đứng cùng hệ gần đầu mút p nhất, chạy quá cao độ đó về cả hai phía (ống thả xuống thiết bị có đỉnh đúng cao độ nhánh, không phải trục).
        Trục bị tê, nối cắt thành nhiều khúc cùng tim thì tính là một; trả khúc chứa cao độ p, hoặc khúc gần nhất."""
        r = [t for t in self.truc if t["kind"] == "pipe" and t["system"] in (he, TEN_KHAC.get(he)) and math.dist(p[:2], t["at_mm"]) <= xa]
        tot = None
        for t in r:
            cot = sorted((k for k in r if math.dist(k["at_mm"], t["at_mm"]) < 5), key=lambda k: k["z_mm"][0])
            lo, hi = t["z_mm"]
            for k in cot + cot[::-1]:
                if k["z_mm"][0] <= hi + 200 and k["z_mm"][1] >= lo - 200:      # hở giữa hai khúc là chỗ phụ kiện
                    lo, hi = min(lo, k["z_mm"][0]), max(hi, k["z_mm"][1])
            if lo + 20 <= p[2] <= hi - 20:
                k = (round(math.dist(p[:2], t["at_mm"])), max(t["z_mm"][0] - p[2], p[2] - t["z_mm"][1], 0), t["id"])
                tot = min(tot or k, k)
        return tot[2] if tot else None

    def te_vao_truc(self, he, nut, doan):
        bac = {}
        for d in doan:
            for m in (d["a"], d["b"]):
                bac[m] = bac.get(m, 0) + 1
        ra = [{"node": m, "host_id": self.tru_gan(he, p)} for m, p in nut.items() if bac.get(m) == 1]
        return [t for t in ra if t["host_id"]]

    def dau_phun(self, dau_mut, xa=300.0):
        """Đầu phun gần các đầu mút của mạng. Còn cổng hở thì dùng id; đã nối hết thì trả toạ độ cổng (đủ để lập kế hoạch, không dựng chồng)."""
        g = [h for h in self.dau if h["ports"] and any(math.dist(h["at_mm"][:2], q[:2]) <= xa for q in dau_mut)]
        ho = [h for h in g if any(not c["connected"] for c in h["ports"])]
        if ho:
            return {"head_ids": [h["id"] for h in ho]}
        return {"heads_mm": [{"id": str(h["id"]), "at_mm": h["ports"][0]["at_mm"], "dn": h["ports"][0]["size_mm"][0]} for h in g]} if g else {}

    def may_tai(self, hinh, no=250.0):
        x, y = [p[0] for p in hinh], [p[1] for p in hinh]
        m = [(math.dist(e["at_mm"][:2], ((min(x) + max(x)) / 2, (min(y) + max(y)) / 2)), i) for i, e in enumerate(self.may) if any(c["domain"] == "duct" for c in e["ports"]) and min(x) - no <= e["at_mm"][0] <= max(x) + no and min(y) - no <= e["at_mm"][1] <= max(y) + no]
        return self.may[min(m)[1]] if m else None

    def so_doan(self, he, kind="pipe"):
        return sum(self.doan.get("%s|%s" % (kind, h), 0) for h in {he, TEN_KHAC.get(he)} if h)
