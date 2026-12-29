# -*- coding: utf-8 -*-
"""Danh mục của một bản vẽ nguồn: đối tượng trong Model (khung bao, khung nhìn thấy, chữ, đỉnh), khối, lớp, kiểu.

Mỗi tệp chỉ đọc một lần: kết quả cất trong thư mục làm việc theo mã băm của tệp gốc, tệp gốc đổi thì tự đọc lại.
Tệp gốc chỉ được CHÉP ra; đang mở trong AutoCAD cũng chép được.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import numpy as np

from . import cad, geom, host

FORMAT = 13                                       # đổi cấu trúc danh mục thì tăng số này
CURVES = ("LINE", "LWPOLYLINE", "POLYLINE", "ARC", "CIRCLE", "ELLIPSE", "SPLINE")


def sha(path) -> str:
    """Mã băm nội dung; trong một tiến trình chỉ đọc lại khi ngày giờ hoặc cỡ tệp đổi."""
    s = Path(path).stat()
    k = (str(path), s.st_mtime_ns, s.st_size)
    if k not in sha.cache:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            while b := f.read(1 << 20):
                h.update(b)
        sha.cache[k] = h.hexdigest()
    return sha.cache[k]


sha.cache = {}


def _wavy(e) -> bool:
    """Đường nhiều cung liên tiếp: có thể là mây hiệu chỉnh vẽ tay, cũng có thể là ống gió mềm. Chỉ để NHẮC người xem, không tự bỏ."""
    if e.dxftype() != "LWPOLYLINE" or len(e) < 8:
        return False
    return sum(1 for p in e.get_points("b") if abs(p[0]) > .2) >= .8 * (len(e) - 1)


def _blocks(d) -> dict:
    """tên khối -> chữ ký nội dung (đi vào khối lồng), khối cha của khối động vô danh, tên lớp / kiểu dùng bên trong, có phải mây hiệu chỉnh."""
    B, memo, free = {}, {}, {}
    anon = lambda n: n.startswith("*")

    def parent(n):
        br = d.blocks.get(n).block_record
        if br is None or not br.has_xdata("AcDbBlockRepBTag"):
            return None
        h = [t.value for t in br.get_xdata("AcDbBlockRepBTag") if t.code == 1005]
        p = d.entitydb.get(h[0]) if h else None
        return p.dxf.name if p is not None else ""

    def sig(n, stack=()):
        if n in memo:
            return memo[n]
        if n in stack or n not in d.blocks:
            return "-"
        rows, soft, use, sub, cloud = [], [], dict(lay=set(), sty=set(), dim=set(), lt=set()), set(), False
        for q in d.blocks.get(n):
            x, t, more = q.dxf, q.dxftype(), []
            use["lay"].add(x.layer)
            use["lt"].add(x.get("linetype", "BYLAYER"))
            v = [t, x.layer.upper(), x.get("color", 256), x.get("linetype", "").upper()]
            for f in ("start", "end", "center", "insert"):
                if x.hasattr(f):
                    p = geom.anchor(q) if f == "insert" and t in ("TEXT", "ATTDEF") else tuple(x.get(f))
                    v += [round(p[0], 1), round(p[1], 1)]
            if x.hasattr("radius"):
                v.append(round(x.radius, 1))
            if t == "LWPOLYLINE":
                v += [(round(p[0], 1), round(p[1], 1)) for p in q.get_points()]
            if "CLOUD" in x.layer.upper() or q.has_xdata("RevcloudProps"):
                cloud = True
            if t in ("TEXT", "MTEXT", "ATTDEF"):
                s = x.get("style", "Standard")
                use["sty"].add(s)
                v += [x.text if t != "MTEXT" else q.text, geom.font(d, s)[0]]
            if t == "MULTILEADER":
                s = geom.leader_style(d, q)
                use["sty"].add(s)
                more = [geom.text_of(q), geom.font(d, s)[0]]
            if t in ("DIMENSION", "LEADER"):
                use["dim"].add(x.get("dimstyle", "Standard"))
            if t == "INSERT":
                sub.add(x.name)
                inner = sig(x.name, stack + (n,))
                v += ["*" if anon(x.name) else x.name.upper(), inner]
                cloud = cloud or B.get(x.name, {}).get("cloud", False)
            rows.append(str(v + more))           # "more" không vào chữ ký nội dung bên dưới: mốc phát hành đã ghi bằng bản 1.0 so theo chữ ký đó
            v[1] = v[3] = ""                     # chữ ký "nội dung": bỏ tên lớp, tên kiểu nét, tên khối lồng
            if t == "INSERT":
                v[-2:] = [free.get(x.name, "-")]
            soft.append(str(v))
        memo[n] = hashlib.md5("|".join(sorted(rows)).encode()).hexdigest()[:16]
        free[n] = hashlib.md5("|".join(sorted(soft)).encode()).hexdigest()[:16]
        B[n] = dict(sig=memo[n], loose=free[n], sub=sorted(sub), cloud=cloud, n=len(rows), **{k: sorted(s) for k, s in use.items()})
        if anon(n):
            B[n]["parent"] = parent(n)
        return memo[n]

    for b in d.blocks:
        if not b.block.is_xref and not b.name.upper().startswith(("*MODEL", "*PAPER")):
            sig(b.name)
    return B


def _tables(d) -> dict:
    R = lambda v: [round(x, 2) for x in v] if hasattr(v, "__iter__") and not isinstance(v, str) else round(v, 2) if isinstance(v, float) else v
    skip = ("handle", "owner", "reactors", "name")
    dims = {x.dxf.name: hashlib.md5(repr(sorted((k, str(R(v))) for k, v in x.dxfattribs().items() if k not in skip and not k.endswith("handle"))).encode()).hexdigest()[:12] for x in d.dimstyles}
    return dict(lay={x.dxf.name: [abs(x.color), list(x.rgb) if x.rgb else None, geom.pattern(d, x.dxf.linetype), x.dxf.lineweight, x.is_off() or x.is_frozen(), x.dxf.linetype] for x in d.layers if "|" not in x.dxf.name},
                sty={x.dxf.name: [*geom.font(d, x.dxf.name), round(x.dxf.height, 2), round(x.dxf.oblique, 2), x.dxf.font.lower()] for x in d.styles if x.dxf.name and "|" not in x.dxf.name}, dim={k: v for k, v in dims.items() if "|" not in k},
                lt={x.dxf.name: [round(t.value, 2) for t in x.pattern_tags.tags if t.code in (40, 49)] for x in d.linetypes if "|" not in x.dxf.name})


def build(dxf: Path) -> dict:
    d = geom.read(dxf)
    off, B, c, out = geom.off_layers(d), _blocks(d), geom.bbox.Cache(), []
    frozen = {x.dxf.name.lower() for x in d.layers if x.is_frozen()}
    for e in d.modelspace():
        t, x = e.dxftype(), e.dxf
        n = x.name if t == "INSERT" else ""
        xr = bool(n) and geom.is_xref(d, n)
        o = dict(h=x.handle, t=t, l=x.layer, n=n, b=None if xr else geom.box(e, c), s=geom.text_of(e))
        if xr:
            o["x"] = [round(x.xscale, 6), round(x.yscale, 6), round(x.rotation, 6)]
        elif n and x.layer.lower() in frozen:    # khối ở lớp đóng băng ẩn cả ruột; lớp chỉ tắt thì ruột ở lớp khác vẫn hiện
            o["fz"] = 1
        if x.get("color", 256) != 256:
            o["c"] = x.color
        if abs(x.get("ltscale", 1.0) - 1) > 1e-6:
            o["ls"] = round(x.ltscale, 6)
        if t == "ARC":
            o["k"] = [x.center.x, x.center.y, x.center.x + x.radius, x.center.y + (x.end_angle - x.start_angle) % 360]
        if t in ("INSERT", "TEXT", "MTEXT"):
            o["i"] = [x.insert.x, x.insert.y]
            if t != "INSERT":
                p = geom.anchor(e)
                o["k"] = [*p, *p]
        lt = x.get("linetype", "BYLAYER")
        if lt.upper() not in ("BYLAYER", "BYBLOCK"):
            o["lt"] = lt
        if t in ("TEXT", "MTEXT"):
            o["sty"] = [x.get("style", "Standard")]
        elif t == "MULTILEADER":
            o["sty"] = [geom.leader_style(d, e)]
        elif t == "INSERT" and e.attribs:
            o["sty"] = sorted({a.dxf.get("style", "Standard") for a in e.attribs})
            o["al"] = sorted({a.dxf.layer for a in e.attribs})
        if t in ("DIMENSION", "LEADER"):
            o["dim"] = x.get("dimstyle", "Standard")
        if t == "DIMENSION" and x.get("geometry"):
            o["g"] = x.geometry
        if t == "LEADER":
            o["v"], o["a"] = [[p[0], p[1]] for p in e.vertices], x.get("annotation_handle")
        elif t in CURVES:
            if t == "LINE":
                o["v"] = [[x.start.x, x.start.y], [x.end.x, x.end.y]]
            elif t == "LWPOLYLINE":
                o["v"] = [[p[0], p[1]] for p in e.get_points("xy")]
                if e.closed or any(abs(p[0]) > 1e-9 for p in e.get_points("b")):
                    f = geom.points(e, 3)
                    o["f"] = None if f is None else np.round(f, 4).tolist()
                o["closed"] = bool(e.closed)
            else:
                f = geom.points(e, 3)
                o["f"] = None if f is None else np.round(f, 4).tolist()
            if e.has_xdata("RevcloudProps"):     # dấu AutoCAD ghi khi vẽ bằng lệnh REVCLOUD
                o["cloud"] = True
            elif _wavy(e):
                o["wavy"] = True
        elif t in ("INSERT", "MULTILEADER") and not xr:
            q = []
            for p, la in geom.visible(d, [e]):
                if la in off:
                    continue
                if p.dxftype() in ("TEXT", "MTEXT", "ATTRIB"):
                    q.append((p.dxf.insert.x, p.dxf.insert.y, p.dxf.insert.x + 1, p.dxf.insert.y + 1))
                elif (v := geom.points(p, 40)) is not None:
                    q.append((*v.min(0), *v.max(0)))
            a = np.array(q) if q else None
            o["vb"] = None if a is None else [round(float(z), 1) for z in (*a[:, :2].min(0), *a[:, 2:].max(0))]
        elif t == "DIMENSION":
            q = [v for p, la in geom.visible(d, [e]) if la not in off and (v := geom.points(p, 40)) is not None]
            a = np.vstack(q) if q else None
            o["vb"] = None if a is None else [round(float(z), 1) for z in (*a.min(0), *a.max(0))]
        if n and not xr and B.get(n, {}).get("cloud"):
            o["cloud"] = True
        out.append({k: v for k, v in o.items() if v not in (None, "") or k in ("b", "vb", "s", "n")})
    H = d.header
    return dict(format=FORMAT, e=out, blk=B, off=sorted(off), lts=H.get("$LTSCALE", 1.0), units=H.get("$INSUNITS", 0), xpath={b.name: b.block.dxf.xref_path for b in d.blocks if b.block.is_xref}, **_tables(d))


def export(src: Path, stem: Path, explode: list | None = None) -> None:
    """Chép tệp gốc thành <stem>.dwg và xuất <stem>.dxf. `explode`: tên khối gộp cả tầng cần tách ra trước (trạng thái lớp giữ như bản gốc)."""
    dwg, dxf, tmp = stem.with_suffix(".dwg"), stem.with_suffix(".dxf"), stem.with_name(stem.name + "_in.dwg")
    shutil.copyfile(src, tmp)
    for f in (dwg, dxf):
        f.unlink(missing_ok=True)
    L = []
    if explode:
        L += ['(setvar "CTAB" "Model")', '(setq LS nil l (tblnext "LAYER" T)) (while l (setq LS (cons (entget (tblobjname "LAYER" (cdr (assoc 2 l)))) LS) l (tblnext "LAYER")))', cad.OPEN_LAYERS]
        for n in explode:
            L.append(f'(setq s (ssget "_X" (list (cons 0 "INSERT") (cons 2 {cad.lit(n)}) (cons 410 "Model")))) (if s (repeat (setq i (sslength s)) (command "_.EXPLODE" (ssname s (setq i (1- i))) "")))')
        L.append("(foreach x LS (entmod x))")
        L.append(cad.cmd("_.SAVEAS", "2018", str(dwg)))
    L.append(cad.cmd("_.DXFOUT", str(dxf), "16"))
    cad.run(tmp, L, stem.name + "_xuat", 240).need()
    if not dxf.is_file():
        raise cad.CadError(f"{src.name}: không xuất được DXF")
    if explode:
        tmp.unlink(missing_ok=True)
    else:
        tmp.replace(dwg)


def _one(a: tuple) -> str:
    stem = Path(a[0])
    data = build(stem.with_suffix(".dxf"))
    data["sha"], data["explode"] = a[1], a[2]
    stem.with_suffix(".json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return stem.name


def ensure(todo: list, workers: int = 6) -> dict:
    """todo = [(khoá, tệp gốc, thư mục kho, khối cần tách)] -> {khoá: danh mục}. Chỉ làm lại tệp đã đổi."""
    need, reread, hashes = [], [], {}
    for key, src, store, explode in todo:
        stem = Path(store) / key
        stem.parent.mkdir(parents=True, exist_ok=True)
        hashes[key] = sha(src)
        j = stem.with_suffix(".json")
        if j.is_file() and stem.with_suffix(".dxf").is_file() and stem.with_suffix(".dwg").is_file():
            head = load(stem)
            if head.get("sha") == hashes[key] and head.get("explode", []) == list(explode or []):
                if head.get("format") != FORMAT:    # tệp không đổi, chỉ cấu trúc danh mục của lõi đổi: đọc lại DXF đã có
                    reread.append((key, Path(src), stem, list(explode or [])))
                continue
        need.append((key, Path(src), stem, list(explode or [])))
    if need or reread:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(host.safe_workers(min(workers, max(1, len(need))), each_gb=1.5)) as ex:
            list(ex.map(lambda n: export(n[1], n[2], n[3]), need))
        host.pmap(_one, [(str(s), hashes[k], x) for k, _, s, x in need + reread], workers)
        load.cache.clear()
    return {key: load(Path(store) / key) for key, _, store, _ in todo}


def load(stem: Path) -> dict:
    k = str(stem)
    if k not in load.cache:
        load.cache[k] = json.loads(Path(stem).with_suffix(".json").read_text(encoding="utf-8"))
    return load.cache[k]


load.cache = {}
