# -*- coding: utf-8 -*-
"""Cắt mảnh từng hệ ra tệp DWG riêng (WBLOCK), gốc mảnh trùng gốc mặt bằng kiến trúc.

Mỗi nguồn chỉ mở một lần cho nhiều mảnh. Nét chạy dài được cắt tại mép vùng; khối động có khối cha vô danh được gỡ liên kết
(không gỡ thì AutoCAD thay nó bằng khối giống tên của bản khác); hệ số nét LTSCALE của nguồn được quy về bản đích.
"""
from __future__ import annotations

import hashlib
import json
import shutil

from shapely.geometry import LineString

from . import cad, geom, names

CRUMB = 50                                       # mm: mẩu ngắn hơn ở mép vùng thì bỏ
PER_RUN = 30                                     # số mảnh trong một phiên AutoCAD


def _pid(q: dict, ren: dict, k: float, ver: str) -> str:
    return q["key"] + "_" + hashlib.md5(json.dumps([q["H"], q["cut"], q["o"], ren, k, ver], sort_keys=True).encode()).hexdigest()[:12]


def trims(cat: dict, q: dict, zone, margin: float) -> list:
    """[(handle, lớp, đỉnh theo toạ độ mặt bằng)] của các nét dài sau khi cắt theo vùng nới `margin`."""
    if not q["trim"]:
        return []
    E, (ox, oy), Z, out = {e["h"]: e for e in cat["e"]}, q["o"], zone.buffer(margin, join_style=2), []
    for h in q["trim"]:
        e = E[h]
        for c in geom.cut([(p[0] - ox, p[1] - oy) for p in e.get("f") or e["v"]], Z):
            if LineString(c).length >= CRUMB:
                out.append((h, e["l"], [(round(x, 4), round(y, 4)) for x, y in c]))
    return out


def _static(cat: dict, handles) -> list:
    """Khối động mà khối cha cũng vô danh."""
    H = set(handles)
    return [e["h"] for e in cat["e"] if e["h"] in H and e["n"].startswith("*") and "parent" in cat["blk"].get(e["n"], {}) and cat["blk"][e["n"]]["parent"] is not None and (cat["blk"][e["n"]]["parent"] or "*").startswith("*")]


def _script(cat: dict, key: str, jobs: list, R: dict, U: dict, alias: dict, k: float) -> list:
    L = ['(setvar "CTAB" "Model")', cad.cmd("_.UCS", "_W"), cad.OPEN_LAYERS] + names.commands(cat, key, R, U, alias)
    st = _static(cat, [h for q, _ in jobs for h in q["H"]])
    if st:
        L += ["(setq SN 0)", "(defun st (h / g x n b) (setq g (entget (handent h)) x (cdr (assoc 360 (member '(102 . \"{ACAD_XDICTIONARY\") g))) n (cdr (assoc 2 g))) (if (and x (dictsearch x \"AcDbBlockRepresentation\")) (progn (dictremove x \"AcDbBlockRepresentation\") (setq SN (1+ SN))))"
              " (setq b (cdr (assoc 330 (entget (tblobjname \"BLOCK\" n))))) (entmod (append (entget b) (list (list -3 (list \"AcDbBlockRepBTag\"))))))"]
        L += [f'(st "{h}")' for h in st]
    L += [cad.PROPS, "(defun ln (e x y u v) (entmake (append (list '(0 . \"LINE\")) (pr e) (list (list 10 x y 0.0) (list 11 u v 0.0)))) (ssadd (entlast) SS))",
          "(defun pl (e l / w) (setq w (assoc 43 (entget e))) (entmake (append (list '(0 . \"LWPOLYLINE\") '(100 . \"AcDbEntity\")) (pr e) (list '(100 . \"AcDbPolyline\") (cons 90 (length l)) '(70 . 0)) (if w (list w)) (mapcar '(lambda (p) (cons 10 p)) l))) (ssadd (entlast) SS))"]
    scale = "(setq j 0) (repeat (sslength SS) (setq x (entget (ssname SS j)) j (1+ j) o (cdr (assoc 48 x))) (entmod (if o (subst (cons 48 (* %s o)) (assoc 48 x) x) (append x (list (cons 48 %s))))))"
    for q, out in jobs:
        ox, oy = q["o"]
        L += cad.pick_set("SS", q["H"])
        for h, _, v in q["cut"]:
            co = [(x + ox, y + oy) for x, y in v]
            if len(co) == 2:
                L.append(f'(ln (handent "{h}") {co[0][0]:.5f} {co[0][1]:.5f} {co[1][0]:.5f} {co[1][1]:.5f})')
            else:
                L += cad.points("q", co) + [f'(pl (handent "{h}") q)']
        L.append(f'(princ (strcat "\\nPART {out.stem} " (itoa (sslength SS))))')
        if k != 1:
            L.append(scale % (f"{k:.6f}", f"{k:.6f}"))
        L += [f'(command "_.-WBLOCK" {cad.lit(out)} "" "_non" "{ox:.5f},{oy:.5f}" SS "")', cad.cmd("_.OOPS")]
        if k != 1:
            L.append(scale % (f"{1 / k:.6f}", "1.0"))
    return L


def build(J, picks: dict, zones: dict, R: dict, uses: dict) -> dict:
    """picks = {mã mục: {hệ: [kết quả chọn]}}. Ghi thêm "part" (tệp DWG) vào từng kết quả chọn. Trả {"new", "reused", "bad"}."""
    from . import __version__
    todo, stat = {}, dict(new=0, reused=0, bad=[])
    keys = {q["key"] for p in picks.values() for v in p.values() for q in v}
    cats = J.catalogs(keys)
    for it, p in picks.items():
        for v in p.values():
            for q in v:
                c = cats[q["key"]]
                q["cut"] = trims(c, q, zones[it], J.rules["trim_margin"])
                if not q["H"] and not q["cut"]:
                    q["part"] = None
                    continue
                k = c["lts"] / J.ltscale
                pid = _pid(q, R.get(q["key"], {}), k, c["sha"][:12] + __version__)
                f = J.work / "manh" / f"{pid}.dwg"
                q["part"] = str(f)
                if f.is_file():
                    stat["reused"] += 1
                else:
                    todo.setdefault((q["key"], k), {}).setdefault(pid, (q, f))
    jobs, meta = [], {}
    for (key, k), P in todo.items():
        for i, grp in enumerate(cad.chunks(list(P.values()), PER_RUN)):
            tag = f"cat_{key}_{i}"
            src = J.work / "tam" / f"{tag}.dwg"
            shutil.copyfile(J.stem(key).with_suffix(".dwg"), src)
            jobs.append((src, _script(cats[key], key, grp, R, uses[key], J.rules["font_alias"], k), tag, 300))
            meta[tag] = (key, grp)
    for r in cad.many(jobs):
        key, grp = meta[r.tag]
        n = dict(r.find(r"^PART (\S+) (\d+)"))
        for q, f in grp:
            want = len(q["H"]) + len(q["cut"])
            if not r.ok or not f.is_file() or int(n.get(f.stem, -1)) != want:
                stat["bad"].append(f"{key}: mảnh {f.stem} lấy {n.get(f.stem, 0)}/{want} đối tượng" + ("" if r.ok else f" ({r.status})\n{r.tail(6)}"))
                f.unlink(missing_ok=True)
            else:
                stat["new"] += 1
        (J.work / "tam" / f"{r.tag}.dwg").unlink(missing_ok=True)
    return stat
