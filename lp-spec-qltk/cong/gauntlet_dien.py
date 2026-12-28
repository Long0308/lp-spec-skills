# -*- coding: utf-8 -*-
"""CỔNG bóc điện: thiết bị, dây và tên ký hiệu đọc từ PDF so với DWG của đúng tờ đó.

    python cong/gauntlet_dien.py [--workers 8]

Mốc = khối và nét dây trong DWG phát hành (moc_dien_dwg_tss.json), 37 mặt bằng chiếu sáng và cấp nguồn tháp A, bộ mới. Khớp tờ PDF với DWG bằng
chữ trùng nhau. Dây khẩn cấp (E) ở vài tờ nằm trong khối DWG nên mốc không có: chiều PDF -> DWG chỉ in ra, chấm bằng D3.

  D1  thiết bị: ≥ 97 % khối DWG có đúng một thiết bị PDF; thiết bị PDF thừa ≤ 4 %
  D2  dây: ≥ 97 % mét DWG có dây PDF trong 2,2 pt
  D3  tổng mét dây ở các tờ mốc có đủ dây: lệch ≤ 2 % (đếm hai lần nét chồng sẽ đỏ ở đây)
  D4  tên: khối DWG có tên tự nói loại (exit, sensor, LED, isolator) phải ra đúng loại ≥ 99 %; hình đã "khớp" của cùng một khối, cùng nhãn cạnh nó phải về cùng một
      dòng bảng ký hiệu ≥ 97 %; chữ in trong khối (E, WP, D2E, TP…) phải là nhãn của dòng đó
  D5  mã dây (EL, EX, (E), P) in trên bản vẽ phải gắn được vào một sợi dây ≥ 97 %; khối DWG không có trong bảng ký hiệu (E-1304) không được gán tên
  D6  lỗi cấy: gỡ từng bước xử lý — mỗi kiểu phải làm ít nhất một trong D1-D5 đỏ trên các tờ nó chạm tới; các tờ đó khi chưa cấy phải xanh
Thoát 0 = xanh.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import math
import re
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
from lpspec import electrical as el, electrical_job, equipment, extract          # noqa: E402

JOB = Path(r"D:\66.QLTK-SPEC\_out\prj-30_7-vs-30_11")
SELF_NAMED = (("đèn thoát hiểm", r"exit|ỂN BÁO"), ("cảm biến", r"sensor"), ("đèn", r"LED12WL1|^E- ?LT ?\d"), ("cầu dao", r"isolator"))
NOT_IN_LEGEND = r"E-1304$"
PARTIAL_REF = r"E-101|E-10205|E-10206|E-10223"                      # mốc thiếu dây nằm trong khối hoặc chi tiết phụ: không dùng cho D3
FAULTS = {                                                         # tên lỗi -> tờ mà bước đó có việc để làm
    "không nhận dây in trên lớp chữ": ["E-10110-ZNA", "E-10111-ZNA", "E-10112-ZNA", "E-10119-ZNA"],
    "không nối nét đứt": ["E-10111-ZNA", "E-10112-ZNA", "E-10113-ZNA", "E-10115-ZNA"],
    "không lọc nét chồng": ["E-10209-ZNA", "E-10210-ZNA", "E-10217-ZNA", "E-10218-ZNA"],
    "nới ngưỡng so hình": ["E-10206-ZNA", "E-10208-ZNA"],
    "xáo hình trong bảng ký hiệu": ["E-10105-ZNA", "E-10121-ZNA"],
    "bỏ nhãn chữ cạnh ký hiệu": ["E-10106-ZNA", "E-10121-ZNA"],
}


def _patch(fault: str, legend: list, cfg: dict):
    if fault == "không nhận dây in trên lớp chữ":
        return legend, cfg, mock.patch.object(el, "_coded_lines", lambda *a: set())
    if fault == "không nối nét đứt":
        return legend, cfg, mock.patch.object(el, "_dashed", lambda *a: [])
    if fault == "không lọc nét chồng":
        return legend, cfg, mock.patch.object(el, "_clean_wires", lambda w: (w, 0))
    if fault == "nới ngưỡng so hình":
        cfg = {**cfg, "shape_ok": 0.2, "radial_max": 0.4, "shape_tie": 0}
    if fault == "bỏ nhãn chữ cạnh ký hiệu":
        cfg = {**cfg, "tag_pt": -99}
    if fault == "xáo hình trong bảng ký hiệu":
        have = [r for r in legend if r["shapes"]]
        shift = {a["id"]: b["shapes"] for a, b in zip(have, have[::-1])}
        legend = [{**r, "shapes": shift.get(r["id"], r["shapes"])} for r in legend]
    return legend, cfg, contextlib.nullcontext()


def _cover(lines: list, others: list) -> tuple:
    """(tổng dài, phần dài nằm trong 2,2 pt của others)."""
    tot = hit = 0.0
    boxes = [(q, el.grow(el.box_of(q), 2.2)) for q in others]
    for w in lines:
        for a, b in zip(w, w[1:]):
            ln = math.hypot(b[0] - a[0], b[1] - a[1])
            n = max(1, int(ln / 2))
            for i in range(n):
                p = (a[0] + (i + .5) / n * (b[0] - a[0]), a[1] + (i + .5) / n * (b[1] - a[1]))
                hit += ln / n * any(el.inside(p, x) and el.poly_dist(p, q) <= 2.2 for q, x in boxes)
            tot += ln
    return tot, hit


def one(job: tuple) -> dict:
    key, fault, ref, row, root, legend, cfg = job
    legend, cfg, patch = _patch(fault, legend, cfg)
    pdf = Path(root) / row["rel"]
    import pymupdf
    with patch:
        s = el.read_sheet(pymupdf.open(pdf)[0], extract.read_pdf(pdf, sha=row["sha256"])["pages"][0]["items"], row.get("strip_x0") or 1e9, cfg, legend)
        el.name_devices(s, legend, cfg)
    mid = lambda b: ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
    got = [mid(d["box"]) for d in s["devices"]]
    near = [(q[0] - c[0], q[1] - c[1]) for _n, b, _t in ref["dev"] for c in [mid(b)] for q in [min(got, key=lambda q: math.dist(q, c), default=None)] if q and math.dist(q, c) < 6]
    sx, sy = (sorted(v[i] for v in near)[len(near) // 2] for i in (0, 1)) if near else (0, 0)          # DWG và PDF lệch nhau vài pt, như nhau cả tờ
    used, names, tags = set(), [], {t for r in legend for t in r["tags"]}
    for name, b, text in ref["dev"]:
        c = (mid(b)[0] + sx, mid(b)[1] + sy)
        q = min(((math.dist(p, c), i) for i, p in enumerate(got) if i not in used), default=(9e9, 0))
        if q[0] <= max(5, 0.5 * max(b[2] - b[0], b[3] - b[1])):
            used.add(q[1])
            d = s["devices"][q[1]]
            names.append((name, "+".join(sorted(set(d["tags"]) & tags)), "+".join(t for t in text if t in tags), d["row"], d["status"]))
    mv = lambda w: [(x + sx, y + sy) for x, y in w]
    lines, text = [mv(w) for w, t in ref["wire"] if not t], [mv(w) for w, t in ref["wire"] if t]
    mine = [w["pts"] for w in s["wires"]]
    k = ref["scale"] * 0.0254 / 72
    codes = {t for r in legend if r["kind"] == "dây" for t in r["tags"]}
    printed = [t["c"] for t in s["texts"] if t["t"] in codes]
    on = sum(any(el.inside(c, el.grow(w["box"], el.CODE_PT)) and el.poly_dist(c, w["pts"]) <= el.CODE_PT for w in s["wires"]) for c in printed)
    a, b = _cover(lines, mine + [v["pts"] for v in s["leaders"]]), _cover(mine, lines + text)
    return {"key": key, "fault": fault, "ref": len(ref["dev"]), "got": len(got), "ok": len(used), "names": names, "codes": len(printed), "codes_on": on, "m_ref": a[0] * k, "m_hit": a[1] * k, "m_pdf": b[0] * k, "m_back": b[1] * k}


def grade(res: list, kind: dict, tags: dict) -> dict:
    """{"D1": (đạt, câu)…} cho một nhóm tờ; mục không có gì để chấm thì không trả."""
    out = {}
    ref, ok, got = (sum(r[k] for r in res) for k in ("ref", "ok", "got"))
    out["D1"] = (ok >= 0.97 * ref and got - ok <= 0.04 * ref, f"thiết bị {ok}/{ref} = {100 * ok / ref:.1f} %, PDF thừa {got - ok}")
    a, b = sum(r["m_ref"] for r in res), sum(r["m_hit"] for r in res)
    out["D2"] = (b >= 0.97 * a, f"dây {b:.0f}/{a:.0f} m = {100 * b / a:.1f} %")
    full = [r for r in res if not re.match(PARTIAL_REF, r["key"])]
    if full:
        a, b = sum(r["m_ref"] for r in full), sum(r["m_pdf"] for r in full)
        out["D3"] = (abs(b - a) <= 0.02 * a, f"tổng mét {len(full)} tờ: PDF {b:.1f} · DWG {a:.1f} ({100 * (b - a) / a:+.1f} %)")
    by, right, told, invented, lost = defaultdict(Counter), 0, 0, 0, 0
    for n, beside, tag, row, status in (x for r in res for x in r["names"]):
        want = next((k for k, rx in SELF_NAMED if re.search(rx, n, re.I)), None)
        if want:
            told += 1
            right += kind.get(row) == want
        if status == "khớp":
            by[n, beside][row] += 1
            lost += bool(tag) and not set(tag.split("+")) & set(tags.get(row, ()))
        invented += bool(re.search(NOT_IN_LEGEND, n)) and row is not None
    same, total = sum(c.most_common(1)[0][1] for c in by.values()), sum(sum(c.values()) for c in by.values())
    out["D4"] = ((not told or right >= 0.99 * told) and same >= 0.97 * total and lost <= 0.01 * total, f"đúng loại {right}/{told}, cùng khối cùng dòng {same}/{total} = {100 * same / max(1, total):.1f} %, dòng không mang nhãn của khối {lost}")
    n, on = sum(r["codes"] for r in res), sum(r["codes_on"] for r in res)
    out["D5"] = (on >= 0.97 * n and not invented, f"mã dây gắn được {on}/{n}, ký hiệu ngoài bảng bị gán tên {invented}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    t0, cfg = time.perf_counter(), equipment.load_profile()["electrical"]
    meta, pairs = (json.loads((JOB / n).read_text(encoding="utf-8")) for n in ("job.json", "pairs.json"))
    refs = json.loads((Path(__file__).parent / "moc_dien_dwg_tss.json").read_text(encoding="utf-8"))["sheets"]
    rows = {p["key"]: p["new"] for p in pairs["pairs"] if p["key"] in refs}
    legend = electrical_job.read_legends(JOB, pairs["pairs"], meta, cfg)["new"]["rows"]
    kind, tags = {r["id"]: r["kind"] for r in legend}, {r["id"]: r["tags"] for r in legend}
    jobs = [(k, "", refs[k], rows[k], meta["new"], legend, cfg) for k in refs] + [(k, f, refs[k], rows[k], meta["new"], legend, cfg) for f, ks in FAULTS.items() for k in ks]
    jobs.sort(key=lambda j: j[0] not in ("E-10105-ZNA", "E-10205-ZNA", "E-10107-ZNA", "E-10121-ZNA"))          # tờ nặng chạy trước
    with ProcessPoolExecutor(a.workers) as ex:
        res = list(ex.map(one, jobs))
    clean, fails = {r["key"]: r for r in res if not r["fault"]}, 0

    def check(ok: bool, text: str) -> None:
        nonlocal fails
        fails += not ok
        print(("  đạt  " if ok else "  HỎNG ") + text, flush=True)

    print(f"{len(clean)} tờ, bảng ký hiệu {len(legend)} dòng")
    for name, (ok, text) in grade(list(clean.values()), kind, tags).items():
        check(ok, f"{name} {text}")
    low = [f"{r['key']} {r['ok']}/{r['ref']}" for r in clean.values() if r["ok"] < 0.95 * r["ref"]]
    print("         tờ có thiết bị dưới 95 %: " + (", ".join(low) or "không"))
    print(f"         dây PDF không có mốc DWG (không chấm): {sum(r['m_pdf'] - r['m_back'] for r in clean.values()):.0f}/{sum(r['m_pdf'] for r in clean.values()):.0f} m")
    print("D6 lỗi cấy phải bị bắt")
    for f, ks in FAULTS.items():
        base = {n for n, (ok, _t) in grade([clean[k] for k in ks], kind, tags).items() if ok}
        bad = {n: t for n, (ok, t) in grade([r for r in res if r["fault"] == f], kind, tags).items() if not ok and n in base}
        check(bool(bad), f"{f}: " + ("; ".join(f"{n} đỏ, {t}" for n, t in bad.items()) or "KHÔNG mục nào đỏ"))
    print(f"\n{'XANH' if not fails else f'ĐỎ — {fails} mục hỏng'} · {time.perf_counter() - t0:.0f} s")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
