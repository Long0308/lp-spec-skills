# -*- coding: utf-8 -*-
"""CỔNG khối lượng sơ bộ: đo mét ống trên PDF rồi so với DWG của đúng tờ đó.

    python cong/gauntlet_khoi_luong.py [--workers 6]

Mốc = `maiyulao-cad query --layout` trên DWG phát hành, nhìn qua khung nhìn của tờ, chỉ LINE / polyline trong vùng vẽ, đã bỏ nét
vẽ chồng. Danh sách tờ ở moc_dwg_tss.json (mọi tờ cấp thoát nước và chữa cháy có DWG). HVAC của PRJ nằm trong xref nên KHÔNG có mốc; điện có cổng riêng (gauntlet_dien.py).

  G1  hai bộ đọc DWG độc lập (maiyulao-cad, AcadSharp) ra cùng mét LINE trên layer ống của Model
  G2  tỉ lệ suy từ kích thước ghi trên PDF = tỉ lệ khung nhìn DWG
  G3  mét ống: tổng mọi tờ lệch ≤ 2 %, trung vị từng tờ ≤ 2 %, tờ tệ nhất ≤ 6 %
  G4  lỗi cấy: gỡ từng bước làm sạch, dùng tỉ lệ khung tên, dùng cờ `why`, cộng mực thô — mỗi kiểu đều phải làm G3 đỏ
  G6  cỡ ống: trên layer ghi cỡ ngay trong tên (chữa cháy, …-SPK-25), cỡ lấy từ nhãn đúng ≥ 95 % số mét; cách cũ (nhãn gần trung điểm) phải đỏ
  G7  lõi chỉ dựng nét của lớp cần đo; mạng thu được phải giống hệt khi chạy trọn opentakeoff trên cả tờ
  G8  đầu phun: số cái và số cái tô đặc đếm trên PDF so với CIRCLE và HATCH của DWG, từng tờ lệch ≤ 1 %; đếm mọi vòng tròn nhỏ thì phải đỏ
  G5  chỉ báo: mét đo trên layer mà khung nhìn DWG không có — ngoài tầm của G3, in ra để không bị bỏ qua im lặng
Thoát 0 = xanh.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unittest import mock

# Cổng của máy phát triển: bộ đọc DWG thứ hai cho G1. Lõi không ghi sẵn đường dẫn này, cổng đặt trước khi nạp lõi.
os.environ.setdefault("LPSPEC_CADVECTOR_EXE", r"D:\61.SetupAgent\CadVectorExtractor\bin\Debug\net9.0\CadVectorExtractor.exe")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
from lpspec import counts, engines, equipment, extract, quantity          # noqa: E402

NEW = Path(r"D:\66.QLTK-SPEC\06. So Sánh Thiết Kế\01. Thiết Kế mới 30_11_26")
JOB = Path(r"D:\66.QLTK-SPEC\_out\prj-30_7-vs-30_11")
BAR_SIZE = 0.95                      # phần số mét phải đúng cỡ
BAR_TOTAL, BAR_MEDIAN, BAR_SHEET, MIN_REF_M = 2.0, 2.0, 6.0, 20.0        # tờ mốc dưới 20 m: 1 m lệch đã là 5 %, chỉ in, không chấm


def measure(nets: list, limit: float, layers: set) -> float:
    return sum(p[3] for p in quantity.run_pieces([n for n in nets if quantity.base_layer(n["layer"]) in layers], limit))


def reference(job: tuple) -> dict:
    spec, limit = job
    return engines.dwg_sheet(NEW / spec["dwg"], spec["layout"], limit_x_mm=limit * quantity.K_MM)


def one(job: tuple) -> dict:
    spec, row, cfg, ref = job
    limit = row.get("strip_x0") or 1e9
    pdf = Path(row["_root"]) / row["rel"]
    out = {"key": spec["key"], "error": ""}
    if ref.get("error"):
        return {**out, "error": ref["error"]}
    layers = {la for la, v in ref["layers"].items() if quantity.is_candidate(la, cfg) and v["run_m"] > 0}
    items = extract.read_pdf(pdf, sha=row["sha256"])["pages"][0]["items"]
    sc = quantity.true_scale(pdf, items, quantity.scale_of(row.get("scale", "")))
    t0 = time.perf_counter()
    r = engines.pdf_networks(pdf, [la for la in engines.pdf_layers(pdf) if quantity.is_candidate(la, cfg)], sha=row["sha256"])
    if r.get("error"):
        return {**out, "error": r["error"]}
    nets = next(iter(r["runs"].values()))["networks"]
    k = quantity.K_MM / 1000
    good = measure(nets, limit, layers)
    full = engines.pdf_networks(pdf, [la for la in engines.pdf_layers(pdf) if quantity.is_candidate(la, cfg)], sha=row["sha256"], why=True)
    whole = next(iter(full["runs"].values()))["networks"] if not full.get("error") else []

    def shape(ns: list) -> list:
        return sorted((n["layer"], n["len"], sorted(map(tuple, n["pieces"]))) for n in ns)

    planted = {"dùng cờ why": measure([n for n in whole if not n["why"]], limit, layers),
               "mực thô": sum(v for la, v in r["raw_pt"].items() if quantity.base_layer(la) in layers)}
    with mock.patch.object(engines, "curve_edges", lambda ps, **kw: [False] * len(ps)):
        planted["không bỏ cung"] = measure(nets, limit, layers)
    with mock.patch.object(engines, "linetype_gaps", lambda ps, **kw: []):
        planted["không nối khe"] = measure(nets, limit, layers)
    with mock.patch.object(engines, "drop_overlap", lambda ps, **kw: ps):
        planted["không bỏ nét chồng"] = measure(nets, limit, layers)
    s = sc["scale"] or 0
    if not ref["scale"] or not layers:
        got = {}
        for lay, _x, _y, ln, _seg in quantity.run_pieces(nets, limit):
            got[lay] = got.get(lay, 0.0) + ln * k * s
        return {**out, "no_ref": True, "outside": got, "same": shape(nets) == shape(whole)}
    outside = {}                                              # ống lõi đo được trên layer mà khung nhìn DWG không có: cổng không chấm được, phải IN RA
    for lay, _x, _y, ln, _seg in quantity.run_pieces([n for n in nets if quantity.base_layer(n["layer"]) not in layers], limit):
        outside[lay] = outside.get(lay, 0.0) + ln * k * s
    return {**out, "same": shape(nets) == shape(whole), "outside": outside, "ref_raw": sum(ref["layers"][la]["run_m"] for la in layers), "ref": sum(ref["layers"][la]["run_net_m"] for la in layers), "got": good * k * s, "scale": sc, "dwg_scale": ref["scale"],
            "planted": {**{n: v * k * s for n, v in planted.items()}, "tỉ lệ khung tên": good * k * (sc["title"] or 0)},
            "s_dwg": ref["seconds"], "s_pdf": r["seconds"], "s_clean": round(time.perf_counter() - t0, 1)}


def sized(job: tuple) -> tuple:
    """(mét đúng cỡ, mét đúng cỡ theo cách cũ, tổng mét) trên các layer có cỡ trong tên của một tờ, đơn vị pt."""
    task, cfg = job
    m = quantity.measure_sheet(task, cfg)
    rx = re.compile(cfg["size_from_layer"], re.I)
    raw = [(la, "ong", *rest) for la, *rest in m.get("pieces", []) if rx.search(la)]
    labels = [la for la in m.get("labels", []) if la[2] == "ong"]
    if m["error"] or not raw or len(labels) < 5:
        return 0.0, 0.0, 0.0
    cut = [p for p in quantity.sheet_pieces(m, cfg) if rx.search(p[0])]

    def right(ps: list, found: list) -> float:
        return sum(p[4] for p, j in zip(ps, found) if j >= 0 and labels[j][3] == "DN" + rx.search(p[0]).group(1))

    return (right(cut, quantity.labels_of_pipes(cut, labels, quantity.SIZE_R)),
            right(raw, quantity.assign_nearest([p[2:4] for p in raw], [la[:2] for la in labels], quantity.SIZE_R)), sum(p[4] for p in raw))


def heads_ref(job: tuple) -> tuple[int, int]:
    """(số đầu phun, số cái tô đặc) theo DWG: CIRCLE cùng một đường kính chiếm đa số trên một layer, và HATCH trên đúng layer đó."""
    spec, limit = job
    d = engines._maiyulao(["query", str(NEW / spec["dwg"]), "--layout", spec["layout"], "--type", "CIRCLE,HATCH", "--limit", "0"])
    n: Counter = Counter()
    for e in d.get("entities") or []:
        b = e.get("bbox")
        if ":VP" in (e.get("space") or "") and b and (b[0] + b[2]) / 2 < limit * quantity.K_MM:
            n[(e["etype"], e.get("layer") or "", round(b[2] - b[0], 1))] += 1
    rings = [(v, k) for k, v in n.items() if k[0] == "CIRCLE" and quantity.is_candidate(k[1], equipment.load_profile()["quantity"]) or k[0] == "CIRCLE" and "FITT" in k[1].upper()]
    if not rings:
        return 0, 0
    many, (_c, layer, w) = max(rings)
    return many, sum(v for k, v in n.items() if k[0] == "HATCH" and k[1] == layer and abs(k[2] - w) <= 0.15 * w)


def heads_pdf(job: tuple) -> tuple[int, int, int]:
    """(đầu phun, tô đặc, mọi vòng tròn nhỏ) đếm trên PDF bằng đúng lõi đang dùng."""
    import pymupdf
    task, cfg = job
    dem = {i["name"]: counts.value_of(i) for i in quantity.measure_sheet(task, cfg).get("dem", []) if i["sheet"] == "SPRINKLERS"}
    with pymupdf.open(task["pdf"]) as doc:
        rings, _fills = counts.circles(doc[0].get_cdrawings())
    return sum(dem.values()), sum(v for k, v in dem.items() if "tô đặc" in k), len(rings)


def grade(refs: list, gots: list) -> tuple[bool, str]:
    e = [100 * (g - r) / r for r, g in zip(refs, gots)]
    a = sorted(abs(x) for x in e)
    total, median = 100 * (sum(gots) - sum(refs)) / sum(refs), a[len(a) // 2]
    ok = abs(total) <= BAR_TOTAL and median <= BAR_MEDIAN and a[-1] <= BAR_SHEET
    return ok, f"tổng {total:+.2f} % · trung vị {median:.2f} % · tệ nhất {a[-1]:.1f} % · {sum(x <= 2 for x in a)}/{len(a)} tờ trong 2 %"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    cfg = equipment.load_profile()["quantity"]
    root = json.loads((JOB / "job.json").read_text(encoding="utf-8"))["new"]
    pairs = {p["key"]: p for p in json.loads((JOB / "pairs.json").read_text(encoding="utf-8"))["pairs"]}
    specs = json.loads((Path(__file__).parent / "moc_dwg_tss.json").read_text(encoding="utf-8"))
    fails: list = []

    def check(ok: bool, text: str) -> None:
        print(("  đạt  " if ok else "  HỎNG ") + text, flush=True)
        if not ok:
            fails.append(text)

    t0 = time.perf_counter()
    # DWG chữa cháy của cả tháp nằm trong một file, mỗi lượt đọc tốn hàng trăm MB: chỉ đọc 3 file cùng lúc
    with ProcessPoolExecutor(3) as ex:
        refs = list(ex.map(reference, [(s, pairs[s["key"]]["new"].get("strip_x0") or 1e9) for s in specs]))
    print(f"mốc DWG: {len(refs)} tờ, {time.perf_counter() - t0:.0f} s", flush=True)
    with ProcessPoolExecutor(a.workers) as ex:
        g1 = {s["key"]: (ex.submit(engines.acadsharp_model_lines, NEW / s["dwg"]), ex.submit(engines.dwg_model_lines, NEW / s["dwg"])) for s in specs[:2]}
        res = list(ex.map(one, [(s, {**pairs[s["key"]]["new"], "_root": root}, cfg, ref) for s, ref in zip(specs, refs)]))
        g1 = {k: (x.result(), y.result()) for k, (x, y) in g1.items()}

    print("G1 hai bộ đọc DWG, LINE trên layer ống của Model")
    for key, (x, y) in g1.items():
        if x.get("error") or y.get("error"):
            check(False, f"{key}: {x.get('error') or y.get('error')}")
            continue
        sx, sy = (sum(v for la, v in d["layers"].items() if quantity.is_candidate(la, cfg)) / 1000 for d in (x, y))
        check(sy > 0 and abs(sx - sy) / sy < 0.001, f"{key}: AcadSharp {sx:.2f} m · maiyulao-cad {sy:.2f} m")

    for r in res:
        if r["error"]:
            check(False, f"{r['key']}: {r['error']}")
    done = [r for r in res if "ref" in r]
    odd = [r["key"] for r in res if not r["error"] and not r["same"]]
    check(not odd, f"G7 chỉ dựng lớp cần đo ra đúng y các mạng của opentakeoff chạy trọn tờ: {len(res) - len(odd)}/{len(res)} tờ" + (" — khác: " + ", ".join(odd) if odd else ""))
    print("G2 tỉ lệ đo trên PDF = khung nhìn DWG")
    bad = [f"{r['key']} đo {r['scale']['scale']} ({r['scale']['source']}) · DWG {r['dwg_scale']:g}" for r in done if r["scale"]["scale"] != round(r["dwg_scale"])]
    check(not bad, f"{len(done) - len(bad)}/{len(done)} tờ đúng" + (" — sai: " + "; ".join(bad) if bad else ""))
    wrong = [f"{r['key']} ghi 1/{r['scale']['title']} thật 1/{r['dwg_scale']:g}" for r in done if r["scale"]["title"] != round(r["dwg_scale"])]
    print(f"         khung tên ghi sai {len(wrong)}/{len(done)} tờ: " + "; ".join(wrong))

    print("G3 mét ống")
    print("         tờ                mốc DWG m    đo PDF m    lệch %   DWG s   PDF s")
    for r in done:
        note = "   (mốc < 20 m, không chấm)" if r["ref"] < MIN_REF_M else ""
        print(f"         {r['key']:16s} {r['ref']:10.1f} {r['got']:11.1f} {100 * (r['got'] - r['ref']) / r['ref']:+9.1f} {r['s_dwg']:7.1f} {r['s_pdf']:7.1f}{note}")
    print("         không có tuyến nhìn qua khung nhìn: " + ", ".join(r["key"] for r in res if r.get("no_ref")))
    scored = [r for r in done if r["ref"] >= MIN_REF_M]
    refs = [r["ref"] for r in scored]
    check(*grade(refs, [r["got"] for r in scored]))

    raw = sum(r["ref_raw"] for r in scored)
    print(f"         mốc DWG chưa bỏ nét chồng: {raw:.0f} m, đã bỏ: {sum(refs):.0f} m — riêng tờ nhiều nét chồng: "
          + "; ".join(f"{r['key']} {r['ref_raw']:.0f} → {r['ref']:.0f}" for r in scored if r["ref_raw"] > 1.05 * r["ref"]))
    out_m = sum(sum(r["outside"].values()) for r in res if "outside" in r)
    print(f"G5 mét đo mà DWG không có mốc (KHÔNG được chấm): {out_m:.0f} m, so với {sum(r['got'] for r in done):.0f} m có mốc")
    for r in (r for r in res if "outside" in r):
        if sum(r["outside"].values()) >= 1:
            print(f"         {r['key']}: " + "; ".join(f"{la} {v:.1f} m" for la, v in sorted(r["outside"].items(), key=lambda t: -t[1]) if v >= 0.5))

    meta = json.loads((JOB / "job.json").read_text(encoding="utf-8"))
    tasks = [t for t in quantity.plan_tasks(JOB, list(pairs.values()), meta)[0] if t["side"] == "new" and t["key"].startswith("R-")]
    with ProcessPoolExecutor(min(a.workers, 4)) as ex:
        good, old, total = (sum(v) for v in zip(*ex.map(sized, [(t, cfg) for t in tasks])))
    print(f"G6 cỡ ống so với cỡ ghi trong tên layer, {len(tasks)} tờ chữa cháy")
    check(good >= BAR_SIZE * total > 0, f"đúng {100 * good / total:.1f} % số mét")
    check(old < BAR_SIZE * total, f"lỗi cấy, nhãn gần trung điểm: {100 * old / total:.1f} %")

    print("G8 đầu phun, PDF so với DWG")
    todo = [(s, t) for s in specs for t in tasks if t["key"] == s["key"]]
    with ProcessPoolExecutor(3) as ex:
        want = list(ex.map(heads_ref, [(s, t["limit_x"]) for s, t in todo]))
        found = list(ex.map(heads_pdf, [(t, cfg) for _s, t in todo]))
    rows = [(s["key"], w, g) for (s, _t), w, g in zip(todo, want, found) if w[0] >= counts.HEAD_MIN]

    def close(a: int, b: int) -> bool:
        return abs(a - b) <= 0.01 * b

    wrong = [f"{k}: PDF {g[0]}/{g[1]} · DWG {w[0]}/{w[1]}" for k, w, g in rows if not (close(g[0], w[0]) and close(g[1], w[1]))]
    check(bool(rows) and not wrong, f"{len(rows) - len(wrong)}/{len(rows)} tờ lệch không quá 1 %, {sum(g[:2] == w for _k, w, g in rows)} tờ khớp tuyệt đối; tổng PDF {sum(g[0] for _k, _w, g in rows)} · DWG {sum(w[0] for _k, w, _g in rows)}"
          + (" — sai: " + "; ".join(wrong) if wrong else ""))
    print("         không có mốc: " + ", ".join(s["key"] for (s, _t), w in zip(todo, want) if w[0] < counts.HEAD_MIN))
    check(any(not close(g[2], w[0]) for _k, w, g in rows), f"lỗi cấy, đếm mọi vòng tròn nhỏ: {sum(g[2] for _k, _w, g in rows)} cái")

    print("G4 lỗi cấy phải làm G3 đỏ")
    for name in scored[0]["planted"]:
        ok, text = grade(refs, [r["planted"][name] for r in scored])
        check(not ok, f"{name}: {text}")
    print(f"\n{'XANH' if not fails else f'ĐỎ — {len(fails)} mục hỏng'} · {time.perf_counter() - t0:.0f} s")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
