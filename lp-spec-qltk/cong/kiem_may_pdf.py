# -*- coding: utf-8 -*-
"""CỔNG MÂY TRONG PDF — đọc lại chính các tệp pdf_kien_truc/*.pdf đã xuất, đối chiếu từng điểm của kien-truc.json.

Mỗi điểm (kể cả chỗ nhỏ n…) phải có ở CẢ HAI BÊN: mây đúng chỗ, nhãn mang số của nó, ô ghi chú có mã và đủ mọi dòng chữ. Đếm riêng nhãn chỉ còn số (hết chỗ đặt chữ).
  python cong/kiem_may_pdf.py --job <thư mục job> [--so-tien-trinh 4]
"""
import argparse
import json
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

key = lambda s: re.sub(r"\s+", "", s)


def one(task: tuple) -> dict:
    import pymupdf
    job, s = task
    f = Path(job) / s["pdf"]
    light = f.with_name(f.stem + ".nhe.pdf")
    c, bad = Counter(), []
    for path in [f] + [light] * light.is_file():
        with pymupdf.open(path) as d:
            pg = d[0]
            clouds, labels = {}, {}
            mid = pg.rect.width / 2
            for a in pg.annots():
                r, side = a.rect, "old" if (a.rect.x0 + a.rect.x1) / 2 < mid else "new"
                if a.type[1] == "Polygon":
                    clouds.setdefault((side, a.info["subject"].split(" ")[0]), []).append(r)
                elif a.type[1] == "FreeText":
                    labels.setdefault((side, a.info["subject"].rsplit(" ", 1)[-1]), []).append(a.info["content"])
            top = max((r.y1 for v in clouds.values() for r in v), default=0)
            words = [w for w in pg.get_text("words", clip=pymupdf.Rect(0, top, *pg.rect.br))]
            foot = {}
            for side, x0, x1 in (("old", 0, mid), ("new", mid, 2 * mid)):          # ô ghi chú xếp ba cột: đọc riêng từng cột, dòng gãy mới liền nhau
                w3 = (x1 - x0) / 3
                foot[side] = "|".join(key("".join(w[4] for w in sorted((w for w in words if x0 + k * w3 <= (w[0] + w[2]) / 2 < x0 + (k + 1) * w3), key=lambda w: (round(w[3]), w[0])))) for k in range(3))
            for p in [*s["points"], *s.get("small_items", [])]:
                if not p.get("cloud", True):                           # chỗ chỉ là nét vẽ lại hoặc chữ dời chỗ: phải KHÔNG có mây, không có nhãn
                    c["chỗ không khoanh"] += 1
                    bad += [(s["short"], p["id"], side, "chỗ đã ẩn mà vẫn có mây") for side in ("old", "new") if clouds.get((side, p["id"]))]
                    continue
                for side, lines in (("old", p["old_lines"]), ("new", p["new_lines"])):
                    c["phía"] += 1
                    got = labels.get((side, str(p["no"])), [])
                    if not clouds.get((side, p["id"])):
                        bad.append((s["short"], p["id"], side, "không có mây"))
                    if not got:
                        bad.append((s["short"], p["id"], side, "không có nhãn"))
                    elif not any("·" in t for t in got):
                        c["nhãn chỉ có số"] += 1
                    if key(p["id"]) not in foot[side]:
                        bad.append((s["short"], p["id"], side, "ghi chú thiếu mã"))
                    miss = [t for t in lines[:40] if t and key(t) not in foot[side]]
                    if miss:
                        bad.append((s["short"], p["id"], side, f"ghi chú thiếu dòng: {miss[0][:60]}"))
            c["tệp"] += 1
    return {"c": c, "bad": bad}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True); ap.add_argument("--so-tien-trinh", type=int, default=4)
    a = ap.parse_args()
    S = [s for s in json.loads((Path(a.job) / "kien-truc.json").read_text(encoding="utf-8"))["sheets"] if s.get("pdf") and s["points"] + s.get("small_items", [])]
    with ProcessPoolExecutor(a.so_tien_trinh) as ex:
        out = list(ex.map(one, [(a.job, s) for s in S]))
    c, bad = sum((o["c"] for o in out), Counter()), [b for o in out for b in o["bad"]]
    print(f"{len(S)} tờ · {c['tệp']} tệp PDF · {c['phía']} lượt điểm × phía · nhãn chỉ có số {c['nhãn chỉ có số']} ({100 * c['nhãn chỉ có số'] / max(c['phía'], 1):.1f} %) · hỏng {len(bad)}")
    for b in bad[:20]:
        print("  HỎNG", *b)
    print("KẾT QUẢ:", "ĐỎ" if bad or not S else "XANH")
    return int(bool(bad) or not S)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
