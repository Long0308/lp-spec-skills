# -*- coding: utf-8 -*-
"""CỔNG "bỏ kích thước của mẫu rồi dựng lại": đo độ giống giữa cách lõi `electrical_shop` đặt kích thước và cách nhà thầu ghi trên các bộ shop điện mẫu.

    python -P cong/gauntlet_dung_lai_mau.py --mau <thư mục bộ mẫu> [--cache <thư mục đệm>] [--only m3 m6] [--anh] [--cay] [--tuong <regex lớp tường thêm>] [--vong <nhãn>]

Bộ mẫu là hồ sơ của dự án khác, chỉ đọc: đường dẫn qua `--mau` hoặc biến môi trường LPSPEC_SHOP_SAMPLES; không tệp mẫu nào được chép vào skill,
tên lớp của mẫu chỉ in ra màn hình và nằm trong thư mục đệm. Mỗi tệp .dwg (hoặc .dxf) là một bộ mẫu, gọi theo tên tệp (m0 … m7).

Phép đo, với từng bộ mẫu:
  1. Đọc bằng lõi CAD Rust kèm skill (tiến trình con, 10 đến 60 s một tệp, ít bộ nhớ) và lưu phần trích (kích thước, nét theo lớp, khối, chữ)
     vào thư mục đệm; các lượt sau đọc đệm.
  2. Bỏ mọi DIMENSION; giữ lại đoạn ống (lớp ống tự dò: lớp có nhiều mét nét vuông góc nhất khớp mẫu tên ống, in ra để kiểm), gốc khối thiết bị,
     mặt tường và lưới trục của chính nền kiến trúc trong tệp (lớp xref đã gắn, khớp `electrical.shop.background.walls` cộng `--tuong`).
     Bản chép chỉ có thiết bị, không có ống (tờ bố trí thiết bị của nhà thầu) cũng được đo (DI-23): gom theo tâm khối.
  3. Gọi ĐÚNG các hàm lõi mà bước dựng shop gọi (`conduit_runs`, `split_faces`, `chain_marks`, `offset_mark`, `device_marks`, `place_chain`)
     với quy định của profile; không chép luật vào cổng.
  4. So từng kích thước gốc với kích thước lõi sinh: cùng phương, hai điểm đo trùng trong dung sai T dọc phương đo và LAT ngang phương đo.
     Chỉ số: tỉ lệ kích thước gốc dựng lại được; tỉ lệ kích thước lõi có trong bản gốc; phân loại kích thước gốc chưa dựng được theo hai đầu
     (mốc dọc tuyến / đường tuyến vuông góc / gốc khối / tường / trục / khác); kích thước lõi thừa theo loại (mắt chuỗi, định vị).
  --anh: vẽ hai vùng của hai tệp (kích thước gốc xanh, lõi đỏ, trùng xanh lá) vào thư mục đệm để soi bằng mắt.
  --cay: bốn lỗi cấy trên một tệp (dời tuyến ống 500 mm, đổi phương kích thước lõi, bỏ mốc tường, dời điểm đo gốc) phải làm tỉ lệ tụt.
Thoát 0 khi đo xong (và lỗi cấy đều bị bắt nếu có --cay); cổng này đo, không chấm đạt hay hỏng.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
from lpspec import arch, cad_shopdrawing_sheet as cs, electrical_shop as es, equipment     # noqa: E402
from lpspec.ext_revision import maiyulao_exe                                               # noqa: E402

T_ALONG, T_ACROSS, T_DEVICE = 30.0, 120.0, 60.0           # dung sai: dọc phương đo, ngang phương đo (chặt), tới tâm khối (mm)
T_LOOSE = 1500.0                                           # ngang phương đo, lỏng: nhà thầu hay bắt điểm đo vào mép ký hiệu hoặc nhánh cạnh tuyến, cách tuyến vài trăm mm
T_CROSS = 30.0                                             # nhánh vuông góc hụt tới tuyến không quá mức này vẫn coi là rẽ từ tuyến (tạo nút); dữ liệu bốc của lõi nối đúng điểm nên không cần nới
CONDUIT_RX = r"CONDUIT|CONDUILT|ỐNG|ống|(?:^|[^A-Z])ONG(?:$|[^A-Z])"
GRID_RX = r"GRID|TRUC|TRỤC|AXIS|轴|LUOI|LƯỚI"
SKIP_INSERT_RX = r"DIM|TXT|TEXT|NOTE|TITLE|KHUNG|FRAME"
RUN_TYPES = "LINE,LWPOLYLINE,POLYLINE,ARC,CIRCLE"


# ------------------------------------------------------------------ đọc bộ mẫu qua lõi Rust, lưu đệm
def _rust(args: list, out: Path, timeout: int = 600) -> dict:
    exe = maiyulao_exe()
    if exe is None:
        raise SystemExit("chưa có lõi CAD Rust (vendor/maiyulao-cad): cổng cần nó để đọc bộ mẫu")
    with out.open("wb") as fh:
        cp = subprocess.run([str(exe), *args, "--json"], stdout=fh, stderr=subprocess.PIPE, timeout=timeout)
    if cp.returncode != 0:
        raise SystemExit(f"lõi Rust thoát {cp.returncode}: {cp.stderr.decode('utf-8', 'replace')[-400:]}")
    return json.loads(out.read_text(encoding="utf-8"))


def _depth(e: dict) -> int:
    return len(e.get("block_path") or [])


def extract(src: Path, cache: Path, wall_rx: str) -> dict:
    """Phần trích của một bộ mẫu: kích thước, nét của các lớp ống / tường / trục, khối, chữ. Ghi `cache` và trả về."""
    tmp = cache.with_suffix(".tmp.json")
    t0 = time.time()
    lay = _rust(["query", str(src), "--layout", "Model", "--type", RUN_TYPES, "--group-by", "layer"], tmp)
    layers = {g["layer"]: g["count"] for g in lay.get("groups") or []}
    pick = re.compile(f"{CONDUIT_RX}|{GRID_RX}|{wall_rx}", re.I)
    wanted = [la for la in layers if pick.search(la) and "," not in la]
    segments, circles, arcs = defaultdict(list), [], Counter()
    for i in range(0, len(wanted), 40):
        d = _rust(["query", str(src), "--layout", "Model", "--type", RUN_TYPES, "--layer", ",".join(wanted[i:i + 40]), "--include-points", "--limit", "0"], tmp)
        for e in d.get("entities") or []:
            la, dep, pts = e["layer"], _depth(e), [tuple(p[:2]) for p in e.get("points") or []]
            if e["etype"] == "CIRCLE":
                b = e.get("bbox") or [0, 0, 0, 0]
                circles.append([la, (b[0] + b[2]) / 2, (b[1] + b[3]) / 2, (b[2] - b[0]) / 2, dep])
                continue
            if e["etype"] == "ARC":
                arcs[la] += 1
                continue
            if e.get("closed") and len(pts) > 2:
                pts.append(pts[0])
            for a, b in zip(pts, pts[1:]):
                if math.dist(a, b) >= 1.0:
                    segments[la].append([round(a[0], 1), round(a[1], 1), round(b[0], 1), round(b[1], 1), dep])
    d = _rust(["query", str(src), "--layout", "Model", "--type", "DIMENSION", "--include-points", "--limit", "0"], tmp)
    dims, nested = [], 0
    for e in d.get("entities") or []:
        if _depth(e):
            nested += 1
            continue
        g = e.get("dimension") or {}
        if g.get("dimension_type") not in ("linear", "aligned", "rotated") or not g.get("defpoint1") or not g.get("defpoint2"):
            continue
        ang = round(g.get("angle_deg") or 0.0) % 180
        if ang not in (0, 90):
            dims.append({"layer": e["layer"], "skew": True})
            continue
        p1, p2, dl = g["defpoint1"][:2], g["defpoint2"][:2], (g.get("dim_line_point") or p2)[:2]
        hor = ang == 0
        dims.append({"layer": e["layer"], "hor": hor, "p1": [round(v, 1) for v in p1], "p2": [round(v, 1) for v in p2], "line": round(dl[1] if hor else dl[0], 1),
                     "measured": round(g.get("measured_cad") or 0.0, 1), "text": e.get("text") or "", "override": bool(g.get("override_text")), "style": g.get("style_name") or ""})
    d = _rust(["query", str(src), "--layout", "Model", "--type", "ANY_TEXT", "--limit", "0"], tmp)
    texts = []
    for e in d.get("entities") or []:
        b = e.get("bbox")
        if not b or not (e.get("text") or "").strip():
            continue
        texts.append({"t": e["text"].strip()[:60], "layer": e["layer"], "box": [round(v, 1) for v in b], "h": round(e.get("height") or 0.0, 1), "rot": round(e.get("rotation_deg") or 0.0, 1), "depth": _depth(e), "type": e["etype"]})
    inserts = read_inserts(src, tmp)
    tmp.unlink(missing_ok=True)
    data = {"source": src.name, "seconds": round(time.time() - t0, 1), "layers": layers, "segments": segments, "circles": circles, "arcs": dict(arcs),
            "dims": dims, "dims_nested": nested, "texts": texts, "inserts": inserts}
    cache.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


def read_inserts(src: Path, tmp: Path) -> list:
    """Khối chèn cấp cao nhất (và khối có thuộc tính tới cấp 2): gốc chèn, TÂM hộp bao (điểm đo của nhà thầu bám tâm ký hiệu, gốc chèn có thể ở góc), thuộc tính."""
    d = _rust(["query", str(src), "--layout", "Model", "--instances", "--limit", "0"], tmp)
    inserts = []
    for e in d.get("instances") or d.get("entities") or []:
        dep = len(e.get("insert_handle_path") or [1]) - 1
        if dep == 0 or (dep <= 2 and e.get("attribs")):
            b = e.get("bbox")
            inserts.append({"name": e.get("block_name") or e.get("raw_block_name") or "", "layer": e.get("layer") or "", "x": round(e.get("x") or 0.0, 1), "y": round(e.get("y") or 0.0, 1),
                            "c": [round((b[0] + b[2]) / 2, 1), round((b[1] + b[3]) / 2, 1)] if b else None, "size": [round(b[2] - b[0]), round(b[3] - b[1])] if b else None,
                            "rot": round(e.get("rotation_deg") or 0.0, 1), "attribs": {k: str(v)[:40] for k, v in (e.get("attribs") or {}).items()}, "depth": dep})
    return inserts


def load_sample(src: Path, cache_dir: Path, wall_rx: str) -> dict:
    cache = cache_dir / f"{src.stem}.json"
    if cache.is_file() and cache.stat().st_mtime >= src.stat().st_mtime:
        data = json.loads(cache.read_text(encoding="utf-8"))
        if data["inserts"] and "c" not in data["inserts"][0]:            # đệm cũ chưa có tâm khối: chỉ đọc lại phần khối
            data["inserts"] = read_inserts(src, cache.with_suffix(".tmp.json"))
            cache.with_suffix(".tmp.json").unlink(missing_ok=True)
            cache.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return data
    return extract(src, cache, wall_rx)


# ------------------------------------------------------------------ từ phần trích ra dữ liệu đầu vào của lõi
def _ortho(seg: list) -> bool:
    return min(abs(seg[0] - seg[2]), abs(seg[1] - seg[3])) <= 1.0 < max(abs(seg[0] - seg[2]), abs(seg[1] - seg[3]))


def conduit_layers(data: dict) -> list:
    """Lớp ống: các lớp cấp cao nhất khớp mẫu tên ống, xếp theo mét nét vuông góc; giữ lớp có từ 20 % mét của lớp nhiều nhất."""
    rx = re.compile(CONDUIT_RX, re.I)
    metres = {la: sum(math.dist(s[:2], s[2:4]) for s in segs if s[4] == 0 and _ortho(s)) / 1000 for la, segs in data["segments"].items() if rx.search(la)}
    if not metres:
        return []
    top = max(metres.values())
    return [la for la, m in sorted(metres.items(), key=lambda kv: -kv[1]) if m >= 0.2 * top and m > 5]


def legs_of(data: dict, layers: list) -> list:
    return [((s[0], s[1]), (s[2], s[3])) for la in layers for s in data["segments"].get(la, []) if s[4] == 0]


def wall_segments(data: dict, wall_rx: str) -> list:
    rx = re.compile(wall_rx, re.I)
    return [((s[0], s[1]), (s[2], s[3])) for la, segs in data["segments"].items() if rx.search(la) for s in segs if _ortho(s)]


def devices_of(data: dict, max_mm: float | None = None) -> list:
    """Gốc khối thiết bị: khối cấp cao nhất không nằm trên lớp chữ, kích thước, khung. `max_mm`: bỏ khối có hộp bao lớn hơn mức này (xref nền, cụm nội thất)
    khi lấy tâm thiết bị cho chuỗi định vị thiết bị; None là lấy mọi khối như trước."""
    skip = re.compile(SKIP_INSERT_RX, re.I)
    return [tuple(i["c"]) if i.get("c") else (i["x"], i["y"]) for i in data["inserts"] if i["depth"] == 0 and not skip.search(i["layer"]) and not skip.search(i["name"])
            and (max_mm is None or (i.get("size") and max(i["size"]) <= max_mm))]


def grid_from_names(data: dict, extent: tuple) -> tuple:
    """Lưới trục đọc theo cách của lõi (`grid_axes`: cùng tên ở hai đầu đối diện) từ chữ và thuộc tính khối trong vùng `extent`."""
    items = []
    for t in data["texts"]:
        b = t["box"]
        if arch._AXIS.match(t["t"]) and extent[0] <= (b[0] + b[2]) / 2 <= extent[2] and extent[1] <= (b[1] + b[3]) / 2 <= extent[3]:
            items.append((t["t"], b[0], b[1], b[2], b[3]))
    for i in data["inserts"]:
        for v in i["attribs"].values():
            if arch._AXIS.match(v.strip()) and extent[0] <= i["x"] <= extent[2] and extent[1] <= i["y"] <= extent[3]:
                items.append((v.strip(), i["x"] - 300, i["y"] - 300, i["x"] + 300, i["y"] + 300))
    ver, hor = es.grid_axes(items, extent[2] - extent[0], extent[3] - extent[1])
    return ver, hor


def grid_from_lines(data: dict, extent: tuple) -> tuple:
    """Lưới trục theo nét: đoạn thẳng đứng hoặc ngang trên lớp trục dài từ 30 % vùng vẽ. Dùng khi tệp không đọc được tên trục."""
    rx = re.compile(GRID_RX, re.I)
    ver, hor = {}, {}
    w, h = extent[2] - extent[0], extent[3] - extent[1]
    for la, segs in data["segments"].items():
        if not rx.search(la):
            continue
        for s in segs:
            if not _ortho(s):
                continue
            a, b = (s[0], s[1]), (s[2], s[3])
            if abs(a[0] - b[0]) <= 1.0 and abs(a[1] - b[1]) >= 0.3 * h and extent[0] - 2000 <= a[0] <= extent[2] + 2000:
                ver.setdefault(round(a[0] / 50), (a, b))
            elif abs(a[1] - b[1]) <= 1.0 and abs(a[0] - b[0]) >= 0.3 * w and extent[1] - 2000 <= a[1] <= extent[3] + 2000:
                hor.setdefault(round(a[1] / 50), (a, b))
    return {f"V{i}": v for i, v in enumerate(ver.values())}, {f"H{i}": v for i, v in enumerate(hor.values())}


def _extent(pts: list, pad: float = 0.0) -> tuple:
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad)


def clusters(pts: list, gap: float) -> list:
    """Gom điểm thành các cụm (bản chép của mặt bằng đặt cạnh nhau): hai điểm cách nhau dưới `gap` theo cả hai trục thì cùng cụm. Trả [(x0, y0, x1, y1)]."""
    boxes = []
    for p in sorted(pts):
        for b in boxes:
            if b[0] - gap <= p[0] <= b[2] + gap and b[1] - gap <= p[1] <= b[3] + gap:
                b[0], b[1], b[2], b[3] = min(b[0], p[0]), min(b[1], p[1]), max(b[2], p[0]), max(b[3], p[1])
                break
        else:
            boxes.append([p[0], p[1], p[0], p[1]])
    merged = True
    while merged:
        merged = False
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                a, b = boxes[i], boxes[j]
                if a[0] - gap <= b[2] and b[0] - gap <= a[2] and a[1] - gap <= b[3] and b[1] - gap <= a[3]:
                    boxes[i] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                    del boxes[j]
                    merged = True
                    break
            if merged:
                break
    return [tuple(b) for b in boxes]


# ------------------------------------------------------------------ dựng lại bằng lõi và so với bản gốc
def rebuild(legs: list, devices: list, walls: list, axes: tuple | None, shop: dict, std: dict, ann: float, flip: bool = False, fixtures: list | None = None) -> tuple:
    """Kích thước lõi sinh cho các tuyến ống, đúng trình tự của `electrical_shop.build`: lượt một chuỗi dọc tuyến, lượt hai kích thước định vị,
    lượt ba chuỗi định vị thiết bị theo hàng, cột (`device_marks`, khoá `device_dims`; `fixtures` = tâm thiết bị, danh sách đã đặt riêng như tờ thiết bị).

    Trả (kích thước lõi [{hor, line, lo, hi, kind, run}], tuyến, số đoạn xiên, mặt tường đã tách). `flip` (lỗi cấy) đổi phương của mọi kích thước lõi.
    """
    runs, oblique = es.conduit_runs(legs, shop["run_tol_mm"], shop["run_gap_mm"])
    H, V = [r for r in runs if r["hor"]], [r for r in runs if not r["hor"]]
    for mine, other in ((H, V), (V, H)):                                # nút thêm: tuyến vuông góc cắt qua, gốc khối nằm trên tuyến (lõi chia đoạn ống ở mỗi thiết bị)
        for r in mine:
            extra = {o["line"] for o in other if r["lo"] - T_ALONG <= o["line"] <= r["hi"] + T_ALONG and o["lo"] - T_CROSS <= r["line"] <= o["hi"] + T_CROSS}
            extra |= {(x if r["hor"] else y) for x, y in devices if abs((y if r["hor"] else x) - r["line"]) <= T_ACROSS and r["lo"] <= (x if r["hor"] else y) <= r["hi"]}
            r["nodes"] = sorted(set(r["nodes"]) | extra)
    faces = es.split_faces(walls, shop["wall_min_mm"]) if shop.get("wall_ties", True) else ([], [])
    wall_reach = shop["wall_reach_mm"] if faces[0] or faces[1] else 0.0
    wall_tol = shop.get("wall_tol_mm", 50.0)
    away, dim_gap = std["dim"]["line_offset_mm"] * ann, shop.get("dim_gap_mm", 6.0) * ann
    ours, placed = [], []
    least_run = shop.get("chain_min_run_mm", 0.0)
    for i, run in enumerate(runs):
        if run["hi"] - run["lo"] < least_run:
            continue
        marks = es.chain_marks(run, axes, shop["dim_min_mm"], shop["grid_reach_mm"], faces, wall_reach, wall_tol, shop.get("chain_cross_axes", True))
        spot = es.place_chain(placed, run["hor"], run["line"], [x for x, _ in marks], away, dim_gap, shop["run_gap_mm"]) if marks else None
        if spot:
            for (a, fa), (b, fb) in zip(marks, marks[1:]):
                ours.append({"hor": run["hor"] != flip, "line": run["line"], "lo": a, "hi": b, "kind": "chain", "run": i, "fixed": fa + fb})
    for i, run in enumerate(runs):
        off = es.offset_mark(run, axes, shop["dim_min_mm"], shop["grid_reach_mm"], faces, wall_reach, wall_tol) if run["hi"] - run["lo"] >= shop["offset_min_run_mm"] else None
        spot = es.place_chain(placed, not run["hor"], run["lo"], sorted(off), away, dim_gap, shop["run_gap_mm"], first=1.0 if run["hor"] else -1.0) if off else None
        if spot:
            lo, hi = sorted(off)
            ours.append({"hor": (not run["hor"]) != flip, "line": run["lo"], "lo": lo, "hi": hi, "kind": "offset", "run": i, "fixed": 1})
    dev_cfg = shop.get("device_dims") or {}
    if dev_cfg.get("on") and fixtures:
        placed_dev, dev_same = [], dev_cfg.get("same_mm", 30.0)
        for ch in es.device_marks(fixtures, faces, dev_cfg["min_mm"], dev_cfg["reach_mm"], dev_cfg["row_mm"], wall_tol, dev_same):
            xs = [x for x, _ in ch["marks"]]
            if es.place_chain(placed_dev, ch["hor"], ch["line"], xs, away, dim_gap, dev_same):
                for (a, fa), (b, fb) in zip(ch["marks"], ch["marks"][1:]):
                    ours.append({"hor": ch["hor"] != flip, "line": ch["line"], "lo": a, "hi": b, "kind": "device", "run": -1, "fixed": fa + fb})
    return ours, runs, oblique, faces


def orig_dims(data: dict, shift: float = 0.0) -> list:
    """Kích thước gốc thẳng ngang hoặc dọc: {hor, lo, hi, lines (toạ độ phương kia của hai điểm đo), line (đường ghi), layer}. `shift` (lỗi cấy) dời hai điểm đo."""
    out = []
    for d in data["dims"]:
        if d.get("skew"):
            continue
        a, b = d["p1"], d["p2"]
        k = 0 if d["hor"] else 1
        lo, hi = sorted((a[k] + shift, b[k] + shift))
        if hi - lo < 1.0:
            continue
        out.append({"hor": d["hor"], "lo": lo, "hi": hi, "lines": (a[1 - k], b[1 - k]), "line": d["line"], "layer": d["layer"], "pts": ((a[0] + shift * (k == 0), a[1] + shift * (k == 1)), (b[0] + shift * (k == 0), b[1] + shift * (k == 1)))})
    return out


class Marks:
    """Tra nhanh: mốc dọc tuyến, đường tuyến vuông góc, gốc khối, mặt tường, trục."""

    def __init__(self, runs: list, ours: list, devices: list, faces: tuple, axes: tuple | None):
        self.runs = runs
        self.marks = defaultdict(list)                                  # theo phương: (đường, lo, hi, [mốc])
        by_run = defaultdict(set)
        for o in ours:
            if o["kind"] == "chain":
                by_run[o["run"]] |= {o["lo"], o["hi"]}
        for i, r in enumerate(runs):
            self.marks[r["hor"]].append((r["line"], r["lo"], r["hi"], sorted(by_run[i]) or r["nodes"]))
        self.devices = devices
        self.faces = faces
        self.axes = [*(axes[0].values() if axes else []), *(axes[1].values() if axes else [])]

    def on_run(self, hor: bool, x: float, lines: tuple) -> bool:
        return any(min(abs(line - v) for v in lines) <= T_LOOSE and any(abs(x - m) <= T_ALONG for m in ms) for line, lo, hi, ms in self.marks[hor])

    def kind(self, d: dict, k: int) -> str:
        x = d["lo"] if k == 0 else d["hi"]
        pt = d["pts"][0] if abs(d["pts"][0][0 if d["hor"] else 1] - x) <= abs(d["pts"][1][0 if d["hor"] else 1] - x) else d["pts"][1]
        if self.on_run(d["hor"], x, d["lines"]):
            return "A"
        y = pt[1] if d["hor"] else pt[0]
        if any(abs(line - x) <= T_ALONG and lo - T_ACROSS <= y <= hi + T_ACROSS for line, lo, hi, _ in self.marks[not d["hor"]]):
            return "B"
        if any(math.dist(pt, q) <= T_DEVICE for q in self.devices):
            return "C"
        tol = T_ALONG
        if d["hor"]:
            if any(abs(fx - pt[0]) <= tol and y0 - T_ACROSS <= pt[1] <= y1 + T_ACROSS for fx, y0, y1 in self.faces[0]):
                return "W"
        elif any(abs(fy - pt[1]) <= tol and x0 - T_ACROSS <= pt[0] <= x1 + T_ACROSS for fy, x0, x1 in self.faces[1]):
            return "W"
        for (x0, y0), (x1, y1) in self.axes:
            length = math.hypot(x1 - x0, y1 - y0) or 1.0
            if abs((x1 - x0) * (pt[1] - y0) - (y1 - y0) * (pt[0] - x0)) / length <= tol and min(x0, x1) - 500 <= pt[0] <= max(x0, x1) + 500 and min(y0, y1) - 500 <= pt[1] <= max(y0, y1) + 500:
                return "G"
        return "O"


NAMES = {"A": "mốc dọc tuyến", "B": "đường tuyến vuông góc", "C": "gốc khối", "W": "tường", "G": "trục", "O": "khác"}


def compare(orig: list, ours: list, runs: list, marks: Marks) -> dict:
    """So kích thước gốc với kích thước lõi: trùng khi cùng phương và hai điểm đo lệch không quá T_ALONG dọc phương đo. Ngang phương đo có hai mức:
    CHẶT = điểm đo của gốc cách đường tuyến không quá T_ACROSS; LỎNG = không quá T_LOOSE (điểm đo bắt vào mép ký hiệu, nhánh rẽ cạnh tuyến).
    Kích thước định vị: đường ghi của gốc nằm trong tầm tuyến là đủ. Chỉ số chính dùng mức lỏng, mức chặt in kèm."""
    index = defaultdict(list)
    for j, o in enumerate(ours):
        index[(o["hor"], round(o["lo"] / 100))].append(j)
    used, hit, strict, pairs, hit_kind = set(), 0, 0, Counter(), Counter()
    for d in orig:
        cands = [j for q in (round(d["lo"] / 100) - 1, round(d["lo"] / 100), round(d["lo"] / 100) + 1) for j in index[(d["hor"], q)]]
        found, tight = None, False
        for j in cands:
            o = ours[j]
            if abs(o["lo"] - d["lo"]) > T_ALONG or abs(o["hi"] - d["hi"]) > T_ALONG:
                continue
            across = min(abs(o["line"] - v) for v in d["lines"])
            if o["kind"] == "offset":
                r = runs[o["run"]]
                if r["lo"] - T_ACROSS <= d["line"] <= r["hi"] + T_ACROSS or any(r["lo"] - T_ACROSS <= v <= r["hi"] + T_ACROSS for v in d["lines"]):
                    found, tight = j, True
                    break
            if across <= T_ACROSS:
                found, tight = j, True
                break
            if across <= T_LOOSE and found is None:
                found = j
        if found is not None:
            used.add(found)
            hit += 1
            strict += tight
            hit_kind[ours[found]["kind"]] += 1
            continue
        a, b = sorted((marks.kind(d, 0), marks.kind(d, 1)))
        pairs[a + b] += 1
    extra = Counter(f"{o['kind']}{'/mốc cố định' if o['fixed'] else ''}" for j, o in enumerate(ours) if j not in used)
    # vùng nhà thầu có ghi kích thước trong bản chép này (hộp bao các kích thước gốc, nới 3 m): kích thước lõi ngoài vùng đó không tính là thừa vì tờ của nhà thầu không nhìn tới
    area = _extent([p for d in orig for p in d["pts"]], 3000) if orig else None
    in_area = [j for j, o in enumerate(ours) if area and _inside(((o["lo"] + o["hi"]) / 2, o["line"]) if o["hor"] else (o["line"], (o["lo"] + o["hi"]) / 2), area)]
    return {"n_orig": len(orig), "hit": hit, "hit_strict": strict, "pct_hit": round(100 * hit / max(len(orig), 1), 1), "n_ours": len(ours), "used": len(used),
            "pct_ours": round(100 * len(used) / max(len(ours), 1), 1), "n_ours_area": len(in_area), "hit_kind": dict(hit_kind), "miss_pairs": dict(pairs.most_common()), "extra": dict(extra),
            "need_fixed": sum(n for k, n in pairs.items() if "W" in k or "G" in k or "O" in k), "used_set": used}


def _inside(p: tuple, box: tuple, pad: float = 0.0) -> bool:
    return box[0] - pad <= p[0] <= box[2] + pad and box[1] - pad <= p[1] <= box[3] + pad


def ann_of(data: dict) -> float:
    """Tỉ lệ đọc kích thước (1:ann) đoán từ tên kiểu kích thước dùng nhiều nhất ("DIM-200" -> 200); không có số thì 100."""
    style = Counter(d.get("style", "") for d in data["dims"] if not d.get("skew")).most_common(1)
    m = re.search(r"(\d{2,3})\b", style[0][0]) if style else None
    return float(m.group(1)) if m else 100.0


def measure(data: dict, shop: dict, std: dict, wall_rx: str, ann: float | None, fault: str | None = None, conduit_rx: str = "", bare: bool = False) -> dict:
    """Toàn bộ phép đo của một bộ mẫu. Mặt bằng được chép thành nhiều bản đặt cạnh nhau trong Model (mỗi tờ nhìn một bản): gom đoạn ống thành các
    BẢN CHÉP, dựng lại và so trong từng bản có kích thước gốc; bản không có kích thước gốc (tờ tổng) chỉ đếm. `fault`: tên lỗi cấy hoặc None.
    `conduit_rx`: ép lớp ống theo regex thay vì tự dò. `bare`: chỉ đưa tuyến ống và gốc khối (không tường, không trục) như phép đo khởi điểm của bài 141."""
    layers = [la for la in data["segments"] if re.search(conduit_rx, la, re.I) and any(s[4] == 0 for s in data["segments"][la])] if conduit_rx else conduit_layers(data)
    legs = legs_of(data, layers)
    orig = orig_dims(data, shift=100.0 if fault == "dời điểm đo gốc 100 mm" else 0.0)
    out = {"conduit_layers": layers, "n_legs": len(legs), "conduit_m": round(sum(math.dist(a, b) for a, b in legs) / 1000), "dims_nested": data["dims_nested"],
           "skew": sum(1 for d in data["dims"] if d.get("skew")), "n_orig_all": len(orig), "override": sum(1 for d in data["dims"] if d.get("override"))}
    if not legs:
        out.update({"error": "không có đoạn ống", "n_orig": len(orig)})
        return out
    if fault == "dời tuyến ống 500 mm":
        legs = [((a[0] + 500, a[1] + 500), (b[0] + 500, b[1] + 500)) for a, b in legs]
    devices_all = devices_of(data)
    fixtures_all = devices_of(data, max_mm=3000.0) if not bare and (shop.get("device_dims") or {}).get("on") else []     # tâm thiết bị cho chuỗi định vị, bỏ xref và cụm lớn
    walls_all = [] if fault == "bỏ mốc tường" or bare else wall_segments(data, wall_rx)
    out["n_walls"] = len(walls_all)
    ann = ann if ann is not None else ann_of(data)
    out["ann"] = ann
    boxes = clusters([((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in legs], 15000)
    # bản chép chỉ có thiết bị, không có ống (tờ bố trí thiết bị của nhà thầu): cụm tâm khối không nằm trong cụm ống nào; vùng ống giữ nguyên để so với vòng trước
    dev_boxes = [b for b in clusters(fixtures_all, 15000) if not any(_inside(((b[0] + b[2]) / 2, (b[1] + b[3]) / 2), lb, 6000) for lb in boxes)]
    agg = {"n_orig": 0, "hit": 0, "hit_strict": 0, "n_ours": 0, "n_ours_area": 0, "used": 0, "hit_kind": Counter(), "miss_pairs": Counter(), "extra": Counter(), "need_fixed": 0,
           "n_orig_runs": 0, "hit_runs": 0}
    out.update({"n_copies": len(boxes), "n_copies_dev": len(dev_boxes), "copies_dimmed": 0, "n_runs": 0, "oblique": 0, "n_faces": 0, "n_axes": 0, "n_devices": 0, "grid_by": Counter()})
    draw_parts, placed_orig, taken = [], 0, set()
    for box in boxes + dev_boxes:
        pad = 6000
        legs_c = [(a, b) for a, b in legs if _inside(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), box, 1)]
        orig_c = [d for d in orig if id(d) not in taken and _inside(d["pts"][0], box, pad)]    # mỗi kích thước gốc chỉ tính ở một bản chép (vùng ống trước, vùng thiết bị sau)
        taken.update(id(d) for d in orig_c)
        placed_orig += len(orig_c)
        if not orig_c:
            continue
        out["copies_dimmed"] += 1
        region = (box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad)
        devices = [q for q in devices_all if _inside(q, region)]
        walls = [(a, b) for a, b in walls_all if _inside(a, region) or _inside(b, region)]
        axes = None
        if not bare:
            ver, hor = grid_from_names(data, region)
            by = "tên trục"
            if len(ver) + len(hor) < 2:
                ver, hor = grid_from_lines(data, region)
                by = "nét trục"
            axes = (ver, hor) if ver or hor else None
            out["grid_by"][by if axes else "không có trục"] += 1
            out["n_axes"] += len(ver) + len(hor)
        fixtures = [q for q in fixtures_all if _inside(q, region)]
        ours, runs, oblique, faces = rebuild(legs_c, devices, walls, axes, shop, std, ann, flip=fault == "đổi phương kích thước lõi", fixtures=fixtures)
        out["n_runs"] += len(runs)
        out["oblique"] += oblique
        out["n_faces"] += len(faces[0]) + len(faces[1])
        out["n_devices"] += len(devices)
        marks = Marks(runs, ours, devices, faces, axes)
        r = compare(orig_c, ours, runs, marks)
        for k in ("n_orig", "hit", "hit_strict", "n_ours", "n_ours_area", "used", "need_fixed"):
            agg[k] += r[k]
        if box not in dev_boxes:                                   # số đo riêng của vùng ống (phép đo của các vòng trước)
            agg["n_orig_runs"] += r["n_orig"]
            agg["hit_runs"] += r["hit"]
        for k in ("hit_kind", "miss_pairs", "extra"):
            agg[k].update(r[k])
        draw_parts.append({"box": region, "orig": orig_c, "ours": ours, "runs": runs, "legs": legs_c, "walls": walls, "devices": devices, "axes": axes, "used_set": r["used_set"], "hit": r["hit"]})
    out["orig_outside"] = len(orig) - placed_orig
    out.update({k: (dict(v.most_common()) if isinstance(v, Counter) else v) for k, v in agg.items()})
    out["pct_hit"] = round(100 * out["hit"] / max(out["n_orig"], 1), 1)
    out["pct_ours"] = round(100 * out["used"] / max(out["n_ours"], 1), 1)
    out["pct_ours_area"] = round(100 * out["used"] / max(out["n_ours_area"], 1), 1)
    out["grid_by"] = dict(out["grid_by"])
    out["_draw"] = draw_parts
    return out


# ------------------------------------------------------------------ ảnh soi
def draw(res: dict, region: tuple, png: Path, px_per_mm: float = 0.06) -> None:
    """Vẽ một vùng: nền tường xám, ống đen, khối ô vuông, kích thước gốc xanh (trùng: xanh lá), kích thước lõi đỏ (chuỗi) hoặc cam đậm (định vị)."""
    from PIL import Image, ImageDraw
    x0, y0, x1, y1 = region
    W, H = int((x1 - x0) * px_per_mm) + 1, int((y1 - y0) * px_per_mm) + 1
    img = Image.new("RGB", (W, H), "white")
    g = ImageDraw.Draw(img)
    P = lambda p: ((p[0] - x0) * px_per_mm, (y1 - p[1]) * px_per_mm)
    inside = lambda a, b: not (max(a[0], b[0]) < x0 or min(a[0], b[0]) > x1 or max(a[1], b[1]) < y0 or min(a[1], b[1]) > y1)
    d = next((part for part in res["_draw"] if _inside(((x0 + x1) / 2, (y0 + y1) / 2), part["box"])), None)
    if d is None:
        return
    for a, b in d["walls"]:
        if inside(a, b):
            g.line([P(a), P(b)], fill=(190, 190, 190), width=1)
    if d["axes"]:
        for a, b in [*d["axes"][0].values(), *d["axes"][1].values()]:
            if inside(a, b):
                g.line([P(a), P(b)], fill=(150, 120, 200), width=1)
    for a, b in d["legs"]:
        if inside(a, b):
            g.line([P(a), P(b)], fill=(20, 20, 20), width=2)
    for q in d["devices"]:
        if x0 <= q[0] <= x1 and y0 <= q[1] <= y1:
            x, y = P(q)
            g.rectangle([x - 3, y - 3, x + 3, y + 3], outline=(60, 60, 60))
    used = d["used_set"]
    for j, o in enumerate(d["ours"]):
        a, b = ((o["lo"], o["line"]), (o["hi"], o["line"])) if o["hor"] else ((o["line"], o["lo"]), (o["line"], o["hi"]))
        if not inside(a, b):
            continue
        off = {"chain": 450, "offset": 900}.get(o["kind"], 650)
        a2, b2 = ((a[0], a[1] + off), (b[0], b[1] + off)) if o["hor"] else ((a[0] - off, a[1]), (b[0] - off, b[1]))
        col = (0, 150, 0) if j in used else (210, 0, 0) if o["kind"] == "chain" else (140, 0, 140) if o["kind"] == "offset" else (200, 120, 0)
        g.line([P(a2), P(b2)], fill=col, width=2)
        for p, p2 in ((a, a2), (b, b2)):
            g.line([P(p), P(p2)], fill=col, width=1)
    for d_ in d["orig"]:
        a, b = d_["pts"]
        if not inside(a, b):
            continue
        la, lb = ((a[0], d_["line"]), (b[0], d_["line"])) if d_["hor"] else ((d_["line"], a[1]), (d_["line"], b[1]))
        g.line([P(la), P(lb)], fill=(11, 79, 217), width=2)
        for p, p2 in ((a, la), (b, lb)):
            g.line([P(p), P(p2)], fill=(11, 79, 217), width=1)
    g.text((6, 6), f"{png.stem}  gốc xanh dương · lõi đỏ (chuỗi) tím (định vị) nâu (thiết bị) · lõi trùng gốc xanh lá · vùng {int(x1 - x0)}x{int(y1 - y0)} mm", fill=(10, 37, 64))
    img.save(png)


def dense_region(res: dict, size: tuple = (30000, 20000), pick: int = 0) -> tuple | None:
    """Vùng có nhiều kích thước gốc nhất (ô lưới cỡ `size`), `pick` = 0 là ô dày nhất, 1 là ô dày thứ hai không trùng."""
    cells = Counter()
    for part in res["_draw"]:
        for d in part["orig"]:
            cells[(math.floor(d["pts"][0][0] / size[0]), math.floor(d["pts"][0][1] / size[1]))] += 1
    top = cells.most_common(pick + 1)
    if len(top) <= pick:
        return None
    (i, j), _ = top[pick]
    return (i * size[0], j * size[1], (i + 1) * size[0], (j + 1) * size[1])


# ------------------------------------------------------------------ chạy
def summary_line(key: str, r: dict) -> str:
    if r.get("error"):
        return f"  {key:3} {r['error']} · kích thước gốc {r.get('n_orig', 0)}"
    return (f"  {key:3} gốc {r['n_orig']:4} · dựng lại {r['hit']:4} ({r['pct_hit']:5.1f} %; chặt {r['hit_strict']}) · lõi sinh {r['n_ours']:4}, trùng gốc {r['used']:4} ({r['pct_ours']:5.1f} %;"
            f" trong vùng nhà thầu ghi {r['n_ours_area']} → {r['pct_ours_area']:.1f} %)"
            f" · vùng ống {r['hit_runs']}/{r['n_orig_runs']} · bản chép {r['copies_dimmed']}/{r['n_copies']}+{r['n_copies_dev']} chỉ thiết bị có kích thước · tuyến {r['n_runs']} · mặt tường {r['n_faces']} · trục {r['n_axes']} {r['grid_by']}"
            f" · gốc ngoài vùng ống {r['orig_outside']} · chưa dựng được cần tường/trục/khác {r['need_fixed']}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--mau", default=os.environ.get("LPSPEC_SHOP_SAMPLES"), help="thư mục chứa các bộ shop mẫu (.dwg hoặc .dxf); hoặc biến LPSPEC_SHOP_SAMPLES")
    ap.add_argument("--cache", default=os.environ.get("LPSPEC_SHOP_CACHE"), help="thư mục đệm phần trích; mặc định <mau>/_dung-lai")
    ap.add_argument("--only", nargs="*", default=[], help="chỉ đo các bộ mẫu có tên này (m3 m6 …)")
    ap.add_argument("--tuong", default="", help="regex tên lớp tường thêm vào mẫu của profile (nền của bộ mẫu đặt tên lớp khác)")
    ap.add_argument("--ann", type=float, default=None, help="tỉ lệ đọc kích thước (1:ann) để tính khoảng cách đường ghi; mặc định đoán từ tên kiểu kích thước, không có thì 100")
    ap.add_argument("--lop-ong", default="", help="regex ép lớp ống (mặc định tự dò theo mét nét)")
    ap.add_argument("--chi-ong", action="store_true", help="chỉ đưa tuyến ống và gốc khối, không tường, không trục (so với số khởi điểm của bài 141)")
    ap.add_argument("--anh", action="store_true", help="vẽ ảnh soi hai vùng của hai tệp nhiều kích thước nhất vào thư mục đệm")
    ap.add_argument("--cay", action="store_true", help="chạy bốn lỗi cấy trên tệp có nhiều kích thước gốc nhất")
    ap.add_argument("--vong", default="", help="nhãn vòng, ghi kết quả vào <cache>/ket-qua-<nhãn>.json")
    a = ap.parse_args()
    if not a.mau:
        print("thiếu --mau (hoặc LPSPEC_SHOP_SAMPLES)")
        return 2
    mau = Path(a.mau)
    cache = Path(a.cache) if a.cache else mau / "_dung-lai"
    cache.mkdir(parents=True, exist_ok=True)
    cfg = equipment.load_profile()["electrical"]
    shop, std = cfg["shop"], cs.standard()
    wall_rx = shop["background"].get("walls") or "WALL"
    if a.tuong:
        wall_rx = f"{wall_rx}|{a.tuong}"
    files = sorted({p.stem: p for p in [*mau.glob("*.dxf"), *mau.glob("*.dwg")]}.values(), key=lambda p: p.stem)
    files = [p for p in files if (not a.only or p.stem in a.only)]
    if not files:
        print(f"không thấy tệp mẫu trong {mau}")
        return 2
    t0, results = time.time(), {}
    print(f"bộ mẫu: {len(files)} tệp · dung sai dọc {T_ALONG:g} mm, ngang {T_ACROSS:g} mm · lớp tường khớp /{wall_rx}/ · đệm {cache}")
    for p in files:
        src = p.with_suffix(".dwg") if p.with_suffix(".dwg").is_file() else p
        data = load_sample(src, cache, wall_rx)
        r = measure(data, shop, std, wall_rx, a.ann, conduit_rx=a.lop_ong, bare=a.chi_ong)
        results[p.stem] = r
        print(summary_line(p.stem, r))
        print(f"      lớp ống {r['conduit_layers'] or 'KHÔNG DÒ ĐƯỢC'} · {r['n_legs']} đoạn, {r['conduit_m']} m · khối {r.get('n_devices', '-')} · nét tường {r.get('n_walls', 0)} · 1:{r.get('ann', 0):g} · trích {data['seconds']} s"
              + (f" · kích thước trong khối (bỏ) {r['dims_nested']} · xiên {r['skew']} · chữ ghi đè {r['override']}" if r.get("dims_nested") or r.get("skew") or r.get("override") else ""))
        if not r.get("error"):
            print(f"      dựng lại theo loại {r['hit_kind']} · lõi thừa {r['extra']}")
            print("      chưa dựng được, hai đầu: " + ", ".join(f"{NAMES[k[0]]}↔{NAMES[k[1]]} {n}" for k, n in list(r["miss_pairs"].items())[:7]))
    ok = [r for r in results.values() if not r.get("error")]
    n_orig, n_hit, n_strict, n_ours, n_area, n_used = (sum(r[k] for r in ok) for k in ("n_orig", "hit", "hit_strict", "n_ours", "n_ours_area", "used"))
    print(f"TỔNG {len(ok)} tệp đo được: gốc {n_orig} · dựng lại {n_hit} ({100 * n_hit / max(n_orig, 1):.1f} %; chặt {n_strict} = {100 * n_strict / max(n_orig, 1):.1f} %)"
          f" · lõi sinh {n_ours}, trùng gốc {n_used} ({100 * n_used / max(n_ours, 1):.1f} %; trong vùng nhà thầu ghi {n_area} → {100 * n_used / max(n_area, 1):.1f} %)")
    pairs = Counter()
    for r in ok:
        pairs.update(r["miss_pairs"])
    print("  chưa dựng được, hai đầu: " + ", ".join(f"{NAMES[k[0]]}↔{NAMES[k[1]]} {n}" for k, n in pairs.most_common()))
    extra = Counter()
    for r in ok:
        extra.update(r["extra"])
    print(f"  lõi thừa theo loại: {dict(extra)}")
    if a.vong:
        slim = {k: {kk: v for kk, v in r.items() if kk != "_draw"} for k, r in results.items()}
        (cache / f"ket-qua-{a.vong}.json").write_text(json.dumps(slim, ensure_ascii=False, indent=1), encoding="utf-8")
    code = 0
    if a.anh:
        best = sorted((r for r in ok if r["n_orig"]), key=lambda r: -r["n_orig"])[:2]
        for r in best:
            key = next(k for k, v in results.items() if v is r)
            for pick in (0, 1):
                region = dense_region(r, pick=pick)
                if region:
                    png = cache / f"soi-{key}-vung{pick + 1}{('-' + a.vong) if a.vong else ''}.png"
                    draw(r, region, png)
                    print(f"  ảnh soi: {png}")
    if a.cay:
        key, data = max(((k, load_sample(p.with_suffix('.dwg') if p.with_suffix('.dwg').is_file() else p, cache, wall_rx)) for k, p in ((p.stem, p) for p in files) if not results[k].get("error")),
                        key=lambda kv: results[kv[0]]["n_orig"])
        base = results[key]
        caught = []
        conduit_hits = lambda res: sum(res["hit_kind"].get(k, 0) for k in ("chain", "offset"))
        for name in ("dời tuyến ống 500 mm", "đổi phương kích thước lõi", "bỏ mốc tường", "dời điểm đo gốc 100 mm"):
            r = measure(data, shop, std, wall_rx, a.ann, fault=name, conduit_rx=a.lop_ong, bare=a.chi_ong)
            if name == "dời tuyến ống 500 mm":                        # lỗi trên tuyến ống: đo trên kích thước dọc tuyến và định vị tuyến; chuỗi định vị thiết bị (DI-23) không đổi khi dời ống
                before, after = conduit_hits(base), conduit_hits(r)
            else:
                before, after = base["hit"], r["hit"]
            drop = before - after
            need = max(3, 0.3 * before) if name != "bỏ mốc tường" else 1
            got = drop >= need
            caught.append(got)
            print(f"  lỗi cấy {name:28} trên {key}: dựng lại {before} -> {after} (lõi sinh {base['n_ours']} -> {r['n_ours']}) · {'bắt được' if got else 'LỌT'}")
        if not all(caught):
            code = 1
        print(f"  lỗi cấy: {sum(caught)}/{len(caught)} bị bắt")
    print(f"{time.time() - t0:.0f} s")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
