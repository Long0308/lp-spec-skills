# -*- coding: utf-8 -*-
"""CỔNG ĐIỂM CHỈ CÓ NÉT (bước kien-truc) — đọc lại kien-truc.json và PDF nguồn, KHÔNG dùng arch.py.

Mỗi điểm hoặc chỗ nhỏ loại "net" phải có việc (`what`), vị trí, kích thước thật (hoặc nói rõ vì sao chỉ có mm trên giấy); điểm "hình dời chỗ nguyên dạng" phải
không khoanh và tập nét cũ phải trùng tập nét mới sau một phép tịnh tiến, kiểm lại bằng nét đọc thẳng từ PDF nguồn (lõi fastpdf dùng chung); mây điều chỉnh của
thiết kế được dò lại độc lập trên trang mới và phải khớp số mây lõi khai, mây nào không có điểm phủ phải có dòng cảnh báo; không nét nào của mây hay tam giác
được nằm trong danh sách nét đổi của một điểm.
  python cong/kiem_net_kien_truc.py --job <thư mục job> [--so-tien-trinh 2] [--cay-loi]
--cay-loi: cấy lần lượt 7 lỗi vào bản sao dữ liệu, mỗi lỗi phải làm cổng đỏ (cổng chưa từng đỏ là cổng chưa chứng minh được gì).
"""
import argparse
import copy
import json
import math
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))

WHAT = {"tuong", "net", "duong_dai", "dau_cheo", "day", "gach_cheo", "duong_dong", "doi_cho", "dai_kich_thuoc", "dau_tk"}
SIZE = re.compile(r"≈ \d+(?:,\d+)? (?:m|mm|m²) thật")
PAPER = re.compile(r"\d+ mm trên giấy \((?:tỉ lệ hình chưa đọc được|ngoài hình vẽ có tỉ lệ)\)|cm² trên giấy")
OLD_STYLE = re.compile(r"Hình vẽ: |nét ở đây không còn ở bản mới|^Hình vẽ")
PT_MM = 25.4 / 72


# ------------------------------------------------------------------ dò mây độc lập (bản gọn của luật vỏ sò)

def arcs_of(page):
    out = []
    for d in page.get_cdrawings():
        its = d["items"]
        if d["type"] == "f" or not d.get("color") or min(d["color"]) > 0.92 or not 4 <= len(its) <= 16 or any(it[0] != "l" for it in its):
            continue
        pts = [its[0][1]]
        for it in its:
            if abs(it[1][0] - pts[-1][0]) > 0.3 or abs(it[1][1] - pts[-1][1]) > 0.3:
                break
            pts.append(it[2])
        else:
            L = [math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
            if min(L) < 0.8 or max(L) > 9:
                continue
            ang = [math.atan2(pts[i + 1][1] - pts[i][1], pts[i + 1][0] - pts[i][0]) for i in range(len(pts) - 1)]
            turn = [((ang[i + 1] - ang[i] + math.pi) % (2 * math.pi)) - math.pi for i in range(len(ang) - 1)]
            if len({t > 0 for t in turn}) != 1 or any(not math.radians(8) <= abs(t) <= math.radians(60) for t in turn) or not math.radians(50) <= abs(sum(turn)) <= math.radians(230):
                continue
            out.append({"a": tuple(pts[0]), "b": tuple(pts[-1]), "sign": 1 if turn[0] > 0 else -1, "ha": ang[0], "hb": ang[-1], "pts": [tuple(p) for p in pts]})
    return out


def clouds_of(arcs, least=6, tol=0.8, cusp=math.radians(60)):
    key = lambda p: (round(p[0] / 2), round(p[1] / 2))
    grid = defaultdict(list)
    for i, a in enumerate(arcs):
        grid[key(a["a"])].append(i)
        grid[key(a["b"])].append(i)
    near = lambda p: {j for dx in (-1, 0, 1) for dy in (-1, 0, 1) for j in grid.get((key(p)[0] + dx, key(p)[1] + dy), ()) if min(math.dist(p, arcs[j]["a"]), math.dist(p, arcs[j]["b"])) <= tol}
    seen, out = set(), []
    for i in range(len(arcs)):
        if i in seen:
            continue
        comp, todo = [], [i]
        seen.add(i)
        while todo:
            k = todo.pop()
            comp.append(k)
            for p in (arcs[k]["a"], arcs[k]["b"]):
                for j in near(p):
                    if j not in seen and arcs[j]["sign"] == arcs[k]["sign"]:
                        seen.add(j)
                        todo.append(j)
        if len(comp) < least:
            continue
        inside, seen_pair, joints = set(comp), set(), []
        for k1 in comp:
            for e1 in ("a", "b"):
                p = arcs[k1][e1]
                for k2 in near(p):
                    if k2 == k1 or k2 not in inside:
                        continue
                    e2 = "a" if math.dist(p, arcs[k2]["a"]) <= tol else "b"
                    pair = tuple(sorted(((k1, e1), (k2, e2))))
                    if pair not in seen_pair:
                        seen_pair.add(pair)
                        joints.append(pair)
        n_cusp = 0
        for (k1, e1), (k2, e2) in joints:
            h1 = arcs[k1]["hb"] if e1 == "b" else arcs[k1]["ha"] + math.pi
            h2 = arcs[k2]["ha"] if e2 == "a" else arcs[k2]["hb"] + math.pi
            n_cusp += abs(((h2 - h1 + math.pi) % (2 * math.pi)) - math.pi) >= cusp
        if len(joints) < least - 1 or n_cusp < 0.8 * len(joints):
            continue
        xs = [q[0] for k in comp for q in (arcs[k]["a"], arcs[k]["b"])]
        ys = [q[1] for k in comp for q in (arcs[k]["a"], arcs[k]["b"])]
        out.append({"box": [min(xs), min(ys), max(xs), max(ys)], "n": len(comp), "pts": [p for k in comp for p in arcs[k]["pts"]]})
    return out


def triangle_vertices(page):
    """Đỉnh của các tam giác có chữ số bên trong (dấu lần điều chỉnh)."""
    words = page.get_text("words")
    digits = [w[:4] for w in words if re.fullmatch(r"\d{1,2}", w[4])]
    if not digits:
        return []
    key = lambda p: (round(p[0]), round(p[1]))
    at, segs = defaultdict(set), []
    cells = {(int((b[0] + b[2]) / 2 // 40) + dx, int((b[1] + b[3]) / 2 // 40) + dy) for b in digits for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
    for d in page.get_cdrawings():
        if d["type"] == "f":
            continue
        for it in d["items"]:
            if it[0] == "l" and 3 < math.dist(it[1], it[2]) < 60 and (int((it[1][0] + it[2][0]) // 80), int((it[1][1] + it[2][1]) // 80)) in cells:
                segs.append((tuple(it[1]), tuple(it[2])))
                for p in (it[1], it[2]):
                    at[key(p)].add(len(segs) - 1)
    touch = lambda p: {j for dx in (-1, 0, 1) for dy in (-1, 0, 1) for j in at.get((key(p)[0] + dx, key(p)[1] + dy), ()) if min(math.dist(p, segs[j][0]), math.dist(p, segs[j][1])) < 1.0}
    other = lambda j, p: segs[j][1] if math.dist(segs[j][0], p) < 1.0 else segs[j][0]
    out = []
    for b in digits:
        cx, cy, h = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2, max(b[3] - b[1], 4)
        for i, (p, q) in enumerate(segs):
            if abs((p[0] + q[0]) / 2 - cx) > 3 * h + 4 or abs((p[1] + q[1]) / 2 - cy) > 3 * h + 4:
                continue
            hit = next(((p, q, other(j, p)) for j in touch(p) - {i} for k in touch(other(j, p)) - {i, j} if math.dist(other(k, other(j, p)), q) < 1.0), None)
            if hit and min(u[0] for u in hit) < cx < max(u[0] for u in hit) and min(u[1] for u in hit) < cy < max(u[1] for u in hit):
                out += list(hit)
                break
    return out


# ------------------------------------------------------------------ kiểm từng tờ (tiến trình con)

def _iou(a, b) -> float:
    w, h = max(0.0, min(a[2], b[2]) - max(a[0], b[0])), max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    i = w * h
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i
    return i / u if u > 0 else 0.0


def _near_set(pts, tol=1.5):
    keys = set()
    for x, y in pts:
        keys.update((round(x) + dx, round(y) + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1))
    return lambda s: (round(s[0]), round(s[1])) in keys and (round(s[2]), round(s[3])) in keys


def _plain_segments(S, hatch: bool) -> list:
    """Cùng định nghĩa 'nét' với tài liệu kiểm soát kiến trúc, tự tính lại ở đây: bỏ nét 24–66° (hoa văn gạch chéo) ở tờ không phải hoàn thiện/chống thấm, gộp nét cùng đường chồng hoặc nối nhau."""
    rows = defaultdict(list)
    for x0, y0, x1, y1 in S:
        dx, dy = x1 - x0, y1 - y0
        if math.hypot(dx, dy) < 1e-6:
            continue
        a = math.atan2(dy, dx) % math.pi
        deg = math.degrees(a)
        if not hatch and (24 < deg < 66 or 114 < deg < 156):
            continue
        a = 0.0 if a > math.pi - 0.01 else a
        ux, uy = math.cos(a), math.sin(a)
        off = -uy * x0 + ux * y0
        t0, t1 = sorted((ux * x0 + uy * y0, ux * x1 + uy * y1))
        rows[round(deg), round(off / 0.6)].append((t0, t1, ux, uy, off))
    out = []
    for v in rows.values():
        v.sort()
        cur = list(v[0])
        for t0, t1, ux, uy, off in v[1:]:
            if t0 <= cur[1] + 0.6:
                cur[1] = max(cur[1], t1)
            else:
                out.append(cur)
                cur = [t0, t1, ux, uy, off]
        out.append(cur)
    return [[round(ux * t0 - uy * off, 1), round(uy * t0 + ux * off, 1), round(ux * t1 - uy * off, 1), round(uy * t1 + ux * off, 1)] for t0, t1, ux, uy, off in out]


def _bijection(old, new, move, tol):
    """Từng nét cũ + move có đúng một nét mới trùng hai đầu, không thừa không thiếu."""
    if len(old) != len(new) or not old:
        return False
    same = lambda s, n: max(abs(n[0] - s[0] - move[0]), abs(n[1] - s[1] - move[1]), abs(n[2] - s[2] - move[0]), abs(n[3] - s[3] - move[1])) <= tol or max(abs(n[2] - s[0] - move[0]), abs(n[3] - s[1] - move[1]), abs(n[0] - s[2] - move[0]), abs(n[1] - s[3] - move[1])) <= tol
    used = set()
    for s in old:
        j = next((j for j, n in enumerate(new) if j not in used and same(s, n)), None)
        if j is None:
            return False
        used.add(j)
    return True


def one_sheet(task: tuple) -> dict:
    import pymupdf
    from lpspec import fastpdf                                            # lõi đọc nét dùng chung, không phải arch.py
    job, s, pair, checks, pre = task                                      # pre: mây và đỉnh tam giác đã dò ở lượt trước (lượt cấy lỗi dùng lại, không đọc lại PDF)
    bad, c = [], Counter()
    items = [*s["points"], *[{**q, "_small": True} for q in s.get("small_items", [])]]
    nets = [p for p in items if p["type"] == "net"]
    for p in nets:
        c["net"] += 1
        who = (s["short"], p["id"])
        if p.get("what") not in WHAT:
            bad.append((*who, f"thiếu hoặc sai việc: {p.get('what')!r}"))
        if not p.get("say"):
            bad.append((*who, "thiếu nhãn ngắn (say)"))
        if not (p.get("where") or p.get("loc")):
            bad.append((*who, "không có vị trí"))
        text = " ".join([*(p.get("old_lines") or []), *(p.get("new_lines") or [])]) if not p.get("_small") else f"{p.get('old', '')} {p.get('new', '')}"
        if OLD_STYLE.search(text):
            bad.append((*who, "ghi chú kiểu cũ 'Hình vẽ: N nét'"))
        if SIZE.search(text):
            c["kích thước thật"] += 1
        elif PAPER.search(text) or p.get("what") in ("dai_kich_thuoc", "dau_tk"):
            c["chỉ mm trên giấy, có lý do"] += 1
        else:
            bad.append((*who, f"không có kích thước thật lẫn lý do: {text[:70]}"))
        if p.get("what") == "doi_cho":
            c["dời chỗ"] += 1
            if p.get("cloud", True) is not False:
                bad.append((*who, "hình dời chỗ mà vẫn khoanh"))
            mv, go, gn = p.get("move"), p.get("geo_old") or [], p.get("geo_new") or []
            if not mv or len(go) != len(gn) or len(go) < 3 or not _bijection(go, gn, mv, 1.5):
                bad.append((*who, "hình dời chỗ nhưng tập nét cũ và mới không trùng nguyên dạng sau tịnh tiến"))
            elif pair and pair["old"] and pair["new"]:                     # đọc lại nét từ PDF nguồn: nét chỉ có ở bản cũ (trong khung cũ) ↔ nét chỉ có ở bản mới (trong khung mới); "chỉ có" so với trang kia ở CÙNG chỗ
                z = (s.get("zoom") or [1.0, 1.0])
                sh = p.get("shift") or [0.0, 0.0]
                bo = [p["box_old"][0] + sh[0], p["box_old"][1] + sh[1], p["box_old"][2] + sh[0], p["box_old"][3] + sh[1]]
                union = [min(bo[0], p["box"][0]) - 3, min(bo[1], p["box"][1]) - 3, max(bo[2], p["box"][2]) + 3, max(bo[3], p["box"][3]) + 3]
                segs = {}
                for side, k in (("old", 0), ("new", 1)):
                    with pymupdf.open(Path(pair[side]["rel"]) if Path(pair[side]["rel"]).is_absolute() else Path(job) / pair[side]["rel"]) as d:
                        pg = d[0]
                        if pg.rotation:
                            pg.remove_rotation()
                        S = fastpdf.segments(pg, 6.0 / z[k]) * z[k]
                    if side == "old":
                        S = S + [sh[0], sh[1], sh[0], sh[1]]
                    inside = (S[:, [0, 2]].min(1) >= union[0]) & (S[:, [1, 3]].min(1) >= union[1]) & (S[:, [0, 2]].max(1) <= union[2]) & (S[:, [1, 3]].max(1) <= union[3])
                    segs[side] = _plain_segments([[float(v) for v in r] for r in S[inside]], s.get("topic") in (2, 5))
                in_box = lambda r, b: min(r[0], r[2]) >= b[0] - 3 and min(r[1], r[3]) >= b[1] - 3 and max(r[0], r[2]) <= b[2] + 3 and max(r[1], r[3]) <= b[3] + 3
                same_place = lambda a, b: _bijection([a], [b], (0.0, 0.0), 1.0)
                only_old = [a for a in segs["old"] if in_box(a, bo) and not any(same_place(a, b) for b in segs["new"])]
                only_new = [b for b in segs["new"] if in_box(b, p["box"]) and not any(same_place(a, b) for a in segs["old"])]
                if len(only_old) < 3 or not _bijection(only_old, only_new, mv, 2.0):
                    bad.append((*who, f"đọc lại PDF nguồn: nét riêng bản cũ {len(only_old)}, riêng bản mới {len(only_new)} không trùng sau tịnh tiến {mv}"))
                else:
                    c["dời chỗ kiểm lại từ PDF: khớp"] += 1
    # mây điều chỉnh: dò lại độc lập trên trang mới
    rc = (s.get("rev_clouds") or {}).get("new")
    det = pre
    if pair and pair["new"] and rc is not None:
        if det is None:
            with pymupdf.open(Path(pair["new"]["rel"]) if Path(pair["new"]["rel"]).is_absolute() else Path(job) / pair["new"]["rel"]) as d:
                pg = d[0]
                if pg.rotation:
                    pg.remove_rotation()
                mine = clouds_of(arcs_of(pg))
                tri = triangle_vertices(pg)
            z = (s.get("zoom") or [1.0, 1.0])[1]
            det = {"mine": [{**m, "box": [v * z for v in m["box"]], "pts": [(x * z, y * z) for x, y in m["pts"]]} for m in mine], "tri": tri, "z": z}
        mine, tri, z = det["mine"], det["tri"], det["z"]
        c["mây dò lại"] += len(mine)
        if len(mine) != len(rc):
            bad.append((s["short"], "-", f"số mây: lõi khai {len(rc)}, cổng dò lại {len(mine)}"))
        for m in mine:
            if not any(_iou(m["box"], r["box"]) > 0.8 for r in rc):
                bad.append((s["short"], "-", f"mây dò lại {[round(v) for v in m['box']]} không có trong lõi"))
        warned = {tuple(round(v, 1) for v in b) for ch in checks if ch["sheet"] == s["short"] and ch["type"] == "Mây điều chỉnh chưa có điểm" for b in ch.get("boxes", [])}
        for r in rc:
            if r.get("covered"):
                c["mây có điểm phủ"] += 1
            elif tuple(round(v, 1) for v in r["box"]) in warned:
                c["mây chưa phủ, đã cảnh báo"] += 1
            else:
                bad.append((s["short"], "-", f"mây {[round(v) for v in r['box']]} không có điểm phủ và không có dòng cảnh báo"))
        on_mark = _near_set([p for m in mine for p in m["pts"]] + [(x * z, y * z) for x, y in tri])
        for p in nets:
            hit = [g for g in [*(p.get("geo_old") or []), *(p.get("geo_new") or [])] if on_mark(g)]
            if hit:
                bad.append((s["short"], p["id"], f"{len(hit)} nét của mây/tam giác điều chỉnh bị đếm là nét đổi"))
        for p in nets:
            tk = p.get("cloud_tk")
            if tk:
                cx, cy = (p["box"][0] + p["box"][2]) / 2, (p["box"][1] + p["box"][3]) / 2
                if not any(r["box"][0] <= cx <= r["box"][2] and r["box"][1] <= cy <= r["box"][3] for r in rc):
                    bad.append((s["short"], p["id"], "ghi 'trong mây điều chỉnh' nhưng tâm điểm không nằm trong mây nào của bản mới"))
                c["điểm trong mây"] += 1
    return {"c": c, "bad": bad, "det": det, "short": s["short"]}


def run_checks(job: Path, data: dict, pairs: dict, workers: int, pre: dict | None = None) -> tuple:
    """(đếm, lỗi, số tờ, dò theo tờ). `pre` = dò theo tờ của lượt trước để lượt cấy lỗi không đọc lại PDF."""
    S = [s for s in data["sheets"] if s["status"] not in ("moi", "bo") and not s.get("error")]
    tasks = [(str(job), s, pairs.get(s["key"]), data.get("checks", []), (pre or {}).get(s["short"])) for s in S]
    if workers <= 1:
        out = [one_sheet(t) for t in tasks]
    else:
        with ProcessPoolExecutor(workers) as ex:
            out = list(ex.map(one_sheet, tasks))
    return sum((o["c"] for o in out), Counter()), [b for o in out for b in o["bad"]], len(S), {o["short"]: o["det"] for o in out}


def inject(data: dict, which: int) -> dict:
    """Bản sao có một lỗi cấy. Trả None khi dữ liệu không có chỗ để cấy lỗi đó."""
    d = copy.deepcopy(data)
    nets = [p for s in d["sheets"] for p in s["points"] if p["type"] == "net"]
    moved = [p for p in nets if p.get("what") == "doi_cho"]
    cloudy = [s for s in d["sheets"] if (s.get("rev_clouds") or {}).get("new")]
    if which == 1 and nets:
        nets[0].pop("what", None)
    elif which == 2 and nets:
        nets[1 % len(nets)]["new_lines"] = ["Hình vẽ: thêm 10 nét (đứng, tổng 402 mm trên giấy)"]
        nets[1 % len(nets)]["old_lines"] = ["Hình vẽ: chưa có các nét mới"]
    elif which == 3 and moved:
        moved[0]["geo_new"] = [*moved[0]["geo_new"], [1.0, 1.0, 40.0, 1.0]]                 # thừa một nét thật: không còn là dời chỗ
    elif which == 4 and cloudy:
        cloudy[0]["rev_clouds"]["new"].pop()
    elif which == 5 and cloudy:
        r = cloudy[0]["rev_clouds"]["new"][0]
        r["covered"] = []
        d["checks"] = [ch for ch in d.get("checks", []) if not (ch["sheet"] == cloudy[0]["short"] and ch["type"] == "Mây điều chỉnh chưa có điểm")]
    elif which == 6 and moved:
        moved[0]["cloud"] = True
    elif which == 7 and nets:
        p = next((p for p in nets if p.get("where") or p.get("loc")), None)
        if p:
            p["where"], p["loc"] = "", ""
    else:
        return None
    return d


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True)
    ap.add_argument("--so-tien-trinh", type=int, default=2)
    ap.add_argument("--cay-loi", action="store_true")
    a = ap.parse_args()
    job = Path(a.job)
    data = json.loads((job / "kien-truc.json").read_text(encoding="utf-8"))
    pairs = {p["key"]: p for p in json.loads((job / "pairs.json").read_text(encoding="utf-8"))["pairs"]}
    c, bad, n, dets = run_checks(job, data, pairs, a.so_tien_trinh)
    print(f"{n} tờ · " + " · ".join(f"{k} {v}" for k, v in sorted(c.items())) + f" · hỏng {len(bad)}")
    for b in bad[:25]:
        print("  HỎNG", *b)
    red = bool(bad) or not n or not c["net"]
    if a.cay_loi:
        caught, total = 0, 0
        for k in range(1, 8):
            d = inject(data, k)
            if d is None:
                print(f"  cấy {k}: không có chỗ để cấy, bỏ qua")
                continue
            total += 1
            _, b2, _, _ = run_checks(job, d, pairs, 1, dets)
            new = len(b2) > len(bad)
            caught += new
            print(f"  cấy {k}: {'BẮT ĐƯỢC' if new else 'LỌT'} ({len(b2)} lỗi)")
        print(f"  lỗi cấy: bắt {caught}/{total}")
        red = red or caught != total
    print("KẾT QUẢ:", "ĐỎ" if red else "XANH")
    return int(red)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
