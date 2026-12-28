# -*- coding: utf-8 -*-
"""CỔNG SO SÁNH KIẾN TRÚC — cấy thay đổi có đáp án vào bản vẽ thật rồi chấm bước `kien-truc`.

Mỗi tờ của bộ mới làm hai bản: giữ nguyên, và bản đã sửa vài chỗ. Chữ để sửa chọn ngẫu nhiên (hạt giống cố định) từ PDF thô, KHÔNG qua bộ nhận vật của lõi.
Chấm bốn điều: có mây ở đúng chỗ · mô tả nêu đúng chữ cũ và chữ mới · điểm thừa (mây ở chỗ không sửa) · tờ không sửa gì phải ra 0 điểm.
  python cong/gauntlet_so_sanh.py --job <thư mục job> --ra <thư mục tạm> [--so-tien-trinh 8] [--moi-tren-to 9] [--to 0151,0403] [--hat 7] [--kho 0.5,0.5]
"""
import argparse
import json
import random
import re
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core"))

KINDS = ("sua_chu", "sua_so", "bo_chu", "them_chu", "doi_cho", "net_dai", "net_ngan")
NAME = {"sua_chu": "Sửa chữ", "sua_so": "Sửa số, mã", "bo_chu": "Bỏ chữ", "them_chu": "Thêm chữ", "doi_cho": "Dời chữ 50–90 pt", "net_dai": "Thêm hoặc bỏ nét ≥ 60 pt", "net_ngan": "Thêm hoặc bỏ nét 16–40 pt"}
key = lambda s: re.sub(r"\W+", "", s).upper()
hit = lambda a, b, pad: a[0] - pad < b[2] and b[0] - pad < a[2] and a[1] - pad < b[3] and b[1] - pad < a[3]


def new_text(t: str, rnd) -> str:
    if re.search(r"\d", t):
        i = rnd.choice([m.start() for m in re.finditer(r"\d", t)])
        return t[:i] + str((int(t[i]) + rnd.choice((1, 2, 3, 6, 7))) % 10) + t[i + 1:]
    w = t.split()
    k = max(range(len(w)), key=lambda i: len(w[i]))
    w[k] = rnd.choice([x for x in ("ALUMIN", "GRANITE", "COMPOSITE") if x != w[k]])
    return " ".join(w)


def make(task: tuple) -> dict:
    """Một tờ: chọn chỗ, sửa, lưu hai tệp. Trả đáp án [{kind, old, new, at_old, at_new}] theo chiều cũ -> mới."""
    import pymupdf
    from lpspec import extract
    path, no, out, per, seed, strip, still = task
    rnd = random.Random(f"{seed}-{no}")
    with pymupdf.open(path) as d:
        d[0].remove_rotation()
        d.save(Path(out) / f"{no}-goc.pdf", garbage=0, deflate=True)
    base = Path(out) / f"{no}-goc.pdf"
    doc = pymupdf.open(base)
    pg = doc[0]
    W, H = pg.rect.width, pg.rect.height
    items = [(it[0].strip(), it[1:5]) for it in extract.read_page(pg)["items"] if it[5] in "ts" and it[0].strip()]
    inside = [(t, b) for t, b in items if (b[0] + b[2]) / 2 < strip - 10 and b[0] > 45 and b[1] > 45 and b[3] < H - 45]
    free = [(t, b) for t, b in inside if len(key(t)) >= 2 and 4 < min(b[2] - b[0], b[3] - b[1]) < 30 and not any(q is not b and hit(b, q, 0.6) for _, q in items)]
    rnd.shuffle(free)
    truth, busy = [], []
    clear = lambda b, pad=70: not any(hit(b, q, pad) for q in busy)
    arial = pymupdf.Font(fontfile="C:/Windows/Fonts/arial.ttf")
    writes, wipes, lines = [], [], []

    def take(rule):
        return next((free.pop(i) for i, (t, b) in enumerate(free) if rule(t, b) and clear(b)), None)

    def put(t, b):
        writes.append((t, b))
    kinds = [] if still else [KINDS[(i + rnd.randrange(7)) % 7] for i in range(per)]
    for kind in kinds:
        if kind == "sua_chu":
            f = take(lambda t, b: not re.search(r"\d", t) and len(key(t)) >= 4)
        elif kind == "sua_so":
            f = take(lambda t, b: re.search(r"\d", t))
        elif kind in ("bo_chu", "doi_cho"):
            f = take(lambda t, b: len(key(t)) >= 3)
        else:
            f = ("", None)
        if not f:
            continue
        t, b = f
        if kind in ("sua_chu", "sua_so"):
            v = new_text(t, rnd)
            wipes.append(b); put(v, b); busy.append(b)
            truth.append({"kind": kind, "old": t, "new": v, "at": [b]})
        elif kind == "bo_chu":
            wipes.append(b); busy.append(b)
            truth.append({"kind": kind, "old": t, "new": "", "at": [b]})
        else:                                                          # cần một chỗ trống
            for _ in range(300):
                L = rnd.uniform(60, 130) if kind == "net_dai" else rnd.uniform(16, 40)
                if kind == "doi_cho":
                    dx, dy = rnd.choice(((1, 0), (-1, 0), (0, 1), (0, -1)))
                    s = rnd.uniform(50, 90)
                    q = [b[0] + dx * s, b[1] + dy * s, b[2] + dx * s, b[3] + dy * s]
                else:
                    x, y = rnd.uniform(60, strip - 200), rnd.uniform(60, H - 120)
                    up = rnd.random() < 0.5
                    q = [x, y, x + 85, y + 9] if kind == "them_chu" else [x, y, x + (0 if up else L), y + (L if up else 0)]
                if q[0] > 45 and q[1] > 45 and q[2] < strip - 45 and q[3] < H - 45 and not any(hit(q, c, 3) for _, c in items) and (kind == "doi_cho" or clear(q)):
                    break
            else:
                continue
            if kind == "doi_cho":
                wipes.append(b); put(t, q); busy += [b, q]
                truth.append({"kind": kind, "old": t, "new": t, "at": [b, q]})
            elif kind == "them_chu":
                v = rnd.choice(("XEM CHI TIẾT", "LAN CAN KÍNH", "HỐ THU NƯỚC", "TƯỜNG GẠCH")) + f" {rnd.randrange(10, 99)}"
                q[2] = q[0] + arial.text_length(v, 7)
                put(v, q); busy.append(q)
                truth.append({"kind": kind, "old": "", "new": v, "at": [q]})
            else:
                lines.append(q); busy.append(q)
                truth.append({"kind": kind, "old": "", "new": "", "at": [q]})
    # nét cấy phải là thứ mắt thấy được: chỗ đã kín mực thì không tính
    if lines:
        import numpy as np
        pm = pg.get_pixmap(matrix=pymupdf.Matrix(2, 2), colorspace=pymupdf.csGRAY, annots=False)
        a = np.frombuffer(pm.samples, np.uint8).reshape(pm.h, pm.w)
        ok = [q for q in lines if (a[int(q[1] * 2) - 8:int(q[3] * 2) + 9, int(q[0] * 2) - 8:int(q[2] * 2) + 9] < 250).mean() < 0.04]
        truth = [t for t in truth if not t["kind"].startswith("net") or t["at"][0] in ok]
        lines = ok
    for b in wipes:
        c = 0.18 * min(b[2] - b[0], b[3] - b[1])
        pg.add_redact_annot(pymupdf.Rect(b[0] + c, b[1] + c, b[2] - c, b[3] - c), fill=False, cross_out=False)
    if wipes:
        pg.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE, text=pymupdf.PDF_REDACT_TEXT_REMOVE)
    if not pg.is_wrapped:
        pg.wrap_contents()
    for t, b in writes:
        up = b[3] - b[1] > 1.4 * (b[2] - b[0]) and len(t) > 1
        n, th = (b[3] - b[1], b[2] - b[0]) if up else (b[2] - b[0], b[3] - b[1])
        fs = min(th * 0.8, n / max(arial.text_length(t, 1), 0.1))
        pg.insert_text((b[2] - 0.22 * th, b[3]) if up else (b[0], b[3] - 0.22 * th), t, fontname="gau", fontfile="C:/Windows/Fonts/arial.ttf", fontsize=fs, rotate=90 if up else 0)
    for q in lines:
        pg.draw_line(q[:2], q[2:], color=(0, 0, 0), width=0.7)
    f2 = Path(out) / f"{no}-sua.pdf"
    doc.save(f2, garbage=0, deflate=True)
    got = [(it[0].strip(), it[1:5]) for it in extract.read_page(pymupdf.open(f2)[0])["items"] if it[0].strip()]
    a, b = Counter(key(t) for t, _ in items), Counter(key(t) for t, _ in got)
    want = Counter(a)
    for t in truth:
        want[key(t["old"])] -= 1
        want[key(t["new"])] += 1
    lost = sum(((+want) - b).values()) + sum((b - (+want)).values())      # PyMuPDF tách, ghép chữ khác đi khi sửa: chỗ đó có thật trong tệp nên ghi ra để biết
    if rnd.random() < 0.5:                                             # nửa số tờ: bản đã sửa đứng ở phía CŨ, để thêm nét thành bỏ nét
        for t in truth:
            t["old"], t["new"], t["at"] = t["new"], t["old"], t["at"][::-1]
        return {"no": no, "old": str(f2), "new": str(base), "truth": truth, "lost": lost, "strip": strip}
    return {"no": no, "old": str(base), "new": str(f2), "truth": truth, "lost": lost, "strip": strip}


def resize(path: str, f: float) -> str:
    """Cùng tờ in ở khổ khác: 0.5 = A1 in ra A3, 1.414 = A1 phóng lên A0."""
    import pymupdf
    to = Path(path).with_name(f"{Path(path).stem}-x{f}.pdf")
    with pymupdf.open(path) as src, pymupdf.open() as out:
        r = src[0].rect
        out.new_page(width=r.width * f, height=r.height * f).show_pdf_page(pymupdf.Rect(0, 0, r.width * f, r.height * f), src, 0)
        out.save(to, garbage=0, deflate=True)
    return str(to)


def judge(task: tuple) -> dict:
    from lpspec import arch, extract
    m, job, title, f = task
    m = {**m, **{s: resize(m[s], q) for s, q in zip(("old", "new"), f) if q != 1}}
    sha = {}
    for s in ("old", "new"):
        sha[s] = extract.sha256_of(Path(m[s]))
    arch.use_job(Path(job))
    for s in sha:
        extract.read_pdf(Path(m[s]), sha=sha[s])
    arch.draw = lambda *a, **k: ""
    row = lambda s: {"rel": m[s], "sha256": sha[s], "strip_x0": m["strip"] * f[s == "new"], "rev": "1", "issue_date": "", "file": Path(m[s]).name}
    r = arch._one(job, {"old": "", "new": ""}, {"key": "GAUNTLET-" + m["no"], "title": title, "status": "co_thay_doi", "old": row("old"), "new": row("new")})
    q = f[1] * r.get("zoom", [1, 1])[1]                                # đáp án đo ở khổ gốc, điểm đo ở khổ đã quy chuẩn
    m["truth"] = [{**t, "at": [[v * q for v in b] for b in t["at"]]} for t in m["truth"]]
    pts = [(p["box"], p["box_old"], p["old_lines"], p["new_lines"], "mây") for p in r["points"]]
    pts += [(q["box"], q.get("box_old", q["box"]), [q["old"]], [q["new"]], q.get("cloud") and "mây" or "Excel") for q in r.get("small_items", []) if q.get("box")]
    used, res = set(), []
    for t in m["truth"]:
        near = [i for i, p in enumerate(pts) if any(hit(p[k], q, 14) for q in t["at"] for k in (0, 1))]
        used |= set(near)
        O, N = key(" ".join(x for i in near for x in pts[i][2])), key(" ".join(x for i in near for x in pts[i][3]))
        how = "mây" if any(pts[i][4] == "mây" for i in near) else "Excel" if near else "sót"
        said = bool(near) and (t["kind"].startswith("net") or key(t["old"]) in O and (key(t["new"]) in N or t["kind"] == "doi_cho"))
        res.append({**t, "no": m["no"], "how": how, "said": said, "lines": [x for i in near for x in pts[i][2] + pts[i][3]][:6]})
    extra = [{"no": m["no"], "box": [round(v) for v in p[0]], "old": p[2], "new": p[3], "how": p[4]} for i, p in enumerate(pts) if i not in used]
    return {"no": m["no"], "error": r["error"], "res": res, "extra": extra, "n_truth": len(m["truth"]), "lost": m["lost"], "seconds": r["seconds"]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True); ap.add_argument("--ra", required=True); ap.add_argument("--so-tien-trinh", type=int, default=8)
    ap.add_argument("--moi-tren-to", type=int, default=9); ap.add_argument("--to", default=""); ap.add_argument("--hat", type=int, default=7); ap.add_argument("--dung-lai", action="store_true"); ap.add_argument("--kho", default="1,1", help="tỉ lệ in của bản cũ, bản mới")
    a = ap.parse_args()
    t0, out = time.perf_counter(), Path(a.ra)
    out.mkdir(parents=True, exist_ok=True)
    job = json.loads((Path(a.job) / "job.json").read_text(encoding="utf-8"))
    pairs = [p for p in json.loads((Path(a.job) / "pairs.json").read_text(encoding="utf-8"))["pairs"] if p["new"] and p["group"] in ("Kiến trúc", "Khác")]
    no = lambda p: p["key"].rsplit("-", 1)[-1]
    want = set(filter(None, a.to.split(",")))
    pairs = [p for p in pairs if not want or no(p) in want]
    tasks = [(str(Path(job["new"]) / p["new"]["rel"]), no(p), str(out), a.moi_tren_to, a.hat, p["new"].get("strip_x0") or 1e9, i % 9 == 4 and not want) for i, p in enumerate(pairs)]
    title = {no(p): p["title"] for p in pairs}
    with ProcessPoolExecutor(a.so_tien_trinh) as ex:
        f = out / "dap-an.json"
        made = json.loads(f.read_text(encoding="utf-8")) if a.dung_lai and f.is_file() else list(ex.map(make, tasks))
        f.write_text(json.dumps(made, ensure_ascii=False), encoding="utf-8")
        t1 = time.perf_counter()
        got = list(ex.map(judge, [(m, str(out), title[m["no"]], tuple(map(float, a.kho.split(",")))) for m in made if m["no"] in title]))
    (out / "ket-qua.json").write_text(json.dumps(got, ensure_ascii=False, indent=1), encoding="utf-8")
    by = defaultdict(list)
    for g in got:
        for r in g["res"]:
            by[r["kind"]].append(r)
    print(f"{len(got)} tờ · {sum(g['n_truth'] for g in got)} chỗ cấy · cấy {t1 - t0:.0f} s, so {time.perf_counter() - t1:.0f} s ({sum(g['seconds'] for g in got):.0f} giây-lõi) · lệch chữ do cấy {sum(g['lost'] for g in got)}")
    print(f"{'Loại':28}{'cấy':>5}{'có mây':>8}{'chỉ Excel':>11}{'sót':>5}{'mô tả đúng':>12}")
    every = [r for v in by.values() for r in v]
    for k in (*KINDS, ""):
        v = by[k] if k else every
        c = Counter(r["how"] for r in v)
        if v:
            print(f"{NAME.get(k, 'TỔNG'):28}{len(v):5}{c['mây']:8}{c['Excel']:11}{c['sót']:5}{sum(r['said'] for r in v):9} ({100 * sum(r['said'] for r in v) / len(v):.0f}%)")
    extra, still = [e for g in got for e in g["extra"]], [g for g in got if not g["n_truth"]]
    print(f"Điểm thừa: {sum(e['how'] == 'mây' for e in extra)} có mây, {sum(e['how'] != 'mây' for e in extra)} chỉ Excel · tờ không sửa: {len(still)}, ra điểm ở {sum(bool(g['extra']) for g in still)} tờ · lỗi {[g['error'] for g in got if g['error']]}")
    n = max(len(every), 1)
    ok = sum(r["how"] == "mây" for r in every) >= 0.98 * n and sum(r["said"] for r in every) >= 0.97 * n and len(extra) <= 0.02 * n and not any(g["error"] for g in got)
    print("KẾT QUẢ:", "XANH" if ok else "ĐỎ", "(ngưỡng: mây 98 %, mô tả 97 %, thừa 2 %, 0 lỗi)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
