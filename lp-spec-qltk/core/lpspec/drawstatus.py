"""TÌNH TRẠNG BẢN VẼ theo loại căn và theo tầng: mỗi hệ đã vẽ đủ, một phần hay thiếu, ở từng đợt phát hành.

Đọc trên chính bản vẽ, không suy: có nét thuộc lớp CAD nào, có mã/cỡ nào ghi trong hình của căn.
    ACMV         tờ căn điển hình: 6.TYPICAL (đợt đầu) · M-221xx PDF bộ cũ · M-22101 DWG bộ mới
    Cấp thoát    dien_hinh.json đã dựng từ DWG (đợt đầu và bộ mới)
    Chữa cháy    mặt bằng R-101xx hai bộ: đầu phun trong từng căn (unitzones), đầu phun thêm / bớt / dời
    Điện         dien/<bộ>/<tờ>.json: thiết bị điện trong từng căn
Đầu ra: <job>/tinh_trang.json. Số đếm theo căn chỉ ghi khi hai bộ chia vùng căn khớp nhau; không khớp thì để trống.
"""
from __future__ import annotations

import json
import re
import shutil
import tempfile
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

from . import parallel
from pathlib import Path

import cv2
import numpy as np
import pymupdf

from . import engines
from . import unitzones as uz
from .config import Skip

FULL, PART, NONE, NOFIG = "du", "mot_phan", "thieu", "khong_co_hinh"
NAME_RX = r"HOTEL|STANDARD|CLUB|SUITE|DELUXE|DULUXE|KING"
FRAME = .89                                                  # phần tờ nằm bên trái khung tên
MOVED = 3.0                                                  # điểm: đầu phun dời quá mức này là dời chỗ (≈ 0,1 m ở 1/100)


def _page(path, i=0):
    page = pymupdf.open(path)[i]
    if page.rotation:
        page.remove_rotation()
    return page


def _texts(page) -> list:
    out = []
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            t = " ".join(s["text"] for s in ln["spans"]).strip()
            if t:
                out.append((t, tuple(ln["bbox"])))
    for a in page.annots() or []:                            # chữ SHX của AutoCAD nằm ở chú thích
        c = (a.info.get("content") or "").strip()
        if c:
            out.append((c, tuple(a.rect)))
    return out


def _grey(c) -> bool:
    return c is not None and .35 <= c[0] <= .75 and max(c) - min(c) < .05


def _mid(b):
    return (b[0] + b[2]) / 2, (b[1] + b[3]) / 2


def _inside(p, b, pad=0.0) -> bool:
    return b[0] - pad <= p[0] <= b[2] + pad and b[1] - pad <= p[1] <= b[3] + pad


# ------------------------------------------------------------------ ACMV: hình căn điển hình

def figures(page, texts=None, drawings=None) -> list:
    """[(khung hình, tên hình)] — khung = mảng nét kiến trúc (xám) liền nhau; tên = dòng chữ nằm ngay dưới hình."""
    texts, drawings = texts or _texts(page), drawings or page.get_cdrawings()
    lim = page.rect.width * FRAME
    m = np.zeros((int(page.rect.height) + 1, int(page.rect.width) + 1), np.uint8)
    for g in drawings:
        if g["rect"][2] > lim or not _grey(g.get("color") or g.get("fill")):
            continue
        for it in g["items"]:
            if it[0] == "l" and min(abs(it[1][0] - it[2][0]), abs(it[1][1] - it[2][1])) <= 60:
                cv2.line(m, tuple(int(v) for v in it[1]), tuple(int(v) for v in it[2]), 255, 1)
    n, _, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(m, np.ones((9, 9), np.uint8)))
    boxes = [tuple(int(v) for v in (s[0], s[1], s[0] + s[2], s[1] + s[3])) for s in st[1:] if s[2] > 400 and s[3] > 280]
    names = [t for t in texts if re.search(NAME_RX, t[0]) and t[1][0] < lim]
    out = []
    for b in boxes:
        near = [t for t in names if b[3] - 40 < t[1][1] < b[3] + 300 and b[0] - 60 < _mid(t[1])[0] < b[2] + 60]
        out.append((b, re.sub(r"%%U", "", min(near, key=lambda t: t[1][1])[0]).strip() if near else ""))
    return out


def code_of_name(name: str) -> str:
    """'CLUB DOUBLE - D3 - C' -> D3-C · 'SUITE KING - SK 01' -> SK1 · 'STANDARD KING - K-3`( DDA )' -> K3'."""
    s = name.upper().replace("`", "'").replace("(", " (")
    if "RITZ" in s or re.search(r"\bRC\b", s):
        return "RCS"
    s = re.sub(r"\((?!\s*MUR).*", "", s)
    s = re.sub(r"\(\s*MUR\s*\)", "MUR", s)
    m = re.search(r"\b(DDA|DD|DK|DS|SK|SD|PS|D|K)\s*-?\s*0?(\d?)\s*('?)\s*(-\s*C\b)?\s*(MUR)?\s*$", s)
    if not m:
        return ""
    return m[1] + m[2] + m[3] + ("-C" if m[4] else "") + ("(MUR)" if m[5] else "")


def hvac_facts(page, box, texts, drawings) -> dict:
    """Những gì CÓ trong một hình căn. Mỗi mục kèm số đo được để người xem truy lại."""
    lay = Counter()
    for g in drawings:
        c = g.get("color") or g.get("fill")
        if not _grey(c) and _inside(_mid(g["rect"]), box, 12):
            lay[uz.layer(g)] += 1
    ins = [t for t in texts if _inside(_mid(t[1]), box, 60)]
    words = [t[0] for t in ins]
    has = lambda rx: sum(v for k, v in lay.items() if re.search(rx, k))
    tags = sorted({w for w in words if re.match(r"(%%U)?FCU-", w)})
    sizes = sorted({m[0] for w in words for m in [re.search(r"\b\d{3}x\d{3}\b", w)] if m and "GRILLE" not in w.upper()})
    fans = sorted({w.replace("%%U", "") for w in words if re.match(r"(%%U)?TEF-", w)})
    ap = sum(1 for w in words if "P" in w and re.fullmatch(r"[AP ]+", w))      # mỗi ô nắp thăm có đúng một chữ P (chữ A, P có khi rời, có khi dính)
    grille = has(r"GRILLES")
    ex_duct = has(r"M-E-ARROWS_CENTRELINE|M-E-DUCT") if fans or has(r"M-E-ARROWS_CENTRELINE") else 0
    return {"fcu": {"st": FULL if tags else NONE, "tags": tags},
            "ong_cap_hoi": {"st": FULL if has(r"M-[SR]-DUCT") and sizes else PART if has(r"M-[SR]-DUCT") else NONE, "sizes": sizes},
            "gio_tuoi": {"st": FULL if has(r"M-O-DUCT") else NONE},
            "gio_thai": {"st": FULL if ex_duct and fans else PART if grille and has(r"M-E-DUCT") else NONE, "fans": fans},
            "nuoc_lanh": {"st": FULL if has(r"CHILLED") else NONE},
            "nuoc_ngung": {"st": FULL if has(r"CONDENSATE") else NONE},
            "nap_tham": {"st": PART if ap else NONE, "n": ap}}       # có ô A/P nhưng không tờ nào ghi cỡ nắp


def _hvac_sheet(a) -> list:
    path, i, label = a
    page = _page(path, i)
    tx, dr = _texts(page), page.get_cdrawings()
    figs, near = [(b, n) for b, n in figures(page, tx, dr) if n], defaultdict(list)
    for t, r in tx:                                          # chữ cỡ đứng ngoài khung hình tới ~140 pt: thuộc hình gần nhất
        x, y = _mid(r)
        d = [np.hypot(max(b[0] - x, x - b[2], 0), max(b[1] - y, y - b[3], 0)) for b, _ in figs]
        if d and min(d) < 140:
            near[int(np.argmin(d))].append(t)
    return [{"sheet": label, "path": str(path), "page": i, "box": list(b), "name": n, "facts": hvac_facts(page, b, tx, dr), "spec": _spec(near[j]),
             "tag_at": {t[0]: list(_mid(t[1])) for t in tx if t[0].startswith("FCU-") and _inside(_mid(t[1]), b, 60)}} for j, (b, n) in enumerate(figs)]


def _hvac_new(a) -> list:
    """Tờ DWG bộ mới không kèm nền kiến trúc và không in tên hình: gióng theo mã FCU với hình cùng tờ của bộ cũ."""
    path, label, olds = a
    page = _page(path)
    tx, dr = _texts(page), page.get_cdrawings()
    k = olds[0]["w"] / page.rect.width
    pair = lambda o: [(_mid(t[1])[0] - o["tag_at"][t[0]][0] / k, _mid(t[1])[1] - o["tag_at"][t[0]][1] / k) for t in tx if t[0] in o["tag_at"]]
    every = [v for o in olds for v in pair(o)]
    if not every:
        return []
    # một mã FCU có khi dùng cho hai hình trên cùng tờ: lấy độ lệch chung của cả tờ làm mốc, mỗi hình chọn nhãn gần mốc nhất
    base = max(every, key=lambda v: sum(np.hypot(v[0] - w[0], v[1] - w[1]) < 40 for w in every))
    out = []
    for o in olds:
        d = [v for v in pair(o) if np.hypot(v[0] - base[0], v[1] - base[1]) < 90]
        dx, dy = (float(np.median([v[i] for v in d])) for i in (0, 1)) if d else base
        b = [o["box"][0] / k + dx, o["box"][1] / k + dy, o["box"][2] / k + dx, o["box"][3] / k + dy]
        f = _scaled_facts(page, b, tx, dr, k)
        out.append({"sheet": label, "path": str(path), "page": 0, "box": [round(v, 1) for v in b], "name": o["name"], "facts": f, "n_tags": len(d)})
    return out


def _spec(words) -> dict:
    """Cỡ ghi trong hình: miệng gió (cổ), ống gió. Mỗi cỡ kèm số lần ghi."""
    s = " ".join(words).replace("%%U", "").upper()
    return {"mieng": dict(sorted(Counter(re.sub(r"\s", "", m) for m in re.findall(r"(\d{3,4}\s*X\s*\d{3})\s*MM\s+NECK", s)).items())),
            "ong": dict(sorted(Counter(re.sub(r"\s", "", m) for w in words if not re.search("NECK|FACE|SLOT|GRILLE", w.upper()) for m in re.findall(r"(?<![\dX])\d{3,4}\s*X\s*\d{3}(?!\d)", w.upper())).items())),
            "fcu": dict(sorted(Counter(m for w in words for m in re.findall(r"FCU-[\w.-]+", w)).items()))}


def _spec_dwg(a) -> list:
    """[(tên hình, cỡ)] đọc thẳng chữ trong DWG theo từng khung nhìn: bản dựng PDF chỉ in dòng đầu của chữ MULTILEADER."""
    dwg, layout, figs, w, h = a
    ents = engines._maiyulao(["query", str(dwg), "--layout", layout, "--type", "TEXT,MTEXT,MULTILEADER,ATTRIB", "--limit", "0"]).get("entities", [])
    k, views = w / 841.0, defaultdict(list)
    for e in ents:
        if ":VP" in e["space"] and (e.get("text") or "").strip():
            x, y = _mid(e["bbox"])
            views[e["space"]].append((x * k, h - y * k, e["text"].replace("\n", " ")))
    out = {}
    for ts in views.values():
        hit = Counter(i for x, y, _ in ts for i, f in enumerate(figs) if _inside((x, y), f["box"], 12))
        if hit:
            out.setdefault(hit.most_common(1)[0][0], []).extend(t for *_, t in ts)
    return [(figs[i]["name"], _spec(t)) for i, t in out.items()]


def _scaled_facts(page, box, tx, dr, k):
    s = lambda b: tuple(v * k for v in b)
    return hvac_facts(page, s(box), [(t, s(b)) for t, b in tx], [{**g, "rect": s(g["rect"])} for g in dr])


# ------------------------------------------------------------------ cấp thoát nước: hình căn trên tờ dựng từ DWG

PIPES = {"cap_nuoc": r"HWATR|CWATR|-PW-", "thoat_nuoc": r"DRAIN|VENT"}


def _water_sheet(a) -> list:
    """Khung của từng hình cấp / thoát. Tên hình đứng ngay dưới hình: mỗi nét ống thuộc tên ở hàng ngay dưới nó và gần nó nhất theo chiều ngang."""
    path, label, want = a
    page = _page(path)
    tx, key = _texts(page), lambda t: re.sub(r"\W", "", t).upper()
    pipes = []
    for g in page.get_cdrawings():
        kind = next((k for k, rx in PIPES.items() if re.search(rx, uz.layer(g))), "")
        if kind and g["rect"][0] >= 0 and 0 <= g["rect"][1] and g["rect"][3] < page.rect.height and g["rect"][2] < page.rect.width * .88 and g["rect"][2] - g["rect"][0] < 400:
            pipes.append((g["rect"], kind))
    heads = []
    for name in {key(r["name"]) for r in want if r["name"]}:                  # tên đứng riêng một dòng, hoặc nằm cuối dòng "… LAYOUT <tên>"
        heads += [(name, *_mid(b)) for t, b in tx if key(t) == name or ("LAYOUT" in t and key(t).endswith("LAYOUT" + name))]
    cell = defaultdict(list)
    for r, k in pipes:
        x, y = _mid(r)
        under = [h for h in heads if h[2] > y]
        if under:
            row = min(h[2] for h in under)
            cell[min((h for h in under if h[2] < row + 40), key=lambda h: abs(h[1] - x))].append((r, k))
    out, used = [], set()
    for h, rs in sorted(cell.items(), key=lambda c: (c[0][2], c[0][1])):
        # hình thoát nước chỉ có vài ký hiệu trục cấp; hình cấp nước còn kèm ký hiệu trục thoát nên không so đa số
        kind = "cap_nuoc" if sum(k == "cap_nuoc" for _, k in rs) > .25 * len(rs) else "thoat_nuoc"
        room = next((i for i, r in enumerate(want) if i not in used and key(r["name"]) == h[0] and r["kind"] == kind), None)
        if room is None:
            continue
        used.add(room)
        m = np.zeros((int(page.rect.height) + 2, int(page.rect.width) + 2), np.uint8)
        for r, _ in rs:
            cv2.rectangle(m, (int(r[0]), int(r[1])), (int(r[2]) + 1, int(r[3]) + 1), 255, -1)
        _, lab, _, _ = cv2.connectedComponentsWithStats(cv2.dilate(m, np.ones((21, 21), np.uint8)))
        part = Counter(int(lab[int(_mid(r)[1]), int(_mid(r)[0])]) for r, _ in rs)
        rs = [r for r, _ in rs if part[int(lab[int(_mid(r)[1]), int(_mid(r)[0])])] >= .08 * len(rs)]        # bỏ cụm nét lẻ nằm ngoài hình
        w = want[room]
        out.append({"sheet": label, "path": str(path), "page": 0, "box": [round(f(r[n] for r in rs), 1) for n, f in enumerate((min, min, max, max))], "name": w["name"],
                    "codes": w["codes"], "kind": kind, "n_labels": w["n_labels"], "systems": w.get("systems", {}), "other": w.get("other", {})})
    return out


# ------------------------------------------------------------------ mặt bằng chữa cháy và điện

def _fire(a) -> dict:
    path, side, key = a
    page = _page(path)
    dr = page.get_cdrawings()
    sc = uz.schedule(page)
    heads = [h for h in uz.sprinklers(page, dr, page.rect.width * FRAME) if not _in_schedule(h, page)]
    pts = uz.seeds(page, dr)
    lab, ids = uz.zones(page, pts, dr)
    unit, common, lost = uz.count_units(heads, lab, ids)
    area = {no: int((lab == i).sum()) for no, i in ids.items()}
    return {"key": key, "side": side, "heads": [[round(x, 1), round(y, 1), k] for x, y, k in heads], "unit": {k: dict(v) for k, v in unit.items()}, "area": area,
            "common": dict(common), "lost": dict(lost), "schedule": {k: sc[k] for k in ("xuong", "len") if k in sc}}


def _in_schedule(h, page) -> bool:
    """Hình mẫu trong bảng thống kê: cùng hàng với chữ 'ĐẦU PHUN HƯỚNG …' và nằm bên trái nó."""
    for r in page.search_for("PHUN HƯỚNG"):
        if abs((r.y0 + r.y1) / 2 - h[1]) < 14 and 0 < r.x0 - h[0] < 90:
            return True
        if abs((r.x0 + r.x1) / 2 - h[0]) < 14 and 0 < abs(r.y0 - h[1]) < 140:      # tờ xoay ngang
            return True
    return False


def head_changes(old: list, new: list) -> dict:
    """Ghép đầu phun hai bộ theo vị trí (cùng khung nhìn). -> {"giu", "them": [...], "bot": [...], "dich": (dx, dy) của cả tờ}."""
    if not old or not new:
        return {"giu": 0, "them": new, "bot": old, "dich": [0, 0]}
    a, b = np.array([h[:2] for h in old]), np.array([h[:2] for h in new])
    d = b[:, None] - a[None]                                 # độ lệch chung của khung nhìn: véc-tơ được nhiều cặp bầu nhất
    votes = Counter(map(tuple, np.round(d.reshape(-1, 2)).astype(int)))
    best = max(votes, key=lambda v: (sum(votes.get((v[0] + i, v[1] + j), 0) for i in (-1, 0, 1) for j in (-1, 0, 1)), -abs(v[0]) - abs(v[1])))
    free, keep, them = set(range(len(old))), 0, []
    for h in new:
        c = [(np.hypot(h[0] - old[i][0] - best[0], h[1] - old[i][1] - best[1]), i) for i in free if old[i][2] == h[2]]
        if c and min(c)[0] <= MOVED:
            free.discard(min(c)[1])
            keep += 1
        else:
            them.append(h)
    return {"giu": keep, "them": them, "bot": [old[i] for i in sorted(free)], "dich": [int(v) for v in best]}


def _power(a) -> dict:
    path, side, key, devices = a
    page = _page(path)
    dr = page.get_cdrawings()
    lab, ids = uz.zones(page, uz.seeds(page, dr), dr)
    pts, tx = [(*_mid(d["box"]), d["kind"]) for d in devices], _texts(page)
    unit, common, _ = uz.count_units(pts, lab, ids)
    return {"key": key, "side": side, "unit": {k: dict(v) for k, v in unit.items()}, "area": {no: int((lab == i).sum()) for no, i in ids.items()},
            "total": dict(Counter(p[2] for p in pts)), "common": dict(common),
            "hdb": dict(sorted(Counter(m[0] for t, b in tx if b[0] < page.rect.width * FRAME for m in [re.search(r"(?<![\w-])HDB-[\w.']+-[\w.']+", t)] if m).items())),      # nhãn tủ điện của từng căn
            "tray": dict(sorted(Counter(re.sub(r"\s+", " ", t) for t, b in tx if b[0] < page.rect.width * FRAME and re.search(r"CABLE (TRAY|TRUNKING|LADDER)|BUSDUCT AL", t)).items())),
            "pending": sum(1 for t, _ in tx if re.search(r"TO BE UPDATED|UPDATED LATER", t))}


def _load(p, default=None):
    return json.loads(Path(p).read_text(encoding="utf-8")) if Path(p).is_file() else default


def _floors(levels: str) -> list:
    m = re.fullmatch(r"\s*(\d+)(?:\s*-\s*(\d+))?\s*", levels or "")
    return [str(f) for f in range(int(m[1]), int(m[2] or m[1]) + 1)] if m else []


def _agree(o, n, no) -> bool:                                # hai bộ cùng kiến trúc: vùng căn phải bằng nhau, lệch là một bên loang sai
    a, b = (o or {}).get("area", {}).get(no), (n or {}).get("area", {}).get(no)
    return bool(a and b and abs(a - b) <= .12 * max(a, b))


def run(job_dir, first_typical: str = "", workers: int = 5) -> dict:
    job = Path(job_dir)
    meta, pairs, lc = _load(job / "job.json"), _load(job / "pairs.json"), _load(job / "loai_can_goc.json")
    if not pairs:
        raise Skip("chưa so sánh tờ nào, chạy lệnh chay trước")
    pairs = pairs if isinstance(pairs, list) else pairs["pairs"]
    old, new = Path(meta["old"]), Path(meta["new"])
    first = Path(first_typical) if first_typical else next(iter(sorted(old.parent.glob("*TYPICAL*.pdf"))), None)

    if not first and not any(re.match(r"M-2210\d-ZNA|R-101\d\d-ZNA|E-10[12]\d\d-ZNA", p["key"]) for p in pairs):
        raise Skip("hồ sơ không có tệp căn điển hình (*TYPICAL*.pdf) hay bộ tờ M-2210x, R-101xx, E-10xxx mà bước này đọc")

    # ---- ACMV
    tasks = [(first, i, f"6.TYPICAL trang {i + 1}") for i in range(len(pymupdf.open(first)))] if first else []
    mids = sorted((old / p["old"]["rel"]) for p in pairs if p.get("old") and re.match(r"M-2210\d-ZNA", p["key"]))
    tasks += [(p, 0, p.stem) for p in mids]
    dwg = next(iter(job.glob("dwg/PRJ-M-22101-ZN-A*")), None)
    with parallel.pool(workers) as ex:
        res = list(ex.map(_hvac_sheet, tasks))
        n0 = len(tasks) - len(mids)
        fig0, fig1 = [f for r in res[:n0] for f in r], [f for r in res[n0:] for f in r]
        nt = [(dwg / f"to-{i + 1}.pdf", f"M-2210{i + 1} (DWG)", [{**f, "w": 2384.0} for f in r]) for i, r in enumerate(res[n0:]) if r and dwg and (dwg / f"to-{i + 1}.pdf").is_file()]
        fig2 = [f for r in ex.map(_hvac_new, nt) for f in r]
        src = next(iter(new.rglob("PRJ-M-22101-ZN-A*FCU*.dwg")), None) or next(iter(new.parent.rglob("PRJ-M-22101-ZN-A*FCU*.dwg")), None)
        if src and fig2:
            with tempfile.TemporaryDirectory() as td:        # tên ASCII: công cụ ngoài hay vấp đường dẫn có dấu
                tmp = Path(td) / "nguon.dwg"
                shutil.copyfile(src, tmp)
                lays = engines.dwg_layouts(tmp).get("layouts", [])
                sheets = [[f for f in fig2 if f["path"].endswith(f"to-{i + 1}.pdf")] for i in range(len(lays))]
                size = pymupdf.open(fig2[0]["path"])[0].rect
                for fs, got in zip(sheets, ex.map(_spec_dwg, [(tmp, l, fs, size.width, size.height) for l, fs in zip(lays, sheets)])):
                    for f in fs:
                        f["spec"] = dict(got).get(f["name"])

        wt = []
        for j in sorted(job.glob("dwg/*P-23103*/dien_hinh.json")):
            for i, sh in enumerate(_load(j)["sheets"]):
                if sh["rooms"] and (j.parent / f"to-{i + 1}.pdf").is_file():
                    wt.append((j.parent / f"to-{i + 1}.pdf", sh.get("layout") or sh["number"], sh["rooms"]))
        water = [f for r in ex.map(_water_sheet, wt) for f in r]

        # ---- mặt bằng
        fire, power, scope = [], [], []
        for p in pairs:
            if re.match(r"R-101\d\d-ZNA$", p["key"]) and _floors(p.get("levels")):
                fire += [((old if s == "old" else new) / p[s]["rel"], s, p["key"]) for s in ("old", "new") if p.get(s)]
            if re.match(r"E-10[12]\d\d-ZNA$", p["key"]) and _floors(p.get("levels")):
                kinds = {g["id"]: g["kind"] for g in _load(job / "dien.json", {}).get("catalog", [])}
                for s in ("old", "new"):
                    d = _load(job / "dien" / s / f"{p['key']}.json")
                    if p.get(s) and d:
                        power.append(((old if s == "old" else new) / p[s]["rel"], s, p["key"], [{"box": x["box"], "kind": kinds.get(x["g"], "?")} for x in d["devices"]]))
            if re.match(r"[MPRE]-\d{5}(\.\d)?-ZNA", p["key"]):
                scope.append({"key": p["key"], "levels": p.get("levels", ""), "status": p["status"], "group": p.get("group", ""), "title": (p.get("new") or p.get("old") or {}).get("title", ""),
                              "old": bool(p.get("old")), "new": bool(p.get("new")),
                              "regions": [{"box": r["box"], "type": r["type"]} for r in ((p.get("diff") or {}).get("raster") or {}).get("regions", [])]})
        F, P = list(ex.map(_fire, fire)), list(ex.map(_power, power))

    by = lambda rows: {(r["key"], r["side"]): r for r in rows}
    F, P = by(F), by(P)
    level = {p["key"]: _floors(p.get("levels")) for p in pairs}
    out_fire = []
    for key in sorted({k for k, _ in F}):
        o, n = F.get((key, "old")), F.get((key, "new"))
        ch = head_changes(o["heads"] if o else [], n["heads"] if n else [])
        out_fire.append({"key": key, "floors": level[key], "old": o and _short(o), "new": n and _short(n), "change": ch,
                         "unit": {no: [o["unit"][no], n["unit"][no]] for no in sorted(set((o or {}).get("unit", {})) & set((n or {}).get("unit", {}))) if _agree(o, n, no)}})
    out_power = []
    for key in sorted({k for k, _ in P}):
        o, n = P.get((key, "old")), P.get((key, "new"))
        one = n or o
        out_power.append({"key": key, "floors": level[key], "old": o and _short(o), "new": n and _short(n),
                          "unit": {no: [o["unit"].get(no) if o else None, n["unit"].get(no) if n else None] for no in sorted(one["unit"]) if (not o or not n or _agree(o, n, no))}})
    out = {"schema": 1, "releases": ["13/11/2025", "30/7/2026", "30/11/2026"], "hvac": {"dau": fig0, "cu": fig1, "moi": fig2}, "water": water, "fire": out_fire, "power": out_power, "sheets": scope,
           "pending_typical": lc.get("pending_sheets", [])}
    (job / "tinh_trang.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"file": "tinh_trang.json", "hvac": [len(fig0), len(fig1), len(fig2)], "water": len(water), "fire": len(out_fire), "power": len(out_power)}


def _short(r: dict) -> dict:
    return {k: v for k, v in r.items() if k not in ("unit", "area", "side", "key")}
