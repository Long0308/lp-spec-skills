# -*- coding: utf-8 -*-
"""Xref kiến trúc cắt đúng ranh một vùng: chỉ còn căn đó (hoặc hành lang đó), các khu khác bị xoá.

  1. Khối nằm vắt qua ranh được tách ra từng lớp cho tới khi không còn khối nào vắt qua.
  2. Nét, đường đa tuyến, hatch được cắt đúng tại ranh; nằm ngoài thì xoá.
  3. Bỏ layout, dọn thừa, giữ nguyên trạng thái tắt của lớp gốc, audit.
Kết quả nằm trong kho `kientruc`, đặt tên theo mã băm của mặt bằng + ranh: mặt bằng không đổi thì dùng lại.
"""
from __future__ import annotations

import collections
import hashlib
import json
import shutil
from pathlib import Path

from ezdxf import path as ep
from shapely.geometry import LineString, Polygon, box
from shapely.prepared import prep

from . import cad, geom, host

LISP = [cad.PROPS,
        "(defun ln (e x y u v) (entmake (append (list '(0 . \"LINE\")) (pr e) (list (list 10 x y 0.0) (list 11 u v 0.0)))))",
        "(defun pl (e l) (entmake (append (list '(0 . \"LWPOLYLINE\") '(100 . \"AcDbEntity\")) (pr e) (list '(100 . \"AcDbPolyline\") (cons 90 (length l)) '(70 . 0)) (mapcar '(lambda (p) (cons 10 p)) l))))",
        "(defun hc (e ps / a b s g pa) (setq a nil b nil s 0) (foreach g (entget e) (cond ((and (= s 0) (= (car g) 91)) (setq s 1)) ((and (= s 1) (= (car g) 75)) (setq s 2))) (cond ((= s 0) (if (not (member (car g) '(-1 5 330 102 360))) (setq a (cons (if (= (car g) 71) '(71 . 0) g) a)))) ((= s 2) (setq b (cons g b)))))"
        " (setq pa nil) (foreach q ps (setq pa (append pa (list '(92 . 3) '(72 . 0) '(73 . 1) (cons 93 (length q))) (mapcar '(lambda (p) (list 10 (car p) (cadr p) 0.0)) q) (list '(97 . 0))))) (setq r (entmake (append (reverse a) (list (cons 91 (length ps))) pa (reverse b)))) (if (not r) (princ \"\\nHATCHFAIL\")))"]


# Tách khối: đối tượng lớp 0 và thuộc tính "theo khối" phải nhận lớp, màu, kiểu nét của khối chứa nó, nếu không nét rơi về lớp 0.
OPEN = ("(defun xp (h / e d m x q z) (if (setq e (handent h)) (progn (setq d (entget e) m (entlast)) (command \"_.EXPLODE\" e \"\")"
        " (setq x (if m (entnext m) (entnext))) (while (and x (member (cdr (assoc 0 (entget x))) '(\"ATTRIB\" \"VERTEX\" \"SEQEND\"))) (setq x (entnext x)))"
        " (while x (setq q (entget x) z nil)"
        " (if (= \"0\" (cdr (assoc 8 q))) (setq q (subst (assoc 8 d) (assoc 8 q) q) z T))"
        " (if (= 0 (cdr (assoc 62 q))) (setq q (append (subst (cond ((assoc 62 d)) ('(62 . 256))) (assoc 62 q) q) (if (assoc 420 d) (list (assoc 420 d)))) z T))"
        " (if (= \"BYBLOCK\" (strcase (cond ((cdr (assoc 6 q))) (\"\")))) (setq q (subst (cond ((assoc 6 d)) ('(6 . \"ByLayer\"))) (assoc 6 q) q) z T))"
        " (if z (entmod q)) (setq x (entnext x))))))")


def key_of(J, plan: str, zone) -> str:
    c = J.catalogs(["=" + plan])["=" + plan]
    co = [[round(x, 1), round(y, 1)] for r in geom.rings(zone) for x, y in r.tolist()]
    return hashlib.md5(json.dumps([c["sha"], co, J.rules["arch_drop_layers"], J.rules["arch_off_layers"], 2]).encode()).hexdigest()[:16]


def _dump(src: Path, W: Path, tag: str, extra: list) -> tuple:
    out, dx = W / f"{tag}.dwg", W / f"{tag}.dxf"
    for f in (out, dx):
        f.unlink(missing_ok=True)
    cad.run(src, ['(setvar "QAFLAGS" 1)', *extra, '(setvar "QAFLAGS" 0)', cad.cmd("_.SAVEAS", "2018", str(out)), cad.cmd("_.DXFOUT", str(dx), "16")], tag, 200).need()
    return out, dx


def _rect(e, cache, grow: float):
    b = geom.box(e, cache)
    return None if b is None else box(b[0] - grow, b[1] - grow, b[2] + grow, b[3] + grow)


def _open_blocks(J, plan: str, zones: dict, W: Path) -> tuple:
    """Tách các khối vắt qua ranh của bất kỳ vùng nào. -> (dwg, tài liệu ezdxf, số khối không tách được)"""
    lim = [(prep(p.buffer(-60)), prep(p.buffer(100))) for p in zones.values()]
    src = W / "vao.dwg"
    shutil.copyfile(J.stem("=" + plan).with_suffix(".dwg"), src)
    cur, dx = _dump(src, W, "t0", [cad.OPEN_LAYERS])
    prev = None
    for turn in range(1, 10):
        d, c, X = geom.read(dx), geom.bbox.Cache(), []
        for e in d.modelspace().query("INSERT"):
            if geom.is_xref(d, e.dxf.name):
                continue
            r = _rect(e, c, .5)
            if r is not None and any(i.intersects(r) and not o.contains(r) for i, o in lim):
                X.append(e.dxf.handle)
        if not X or X == prev:
            return cur, d, len(X)
        prev = X
        shutil.copyfile(cur, src)
        old = (cur, dx)
        cur, dx = _dump(src, W, f"t{turn}", [OPEN] + ["(foreach h '(" + " ".join(f'"{h}"' for h in q) + ") (xp h))" for q in cad.chunks(X, 30)])
        for f in old:
            f.unlink(missing_ok=True)
    return cur, d, len(X)


def _parts(g) -> list:
    return [x for x in getattr(g, "geoms", [g]) if not x.is_empty]


def _cut(ents: list, p, drop: set) -> tuple:
    """(handle cần xoá, dòng lệnh vẽ lại phần nằm trong, thống kê)"""
    pin, pout, p60, p1, kill, ops, n = p.buffer(-3), p.buffer(100), p.buffer(-60), p.buffer(1), [], [], collections.Counter()
    for e, b in ents:
        h, t = e.dxf.handle, e.dxftype()
        if b is None or e.dxf.layer in drop or not b.intersects(pin):
            kill.append(h)
            n["ngoài"] += 1
        elif b.within(pout):
            n["giữ"] += 1
        elif t in ("DIMENSION", "TEXT", "MTEXT") or (t == "INSERT" and not b.intersects(p60)):
            kill.append(h)
            n["ngoài"] += 1
        elif t == "INSERT":
            n["khối vắt ranh giữ nguyên"] += 1
        elif t == "HATCH":
            try:
                rings = [Polygon(v).buffer(0) for q in e.paths.rendering_paths(e.dxf.hatch_style) if len(v := [(k.x, k.y) for k in ep.from_hatch_boundary_path(q).flattening(1)]) > 2]
                g = rings[0]
                for r in rings[1:]:
                    g = g.symmetric_difference(r)
                q = [x for x in _parts(g.intersection(p)) if x.geom_type == "Polygon" and x.area > 50]
            except Exception:
                n["hatch không đọc được, giữ nguyên"] += 1
                continue
            kill.append(h)
            if q:
                ops.append("(setq hp nil)")
                for r in [r for x in q for r in (x.exterior, *x.interiors)]:
                    ops += cad.points("q", list(r.coords)[:-1]) + ["(setq hp (cons q hp))"]
                ops.append(f'(hc (handent "{h}") hp)')
                n["hatch cắt"] += 1
        else:
            try:
                v = [(k.x, k.y) for k in ep.make_path(e).flattening(0.5)]
            except Exception:
                n["không đổi được thành đường, giữ nguyên"] += 1
                continue
            kill.append(h)
            for s in _parts(LineString(v).intersection(p1)) if len(v) > 1 else []:
                if s.geom_type != "LineString" or s.length < 1:
                    continue
                co = list(s.coords)
                if len(co) == 2:
                    ops.append(f'(ln (handent "{h}") {co[0][0]:.4f} {co[0][1]:.4f} {co[1][0]:.4f} {co[1][1]:.4f})')
                else:
                    ops += cad.points("q", co) + [f'(pl (handent "{h}") q)']
                n["nét cắt"] += 1
    return kill, ops, n


def _job(a: tuple) -> dict:
    from shapely import wkt
    from .project import Project
    prof, root, work, plan, zs, workers = a
    return cut(Project(prof, root, work), plan, {k: wkt.loads(v) for k, v in zs.items()}, workers)


def cut_plans(J, by: dict) -> dict:
    """by = {mặt bằng: {mã: đa giác}}: mỗi mặt bằng một tiến trình, tổng số phiên AutoCAD vẫn trong giới hạn."""
    n = min(4, len(by))
    R = host.pmap(_job, [(str(J.path), str(J.root), str(J.work.parent), p, {k: z.wkt for k, z in zs.items()}, max(2, 8 // max(1, n))) for p, zs in by.items()], n, 3.0)
    return {k: v for r in R for k, v in r.items()}


def cut(J, plan: str, zones: dict, workers: int = cad.WORKERS) -> dict:
    """zones = {mã: đa giác}. -> {mã: {"dwg", "stat", "audit", "reused"}}"""
    R, todo = {}, {}
    D = J.work / "kientruc"
    for i, z in zones.items():
        f = D / f"{key_of(J, plan, z)}.dwg"
        m = f.with_suffix(".json")
        if f.is_file() and m.is_file():
            R[i] = dict(json.loads(m.read_text(encoding="utf-8")), dwg=str(f), reused=True)
        else:
            todo[i] = (z, f)
    if not todo:
        return R
    W = J.work / "tam" / ("kt_" + hashlib.md5("|".join([plan, *(f.stem for _, f in todo.values())]).encode()).hexdigest()[:8])
    W.mkdir(parents=True, exist_ok=True)
    dwg, d, left = _open_blocks(J, plan, {i: z for i, (z, _) in todo.items()}, W)
    c, ents = geom.bbox.Cache(), []
    for e in d.modelspace():
        t = e.dxftype()
        try:
            q = geom.bbox.extents([e], fast=t in ("INSERT", "TEXT", "MTEXT", "DIMENSION"), cache=c)
            b = box(q.extmin.x - .1, q.extmin.y - .1, q.extmax.x + .1, q.extmax.y + .1) if q.has_data else None
        except Exception:
            b = None
        ents.append((e, b))
    off = J.catalogs(["=" + plan])["=" + plan]["off"] + J.rules["arch_off_layers"]
    jobs, meta = [], {}
    for k, (i, (z, f)) in enumerate(todo.items()):
        kill, ops, n = _cut(ents, z, set(J.rules["arch_drop_layers"]))
        tag = f"cat{k}"
        src, out = W / f"{tag}.dwg", W / f"ra{k}.dwg"
        shutil.copyfile(dwg, src)
        out.unlink(missing_ok=True)
        L = ['(setvar "CTAB" "Model")', *LISP, *ops, *cad.erase(kill), cad.DROP_LAYOUTS] + [cad.cmd("_.-PURGE", "_A", "*", "_N")] * 4
        L += [f'(if (tblsearch "LAYER" {cad.lit(x)}) (command "_.-LAYER" "_OFF" {cad.lit(x)} ""))' for x in off]
        L += ['(setvar "INSBASE" (list 0.0 0.0 0.0))', '(setvar "INSUNITS" 4)', cad.cmd("_.ZOOM", "_E"), cad.cmd("_.AUDIT", "_Y"), cad.cmd("_.AUDIT", "_Y"), cad.cmd("_.SAVEAS", "2018", str(out)), '(princ (strcat "\\nNENT " (itoa (if (setq s (ssget "_X")) (sslength s) 0))))']
        jobs.append((src, L, tag, 250))
        meta[tag] = (i, f, out, n)
    for r in cad.many(jobs, workers):
        i, f, out, n = meta[r.tag]
        r.need()
        if not out.is_file():
            raise cad.CadError(f"Kiến trúc {plan} / {i}: không lưu được")
        info = dict(plan=plan, stat=dict(n), left=left, audit=[int(x) for x in r.find(r"Total errors found (\d+)")], hatch_fail=len(r.find(r"^HATCHFAIL")), entities=int((r.find(r"^NENT (\d+)") or [0])[0]), reused=False)
        shutil.copyfile(out, f)
        f.with_suffix(".json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
        R[i] = dict(info, dwg=str(f))
    for f in W.glob("*"):                        # thư mục tạm do chính hàm này tạo
        if f.suffix in (".dwg", ".dxf"):
            f.unlink(missing_ok=True)
    return R
