"""Cổng lõi nhanh: trên bản vẽ thật, ba đường đọc nét (Rust, numpy, vòng lặp Python gốc) phải ra cùng một danh sách đoạn thẳng.

python cong/gauntlet_loi_nhanh.py --pdf <thư mục hoặc tệp> [...] [--so-tien-trinh 8] [--toi-da 200]
Thoát 0 khi mọi trang trùng; trang lõi Rust từ chối thì đếm riêng, không tính là trùng.
"""
from __future__ import annotations

import argparse
import math
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
LEAST, EPS = 1.0, 2e-3


def plain(page, least: float) -> list:
    """Bản gốc, viết thẳng từng bước, chỉ để đối chiếu."""
    segs, chain = [], []

    def flush():
        n = len(chain)
        curved = [False] * n
        if n >= 4:
            turns = []
            for a, b in zip(chain, chain[1:]):
                t = math.degrees(math.atan2(b[3] - b[1], b[2] - b[0]) - math.atan2(a[3] - a[1], a[2] - a[0]))
                turns.append((t + 180) % 360 - 180)
            k = 0
            while k < len(turns):
                j = k
                while j < len(turns) and 3 < abs(turns[j]) < 50 and turns[j] * turns[k] > 0:
                    j += 1
                if j - k >= 3:
                    curved[k:j + 1] = [True] * (j + 1 - k)
                k = max(j, k + 1)
        segs.extend(s for s, c in zip(chain, curved) if not c and math.hypot(s[2] - s[0], s[3] - s[1]) >= least)
        chain.clear()
    for d in page.get_cdrawings():
        col = d.get("color")
        if d["type"] == "f" or not col or min(col) > 0.92:
            continue
        for it in d["items"]:
            if it[0] == "l":
                s = (*it[1], *it[2])
                if chain and (abs(s[0] - chain[-1][2]) > 0.3 or abs(s[1] - chain[-1][3]) > 0.3):
                    flush()
                chain.append(s)
            elif it[0] == "re":
                flush()
                x0, y0, x1, y1 = it[1]
                segs.extend(s for s in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x0, y1, x1, y1), (x0, y0, x0, y1)) if math.hypot(s[2] - s[0], s[3] - s[1]) >= least)
    flush()
    return segs


def one(job: tuple) -> dict:
    import numpy as np
    import pymupdf

    from lpspec import fastpdf
    path, no = job
    res = {"tep": Path(path).name, "trang": no + 1}
    with pymupdf.open(path) as doc:
        page = doc[no]
        if page.rotation:
            page.remove_rotation()
        t = time.perf_counter()
        A = np.array(plain(page, LEAST), float).reshape(-1, 4)
        res["goc_s"], t = time.perf_counter() - t, time.perf_counter()
        B = fastpdf._from_drawings(page, LEAST)
        res["numpy_s"] = time.perf_counter() - t
        slow, used = fastpdf._from_drawings, []
        fastpdf._from_drawings = lambda *a: used.append(1) or np.zeros((0, 4))
        t = time.perf_counter()
        C = fastpdf.segments(page, LEAST)
        res["rust_s"] = time.perf_counter() - t
        fastpdf._from_drawings = slow
    res.update(so_doan=len(A), numpy=A.shape == B.shape and bool((A == B).all()), rust=None if used else A.shape == C.shape and bool((np.abs(A - C) < EPS).all()), lech=0 if used else len(C) - len(A))
    return res


def main() -> int:
    import pymupdf
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", nargs="+", required=True)
    ap.add_argument("--so-tien-trinh", type=int, default=8)
    ap.add_argument("--toi-da", type=int, default=200)
    a = ap.parse_args()
    files = [f for p in map(Path, a.pdf) for f in (sorted(p.rglob("*.pdf")) if p.is_dir() else [p])]
    jobs = []
    for f in files:
        with pymupdf.open(f) as d:
            jobs += [(str(f), k) for k in range(d.page_count)]
    if len(jobs) > a.toi_da:                                          # lấy đều cả tập, không lấy phần đầu
        jobs = [jobs[int(k * len(jobs) / a.toi_da)] for k in range(a.toi_da)]
    jobs.sort(key=lambda j: -Path(j[0]).stat().st_size)
    with ProcessPoolExecutor(a.so_tien_trinh) as pool:
        out = list(pool.map(one, jobs))
    ran = [r for r in out if r["rust"] is not None]
    bad = [r for r in out if not r["numpy"] or r["rust"] is False]
    for r in bad[:20]:
        print("LỆCH", r)
    s = {k: sum(r[k] for r in out) for k in ("goc_s", "numpy_s")}
    print(f"{len(out)} trang · {sum(r['so_doan'] for r in out):,} đoạn · Rust đọc {len(ran)}, từ chối {len(out) - len(ran)} · lệch {len(bad)}")
    print(f"giây lõi: gốc {s['goc_s']:.1f} · numpy {s['numpy_s']:.1f} · Rust {sum(r['rust_s'] for r in ran):.1f} (cùng các trang đó, gốc {sum(r['goc_s'] for r in ran):.1f})")
    print("XANH" if out and not bad else "ĐỎ")
    return int(not out or bool(bad))


if __name__ == "__main__":
    raise SystemExit(main())
