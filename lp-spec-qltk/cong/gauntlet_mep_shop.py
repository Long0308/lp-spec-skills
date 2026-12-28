# -*- coding: utf-8 -*-
"""CỔNG bộ shop chữa cháy và ACMV dạng CAD: đọc lại từng tệp .dxf và .dwg đã ghi, đếm lại độc lập với lõi `mep_shop`.

    python cong/gauntlet_mep_shop.py [--job <thư mục job>] [--disc fp acmv] [--workers 3] [--pdf 3] [--only <khoá> ...] [--min-dwg 3]

Mốc không lấy từ chính hàm dựng: số tuyến, mét, đầu phun, thiết bị, hệ, lớp, bề dày nét tính lại từ `tuyen/<bộ>/<khoá>.json` bằng mã viết riêng trong cổng;
chuỗi kích thước và nhãn cỡ đếm lại theo quy định (cùng ngưỡng của profile); nền và trục đọc lại từ PDF thiết kế; tệp .dwg đọc bằng bộ đọc thứ hai.

  M1  bộ tờ: bìa, danh mục, ký hiệu, thống kê, bố trí thiết bị; mỗi hệ có tuyến một tờ ống + cỡ ống (và các tờ chia phần); khổ giấy, thiết bị in, bảng nét in, in 1:1
  M2  khung nhìn: khoá, đúng kích thước vùng vẽ và tỉ lệ; tờ thiết bị ẩn ống, nhãn, kích thước; tờ ống ẩn lớp của hệ khác; tờ chia phần có mặt bằng vị trí
  M3  phần vẽ nằm lọt khung nhìn tờ tổng; các tờ chia phần phủ kín phần vẽ
  M4  khung tên từng tờ: số hiệu, tỉ lệ, khổ; tên bản vẽ đủ chữ; không chữ nào tràn ô
  M5  Model so với số đo: tuyến ống theo lớp và hai đầu từng tuyến, bề dày nét theo cỡ, hai mép ống gió, nét tim ống gió (mỗi ống gió hai mép một nét tim mảnh, kiểu Center, có đỉnh ở mọi chân gióng
      nằm trên nó), ký hiệu theo hình, tổng mét; chuỗi kích thước đếm lại độc lập
      (số lượng, tổng chiều dài theo hệ, mỗi điểm đo bám nút, trục, mặt tường hay thiết bị; chỉ ngang hoặc dọc, không đè nhau); lưới trục, kích thước trục, nền
  M6  chữ: hệ số bề rộng, kiểu chữ, cỡ chữ trong Model; mã thiết bị đủ và đúng; nhãn cỡ: đúng chữ, nằm trên đúng đoạn cùng cỡ, đủ số (ghi + bỏ = đoạn đủ điều kiện)
  M7  DWG: bộ đọc thứ hai thấy đủ layout và số đối tượng Model bằng tệp .dxf (cần AutoCAD lúc dựng); mỗi bộ môn có ít nhất `--min-dwg` tệp
  M8  bảng thống kê: số đoạn, mét, diện tích, số cái đọc lại từ chữ của layout 03 bằng số cộng lại từ dữ liệu bốc; tổng ống = tổng của bước khối lượng
  M9  lỗi cấy: hai mươi bốn kiểu hỏng trên bản sao của một tờ mỗi bộ môn, mỗi kiểu phải làm đỏ đúng mục của nó; tờ đó khi chưa cấy phải xanh (có tờ xanh thì lấy tờ xanh)
  M10 chữ không đè: chữ kích thước và nhãn cỡ không cắt nét ống, khung chữ của nhãn khác, khung chữ của kích thước khác; chỗ không tránh được phải được đếm đúng trong bảng kê (`text_clash`),
      đo lại độc lập bằng khung chữ thật của phông; phần còn vướng không quá `mep_shop.text_clash_max` (mặc định 10 %, được tối thiểu 1 chữ mỗi hệ)
  M11 bộ đọc CAD thứ hai (maiyulao-cad, Rust, đọc thẳng .dwg không cần AutoCAD) soát từng tệp, ưu tiên .dwg rồi tới .dxf: không kích thước nào ghi khác số đo (`n_wrong_value`), không chuỗi
      kích thước nào hở (`n_chain`), điểm neo không nằm trên hình nào (`n_anchor`) không quá ngưỡng `mep_shop.second_reader`; máy chưa cài công cụ thì ghi "bỏ qua, chưa cài", không xanh giả
Thoát 0 = xanh.
"""
from __future__ import annotations

import argparse
import bisect
import functools
import json
import math
import re
import shutil
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
from lpspec import cad_shopdrawing_sheet as cs, config, engines, equipment, ext_revision, mep_shop, parallel    # noqa: E402
from lpspec.engines import PT_MM                                                                   # noqa: E402

JOB = Path(r"D:\66.QLTK-SPEC\_out\prj-30_7-vs-30_11")
UNSIZED = "chưa gắn cỡ"
ROLES = ("tag", "note", "dim")
CTX: dict = {}


# ------------------------------------------------------------------ số đo mong đợi, tính lại từ dữ liệu bốc
def numbers(text: str) -> list:
    return [float(x.replace(",", ".")) for x in re.findall(r"\d+(?:[.,]\d+)?", text or "")]


def label_of(r: dict, cfg: dict) -> str:
    size = r["size"]
    if not size or size == UNSIZED:
        return ""
    code = (r["code"] or "").strip()
    if size.startswith("rộng"):
        size = "W%g (ĐO)" % numbers(size)[0]
    if not code or code in cfg["no_code_label"]:
        return size
    return f"{code} {size}" if r["cls"] == "ong_gio" else f"{code} - {size}"


def merge(legs: list, tol: float, gap: float) -> list:
    """Gộp đoạn thẳng hàng chạm nhau thành tuyến: [{hor, line, lo, hi, nodes}]. Viết riêng trong cổng, đúng quy định run_tol_mm, run_gap_mm."""
    rows = defaultdict(list)
    for a, b in legs:
        w, h = abs(a[0] - b[0]), abs(a[1] - b[1])
        if h <= tol < w:
            rows[(True, round((a[1] + b[1]) / 2 / tol))].append((min(a[0], b[0]), max(a[0], b[0]), (a[1] + b[1]) / 2))
        elif w <= tol < h:
            rows[(False, round((a[0] + b[0]) / 2 / tol))].append((min(a[1], b[1]), max(a[1], b[1]), (a[0] + b[0]) / 2))
    out = []
    for (hor, _), spans in sorted(rows.items()):
        cur = None
        for lo, hi, where in sorted(spans):
            if cur and lo <= cur["hi"] + gap:
                cur["hi"], cur["nodes"], cur["at"] = max(cur["hi"], hi), cur["nodes"] | {lo, hi}, cur["at"] + [where]
            else:
                cur = {"hor": hor, "lo": lo, "hi": hi, "nodes": {lo, hi}, "at": [where]}
                out.append(cur)
    for r in out:
        r["line"], r["nodes"] = sum(r["at"]) / len(r["at"]), sorted(r["nodes"])
    return out


def expected(job: Path, row: dict, disc: str, cfg: dict) -> dict:
    """Số đo của Model tính lại từ tuyen/<bộ>/<khoá>.json, không gọi mã dựng bản shop."""
    s = json.loads((job / "tuyen" / row["side"] / f"{row['key']}.json").read_text(encoding="utf-8"))
    d = cfg["d"]
    systems = {x["id"]: x for x in d["systems"]}
    k, height = PT_MM * s["scale"], row["page_pt"][1]
    at = lambda p: (p[0] * k, (height - p[1]) * k)
    runs = []
    for r in s["runs"]:
        a, b = at(r["line"][:2]), at(r["line"][2:])
        if math.dist(a, b) < 1e-6:
            continue
        sid = next((x["id"] for x in d["systems"] if r["flow"] in x["flows"] and (x.get("classes") is None or r["cls"] in x["classes"])), "OTHER")
        sy, code = systems[sid], (r.get("code") or "").upper()
        layer = (sy.get("by_code") or {}).get(code) or next((lay for pat, lay in sy.get("by_layer") or [] if re.search(pat, r["layer"], re.I)), None) or sy["layer"]
        nums = numbers(r["size"]) if r["size"] != UNSIZED else []
        weight = next(w for up, w in cfg["pipe_weight_mm"] if (max(nums) if nums else 0.0) <= up)
        edge = nums[0] if r["cls"] == "ong_gio" and nums and nums[0] >= 50 else None
        runs.append({"sid": sid, "layer": layer, "a": a, "b": b, "m": float(r["m"]), "size": r["size"], "code": r.get("code") or "", "cls": r["cls"], "weight": weight, "edge": edge})
    devs = []
    for item in s["dem"]:
        sid = next((sd for pat, sd in d["device_system"] if re.search(pat, item["name"], re.I)), d["systems"][0]["id"])
        shape = next((sh for pat, sh in cfg["shapes"] if re.search(pat, item["name"], re.I)), cfg["default_shape"])
        for x, y, tag, n in item["pts"]:
            devs.append({"name": item["name"], "tag": tag or "", "n": int(n), "p": at((x, y)), "sid": sid, "shape": shape, "head": bool(re.search(cfg["head_name"], item["name"])),
                         "locate": item.get("sheet") in cfg["locate_sheets"]})
    return {"s": s, "runs": runs, "devs": devs, "systems": systems, "scale": s["scale"], "at": at}


SHAPE_ENTITIES = {"dot": [("LWPOLYLINE", 2)], "ring": [("CIRCLE", 0)], "ring_x": [("CIRCLE", 0), ("LINE", 0), ("LINE", 0)], "diamond": [("LWPOLYLINE", 4)],
                  "box": [("LWPOLYLINE", 4)], "box_x": [("LWPOLYLINE", 4), ("LINE", 0), ("LINE", 0)]}


def cut(axis: tuple, on_horizontal: bool, line: float) -> float:
    (x0, y0), (x1, y1) = axis
    if on_horizontal:
        return x0 if y1 == y0 else x0 + (x1 - x0) * (line - y0) / (y1 - y0)
    return y0 if x1 == x0 else y0 + (y1 - y0) * (line - x0) / (x1 - x0)


def expect_dims(runs: list, devs: list, axes: dict, cfg: dict, ann: float, faces: tuple, sid: str) -> dict:
    """Đếm lại chuỗi kích thước của một hệ, viết riêng trong cổng.

    Tuyến thẳng hàng chạm nhau gộp thành tuyến; đầu phun bám tuyến gần nhất trong `node_snap_mm.head`, thiết bị khác trong `node_snap_mm.device`, thành nút;
    tuyến dài từ `chain_min_run_mm` mới có kích thước; mốc của chuỗi, kích thước định vị, và hai chuỗi định vị thiết bị cơ (x rồi y) theo cùng luật với kích thước của bộ shop điện.
    Trả {n, mm, runs, tied, located, points: [điểm đo hợp lệ]}.
    """
    wall_reach = cfg["wall_reach_mm"] if cfg.get("wall_ties", True) and (faces[0] or faces[1]) else 0.0
    wtol = cfg.get("wall_tol_mm", 50.0)
    through = lambda vertical, where: [pos for pos, a, b in (faces[0] if vertical else faces[1]) if a - wtol <= where <= b + wtol] if wall_reach else []
    tol, gap, least, reach, long_run = cfg["run_tol_mm"], cfg["run_gap_mm"], cfg["dim_min_mm"], cfg["grid_reach_mm"], cfg["offset_min_run_mm"]
    mine = [r for r in runs if r["sid"] == sid]
    merged = merge([(r["a"], r["b"]) for r in mine], tol, gap)
    for want, snap in ((True, cfg["node_snap_mm"]["head"]), (False, cfg["node_snap_mm"]["device"])):
        for d in (d for d in devs if d["sid"] == sid and d["head"] == want):
            best = None
            for i, r in enumerate(merged):
                off, along = (abs(d["p"][1] - r["line"]), d["p"][0]) if r["hor"] else (abs(d["p"][0] - r["line"]), d["p"][1])
                if off <= snap and r["lo"] - 1e-6 <= along <= r["hi"] + 1e-6 and (best is None or off < best[0]):
                    best = (off, i, along)
            if best:
                merged[best[1]]["nodes"] = sorted(set(merged[best[1]]["nodes"]) | {best[2]})
    near, written, found, points = cfg.get("dim_gap_mm", 6.0) * ann, [], [], []
    covered = lambda way, at, xs: any(w == way and abs(at2 - at) <= near and all(any(abs(a - b) <= gap for b in xs2) for a in xs) for w, at2, xs2 in written)
    n, total, tied = 0, 0.0, 0
    long_runs = [r for r in merged if r["hi"] - r["lo"] >= cfg["chain_min_run_mm"]]
    for m in long_runs:
        way, line = ("h" if m["hor"] else "v"), m["line"]
        across = sorted(cut(ax, way == "h", line) for ax in axes["v" if way == "h" else "h"])
        hits = through(way == "h", line)
        before = [x for x in across if x <= m["lo"] + least and m["lo"] - x <= reach] + [x for x in hits if x <= m["lo"] + least and m["lo"] - x <= wall_reach]
        after = [x for x in across if x >= m["hi"] - least and x - m["hi"] <= reach] + [x for x in hits if x >= m["hi"] - least and x - m["hi"] <= wall_reach]
        start, end = (max(before) if before else m["lo"]), (min(after) if after else m["hi"])
        on_grid = sorted({x for x in across if start - 1e-6 <= x <= end + 1e-6} | ({max(before)} if before else set()) | ({min(after)} if after else set()))
        marks = sorted([(x, 1) for x in on_grid] + [(x, 0) for x in m["nodes"] if start <= x <= end and all(abs(x - g) >= least for g in on_grid)])
        keep = []
        for x, grid in marks:
            if keep and not grid and x - keep[-1][0] < least:
                continue
            if keep and grid and not keep[-1][1] and x - keep[-1][0] < least:
                keep.pop()
            if keep and grid and keep[-1][1] and x - keep[-1][0] < least:
                continue
            keep.append((x, grid))
        found.append((way, line, m["lo"], m["hi"]))
        xs = [x for x, _ in keep]
        if len(keep) >= 2 and not covered(way, line, xs):
            written.append((way, line, xs))
            spans = [b[0] - a[0] for a, b in zip(keep, keep[1:]) if b[0] - a[0] > 1e-6]
            n, total, tied = n + len(spans), total + sum(spans), tied + keep[0][1] + keep[-1][1]
    for way, line, lo, hi in found:
        if hi - lo < long_run:
            continue
        side = [v for v in (cut(ax, way != "h", (lo + hi) / 2) for ax in axes["h" if way == "h" else "v"]) if abs(v - line) <= reach]
        side += [v for v in through(way != "h", lo) if abs(v - line) <= wall_reach]
        if not side:
            continue
        nearest = min(side, key=lambda v: abs(v - line))
        other = "v" if way == "h" else "h"
        if abs(nearest - line) >= least and not covered(other, lo, sorted((nearest, line))):
            written.append((other, lo, sorted((nearest, line))))
            n, total = n + 1, total + abs(nearest - line)
    located = 0
    for d in (d for d in devs if d["sid"] == sid and d["locate"]):
        for way, here, there in (("h", d["p"][0], d["p"][1]), ("v", d["p"][1], d["p"][0])):
            hor = way == "h"
            cand = [cut(ax, hor, there) for ax in axes["v" if hor else "h"]] + through(hor, there)
            cand = [v for v in cand if abs(v - here) <= cfg["locate_reach_mm"]]
            ref = min(cand, key=lambda v: abs(v - here), default=None)
            if ref is None or abs(ref - here) < least:
                continue
            two = sorted((ref, here))
            if not covered(way, there, two):
                written.append((way, there, two))
                n, total, located = n + 1, total + abs(ref - here), located + 1
        points.append(d["p"])
    return {"n": n, "mm": total, "runs": len(merged), "tied": tied, "located": located, "legs": merged, "points": points}


def cluster_flags(runs: list, devs: list, cfg: dict) -> tuple:
    """(cờ từng tuyến, cờ từng ký hiệu) "thuộc cụm chính": ô vuông `cluster_cell_mm` có phần tử, ô kề nhau (kể cả chéo) nối thành cụm; giữ cụm nặng từ `cluster_keep` lần cụm nặng nhất.
    Trọng số: chiều dài tuyến; mỗi ký hiệu `cluster_device_mm`. Viết riêng trong cổng, duyệt theo chiều sâu."""
    cell = cfg["cluster_cell_mm"]
    items = [((r["a"][0] + r["b"][0]) / 2, (r["a"][1] + r["b"][1]) / 2, math.dist(r["a"], r["b"])) for r in runs] + [(x["p"][0], x["p"][1], cfg["cluster_device_mm"] * x["n"]) for x in devs]
    weight, group = Counter(), {}
    for x, y, w in items:
        weight[(int(x // cell), int(y // cell))] += w
    sums = []
    for c in sorted(weight):
        if c in group:
            continue
        stack, group[c] = [c], len(sums)
        sums.append(0.0)
        while stack:
            cx, cy = stack.pop()
            sums[-1] += weight[(cx, cy)]
            stack += [nb for nb in ((cx + i, cy + j) for i in (-1, 0, 1) for j in (-1, 0, 1)) if nb in weight and nb not in group and not group.__setitem__(nb, group[c])]
    top = max(sums, default=0.0)
    keep = [sums[group[(int(x // cell), int(y // cell))]] >= cfg["cluster_keep"] * top for x, y, _ in items]
    return keep[: len(runs)], keep[len(runs):]


def faces_of(row: dict, cfg: dict) -> tuple:
    """(mặt đứng, mặt ngang) của tường, cột đọc lại từ PDF gốc của tờ, đổi sang mm của Model."""
    import pymupdf

    from lpspec import electrical_shop as es
    if not cfg.get("wall_ties", True):
        return [], []
    side = CTX["pairs"][row["key"]][row["side"]]
    scale = json.loads((CTX["job"] / "tuyen" / row["side"] / f"{row['key']}.json").read_text(encoding="utf-8"))["scale"]
    k, height = PT_MM * scale, row["page_pt"][1]
    with pymupdf.open(Path(CTX["meta"][row["side"]]) / side["rel"]) as doc:
        if doc[0].rotation:
            doc[0].remove_rotation()
        raw = es.wall_faces(doc[0], {"shop": cfg}, side.get("strip_x0") or 1e9)
    return es.split_faces([((a[0] * k, (height - a[1]) * k), (b[0] * k, (height - b[1]) * k)) for a, b in raw], cfg["wall_min_mm"])


def source_counts(row: dict, cfg: dict) -> tuple:
    """(số nét nền, số trục) đọc lại từ PDF gốc: nền = mọi nét của lớp không phải ống đã đo và không khớp `background.skip`."""
    import pymupdf

    from lpspec import electrical as el, electrical_shop as es, extract, quantity
    side = CTX["pairs"][row["key"]][row["side"]]
    pdf = Path(CTX["meta"][row["side"]]) / side["rel"]
    qcfg = equipment.load_profile()["quantity"]
    skip, limit = re.compile(cfg["background"]["skip"]), side.get("strip_x0") or 1e9
    with pymupdf.open(pdf) as doc:
        page = doc[0]
        if page.rotation:
            page.remove_rotation()
        strokes = [s for s in el.read_strokes(page, lambda la: not skip.search(la) and not quantity.is_candidate(la, qcfg)) if s["box"][2] < limit and len(s["pts"]) >= 2]
        ver, hor = es.grid_axes(extract.read_pdf(pdf, sha=side["sha256"])["pages"][0]["items"], page.rect.width, page.rect.height)
    return len(strokes), len(ver) + len(hor)


# ------------------------------------------------------------------ kiểm một tờ
def table_rows(psp) -> dict:
    """Đọc lại bảng ở layout thống kê: {"pipes": [[hệ, mã, cỡ, số đoạn, mét, diện tích?]], "total": [số đoạn, mét], "devices": [[tên, số cái]]}; chữ cắt bằng '…' giữ nguyên."""
    by = defaultdict(list)
    for e in psp:
        if e.dxftype() == "TEXT" and e.dxf.text.strip():
            by[round(e.dxf.insert[1], 1)].append((e.dxf.insert[0], e.dxf.text.strip()))
    out = {"pipes": [], "total": None, "devices": []}
    for y in sorted(by, reverse=True):
        cells = [t for _, t in sorted(by[y])]
        if cells[0] == "TỔNG":
            out["total"] = cells[1:]
        elif cells[0].isdigit() and len(cells) >= 6:
            out["pipes"].append(cells[1:])
        elif cells[0].isdigit() and len(cells) == 3:
            out["devices"].append(cells[1:])
    return out


def check(job: Path, row: dict, disc: str, cfg: dict, std: dict, path: Path | None = None, source: tuple | None = None, info: dict | None = None, faces: tuple = ((), ())) -> dict:
    """Các mục đỏ của một tờ thiết kế: {mục: [lý do]}. `path` thay tệp .dxf (dùng cho lỗi cấy). `source` = (số nét nền, số trục) đọc lại từ PDF. `faces` = mặt tường theo mm."""
    import ezdxf
    bad, fail = {}, lambda gate, why: bad.setdefault(gate, []).append(why)
    path = path or job / "shop" / disc / row["dxf"]
    doc = ezdxf.readfile(path)
    back, exp, paper = cs.read_back(path, doc), expected(job, row, disc, cfg), row["paper"]
    if info is not None:
        info["n_model"] = len(doc.modelspace())
    w, h = std["paper"][paper][:2]
    d = cfg["d"]
    systems = exp["systems"]
    lay = {sid: {**{r: cfg["layers"][r].format(id=sid) for r in ROLES}, "sym": systems[sid]["sym"]} for sid in systems}
    runs, devs = exp["runs"], exp["devs"]
    base_layers = {sid: {r["layer"] for r in runs if r["sid"] == sid} for sid in systems}
    centre_on, centre_of = cfg["centre"].get("on", True), lambda la: la + cfg["centre"]["suffix"]
    centre_names = {sid: {centre_of(la) for la in base_layers[sid]} if centre_on else set() for sid in systems}
    pipe_layers = {sid: base_layers[sid] | ({centre_of(r["layer"]) for r in runs if r["sid"] == sid and r["edge"]} if centre_on else set()) for sid in systems}   # kể cả lớp nét tim: ẩn, hiện, cản chữ như lớp ống
    have = {l.dxf.name for l in doc.layers}
    layouts = {l["name"]: l for l in back["layouts"]}
    ann = row["detail_scale"] or row["scale"]
    want_sys = [sid for sid in systems if any(r["sid"] == sid for r in runs)]

    # M1 bộ tờ và trang in
    kinds = [r["kind"] for r in row["layouts"]]
    if kinds[:5] != ["cover", "list", "legend", "stats", "devices"]:
        fail("M1", f"năm tờ đầu là {kinds[:5]}, phải là ['cover', 'list', 'legend', 'stats', 'devices']")
    if [r["group"] for r in row["layouts"] if r["kind"] == "pipes"] != want_sys:
        fail("M1", f"các tờ ống theo hệ {[r['group'] for r in row['layouts'] if r['kind'] == 'pipes']}, hệ có tuyến theo số đo {want_sys}")
    for sid in want_sys:
        if row["n_parts"] and [r["group"] for r in row["layouts"] if r["kind"] == "part"].count(sid) != row["n_parts"]:
            fail("M1", f"hệ {sid} có {[r['group'] for r in row['layouts'] if r['kind'] == 'part'].count(sid)} tờ chia phần, bảng kê ghi {row['n_parts']}")
    if [r["layout"] for r in row["layouts"]] != [l["name"] for l in back["layouts"]]:
        fail("M1", f"layout trong tệp {[l['name'] for l in back['layouts']]} khác bảng kê {[r['layout'] for r in row['layouts']]}")
    page = {"paper_mm": [float(w), float(h)], "device": std["plot"]["device"], "style_sheet": std["plot"]["style_sheet"], "plot_scale": [1.0, 1.0],
            "media": f"{std['plot']['media'].format(paper=paper)}_({w:.2f}_x_{h:.2f}_MM)"}
    for l in back["layouts"]:
        for key, v in page.items():
            if l[key] != v:
                fail("M1", f"tờ {l['name']}: {key} = {l[key]!r}, quy định {v!r}")

    # M2 khung nhìn và lớp ẩn; M3 phần vẽ lọt khung
    box = cs.view_box(paper, std)
    size = [round(box[2] - box[0], 1), round(box[3] - box[1], 1)]
    all_sym = {lay[s]["sym"] for s in lay}
    kept_run, kept_dev = cluster_flags(runs, devs, cfg)                  # vùng vẽ = cụm chính của bản vẽ; mẫu nét, ký hiệu rời xa (bảng chú thích của bản thiết kế) không tính
    pts = [p[:2] for e in doc.modelspace() for p in (e.get_points("xy") if e.dxftype() == "LWPOLYLINE" and e.dxf.layer in all_sym else [])
           if any(k and math.dist(p[:2], x["p"]) < 1.0 for x, k in zip(devs, kept_dev) if x["shape"] in ("dot", "diamond", "box", "box_x"))]
    far_d, far_r = sum(x["n"] for x, k in zip(devs, kept_dev) if not k), sum(1 for k in kept_run if not k)
    if (far_d, far_r) != (row["counts"].get("outside_extent"), row["counts"].get("outside_runs")):
        fail("M3", f"ngoài vùng vẽ: bảng kê ghi {row['counts'].get('outside_extent')} ký hiệu, {row['counts'].get('outside_runs')} tuyến; đếm lại {far_d} ký hiệu, {far_r} tuyến")
    every = lambda role: {lay[s][role] for s in lay} & have
    every_pipe = set().union(*pipe_layers.values()) & have
    windows = {}
    for r in row["layouts"]:
        l = layouts.get(r["layout"])
        if not l:
            continue
        if r["scale"] is None:
            if l["viewports"]:
                fail("M2", f"tờ {r['layout']} ({r['kind']}) không được có khung nhìn")
            continue
        if not l["viewports"]:
            fail("M2", f"tờ {r['layout']} không có khung nhìn")
            continue
        v = max(l["viewports"], key=lambda x: x["size_mm"][0] * x["size_mm"][1])
        if abs(v["scale"] - r["scale"]) > 1e-6 * r["scale"]:
            fail("M2", f"tờ {r['layout']}: tỉ lệ khung nhìn 1:{v['scale']:g}, phải 1:{r['scale']:g}")
        if not v["locked"] or v["layer"] != std["layers"]["viewport"] or v["size_mm"] != size:
            fail("M2", f"tờ {r['layout']}: khung nhìn {v['size_mm']} trên lớp {v['layer']}, khoá = {v['locked']}; quy định {size} trên {std['layers']['viewport']}, khoá")
        frozen, gid = set(v["frozen"]), r["group"]
        if r["kind"] == "devices":
            must, free = every_pipe | every("note") | every("dim"), {lay[s][x] for s in lay for x in ("sym", "tag")}
        else:
            others = set().union(*(pipe_layers[s] | {lay[s][x] for x in ("sym", "tag", "note", "dim")} for s in lay if s != gid)) & have
            must, free = others, (pipe_layers[gid] | {lay[gid][x] for x in ("sym", "tag", "note", "dim")}) & have
        if must - frozen:
            fail("M2", f"tờ {r['layout']} ({r['kind']} {gid}) chưa ẩn lớp {sorted(must - frozen)[:3]}")
        if free & frozen:
            fail("M2", f"tờ {r['layout']} ({r['kind']} {gid}) ẩn nhầm lớp của chính nó {sorted(free & frozen)[:3]}")
        if r["kind"] == "part" and len(l["viewports"]) != 2:
            fail("M2", f"tờ chia phần {r['layout']} có {len(l['viewports'])} khung nhìn, phải có thêm mặt bằng vị trí")
        half = (v["size_mm"][0] * v["scale"] / 2, v["size_mm"][1] * v["scale"] / 2)
        windows[r["layout"]] = (r, v["view_center"], half)
        if r["kind"] == "devices" and row["fits"] and pts:
            over = max(max(abs(p[0] - v["view_center"][0]) - half[0], abs(p[1] - v["view_center"][1]) - half[1]) for p in pts)
            if over > 1.0:
                fail("M3", f"tờ {r['layout']}: phần vẽ vượt khung nhìn {over / v['scale']:.1f} mm trên giấy")
    ends = [p for r, k in zip(runs, kept_run) if k for p in (r["a"], r["b"])] + [x["p"] for x, k in zip(devs, kept_dev) if k]
    for sid in want_sys if row["n_parts"] else []:
        mine = [(c, hf) for r, c, hf in windows.values() if r["kind"] == "part" and r["group"] == sid]
        lost = sum(1 for p in ends if not any(abs(p[0] - c[0]) <= hf[0] + 1 and abs(p[1] - c[1]) <= hf[1] + 1 for c, hf in mine))
        if lost:
            fail("M3", f"hệ {sid}: {lost} điểm tuyến, thiết bị không nằm trong tờ chia phần nào")

    # M4 khung tên từng tờ
    for r in row["layouts"]:
        if r["layout"] not in layouts:
            continue
        f = layouts[r["layout"]]["fields"]
        for tag, value in (("SO_HIEU", r["no"].upper()), ("KHO_GIAY", paper), *((("TY_LE", f"1:{r['scale']:g}"),) if r["scale"] else ())):
            if f.get(tag) != value:
                fail("M4", f"tờ {r['layout']}: ô {tag} = {f.get(tag)!r}, phải là {value!r}")
        title = " ".join(v for k2, v in sorted(f.items()) if k2.startswith("TEN_BAN_VE_") and v)
        if title.split() != r["title"].upper().split():
            fail("M4", f"tờ {r['layout']}: tên bản vẽ trong khung tên {title!r} khác {r['title'].upper()!r}")
        over = cs.title_block_overflow(doc, r["layout"])
        if over:
            fail("M4", f"tờ {r['layout']}: {len(over)} dòng chữ tràn ô khung tên, ví dụ {over[0]['text']!r} tràn {over[0]['over_mm']} mm")

    # M5 Model so với số đo
    msp = list(doc.modelspace())
    is_dot = lambda e: e.dxftype() == "LWPOLYLINE" and e.closed and len(e) == 2
    all_pipe_layers = {la for s in base_layers.values() for la in s}
    got = Counter()
    for e in msp:
        if e.dxftype() == "LWPOLYLINE" and e.dxf.layer in all_pipe_layers and not e.closed:
            (x0, y0), (x1, y1) = [p[:2] for p in e.get_points("xy")][:2]
            got[(e.dxf.layer, tuple(sorted(((round(x0), round(y0)), (round(x1), round(y1))))), round(e.dxf.get("const_width", 0) / ann, 2))] += 1
    want = Counter()
    for r in runs:
        if r["edge"]:
            length = math.dist(r["a"], r["b"])
            nx, ny = -(r["b"][1] - r["a"][1]) / length, (r["b"][0] - r["a"][0]) / length
            for sign in (1, -1):
                p = (r["a"][0] + sign * r["edge"] / 2 * nx, r["a"][1] + sign * r["edge"] / 2 * ny)
                q = (r["b"][0] + sign * r["edge"] / 2 * nx, r["b"][1] + sign * r["edge"] / 2 * ny)
                want[(r["layer"], tuple(sorted(((round(p[0]), round(p[1])), (round(q[0]), round(q[1]))))), round(cfg["edge_weight_mm"], 2))] += 1
        else:
            want[(r["layer"], tuple(sorted(((round(r["a"][0]), round(r["a"][1])), (round(r["b"][0]), round(r["b"][1]))))), round(r["weight"], 2))] += 1
    if got != want:
        missing, extra = want - got, got - want
        fail("M5", f"tuyến ống (lớp, hai đầu, bề dày nét): thiếu {sum(missing.values())}, thừa {sum(extra.values())}; ví dụ thiếu {next(iter(missing), None)}, thừa {next(iter(extra), None)}")
    tol_c = cfg["run_tol_mm"]                                         # đầu nét tim được dời về chân gióng nằm trên tuyến gộp: lệch đầu tuyến tối đa bằng dung sai gộp tuyến
    want_c, got_c, wrong_c = [(centre_of(r["layer"]), r["a"], r["b"]) for r in runs if r["edge"] and centre_on], [], 0
    all_centre = set().union(*centre_names.values())
    for e in msp:
        if e.dxftype() == "LWPOLYLINE" and not e.closed and e.dxf.layer in all_centre:
            pts = [p[:2] for p in e.get_points("xy")]
            (x0, y0), (x1, y1) = pts[0], pts[-1]
            got_c.append((e.dxf.layer, pts[0], pts[-1]))
            run_len = math.hypot(x1 - x0, y1 - y0) or 1.0
            if (any(abs((x1 - x0) * (p[1] - y0) - (y1 - y0) * (p[0] - x0)) / run_len > tol_c + 1.0 for p in pts) or e.dxf.linetype not in cfg["centre"]["linetypes"]
                    or abs(e.dxf.get("const_width", 0) - cfg["centre"]["width_mm"] * ann) > 1e-6):
                wrong_c += 1                                          # đỉnh giữa lệch khỏi đường tim, không phải nét tim, hoặc bề dày sai
    left_c, extra_c = list(want_c), 0
    for layer, p0, p1 in got_c:                                       # ghép từng nét tim với một tuyến cùng lớp, hai đầu trùng trong dung sai (cùng chiều hay ngược chiều)
        hit = next((i for i, (la, a, b) in enumerate(left_c) if la == layer and (math.dist(a, p0) <= tol_c and math.dist(b, p1) <= tol_c or math.dist(a, p1) <= tol_c and math.dist(b, p0) <= tol_c)), None)
        if hit is None:
            extra_c += 1
        else:
            left_c.pop(hit)
    if left_c or extra_c or wrong_c or row["counts"].get("duct_centre", 0) != len(got_c):
        fail("M5", f"nét tim ống gió: thiếu {len(left_c)}, thừa {extra_c}, {wrong_c} nét sai kiểu hay lệch; bảng kê ghi {row['counts'].get('duct_centre')}, tệp có {len(got_c)}; ví dụ thiếu {left_c[0] if left_c else None}")
    listed = sum(sum(v.values()) for v in row["pipe_m"].values())
    if abs(sum(r["m"] for r in runs) - listed) > 0.01 * max(1, sum(len(v) for v in row["pipe_m"].values())):
        fail("M5", f"tổng mét theo số đo {sum(r['m'] for r in runs):.2f}, bảng kê ghi {listed:.2f}")
    sym_got, sym_want = defaultdict(Counter), defaultdict(Counter)
    for e in msp:
        if e.dxf.layer in all_sym:
            if e.dxftype() == "LWPOLYLINE":
                sym_got[e.dxf.layer][("LWPOLYLINE", len(e))] += 1
            elif e.dxftype() in ("CIRCLE", "LINE"):
                sym_got[e.dxf.layer][(e.dxftype(), 0)] += 1
    for x in devs:
        for kind in SHAPE_ENTITIES[x["shape"]]:
            sym_want[lay[x["sid"]]["sym"]][kind] += 1
    for la in set(sym_got) | set(sym_want):
        if sym_got[la] != sym_want[la]:
            fail("M5", f"ký hiệu ở lớp {la} (tệp, số đo): {dict(sym_got[la])} khác {dict(sym_want[la])}")
    heads = {"solid": sum(x["n"] for x in devs if x["head"] and x["shape"] == "dot"), "hollow": sum(x["n"] for x in devs if x["head"] and x["shape"] != "dot")}
    if heads != row["heads"]:
        fail("M5", f"đầu phun theo số đếm {heads}, bảng kê ghi {row['heads']}")
    grid_lines = [(tuple(e.dxf.start)[:2], tuple(e.dxf.end)[:2]) for e in msp if e.dxftype() == "LINE" and e.dxf.layer == std["layers"]["grid"]]
    grid = {"v": [g for g in grid_lines if abs(g[0][0] - g[1][0]) < abs(g[0][1] - g[1][1])], "h": [g for g in grid_lines if abs(g[0][0] - g[1][0]) >= abs(g[0][1] - g[1][1])]}

    def off_axis(p) -> float:
        best = 1e18
        for (x0, y0), (x1, y1) in grid_lines:
            length = math.hypot(x1 - x0, y1 - y0) or 1.0
            best = min(best, abs((x1 - x0) * (p[1] - y0) - (y1 - y0) * (p[0] - x0)) / length)
        return best

    slack = cfg["run_tol_mm"] + 1.0
    reach_w = cfg.get("wall_tol_mm", 50.0) + 1.0
    for sid in want_sys:
        dims = [e for e in msp if e.dxftype() == "DIMENSION" and e.dxf.layer == lay[sid]["dim"]]
        total = sum(e.get_measurement() for e in dims)
        ex = expect_dims(runs, devs, grid, cfg, ann, faces, sid)
        lost = row["runs"][sid].get("unplaced", 0)                     # kích thước bỏ vì hết chỗ ở mọi bậc: ghi trong bảng kê, không im lặng
        tol_mm = max(1.0, .002 * ex["mm"])
        if len(dims) + lost != ex["n"] or (lost == 0 and abs(total - ex["mm"]) > tol_mm) or total > ex["mm"] + tol_mm:
            fail("M5", f"kích thước hệ {sid}: tệp có {len(dims)} cái, bỏ {lost}, tổng {total:.0f} mm; đếm lại theo quy định được {ex['n']} cái, {ex['mm']:.0f} mm trên {ex['runs']} tuyến")
        if row["runs"][sid]["located"] != ex["located"] and not (lost and row["runs"][sid]["located"] < ex["located"]):
            fail("M5", f"hệ {sid}: kích thước định vị thiết bị bảng kê ghi {row['runs'][sid]['located']}, đếm lại {ex['located']}")
        crowd, where = dim_overlaps(dims, cfg.get("dim_gap_mm", 6.0) * ann)
        if crowd:
            fail("M5", f"hệ {sid}: {crowd} cặp kích thước đè nhau (đường ghi cách nhau dưới {cfg.get('dim_gap_mm', 6.0) * ann:.0f} mm mà đoạn đo chồng nhau), ví dụ {where}")
        slanted = [e for e in dims if round(e.dxf.get("angle", 0)) % 90]
        if slanted:
            fail("M5", f"hệ {sid}: {len(slanted)} kích thước ghi xiên, quy định chỉ ghi ngang hoặc dọc")
        loose = 0
        node_set = [(r["line"], a) if not r["hor"] else (a, r["line"]) for r in ex["legs"] for a in r["nodes"]]
        node_set = sorted({(round(p[0]), round(p[1])) for p in node_set} | {(round(x["p"][0]), round(x["p"][1])) for x in devs if x["sid"] == sid})
        nx_ = [p[0] for p in node_set]
        for e in dims:
            for p in (tuple(e.dxf.defpoint2)[:2], tuple(e.dxf.defpoint3)[:2]):
                i, near = bisect.bisect_left(nx_, p[0] - slack), False
                while i < len(node_set) and node_set[i][0] <= p[0] + slack:
                    if abs(node_set[i][1] - p[1]) <= slack:
                        near = True
                        break
                    i += 1
                on_wall = any(abs(p[0] - x) <= 1.0 and a - reach_w <= p[1] <= b + reach_w for x, a, b in faces[0]) or any(abs(p[1] - y) <= 1.0 and a - reach_w <= p[0] <= b + reach_w for y, a, b in faces[1])
                if not near and off_axis(p) > 1.0 and not on_wall:
                    loose += 1
        if loose:
            fail("M5", f"hệ {sid}: {loose} điểm đo của kích thước không bám nút, tuyến, trục, mặt tường hay thiết bị nào")
        if centre_names[sid]:
            mine_c = [[p[:2] for p in e.get_points("xy")] for e in msp if e.dxftype() == "LWPOLYLINE" and e.dxf.layer in centre_names[sid]]
            hanging = 0
            for e in dims:
                for p in (tuple(e.dxf.defpoint2)[:2], tuple(e.dxf.defpoint3)[:2]):
                    on_line = [pl for pl in mine_c if any(_pt_seg(p, a, b) <= tol_c for a, b in zip(pl, pl[1:]))]
                    if on_line and not any(math.dist(p, v) <= 1.0 for pl in on_line for v in pl):
                        hanging += 1
            if hanging:
                fail("M5", f"hệ {sid}: {hanging} chân gióng nằm trên nét tim ống gió mà nét tim không có đỉnh ở đó (bộ đọc CAD thứ hai sẽ báo điểm neo lơ lửng)")
    gdims = [e for e in msp if e.dxftype() == "DIMENSION" and e.dxf.layer == cfg["grid_dim_layer"]]
    want_grid = sum((len(g) - 1) + (1 if len(g) > 2 else 0) for g in grid.values() if len(g) >= 2) if cfg.get("grid_dims", True) else 0
    if len(gdims) != want_grid or row["counts"].get("grid_dims") != want_grid:
        fail("M5", f"kích thước trục: tệp có {len(gdims)}, bảng kê ghi {row['counts'].get('grid_dims')}, {len(grid['v'])} trục đứng và {len(grid['h'])} trục ngang cho {want_grid}")
    for way, angle in (("v", 0), ("h", 90)):
        mine = sorted(e.get_measurement() for e in gdims if round(e.dxf.get("angle", 0)) % 180 == angle)
        if len(grid[way]) > 2 and mine and abs(sum(mine[:-1]) - mine[-1]) > 1.0:
            fail("M5", f"chuỗi kích thước trục {'ngang' if angle == 0 else 'dọc'} cộng lại {sum(mine[:-1]):.0f} mm, kích thước tổng ghi {mine[-1]:.0f} mm")
    nen = len(doc.blocks.get(cfg["background"]["block"])) if cfg["background"]["block"] in doc.blocks else 0
    axes_n = Counter((e.dxf.layer, e.dxftype()) for e in msp)[(std["layers"]["grid"], "LINE")]
    if len(faces[0]) + len(faces[1]) != row["counts"].get("wall_faces"):
        fail("M5", f"mặt tường làm mốc: đọc lại từ PDF được {len(faces[0]) + len(faces[1])}, bảng kê ghi {row['counts'].get('wall_faces')}")
    if nen != row["counts"]["background"] or axes_n != row["counts"]["axes"]:
        fail("M5", f"nền {nen} nét, {axes_n} trục; bảng kê ghi {row['counts']['background']} nét, {row['counts']['axes']} trục")
    if source and (nen, axes_n) != source:
        fail("M5", f"nền {nen} nét, {axes_n} trục; đọc lại từ PDF được {source[0]} nét, {source[1]} trục")
    if back["own_color"]:
        fail("M5", f"{back['own_color']} đối tượng đặt màu riêng")

    # M6 chữ
    texts = [e for e in msp if e.dxftype() == "TEXT"]
    for name in layouts:
        psp = doc.layouts.get(name)
        texts += [e for e in psp if e.dxftype() == "TEXT"] + [a for e in psp if e.dxftype() == "INSERT" for a in e.attribs]
    wrong = [e for e in texts if abs(e.dxf.get("width", 1.0) - std["text_width"]) > 1e-6]
    if wrong:
        fail("M6", f"{len(wrong)}/{len(texts)} dòng chữ có hệ số bề rộng khác {std['text_width']}")
    styles = set(std["style"]["small"].values()) | {std["style"]["title"].format(h=x) for g in std["text_mm"].values() for x in g} | {"NTC_2.0mm_Tiêu đề", "NTC_2.5mm_Tiêu đề"}
    odd = {e.dxf.style for e in texts} - styles
    if odd:
        fail("M6", f"kiểu chữ ngoài mẫu {sorted(odd)}")
    small = cs.text_height(paper, "small", std) * ann
    note_layers = {lay[s][r] for s in lay for r in ("note", "tag")}
    off = [e.dxf.height for e in msp if e.dxftype() == "TEXT" and e.dxf.layer in note_layers and abs(e.dxf.height - small) > 1e-6]
    if off:
        fail("M6", f"{len(off)} dòng chữ trong Model cao {off[0]:g}, phải {small:g} (cỡ giấy nhân tỉ lệ 1:{ann:g})")
    tags_got = Counter(e.dxf.text for e in msp if e.dxftype() == "TEXT" and e.dxf.layer in {lay[s]["tag"] for s in lay})
    tags_want = Counter(x["tag"].upper() for x in devs if x["tag"])
    if tags_got != tags_want:
        fail("M6", f"mã thiết bị (tệp, số đếm): {dict(list(((k2, (tags_got[k2], tags_want[k2])) for k2 in set(tags_got) | set(tags_want) if tags_got[k2] != tags_want[k2]))[:3])}")
    for sid in want_sys:
        groups = defaultdict(list)
        for r in runs:
            text = label_of(r, cfg)
            if not text or r["sid"] != sid:
                continue
            if abs(r["a"][1] - r["b"][1]) <= cfg["run_tol_mm"] < abs(r["a"][0] - r["b"][0]) or abs(r["a"][0] - r["b"][0]) <= cfg["run_tol_mm"] < abs(r["a"][1] - r["b"][1]):
                groups[text].append((r["a"], r["b"]))
            elif math.dist(r["a"], r["b"]) >= cfg["label_min_mm"]:
                groups[("xien", text)].append([(r["a"], r["b"])])
        spans = []                                                    # [(chữ, đầu, cuối)] các đoạn đủ điều kiện ghi nhãn
        for text, legs in groups.items():
            if isinstance(text, tuple):
                spans += [(text[1], l[0][0], l[0][1]) for l in legs]
                continue
            for m in merge(legs, cfg["run_tol_mm"], cfg["run_gap_mm"]):
                if m["hi"] - m["lo"] >= cfg["label_min_mm"]:
                    spans.append((text, *(((m["lo"], m["line"]), (m["hi"], m["line"])) if m["hor"] else ((m["line"], m["lo"]), (m["line"], m["hi"])))))
        labels = [e for e in msp if e.dxftype() == "TEXT" and e.dxf.layer == lay[sid]["note"]]
        info_l = row["labels"][sid]
        if info_l["qualifying"] != len(spans) or len(labels) + info_l["skipped"] != len(spans) or info_l["n"] != len(labels):
            fail("M6", f"nhãn cỡ hệ {sid}: tệp có {len(labels)}, bỏ {info_l['skipped']}, đoạn đủ điều kiện đếm lại {len(spans)} (bảng kê: {info_l})")
        free_spans = list(spans)
        for e in labels:
            text, rot = e.dxf.text, e.dxf.get("rotation", 0.0)
            wide = cs.text_width(text, small, std)
            c, s_ = math.cos(math.radians(rot)), math.sin(math.radians(rot))
            centre = (e.dxf.insert[0] + (wide / 2) * c - (small / 2) * s_, e.dxf.insert[1] + (wide / 2) * s_ + (small / 2) * c)
            hit = None
            for i, (t, a, b) in enumerate(free_spans):
                if t.upper() != text:
                    continue
                ln = math.dist(a, b)
                u = ((centre[0] - a[0]) * (b[0] - a[0]) + (centre[1] - a[1]) * (b[1] - a[1])) / ln ** 2
                dist = abs((centre[0] - a[0]) * (b[1] - a[1]) - (centre[1] - a[1]) * (b[0] - a[0])) / ln
                ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
                if -0.02 <= u <= 1.02 and dist <= 2.2 * small and abs((rot - ang + 90) % 180 - 90) < 1.0:
                    hit = i
                    break
            if hit is None:
                fail("M6", f"nhãn {text!r} hệ {sid} không nằm trên đoạn nào cùng cỡ, song song và trong tầm {2.2 * small:.0f} mm")
                break
            free_spans.pop(hit)

    # M10 chữ không đè: đo lại hình học trên tệp, so với số `text_clash` mà bản dựng tự ghi; phần còn vướng không được quá `text_clash_max`
    clash, recorded, ceiling = text_clash(doc, lay, pipe_layers, std, want_sys), row.get("text_clash") or {}, cfg.get("text_clash_max", 0.10)
    for sid in want_sys:
        for kind, what in (("dim", "chữ kích thước"), ("label", "nhãn cỡ")):
            seen, said = clash[sid][kind], (recorded.get(sid) or {}).get(kind) or {}
            if seen != {k: said.get(k, 0) for k in ZERO_CLASH}:
                fail("M10", f"hệ {sid}, {what}: đo lại trên tệp {seen}, bảng kê ghi {said or 'không có'} (a = cắt nét ống, b = đè nhãn hay mã khác, c = đè chữ kích thước khác)")
            elif seen["any"] > max(1.0, ceiling * seen["n"]):
                fail("M10", f"hệ {sid}, {what}: {seen['any']}/{seen['n']} chữ vẫn vướng (nét ống {seen['a']}, nhãn khác {seen['b']}, kích thước khác {seen['c']}), quá {ceiling:.0%} (được tối thiểu 1 chữ)")
    return bad


# ------------------------------------------------------------------ chữ không đè (M10)
EPS_MM = 0.01                                                          # chồng hoặc xuyên dưới 0,01 mm coi như chỉ chạm
ZERO_CLASH = {"n": 0, "a": 0, "b": 0, "c": 0, "any": 0}


@functools.lru_cache(maxsize=64)
def _font(name: str, high: float, factor: float):
    from ezdxf.fonts import fonts
    return fonts.make_font(name, high, factor)


def text_extent(text: str, high: float, std: dict) -> float:
    """Bề rộng THẬT của một dòng chữ cao `high` (mm) theo phông và hệ số bề rộng của mẫu, không nở thêm như lúc đặt chữ; thiếu phông thì ước 0,52 chiều cao mỗi chữ."""
    try:
        return _font(std["font"], round(high, 6), std["text_width"]).text_width(text)
    except Exception:
        return 0.52 * high * len(text)


def text_box(at: tuple, rot: float, wide: float, high: float, fx: float = 0.0, fy: float = 0.0) -> list:
    """4 đỉnh (dưới trái, dưới phải, trên phải, trên trái) của khung chữ có hướng; `at` là điểm neo nằm ở (fx, fy) của khung (0 là trái hoặc dưới, 1 là phải hoặc trên)."""
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    ox, oy = at[0] - fx * wide * c + fy * high * s, at[1] - fx * wide * s - fy * high * c
    return [(ox + i * wide * c - j * high * s, oy + i * wide * s + j * high * c) for i, j in ((0, 0), (1, 0), (1, 1), (0, 1))]


def boxes_overlap(a: list, b: list) -> bool:
    """Hai khung chữ có hướng chồng nhau quá EPS_MM (định lý trục phân cách); chỉ chạm cạnh thì không tính."""
    for poly in (a, b):
        for i in range(4):
            (x0, y0), (x1, y1) = poly[i], poly[(i + 1) % 4]
            ax, ay = y1 - y0, x0 - x1
            length = math.hypot(ax, ay) or 1.0
            pa = [(ax * p[0] + ay * p[1]) / length for p in a]
            pb = [(ax * p[0] + ay * p[1]) / length for p in b]
            if max(pa) <= min(pb) + EPS_MM or max(pb) <= min(pa) + EPS_MM:
                return False
    return True


def stroke_box_dist(p: tuple, q: tuple, box: list) -> float:
    """Khoảng cách (mm) từ đoạn p-q tới khung chữ có hướng `box`; 0 khi đoạn xuyên hoặc nằm trong khung."""
    o = box[0]
    wide, high = math.dist(o, box[1]), math.dist(o, box[3])
    ux, uy, vx, vy = (box[1][0] - o[0]) / wide, (box[1][1] - o[1]) / wide, (box[3][0] - o[0]) / high, (box[3][1] - o[1]) / high
    loc = lambda pt: ((pt[0] - o[0]) * ux + (pt[1] - o[1]) * uy, (pt[0] - o[0]) * vx + (pt[1] - o[1]) * vy)
    (x0, y0), (x1, y1) = loc(p), loc(q)
    if 0 <= x0 <= wide and 0 <= y0 <= high or 0 <= x1 <= wide and 0 <= y1 <= high:
        return 0.0
    dx, dy, t0, t1 = x1 - x0, y1 - y0, 0.0, 1.0                        # cắt đoạn bằng khung (Liang-Barsky)
    for num, den in ((x0, -dx), (wide - x0, dx), (y0, -dy), (high - y0, dy)):
        if abs(den) < 1e-12:
            if num < 0:                                                 # đoạn song song với cạnh và nằm ngoài khung
                return _far(x0, y0, x1, y1, wide, high)
        else:
            r = num / den
            if den < 0:
                t0 = max(t0, r)
            else:
                t1 = min(t1, r)
    if t0 <= t1:
        return 0.0
    return _far(x0, y0, x1, y1, wide, high)


def _pt_seg(pt: tuple, a: tuple, b: tuple) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    l2 = dx * dx + dy * dy
    t = 0.0 if l2 < 1e-12 else max(0.0, min(1.0, ((pt[0] - a[0]) * dx + (pt[1] - a[1]) * dy) / l2))
    return math.hypot(pt[0] - (a[0] + t * dx), pt[1] - (a[1] + t * dy))


def _far(x0: float, y0: float, x1: float, y1: float, wide: float, high: float) -> float:
    """Đoạn không chạm khung chữ nhật [0,wide]x[0,high]: khoảng cách nhỏ nhất giữa hai đầu đoạn và khung, bốn đỉnh khung và đoạn."""
    box_d = lambda x, y: math.hypot(max(-x, 0.0, x - wide), max(-y, 0.0, y - high))
    return min(box_d(x0, y0), box_d(x1, y1), *(_pt_seg(c, (x0, y0), (x1, y1)) for c in ((0, 0), (wide, 0), (wide, high), (0, high))))


def text_clash(doc, lay: dict, pipe_layers: dict, std: dict, sids) -> dict:
    """Đo lại từ tệp đã ghi: chữ kích thước và nhãn cỡ nào có khung chữ cắt (a) nét ống của chính hệ đó, (b) khung chữ của nhãn cỡ hay mã thiết bị khác, (c) khung chữ của kích thước khác.

    Chỉ so trong cùng một hệ vì mỗi tờ ống chỉ hiện một hệ. Trả {hệ: {"dim": {...}, "label": {...}}}, mỗi mục là {n, a, b, c, any} (số chữ; any = số chữ vướng ít nhất một loại).
    Nét ống là từng đoạn của đa tuyến không đóng trên lớp ống, dày `const_width` (ống gió: hai mép). Khung chữ lấy bề rộng thật của phông; chữ kích thước đọc từ khối hình của đối tượng DIMENSION
    (MTEXT đã được AutoCAD, ezdxf đặt đúng chỗ), nhãn cỡ và mã thiết bị là TEXT.
    """
    owner = {}
    for sid in sids:
        owner.update({la: (sid, "pipe") for la in pipe_layers[sid]})
        owner.update({lay[sid][role]: (sid, kind) for role, kind in (("tag", "tag"), ("note", "label"), ("dim", "dim"))})
    strokes, texts = defaultdict(list), defaultdict(list)
    for e in doc.modelspace():
        got = owner.get(e.dxf.layer)
        if not got:
            continue
        sid, kind = got
        if kind == "pipe":
            if e.dxftype() == "LWPOLYLINE" and not e.closed:
                pts, half = [p[:2] for p in e.get_points("xy")], float(e.dxf.get("const_width", 0) or 0) / 2
                strokes[sid] += [(a, b, half) for a, b in zip(pts, pts[1:])]
        elif kind == "dim" and e.dxftype() == "DIMENSION":
            for m in doc.blocks.get(e.dxf.geometry):
                if m.dxftype() == "MTEXT":
                    text, high, ap = m.plain_text(), m.dxf.char_height, m.dxf.get("attachment_point", 1)
                    texts[sid].append((kind, text, text_box(tuple(m.dxf.insert)[:2], m.dxf.get("rotation", 0.0), text_extent(text, high, std), high, ((ap - 1) % 3) / 2, 1 - ((ap - 1) // 3) / 2)))
        elif kind in ("label", "tag") and e.dxftype() == "TEXT":
            texts[sid].append((kind, e.dxf.text, text_box(tuple(e.dxf.insert)[:2], e.dxf.get("rotation", 0.0), text_extent(e.dxf.text, e.dxf.height, std), e.dxf.height)))
    out, cell = {}, 2000.0
    for sid in sids:
        near = defaultdict(list)                                       # lưới ô: các nét ống đi qua ô
        for i, (a, b, half) in enumerate(strokes[sid]):
            for gx in range(int((min(a[0], b[0]) - half) // cell), int((max(a[0], b[0]) + half) // cell) + 1):
                for gy in range(int((min(a[1], b[1]) - half) // cell), int((max(a[1], b[1]) + half) // cell) + 1):
                    near[(gx, gy)].append(i)
        spot = defaultdict(list)                                       # lưới ô: các chữ đi qua ô
        for j, (_, _, box) in enumerate(texts[sid]):
            for gx in range(int(min(p[0] for p in box) // cell), int(max(p[0] for p in box) // cell) + 1):
                for gy in range(int(min(p[1] for p in box) // cell), int(max(p[1] for p in box) // cell) + 1):
                    spot[(gx, gy)].append(j)
        flags = []
        for j, (kind, text, box) in enumerate(texts[sid]):
            xs, ys = [p[0] for p in box], [p[1] for p in box]
            cells = [(gx, gy) for gx in range(int(min(xs) // cell), int(max(xs) // cell) + 1) for gy in range(int(min(ys) // cell), int(max(ys) // cell) + 1)]
            mine = set()
            for i in {i for c in cells for i in near.get(c, ())}:
                a, b, half = strokes[sid][i]
                if (min(a[0], b[0]) - half <= max(xs) and max(a[0], b[0]) + half >= min(xs) and min(a[1], b[1]) - half <= max(ys) and max(a[1], b[1]) + half >= min(ys)
                        and stroke_box_dist(a, b, box) < half - EPS_MM):
                    mine.add("a")
                    break
            for k in {k for c in cells for k in spot.get(c, ())} - {j}:
                other = texts[sid][k]
                if boxes_overlap(box, other[2]):
                    mine.add("c" if other[0] == "dim" else "b")
            flags.append((kind, mine))
        out[sid] = {}
        for kind in ("dim", "label"):
            rows = [m for k, m in flags if k == kind]
            out[sid][kind] = {"n": len(rows), "a": sum("a" in m for m in rows), "b": sum("b" in m for m in rows), "c": sum("c" in m for m in rows), "any": sum(1 for m in rows if m)}
    return out


def dim_overlaps(dims: list, gap: float) -> tuple:
    """(số cặp kích thước đè nhau, ví dụ). Hai kích thước cùng phương đè nhau khi đường ghi cách nhau dưới `gap` và đoạn đo chồng nhau quá 1 mm
    (các mắt liền nhau của một chuỗi chỉ chạm đầu nhau, không chồng). Đọc từ đối tượng đã ghi: `defpoint` là điểm trên đường ghi, `defpoint2/3` là hai chân gióng."""
    rows = {0: [], 90: []}
    for e in dims:
        ang = round(e.dxf.get("angle", 0)) % 180
        if ang in rows:
            b, p2, p3 = e.dxf.defpoint, e.dxf.defpoint2, e.dxf.defpoint3
            rows[ang].append((b[1], min(p2[0], p3[0]), max(p2[0], p3[0])) if ang == 0 else (b[0], min(p2[1], p3[1]), max(p2[1], p3[1])))
    n, example = 0, None
    for ang, items in rows.items():
        items.sort()
        for i, (line, lo, hi) in enumerate(items):
            for line2, lo2, hi2 in items[i + 1:]:
                if line2 - line >= gap:
                    break
                if min(hi, hi2) - max(lo, lo2) > 1.0:
                    n += 1
                    example = example or ("ngang" if ang == 0 else "dọc", round(line), round(line2), round(max(lo, lo2)), round(min(hi, hi2)))
    return n, example


def check_dwg(job: Path, disc: str, row: dict, n_model: int) -> list:
    if not row.get("dwg") or not (job / "shop" / disc / row["dwg"]).is_file():
        return ["chưa có tệp .dwg"]
    d = engines._maiyulao(["inspect", str(job / "shop" / disc / row["dwg"])])
    if d.get("error"):
        return [d["error"]]
    i = d.get("inspect", d)
    layouts = {(x.get("name") if isinstance(x, dict) else x): x for x in i.get("layouts", [])}
    out = []
    lost = [r["layout"] for r in row["layouts"] if r["layout"] not in layouts]
    if lost:
        out.append(f"bộ đọc thứ hai không thấy layout {lost[:4]}")
    model = layouts.get("Model")
    count = model.get("entities") if isinstance(model, dict) else None
    if count is not None and count != n_model:
        out.append(f"Model trong .dwg có {count} đối tượng, .dxf có {n_model}")
    return out


def shop_file(job: Path, disc: str, row: dict) -> Path | None:
    """Tệp để soát độc lập: .dwg nếu có (đúng thứ giao đi), không thì .dxf."""
    folder = job / "shop" / disc
    return next((folder / n for n in (row.get("dwg"), row.get("dxf")) if n and (folder / n).is_file()), None)


def audit_reasons(path: Path | None, cfg: dict) -> tuple:
    """M11: soát một tệp .dwg hoặc .dxf bằng bộ đọc CAD thứ hai (maiyulao-cad), độc lập với lõi đã vẽ ra tệp. Trả (số đo của công cụ, [lý do đỏ]).

    Chưa cài công cụ (hoặc `second_reader.on` tắt) thì trả (None, []): người gọi ghi "bỏ qua", không coi là xanh. Đỏ khi: có kích thước ghi khác số đo thật (`n_wrong_value` > `wrong_max`),
    có chuỗi kích thước không khép (`n_chain` > `chain_max`; mặc định `chain_max` là None: chỉ báo số, không đỏ, vì công cụ đọc hai chuỗi song song độc lập thành tổng và phần), số điểm neo không nằm trên hình nào quá `anchor_max`; công cụ có mà không đọc được tệp cũng đỏ.
    Điểm neo mức `low` (công cụ tự xếp: lệch dưới hai lần ngưỡng bắt điểm của nó, tức vài mm trong Model, dưới 0,1 mm trên giấy 1:100) nằm trong `anchor_ignore` nên không tính; công cụ chỉ liệt kê
    200 điểm đầu, xếp nặng trước: phần không liệt kê tính là nặng nếu điểm cuối được liệt kê còn nặng hơn `low`.
    """
    rule = cfg["second_reader"]
    if not rule.get("on", True) or ext_revision.maiyulao_exe() is None:
        return None, []
    if path is None:
        return None, ["không có tệp .dwg hay .dxf để soát"]
    res = ext_revision.maiyulao_audit(path, keep=200)
    if res.get("error"):
        return res, [f"maiyulao-cad không soát được {path.name}: {str(res['error'])[:200]}"]
    bad, dims = [], res.get("total_dims") or 0
    if res["n_wrong_value"] > rule["wrong_max"]:
        w = res["wrong_value"][0]
        bad.append(f"{res['n_wrong_value']}/{dims} kích thước ghi khác số đo thật, ví dụ {w.get('handle')} ({w.get('layer')}) ghi {w.get('shown')!r}, đo {w.get('measured_cad')}")
    if rule.get("chain_max") is not None and res["n_chain"] > rule["chain_max"]:
        bad.append(f"{res['n_chain']} chuỗi kích thước không khép (hở hoặc chồng nhau)")
    listed = res["anchors"]
    serious = [a for a in listed if a.get("severity") not in rule["anchor_ignore"]]
    unseen = res["n_anchor"] - len(listed) if listed and listed[-1].get("severity") not in rule["anchor_ignore"] else 0
    res["n_anchor_serious"] = len(serious) + unseen
    if res["n_anchor_serious"] > rule["anchor_max"]:
        a = serious[0] if serious else {}
        bad.append(f"{res['n_anchor_serious']}/{res['n_anchor']} điểm neo kích thước không nằm trên hình nào {res['anchor_kinds']} (ngưỡng {rule['anchor_max']} điểm nặng hơn {rule['anchor_ignore']}), "
                   f"ví dụ {a.get('handle')} ({a.get('layer')}) {a.get('kind')} tại ({a.get('x', 0):.0f}, {a.get('y', 0):.0f})")
    return res, bad


def check_stats(job: Path, row: dict, disc: str, cfg: dict, path: Path | None = None) -> list:
    """M8: bảng thống kê ở layout `03` so với số cộng lại từ tuyen/<bộ>/<khoá>.json."""
    import ezdxf
    doc = ezdxf.readfile(path or job / "shop" / disc / row["dxf"])
    exp, bad = expected(job, row, disc, cfg), []
    names = {x["id"]: x["name"] for x in cfg["d"]["systems"]}
    agg = defaultdict(lambda: [0, 0.0, [], True])
    for r in exp["runs"]:
        a = agg[(names[r["sid"]].upper(), (r["code"] or "-").upper(), r["size"].upper())]
        a[0] += 1
        a[1] += r["m"]
        nums = numbers(r["size"]) if r["cls"] == "ong_gio" and not r["size"].startswith("rộng") and r["size"] != UNSIZED else []
        if len(nums) >= 2:
            a[2].append(2 * (nums[0] + nums[1]) / 1000 * r["m"])
        elif r["cls"] == "ong_gio":
            a[3] = False
    got = table_rows(doc.layouts.get(next(r["layout"] for r in row["layouts"] if r["kind"] == "stats")))
    shown = {(p[0], p[1], p[2]): p for p in got["pipes"] if not any(c.endswith("…") for c in p[:3])}
    if len(shown) + 0 > len(agg):
        bad.append(f"bảng in {len(shown)} dòng ống, số đo chỉ có {len(agg)} nhóm")
    for key, p in shown.items():
        if key not in agg:
            bad.append(f"dòng ống {key} không có trong số đo")
            continue
        n, m, areas, known = agg[key]
        if p[3] != str(n) or p[4] != f"{m:.2f}":
            bad.append(f"dòng ống {key}: bảng ghi {p[3]} đoạn, {p[4]} m; cộng lại {n} đoạn, {m:.2f} m")
        if len(p) > 5:
            want_area = f"{sum(areas):.2f}" if known and areas else "CHƯA ĐO"
            if p[5] != want_area:
                bad.append(f"dòng ống gió {key}: diện tích bảng ghi {p[5]}, cộng lại {want_area}")
    cut = row.get("stats_cut", 0)
    if len(shown) < len(agg) and not cut:
        bad.append(f"bảng chỉ in {len(shown)}/{len(agg)} nhóm ống mà không báo còn dòng chưa in")
    total = round(sum(r["m"] for r in exp["runs"]), 2)
    if got["total"] != [str(len(exp["runs"])), f"{total:.2f}"]:
        bad.append(f"dòng tổng ống {got['total']}, cộng lại {len(exp['runs'])} đoạn, {total:.2f} m")
    units = Counter()
    for x in exp["devs"]:
        units[x["name"].upper()] += x["n"]
    for name, n in got["devices"]:
        if name.endswith("…"):
            continue
        if units.get(name) != int(n):
            bad.append(f"thiết bị {name!r}: bảng ghi {n}, số đếm {units.get(name)}")
    if len(got["devices"]) < len(units) and not cut:
        bad.append(f"bảng chỉ in {len(got['devices'])}/{len(units)} loại thiết bị mà không báo còn dòng chưa in")
    return bad


# ------------------------------------------------------------------ chạy song song
def _init(job: str) -> None:
    path = Path(job)
    config.use_job(path)
    CTX.update(job=path, meta=json.loads((path / "job.json").read_text(encoding="utf-8")), pairs={p["key"]: p for p in json.loads((path / "pairs.json").read_text(encoding="utf-8"))["pairs"]})


def _one(task: tuple) -> tuple:
    row, disc, recheck = task
    cfg = mep_shop.shop_cfg(disc)
    opts = cs.sheet_options(cs.settings(CTX["job"]), row["key"], row["side"])
    std, info = cs.standard(opts.get("std")), {}
    faces = faces_of(row, cfg)
    bad = check(CTX["job"], row, disc, cfg, std, source=source_counts(row, cfg) if recheck else None, info=info, faces=faces)
    stats = check_stats(CTX["job"], row, disc, cfg)
    if stats:
        bad["M8"] = stats
    if row.get("dwg"):
        dwg = check_dwg(CTX["job"], disc, row, info["n_model"])
        if dwg:
            bad["M7"] = dwg
    audit, why = audit_reasons(shop_file(CTX["job"], disc, row), cfg)
    if why:
        bad["M11"] = why
    return row, std, bad, faces, audit


FAULTS = {                                                             # tên lỗi cấy -> mục phải đỏ
    "chữ rộng 1,0 thay vì 0,85": "M6", "khung nhìn sai tỉ lệ": "M2", "một nét đặt màu riêng": "M5", "mất một ký hiệu (đầu phun, thiết bị)": "M5", "khung tên mất chữ cuối của tên bản vẽ": "M4",
    "mất một nhãn cỡ": "M6", "nhãn cỡ ghi sai chữ": "M6", "nhãn cỡ dời khỏi đoạn": "M6", "đổi bề dày nét của một ống": "M5", "mất một kích thước": "M5",
    "một kích thước ghi xiên": "M5", "một điểm đo rời khỏi nút của tuyến": "M5", "tờ thiết bị quên ẩn lớp ống": "M2", "mất một tờ ống": "M1", "bảng thống kê sai một số": "M8",
    "mất một mép ống gió": "M5", "một tuyến dời hai đầu": "M5",
    "một chữ kích thước dời lên nét ống": "M10", "một nhãn cỡ dời lên nét ống": "M10", "một chữ kích thước dời đè chữ kích thước khác": "M10",
    "chữ của một kích thước ghi số khác số đo": "M11", "một điểm neo kích thước dời ra chỗ trống": "M11",
    "mất một nét tim ống gió": "M5", "nét tim ống gió mất đỉnh ở chân gióng": "M5"}
TEXT_FAULTS = ("một chữ kích thước dời lên nét ống", "một nhãn cỡ dời lên nét ống", "một chữ kích thước dời đè chữ kích thước khác")
AUDIT_FAULTS = ("chữ của một kích thước ghi số khác số đo", "một điểm neo kích thước dời ra chỗ trống")


def layers_by_system(cfg: dict) -> tuple:
    """(lớp chữ theo hệ, lớp ống theo hệ) tính từ quy định, dùng cho lỗi cấy: không cần số đo."""
    lay, pipes = {}, {}
    for x in cfg["d"]["systems"]:
        lay[x["id"]] = {r: cfg["layers"][r].format(id=x["id"]) for r in ROLES}
        pipes[x["id"]] = {x["layer"], *(x.get("by_code") or {}).values(), *(b for _, b in x.get("by_layer") or [])}
        if cfg["centre"].get("on", True):
            pipes[x["id"]] |= {la + cfg["centre"]["suffix"] for la in pipes[x["id"]]}      # lớp nét tim ống gió: cũng là nét ống, chữ phải tránh
    return lay, pipes


def plant_text(doc, name: str, cfg: dict) -> bool:
    """Cấy lỗi chữ đè: dời một chữ kích thước hoặc một nhãn cỡ lên nét ống, hoặc đè lên chữ kích thước khác. Chỉ giữ lần dời làm tăng số chữ vướng đo lại được; không có chỗ thì False."""
    lay, pipes = layers_by_system(cfg)
    std, msp = cs.standard(), doc.modelspace()
    sids = [sid for sid in lay if any(e.dxf.layer == lay[sid]["dim"] for e in msp)]
    total = lambda r: sum(v["any"] for s in r.values() for v in s.values())
    before = total(text_clash(doc, lay, pipes, std, sids))
    for sid in sids:
        strokes = [(p[:2], q[:2]) for e in msp if e.dxftype() == "LWPOLYLINE" and e.dxf.layer in pipes[sid] and not e.closed for p, q in zip(e.get_points("xy"), list(e.get_points("xy"))[1:])]
        strokes = [s for s in strokes if math.dist(*s) > 1500]
        dims = [m for e in msp if e.dxftype() == "DIMENSION" and e.dxf.layer == lay[sid]["dim"] for m in doc.blocks.get(e.dxf.geometry) if m.dxftype() == "MTEXT"]
        labels = [e for e in msp if e.dxftype() == "TEXT" and e.dxf.layer == lay[sid]["note"]]
        tries = []
        if name == "một chữ kích thước dời lên nét ống":
            tries = [(m, "insert", ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 0.0)) for m in dims[:40] for a, b in strokes[:3]]
        elif name == "một nhãn cỡ dời lên nét ống" and strokes:
            for e in labels[:40]:
                high, rot = e.dxf.height, e.dxf.get("rotation", 0.0)
                wide = text_extent(e.dxf.text, high, std)
                c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
                centre = (e.dxf.insert[0] + wide / 2 * c - high / 2 * s, e.dxf.insert[1] + wide / 2 * s + high / 2 * c)
                a, b = min(strokes, key=lambda st: _pt_seg(centre, st[0], st[1]))                                                  # nét ống gần chữ nhất
                length = math.dist(a, b)
                t = max(0.0, min(1.0, ((centre[0] - a[0]) * (b[0] - a[0]) + (centre[1] - a[1]) * (b[1] - a[1])) / length ** 2))
                foot = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))                                                  # chân đường vuông góc từ tâm chữ xuống nét
                tries.append((e, "insert", (e.dxf.insert[0] + foot[0] - centre[0], e.dxf.insert[1] + foot[1] - centre[1], 0.0)))
        elif name == "một chữ kích thước dời đè chữ kích thước khác" and len(dims) >= 2:
            tries = [(dims[i], "insert", (dims[i + 1].dxf.insert[0] + 7.0, dims[i + 1].dxf.insert[1] + 3.0, 0.0)) for i in range(min(len(dims) - 1, 40))]
        for ent, key, value in tries:
            old = tuple(ent.dxf.get(key))
            ent.dxf.set(key, value)
            if total(text_clash(doc, lay, pipes, std, sids)) > before:
                return True
            ent.dxf.set(key, old)
    return False


def plant_audit(doc, name: str, cfg: dict) -> bool:
    """Cấy lỗi cho M11 (cần bộ đọc CAD thứ hai để biết lỗi có lộ ra không; chưa cài thì False).

    "chữ ghi số khác số đo": đặt chữ ghi đè `9999` lên một kích thước (cả thuộc tính ghi đè lẫn chữ trong khối hình); số đo thật giữ nguyên.
    "điểm neo dời ra chỗ trống": dời một chân gióng ra xa đường ghi theo phương vuông góc với phép đo, quá hẳn phần bản vẽ, nên giá trị đo không đổi mà điểm neo không còn nằm trên hình nào;
    thử từng kích thước cho tới khi bộ đọc thứ hai báo thêm điểm neo lơ lửng.
    """
    import tempfile
    if ext_revision.maiyulao_exe() is None:
        return False
    dims = [e for e in doc.modelspace() if e.dxftype() == "DIMENSION" and e.dxf.layer.startswith("NTC-ANNO-DIM-") and round(e.dxf.get("angle", 0)) % 90 == 0]
    if not dims:
        return False
    if name == AUDIT_FAULTS[0]:
        e = dims[0]
        e.dxf.text = "9999"
        for m in doc.blocks.get(e.dxf.geometry):
            if m.dxftype() == "MTEXT":
                m.text = "9999"
        return True
    far = 4.0 * max(abs(v) for e in dims for p in (e.dxf.defpoint2, e.dxf.defpoint3) for v in (p.x, p.y)) + 50000.0
    with tempfile.TemporaryDirectory(prefix="lpspec-cay11-") as tmp:
        probe = Path(tmp) / "do.dxf"
        doc.saveas(probe)
        before = (ext_revision.maiyulao_audit(probe, keep=0).get("n_anchor") or 0)
        for e in dims[:12]:
            old = tuple(e.dxf.defpoint2)
            across = 1 if round(e.dxf.get("angle", 0)) % 180 == 0 else 0           # phép đo ngang thì dời theo y, phép đo dọc thì dời theo x
            side = 1.0 if old[across] >= e.dxf.defpoint[across] else -1.0           # ra phía xa đường ghi: chân gióng không quay lại bản vẽ
            moved = list(old)
            moved[across] += side * far
            e.dxf.defpoint2 = tuple(moved)
            doc.saveas(probe)
            if (ext_revision.maiyulao_audit(probe, keep=0).get("n_anchor") or 0) > before:
                return True
            e.dxf.defpoint2 = old
    return False


def plant(src: Path, out: Path, name: str, row: dict, cfg: dict, disc: str, faces: tuple = ((), ())) -> bool:
    """Cấy một lỗi vào bản sao. Trả False khi tờ này không có chỗ để cấy lỗi đó (ví dụ không có ống gió)."""
    import ezdxf
    doc = ezdxf.readfile(src)
    msp = doc.modelspace()
    d = cfg["d"]
    sym = {x["sym"] for x in d["systems"]}
    pipes = {la for x in d["systems"] for la in ([x["layer"]] + list((x.get("by_code") or {}).values()) + [b for _, b in x.get("by_layer") or []])}
    notes = {cfg["layers"]["note"].format(id=x["id"]) for x in d["systems"]}
    devices = next(r for r in row["layouts"] if r["kind"] == "devices")
    pipe_sheet = next(r for r in row["layouts"] if r["kind"] == "pipes")
    main = lambda name2: max((e for e in doc.layouts.get(name2) if e.dxftype() == "VIEWPORT" and e.dxf.get("id", 0) != 1), key=lambda e: e.dxf.width * e.dxf.height)
    lines = [e for e in msp if e.dxftype() == "LWPOLYLINE" and e.dxf.layer in pipes and not e.closed]
    mine = [e for e in msp if e.dxf.layer in sym]
    labels = [e for e in msp if e.dxftype() == "TEXT" and e.dxf.layer in notes]
    if name.startswith("chữ rộng"):
        for e in doc.layouts.get(devices["layout"]):
            if e.dxftype() == "INSERT":
                for a in e.attribs:
                    a.dxf.width = 1.0
    elif name == "khung nhìn sai tỉ lệ":
        main(pipe_sheet["layout"]).dxf.view_height *= 1.5
    elif name == "một nét đặt màu riêng":
        lines[0].dxf.color = 1
    elif name.startswith("mất một ký hiệu"):
        if not mine:
            return False
        msp.delete_entity(mine[-1])
    elif name.startswith("khung tên mất chữ"):
        last = [a for e in doc.layouts.get(devices["layout"]) if e.dxftype() == "INSERT" for a in e.attribs if a.dxf.tag.startswith("TEN_BAN_VE_") and a.dxf.text][-1]
        last.dxf.text = " ".join(last.dxf.text.split()[:-1])
    elif name == "mất một nhãn cỡ":
        if not labels:
            return False
        msp.delete_entity(labels[0])
    elif name == "nhãn cỡ ghi sai chữ":
        if not labels:
            return False
        labels[0].dxf.text = "DN999"
    elif name == "nhãn cỡ dời khỏi đoạn":
        if not labels:
            return False
        labels[0].dxf.insert = (labels[0].dxf.insert[0] + 20000.0, labels[0].dxf.insert[1] + 20000.0, 0)
    elif name == "đổi bề dày nét của một ống":
        lines[0].dxf.const_width = lines[0].dxf.const_width * 3 + 1
    elif name == "mất một kích thước":
        doc.modelspace().delete_entity(next(e for e in msp if e.dxftype() == "DIMENSION" and e.dxf.layer.startswith("NTC-ANNO-DIM-")))
    elif name == "tờ thiết bị quên ẩn lớp ống":
        v = main(devices["layout"])
        keep = [x for x in v.frozen_layers if x not in pipes]
        if len(keep) == len(v.frozen_layers):
            return False
        v.frozen_layers = keep
    elif name == "mất một tờ ống":
        doc.layouts.delete(pipe_sheet["layout"])
    elif name == "bảng thống kê sai một số":
        stats = next(r for r in row["layouts"] if r["kind"] == "stats")
        cell = next(e for e in doc.layouts.get(stats["layout"]) if e.dxftype() == "TEXT" and re.fullmatch(r"\d+\.\d\d", e.dxf.text))
        cell.dxf.text = "9999.99"
    elif name == "mất một mép ống gió":
        edge = next((e for e in lines if e.dxf.const_width and abs(e.dxf.const_width - cfg["edge_weight_mm"] * (row["detail_scale"] or row["scale"])) < 1e-6), None)
        if not edge:
            return False
        msp.delete_entity(edge)
    elif name in ("mất một nét tim ống gió", "nét tim ống gió mất đỉnh ở chân gióng"):
        suffix = cfg["centre"]["suffix"]
        found = [e for e in msp if e.dxftype() == "LWPOLYLINE" and e.dxf.layer.endswith(suffix) and (name.startswith("mất") or len(e) >= 3)]
        if not found:
            return False
        if name.startswith("mất"):
            msp.delete_entity(found[0])
        else:
            pts = [p[:2] for p in found[0].get_points("xy")]
            found[0].set_points([pts[0], pts[-1]])
    elif name == "một tuyến dời hai đầu":
        pts = [p[:2] for p in lines[0].get_points("xy")]
        lines[0].set_points([(p[0] + 333.0, p[1] + 333.0) for p in pts])
    elif name in TEXT_FAULTS:
        if not plant_text(doc, name, cfg):
            return False
    elif name in AUDIT_FAULTS:
        if not plant_audit(doc, name, cfg):
            return False
    elif name in ("một kích thước ghi xiên", "một điểm đo rời khỏi nút của tuyến"):
        grid = cs.standard()["layers"]["grid"]
        ups = [e.dxf.start[0] for e in msp if e.dxftype() == "LINE" and e.dxf.layer == grid and abs(e.dxf.start[0] - e.dxf.end[0]) < abs(e.dxf.start[1] - e.dxf.end[1])]
        every_pt = [tuple(e.dxf.defpoint2)[:2] for e in msp if e.dxftype() == "DIMENSION"] + [tuple(e.dxf.defpoint3)[:2] for e in msp if e.dxftype() == "DIMENSION"]
        walls_x = [x for x, _, _ in faces[0]]                          # điểm đo nằm trên mặt tường đứng thì dời dọc vẫn còn trên tường: không phải điểm lạc
        free = lambda e, dy: (all(abs(e.dxf.defpoint2[0] - x) > 500 for x in ups) and all(abs(e.dxf.defpoint2[0] - x) > 5 for x in walls_x)
                              and all(math.dist((e.dxf.defpoint2[0], e.dxf.defpoint2[1] + dy), q) > 60 for q in every_pt))
        dims = [e for e in msp if e.dxftype() == "DIMENSION" and e.dxf.layer.startswith("NTC-ANNO-DIM-") and round(e.dxf.get("angle", 0)) % 180 == 0]
        if name == "một kích thước ghi xiên":
            if not dims:
                return False
            dims[0].dxf.angle = 30
        else:
            for shift in (777.0, 1234.0, -1234.0, 2345.0, -2345.0):    # chọn chỗ dời không trúng điểm đo nào khác: dời vào một nút khác thì không còn là điểm đo lạc
                pick = next((e for e in dims if free(e, shift)), None)
                if pick:
                    pick.dxf.defpoint2 = (pick.dxf.defpoint2[0], pick.dxf.defpoint2[1] + shift, 0)
                    break
            else:
                return False
    doc.saveas(out)
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--job", default=str(JOB))
    ap.add_argument("--disc", nargs="*", default=["fp", "acmv"])
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--pdf", type=int, default=3, help="số tệp đọc lại nền và trục từ PDF gốc")
    ap.add_argument("--only", nargs="*", default=[], help="chỉ kiểm các tờ có khoá này")
    ap.add_argument("--min-dwg", type=int, default=3, help="số tệp .dwg tối thiểu mỗi bộ môn (khi máy có AutoCAD)")
    a = ap.parse_args()
    job, t0 = Path(a.job), time.time()
    config.use_job(job)
    ok = True
    for disc in a.disc:
        index = json.loads((job / "shop" / f"{disc}.json").read_text(encoding="utf-8"))
        cfg = mep_shop.shop_cfg(disc)
        rows = [r for r in index["sheets"] if not a.only or r["key"] in a.only]
        recheck = {(r["key"], r["side"]) for r in sorted(rows, key=lambda r: -r["counts"]["background"])[: a.pdf]}
        workers = parallel.safe_workers(a.workers)
        with parallel.pool(max(1, min(workers, len(rows) or 1)), initializer=_init, initargs=(str(job),)) as ex:
            results = list(ex.map(_one, [(row, disc, (row["key"], row["side"]) in recheck) for row in rows]))
        red = Counter(g for _, _, bad, _, _ in results for g in bad)
        n_dims = sum(sum(r["dims"].values()) for r in rows)
        print(f"bộ shop {disc}: {len(rows)} tệp · {sum(len(r['layouts']) for r in rows)} tờ · {n_dims} kích thước · {sum(r['counts']['runs'] for r in rows)} tuyến · "
              f"{sum(sum(v['n'] for v in r['labels'].values()) for r in rows)} nhãn cỡ · {sum(r['heads']['solid'] + r['heads']['hollow'] for r in rows)} đầu phun · nền và trục đọc lại từ PDF ở {len(recheck)} tệp · "
              f"{sum(1 for r in rows if r.get('dwg'))} tệp .dwg · bỏ qua {len(index['skipped'])} tờ")
        audited = [r[4] for r in results if r[4] is not None and not r[4].get("error")]
        for gate in ("M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8", "M10", "M11"):
            if gate == "M11" and not audited and not red.get("M11"):
                print(f"  {disc} M11  bỏ qua  chưa cài maiyulao-cad (hoặc `mep_shop.second_reader.on` tắt): kích thước chưa được soát độc lập. {ext_revision.maiyulao_install_hint()[:90]}")
                continue
            n = red.get(gate, 0)
            more = (f" · maiyulao-cad đọc {sum(a['total_dims'] or 0 for a in audited)} kích thước, {sum(a['n_wrong_value'] for a in audited)} ghi sai số đo, {sum(a['n_anchor'] for a in audited)} điểm neo cảnh báo (nặng {sum(a.get('n_anchor_serious', 0) for a in audited)}), "
                    f"{sum(a['n_chain'] for a in audited)} chuỗi hở") if gate == "M11" else ""
            print(f"  {disc} {gate}  {'XANH' if not n else 'ĐỎ  '}  {len(rows) - n}/{len(rows)} tệp đạt{more}")
            for row, _, bad, _, _ in [r for r in results if gate in r[2]][:4]:
                print(f"        {row['key']} {row['side']}: {bad[gate][0][:300]}")
        ok = ok and not red
        n_dwg = sum(1 for r in rows if r.get("dwg"))
        if index.get("converter") and not a.only and n_dwg < a.min_dwg:
            print(f"  {disc} M7  ĐỎ    chỉ có {n_dwg} tệp .dwg, cần ít nhất {a.min_dwg}")
            ok = False
        if disc == "fp" and not a.only:                               # số đầu phun của cả hồ sơ bằng số của bước đếm (quantity.json)
            q = json.loads((job / "quantity.json").read_text(encoding="utf-8"))["counts"]
            want = sum(x[rows[0]["side"]] for x in q if x["name"].startswith("Đầu phun"))
            have = sum(r["heads"]["solid"] + r["heads"]["hollow"] for r in rows)
            all_keys = set(mep_shop_keys(job, disc, rows[0]["side"]))
            if all_keys == {r["key"] for r in rows}:
                print(f"  {disc} M5  {'XANH' if have == want else 'ĐỎ  '}  đầu phun cả hồ sơ trên bản shop {have}, bước đếm (quantity.json) {want}")
                ok = ok and have == want
            else:
                print(f"  {disc} M5  chưa đo  đầu phun cả hồ sơ so quantity.json: bản shop mới có {len(rows)}/{len(all_keys)} tờ")

        # M9: lỗi cấy trên tờ có nhiều kích thước nhất
        row, std, bad0, faces0, _ = max(results, key=lambda r: (not set(r[2]) - {"M7"}, bool(r[0]["counts"]["axes"]), sum(r[0]["dims"].values()) + r[0]["counts"]["duct_edges"]))   # ưu tiên tờ xanh để lỗi cấy là thứ duy nhất làm nó đỏ
        caught, skipped = {}, []
        with tempfile.TemporaryDirectory(prefix="lpspec-cay-") as tmp:
            _init(str(job))
            for name, gate in FAULTS.items():
                out = Path(tmp) / "cay.dxf"
                shutil.copyfile(job / "shop" / disc / row["dxf"], out)
                if not plant(out, out, name, row, cfg, disc, faces0):
                    skipped.append(name)
                    continue
                got = set(check(job, row, disc, cfg, std, out, faces=faces0))
                if gate == "M8":
                    got |= {"M8"} if check_stats(job, row, disc, cfg, out) else set()
                if gate == "M11":
                    got |= {"M11"} if audit_reasons(out, cfg)[1] else set()
                caught[name] = (gate, sorted(got))
        clean = not {g for g in bad0 if g != "M7"}
        hit = all(gate in got for gate, got in caught.values()) and len(caught) >= 6
        print(f"  {disc} M9  {'XANH' if clean and hit else 'ĐỎ  '}  lỗi cấy trên {row['key']} (chưa cấy: {'xanh' if clean else 'đỏ ' + str(sorted(bad0))}; cấy được {len(caught)}/{len(FAULTS)}, không có chỗ cấy: {len(skipped)})")
        for name, (gate, got) in caught.items():
            print(f"        {'bắt được' if gate in got else 'LỌT':9} {name}: phải đỏ {gate}, đỏ {got or 'không mục nào'}")
        for name in skipped:
            print(f"        không cấy được {name}: tờ này không có chỗ cho lỗi đó")
        ok = ok and clean and hit
    print(f"{'XANH' if ok else 'ĐỎ'} · {time.time() - t0:.0f} s")
    return 0 if ok else 1


def mep_shop_keys(job: Path, disc: str, side: str) -> list:
    from lpspec import mep_shop_view
    return mep_shop_view.sheets_of(job, disc, side)


if __name__ == "__main__":
    raise SystemExit(main())
