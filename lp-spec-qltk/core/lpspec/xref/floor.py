# -*- coding: utf-8 -*-
"""Bản vẽ mặt bằng tổng thể của một tầng: xref mặt bằng kiến trúc còn sống, một layout cả tầng và một layout cho từng vùng.

  mặc định     link tương đối tới tệp trong thư mục Xref của hồ sơ: kiến trúc phát hành bản mới thì bản vẽ tự theo
  `bind`       bản độc lập: gộp hẳn xref vào tệp (kiểu Insert, giữ tên lớp gốc), gửi đi không cần kèm tệp nào
Bản link chỉ mở đúng khi nằm tại chỗ giao, nên bước dựng thử in PDF bằng bản chép xref đặt cạnh.
"""
from __future__ import annotations

import hashlib
import os
import shutil
from pathlib import Path

from . import cad, zones
from .cad import cmd, lit, pt, text

FOLDER = "MAT BANG"


def _fit(b, scales, w=812.0, h=520.0) -> int:
    return next((k for k in scales if (b[2] - b[0]) / k <= w and (b[3] - b[1]) / k <= h), scales[-1])


def make(J, plan: str, set_name: str | None = None, bind: bool = False) -> dict:
    """set_name: bộ có các vùng (căn) cần layout riêng. Trả {"dwg", "layouts", "audit", "pdf", ...}."""
    src = J.plan_file(plan)
    c = J.catalogs(["=" + plan])["=" + plan]
    B = [e["b"] for e in c["e"] if e["b"]]
    if not B:
        raise cad.CadError(f"Mặt bằng {plan} không có đối tượng nào")
    lo = sorted(b[0] for b in B), sorted(b[1] for b in B)
    hi = sorted(b[2] for b in B), sorted(b[3] for b in B)
    k = len(B) // 200                            # bỏ 0,5% đối tượng lạc xa ở mỗi phía
    full = [lo[0][k], lo[1][k], hi[0][-1 - k], hi[1][-1 - k]]
    pages = [(f"Mặt bằng tầng {plan}", [full[0] - 800, full[1] - 800, full[2] + 800, full[3] + 800], [100, 125, 150, 200, 250, 300, 400, 500])]
    if set_name:
        seen = set()
        for i, it in J.items(set_name).items():
            if it["plan"] == plan and it["zone"] not in seen:
                seen.add(it["zone"])
                z = zones.resolve(J, it["zone"], plan).bounds
                nm = J.names(set_name, it)
                pages.append((nm["file"], [z[0] - 600, z[1] - 600, z[2] + 600, z[3] + 600], [25, 50, 75, 100, 125, 150]))
    name = f"Mặt bằng tầng {plan}" + (" - bản độc lập" if bind else " - link xref")
    d = Path(FOLDER)
    out = J.out() / d / f"{name}.dwg"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.unlink(missing_ok=True)
    W = J.work / "tam" / ("mb_" + hashlib.md5(f"{plan}|{bind}".encode()).hexdigest()[:8])
    rel = os.path.relpath(src, J.root / d)       # luôn bắt đầu bằng ..\\ vì bản vẽ nằm trong thư mục MAT BANG
    base = W / d / "khung.dwg"                   # dựng lại đúng cây thư mục tương đối, để AutoCAD nhận đường dẫn link
    xf = Path(os.path.normpath(W / d / rel))
    for f in (base, xf):
        f.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(J.template, base)
    shutil.copyfile(src, xf)
    L = ['(setvar "INSUNITS" 4)', '(setvar "CTAB" "Model")', f'(setvar "LTSCALE" {J.ltscale:g})', '(setvar "VISRETAIN" 1)', '(setvar "OSMODE" 0)', cmd("_.-STYLE", "TN_TITLE", "Arial", "0", "1", "0", "_N", "_N"), cmd("_.-LAYER", "_M", "KT-XREF", ""),
         cmd("_.-XREF", "_A", str(xf), "_non", "0,0", "1", "1", "0")]
    if bind:
        L += ['(setvar "BINDTYPE" 1)', cmd("_.-XREF", "_B", src.stem)]
        L += [f'(if (tblsearch "LAYER" {lit(x)}) (command "_.-LAYER" "_OFF" {lit(x)} ""))' for x in c["off"] + J.rules["arch_off_layers"]]
    else:
        L += [cmd("_.-LAYER", "_OFF", f"*|{x}", "") for x in J.rules["arch_off_layers"]]
    L += [cmd("_.-LAYER", "_S", "0", ""), cmd("_.-LAYER", "_M", "TEN-HE", "_C", "7", "", "_M", "KHUNG-VP", "_P", "_N", "", ""), cmd("_.ZOOM", "_E"), cad.VIEWPORT,
          '(setq T0 nil) (foreach d (dictsearch (namedobjdict) "ACAD_LAYOUT") (if (and (= (car d) 3) (/= (cdr d) "Model")) (setq T0 (cons (cdr d) T0))))', "(setq T1 (car T0))"]
    L += [f'(command "_.-LAYOUT" "_C" T1 {lit(n)})' for n, *_ in pages] + ['(foreach x T0 (command "_.-LAYOUT" "_D" x))', '(if (dictsearch (cdr (assoc -1 (dictsearch (namedobjdict) "ACAD_LAYOUT"))) "Layout1") (command "_.-LAYOUT" "_D" "Layout1"))']
    sc = {}
    for n, b, S in pages:
        k = sc[n] = _fit(b, S)
        w, h = min(812, (b[2] - b[0]) / k), min(520, (b[3] - b[1]) / k)
        cx, cy = 420.5, 315.0
        L += [f'(setvar "CTAB" {lit(n)})', cmd("_.-LAYER", "_S", "KHUNG-VP", ""), f"(vp {cx - w / 2:.2f} {cy - h / 2:.2f} {cx + w / 2:.2f} {cy + h / 2:.2f} {(b[0] + b[2]) / 2:.2f} {(b[1] + b[3]) / 2:.2f} {h * k:.2f})",
              cmd("_.-LAYER", "_S", "TEN-HE", ""), cmd("_.RECTANG", "_non", pt(12, 10), "_non", pt(829, 584)), cmd("_.LINE", "_non", pt(12, 42), "_non", pt(829, 42), ""),
              text("TN_TITLE", "_ML", 19, 31, 7, f"{n.upper()} - KIẾN TRÚC - TỈ LỆ 1:{k}"), text("TN_TITLE", "_ML", 19, 18.5, 3.2, f"Nguồn: {src.stem}" + (f". {J.P['issue']}" if J.P.get("issue") else ""))]
    L += [cmd("_.-LAYER", "_S", "0", ""), cmd("_.AUDIT", "_Y"), cmd("_.AUDIT", "_Y"), '(setvar "CTAB" "Model")', cmd("_.ZOOM", "_E")]
    pdf = [W / f"in_{i}.pdf" for i in range(len(pages))]
    for p in pdf:
        p.unlink(missing_ok=True)
    for (n, *_), p in zip(pages, pdf):
        L += [f'(setvar "CTAB" {lit(n)})', f'(command "_.-PLOT" "_N" "" "" "" {lit(p)} "_N" "_Y")']
    L += ['(setvar "CTAB" "Model")'] + ([] if bind else [cmd("_.-XREF", "_P", src.stem, rel)]) + [cmd("_.SAVEAS", "2018", str(out))]
    r = cad.run(base, L, "khung", 400)
    au = [int(x) for x in r.find(r"Total errors found (\d+)")]
    ok = r.ok and out.is_file() and bool(au) and au[-1] == 0 and all(p.is_file() and p.stat().st_size > 3000 for p in pdf)
    xf.unlink(missing_ok=True)
    return dict(id=plan, ok=ok, dwg=str(out), xref=None if bind else rel, layouts=[n for n, *_ in pages], scales=sc, audit=au, pdf=[str(p) for p in pdf], seconds=round(r.seconds), problem="" if ok else r.tail(8))
