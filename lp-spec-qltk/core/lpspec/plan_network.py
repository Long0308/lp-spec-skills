# -*- coding: utf-8 -*-
"""Mạng tuyến của một mặt bằng cơ điện: nối nét thành mạng qua ký hiệu, tìm trục đứng, suy hướng chảy, vai của từng đoạn, cỡ ống.

Quy ước đọc từ bản vẽ (mọi khoảng cách nằm ở `nguong` của hồ sơ):
  - ống ĐỔ VÀO phễu chạm tâm lưới; ống RA của phễu có bẫy bắt đầu ở đuôi bẫy. Giữa hai chỗ đó là liên kết MỘT CHIỀU, nên hướng chảy không đi ngược qua bẫy;
  - ký hiệu ngắt nét: ống chui dưới ống khác, nối tiếp tới đầu hở hoặc tâm phễu nằm đúng hướng kéo dài, KHÔNG phải tới nút gần nhất;
  - trục đứng là đầu ống đứng thành cụm với các hệ khác; đầu ống lẻ là của thiết bị.
  - đoạn ống khuất dưới ký hiệu ngắt nét không có nét vẽ nhưng là ống thật: thành một đoạn mang cờ `suy`, để vào chiều dài, trùng làn và giao cắt như đoạn khác.
Không có chỗ nào điền cỡ thay bản vẽ: `dn_thiet_ke` chỉ có khi một nhãn gắn vào đúng đoạn, còn lại là `dn_goi_y` kèm nguồn.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict, deque

from .plan_source import gap_to_box
from .plan_symbols import angle, seg_dist, turn


class Net:
    def __init__(self, lines: list, symbols: list, prof: dict):
        self.lines, self.sym, self.prof, self.T = lines, symbols, prof, prof["nguong"]
        self.xy, self.he, self.at = [], [], defaultdict(list)          # nút: toạ độ, hệ, [(loại, chỉ số ký hiệu)]
        self.pieces, self.links = [], []
        self.hub, self.notes = {}, []
        self._hubs()
        self._cut()
        self._join()

    # -------------------------------------------------- dựng
    def node(self, p, he: str, tol: float | None = None, make: bool = True):
        tol = self.T["nut_mm"] if tol is None else tol
        best = min(((math.dist(p, q), i) for i, q in enumerate(self.xy) if self.he[i] == he and abs(p[0] - q[0]) <= tol and abs(p[1] - q[1]) <= tol), default=(1e18, -1))
        if best[0] <= tol:
            return best[1]
        if not make:
            return None
        self.xy.append((p[0], p[1]))
        self.he.append(he)
        return len(self.xy) - 1

    def _hubs(self):
        ends = [(q, ln["he"]) for ln in self.lines for q in (ln["a"], ln["b"])]
        drains = self.prof["mang"]["he_vao_pheu"]
        for i, s in enumerate(self.sym):
            if s["loai"] == "dau_ong" and s["he"]:
                self.hub[i] = self.node(s["xy"], s["he"], 1.0)
            elif s["loai"] == "pheu" and drains:
                near = min(((math.dist(q, s["xy"]), drains.index(h)) for q, h in ends if h in drains), default=(1e18, 0))
                s["he"] = drains[near[1]] if near[0] <= 300 else drains[0]
                self.hub[i] = self.node(s["xy"], s["he"], 1.0)
            else:
                continue
            self.at[self.hub[i]].append((s["loai"], i))

    def _cut(self):
        tol = self.T["nut_mm"]
        for n, ln in enumerate(self.lines):
            size, at = math.dist(ln["a"], ln["b"]), {0.0, 1.0}
            touch = [q for m, o in enumerate(self.lines) if m != n and o["he"] == ln["he"] for q in (o["a"], o["b"])]
            touch = [(q, tol) for q in touch] + [(self.xy[h], self.sym[i]["ban_kinh"] / 2 if self.sym[i]["loai"] == "dau_ong" else tol) for i, h in self.hub.items() if self.he[h] == ln["he"]]
            for q, reach in touch:
                d, t, _ = seg_dist(q, ln["a"], ln["b"])
                if d <= reach and tol < t * size < size - tol:
                    at.add(round(t, 6))
            at = sorted(at)
            P = lambda t: (ln["a"][0] + (ln["b"][0] - ln["a"][0]) * t, ln["a"][1] + (ln["b"][1] - ln["a"][1]) * t)
            for t0, t1 in zip(at, at[1:]):
                if (t1 - t0) * size < tol:
                    continue
                a, b = P(t0), P(t1)
                u, v = self.node(a, ln["he"]), self.node(b, ln["he"])
                if u != v:
                    self.pieces.append({"line": n, "he": ln["he"], "a": a, "b": b, "u": u, "v": v, "dai": math.dist(a, b)})

    def link(self, u: int, v: int, why: str, one_way: bool = False, sure: str = "do"):
        """Nối hai nút không có nét vẽ ở giữa. `one_way`: nước chỉ đi u → v."""
        if u != v:
            self.links.append({"u": u, "v": v, "vi": why, "mot_chieu": one_way, "dai": math.dist(self.xy[u], self.xy[v]), "do_chac": sure})

    def degree(self) -> Counter:
        c = Counter()
        for e in (*self.pieces, *self.links):
            c[e["u"]] += 1
            c[e["v"]] += 1
        return c

    def _join(self):
        T, ends = self.T, {n for p in self.pieces for n in (p["u"], p["v"])}
        for i, s in enumerate(self.sym):
            if s["loai"] == "dau_ong" and i in self.hub:
                for n in ends:
                    if n != self.hub[i] and self.he[n] == s["he"] and math.dist(self.xy[n], s["xy"]) <= s["ban_kinh"] + T["dau_ong_mm"]:
                        self.link(n, self.hub[i], "ống chạm ký hiệu đầu ống đứng")
            elif s["loai"] == "pheu" and i in self.hub:
                h, s["ong_vao"], s["ong_ra"] = self.hub[i], 0, 0
                for n in ends:
                    if self.he[n] != s["he"]:
                        continue
                    d = math.dist(self.xy[n], s["xy"])
                    if n == h or d <= T["tam_pheu_mm"]:
                        s["ong_vao"] += 1
                        self.link(n, h, "ống chạm tâm lưới phễu")
                    elif s["co_bay"] and math.dist(self.xy[n], s["bay"]) <= T["duoi_bay_mm"]:
                        s["ong_ra"] += 1
                        self.link(h, n, "qua bẫy của phễu", one_way=True)
            elif s["loai"] == "thong_hoi":
                vents = set(self.prof["mang"]["he_thong_hoi"])
                near = [n for n in ends if self.he[n] in vents and math.dist(self.xy[n], s["xy"]) <= s["ban_kinh"] + T["nut_mm"]]
                for n in near[1:]:
                    self.link(near[0], n, "vòng tròn điểm trích thông hơi")
                if near:
                    self.at[near[0]].append(("thong_hoi", i))
                host = min(((seg_dist(s["xy"], p["a"], p["b"])[0], k) for k, p in enumerate(self.pieces) if p["he"] not in vents), default=(1e18, -1))
                vent = min(((seg_dist(s["xy"], p["a"], p["b"])[0], k) for k, p in enumerate(self.pieces) if p["he"] in vents), default=(1e18, -1))
                s["trich_tu"] = host[1] if host[0] <= T["nut_mm"] else None
                s["ong_hoi"] = vent[1] if vent[0] <= s["ban_kinh"] + T["nut_mm"] else None
            elif s["loai"] == "thong_tac":
                near = min(((math.dist(self.xy[n], s["xy"]), n) for n in ends), default=(1e18, -1))
                if near[0] <= T["thong_tac_mm"]:
                    s["he_ong"] = self.he[near[1]]
                    self.at[near[1]].append(("thong_tac", i))
                else:
                    s["he_ong"] = ""
        for i, s in enumerate(self.sym):
            if s["loai"] == "ngat_net":
                self._break(i, s)
        if T.get("khe_thang_mm"):
            free = self.free_ends()
            for a in free:
                b = self._ahead(a, free, T["khe_thang_mm"], T["nut_mm"])
                if b is not None and a < b and self._ahead(b, free, T["khe_thang_mm"], T["nut_mm"]) == a:
                    self.hidden(a, b, "khe thẳng hàng giữa hai đầu ống")

    def hidden(self, u: int, v: int, why: str) -> int:
        """Đoạn ống không có nét vẽ, suy từ hai đầu thẳng hàng. Mượn lớp, bộ môn của nét liền trước nó."""
        base = next(p["line"] for p in self.pieces if u in (p["u"], p["v"]))
        self.pieces.append({"line": base, "he": self.he[u], "a": self.xy[u], "b": self.xy[v], "u": u, "v": v, "dai": math.dist(self.xy[u], self.xy[v]), "suy": why})
        return len(self.pieces) - 1

    def free_ends(self) -> list:
        deg = self.degree()
        return [n for n in range(len(self.xy)) if deg[n] == 1 and not self.at[n]]

    def _out(self, n: int) -> tuple | None:
        """Vectơ đơn vị đi RA khỏi ống tại đầu hở n."""
        p = next((p for p in self.pieces if n in (p["u"], p["v"])), None)
        if p is None:
            return None
        far, here = (p["b"], p["a"]) if p["u"] == n else (p["a"], p["b"])
        d = math.dist(far, here)
        return ((here[0] - far[0]) / d, (here[1] - far[1]) / d)

    def _ahead(self, n: int, targets: list, limit: float, side: float) -> int | None:
        u, here = self._out(n), self.xy[n]
        if u is None:
            return None
        best = None
        for m in targets:
            if m == n or self.he[m] != self.he[n]:
                continue
            w = (self.xy[m][0] - here[0], self.xy[m][1] - here[1])
            ahead, off = w[0] * u[0] + w[1] * u[1], abs(w[1] * u[0] - w[0] * u[1])
            if 0 < ahead <= limit and off <= side and (best is None or ahead < best[0]):
                best = (ahead, m)
        return best[1] if best else None

    def _break(self, i: int, s: dict):
        T, free = self.T, self.free_ends()
        s["doan_suy"] = None
        near = min(((math.dist(self.xy[n], s["xy"]), n) for n in free if self.he[n] == s["he"]), default=(1e18, -1))
        s["noi"] = False
        if near[0] > T["ngat_net_gan_mm"]:
            self.notes.append({"ma": "ngat_net", "chu": f"ký hiệu ngắt nét tại ({s['xy'][0]:.0f}, {s['xy'][1]:.0f}) không có đầu ống hở nào sát bên"})
            return
        goals = free + [h for k, h in self.hub.items() if self.sym[k]["loai"] in ("pheu", "dau_ong")]
        m = self._ahead(near[1], goals, T["ngat_net_xa_mm"], T["ngat_net_lech_mm"])
        if m is None:
            self.notes.append({"ma": "ngat_net", "chu": f"ống ngắt tại ({s['xy'][0]:.0f}, {s['xy'][1]:.0f}) kéo dài {T['ngat_net_xa_mm']:.0f} mm không gặp đầu hở hay phễu nào"})
            return
        s["doan_suy"] = self.hidden(near[1], m, "ống khuất dưới ký hiệu ngắt nét, nối thẳng hướng")
        s.update(noi=True, noi_toi=self.xy[m], noi_mm=round(math.dist(self.xy[near[1]], self.xy[m]), 1))
        self.at[near[1]].append(("ngat_net", i))

    # -------------------------------------------------- mạng con, trục, hướng
    def solve(self, arrows: list, fixtures: list):
        self.arrows, self.fix = arrows, fixtures
        self._components()
        self._risers()
        self._flow()
        self._devices()
        self._sources()
        self._main()
        self._roles()
        self._number()
        for i, s in enumerate(self.sym):                                # mỗi phễu không theo ống về được trục một cảnh báo riêng
            if s["loai"] == "pheu" and self.root_of.get(self.comp[self.hub[i]], ("",))[0] != "truc":
                self.notes.append({"ma": "pheu_khong_ve_truc", "chu": f"phễu {s['kieu']} tại ({s['xy'][0]:.0f}, {s['xy'][1]:.0f}) không theo ống về được trục đứng nào trong căn", "ky_hieu": i})

    def _components(self):
        up = list(range(len(self.xy)))

        def root(i):
            while up[i] != i:
                up[i] = up[up[i]]
                i = up[i]
            return i
        for e in (*self.pieces, *self.links):
            up[root(e["u"])] = root(e["v"])
        self.comp = [root(i) for i in range(len(self.xy))]
        self.touch = defaultdict(list)
        for kind, bag in (("p", self.pieces), ("l", self.links)):
            for k, e in enumerate(bag):
                self.touch[e["u"]].append((kind, k))
                self.touch[e["v"]].append((kind, k))
        self.arrow_at = []                                             # mũi tên -> đoạn gần nhất
        for a in self.arrows:
            best = min(((seg_dist(a["xy"], p["a"], p["b"])[0], k) for k, p in enumerate(self.pieces)), default=(1e18, -1))
            self.arrow_at.append(best[1] if best[0] <= self.T["mui_ten_mm"] else None)

    def upstream(self, start: int) -> dict:
        """{nút: (nút xuôi dòng, (loại, chỉ số))} đi ngược dòng từ `start`; liên kết một chiều chỉ đi được từ đầu ra về đầu vào."""
        par, q = {start: None}, deque([start])
        while q:
            n = q.popleft()
            for kind, k in self.touch[n]:
                e = (self.pieces if kind == "p" else self.links)[k]
                m = e["v"] if e["u"] == n else e["u"]
                if m in par or (kind == "l" and e["mot_chieu"] and n != e["v"]):
                    continue
                par[m] = (n, (kind, k))
                q.append(m)
        return par

    def score(self, par: dict) -> tuple:
        """(mũi tên thuận, mũi tên ngược, tổng dài đi được) khi nước chảy theo `par`."""
        way = {k: (m, x[0]) for m, x in par.items() if x and x[1][0] == "p" for k in [x[1][1]]}
        ok = bad = 0
        for a, k in zip(self.arrows, self.arrow_at):
            if k in way:
                m, n = way[k]
                d = (self.xy[n][0] - self.xy[m][0], self.xy[n][1] - self.xy[m][1])
                c = (d[0] * a["huong"][0] + d[1] * a["huong"][1]) / (math.hypot(*d) or 1.0)
                ok += c > 0.7
                bad += c < -0.7
        return ok, bad, sum(self.pieces[k]["dai"] for k in way)

    def _risers(self):
        T, heads = self.T, [i for i, s in enumerate(self.sym) if s["loai"] == "dau_ong" and i in self.hub]
        shaft, self.riser = {}, {}
        for i in heads:
            near = [j for j in heads if math.dist(self.sym[i]["xy"], self.sym[j]["xy"]) <= T["cum_truc_mm"]]
            kinds = sorted({self.sym[j]["he"] for j in near})
            ok, bad, m = self.score(self.upstream(self.hub[i]))
            pick = len(kinds) >= T["cum_truc_so_he"]
            why = [f"cụm {len(kinds)} hệ {'/'.join(kinds)} trong {T['cum_truc_mm']:.0f} mm" + ("" if pick else f": chưa đủ {T['cum_truc_so_he']} hệ"),
                   f"đi ngược dòng từ đây được {m / 1000:.2f} m ống", f"mũi tên trên bản vẽ: {ok} thuận, {bad} ngược"]
            if self.sym[i].get("co_hatch"):
                why.append("vòng tròn có HATCH: ống đứng")
            self.riser[i] = {"chon": pick, "ly_do": why, "do_chac": "do" if pick else "", "mui_ten": (ok, bad), "dai": m}
            if pick:
                shaft[i] = near
        lone = {self.sym[i]["he"] for i in heads} - {self.sym[i]["he"] for i in shaft}
        for he in sorted(lone):                                         # hệ không có cụm nào: lấy đầu ống mà mũi tên chỉ về, xa thiết bị; chỉ là suy đoán
            best = max((i for i in heads if self.sym[i]["he"] == he), key=lambda i: (self.riser[i]["mui_ten"][0] - self.riser[i]["mui_ten"][1], self.riser[i]["dai"]))
            r = self.riser[best]
            if r["mui_ten"][0] > r["mui_ten"][1] and not any(he in f["he"] and gap_to_box(f["bb"], self.sym[best]["xy"]) <= T["thiet_bi_mm"] for f in self.fix):
                r.update(chon=True, do_chac="suy")
                r["ly_do"].append("không có cụm trục: chọn đầu ống mà mũi tên chỉ về")
                shaft[best] = [best]
        self.shaft_of, n = {}, 0                                        # số cụm trục: các trục chọn đứng gần nhau là một cụm
        for i in sorted(shaft, key=lambda i: (self.sym[i]["xy"][0], self.sym[i]["xy"][1])):
            if i in self.shaft_of:
                continue
            n, q = n + 1, deque([i])
            while q:
                j = q.popleft()
                if j not in self.shaft_of:
                    self.shaft_of[j] = n
                    q.extend(k for k in shaft.get(j, []) if k in shaft)

    def _flow(self):
        self.par, self.root_of, self.exit = {}, {}, {}
        by = defaultdict(list)
        for i in self.shaft_of:
            by[self.comp[self.hub[i]]].append(i)
        parts = defaultdict(list)
        for k, p in enumerate(self.pieces):
            parts[self.comp[p["u"]]].append(k)
        for c in parts:
            if by.get(c):
                best = max(by[c], key=lambda i: (self.riser[i]["mui_ten"][0] - self.riser[i]["mui_ten"][1], self.riser[i]["dai"]))
                if len(by[c]) > 1:
                    self.notes.append({"ma": "nhieu_truc", "chu": f"một mạng {self.sym[best]['he']} chạm {len(by[c])} trục đứng: chọn trục hợp mũi tên nhất"})
                start, self.root_of[c] = self.hub[best], ("truc", best)
            else:                                                       # không về trục nào: tìm đầu ra theo mũi tên
                cand = [(*self.score(self.upstream(n)), n) for n in self.free_ends() if self.comp[n] == c]
                cand = [x for x in cand if x[0] > x[1]]
                if not cand:                                            # phễu có bẫy mà bản vẽ không vẽ ống ra: nước dừng ở phễu
                    dry = [i for i, s in enumerate(self.sym) if s["loai"] == "pheu" and s["co_bay"] and not s.get("ong_ra") and i in self.hub and self.comp[self.hub[i]] == c]
                    if dry:
                        self.root_of[c] = ("pheu_cut", dry[0])
                        self.notes.append({"ma": "pheu_cut", "chu": f"phễu có bẫy tại ({self.sym[dry[0]]['xy'][0]:.0f}, {self.sym[dry[0]]['xy'][1]:.0f}) không có ống ra trên bản vẽ"})
                        self.par.update(self.upstream(self.hub[dry[0]]))
                    continue
                start = max(cand, key=lambda x: (x[0] - x[1], x[2]))[3]
                self.root_of[c], self.exit[c] = ("ra_ngoai", start), start
            self.par.update(self.upstream(start))
        self.way = {x[1][1]: (m, x[0]) for m, x in self.par.items() if x and x[1][0] == "p"}
        self.arrow_ok, self.arrow_bad = 0, []
        for a, k in zip(self.arrows, self.arrow_at):
            if k is None or k not in self.way:
                continue
            m, n = self.way[k]
            d = (self.xy[n][0] - self.xy[m][0], self.xy[n][1] - self.xy[m][1])
            c = (d[0] * a["huong"][0] + d[1] * a["huong"][1]) / (math.hypot(*d) or 1.0)
            if c > 0.7:
                self.arrow_ok += 1
            elif c < -0.7:
                self.arrow_bad.append(k)

    # -------------------------------------------------- thiết bị, nguồn nước, vai
    def _devices(self):
        """Đầu ống lẻ → thiết bị gần nhất nhận đúng hệ đó. Đầu ống mà mạng của nó không có phễu, trục, thông tắc, thông hơi nào thì để "chưa rõ":
        thường là ống của căn bên kia tường, đứng gần thiết bị của căn này."""
        meaning = defaultdict(set)
        for n, tags in self.at.items():
            for kind, _ in tags:
                meaning[self.comp[n]].add(kind)
        for i in self.shaft_of:
            meaning[self.comp[self.hub[i]]].add("truc")
        self.device = {}
        for i, s in enumerate(self.sym):
            if s["loai"] != "dau_ong" or i in self.shaft_of or i not in self.hub:
                continue
            cand = sorted((gap_to_box(f["bb"], s["xy"]), j) for j, f in enumerate(self.fix) if s["he"] in f["he"])
            d, j = cand[0] if cand else (1e18, -1)
            alone = not meaning[self.comp[self.hub[i]]] & {"pheu", "truc", "thong_tac", "thong_hoi"}
            if d > self.T["thiet_bi_mm"]:
                self.device[i] = {"tb": None, "cach": None if j < 0 else round(d, 1), "ly_do": f"không có thiết bị nào nhận hệ {s['he']} trong {self.T['thiet_bi_mm']:.0f} mm"}
            elif alone:
                self.device[i] = {"tb": None, "cach": round(d, 1), "ly_do": "đoạn ống của đầu này không dẫn tới phễu, trục hay ống chính nào của căn; đứng gần thiết bị không đủ để gán"}
            else:
                self.device[i] = {"tb": j, "cach": round(d, 1), "ly_do": ""}

    def _sources(self):
        kids = defaultdict(list)
        for m, x in self.par.items():
            if x:
                kids[x[0]].append(m)
        free, order = set(self.free_ends()), list(self.par)          # `par` xếp từ gốc ra ngọn
        self.feed, self.into = {}, {}
        for n in reversed(order):
            got = set()
            for m in kids[n]:
                got |= {("pheu", i) for k, i in self.at[m] if k == "pheu"} or self.feed[m]
            for kind, i in self.at[n]:
                if kind == "dau_ong" and i not in self.shaft_of:
                    got.add(("dau_ong", i))
                elif kind == "thong_tac":
                    got.add(("thong_tac", i))
                elif kind == "pheu":
                    self.into[i] = set(got)
            if n in free and self.par[n] is not None:
                got.add(("ho", n))
            self.feed[n] = got

    def _main(self):
        """Ống chính của mỗi mạng: đường từ thông tắc về gốc mà ở mỗi nút có nhánh nhập, hai đoạn của nó thẳng hàng, nhánh nhập xiên. Mạng có nhiều thông tắc: chọn đường ít gãy nhất,
        bằng nhau thì thông tắc xa hơn. Đường chọn vẫn gãy thì cảnh báo. Mạng không có thông tắc: từ gốc đi ngược dòng, ở nút rẽ chọn đoạn thẳng hàng, không có thì đoạn dài nhất."""
        self.far = {}                                                   # nút -> chiều dài theo ống tới gốc, kể cả đoạn qua bẫy và chỗ ngắt nét
        for m, x in self.par.items():
            self.far[m] = 0.0 if x is None else self.far[x[0]] + (self.pieces if x[1][0] == "p" else self.links)[x[1][1]]["dai"]
        ends = defaultdict(list)
        for m in self.par:
            ends[self.comp[m]].append((any(t[0] == "thong_tac" for t in self.at[m]), round(self.far[m], 1), -self.xy[m][0], -self.xy[m][1], m))
        self.main, self.main_sure, self.trunk = set(), {}, {}
        for c, x in ends.items():
            has_co, d, *_, m = max(x)
            if d <= 0 or self.root_of.get(c, ("",))[0] == "pheu_cut":
                continue
            if not has_co:
                m = self._straight_up(next(n for n in self.par if self.comp[n] == c and self.par[n] is None))
            else:
                m = self._pick_clean_out([e[4] for e in x if e[0]])
            self.main_sure[c], self.trunk[c] = has_co, m
            path = self._path(m)
            self.main |= set(path)
            he = self.pieces[path[0]]["he"] if path else self.he[m]
            if has_co and path:
                odd = [n for n in self._bent(path)]
                if odd:
                    self.notes.append({"ma": "ong_chinh_gay", "chu": f"ống chính {he} (từ thông tắc về gốc) không thẳng hàng qua {len(odd)} nút có nhánh nhập, ví dụ ({odd[0][0]:.0f}, {odd[0][1]:.0f}): xem lại đâu là ống chính"})
            elif path and he not in self.prof["mang"]["he_thong_hoi"] and any(s[0] in ("pheu", "dau_ong") for s in self.feed[self.way[path[-1]][1]]) and not any(self.device.get(s[1], {}).get("tb") is None for s in self.feed[self.way[path[-1]][1]] if s[0] == "dau_ong"):
                self.notes.append({"ma": "thieu_thong_tac", "chu": f"mạng {he} có {len(path)} đoạn ống chính mà không có thông tắc ở đầu: ống chính suy theo hướng thẳng qua nút"})

    def _pick_clean_out(self, ends: list) -> int:
        """Thông tắc ở đầu ống chính: đường về gốc ít gãy nhất ở các nút có nhánh nhập, rồi tới xa gốc nhất."""
        return min(ends, key=lambda m: (len(self._bent(self._path(m))), -round(self.far[m], 1), self.xy[m]))

    def _straight_up(self, root: int) -> int:
        """Từ gốc đi ngược dòng theo đường thẳng hàng tới ngọn hoặc tới phễu."""
        return self._follow(root, None)

    def _follow(self, n: int, seen: float | None) -> int:
        """Ngọn của đường đi ngược dòng từ nút n: ở nút có nhiều ống đổ vào thì theo ống THẲNG HÀNG với đoạn vừa đi (`seen` là góc của nó), không có thì theo ống dài nhất."""
        kids = defaultdict(list)
        for m, x in self.par.items():
            if x:
                kids[x[0]].append(m)
        far = {}
        for v in reversed(list(self.par)):
            far[v] = max((far[m] for m in kids[v]), default=self.far[v])
        while kids[n] and not any(t[0] == "pheu" for t in self.at[n]):
            turned = lambda m: 180.0 if seen is None or self.par[m][1][0] != "p" else turn(angle(self.xy[m], self.xy[n]), seen)
            best = min(kids[n], key=lambda m: (turned(m) > 10, -far[m]) if len(kids[n]) > 1 else (False, 0))
            seen = angle(self.xy[best], self.xy[n]) if self.par[best][1][0] == "p" else seen
            n = best
        return n

    def _bent(self, path: list) -> list:
        """Toạ độ các nút trên đường `path` có nhánh nhập mà hai đoạn trước, sau của đường không thẳng hàng (lệch quá 10°)."""
        out, joins = [], Counter(x[0] for m, x in self.par.items() if x and x[1][0] == "p")
        for a, b in zip(path, path[1:]):
            n = self.way[a][1]
            if n == self.way[b][0] and joins[n] > 1 and turn(angle(self.pieces[a]["a"], self.pieces[a]["b"]), angle(self.pieces[b]["a"], self.pieces[b]["b"])) > 10:
                out.append(self.xy[n])
        return out

    def _path(self, m: int, stop: int | None = None) -> list:
        """Các đoạn từ nút m xuôi dòng tới gốc (hoặc tới nút `stop`)."""
        out = []
        while m != stop and self.par.get(m):
            n, (kind, k) = self.par[m]
            if kind == "p":
                out.append(k)
            m = n
        return out

    def _number(self):
        """Mã tuyến: ống chính là số 0; nhánh nhập vào ống chính đánh 1, 2, 3 theo thứ tự từ thông tắc về trục; nhánh của nhánh thêm một cấp.

        Trong một nhánh cũng theo luật ống chính: ở mỗi nút, ống thẳng hàng giữ mã của nhánh, ống nhập xiên là nhánh con; không ống nào thẳng hàng thì ống dài nhất. Ống đổ vào phễu là cấp dưới của ống ra phễu đó, đánh từ gần tới xa phễu. Hệ thông hơi không chia nhánh.
        Mỗi mạng riêng của cùng một hệ (trục khác, đoạn của căn bên) thêm chữ b, c… sau mã hệ, theo tổng chiều dài giảm dần. Chỉ dựa vào hình học nên chạy lại ra cùng mã."""
        kids = defaultdict(list)
        for m, x in self.par.items():
            if x:
                kids[x[0]].append(m)
        hub_at = {n: i for i, n in self.hub.items() if self.sym[i]["loai"] == "pheu"}
        parts, self.code = defaultdict(list), {}
        for k, p in enumerate(self.pieces):
            parts[(p["he"], self.comp[p["u"]])].append(k)
        vents, order = set(self.prof["mang"]["he_thong_hoi"]), defaultdict(list)
        for (he, c), ks in parts.items():
            order[he].append((-(c in self.trunk and self.root_of[c][0] == "truc"), -round(sum(self.pieces[k]["dai"] for k in ks), 1), min(self.pieces[k]["a"] for k in ks), c))

        def tips(n: int) -> list:
            """Ngọn của cây ngược dòng từ n, dừng ở tâm phễu."""
            out, q = [], [n]
            while q:
                m = q.pop()
                if m in hub_at or not kids[m]:
                    out.append(m)
                else:
                    q += kids[m]
                    if any(t[0] == "dau_ong" for t in self.at[m]):
                        out.append(m)
            return out

        key = lambda m: (round(self.far[m], 1), round(self.xy[m][0]), round(self.xy[m][1]))

        def claim(tops: list, stop: int) -> list:
            """[(ngọn, [đoạn giành được])]: ngọn xa giành đoạn trước, ngọn gần chỉ còn phần riêng của nó."""
            out = []
            for t in sorted(tops, key=key, reverse=True):
                mine = [k for k in self._path(t, stop) if k not in self.code and not any(k in ks for _, ks in out)]
                out.append((t, mine))
            return [x for x in out if x[1]]

        def under(n: int, name: str, start: int = 1):
            """Đánh số ống đổ vào phễu có tâm n: cấp dưới của `name`, gần trước xa sau."""
            runs = sorted(claim([t for m in kids[n] for t in tips(m)], n), key=lambda x: key(x[0]))
            for j, (t, ks) in enumerate(runs, start):
                for k in ks:
                    self.code[k] = f"{name}.{j}"
            for j, (t, _) in enumerate(runs, start):
                if t in hub_at:
                    under(t, f"{name}.{j}")

        def branch(m: int, n: int, name: str):
            """Nhánh bắt đầu ở nút m, nhập vào nút n."""
            ways, tops = [], tips(m)
            lead = self._follow(m, angle(self.xy[m], self.xy[n]) if self.par[m][1][0] == "p" else None)
            for t in [lead, *sorted((t for t in tops if t != lead), key=key, reverse=True)]:
                mine = [k for k in self._path(t, n) if k not in self.code and not any(k in ks for _, ks in ways)]
                if mine:
                    ways.append((t, mine))
            runs = ways
            if not runs:
                return
            for k in runs[0][1]:
                self.code[k] = name
            side = sorted(runs[1:], key=lambda x: (-self.far[self.way[x[1][-1]][1]], key(x[0])))      # nhập phía thượng nguồn trước
            for j, (t, ks) in enumerate(side, 1):
                for k in ks:
                    self.code[k] = f"{name}.{j}"
                if t in hub_at:
                    under(t, f"{name}.{j}")
            if runs[0][0] in hub_at:
                under(runs[0][0], name, len(side) + 1)

        for he, nets in order.items():
            for no, (_, _, _, c) in enumerate(sorted(nets)):
                tag = he + ("" if no == 0 else chr(ord("a") + no) if no < 26 else str(no))
                ks = parts[(he, c)]
                if he in vents or c not in self.trunk:
                    root = self.root_of.get(c)
                    if root and root[0] == "pheu_cut":
                        under(self.hub[root[1]], f"{tag}-0")
                    for k in ks:
                        self.code.setdefault(k, f"{tag}-0")
                    continue
                n, main, i = self.trunk[c], [], 1
                while n is not None:
                    main.append(n)
                    n = self.par[n][0] if self.par[n] else None
                for k in self._path(main[0]):
                    self.code[k] = f"{tag}-0"
                on = set(main)
                for n in main:
                    if n in hub_at:
                        under(n, f"{tag}-0", 1)
                        continue
                    for m in sorted((m for m in kids[n] if m not in on), key=key):
                        before = len(self.code)
                        branch(m, n, f"{tag}-{i}")
                        i += len(self.code) > before
                for k in ks:
                    self.code.setdefault(k, f"{tag}-0")

    def goal(self, n: int) -> tuple | None:
        """Nước ở nút n đi tới đâu trước tiên: ("pheu", i), ("truc", i) hoặc ("ra_ngoai", nút)."""
        while True:
            for kind, i in self.at[n]:
                if kind == "pheu":
                    return "pheu", i
            nxt = self.par.get(n)
            if nxt is None:
                return self.root_of.get(self.comp[n]) if n in self.par else None
            n = nxt[0]

    def _roles(self):
        how = {h["ma"]: h.get("vai") for h in self.prof["he"]}
        showers = [f for f in self.fix if f["loai"] == "sen"]
        wet = [i for i, s in enumerate(self.sym) if s["loai"] == "pheu"]
        self.shower = set()
        for f in showers:                                               # phễu của chỗ tắm: phễu gần sen nhất, không nhận nước lavabo
            cand = [(gap_to_box(f["bb"], self.sym[i]["xy"]), i) for i in wet if not self._from(self.into.get(i, ()), "lavabo")]
            if cand and min(cand)[0] <= self.T["sen_gan_pheu_mm"]:
                self.shower.add(min(cand)[1])
        self.role = {}
        for k, p in enumerate(self.pieces):
            fixed = how.get(p["he"])
            if fixed != "theo_mang":
                self.role[k] = (fixed, "do", f"mọi ống hệ {p['he']}") if fixed else (None, "", f"hồ sơ không khai vai cho hệ {p['he']}")
                continue
            if k not in self.way:
                self.role[k] = (None, "", "chưa biết hướng chảy")
                continue
            m, n = self.way[k]
            pheu_here = [i for kind, i in self.at[m] if kind == "pheu"]
            src = {("pheu", i) for i in pheu_here} or self.feed[m]
            real, dest = {s for s in src if s[0] != "thong_tac"}, self.goal(n)
            kinds = {s[0] for s in real}
            lav, tub = self._from(real, "lavabo"), self._from(real, "bon_tam")
            unknown = [s for s in real if s[0] == "dau_ong" and (self.device.get(s[1]) or {}).get("tb") is None]
            if dest and dest[0] == "pheu":
                if "pheu" in kinds:
                    self.role[k] = ("pheu_ve_pheu", "do", "nước từ một phễu đổ vào phễu khác")
                elif lav and not unknown:
                    self.role[k] = ("lavabo_ve_pheu", "do", "từ đầu ống lavabo tới tâm lưới phễu")
                else:
                    self.role[k] = (None, "", "ống đổ vào phễu mà chưa rõ từ thiết bị nào")
            elif k in self.main and self.main_sure[self.comp[m]]:
                self.role[k] = ("ong_chinh_wp", "do", "nằm trên đường từ thông tắc về gốc")
            elif len(real) >= 2:
                self.role[k] = ("ong_chinh_wp", "suy", f"ống gom {len(real)} nguồn")
            elif real and len(src) > len(real):
                self.role[k] = ("ong_chinh_wp", "suy", "nhánh có thông tắc riêng ở đầu: ống gom, không phải ống của một thiết bị")
            elif not real:
                self.role[k] = ("ong_chinh_wp", "suy", "đầu ống chỉ có thông tắc: phần đầu của ống chính") if src else (None, "", "không thấy nguồn nước")
            elif "pheu" in kinds:
                i = next(iter(real))[1]
                self.role[k] = ("pheu_tam_ve_ong_chinh", "do", "từ phễu gần sen") if i in self.shower else ("pheu_ve_ong_chinh", "do", "từ phễu, chưa gộp nhánh nào")
            elif tub:
                self.role[k] = ("bon_tam_ve_ong_chinh", "do", "từ đầu ống bồn tắm, chưa gộp nhánh nào")
            elif "ho" in kinds:
                self.role[k] = (None, "", "nhánh đến từ một đầu hở, chưa rõ nguồn")
            elif lav:
                self.role[k] = (None, "", "lavabo đi thẳng không qua phễu: bảng vai chưa có mục này")
            else:
                self.role[k] = (None, "", "đầu ống chưa rõ của thiết bị nào")

        for k, p in enumerate(self.pieces):
            if self.lines[p["line"]].get("vai_chung"):
                self.role[k] = tuple(self.lines[p["line"]]["vai_chung"])

    def _from(self, src, kind: str) -> list:
        return [s[1] for s in src if s[0] == "dau_ong" and (d := self.device.get(s[1])) and d["tb"] is not None and self.fix[d["tb"]]["loai"] == kind]

    # -------------------------------------------------- cỡ
    def sizes(self, labels: list):
        """`labels`: nhãn đã gắn đoạn ("doan", "dn"). Đọc được thì ghi dn; đoạn khác chỉ nhận gợi ý từ đoạn cùng vai nối liền, rồi từ cỡ duy nhất của hệ trong căn."""
        self.dn, self.hint, self.clash = {}, {}, []
        guess = defaultdict(set)
        for n, lb in enumerate(labels):
            k = lb.get("doan")
            if k is None:
                continue
            if lb["do_chac"] != "do":                                   # nhãn gắn theo khoảng cách, chưa chắc của ống này: không được thành cỡ đọc được
                guess[k].add(lb["dn"])
                continue
            if k in self.dn and self.dn[k][0] != lb["dn"]:
                self.clash.append((k, self.dn[k][0], lb["dn"]))
                continue
            self.dn.setdefault(k, (lb["dn"], n))
        at = defaultdict(list)
        for k, p in enumerate(self.pieces):
            at[p["u"]].append(k)
            at[p["v"]].append(k)
        jump = defaultdict(set)
        for e in self.links:
            if not e["mot_chieu"] and not any(t[0] == "pheu" for n in (e["u"], e["v"]) for t in self.at[n]):
                jump[e["u"]].add(e["v"])
                jump[e["v"]].add(e["u"])
        for k, p in enumerate(self.pieces):
            if k in self.dn:
                continue
            if len(guess[k]) == 1:
                self.hint[k] = {"dn": next(iter(guess[k])), "nguon": "nhãn gần nhất, không có đường dóng", "do_chac": "suy", "doan": None}
                continue
            seen, q, hit = {k}, deque([(k, 0)]), []
            while q:
                j, d = q.popleft()
                if j in self.dn or len(guess[j]) == 1:
                    hit.append((d, self.dn[j][0] if j in self.dn else next(iter(guess[j])), j))
                    continue
                for n in (self.pieces[j]["u"], self.pieces[j]["v"]):
                    if any(t[0] == "pheu" for t in self.at[n]):
                        continue                                        # cỡ trước phễu và sau phễu là hai việc khác nhau
                    for i in {*at[n], *(i for m in jump[n] for i in at[m])}:
                        if i not in seen and self.pieces[i]["he"] == p["he"] and self.role[i][0] == self.role[k][0]:
                            seen.add(i)
                            q.append((i, d + 1))
            near = {dn for d, dn, _ in hit if d == min(h[0] for h in hit)}
            if len(near) == 1:
                self.hint[k] = {"dn": near.pop(), "nguon": "đoạn cùng vai nối liền có nhãn", "do_chac": "suy", "doan": min(hit)[2]}
                continue
            own = {dn for j, (dn, _) in self.dn.items() if self.pieces[j]["he"] == p["he"]} | {dn for j, v in list(guess.items()) if self.pieces[j]["he"] == p["he"] for dn in v}
            if len(own) == 1:
                self.hint[k] = {"dn": own.pop(), "nguon": "cỡ duy nhất của hệ trong căn", "do_chac": "suy", "doan": None}


# ------------------------------------------------------------------ gắn nhãn vào đoạn

def _chains(strokes: list) -> list:
    """Nét dóng chạm nhau (đường gãy, vạch gom nhiều dòng chữ) thành một chuỗi: [[(a, b)]]."""
    out = []
    for e in strokes:
        segs = list(zip(e["p"], e["p"][1:]))
        hit = [c for c in out if any(seg_dist(q, *s)[0] <= 10 for sg in segs for q in sg for s in c) or any(seg_dist(q, *s)[0] <= 10 for c_ in c for q in c_ for s in segs)]
        for c in hit:
            out.remove(c)
            segs = segs + c
        out.append(segs)
    return out


def _box_seg(b, p, q) -> float:
    """Khoảng cách từ hộp chữ tới một đoạn thẳng, lấy mẫu dọc đoạn mỗi 20 mm."""
    n = max(1, int(math.dist(p, q) // 20))
    return min(gap_to_box(b, (p[0] + (q[0] - p[0]) * t / n, p[1] + (q[1] - p[1]) * t / n)) for t in range(n + 1))


def _cross(a, b, c, d) -> bool:
    o = lambda p, q, r: (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return o(a, b, c) * o(a, b, d) < 0 and o(c, d, a) * o(c, d, b) < 0


def attach_labels(labels: list, pieces: list, leaders: list, T: dict, frame_of) -> None:
    """Ghi vào từng nhãn: `doan` (chỉ số đoạn hoặc None), `cach_mm`, `gan_theo`, `do_chac`. Nhãn có ghi hệ chỉ gắn vào ống của hệ đó.

    Trước hết theo đường dóng: chuỗi nét dóng sát chữ và chạm hoặc cắt ống đúng hệ. Không có thì ống song song với chữ trong `nhan_chac_mm`. Xa hơn nữa thì hướng chữ không còn nói lên gì:
    lấy ống gần nhất và ghi là suy, cỡ đó chỉ thành gợi ý."""
    chains = defaultdict(list)
    for k in {e["k"] for e in leaders}:
        chains[k] = _chains([e for e in leaders if e["k"] == k and len(e["p"]) >= 2])
    owner = {}                                                          # mỗi chuỗi dóng thuộc nhãn đứng sát nó nhất, cộng các dòng chữ xếp chồng thẳng mép với nhãn đó
    for k, cs in chains.items():
        here = [lb for lb in labels if lb["k"] == k]
        for c in cs:
            reach = lambda lb: min(_box_seg(lb["bb"], *s) for s in c)
            near = min(here, key=reach, default=None)
            if near is None or reach(near) > T["duong_dong_mm"]:
                continue
            pack, grew = [near], True
            while grew:
                grew = False
                for lb in here:
                    h = max(lb["bb"][3] - lb["bb"][1], 1.0)
                    if lb not in pack and any(min(abs(lb["bb"][0] - o["bb"][0]), abs(lb["bb"][2] - o["bb"][2])) <= 1.5 * h and max(lb["bb"][1] - o["bb"][3], o["bb"][1] - lb["bb"][3]) <= 2.5 * h for o in pack) and reach(lb) <= T["duong_dong_mm"]:
                        pack.append(lb)
                        grew = True
            owner[id(c)] = {id(lb) for lb in pack}
    paired = {}                                                         # chồng chữ có hai nhãn cùng hệ, vạch dóng đứng cắt hai ống cùng hệ: chữ trên ứng với ống trên
    for k, cs in chains.items():
        for c in cs:
            stack = [lb for lb in labels if id(lb) in owner.get(id(c), ())]
            for he in {lb["he"] for lb in stack if lb["he"]}:
                same = sorted((lb for lb in stack if lb["he"] == he), key=lambda lb: -lb["xy"][1])
                hit = {}
                for i, p in enumerate(pieces):
                    if p["he"] == he and frame_of(i) == k:
                        d, q = min(((seg_dist(q, p["a"], p["b"])[0], q) for s in c for q in s), key=lambda x: x[0])
                        if d <= 30:
                            hit[i] = q
                order = sorted(hit, key=lambda i: -hit[i][1])
                if len(same) >= 2 and len(order) == len(same) and all(hit[a][1] - hit[b][1] > 20 for a, b in zip(order, order[1:])):
                    paired.update({id(lb): i for lb, i in zip(same, order)})
    for lb in labels:
        if id(lb) in paired:
            lb.update(doan=paired[id(lb)], cach_mm=0.0, gan_theo="đường dóng, theo thứ tự chồng chữ", do_chac="do")
            continue
        mine = [i for i, p in enumerate(pieces) if frame_of(i) == lb["k"] and (not lb["he"] or p["he"] == lb["he"])]
        lb.update(doan=None, cach_mm=None, gan_theo="", do_chac="")
        if not mine:
            lb["gan_theo"] = f"trong khung không có ống hệ {lb['he'] or 'nào'}"
            continue
        side = [(seg_dist(lb["xy"], pieces[i]["a"], pieces[i]["b"])[0], i) for i in mine]
        along = [(d, i) for d, i in side if turn(angle(pieces[i]["a"], pieces[i]["b"]), lb["goc"] % 180) <= T["nhan_song_song_do"]]
        beside = min(along, default=(1e18, -1))
        best = None
        for c in chains[lb["k"]]:
            if id(lb) not in owner.get(id(c), ()):
                continue
            d = min(_box_seg(lb["bb"], *s) for s in c)
            for i in mine:
                a, b = pieces[i]["a"], pieces[i]["b"]
                tip = min((min(seg_dist(q, a, b)[0] for q in s) for s in c))
                if tip <= 60 or any(_cross(*s, a, b) for s in c):
                    if best is None or (d, tip) < best[:2]:
                        best = (d, tip, i)
        if best and best[0] < beside[0]:
            lb.update(doan=best[2], cach_mm=round(best[1], 1), gan_theo="đường dóng", do_chac="do")
            continue
        d, i = beside if beside[0] <= T["nhan_chac_mm"] else min(side)
        lb["cach_mm"] = round(d, 1)
        if d <= T["nhan_xa_mm"]:
            lb.update(doan=i, gan_theo="ống song song gần nhất" if (d, i) == beside else "ống gần nhất", do_chac="do" if (d, i) == beside and d <= T["nhan_chac_mm"] else "suy")
        else:
            lb["gan_theo"] = f"ống gần nhất cách {d:.0f} mm, quá {T['nhan_xa_mm']:.0f} mm"


def pointed_by(notes: list, labels: list, lines: list, leaders: list, T: dict) -> set:
    """Chỉ số các nét mà một ghi chú (ví dụ "đi trên sàn") chỉ tới bằng đường dóng: đầu dóng chạm nét trong 30 mm. Ghi chú không có dóng thì không áp cho nét nào."""
    out = set()
    for note in notes:
        h = max(note["cao"], 1.0)
        near = [note["bb"]] + [lb["bb"] for lb in labels if lb["k"] == note["k"] and abs(lb["bb"][0] - note["bb"][0]) <= h and max(lb["bb"][1] - note["bb"][3], note["bb"][1] - lb["bb"][3]) <= 2.5 * h]
        chains = _chains([e for e in leaders if e["k"] == note["k"] and len(e["p"]) >= 2])
        best = min(((min(_box_seg(b, *s) for b in near for s in c), n) for n, c in enumerate(chains)), default=(1e18, -1))
        if best[0] > T["duong_dong_mm"]:
            continue
        tips = {q for s in chains[best[1]] for q in s}
        out |= {i for i, ln in enumerate(lines) if ln["k"] == note["k"] and any(seg_dist(q, ln["a"], ln["b"])[0] <= 30 for q in tips)}
    return out


# ------------------------------------------------------------------ đè nhau trên mặt bằng

def overlaps(lines: list, T: dict) -> tuple[list, Counter]:
    """([{"a", "b" chỉ số nét, "cach", "dai", "p0", "p1"}], Counter cặp hệ cắt nhau). Đè: hai tim khác hệ gần song song, cách dưới `de_cach_mm` trên ít nhất `de_dai_mm`."""
    out, cross = [], Counter()
    for i, s in enumerate(lines):
        L = math.dist(s["a"], s["b"])
        ux, uy = (s["b"][0] - s["a"][0]) / L, (s["b"][1] - s["a"][1]) / L
        for j in range(i + 1, len(lines)):
            o = lines[j]
            if (o["bo_mon"], o["he"]) == (s["bo_mon"], s["he"]):
                continue
            pair = tuple(sorted((f"{s['bo_mon']}:{s['he']}", f"{o['bo_mon']}:{o['he']}")))
            if turn(angle(s["a"], s["b"]), angle(o["a"], o["b"])) <= T["de_goc_do"]:
                t = [(q[0] - s["a"][0]) * ux + (q[1] - s["a"][1]) * uy for q in (o["a"], o["b"])]
                lo, hi = max(0.0, min(t)), min(L, max(t))
                if hi - lo < T["de_dai_mm"]:
                    continue
                m = (s["a"][0] + ux * (lo + hi) / 2, s["a"][1] + uy * (lo + hi) / 2)
                d = seg_dist(m, o["a"], o["b"])[0]
                if d < T["de_cach_mm"]:
                    P = lambda v: (s["a"][0] + ux * v, s["a"][1] + uy * v)
                    out.append({"a": i, "b": j, "cap": pair, "cach": d, "dai": hi - lo, "p0": P(lo), "p1": P(hi)})
            elif _cross(s["a"], s["b"], o["a"], o["b"]):
                cross[pair] += 1
    return out, cross
