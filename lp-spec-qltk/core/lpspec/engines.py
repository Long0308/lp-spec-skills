# -*- coding: utf-8 -*-
"""ĐỘNG CƠ ĐO có sẵn — lõi lp-spec chỉ GỌI, không viết lại hình học của chúng.

  maiyulao-cad   daugf2527/maiyulao-cad (Rust, AGPL-3.0)   DWG: `inspect` liệt kê layout, `query --layout` trả thực thể nhìn qua
                                                            khung nhìn của MỘT tờ kèm chiều dài theo đơn vị model.
  opentakeoff    Kentucky-ai/opentakeoff (AGPL-3.0)         PDF: `linear_networks.read_page -> networks` gom nét cùng bút thành
                                                            MẠNG TUYẾN và nối khe của nét đứt, chỗ ống cắt nhau, chỗ chèn chữ.
  AcadSharp      CadVectorExtractor (LPSPEC_CADVECTOR_EXE)  DWG: LINE / polyline của model theo layer — bộ đọc DWG thứ hai, dùng để
                                                            đối chứng maiyulao-cad (hai bộ đọc độc lập phải ra cùng số).

Cả ba chạy trong TIẾN TRÌNH CON (hai công cụ đầu là AGPL: không import vào lõi). Lỗi trả {"error": …}, không nuốt.

Vì sao không tự cộng nét PDF: ống cấp nước vẽ nét đứt, PDF chỉ còn các vạch — cộng mực thô thiếu 17–28 % so với DWG
(đo 23/12/2026, cong/gauntlet_khoi_luong.py). `networks` của opentakeoff đã nối các khe đó.
"""
from __future__ import annotations

import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .config import cache_dir
from .ext_revision import (OPENTAKEOFF_BACKEND, OPENTAKEOFF_COMMIT, OPENTAKEOFF_PYDEPS, _SENTINEL, available, maiyulao_exe,
                           maiyulao_install_hint)

CADVECTOR_EXE = Path(os.environ.get("LPSPEC_CADVECTOR_EXE") or "chua-dat-LPSPEC_CADVECTOR_EXE")    # lõi không ghi sẵn đường dẫn của máy nào
RUN_TYPES = ("LINE", "LWPOLYLINE", "POLYLINE")           # thực thể vẽ TUYẾN; cung, tròn, elip, spline là ký hiệu và phụ kiện
CURVE_TYPES = ("ARC", "CIRCLE", "ELLIPSE", "SPLINE")
# Mạng ngắn hơn ngưỡng này bị bỏ. Mặc định của opentakeoff là 24 (MIN_NETWORK_PT, cho bản vẽ không có layer); ở đây layer đã lọc nên nhánh
# ngắn nối tê là ống thật. Chấm với DWG 29 tờ: 24 → tổng −1,02 %, tệ nhất 5,8 %; 12 → +0,60 %, 4,7 %; 6 → +2,43 %, 10,1 % (lẫn ký hiệu).
OT_MIN_PT = 12.0
OT_CACHE_VERSION = 2
PT_MM = 25.4 / 72                                         # mm giấy trên 1 điểm PDF


# ------------------------------------------------------------------ maiyulao-cad (DWG)

def _maiyulao(args: list, timeout: int = 300) -> dict:
    exe = maiyulao_exe()
    if exe is None:
        return {"error": "chưa cài maiyulao-cad.exe — " + maiyulao_install_hint()}
    t0 = time.perf_counter()
    try:
        cp = subprocess.run([str(exe), "--allow-external-xrefs", *args, "--json"], capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"error": f"maiyulao-cad quá thời gian {timeout} s"}
    try:
        data = json.loads(cp.stdout.decode("utf-8", "replace"))
    except ValueError:
        tail = " | ".join(cp.stderr.decode("utf-8", "replace").strip().splitlines()[-3:])
        return {"error": f"maiyulao-cad không trả JSON (exit {cp.returncode}): {tail[:400]}"}
    if isinstance(data, dict) and data.get("ok") is False:
        return {"error": f"maiyulao-cad: {data.get('message') or data.get('error_code')}"}
    data["_seconds"] = round(time.perf_counter() - t0, 2)
    return data


def dwg_layouts(dwg: Path) -> dict:
    """Tên các layout giấy của một DWG (bỏ Model). {"layouts": [...], "seconds"} hoặc {"error"}."""
    d = _maiyulao(["inspect", str(dwg)])
    if "error" in d:
        return d
    info = d.get("inspect", d)
    names = [x.get("raw_name") or x.get("name") for x in info.get("layouts") or []]
    return {"layouts": [n for n in names if n and n.lower() != "model"], "seconds": d["_seconds"]}


def dwg_sheet(dwg: Path, layout: str, limit_x_mm: float = 1e9) -> dict:
    """Một TỜ của DWG nhìn qua khung nhìn của layout: tỉ lệ khung nhìn và mét theo layer.

    `query --layout` trả mỗi thực thể với `points` ở mm GIẤY (đã chiếu qua khung nhìn) và `length` ở đơn vị MODEL, nên
    tỉ lệ = length / độ dài của points — lấy trung vị trên mọi LINE. Mét = length × units.to_meters.
    `limit_x_mm`: bỏ thực thể có tâm nằm bên phải mốc này trên giấy (cột ghi chú, bảng ký hiệu).
    Trả {"scale", "layers": {layer: {"run_m", "run_net_m" (đã bỏ nét chồng), "curve_m", "n_run"}}, "n_entities", "degraded", "seconds"} hoặc {"error"}.
    Tờ mà tuyến nằm trong xref (HVAC của PRJ) trả "layers" rỗng: maiyulao-cad v12 không bung xref qua khung nhìn.
    """
    d = _maiyulao(["query", str(dwg), "--layout", layout, "--type", ",".join(RUN_TYPES + CURVE_TYPES), "--include-points", "--limit", "0"])
    if "error" in d:
        return d
    to_m = (d.get("units") or {}).get("to_meters")
    ents = [e for e in d.get("entities") or [] if ":VP" in (e.get("space") or "")]
    ratios, layers, lines = [], {}, {}
    for e in ents:
        length = e.get("length") or 0.0
        bb = e.get("bbox")
        if length <= 0 or (bb and (bb[0] + bb[2]) / 2 >= limit_x_mm):
            continue
        et = e.get("etype")
        if et == "LINE":
            pts = e.get("points") or []
            if len(pts) == 2:
                paper = ((pts[0][0] - pts[1][0]) ** 2 + (pts[0][1] - pts[1][1]) ** 2) ** 0.5
                if paper > 1.0:
                    ratios.append(length / paper)
        if et in RUN_TYPES or et in CURVE_TYPES:
            lay = layers.setdefault(e.get("layer") or "", {"run": 0.0, "curve": 0.0, "n_run": 0})
            if et in RUN_TYPES:
                pts = e.get("points") or []
                lines.setdefault(e.get("layer") or "", []).extend([v / PT_MM for v in (*a[:2], *b[:2])] for a, b in zip(pts, pts[1:]))
                lay["run"] += length
                lay["n_run"] += 1
            else:
                lay["curve"] += length
    scale = statistics.median(ratios) if ratios else None
    if scale is not None and to_m:
        scale = round(scale * to_m * 1000, 3)                 # mm model trên mm giấy
    out_layers = {k: {"run_m": round(v["run"] * to_m, 3), "curve_m": round(v["curve"] * to_m, 3), "n_run": v["n_run"]}
                  for k, v in layers.items()} if to_m else {}
    if scale is not None:                                     # mét đã bỏ nét vẽ chồng: cùng luật với bên PDF
        for k, v in out_layers.items():
            v["run_net_m"] = round(sum(p[4] for p in drop_overlap(lines.get(k, []))) * PT_MM / 1000 * scale, 3)
    return {"scale": scale, "layers": out_layers, "n_entities": len(ents), "units": (d.get("units") or {}).get("name"),
            "degraded": d.get("degraded_reasons") or [], "seconds": d["_seconds"]}


def dwg_model_lines(dwg: Path) -> dict:
    """Tổng chiều dài LINE của MODEL theo layer, đơn vị bản vẽ — để đối chứng với AcadSharp."""
    d = _maiyulao(["query", str(dwg), "--layout", "Model", "--type", "LINE", "--limit", "0"])   # mặc định là layout đang mở, không phải Model
    if "error" in d:
        return d
    tot: dict = {}
    for e in d.get("entities") or []:
        if (e.get("space") or "") == "Model":
            tot[e.get("layer") or ""] = tot.get(e.get("layer") or "", 0.0) + (e.get("length") or 0.0)
    return {"layers": tot, "seconds": d["_seconds"]}


# ------------------------------------------------------------------ AcadSharp (DWG, bộ đọc thứ hai)

def acadsharp_model_lines(dwg: Path, timeout: int = 300) -> dict:
    """Tổng chiều dài LINE của model theo layer bằng CadVectorExtractor (ACadSharp). Đơn vị bản vẽ.

    Bẫy đã ghi trong hợp đồng công cụ: đường dẫn sai thì exe ÂM THẦM đọc file mặc định — nên luôn so `FileName` trả về.
    """
    dwg = Path(dwg)
    if not CADVECTOR_EXE.is_file():
        return {"error": f"chưa có CadVectorExtractor.exe ({CADVECTOR_EXE}): đặt biến LPSPEC_CADVECTOR_EXE trỏ tới tệp .exe"}
    if not dwg.is_file():
        return {"error": f"không thấy file: {dwg}"}
    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="lpspec_acad_") as tmp:
        out = Path(tmp) / "v.json"
        try:
            cp = subprocess.run([str(CADVECTOR_EXE), str(dwg), str(out)], capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return {"error": f"CadVectorExtractor quá thời gian {timeout} s"}
        if not out.is_file():
            return {"error": f"CadVectorExtractor không ghi kết quả (exit {cp.returncode})"}
        data = json.loads(out.read_text(encoding="utf-8-sig"))
    if (data.get("FileName") or "").lower() != dwg.name.lower():
        return {"error": f"CadVectorExtractor đọc nhầm file: {data.get('FileName')!r} thay vì {dwg.name!r}"}
    tot: dict = {}
    for ln in data.get("Lines") or []:
        tot[ln["Layer"]] = tot.get(ln["Layer"], 0.0) + ((ln["X2"] - ln["X1"]) ** 2 + (ln["Y2"] - ln["Y1"]) ** 2) ** 0.5
    return {"layers": tot, "n_lines": len(data.get("Lines") or []), "seconds": round(time.perf_counter() - t0, 2)}


# ------------------------------------------------------------------ opentakeoff (PDF)

# Mã chạy TRONG tiến trình con (sys.path có vendor/opentakeoff/backend). Mã của lp-spec, chỉ GỌI hàm công khai.
_OT_NET_DRIVER = r'''
import json, math, socket, sys, time, traceback
from collections import defaultdict
from pathlib import Path

SENTINEL = sys.argv[4]

def emit(obj):
    sys.stdout.write("\n" + SENTINEL + json.dumps(obj, ensure_ascii=False, default=str) + "\n")
    sys.stdout.flush()

def _blocked(*a, **k):
    raise OSError("lp-spec: mạng bị chặn trong tiến trình con opentakeoff")
socket.socket.connect = _blocked
socket.socket.connect_ex = _blocked
socket.create_connection = _blocked

try:
    pdf = Path(sys.argv[1])
    min_pts = [float(v) for v in sys.argv[2].split(",")]
    wanted = set(json.loads(Path(sys.argv[3]).read_text(encoding="utf-8")))
    full = sys.argv[5] == "1"
    import linear_networks as ln
    import ocwalk
    if not full:
        # chỉ đọc nét của các layer cần đo: opentakeoff xử lý từng bút độc lập nên bỏ nét của layer khác không đổi kết quả (cổng G7)
        name_layers = ocwalk.drawing_layers

        def keep_wanted(path, page_no, drawings):
            names = name_layers(path, page_no, drawings)
            for d, lay in zip(drawings, names or ()):
                if str(lay or "") not in wanted:
                    d["type"] = "f"                       # read_page bỏ qua đường chỉ có tô
            return names
        ocwalk.drawing_layers = keep_wanted

    def networks(page, min_pt):
        if full:
            return ln.networks(page, min_pt=min_pt)["networks"]
        by_pen, words, out = defaultdict(list), page["words"], []
        for s, seg in enumerate(page["segs"]):
            by_pen[seg[4]].append(s)
        grid = ln._grid([((w[0] + w[2]) / 2, (w[1] + w[3]) / 2) for w in words], 24.0)
        for pen in sorted(by_pen):
            least = min(min_pt, ln.DASHED_MIN_PT) if (page["pens"][pen].get("dash") or "").strip() else min_pt
            out += ln._pen_graphs(page["segs"], by_pen[pen], pen, words, grid, least, page.get("seg_symbol") or {}, layer_of[pen])
        return sorted(out, key=lambda n: (-round(n["length_pt"], 3), n["pen"], n["bbox"]))
    t0 = time.perf_counter()
    page = ln.read_page(pdf, 0)
    t_read = time.perf_counter() - t0
    layer_of = [(p.get("layer") or "") for p in page["pens"]]
    raw = defaultdict(float)
    for x0, y0, x1, y1, pen in page["segs"]:
        lay = layer_of[pen]
        if lay in wanted:
            raw[lay] += math.hypot(x1 - x0, y1 - y0)
    runs = {}
    for mp in min_pts:
        t0 = time.perf_counter()
        nets = []
        for n in networks(page, mp):
            lay = layer_of[n["pen"]]
            if lay not in wanted:
                continue
            nodes = n["nodes"]
            pieces = [[round(v, 2) for v in (*nodes[e[0]][:2], *nodes[e[1]][:2], e[2])] for e in n["edges"]]
            nets.append({"layer": lay, "len": round(n["length_pt"], 2), "why": n.get("not_trade") or "",
                         "bbox": [round(v, 1) for v in n["bbox"]], "pieces": pieces})
        runs[repr(mp)] = {"seconds": round(time.perf_counter() - t0, 2), "networks": nets}
    emit({"ok": True, "W": page["W"], "H": page["H"], "layers_trusted": page["layers_trusted"], "truncated": page["truncated"],
          "n_segs": len(page["segs"]), "seconds_read": round(t_read, 2), "raw_pt": {k: round(v, 2) for k, v in raw.items()}, "runs": runs})
except Exception as exc:
    emit({"ok": False, "error": f"{type(exc).__name__}: {exc}", "trace": traceback.format_exc()[-1500:]})
'''


def pdf_layers(pdf: Path) -> list:
    """Tên các lớp (layer AutoCAD) còn trong PDF — đọc bảng OCG, không duyệt nét."""
    import pymupdf
    with pymupdf.open(pdf) as doc:
        return sorted({v.get("name") or "" for v in doc.get_ocgs().values()} - {""})


def pdf_networks(pdf: Path, layers: list, min_pts: tuple = (OT_MIN_PT,), sha: str = "", timeout: int = 900, why: bool = False) -> dict:
    """Mạng tuyến của trang 1 trên các layer `layers`, do opentakeoff dựng.

    Trả {"W", "H", "raw_pt": {layer: mực thô}, "runs": {"<min_pt>": {"networks": [{layer, len, why, bbox, pieces}]}}, "seconds"}.
    Mặc định chỉ dựng nét của `layers`, nhanh hơn nhiều; `why=True` chạy trọn opentakeoff trên cả tờ để có thêm `why`.
    `len` và `pieces[i][4]` ở điểm PDF; `why` khác rỗng = opentakeoff cho rằng mạng đó không phải tuyến (ngoài vùng vẽ, ký hiệu,
    khung nhãn). `pieces` = [x0, y0, x1, y1, dài] của từng cạnh, để gán cỡ và để `curve_edges` nhận ra cung tròn. Có `sha` thì nhớ đệm trong kho theo SHA của file.
    """
    pdf = Path(pdf)
    base = {"tool": "opentakeoff", "commit": OPENTAKEOFF_COMMIT}
    if not available()["opentakeoff"]:
        return {**base, "error": f"chưa cài opentakeoff: thiếu {OPENTAKEOFF_BACKEND} hoặc {OPENTAKEOFF_PYDEPS}"}
    if not pdf.is_file():
        return {**base, "error": f"không thấy file: {pdf}"}
    layers = sorted(set(layers))
    key = None
    if sha:
        import hashlib
        tag = hashlib.sha1(json.dumps([layers, list(min_pts), OT_CACHE_VERSION, OPENTAKEOFF_COMMIT, *(["why"] if why else [])]).encode()).hexdigest()[:12]
        key = cache_dir() / "ot_net" / f"{sha[:24]}_{tag}.json"
        if key.is_file():
            return {**json.loads(key.read_text(encoding="utf-8")), "cached": True}
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(OPENTAKEOFF_BACKEND), str(OPENTAKEOFF_PYDEPS)])
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    for k in [k for k in env if k.startswith(("OTP_", "SPLINE_", "KENTUCKY_"))]:
        env.pop(k)
    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="lpspec_otn_", ignore_cleanup_errors=True) as work:
        want = Path(work) / "layers.json"
        want.write_text(json.dumps(layers, ensure_ascii=False), encoding="utf-8")
        cmd = [sys.executable, "-X", "utf8", "-c", _OT_NET_DRIVER, str(pdf.resolve()), ",".join(repr(float(m)) for m in min_pts),
               str(want), _SENTINEL, "1" if why else "0"]
        try:
            cp = subprocess.run(cmd, capture_output=True, timeout=timeout, cwd=str(OPENTAKEOFF_BACKEND), env=env)
        except subprocess.TimeoutExpired:
            return {**base, "error": f"opentakeoff quá thời gian {timeout} s"}
    line = next((ln for ln in reversed(cp.stdout.decode("utf-8", "replace").splitlines()) if ln.startswith(_SENTINEL)), None)
    if line is None:
        tail = " | ".join(cp.stderr.decode("utf-8", "replace").strip().splitlines()[-3:])
        return {**base, "error": f"tiến trình con opentakeoff không trả JSON (exit {cp.returncode}): {tail[:500]}"}
    raw = json.loads(line[len(_SENTINEL):])
    if not raw.pop("ok", False):
        return {**base, "error": raw.get("error") or "lỗi không rõ", "trace": raw.get("trace")}
    out = {**base, **raw, "seconds": round(time.perf_counter() - t0, 2)}
    if key is not None:
        key.parent.mkdir(parents=True, exist_ok=True)
        key.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out


def curve_edges(pieces: list, max_turn: float = 35.0, min_total: float = 30.0, tol_pt: float = 0.3, max_radius: float = 150.0) -> list:
    """[bool] — cạnh nào nằm trên CUNG TRÒN. Khung tròn của WIPEOUT quanh nhãn được in ra thành đa giác 32 cạnh trên đúng layer ống
    (PRJ R-10113: 7 vòng, dư 39 m = 23 % của SPK-25). Mốc DWG cũng không tính cung (RUN_TYPES), nên bỏ cung là so ngang hàng.

    Cửa sổ 5 cạnh nối tiếp, mỗi lần rẽ cùng chiều, tổng góc rẽ đủ lớn và các đỉnh nằm trên một đường tròn thì cả 5 cạnh là cung."""
    import math

    import numpy as np
    at: dict = {}
    for i, p in enumerate(pieces):
        at.setdefault((p[0], p[1]), []).append((i, 0))
        at.setdefault((p[2], p[3]), []).append((i, 1))

    def ends(i: int, start: int) -> tuple:
        p = pieces[i]
        return ((p[0], p[1]), (p[2], p[3])) if start == 0 else ((p[2], p[3]), (p[0], p[1]))

    out = [False] * len(pieces)
    for i0 in range(len(pieces)):
        for d0 in (0, 1):
            a, b = ends(i0, d0)
            if a == b:
                continue
            path, pts, turns = [i0], [a, b], []
            while len(path) < 5:
                h = math.atan2(b[1] - a[1], b[0] - a[0])
                best = None
                for j, dj in at.get(b, ()):
                    if j in path:
                        continue
                    _, c = ends(j, dj)
                    if c == b:
                        continue
                    t = math.degrees((math.atan2(c[1] - b[1], c[0] - b[0]) - h + math.pi) % (2 * math.pi) - math.pi)
                    if abs(t) <= max_turn and (best is None or abs(t) < abs(best[0])):
                        best = (t, j, c)
                if best is None:
                    break
                turns.append(best[0])
                path.append(best[1])
                a, b = b, best[2]
                pts.append(b)
            if len(path) < 5 or abs(sum(turns)) < min_total or max(turns) > 1 and min(turns) < -1:
                continue
            P = np.asarray(pts)
            sol = np.linalg.lstsq(np.c_[2 * P, np.ones(len(P))], (P ** 2).sum(1), rcond=None)[0]
            r = math.sqrt(max(sol[2] + sol[0] ** 2 + sol[1] ** 2, 0.0))
            if r <= max_radius and np.abs(np.hypot(P[:, 0] - sol[0], P[:, 1] - sol[1]) - r).max() <= tol_pt:
                for j in path:
                    out[j] = True
    return out


def linetype_gaps(pieces: list, max_gap: float = 60.0, min_repeat: int = 3) -> list:
    """Khe của KIỂU NÉT ĐỨT mà opentakeoff chưa nối -> [[x0, y0, x1, y1, dài]] để cộng thêm vào `pieces` của CÙNG một layer.

    opentakeoff nối khe thẳng hàng tới 24 pt và không quá 0,6 lần vạch. Tờ in tỉ lệ lớn (PRJ P-10123.1, 1/50) có khe 34 pt giữa
    vạch 37 pt, thiếu 20 % mét ống. Chỉ nối khe LẶP LẠI: cùng cỡ (±0,3 pt) từ `min_repeat` lần trở lên, hai đầu thẳng hàng và quay
    mặt vào nhau. Khe lẻ thì để nguyên vì có thể là chỗ ống dừng thật."""
    import math
    cell, grid, ends = max_gap, {}, []
    for i, p in enumerate(pieces):
        ln = math.hypot(p[2] - p[0], p[3] - p[1])
        if ln < 2.0:
            continue
        ux, uy = (p[2] - p[0]) / ln, (p[3] - p[1]) / ln
        for x, y, dx, dy in ((p[0], p[1], -ux, -uy), (p[2], p[3], ux, uy)):          # (đầu, hướng đi RA khỏi cạnh)
            grid.setdefault((int(x // cell), int(y // cell)), []).append(len(ends))
            ends.append((x, y, dx, dy, i, ln))
    found = {}
    for a, (x, y, dx, dy, i, ln) in enumerate(ends):
        best = None
        for gx in (-1, 0, 1):
            for gy in (-1, 0, 1):
                for b in grid.get((int(x // cell) + gx, int(y // cell) + gy), ()):
                    ex, ey, fx, fy, j, _ = ends[b]
                    if j == i or abs(dx * fy - dy * fx) > 0.035:
                        continue
                    along, off = (ex - x) * dx + (ey - y) * dy, abs((ex - x) * dy - (ey - y) * dx)
                    if off <= 0.8 and -0.5 <= along <= max_gap and (best is None or along < best[0]):
                        best = (along, b, dx * fx + dy * fy < 0)
        if best and best[2] and best[0] > 0.6:                                       # đầu gần nhất phía trước phải quay mặt lại
            found[(min(a, best[1]), max(a, best[1]))] = best[0]
    sizes = sorted(found.values())
    out = []
    for (a, b), g in found.items():
        if sum(1 for v in sizes if abs(v - g) <= 0.3) >= min_repeat and max(ends[a][5], ends[b][5]) >= 0.5 * g:
            out.append([ends[a][0], ends[a][1], ends[b][0], ends[b][1], round(g, 2)])
    return out


def drop_overlap(pieces: list, off_tol: float = 0.6, ang_tol: float = 0.035) -> list:
    """Cắt phần nét CHỒNG lên nhau: mỗi mét ống chỉ tính một lần. pieces = [[x0, y0, x1, y1, …]] cùng một layer, điểm PDF.

    Cùng một ống hay có nhiều nét phủ nhau: hai nét đứt lệch pha, khe vừa nối nằm dưới một nét khác. Duyệt nét dài trước; nét sau
    chỉ giữ phần chưa có nét song song nào (lệch ngang ≤ off_tol) phủ. Trả [[x0, y0, x1, y1, dài]]."""
    import math
    cell, grid, kept, out = 48.0, {}, [], []

    def cells(x0: float, y0: float, x1: float, y1: float) -> set:
        n = max(1, int(math.hypot(x1 - x0, y1 - y0) // (cell / 2)) + 1)
        return {(int((x0 + (x1 - x0) * t / n) // cell), int((y0 + (y1 - y0) * t / n) // cell)) for t in range(n + 1)}

    for p in sorted(pieces, key=lambda p: (-math.hypot(p[2] - p[0], p[3] - p[1]), p[0], p[1], p[2], p[3])):
        x0, y0, x1, y1 = p[:4]
        ln = math.hypot(x1 - x0, y1 - y0)
        if ln < 0.05:
            continue
        ux, uy = (x1 - x0) / ln, (y1 - y0) / ln
        own = cells(x0, y0, x1, y1)
        near = {j for cx, cy in own for gx in (-1, 0, 1) for gy in (-1, 0, 1) for j in grid.get((cx + gx, cy + gy), ())}
        cover = []
        for j in near:
            a0, b0, a1, b1, vx, vy = kept[j]
            if abs(ux * vy - uy * vx) > ang_tol:
                continue
            t0, t1 = (a0 - x0) * ux + (b0 - y0) * uy, (a1 - x0) * ux + (b1 - y0) * uy
            lo, hi = max(0.0, min(t0, t1)), min(ln, max(t0, t1))
            if hi - lo <= 0.01:
                continue
            mx, my = x0 + ux * (lo + hi) / 2, y0 + uy * (lo + hi) / 2                 # lệch ngang tại giữa phần phủ
            if abs((mx - a0) * vy - (my - b0) * vx) <= off_tol:
                cover.append((lo, hi))
        at = 0.0
        for lo, hi in sorted(cover) + [(ln, ln)]:
            if lo - at > 0.01:
                out.append([x0 + ux * at, y0 + uy * at, x0 + ux * lo, y0 + uy * lo, lo - at])
            at = max(at, hi)
        for c in own:
            grid.setdefault(c, []).append(len(kept))
        kept.append((x0, y0, x1, y1, ux, uy))
    return out


def net_length(nets: list, layer: str | None = None, trade_only: bool = True) -> float:
    """Tổng chiều dài (pt) các mạng, tuỳ chọn lọc theo layer; `trade_only` bỏ mạng opentakeoff đánh dấu không phải tuyến."""
    return sum(n["len"] for n in nets if (layer is None or n["layer"] == layer) and not (trade_only and n["why"]))
