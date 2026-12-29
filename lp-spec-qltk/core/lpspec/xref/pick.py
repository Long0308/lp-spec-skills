# -*- coding: utf-8 -*-
"""Chọn đối tượng của một hệ thuộc một vùng.

Bốn kiểu (cột `mode` trong hồ sơ):
  zone   hành lang, khu vực lớn: mũi tên của đường dẫn quyết định nhãn đi theo hay không, tuyến chạy dài được cắt tại mép vùng
  typ    bản điển hình từng căn: mỗi mặt bằng nhỏ chỉ có một căn, chữ trong căn và nhãn nối đường dẫn đi theo
  lev    lấy một căn từ bản cả tầng: thêm bộ lọc tuyến đi ngang qua căn và nhãn trục ở xa
  pipe   chỉ ống theo lớp đã khai, kèm nhãn và ký hiệu nằm trên ống (bổ sung ống chỉ có ở bản cả tầng)
Kết quả là danh sách handle, chưa động gì tới bản vẽ.
"""
from __future__ import annotations

import collections
import re

from shapely.geometry import LineString, Point, box
from shapely.prepared import prep
from shapely.strtree import STRtree

from . import geom

ANN = ("TEXT", "MTEXT")
MODES = ("zone", "typ", "lev", "pipe")


def _wrap(e, ox, oy, vis: bool):
    """(đối tượng, khung, đỉnh, hình) theo toạ độ mặt bằng."""
    b = e["vb"] if vis and "vb" in e else e["b"]
    if b is None:
        return None
    v = [(p[0] - ox, p[1] - oy) for p in e.get("f") or e.get("v") or []]
    return e, box(b[0] - ox - .05, b[1] - oy - .05, b[2] - ox + .05, b[3] - oy + .05), v, LineString(v) if len(v) > 1 else None


class Picker:
    def __init__(self, rules: dict, own_skip: dict | None = None):
        self.R = rules
        self.cl, self.cb = re.compile(rules["cloud_layers"], re.I), re.compile(rules["cloud_blocks"], re.I)
        self.ck = re.compile(rules["cloud_keep"] or r"(?!)", re.I)
        self.cm = re.compile(rules["cloud_mark"], re.I)
        self.sl, self.sb, self.own = {x.lower() for x in rules["skip_layers"]}, set(rules["skip_blocks"]), {k: {x.lower() for x in v} for k, v in (own_skip or {}).items()}

    def mark(self, cat) -> None:
        """Ghi chú thiết kế mà tư vấn để ở lớp mây hiệu chỉnh ("PIPE THROUGH BEAM"), kèm đường dẫn của nó: đánh dấu để không bỏ theo mây."""
        L = [e for e in cat["e"] if e["b"] and self.cl.search(e["l"])]
        T = [e for e in L if e["t"] in ANN + ("MULTILEADER",) and e.get("s", "").strip() and not self.cm.fullmatch(" ".join(e["s"].split()))]
        H, B = {e["h"] for e in T}, [box(*e["b"]) for e in T]
        for e in L:
            if e["h"] in H or (e["t"] == "LEADER" and (e.get("a") in H or any(b.distance(Point(e["v"][-1])) < 500 for b in B))):
                e["note"] = True

    def hidden(self, e, key, off) -> bool:
        """Đối tượng ở lớp tắt hoặc lớp không lấy. Khối ở lớp tắt (không đóng băng) hay Defpoints mà ruột nằm lớp khác thì vẫn nhìn thấy."""
        la = e["l"].lower()
        skip = la in self.sl or la in self.own.get(key, ())
        if e["t"] == "INSERT" and e.get("vb") and not e.get("fz") and (la == "defpoints" or not skip):
            return False
        return skip or e["l"] in off

    def dropped(self, e, key, off) -> bool:
        """Nét tắt, mây hiệu chỉnh, lớp và khối đã khai là không lấy."""
        return (self.hidden(e, key, off) or (bool(self.cl.search(e["l"])) and not e.get("note")) or e["h"] in self.R["skip_handles"].get(key, ())
                or (e["t"] == "INSERT" and (e["n"] in self.sb or bool(self.cb.search(e["n"])))) or (self.R["auto_cloud"] and e.get("cloud", False) and not self.ck.search(e["l"])))

    def run(self, cat: dict, key: str, o: tuple, zone, mode: str, cls: str = "", layers=()) -> dict:
        ox, oy = o
        x0, y0, x1, y1 = zone.bounds
        off, W, drop = set(cat["off"]), [], collections.Counter()
        pad = 25000
        zp, wide = prep(zone), zone.buffer(120)
        self.mark(cat)
        for e in cat["e"]:
            if e.get("x"):
                continue
            w = _wrap(e, ox, oy, mode == "zone")
            if w is None:
                continue
            b = w[1].bounds
            if b[2] < x0 - pad or b[0] > x1 + pad or b[3] < y0 - pad or b[1] > y1 + pad:
                continue
            if mode != "zone" and "vb" in e and e["vb"] is not None and not wide.intersects(_wrap(e, ox, oy, True)[1]):
                drop["khối chỉ có phần ẩn chạm vùng"] += zp.intersects(w[1])
                continue
            if self.dropped(e, key, off):
                drop["tắt/mây"] += zp.intersects(w[1])
                continue
            W.append((e, w[1], w[2], w[3] if w[3] is not None else w[1], _wrap(e, ox, oy, True)[1] if "vb" in e and e["vb"] is not None else w[1]))
        if mode == "zone":
            H, trim, note = self._zone(W, key, zone, cls, drop)
        elif mode in ("typ", "lev"):
            H, trim, note = self._unit(W, zone, mode == "lev", drop), [], []
        elif mode == "pipe":
            (H, trim), note = self._pipe(W, zone, set(layers), drop), []
        else:
            raise ValueError(f"Kiểu chọn không có: {mode}")
        B = [W[i][1].bounds for i in H]
        ext = [min(b[0] for b in B), min(b[1] for b in B), max(b[2] for b in B), max(b[3] for b in B)] if B else None
        t = set(trim)
        wavy = collections.Counter(W[i][0]["l"] for i in H if W[i][0].get("wavy"))
        note = note + [f"{n} nét lượn sóng ở lớp {l}: xem có phải mây hiệu chỉnh vẽ tay không" for l, n in wavy.items()]
        return dict(key=key, o=[ox, oy], H=[W[i][0]["h"] for i in H if i not in t], trim=[W[i][0]["h"] for i in trim], ext=ext, drop=dict(drop), note=note)

    # ------------------------------------------------------------ căn hộ
    def _unit(self, W, p, lev, drop) -> list:
        pin, p20, p120, p150, p100 = p.buffer(-230), p.buffer(-20), p.buffer(120), p.buffer(150), p.buffer(-100)
        keep, near, ends, ann = [], [], [], set()
        for i, (e, b, v, g, seen) in enumerate(W):
            if e["t"] in ANN:
                if p100.contains(b.centroid):
                    keep.append(i)
                else:
                    near.append(i)
                continue
            if not g.intersects(p20):
                continue
            if e["t"] == "LEADER":
                if not p150.contains(Point(v[0])):
                    drop["đường dẫn căn khác"] += 1
                    continue
            elif not (seen if e["n"] else b).within(p120) and not g.intersects(pin):   # khối động: xét phần nhìn thấy
                drop["ngoài"] += 1
                continue
            if lev and e["t"] != "LEADER":
                q = b.bounds
                if max(q[2] - q[0], q[3] - q[1]) > self.R["long_run"] or (len(v) > 1 and g.length > 4000 and geom.inside(g, p) < .25 * g.length):
                    drop["đi ngang"] += 1
                    continue
            keep.append(i)
            if e["t"] == "LEADER":
                ann.add(e.get("a"))
                ends.append(Point(v[-1]).buffer(150))
            elif e["t"] == "LINE" and "TXT" in e["l"].upper():
                ends.append(g.buffer(150))
        got = {i for i in near if W[i][0]["h"] in ann or any(W[i][1].intersects(x) for x in ends)}
        edge = [i for i in near if i not in got and p.boundary.distance(W[i][1].centroid) <= 100]
        if edge:                                 # chữ nằm sát ranh: thuộc căn nào có nét gần nó nhất
            D, own = [i for i, w in enumerate(W) if w[0]["t"] not in ANN + ("LEADER", "HATCH") and max(w[1].bounds[2] - w[1].bounds[0], w[1].bounds[3] - w[1].bounds[1]) < 15000], set(keep)
            tree = STRtree([W[i][4] if W[i][0]["n"] else W[i][3] for i in D]) if D else None
            got |= {i for i in edge if tree and D[int(tree.nearest(W[i][1]))] in own}
        keep += [i for i in near if i in got]
        if lev:                                  # đường dẫn trỏ tới nhãn trục ở xa: nhãn không lấy thì đường dẫn cũng bỏ
            got, far = {W[i][0]["h"] for i in keep}, p.buffer(1500)
            tb = [W[i][1].buffer(300) for i in keep if W[i][0]["t"] in ANN]
            have = set(keep)                     # ghi chú thiết kế bằng chữ đứng xa căn nhưng mũi tên chỉ vào căn: lấy cả đường dẫn lẫn chữ
            for i in [i for i in keep if W[i][0]["t"] == "LEADER" and p.contains(Point(W[i][2][0]))]:
                z = Point(W[i][2][-1])
                new = [j for j, w in enumerate(W) if j not in have and w[0]["t"] in ANN and w[0]["s"].strip() and w[1].distance(z) < 450 and p.distance(z) < self.R["note_far"]]
                keep += new
                have |= set(new)
                tb += [W[j][1].buffer(450) for j in new]
            got = {W[i][0]["h"] for i in keep}
            bad = {i for i in keep if W[i][0]["t"] == "LEADER" and (not far.contains(Point(W[i][2][-1])) or W[i][3].length > 3000) and W[i][0].get("a") not in got and not any(x.contains(Point(W[i][2][-1])) for x in tb)}
            drop["đường dẫn xa"] += len(bad)
            keep = [i for i in keep if i not in bad]
        return keep

    def _pipe(self, W, p, layers, drop) -> tuple:
        q, run, cut = p.buffer(-350), [], []
        for i, (e, b, v, g, _) in enumerate(W):
            if e["t"] in ("LINE", "LWPOLYLINE") and e["l"] in layers and g.intersects(q):
                n = geom.inside(g, q)
                if n > 1000 and (n > .25 * g.length or g.length - n < 3000):
                    run.append((i, n))
                elif n > 1000 and e["t"] == "LINE" and any(q.contains(Point(z)) for z in (v[0], v[-1])):
                    run.append((i, n))           # ống dài từ khu khác tới, kết thúc trong căn: cắt tại ranh
                    cut.append(i)
        if sum(n for _, n in run) < 2000:
            return [], []
        keep, X = [i for i, _ in run], [W[i][3] for i, _ in run]
        more = True
        while more:                              # đoạn nối ngắn (vát góc) giữa các ống đã lấy
            new = [i for i, (e, b, v, g, _) in enumerate(W) if i not in keep and e["t"] == "LINE" and e["l"] in layers and g.length <= 1000 and p.contains(g) and any(x.distance(g) < 5 for x in X)]
            keep, X, more = keep + new, X + [W[i][3] for i in new], bool(new)
        A, S, near = {e["h"] for e, *_ in W if e["t"] in ANN}, [g.buffer(40) for g in X], [g.buffer(240) for g in X]
        ann, txt = set(), [i for i, w in enumerate(W) if w[0]["t"] in ANN and w[0]["s"].strip()]
        for i, (e, b, v, g, _) in enumerate(W):
            if e["t"] == "LEADER" and q.contains(Point(v[0])) and any(x.contains(Point(v[0])) for x in near):
                z = Point(v[-1])
                got = {e.get("a")} & A or {W[j][0]["h"] for j in txt if W[j][1].distance(z) < 300}   # đường dẫn không gắn với chữ: lấy chữ ở đuôi
                if got:
                    keep.append(i)
                    ann |= got
            elif e["t"] == "INSERT" and max(b.bounds[2] - b.bounds[0], b.bounds[3] - b.bounds[1]) < 400 and q.contains(b.centroid) and any(b.intersects(x) for x in S):
                keep.append(i)
        return keep + [i for i, w in enumerate(W) if w[0]["t"] in ANN and w[0]["h"] in ann], cut

    # ------------------------------------------------------------ khu vực lớn
    def _zone(self, W, key, Z, cls, drop) -> tuple:
        R, zi, zp = self.R, Z.buffer(-250), prep(Z)
        keep, trim, lead = {}, [], []
        for i, (e, bb, v, g, _) in enumerate(W):
            t = e["t"]
            if t in ANN:
                if zp.contains(bb.centroid):
                    keep[i] = "chữ"
            elif t == "LEADER":
                lead.append(i)
            elif t in ("INSERT", "DIMENSION", "MULTILEADER", "HATCH", "CIRCLE", "WIPEOUT") or len(v) < 2:
                if not zp.intersects(bb):
                    continue
                w, h = bb.bounds[2] - bb.bounds[0], bb.bounds[3] - bb.bounds[1]
                sh = bb.intersection(Z).area / max(bb.area, 1e-6)
                if zp.contains(bb.centroid) or sh > .5:
                    keep[i] = "khối"
                elif max(w, h) > 2500 and sh > .1:
                    keep[i] = "khối lớn"
                else:
                    drop["khối ngoài"] += 1
            else:
                if not g.intersects(zi if g.length > 700 else Z):
                    continue
                n = geom.inside(g, Z)
                out = g.length - n
                if (n >= .5 * g.length or n > 200) and out <= R["tail"]:
                    keep[i] = "nét"
                elif n > 1000 or n > .5 * g.length:
                    keep[i] = "nét dài"
                    trim.append(i)
                else:
                    drop["nét ngoài"] += 1
        T, H, note = STRtree([w[1] for w in W]) if W else None, {w[0]["h"]: i for i, w in enumerate(W)}, []
        size = lambda b: max(b[2] - b[0], b[3] - b[1])
        lim = lambda e: R["annotation_max"] if e["t"] in ANN else R["tag_max"]

        def tags(p, r):
            return [int(j) for j in T.query(p.buffer(r)) if W[j][1].distance(p) <= r and W[j][0]["t"] != "LEADER" and size(W[j][1].bounds) < lim(W[j][0]) and (W[j][0]["t"] in ANN + ("INSERT", "CIRCLE") or not zp.intersects(W[j][1]))]

        rule = R["reach"].get(key, R["reach"].get("*", 200))
        rules = rule if isinstance(rule, list) else [rule]

        def reach(i):
            """Mũi tên được cách mép vùng bao nhiêu: số, {"x_min", "value"} hoặc {"near_block", "r", "value"} xét lần lượt."""
            a, z = W[i][2][0], Point(W[i][2][-1])
            for q in rules:
                if not isinstance(q, dict):
                    return q
                if "x_min" in q and a[0] > q["x_min"]:
                    return q["value"]
                if "near_block" in q and any(W[int(j)][0]["n"] == q["near_block"] and W[int(j)][1].distance(z) < q["r"] for j in T.query(z.buffer(q["r"]))):
                    return q["value"]
            return 200

        x0, y0, x1, y1 = Z.bounds
        for i in lead:
            e, bb, v, g, _ = W[i]
            a, z, an = Point(v[0]), Point(v[-1]), H.get(e.get("a"))
            if Z.distance(a) <= reach(i):
                if x0 - 15000 < z.x < x1 + 23000 and y0 - 8000 < z.y < y1 + 12000:
                    keep[i] = "dẫn"
                    near = tags(z, 450)
                    near = near if zp.contains(z) or any(W[j][0]["s"].strip() for j in near) else tags(z, 1300)
                    for j in ([an] if an is not None else []) + near:
                        keep.setdefault(j, "nhãn")
                else:
                    note.append(f"đường dẫn quá xa, lớp {e['l']}")
                    keep.pop(an, None)
            elif Z.distance(a) > 500 and an is not None and keep.get(an) == "chữ" and not any(W[k][0].get("a") == e.get("a") and Z.distance(Point(W[k][2][0])) <= reach(k) for k in lead):
                keep.pop(an)
                drop["nhãn khu khác"] += 1
            elif Z.distance(a) > 500 and an is None:   # đường dẫn không gắn với chữ: chữ ở đuôi thuộc khu mũi tên chỉ tới
                for j in [j for j in tags(z, 200) if W[j][0]["t"] in ANN and keep.get(j) == "chữ"]:
                    if not any(Z.distance(Point(W[k][2][0])) <= reach(k) and W[j][1].distance(Point(W[k][2][-1])) < 450 for k in lead):
                        keep.pop(j)
                        drop["nhãn khu khác"] += 1
        for q in R["extra_tags"]:                # nhãn không có đường dẫn
            rx, (a, b, c, d) = re.compile(q["text"]), q["box"]
            for i, (e, bb, *_r) in enumerate(W):
                if e["n"] == q["block"] and rx.match(e["s"]) and a < bb.centroid.x < c and b < bb.centroid.y < d:
                    keep.setdefault(i, "nhãn")
        grow = True
        while grow:                              # một nhãn thường gồm nhiều mảnh rời (khung, 2-3 dòng chữ): lấy đủ các mảnh chạm nhau
            grow = False
            for i in [i for i, k in keep.items() if k == "nhãn"]:
                for j in T.query(W[i][1].buffer(60)):
                    j, w = int(j), W[int(j)]
                    if j not in keep and w[0]["t"] != "LEADER" and w[1].distance(W[i][1]) < 60 and size(w[1].bounds) < lim(w[0]) and not zp.intersects(w[1]) and (w[0]["l"] == W[i][0]["l"] or w[0]["t"] in ANN or (w[0]["n"] and w[0]["n"] == W[i][0]["n"])):
                        keep[j] = "nhãn"
                        grow = True
        if cls:
            keep, trim = self._split(W, keep, trim, cls)
        return list(keep), trim, note

    def _split(self, W, keep, trim, cls) -> tuple:
        """Hai hệ vẽ chung một mặt bằng (cấp nước và thoát nước): chia theo lớp ống gần nhất, chữ trên nhãn, nhóm nhãn đứng cạnh nhau."""
        C = {k: (re.compile(v["layers"]), re.compile(v["text"])) for k, v in self.R["classes"].items()}
        kind = {i: k for i in range(len(W)) for k, (rl, _) in C.items() if rl.search(W[i][0]["l"])}
        D = list(kind)
        if not D:
            return keep, trim
        tree, both = STRtree([W[i][3] for i in D]), self.R["both_classes"]
        near = lambda g: kind[D[int(tree.nearest(g))]]
        txt = lambda i: {k for k, (_, rt) in C.items() if rt.search(W[i][0]["s"])}
        words = [x.upper() for x in ([both["text"]] if isinstance(both["text"], str) else both["text"]) if x]
        common = lambda i: W[i][0]["h"] in both["handles"] or any(x in W[i][0]["s"].upper() for x in words)   # ghi chú thiết kế chung
        LD, own = [i for i in keep if W[i][0]["t"] == "LEADER"], {}
        for i in keep:
            if i in LD:
                continue
            k = txt(i) if keep[i] in ("nhãn", "chữ") else set()
            if not k:
                if keep[i] == "nhãn" and LD:
                    m = min(LD, key=lambda q: Point(W[q][2][-1]).distance(W[i][1]))
                    k = {near(Point(W[m][2][0]))}
                else:
                    k = {kind[i] if i in kind else near(W[i][3])}
            if common(i):
                k = set(C)
            own[i] = k
        G = []                                   # nhãn đứng cạnh nhau là một nhóm; nhóm thuộc đầu đường dẫn gần nhất
        for i in [q for q in own if keep[q] == "nhãn"]:
            m = [g for g in G if any(W[i][1].distance(W[q][1]) < 450 for q in g)]
            G = [g for g in G if g not in m] + [sum(m, []) + [i]]
        LG = {}
        for g in G:
            if LD:
                LG.setdefault(min(LD, key=lambda q: min(W[t][1].distance(Point(W[q][2][-1])) for t in g)), []).extend(g)
        for i in LD:
            own[i] = set().union(*[set(C) if common(q) else txt(q) for q in LG.get(i, [])]) or {near(Point(W[i][2][0]))}
        keep = {i: k for i, k in keep.items() if cls in own[i]}
        return keep, [i for i in trim if i in keep]


def item_picks(J, set_name: str, item: dict, cats: dict | None = None) -> dict:
    """{hệ: [kết quả chọn]} của một mục. Mỗi dòng hồ sơ: {"src", "at": "auto" | [x, y], "mode", "cls", "layers", "optional"}."""
    from . import zones
    P, Z = Picker(J.rules, {k: J.source(k).get("skip_layers", []) for k in sources(item)}), zones.resolve(J, item["zone"], item["plan"])
    cats = cats or J.catalogs(sources(item))
    out = {}
    for sy, rows in item["pick"].items():
        out[sy] = []
        for r in rows:
            q = P.run(cats[r["src"]], r["src"], J.offset(r["src"], item["plan"], r.get("at", "auto")), Z, r.get("mode", "zone"), r.get("cls", ""), J.P.get("pipe_layers", {}).get(r.get("layers", ""), []))
            if q["H"] or q["trim"]:
                out[sy].append(q)
            elif not r.get("optional"):
                q["note"].append("không có đối tượng nào")
                out[sy].append(q)
    return out


def sources(item: dict) -> list:
    return list(dict.fromkeys(r["src"] for rows in item["pick"].values() for r in rows))
