# -*- coding: utf-8 -*-
"""Ghép một bộ: một DWG có nhiều khung, mỗi khung một hệ, cùng dùng một xref kiến trúc đã cắt.

Căn hộ (4 khung) và hành lang (10 khung) đi chung một đường; khác nhau chỉ ở mục "frame" và "sheet" của bộ trong hồ sơ dự án.
Khung thứ nhất nằm đúng toạ độ kiến trúc; các khung còn lại dời đi, độ dời link Revit in ngay trong khung.
"""
from __future__ import annotations

import json
import math
import re
import shutil
from datetime import date

from shapely.geometry import box

from . import __version__, arch, cad, grid, names, parts, pick, zones
from .cad import cmd, lit, pt, text


def _frame(J, S: dict, item: dict, zone, picks: dict) -> dict:
    """Giới hạn khung, bước khung, điểm gốc trục."""
    F, G = {**S["frame"], **item.get("frame", {})}, J.P.get("grid")   # mục có thể ghim khung riêng để độ dời link Revit không đổi
    x0, y0, x1, y1 = zone.bounds
    g = None
    if G:
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        nx, ny = F.get("grid") or (min(G["x"], key=lambda k: abs(G["x"][k] - cx)), min(G["y"], key=lambda k: abs(G["y"][k] - cy)))
        g = (nx, ny, float(G["x"][nx]), float(G["y"][ny]))
    gm = grid.mode(F)
    A = grid.axes(J, item["plan"]) if gm else []
    g = g or grid.reference(A, (x0 + x1) / 2, (y0 + y1) / 2)
    st, note = F.get("strip", 1000), []
    if F["limits"] == "auto":                    # vừa vùng + mọi thứ vẽ cho vùng + điểm giao trục
        E = [q["ext"] for v in picks.values() for q in v if q["ext"]]
        lo = lambda i, base: min([base] + [max(e[i], base - 9000) for e in E])
        hi = lambda i, base: max([base] + [min(e[i], base + 9000) for e in E])
        gx, gy = (g[2], g[3]) if g else ((x0 + x1) / 2, (y0 + y1) / 2)
        a, b = min(lo(0, x0), gx - 400) - 300, max(hi(2, x1), gx + 1000) + 300
        c, d = min(lo(1, y0), gy - 400) - 300, max(hi(3, y1), gy + 400) + 300
        mw, mh = F.get("min", [18000, 12000])
        up = lambda v, m: max(m, math.ceil(v / 1000) * 1000)
        w, h = up(b - a, mw), up(d - c, mh)
        cx, cy = round((a + b) / 2, -1), round((c + d) / 2, -1)
        L = [cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2]
    else:
        L = [float(v) for v in F["limits"]]
        w, h = w0, h0 = L[2] - L[0], L[3] - L[1]         # khung bao dài gấp nhiều lần khung là khối có khung bao sai, không phải nội dung
        over = max([0] + [d for w in _busy(J, zone, picks, dict(grid=None)) for b in [w.bounds] if max(b[2] - b[0], b[3] - b[1]) < 5 * max(w0, h0) for d in (L[0] - b[0], L[1] - b[1], b[2] - L[2], b[3] - L[3])])
        if over > 50:
            note.append(f"nội dung vượt khung đã ghim {over:.0f} mm, xem ảnh in")
    pitch = F.get("pitch") or [max(20000, math.ceil((w + 600) / 10000) * 10000), max(20000, math.ceil((h + st + 600) / 10000) * 10000)]
    n = F.get("cols", 2)
    off = {s[0]: [(i % n) * pitch[0], (i // n) * pitch[1]] for i, s in enumerate(S["systems"])}
    return dict(axes=A, grid_mode=gm, limits=L, note=note, strip=st, off=off, grid=g, text=F.get("text", [550, 320, 180]), mark=F.get("mark", [150, 160]), layer=F.get("layer", "KHUNG-HE"))


def _scale(S: dict, F: dict, nm: dict) -> tuple:
    """(tỉ lệ lớn nhất xếp vừa tờ, số cột, số hàng, viền, dải tên)."""
    Q = S.get("sheet", {})
    (tc, tr), B, SS = Q.get("tile", [2, 2]), Q.get("border", [12, 10, 829, 584]), Q.get("strip", 42)
    w0, h0 = F["limits"][2] - F["limits"][0], F["limits"][3] - F["limits"][1] + F["strip"]
    SC = next((k for k in Q.get("scales", [50, 75, 100, 125, 150, 200]) if tc * w0 / k + 2 * (tc - 1) <= B[2] - B[0] - 4 and tr * h0 / k + 2 * (tr - 1) <= B[3] - SS - 6), None)
    if SC is None:
        raise ValueError(f"{nm['file']}: khung quá lớn so với tờ A1, thêm tỉ lệ vào sheet.scales")
    return SC, tc, tr, B, SS


def _busy(J, zone, picks: dict, F: dict) -> list:
    """Mọi thứ bóng trục không được đè lên: nét và ghi chú của tất cả các hệ, vùng kiến trúc, điểm gốc trục."""
    out = [zone]
    if g := F["grid"]:
        out.append(box(g[2] - 400, g[3] - 400, g[2] + (400 if F.get("grid_mode") == "gon" else 1400), g[3] + 500))
    for v in picks.values():
        for q in v:
            H, (ox, oy) = set(q["H"] + q["trim"]), q["o"]
            for e in J.catalogs([q["key"]])[q["key"]]["e"]:
                if e["h"] in H and (w := pick._wrap(e, ox, oy, True)) is not None:
                    out.append(w[3] if w[3] is not None and e["t"] in ("LINE", "LEADER", "LWPOLYLINE") else w[1])
    return out


def _source_line(J, S: dict, item: dict, systems: list) -> str:
    T = [J.source(r["src"]).get("label", r["src"]) for s in systems for r in item["pick"].get(s, [])]
    p = J.plan_file(item["plan"]).stem
    return "Nguồn: " + ", ".join(dict.fromkeys([re.sub(r"\s+", " ", p), *T])) + (". " + J.P["issue"] if J.P.get("issue") else "")


def _script(J, S, item, nm, F, picks, zone, off_layers, xf, out, pdfs) -> tuple:
    (X0, Y0, X1, Y1), ST, FL = F["limits"], F["strip"], F["layer"]
    SC, tc, tr, B, SS = _scale(S, F, nm)
    busy = _busy(J, zone, picks, F)
    F["axes"] = grid.place_short(F["axes"], F["limits"], SC, busy, zone, F["grid"]) if F["grid_mode"] == "gon" else grid.place(F["axes"], F["limits"], SC, busy)
    SY = S["systems"]
    L = ['(setvar "ATTREQ" 0)', '(setvar "INSUNITS" 4)', '(setvar "INSUNITSDEFSOURCE" 4)', '(setvar "INSUNITSDEFTARGET" 4)', '(setvar "CTAB" "Model")', f'(setvar "LTSCALE" {J.ltscale:g})', '(setvar "VISRETAIN" 1)', '(setvar "OSMODE" 0)', '(setvar "PICKSTYLE" 0)',
         cmd("_.-STYLE", "TN_TITLE", "Arial", "0", "1", "0", "_N", "_N"),
         cmd("_.-LAYER", "_M", FL, "_C", "1", "", "_M", "TEN-HE", "_C", "7", "", "_M", "DIEM-GOC-REVIT", "_C", "6", "", "_M", "KT-XREF", "_C", "8", "", "_LW", "0.09", "", ""),
         cmd("_.-XREF", "_A", str(xf), "_non", "0,0", "1", "1", "0"), "(setq XE (entlast))"]
    L += [f'(command "_.COPY" XE "" "_non" "0,0" "_non" "{a:g},{b:g}" "")' for a, b in F["off"].values() if a or b]
    L += [cmd("_.-XREF", "_P", nm["xref"], f".\\Xref\\{nm['xref']}.dwg"), cmd("_.-LAYER", "_C", "8", "*|*", "")]
    L += [cmd("_.-LAYER", "_OFF", f"*|{x}", "") for x in J.rules["arch_off_layers"]] + [cmd("_.-LAYER", "_S", "0", "")] + grid.script(F["axes"], F["off"], SC)
    for s, _ in SY:
        a, b = F["off"][s]
        L += [f'(command "_.-INSERT" {lit("*" + q["part"])} "_non" "{a:g},{b:g}" "1" "0")' for q in picks.get(s, []) if q.get("part")]
    g = F["grid"]
    for s, name in SY:
        ox, oy = F["off"][s]
        a, b, c, e = X0 + ox, X1 + ox, Y0 - ST + oy, Y1 + oy
        mv = "KHÔNG CẦN DỜI" if not (ox or oy) else f"DỜI LINK X = {-ox:g}, Y = {-oy:g}".replace("-0,", "0,")
        if mv.endswith("-0"):
            mv = mv[:-2] + "0"
        L += [cmd("_.-LAYER", "_S", FL, ""), cmd("_.RECTANG", "_non", pt(a, c), "_non", pt(b, e)), cmd("_.LINE", "_non", pt(a, c + ST), "_non", pt(b, c + ST), ""), cmd("_.-LAYER", "_S", "TEN-HE", "")]
        m, (h1, h2, h3) = .3 * ST, F["text"]
        L += [text("TN_TITLE", "_ML", a + m, c + ST / 2, h1, name), text("TN_TITLE", "_MR", b - m, c + ST * .7, h2, nm["short"]),
              text("TN_TITLE", "_MR", b - m, c + ST * .25, h3, f"REVIT: {mv} (mm)" + (f" - ĐIỂM GỐC TRỤC {g[0]} / {g[1]}" if g else ""))]
        if g:
            px, py, (r, th) = g[2] + ox, g[3] + oy, F["mark"]
            L += [cmd("_.-LAYER", "_S", "DIEM-GOC-REVIT", ""), cmd("_.CIRCLE", "_non", pt(px, py), f"{r}"), cmd("_.LINE", "_non", pt(px - 2 * r, py), "_non", pt(px + 2 * r, py), ""), cmd("_.LINE", "_non", pt(px, py - 2 * r), "_non", pt(px, py + 2 * r), "")]
            if F["grid_mode"] != "gon":          # lưới rút gọn: tên giao điểm đã ghi ở dải dưới khung, không đè thêm chữ lên bản vẽ
                L.append(text("TN_TITLE", "_ML", px + 2.4 * r, py + 1.2 * th, th, f"{g[0]} / {g[1]}"))
    # tờ in
    w0, h0 = X1 - X0, Y1 - Y0 + ST
    groups = [SY[i:i + tc * tr] for i in range(0, len(SY), tc * tr)]
    title = lambda k, G: nm["file"] if len(groups) == 1 else f"{k + 1}. " + " + ".join(n for _, n in G)
    LN = [title(k, G) for k, G in enumerate(groups)]
    L += [cmd("_.-LAYER", "_S", "0", ""), cmd("_.-LAYER", "_M", "KHUNG-VP", "_P", "_N", "", ""), cmd("_.ZOOM", "_E"), cad.VIEWPORT]
    L += ['(setq T0 nil) (foreach d (dictsearch (namedobjdict) "ACAD_LAYOUT") (if (and (= (car d) 3) (/= (cdr d) "Model")) (setq T0 (cons (cdr d) T0))))', "(setq T1 (car T0))"]
    L += [f'(command "_.-LAYOUT" "_C" T1 {lit(n)})' for n in LN] + ['(foreach x T0 (command "_.-LAYOUT" "_D" x))', '(if (dictsearch (cdr (assoc -1 (dictsearch (namedobjdict) "ACAD_LAYOUT"))) "Layout1") (command "_.-LAYOUT" "_D" "Layout1"))']
    w, h, gap = w0 / SC, h0 / SC, 2
    for k, (n, G) in enumerate(zip(LN, groups)):
        L += [f'(setvar "CTAB" {lit(n)})', cmd("_.-LAYER", "_S", "KHUNG-VP", "")]
        tw, thh = tc * w + (tc - 1) * gap, tr * h + (tr - 1) * gap
        bx, by = (B[0] + B[2] - tw) / 2, (SS + B[3] - thh) / 2
        for i, (s, _) in enumerate(G):
            px, py, (ox, oy) = bx + (i % tc) * (w + gap), by + (i // tc) * (h + gap), F["off"][s]
            L.append(f"(vp {px:.2f} {py:.2f} {px + w:.2f} {py + h:.2f} {(X0 + X1) / 2 + ox:.2f} {(Y0 - ST + Y1) / 2 + oy:.2f} {h * SC:.2f})")
        L += [cmd("_.-LAYER", "_S", FL, ""), cmd("_.RECTANG", "_non", f"{B[0]},{B[1]}", "_non", f"{B[2]},{B[3]}"), cmd("_.LINE", "_non", f"{B[0]},{SS}", "_non", f"{B[2]},{SS}", ""), cmd("_.-LAYER", "_S", "TEN-HE", ""),
              text("TN_TITLE", "_ML", B[0] + 7, SS - 10, 7, f"{nm['title']} - {', '.join(x for _, x in G)} - TỈ LỆ 1:{SC}"), text("TN_TITLE", "_ML", B[0] + 7, B[1] + 8.5, 3.2, _source_line(J, S, item, [s for s, _ in G]))]
    L += [cmd("_.-LAYER", "_S", "0", "")] + [cmd("_.-PURGE", k, "*", "_N") for k in ("_B", "_LA", "_ST", "_D")] * 2
    L += [f'(if (tblsearch "LAYER" {lit(n)}) (command "_.-LAYER" "_OFF" {lit(n)} ""))' for n in off_layers]
    L += [cmd("_.AUDIT", "_Y")] * 2 + ['(setvar "CTAB" "Model")', cmd("_.ZOOM", "_E"), cmd("_.SAVEAS", "2018", str(out))]
    for n, p in zip(LN, pdfs(len(LN))):
        L += [f'(setvar "CTAB" {lit(n)})', f'(command "_.-PLOT" "_N" "" "" "" {lit(p)} "_N" "_Y")']
    return L, LN, SC


def prepare(J, set_name: str, items: dict) -> tuple:
    """Chọn đối tượng và lập bảng đổi tên cho một nhóm mục. -> (picks, zones, bảng đổi tên, tên đã dùng theo nguồn)"""
    J.catalogs([k for it in items.values() for k in pick.sources(it)] + ["=" + it["plan"] for it in items.values()] + ["#khung"])
    P = {i: pick.item_picks(J, set_name, it) for i, it in items.items()}
    Z = {i: zones.resolve(J, it["zone"], it["plan"]) for i, it in items.items()}
    keys = sorted({q["key"] for p in P.values() for v in p.values() for q in v})
    C, per, whole = J.catalogs(keys), [], {k: {t: set() for t in names.TABLES} for k in keys}
    for i, p in P.items():
        H = {}
        for v in p.values():
            for q in v:
                H.setdefault(q["key"], []).extend(q["H"] + q["trim"])
        u = {k: names.used(C[k], h) for k, h in H.items()}
        per.append(u)
        for k, x in u.items():
            for t in names.TABLES:
                whole[k][t] |= x[t]
    return P, Z, names.plan(C, per, J.catalogs(["#khung"])["#khung"]), whole


def _off(J, R: dict, picks: dict) -> list:
    """Lớp tắt trong nguồn thì cũng tắt trong bộ (tên sau khi đổi); lớp mà nguồn khác đang bật thì để bật."""
    on, off = set(), {}
    for v in picks.values():
        for q in v:
            c = J.catalogs([q["key"]])[q["key"]]
            o = {x.lower() for x in c["off"]}
            for n in names.used(c, q["H"] + q["trim"])["lay"]:
                m = names.renamed(R, q["key"], "lay", n)
                if n.lower() in o:
                    off[m.lower()] = m
                else:
                    on.add(m.lower())
    return sorted(m for k, m in off.items() if k not in on and k != "0")


def make(J, set_name: str, only=None) -> list:
    """Dựng các mục vào thư mục `ban-dung`. Trả một dòng kết quả cho mỗi mục; không đụng hồ sơ dự án."""
    S, I = J.set(set_name), J.items(set_name, only)
    P, Z, R, U = prepare(J, set_name, I)
    by = {}
    for i, it in I.items():
        by.setdefault(it["plan"], {})[i] = Z[i]
    A = arch.cut_plans(J, by)
    st = parts.build(J, P, Z, R, U)
    if st["bad"]:
        raise cad.CadError("Cắt mảnh chưa đủ:\n" + "\n".join(st["bad"][:8]))
    jobs, meta = [], {}
    for k, (i, it) in enumerate(I.items()):
        nm = J.names(set_name, it)
        base = J.out()
        (base / nm["dir"] / "Xref").mkdir(parents=True, exist_ok=True)
        out, xf = base / nm["dwg"], base / nm["ref"]
        shutil.copyfile(A[i]["dwg"], xf)
        out.unlink(missing_ok=True)
        F = _frame(J, S, it, Z[i], P[i])
        old = J.work / "so-cai" / f"{_safe(set_name, i)}.json"
        if old.is_file() and (was := json.loads(old.read_text(encoding="utf-8"))["frame"]["off"]) != F["off"]:
            F["note"].append(f"ĐỘ DỜI LINK REVIT ĐỔI so với lần dựng trước: {was} thành {F['off']}. Muốn giữ thì ghim frame cho mục này")
        src, tag = base / nm["dir"] / "zz-tam.dwg", "zz-tam"
        shutil.copyfile(J.template, src)
        pd = lambda n, i=i: [J.work / "tam" / f"in_{_safe(set_name, i)}_{j}.pdf" for j in range(n)]
        for p in (J.work / "tam").glob(f"in_{_safe(set_name, i)}_*.pdf"):
            p.unlink()
        L, LN, SC = _script(J, S, it, nm, F, P[i], Z[i], _off(J, R, P[i]), xf, out, pd)
        jobs.append((src, L, tag, 240))
        meta[i] = dict(set=set_name, id=i, names={a: str(b) for a, b in nm.items()}, frame=F, layouts=LN, scale=SC, picks=P[i], rename={q["key"]: R.get(q["key"], {}) for v in P[i].values() for q in v},
                       pdf=[str(p) for p in pd(len(LN))], arch=A[i], built=date.today().isoformat(), version=__version__,
                       inputs={**{q["key"]: J.catalogs([q["key"]])[q["key"]]["sha"] for v in P[i].values() for q in v}, "=" + it["plan"]: J.catalogs(["=" + it["plan"]])["=" + it["plan"]]["sha"]})
    out = []
    for (i, m), r in zip(meta.items(), cad.many(jobs)):
        d = J.out() / m["names"]["dir"]
        f = J.out() / m["names"]["dwg"]
        for x in d.iterdir():                    # tệp tạm do lượt này tạo
            if x.is_file() and x.name.startswith("zz-tam"):
                x.unlink()
        au = [int(x) for x in r.find(r"Total errors found (\d+)")]
        m["audit"], m["warnings"] = au, r.bad
        ok = r.ok and f.is_file() and not r.bad and bool(au) and au[-1] == 0 and all(_exists(p) for p in m["pdf"])
        (J.work / "so-cai" / f"{_safe(set_name, i)}.json").write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
        out.append(dict(id=i, ok=ok, dwg=str(f), xref=str(J.out() / m["names"]["ref"]), scale=m["scale"], seconds=round(r.seconds), objects={s: sum(len(q["H"]) + len(q["cut"]) for q in v) for s, v in P[i].items()},
                        layouts=len(m["layouts"]), notes=[f"{s}: {x}" for s, v in P[i].items() for q in v for x in q["note"]] + m["frame"]["note"], problem="" if ok else "; ".join(r.bad[:4]) or r.tail(8)))
    return out


def _exists(p) -> bool:
    from pathlib import Path
    return Path(p).is_file() and Path(p).stat().st_size > 1000


def _safe(set_name: str, i: str) -> str:
    from .project import slug
    return f"{set_name}__{slug(i)}"


def ledger(J, set_name: str, i: str) -> dict:
    f = J.work / "so-cai" / f"{_safe(set_name, i)}.json"
    if not f.is_file():
        from .project import ProfileError
        raise ProfileError(f"Chưa dựng {set_name} / {i}. Chạy lệnh dung trước.")
    return json.loads(f.read_text(encoding="utf-8"))
