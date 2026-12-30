"""Đọc JSON mặt bằng cơ điện của một căn (lp-spec-qltk/mat-bang) thành đường ống vật lý từ nguồn về trục."""
import json
import math

HE_THOAT = ("WP", "SP", "VP", "RP")


def huong(a, b):
    n = math.dist(a, b)
    return ((b[0] - a[0]) / n, (b[1] - a[1]) / n) if n > 1e-6 else (0.0, 0.0)


def cham(u, v):
    return u[0] * v[0] + u[1] * v[1]


def goc(u, v):
    return math.degrees(math.acos(max(-1.0, min(1.0, cham(u, v)))))


def giao(a, b, c, d, no=1.0):
    """Điểm cắt hai đoạn trên mặt bằng, kể cả chạm đầu trong `no` mm; None nếu không cắt hoặc song song."""
    den = (b[0] - a[0]) * (d[1] - c[1]) - (b[1] - a[1]) * (d[0] - c[0])
    if abs(den) < 1e-6 * math.dist(a, b) * math.dist(c, d) or den == 0:
        return None
    t = ((c[0] - a[0]) * (d[1] - c[1]) - (c[1] - a[1]) * (d[0] - c[0])) / den
    u = ((c[0] - a[0]) * (b[1] - a[1]) - (c[1] - a[1]) * (b[0] - a[0])) / den
    et, eu = no / math.dist(a, b), no / math.dist(c, d)
    return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])) if -et <= t <= 1 + et and -eu <= u <= 1 + eu else None


def cach_doan(p, a, b):
    """(khoảng cách, tham số 0..1) từ điểm tới đoạn."""
    l2 = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2
    t = 0 if l2 == 0 else max(0, min(1, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / l2))
    return math.dist(p, (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))), t


def trong(p, hinh):
    v = False
    for (x1, y1), (x2, y2) in zip(hinh, hinh[1:] + hinh[:1]):
        if (y1 > p[1]) != (y2 > p[1]) and p[0] < (x2 - x1) * (p[1] - y1) / (y2 - y1) + x1:
            v = not v
    return v


class Doan:
    """Một đoạn CAD, hướng a → b là chiều chảy."""

    def __init__(self, n):
        self.id, self.he, self.tuyen = n["id"], n["he"], n["tuyen"]
        dao = n.get("huong_chay") == "b_toi_a"
        self.a, self.b = (tuple(n["b"]), tuple(n["a"])) if dao else (tuple(n["a"]), tuple(n["b"]))
        self.ro_huong = n.get("huong_chay") in ("a_toi_b", "b_toi_a")
        self.vai, self.net = n.get("vai"), n.get("net_ve")
        goi_y = n.get("dn_goi_y") or {}
        self.dn, self.dn_nguon = (n["dn_thiet_ke"], "nhãn") if n.get("dn_thiet_ke") else (goi_y.get("dn"), goi_y.get("nguon"))
        self.dich = n.get("ve_dau") or {}
        self.dai = math.dist(self.a, self.b)
        self.ke, self.truoc = None, []
        self.con = None      # chiều dài từ đầu b về trục đứng
        self.ong = None

    def l(self, p):
        """Chiều dài theo ống từ điểm p trên đoạn về trục đứng."""
        return self.con + math.dist(p, self.b)


class DuongOng:
    """Một ống liền: qua mỗi Y đi theo hai cổng thẳng hàng. Kết thúc ở trục, ở phễu, hoặc nhập vào ống khác."""

    def __init__(self, doan):
        self.doan, self.he, self.ten = doan, doan[0].he, None
        self.dau_loai, self.dau_nut = "ho", None      # thong_tac | bon_cau | lavabo | bon_tam | may_giat | pheu | te | ho
        self.cuoi_loai, self.cuoi_nut, self.nhap_vao = "ho", None, None
        for d in doan:
            d.ong = self

    @property
    def diem(self):
        """Các đỉnh sau khi bỏ điểm thẳng hàng."""
        p = [self.doan[0].a] + [d.b for d in self.doan]
        ra = [p[0]]
        for i in range(1, len(p) - 1):
            if math.dist(ra[-1], p[i]) > 0.5 and goc(huong(ra[-1], p[i]), huong(p[i], p[i + 1])) > 1.0:
                ra.append(p[i])
        return ra + [p[-1]]

    @property
    def dai(self):
        return sum(d.dai for d in self.doan)

    def tim(self, p):
        """(đoạn, khoảng cách) gần điểm p nhất."""
        return min(((d, cach_doan(p, d.a, d.b)[0]) for d in self.doan), key=lambda x: x[1])


class Mang:
    def __init__(self, tai_lieu):
        if not str(tai_lieu.get("schema", "")).startswith("lp-spec-qltk/mat-bang"):
            raise ValueError("không phải tài liệu lp-spec-qltk/mat-bang: %r" % tai_lieu.get("schema"))
        if str(tai_lieu.get("schema_version", "")).split(".")[0] != "1":
            raise ValueError("bộ lập kế hoạch chỉ đọc schema 1.x, tệp là %s" % tai_lieu.get("schema_version"))
        self.tl = tai_lieu
        self.nut = {n["id"]: n for n in tai_lieu["nodes"]}
        self.canh = {}
        for e in tai_lieu["edges"]:
            self.canh.setdefault(e["type"], []).append(e)
        self.doan = {n["id"]: Doan(n) for n in tai_lieu["nodes"] if n["type"] == "doan_tuyen" and n["he"] in HE_THOAT and n.get("bo_mon") == "THOAT"}
        self.truc = [n for n in tai_lieu["nodes"] if n["type"] == "truc_riser"]
        self.pheu = [n for n in tai_lieu["nodes"] if n["type"] == "pheu"]
        self.ghi_chu = []
        self._noi()
        self._chieu_dai()
        self._ghep()

    def cua(self, loai):
        return self.canh.get(loai, [])

    def _noi(self):
        for e in self.cua("chay_ve"):
            a, b = self.doan.get(e["from"]), self.doan.get(e["to"])
            if a and b:
                a.ke = b
                b.truoc.append(a)
        self.ra_pheu = {e["from"]: self.doan[e["to"]] for e in self.cua("pheu_do_ra") if e["to"] in self.doan}

    def _chieu_dai(self):
        def con(d, da=()):
            if d.con is not None:
                return d.con
            if d.id in da:
                raise ValueError("mạng chảy vòng tại %s" % d.id)
            if d.ke:
                c = con(d.ke, da + (d.id,))
                d.con = None if c is None else math.dist(d.b, d.ke.a) + d.ke.dai + c
            elif d.dich.get("loai") == "truc":
                d.con = math.dist(d.b, self.nut[d.dich["id"]]["xy"])
            elif d.dich.get("loai") == "pheu" and d.dich["id"] in self.ra_pheu:
                f, ra = self.nut[d.dich["id"]], self.ra_pheu[d.dich["id"]]
                c = con(ra, da + (d.id,))
                d.con = None if c is None else math.dist(d.b, f["xy"]) + math.dist(f["xy"], ra.a) + ra.dai + c
            return d.con
        for d in self.doan.values():
            con(d)

    def _ghep(self):
        """Ghép đoạn thành ống liền. Tại nút: đoạn vào thẳng hàng với đoạn ra là ống chạy, đoạn khác là nhánh."""
        tiep = {}                                      # đoạn ra -> đoạn vào cùng ống
        self.te = {}
        for d in self.doan.values():
            if not d.truoc:
                continue
            u = huong(d.a, d.b)
            thang = [t for t in d.truoc if cham(huong(t.a, t.b), u) > 0.99]
            if thang:
                tiep[d.id] = max(thang, key=lambda t: t.dai)
            elif len(d.truoc) == 1:
                tiep[d.id] = d.truoc[0]
            elif len(d.truoc) == 2 and cham(huong(d.truoc[0].a, d.truoc[0].b), huong(d.truoc[1].a, d.truoc[1].b)) < -0.99:
                self.te[d.id] = [t.id for t in d.truoc]                 # hai tay đối nhau: ống bắt đầu từ tê
            else:
                cung = [t for t in d.truoc if t.vai == d.vai] or d.truoc
                tiep[d.id] = max(cung, key=lambda t: t.dai)
                self.ghi_chu.append("nút (%.0f, %.0f) có %d đoạn vào, không đoạn nào thẳng hàng với đoạn ra" % (d.a[0], d.a[1], len(d.truoc)))
        noi_tiep = {t.id for t in tiep.values()}
        self.ong = []
        for d in self.doan.values():
            if d.id in noi_tiep:
                continue
            chuoi = [d]
            while chuoi[0].id in tiep:
                chuoi.insert(0, tiep[chuoi[0].id])
            self.ong.append(DuongOng(chuoi))
        for o in self.ong:
            self._hai_dau(o)
        self._dat_ten()

    def _hai_dau(self, o):
        d, c = o.doan[0], o.doan[-1]
        if d.id in self.te:
            o.dau_loai = "te"
        for e in self.cua("pheu_do_ra"):
            if e["to"] == d.id:
                o.dau_loai, o.dau_nut = "pheu", self.nut[e["from"]]
        for e in self.cua("dau_ong_noi_doan"):
            n = self.nut[e["from"]]
            if n["type"] == "dau_ong" and e["to"] in {x.id for x in o.doan} and math.dist(n["xy"], d.a) < 30:
                o.dau_loai, o.dau_nut = n.get("cua") or "chua_ro", n
        for e in self.cua("ky_hieu_tren_doan"):
            n = self.nut[e["from"]]
            if n.get("loai") == "thong_tac" and e["to"] == d.id and math.dist(n["xy"], d.a) < 60:
                o.dau_loai, o.dau_nut = "thong_tac", n
        if o.dau_loai == "ho" and o.he == "VP":
            for e in self.cua("thong_hoi_trich_tu"):
                if math.dist(self.nut[e["from"]]["xy"], d.a) < 60 and e["to"] in self.doan:
                    o.dau_loai, o.dau_nut = "trich", self.nut[e["from"]]
        if c.ke:
            o.cuoi_loai, o.nhap_vao = "ong", c.ke
        elif c.dich.get("loai") in ("truc", "pheu"):
            o.cuoi_loai, o.cuoi_nut = c.dich["loai"], self.nut[c.dich["id"]]

    def _dat_ten(self):
        """Giữ mã tuyến của bộ đọc. Hai ống trùng mã: ống có thông tắc hoặc về trục giữ mã, ống kia thêm mã nguồn."""
        nhom = {}
        for o in self.ong:
            nhom.setdefault(o.doan[-1].tuyen, []).append(o)
        for ma, ds in nhom.items():
            ds.sort(key=lambda o: (o.cuoi_loai != "truc", o.dau_loai != "thong_tac", -o.dai, o.doan[0].id))
            for i, o in enumerate(ds):
                if i == 0:
                    o.ten = ma
                    continue
                n = o.dau_nut or {}
                o.ten = "%s-%s" % (ma, n.get("ma") if isinstance(n.get("ma"), str) else "abcdefgh"[i])
        ten = [o.ten for o in self.ong]
        if len(ten) != len(set(ten)):
            for i, o in enumerate(sorted(self.ong, key=lambda o: o.doan[0].id)):
                if ten.count(o.ten) > 1:
                    o.ten += "-%d" % i

    # ── truy vấn ──
    def truc_cua(self, o):
        """Trục đứng mà ống này về tới, đi qua phễu và ống khác."""
        d, da = o.doan[-1], set()
        while d and d.id not in da:
            da.add(d.id)
            if d.ke:
                d = d.ke
            elif d.dich.get("loai") == "truc":
                return self.nut[d.dich["id"]]
            else:
                d = self.ra_pheu.get(d.dich.get("id"))
        return None

    def mat_phang(self, d):
        """Khoá mặt phẳng dốc của một đoạn: trục hoặc phễu mà nó đổ vào trước tiên."""
        while d.ke:
            d = d.ke
        return d.dich.get("id")

    def thiet_bi_giua(self, o):
        """Đầu ống thiết bị nằm giữa ống liền (vd bồn cầu đặt trên ống chính, phía trước thông tắc)."""
        ra, ids = [], {x.id for x in o.doan}
        for e in self.cua("dau_ong_noi_doan"):
            n = self.nut[e["from"]]
            if n["type"] == "dau_ong" and e["to"] in ids and n is not o.dau_nut and n not in ra:
                ra.append(n)
        return ra

    def diem_trich(self):
        """[(ký hiệu, đoạn thoát bị trích, ống VP)]."""
        ve = {e["from"]: self.doan[e["to"]] for e in self.cua("thong_hoi_ve") if e["to"] in self.doan}
        return [(self.nut[e["from"]], self.doan[e["to"]], ve[e["from"]].ong) for e in self.cua("thong_hoi_trich_tu")
                if e["to"] in self.doan and e["from"] in ve]

    def doi_khung(self, bo_mon="THOAT"):
        for e in self.cua("doi_ve_goc"):
            if self.nut[e["from"]].get("bo_mon") == bo_mon:
                return tuple(e["doi"])
        return None


def doc_tep(duong):
    with open(duong, encoding="utf-8") as f:
        return json.load(f)
