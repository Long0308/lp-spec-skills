# -*- coding: utf-8 -*-
"""CỔNG SO CHỮ CƠ ĐIỆN — cấy thay đổi có đáp án vào các cụm nhãn dày của tờ thật rồi chấm `diff.diff_text`.

Sửa chữ hay số, bỏ, thêm nhãn sát bên, nhích tới 7 pt. Chấm: cặp cũ -> mới đúng · cặp ghép sai (hai chữ không liên quan gọi là "sửa") · bỏ đúng · thêm đúng.
  python cong/gauntlet_so_chu.py --job <thư mục job> [--hat 1] [--kho 0.5]     (--kho: thu, phóng bản vẽ, 0.5 = bản A1 in ra A3)
"""
import argparse
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
WORDS = ["PUMP", "TOILET", "KITCHEN", "AHU", "SPARE", "CORRIDOR", "METER"]
SIZES = [15, 20, 25, 32, 40, 50, 65, 80, 100, 125, 150, 200, 250, 300, 400, 1000, 1200]
mid = lambda i: ((i[1] + i[3]) / 2, (i[2] + i[4]) / 2)


def edit(t: str, r) -> str:
    if re.search(r"\d", t):
        m = r.choice(list(re.finditer(r"\d+", t)))
        v = m.group()
        while v == m.group():
            v = str(r.choice(SIZES) if r.random() < 0.6 else int(m.group()) + r.choice([1, 2, 5, 10]))
        return t[:m.start()] + v + t[m.end():]
    w = t.split()
    if len(w) > 1:
        w[r.randrange(len(w))] = r.choice(WORDS)
        return " ".join(w)
    return t + " " + r.choice(["A", "B", "2", "01"])


def plant(it: list, r) -> tuple:
    new, gone, pairs, cut, more = [], set(), [], [], []
    for _ in range(4):
        x, y = mid(r.choice(it))
        far = lambda q: abs(mid(it[q])[0] - x) + abs(mid(it[q])[1] - y)
        for q in [q for q in sorted((q for q in range(len(it)) if q not in gone), key=far)[:r.randint(3, 7)] if far(q) < 70]:
            gone.add(q)
            i, u = it[q], r.random()
            if u < 0.25:
                cut.append(i[0])
            elif u < 0.85:
                t = edit(i[0], r)
                w, (a, b) = (i[3] - i[1]) * len(t) / max(1, len(i[0])), (r.uniform(-7, 7), r.uniform(-7, 7)) if u > 0.6 else (0, 0)
                new.append([t, i[1] + a, i[2] + b, i[1] + w + a if i[3] - i[1] > i[4] - i[2] else i[3] + a, i[4] + b, *i[5:]])
                pairs.append((i[0], t))
            else:
                new.append(i)
            if r.random() < 0.25:                                     # nhãn lạ chen ngay trên hoặc dưới
                o, h = r.choice(it), r.choice((-1, 1)) * (i[4] - i[2] + r.uniform(0, 4))
                new.append([o[0], i[1], i[2] + h, i[1] + o[3] - o[1], i[2] + h + o[4] - o[2], *o[5:]])
                more.append(o[0])
    return new + [i for q, i in enumerate(it) if q not in gone], pairs, cut, more


def main() -> int:
    from lpspec import diff
    from lpspec.pipeline import _items_of
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True)
    ap.add_argument("--hat", type=int, default=1)
    ap.add_argument("--kho", type=float, default=1.0)
    a = ap.parse_args()
    zoom = lambda v: [(i[0], *(q * a.kho for q in i[1:5]), i[5], i[6] * a.kho, *i[7:]) for i in v]
    pairs, tot, pages = json.loads((Path(a.job) / "pairs.json").read_text(encoding="utf-8")), Counter(), 0
    for p in pairs["pairs"] if isinstance(pairs, dict) else pairs:
        n = p.get("new")
        if not n or not p.get("old"):
            continue
        page, items = _items_of(Path(""), n["sha256"])
        it = [list(i) for i in items if (i[1] + i[3]) / 2 < (n.get("strip_x0") or page["w"]) - 10 and i[0].strip()]
        if page.get("plot_error") or len(it) < 60:
            continue
        pages += 1
        new, want, cut, more = plant(it, random.Random(f"{a.hat}{p['key']}"))
        td = diff.diff_text(zoom(it), zoom(new), sizes=(min(1.0, a.kho),) * 2)
        got = Counter((c["old_text"], c["new_text"]) for c in td["changed"])
        both = lambda v, k: sum((Counter(v) & Counter(c["text"] for c in td[k])).values())
        ok = sum((got & Counter(want)).values())
        tot.update(want=len(want), ok=ok, wrong=sum(got.values()) - ok, cut=len(cut), cut_ok=both(cut, "removed"), more=len(more), more_ok=both(more, "added"))
    if not tot["want"]:
        print("KẾT QUẢ: ĐỎ (không có tờ nào để cấy)")
        return 1
    good, bad = tot["ok"] / tot["want"], tot["wrong"] / max(1, tot["wrong"] + tot["ok"])
    print(f"{pages} tờ · {tot['want']} chỗ sửa: đúng cặp {good:.1%} · cặp ghép sai {bad:.1%} · bỏ đúng {tot['cut_ok'] / max(1, tot['cut']):.1%} · thêm đúng {tot['more_ok'] / max(1, tot['more']):.1%}")
    passed = good >= 0.92 and bad <= 0.05
    print("KẾT QUẢ:", "XANH" if passed else "ĐỎ", "(ngưỡng: đúng cặp 92 %, ghép sai 5 %)")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
