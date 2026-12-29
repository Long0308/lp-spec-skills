# -*- coding: utf-8 -*-
"""Kiểm độc lập một bộ đã ghép: đọc lại tệp DWG thành phẩm, so từng đối tượng với bản vẽ nguồn.

Kiểm: đủ đối tượng, đúng vị trí, đúng chữ, phông, màu, kiểu nét; không có đối tượng lạ; lớp và khối đổi tên vẫn giữ nội dung;
xref đúng đường dẫn và đủ số lần chèn; nét kiến trúc trong ranh không mất; layout đúng tên. Không dùng lại kết quả đếm của bước dựng.
"""
from __future__ import annotations

import collections
import hashlib
from pathlib import Path

from shapely.geometry import Point
from shapely.prepared import prep

from . import build, catalog, geom, grid, names, pick, host, zones
from .project import Project

TOL = 1.5                                        # mm


def _props(c: dict, e: dict, ren=None, k: float = 1.0) -> list:
    """Những gì người xem thấy ở một đối tượng, không phụ thuộc tên đã đổi."""
    low = c.setdefault("_low", {})
    st = low.setdefault("sty", {x.lower(): v for x, v in c["sty"].items()})
    lt = low.setdefault("lt", {x.lower(): v for x, v in c["lt"].items()})
    n = e["n"]
    return [" ".join(e.get("s", "").split()), e.get("c", 256), "*" if n.startswith("*") else (ren(n) if ren else n).lower(), sorted(str(st.get(x.lower(), "?")[:2]) for x in e.get("sty", [])), str(lt.get(e.get("lt", "").lower(), e.get("lt", "").upper())), round(e.get("ls", 1.0) * k, 3)]


def _box(e):
    return e.get("k") or e["b"] or ([*e["i"], *e["i"]] if "i" in e else [0, 0, 0, 0])


def _lens(d, Q, drop: set) -> collections.Counter:
    o, pQ = collections.Counter(), prep(Q)
    for e, la in geom.visible(d, d.modelspace(), skip=("DIMENSION",)):   # AutoCAD vẽ lại đường kích thước khi tách khối
        if la in drop:
            continue
        v = geom.points(e, .5)
        if v is not None:
            o[la] += geom.clipped(v, Q, pQ)
    return o


def _inner(J, key: str, names_: set) -> set:
    """Mọi chữ nằm bên trong các khối đã lấy (kể cả khối lồng nhau, thuộc tính)."""
    d, out, seen = geom.read(J.stem(key).with_suffix(".dxf")), set(), set()
    todo = list(names_)
    while todo:
        n = todo.pop()
        if n in seen or n not in d.blocks:
            continue
        seen.add(n)
        for e in d.blocks.get(n):
            if e.dxftype() == "INSERT":
                todo.append(e.dxf.name)
                out.add(" ".join("|".join(a.dxf.text for a in e.attribs).split()).upper())
            elif e.dxftype() in ("TEXT", "MTEXT"):
                out.add(" ".join(geom.text_of(e).split()).upper())
    return out


def missed(J, it: dict, picks: dict, Z) -> list:
    """Ghi chú, nhãn trong bản nguồn nằm trong vùng hoặc có mũi tên chỉ vào vùng mà không hệ nào lấy. Rỗng là đủ.
    Nhãn của hệ khác vẽ nhờ trên bản này (chia theo "cls") chỉ tính là sót khi chữ đó không có ở khung nào."""
    P, Q, got, at, out = pick.Picker(J.rules, {k: J.source(k).get("skip_layers", []) for k in pick.sources(it)}), prep(Z.buffer(-50)), collections.defaultdict(set), {}, []
    for v in picks.values():
        for q in v:
            got[q["key"], tuple(q["o"])] |= set(q["H"]) | set(q["trim"])
    for sy, rows in it["pick"].items():
        for r in rows:
            if r.get("mode", "zone") != "pipe":  # dòng "pipe" chỉ bổ sung ống, ghi chú đã lấy ở dòng chính
                at.setdefault((r["src"], tuple(J.offset(r["src"], it["plan"], r.get("at", "auto")))), (sy, r))
    word = lambda e: " ".join(e.get("s", "").split()).upper()
    inner = None
    shown = {word(e) for k in {k for k, _ in got} for e in J.catalogs([k])[k]["e"] if any(e["h"] in v for (a, _), v in got.items() if a == k)}
    for (key, o), (sy, r) in at.items():
        c = J.catalogs([key])[key]
        P.mark(c)
        off, H = set(c["off"]), {e["h"]: e for e in c["e"]}
        G = got[key, o] | set().union(*[v for (k, p), v in got.items() if k == key and max(abs(a - b) for a, b in zip(p, o)) < 1])
        if r.get("cls"):                         # hai hệ vẽ chung một bản: ghi chú của hệ kia không phải là sót
            q = P.run(c, key, o, Z, "zone")
            for h in set(q["H"] + q["trim"]) - G:
                if (s := word(H[h])) and s not in shown:
                    if inner is None:            # chữ có thể nằm trong một khối lớn đã lấy nguyên
                        inner = set().union(*[_inner(J, k, {e["n"] for e in J.catalogs([k])[k]["e"] if e["n"] and any(e["h"] in v for (a, _), v in got.items() if a == k)}) for k in {k for k, _ in got}])
                    if s in inner:
                        continue
                    out.append(f"{sy}: {H[h]['t']} '{s[:60]}' ({key} {h}), thuộc hệ khác vẽ chung bản này")
            G |= set(q["H"]) | set(q["trim"])
        for e in c["e"]:
            if e["h"] in G or e["t"] not in ("TEXT", "MTEXT", "LEADER", "MULTILEADER") or P.dropped(e, key, off) or not e["b"]:
                continue
            v = e.get("f") or e.get("v")
            p = v[0] if e["t"] == "LEADER" and v else ((e["b"][0] + e["b"][2]) / 2, (e["b"][1] + e["b"][3]) / 2)
            if Q.contains(Point(p[0] - o[0], p[1] - o[1])) and (e["t"] == "LEADER" or e.get("s", "").strip()):
                s = e.get("s") or H.get(e.get("a"), {}).get("s", "")
                if not s and v:                  # đường dẫn không gắn chữ: nêu nhãn đứng ở đuôi đường dẫn
                    s = next((x["s"] for x in c["e"] if x["b"] and x.get("s", "").strip() and x["b"][0] - 500 < v[-1][0] < x["b"][2] + 500 and x["b"][1] - 500 < v[-1][1] < x["b"][3] + 500), "")
                out.append(f"{sy}: {e['t']} '{' '.join(s.split())[:60]}' ({key} {e['h']})")
    return out


def one(J: Project, set_name: str, i: str, where=None) -> dict:
    """`where`: thư mục gốc chứa bộ (mặc định thư mục dựng thử; đưa thư mục dự án vào để kiểm bộ đã giao)."""
    m = build.ledger(J, set_name, i)
    it = J.items(set_name, [i])[i]
    base = Path(where or J.out())
    dwg, xf = base / m["names"]["dwg"], base / m["names"]["ref"]
    tag = hashlib.md5(str(dwg).encode()).hexdigest()[:10]
    C = catalog.ensure([(f"b_{tag}", dwg, J.work / "kiem", []), (f"x_{tag}", xf, J.work / "kiem", [])], 2)
    c, x = C[f"b_{tag}"], C[f"x_{tag}"]
    F = m["frame"]
    skip = {F["layer"].lower(), "ten-he", "diem-goc-revit", grid.LAYER.lower(), grid.NAMES.lower()}
    got, bad = collections.defaultdict(list), []
    for e in c["e"]:
        if not e.get("x") and e["l"].lower() not in skip:
            got[e["t"], e["l"].lower()].append(e)
    src = J.catalogs(sorted({q["key"] for v in m["picks"].values() for q in v}))
    for k, s in m["inputs"].items():
        if (J.catalogs([k])[k])["sha"] != s:
            return dict(id=i, ok=False, problems=[f"bản nguồn {k} đã đổi sau khi dựng: dựng lại rồi mới kiểm"], objects=0)

    def take(L, w, P, c2, e, dx, dy):
        near = [n for n, g in enumerate(L) if max(abs(a - b) for a, b in zip(_box(g), w)) <= TOL]
        if not near and e.get("i") and e.get("vb"):   # khung bao tính nhanh của khối xoay sai vài mm: so điểm chèn và khung nét nhìn thấy, cùng dung sai
            u = [*e["i"], *e["vb"]]
            u = [z + (dx, dy)[j % 2] for j, z in enumerate(u)]
            near = [n for n, g in enumerate(L) if g.get("i") and g.get("vb") and max(abs(a - b) for a, b in zip([*g["i"], *g["vb"]], u)) <= TOL]
        return next((n for n in near if _props(c2, L[n]) == P), near[0] if near else None)

    n = cut = 0
    near = zones.resolve(J, it["zone"], it["plan"]).buffer(J.rules["trim_margin"], join_style=2)
    pnear = prep(near)
    shift, seen = 0.0, set()
    for s, v in m["picks"].items():
        fx, fy = F["off"][s]
        for q in v:
            sc, key = src[q["key"]], q["key"]
            E = {e["h"]: e for e in sc["e"]}
            dx, dy, k = fx - q["o"][0], fy - q["o"][1], sc["lts"] / J.ltscale
            ren = lambda name, key=key: names.renamed(m["rename"], key, "blk", name)
            for h in q["H"]:
                e = E[h]
                n += 1
                b = _box(e)
                w = [b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy]
                la = names.renamed(m["rename"], key, "lay", e["l"])
                L, P = got[e["t"], la.lower()], _props(sc, e, ren, k)
                j = take(L, w, P, c, e, dx, dy)
                if j is None and e["t"] == "HATCH":  # khung bao hatch xấp xỉ, nới cho hatch cong
                    j = min(range(len(L)), key=lambda u: max(abs(a - z) for a, z in zip(_box(L[u]), w)), default=None)
                    j = j if j is not None and max(abs(a - z) for a, z in zip(_box(L[j]), w)) < 60 else None
                if j is None:
                    bad.append(f"{s}: thiếu {e['t']} lớp {e['l']} (handle {h} ở {key})")
                    continue
                g = L.pop(j)
                G = _props(c, g)
                d = max(abs(a - z) for a, z in zip(_box(g), w))
                shift = max(shift, d) if e["t"] != "HATCH" and d <= TOL else shift
                if G != P:
                    d = [f"{a} -> {z}" for a, z in zip(P, G) if a != z][:1]
                    bad.append(f"{s}: {e['t']} {h} ở {key} khác thuộc tính: {d[0]}"[:220])
                if e["l"].lower() == "defpoints" and e.get("vb"):   # lớp này không bao giờ in, chỉ cần phần ruột ở lớp khác hiện ra y như bản nguồn
                    u = [z + (dx, dy)[t % 2] for t, z in enumerate(e["vb"])]
                    if not g.get("vb") or max(abs(a - z) for a, z in zip(g["vb"], u)) > TOL:
                        bad.append(f"{s}: khối {e['n']} ({h} ở {key}) nằm ở lớp Defpoints nhìn thấy khác bản nguồn")
                elif (key, e["l"]) not in seen:
                    seen.add((key, e["l"]))
                    a, z = names._sig(sc, "lay", e["l"]), names._sig(c, "lay", g["l"])
                    if a != z:
                        bad.append(f"{s}: lớp {e['l']} ở {key} đổi thuộc tính {a} -> {z}")
                if e["n"] and not e["n"].startswith("*") and (key, "b", e["n"]) not in seen:
                    seen.add((key, "b", e["n"]))
                    if sc["blk"].get(e["n"], {}).get("loose") != c["blk"].get(g["n"], {}).get("loose"):
                        bad.append(f"{s}: khối {e['n']} ở {key} đổi nội dung")
            left = collections.Counter()         # chiều dài đo ngay trên thành phẩm, theo từng nét nguồn
            for h, la, co in q["cut"]:
                cut += 1
                X, Y = [p[0] + fx for p in co], [p[1] + fy for p in co]
                L = got["LINE" if len(co) == 2 else "LWPOLYLINE", names.renamed(m["rename"], key, "lay", la).lower()]
                j = next((u for u, g in enumerate(L) if max(abs(a - z) for a, z in zip(_box(g), [min(X), min(Y), max(X), max(Y)])) <= TOL), None)
                if j is None:
                    bad.append(f"{s}: thiếu nét đã cắt {h} ở {key}")
                else:
                    g = L.pop(j)
                    p = g.get("f") or g.get("v") or []
                    left[h] += sum(((a[0] - z[0]) ** 2 + (a[1] - z[1]) ** 2) ** .5 for a, z in zip(p, p[1:]))
            for h in q["trim"]:                  # tính lại từ bản nguồn, không dựa vào danh sách nét cắt của bước dựng
                co = [(p[0] - q["o"][0], p[1] - q["o"][1]) for p in E[h].get("f") or E[h]["v"]]
                a, z = geom.clipped(co, near, pnear), left[h]
                if abs(a - z) > max(120, .005 * a):
                    bad.append(f"{s}: nét {h} lớp {E[h]['l']} ở {key} trong vùng dài {a / 1000:.2f} m, thành phẩm còn {z / 1000:.2f} m")
    extra = collections.Counter((t, la) for (t, la), L in got.items() for _ in L)
    bad += [f"thừa {k} {t} ở lớp {la}" for (t, la), k in extra.most_common(6)]
    xn = m["names"]["xref"]
    ins = sorted((round(e["i"][0], 2), round(e["i"][1], 2)) for e in c["e"] if e.get("x"))
    if list(c["xpath"].values()) != [f".\\Xref\\{xn}.dwg"] or ins != sorted((float(a), float(b)) for a, b in F["off"].values()):
        bad.append(f"xref kiến trúc sai: {c['xpath']} chèn {len(ins)} lần")
    if x["xpath"]:
        bad.append(f"xref kiến trúc còn link sang tệp khác: {list(x['xpath'].values())[:3]}")
    bad += grid.verify(J, it["plan"], F, zones.resolve(J, it["zone"], it["plan"]), geom.read(J.work / "kiem" / f"b_{tag}.dxf")) if F.get("grid_mode", "day-du") else []
    want = {o.lower() for o in build._off(J, m["rename"], m["picks"])}
    now = {o.lower() for o in c["off"] if "|" not in o}
    if now - {"khung-vp", "defpoints"} != {o for o in want - {"defpoints"} if o in {z.lower() for z in c["lay"]}}:
        bad.append(f"lớp tắt khác bản nguồn: {sorted(now ^ want)[:5]}")
    Z, drop = zones.resolve(J, it["zone"], it["plan"]), set(J.rules["arch_drop_layers"])
    Q = Z.buffer(-65)
    A, B = _lens(geom.read(J.stem("=" + it["plan"]).with_suffix(".dxf")), Q, drop), _lens(geom.read(J.work / "kiem" / f"x_{tag}.dxf"), Q, drop)
    bad += [f"kiến trúc lớp {k}: {A[k] / 1000:.2f} m thành {B[k] / 1000:.2f} m" for k in set(A) | set(B) if abs(A[k] - B[k]) > max(5, .0005 * A[k])]
    b = [e["b"] for e in x["e"] if e["b"]]
    zb = Z.bounds
    if b and (min(q[0] for q in b) < zb[0] - 2500 or min(q[1] for q in b) < zb[1] - 2500 or max(q[2] for q in b) > zb[2] + 2500 or max(q[3] for q in b) > zb[3] + 2500):
        bad.append("xref kiến trúc còn phần nằm ngoài ranh")
    return dict(id=i, tag=tag, ok=not bad, objects=n, cut=cut, shift=round(shift, 2), arch_m=round(sum(A.values()) / 1000), axes=len(F["axes"]), missed=missed(J, it, m["picks"], Z), problems=bad)


def _job(a: tuple) -> dict:
    prof, root, work, s, i, where = a
    try:
        J = Project(prof, root, work)
        r = one(J, s, i, where)
        for f in (J.work / "kiem").glob(f"?_{r.pop('tag', '-')}*"):
            f.unlink(missing_ok=True)            # tệp đọc lại chỉ dùng một lần, dọn cho đỡ tốn ổ đĩa
        return r
    except Exception as x:                       # một mục hỏng không làm mất kết quả các mục khác
        return dict(id=i, ok=False, objects=0, problems=[f"{type(x).__name__}: {x}"])


def many(J: Project, set_name: str, only=None, where=None) -> list:
    return host.pmap(_job, [(str(J.path), str(J.root), str(J.work.parent), set_name, i, None if where is None else str(where)) for i in J.items(set_name, only)], 6, 2.0)
