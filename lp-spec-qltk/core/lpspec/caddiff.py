# -*- coding: utf-8 -*-
"""So CAD hai bộ phát hành: .dwg / .dxf trong thư mục cũ | mới, bước `cad`.

  quét tệp -> ghép cặp theo số bản vẽ -> so từng không gian (Model, từng layout cùng tên) -> cad.json · cad/<khoá>.pdf · so-sanh-cad.html

Ai làm gì: maiyulao-cad (gọi qua tiến trình con) đọc DWG / DXF, so thực thể và vẽ PDF khoanh chỗ đổi. Mô-đun này chỉ quét, ghép cặp,
so danh sách chữ và quyết định khi nào kết quả so thực thể KHÔNG dùng được:
  · hai tệp gần như không còn thực thể nào chung (đơn vị thiết kế vẽ lại hoặc tách tờ) -> verdict "ve_lai", chỉ báo thay đổi chữ;
  · tệp tham chiếu ngoài (xref) chỉ so theo nội dung tệp, vì cùng một xref nằm dưới nhiều bản vẽ.
Công cụ liệt kê tối đa 500 thay đổi mỗi không gian; tổng số là số thật, danh sách bị cắt thì có cờ `truncated`.
"""
from __future__ import annotations

import html
import json
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import pymupdf

from . import engines, ext_revision, fastpdf, markcloud, match, numbering, sheetname, vni
from .config import Skip, tokens
from .extract import sha256_of

EXTS = (".dwg", ".dxf")
XREF_DIR = re.compile(r"(^|[\\/])(x[-_ ]?refs?|bind|reference)([\\/]|$)", re.I)
TEXT_TYPES = "TEXT,MTEXT,MULTILEADER,ATTRIB,DIMENSION"
REDRAWN_PCT = 10.0            # dưới 10 % thực thể giữ nguyên = tệp vẽ lại. Ca PRJ P-23103 -> P-23103.1: 0 %; tệp sửa tại chỗ thường > 90 %
STATUS = {"co_thay_doi": "Có thay đổi", "khong_doi_noi_dung": "Nội dung không đổi", "khong_doi": "Trùng tệp", "ve_lai": "Vẽ lại, chỉ so được chữ",
          "tach_to": "Tách tờ, chỉ so được chữ", "moi": "Tệp mới", "bo": "Bị bỏ", "loi": "Không đọc được"}
_MT = re.compile(r"\\[A-Za-z][^;\\{}]{0,40};|[{}]|\\[LlOoKkNX~]")
_WS = re.compile(r"\s+")


def cad_files(root: Path) -> list:
    root = Path(root)
    return sorted(p.relative_to(root) for p in root.rglob("*") if p.suffix.lower() in EXTS and p.is_file() and not p.name.startswith("~$"))


def _keys(old: list, new: list, profile: dict) -> tuple:
    """Khoá ghép cặp cho hai danh sách tệp. Đúng mẫu số hiệu của hồ sơ thì dùng mẫu đó, không thì suy quy tắc như bên PDF."""
    if (profile.get("numbering") or {}).get("mode") != "auto":
        def key(p):                                          # tên CAD hay viết thêm chữ sau số: "PRJ-M-10107-ZNA-A-HOTEL AREA"
            s, seen = sheetname.parse_filename(p.stem), sheetname.find_all(p.stem)
            return s.key if s.ok or len(seen) != 1 else seen[0]
        return [key(p) for p in old], [key(p) for p in new], "mẫu số hiệu của hồ sơ dự án"
    a, b = ([(numbering.split_rev(p.stem)[0], "") for p in x] for x in (old, new))
    pick = numbering.infer(a, b)
    return numbering._keys(a, pick["rule"]), numbering._keys(b, pick["rule"]), numbering.RULE_LABEL[pick["rule"]]


def pair_files(old: list, new: list, profile: dict, words_of=lambda side, f: set(), group_of=lambda f, key: "Khác") -> tuple:
    """([(khoá, tệp cũ | None, tệp mới | None, "" | "tach_to" | "trung_so" | "doi_so")], cách đánh khoá, [tệp cũ hơn bị thay trong cùng một bộ]).
    Mỗi tệp dùng một lần, trừ tờ cũ được tách thành nhiều tờ mới và tờ có nhiều tệp cùng số trong bộ mới."""
    ko, kn, how = _keys(old, new, profile)
    left, right, late, out, dup = {}, {}, {}, [], []
    for side, d, keys, files in (("old", left, ko, old), ("new", right, kn, new)):
        for k, f in zip(keys, files):
            n = numbering.split_name(f.stem)
            d.setdefault(k, []).append({"rel": str(f), "path": f, "side": side, "stem": f.stem, "sha256": "", "group": group_of(f, k), "tb": {"title": n["name"][len(numbering._code(n["name"])):].strip(" -_.")},
                                        "sid": {"number": k, "rev": n["rev"], "rev_sure": n["rev_sure"], "tail": n["tail"], "day": n["day"], "name": n["name"]}})

    @lru_cache(maxsize=None)
    def words(side, rel):
        return words_of(side, Path(rel))
    sim = lambda a, b: match.same_ratio(match.own_words(a, words(a["side"], a["rel"])), match.own_words(b, words(b["side"], b["rel"])))
    for side, d in (("old", left), ("new", right)):
        for k in sorted(d):
            d[k], dropped = match.newest_only(d[k], sim)
            dup += [{"release": side, "key": k, "kept": kept["rel"], "files": [r["rel"] for r in rest]} for kept, rest in dropped]
    for o, n, _ in match.renumbered([r for v in left.values() for r in v], [r for v in right.values() for r in v], lambda r: r["sid"]["number"], sim, free=True):
        out.append((n["sid"]["number"], o["path"], n["path"], "doi_so"))
        left[o["sid"]["number"]].remove(o); right[n["sid"]["number"]].remove(n)
    for k in sorted(set(left) | set(right)):
        hit, a, b = match.same_number(left.pop(k, []), right.pop(k, []), sim)
        real = [n for _, n, clash in hit if not clash] + a + b
        name = (lambda n, o=None, g=len({r["group"] for r in real}) > 1: match.long_key(n, g, o)) if len(real) > 1 else (lambda n, o=None, k=k: k)      # cùng cách đặt khoá với bên PDF
        out += [(name(n, o), o["path"], n["path"], "trung_so" if clash else "") for o, n, clash in hit]
        for d, rows in ((left, a), (right, b)):
            for r in rows:
                late.setdefault(id(d), {}).setdefault(name(r), []).append(r["path"])
    left, right = late.get(id(left), {}), late.get(id(right), {})
    base = lambda k: re.sub(r"(-\d{3,})\.\d+(?=-|$)", r"\1", k)                 # P-23103.1-ZNA -> P-23103-ZNA
    for k in sorted(left):
        kids = [n for n in sorted(right) if n != k and base(n) == base(k)]
        if len(left[k]) == 1 and kids:
            for n in kids:
                out += [(n, left[k][0], f, "tach_to") for f in right.pop(n)]
            left[k] = []
    out += [(k, f, None, "") for k, fs in left.items() for f in fs] + [(k, None, f, "") for k, fs in right.items() for f in fs]
    seen, rows = set(), []
    for k, a, b, how_ in sorted(out, key=lambda r: (r[0], r[3] == "trung_so", str(r[2] or r[1]))):
        key, n = k, 1
        while safe_name(key).lower() in seen:               # khoá là tên PDF kết quả nên phải duy nhất
            n += 1
            key = f"{k}~{n}"
        seen.add(safe_name(key).lower())
        rows.append((key, a, b, how_))
    return rows, how, dup


def safe_name(k: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", k)


# ------------------------------------------------------------------ đọc một tệp

def clean_text(s: str) -> str:
    s = _MT.sub(" ", re.sub(r"[\x00-\x08\x0b-\x1f]", " ", (s or "").replace("\\P", "\n")))
    return _WS.sub(" ", vni.decode(s)[0]).strip()


def spaces_of(dwg: Path) -> list:
    d = engines.dwg_layouts(dwg)
    if "error" in d:
        raise RuntimeError(d["error"])
    return ["Model"] + d["layouts"]


def texts_of(dwg: Path, spaces: list) -> tuple:
    """(Counter chữ của cả tệp, [lý do thiếu dữ liệu]). Layout chỉ lấy chữ vẽ trên giấy: chữ nhìn qua khung nhìn đã đếm ở Model."""
    out, why = Counter(), set()
    for sp in spaces:
        d = engines._maiyulao(["query", str(dwg), "--layout", sp, "--type", TEXT_TYPES, "--limit", "0"])
        if "error" in d:
            raise RuntimeError(d["error"])
        why |= set(d.get("degraded_reasons") or [])
        for e in d.get("entities") or []:
            if ":VP" not in (e.get("space") or ""):
                t = clean_text(e.get("text") or "")
                if t:
                    out[t] += 1
    return out, sorted(why)


# ------------------------------------------------------------------ so một cặp

CAD_COLOR = {"modified": ("SỬA", (0.8235, 0.1176, 0.7059)), "added": ("THÊM", (0.0784, 0.6471, 0.2549)), "removed": ("BỎ", (0.8431, 0.1373, 0.1373))}      # màu công cụ tô
_DETAIL = (("new entity", "đối tượng mới"), ("removed entity", "không còn ở bản mới"))


def change_text(c: dict) -> str:
    """Một thay đổi CAD thành chữ người đọc: 'SỬA: DN25 → DN50 · lớp CHU'."""
    d = clean_text(c.get("detail") or "")
    m = re.fullmatch(r"text: '(.*)' -> '(.*)'", d)
    d = f"{m[1]} → {m[2]}" if m else next((f"{c.get('entity') or ''} {vi}".strip() for en, vi in _DETAIL if d == en), f"{c.get('entity') or ''} {d}".strip())
    return f"{CAD_COLOR[c['kind']][0]}: {d}" + (f" · lớp {c['layer']}" if c.get("layer") else "")


def _fit(xs: list, ys: list) -> bool:
    """Tâm mây trên giấy có đúng là tâm khung trong bản vẽ qua một phép co giãn đều không (lệch dưới 6 pt)."""
    if len(xs) < 2 or max(xs) - min(xs) < 1e-6:
        return True
    a, b = min(range(len(xs)), key=xs.__getitem__), max(range(len(xs)), key=xs.__getitem__)
    k = (ys[b] - ys[a]) / (xs[b] - xs[a])
    return all(abs(ys[a] + k * (x - xs[a]) - y) < 6 for x, y in zip(xs, ys))


def annotate(pdf: Path, title: str, changes: list, totals: dict) -> int:
    """Ghi chú lên PDF khoanh của công cụ CAD: dải tiêu đề, chú giải màu, số và nội dung cạnh từng mây, bảng kê ở trang sau.

    Công cụ chỉ tô mây, không ghi số. Mây được nối với thay đổi theo thứ tự vẽ; chỉ ghi số khi số lượng, màu và vị trí đều khớp,
    không thì tờ vẫn có tiêu đề, chú giải và bảng kê. Trả số mây đã ghi số.
    """
    changes = [c for c in changes if c.get("kind") in CAD_COLOR]
    font = pymupdf.Font(fontfile=str(markcloud._ARIAL)) if markcloud._ARIAL.is_file() else pymupdf.Font("helv")
    out = pymupdf.open()
    page, band = markcloud.banner_page(out, pdf)
    with pymupdf.open(pdf) as src:
        near = lambda col, k: col is not None and all(abs(a - b) < 0.01 for a, b in zip(col, CAD_COLOR[k][1]))
        marks = [(d["rect"], next(k for k in CAD_COLOR if near(d.get("fill"), k))) for d in src[0].get_drawings() if any(near(d.get("fill"), k) for k in CAD_COLOR)]
    boxes = [c.get("box") for c in changes]
    sure = len(marks) == len(changes) and all(boxes) and [k for _, k in marks] == [c["kind"] for c in changes] and \
        all(_fit([(b[i] + b[i + 2]) / 2 for b in boxes], [(r[i] + r[i + 2]) / 2 for r, _ in marks]) for i in (0, 1))
    size, taken = markcloud.LABEL_PT * (band / markcloud.BAND) ** 0.5, []
    if sure:
        for n, ((r, k), c) in enumerate(zip(marks, changes), 1):
            markcloud._label(page, r + (0, band, 0, band), n, change_text(c)[:60] if len(changes) <= 80 else "", CAD_COLOR[k][1], font, taken, page.rect + (4, band + 1, -4, -4), size)
    count = {"modified": totals.get("modified"), "added": totals.get("added"), "removed": totals.get("removed")}
    markcloud.banner(page, band, title, [(col, f"{vi} {count[k] or 0}") for k, (vi, col) in CAD_COLOR.items()],
                     "Số trong ô = số dòng trong bảng kê ở trang sau." if sure else "Công cụ gộp các mây sát nhau nên không ghi số trên tờ; bảng kê ở trang sau.", font)
    kw = {"fontname": "lpuni"} if markcloud._ARIAL.is_file() else {"fontname": "helv"}
    for start in range(0, len(changes), 62):
        pg = out.new_page(width=1190, height=842)
        if markcloud._ARIAL.is_file():
            pg.insert_font(fontname="lpuni", fontfile=str(markcloud._ARIAL))
        total = totals.get("total_changes") or len(changes)
        pg.insert_text((36, 34), f"{title} — bảng kê {len(changes)}" + (f" trong {total}" if total > len(changes) else "") + " thay đổi", fontsize=11, color=markcloud.INK, **kw)
        for i, c in enumerate(changes[start:start + 62]):
            pg.insert_text((36, 56 + 12 * i), f"{start + i + 1}   {change_text(c)[:200]}", fontsize=8.5, color=CAD_COLOR[c["kind"]][1], **kw)
    fastpdf.searchable(out)
    data = out.tobytes(garbage=3, deflate=True)
    out.close()
    pdf.write_bytes(data)
    return len(marks) if sure else 0


def compare(old: Path, new: Path, out_pdf: Path, split: bool = False) -> dict:
    """So một cặp tệp CAD. out_pdf = tên gốc của PDF khoanh chỗ đổi (mỗi không gian một tệp)."""
    so, sn = spaces_of(old), spaces_of(new)
    to, wo = texts_of(old, so)
    tn, wn = texts_of(new, sn)
    res = {"layouts_old": so[1:], "layouts_new": sn[1:], "missing": sorted(set(wo) | set(wn)), "spaces": [],
           "text_added": sorted((tn - to).items()), "text_removed": sorted((to - tn).items())}
    if split:
        return {**res, "status": "tach_to", "_new": tn}
    low = {s.lower(): s for s in so}
    common = [(low[s.lower()], s) for s in sn if s.lower() in low]
    pair_o, pair_n = {a for a, _ in common}, {b for _, b in common}
    res["not_compared"] = [f"{a} | {b}: tên khác chữ hoa, chữ thường nên chỉ so được chữ, chưa so hình" for a, b in common if a != b] + \
        [f"{s}: chỉ có ở bản cũ" for s in so if s not in pair_o] + [f"{s}: chỉ có ở bản mới" for s in sn if s not in pair_n]
    redrawn, used = False, set()
    for a, b in common:
        if a != b:                                        # công cụ nhận đúng một tên cho cả hai tệp
            continue
        name = base = f"{out_pdf.stem}--{safe_name(b)[:60]}"
        while name.lower() in used:                       # "A+1" và "A&1" cùng thành "A_1"
            name = f"{base}~{len(used)}"
        used.add(name.lower())
        pdf = out_pdf if b == "Model" else out_pdf.with_name(f"{name}.pdf")
        d = ext_revision.maiyulao_diff(old, new, out_pdf=pdf, layout=b)
        if "EMPTY_DRAWING" in (d.get("error") or ""):      # layout trống ở ít nhất một bên: công cụ không so được, tự đếm
            n = [engines._maiyulao(["query", str(f), "--layout", b, "--limit", "1"]).get("total") or 0 for f in (old, new)]
            d = {"totals": {"total_a": n[0], "total_b": n[1], "added": n[1], "removed": n[0], "modified": 0, "unchanged": 0, "total_changes": sum(n)},
                 "changes": [], "changes_truncated": bool(sum(n))}
        if d.get("error"):
            raise RuntimeError(d["error"])
        t = d["totals"]
        if not max(t.get("total_a") or 0, t.get("total_b") or 0):
            pdf.unlink(missing_ok=True)
            continue
        kept = 100.0 * (t["unchanged"] or 0) / max(t["total_a"], t["total_b"])
        changed = bool(t["total_changes"])
        bad = changed and kept < REDRAWN_PCT and min(t["total_a"], t["total_b"]) >= 20
        redrawn |= bad and b == "Model"
        if not changed or bad:
            pdf.unlink(missing_ok=True)                   # không đổi, hoặc khoanh cả tờ: tệp không giúp gì cho người xem
        elif pdf.is_file():
            annotate(pdf, f"{out_pdf.stem} · {b} — CŨ {old.name}  →  MỚI {new.name}", d["changes"], t)
        layers: dict = {}
        for c in d["changes"]:
            layers.setdefault(c["layer"] or "", Counter())[c["kind"]] += 1
        res["spaces"].append({"space": b, **{k: t.get(k) for k in ("total_a", "total_b", "added", "removed", "modified", "unchanged")}, "kept_pct": round(kept, 1),
                              "redrawn": bad, "truncated": d["changes_truncated"], "pdf": f"cad/{pdf.name}" if pdf.is_file() else "",
                              "layers": {k: dict(v) for k, v in sorted(layers.items(), key=lambda kv: -sum(kv[1].values()))},
                              "changes": [] if bad else [{**c, "detail": clean_text(c["detail"] or "")[:300]} for c in d["changes"]]})
    any_change = any((s["added"] or 0) + (s["removed"] or 0) + (s["modified"] or 0) for s in res["spaces"]) or res["text_added"] or res["text_removed"] or sorted(so) != sorted(sn)
    return {**res, "status": "ve_lai" if redrawn else "co_thay_doi" if any_change else "khong_doi_noi_dung"}


def _one(a) -> dict:
    key, old_root, new_root, fo, fn, how, out, group = a
    row = {"key": key, "group": group, "old": str(fo) if fo else "", "new": str(fn) if fn else "", "matched_by": how or "so_ban_ve", "error": ""}
    t0 = time.perf_counter()
    if not (fo and fn):
        return {**row, "status": "bo" if fo else "moi"}
    po, pn = old_root / fo, new_root / fn
    try:
        row.update({"status": "khong_doi"} if sha256_of(po) == sha256_of(pn) else compare(po, pn, out, how == "tach_to"))
    except (RuntimeError, OSError, ValueError, KeyError) as exc:
        row.update(status="loi", error=f"{type(exc).__name__}: {exc}"[:500])
    row["seconds"] = round(time.perf_counter() - t0, 2)
    return row


def run(job_dir, workers: int = 4, **_kw) -> dict:
    job, t0 = Path(job_dir), time.perf_counter()
    meta = json.loads((job / "job.json").read_text(encoding="utf-8"))
    ro, rn = Path(meta["cad_old"] if meta.get("cad_old") else meta["old"]), Path(meta["cad_new"] if meta.get("cad_new") else meta["new"])
    fo, fn = cad_files(ro), cad_files(rn)
    if not fo and not fn:
        raise Skip("hai thư mục không có tệp .dwg / .dxf nào")
    if ext_revision.maiyulao_exe() is None:
        raise Skip("chưa cài maiyulao-cad — " + ext_revision.maiyulao_install_hint())
    is_xref = lambda p: bool(XREF_DIR.search(str(p.parent)))
    prof = tokens()
    out = job / "cad"
    out.mkdir(exist_ok=True)

    def group(f, key):
        g = sheetname.group_of(str(f)) if (prof.get("numbering") or {}).get("mode") != "auto" else "Khác"
        return g if g != "Khác" else numbering.discipline(str(f.parent), key, numbering.split_rev(f.stem)[0])[0]

    def words(side, f):                                    # chỉ gọi khi nhiều tệp cùng số
        try:
            p = (ro if side == "old" else rn) / f
            return match.word_set(texts_of(p, spaces_of(p))[0])
        except (RuntimeError, OSError, ValueError, KeyError):
            return set()
    rows, how, dup = pair_files([p for p in fo if not is_xref(p)], [p for p in fn if not is_xref(p)], prof, words, group)
    with ThreadPoolExecutor(max(1, min(workers, 6))) as ex:
        files = list(ex.map(_one, [(k, ro, rn, a, b, h, out / f"{safe_name(k)}.pdf", group(b or a, k)) for k, a, b, h in rows]))
    kids: dict = {}                                        # một tệp cũ thành nhiều tệp mới: chữ chỉ coi là BỎ khi không tệp con nào còn giữ
    for r in files:
        if "_new" in r:
            kids.setdefault(r["old"], Counter()).update(r.pop("_new"))
    for r in files:
        if r["old"] in kids and r["status"] == "tach_to":
            r["text_removed"] = [(t, n) for t, n in r["text_removed"] if t not in kids[r["old"]]]
    xo, xn = {str(p).upper(): p for p in fo if is_xref(p)}, {str(p).upper(): p for p in fn if is_xref(p)}
    both = [(xo[k], xn[k]) for k in sorted(set(xo) & set(xn))]
    ro_, rn_ = [xo[k] for k in sorted(set(xo) - set(xn))], [xn[k] for k in sorted(set(xn) - set(xo))]
    for name in sorted({p.name.upper() for p in ro_} & {p.name.upper() for p in rn_}):      # thư mục đổi tên: nối theo tên tệp, chỉ khi tên đó có một tệp mỗi bên
        a, b = ([p for p in x if p.name.upper() == name] for x in (ro_, rn_))
        if len(a) == len(b) == 1:
            both.append((a[0], b[0])); ro_.remove(a[0]); rn_.remove(b[0])
    many = {n for x in (xo, xn) for n, c in Counter(p.name.upper() for p in x.values()).items() if c > 1}
    label = lambda p: str(p) if p.name.upper() in many else p.name        # hai xref cùng tên ở hai thư mục: phải ghi cả thư mục
    xref = {"n_old": len(xo), "n_new": len(xn), "added": sorted(map(label, rn_)), "removed": sorted(map(label, ro_)),
            "changed": sorted(label(b) for a, b in both if sha256_of(ro / a) != sha256_of(rn / b))}
    pdf_keys = {"old": set(), "new": set()}
    auto = (prof.get("numbering") or {}).get("mode") == "auto"
    lead = lambda k: "mã:" + (re.match(r"[A-Z]+[-_.]?[A-Z]*[-_.]?\d+[A-Z]?(?![A-Z0-9])", k) or [k])[0]
    if (job / "pairs.json").is_file():
        for p in json.loads((job / "pairs.json").read_text(encoding="utf-8"))["pairs"]:
            for s in pdf_keys:
                if p.get(s):
                    pdf_keys[s].add(p["key"])
                    if auto and numbering._code(p["key"]):           # tên tệp CAD hiếm khi trùng hẳn tên PDF: nối bằng cụm mã đứng đầu
                        pdf_keys[s].add(lead(p["key"]))
    for r in files:
        for s in pdf_keys:
            r[f"pdf_{s}"] = r["key"] in pdf_keys[s] or (auto and lead(r["key"]) in pdf_keys[s])
    res = {"old": str(ro), "new": str(rn), "key_rule": how, "n_old": len(fo) - len(xo), "n_new": len(fn) - len(xn), "by_status": dict(Counter(r["status"] for r in files)),
           "files": files, "duplicates": dup, "xref": xref, "seconds": round(time.perf_counter() - t0, 1)}
    (job / "cad.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    (job / "so-sanh-cad.html").write_text(page(res, job.name), encoding="utf-8")
    return {"file": "cad.json", "html": "so-sanh-cad.html", "n_old": res["n_old"], "n_new": res["n_new"], "by_status": res["by_status"],
            "xref": {k: len(v) if isinstance(v, list) else v for k, v in xref.items()}, "errors": [f"{r['key']}: {r['error']}" for r in files if r["error"]][:5]}


# ------------------------------------------------------------------ trang xem

_KIND = {"added": ("Thêm", "ok"), "removed": ("Bỏ", "bad"), "modified": ("Sửa", "ink")}


def page(r: dict, job: str) -> str:
    e = html.escape
    order = ["co_thay_doi", "ve_lai", "tach_to", "loi", "moi", "bo", "khong_doi_noi_dung", "khong_doi"]
    files = sorted(r["files"], key=lambda f: (order.index(f["status"]), f["group"], f["key"]))
    body = []
    for f in files:
        name = " → ".join(e(Path(x).name) for x in (f["old"], f["new"]) if x)
        num = "".join(f"<div>{e(s['space'])}: thêm {s['added']} · bỏ {s['removed']} · sửa {s['modified']} · giữ {s['unchanged']}"
                      + (" · <b class=bad>vẽ lại</b>" if s["redrawn"] else "") + (f" · <a href='{e(s['pdf'])}'>PDF khoanh chỗ đổi</a>" if s["pdf"] else "") + "</div>" for s in f.get("spaces", []))
        words = "".join(f"<li class={c}>{lab} <b>{e(t[:160])}</b>{f' × {n}' if n > 1 else ''}</li>" for c, lab, lst in (("ok", "Thêm", f.get("text_added") or []), ("bad", "Bỏ", f.get("text_removed") or [])) for t, n in lst[:150])
        ch = "".join(f"<tr><td class={_KIND[c['kind']][1]}>{_KIND[c['kind']][0]}<td>{e(s['space'])}<td>{e(c['layer'] or '')}<td>{e(c['entity'] or '')}<td>{e(c['detail'])}</tr>"
                     for s in f.get("spaces", []) for c in s["changes"][:200] if c["kind"] in _KIND)
        n_words = len(f.get("text_added") or []) + len(f.get("text_removed") or [])
        more = (f"<details><summary>{n_words} dòng chữ khác nhau</summary><ul>{words}</ul></details>" if words else "") + \
               (f"<details><summary>Từng đối tượng</summary><table><tr><th>Loại<th>Không gian<th>Lớp<th>Kiểu<th>Chi tiết</tr>{ch}</table></details>" if ch else "") + \
               (f"<div class=dim>Bản mới có nhiều tệp cùng số, tệp cũ được so với từng tệp</div>" if f["matched_by"] == "trung_so" else "<div class=dim>Số bản vẽ đã đổi, ghép theo tên bản vẽ</div>" if f["matched_by"] == "doi_so" else "") + \
               (f"<div class=dim>Layout {e('; '.join(f['not_compared']))}</div>" if f.get("not_compared") else "") + (f"<div class=dim>Công cụ báo thiếu: {e(', '.join(f['missing']))}</div>" if f.get("missing") else "") + (f"<div class=bad>{e(f['error'])}</div>" if f["error"] else "")
        body.append(f"<tr class='st-{f['status']}'><td><b>{e(f['key'])}</b><div class=dim>{e(f['group'])}</div><td>{STATUS[f['status']]}<td>{name}{num}{more}</tr>")
    x = r["xref"]
    xr = "".join(f"<p>{lab} ({len(v)}): {e(', '.join(v[:60]))}</p>" for lab, v in (("Đổi nội dung", x["changed"]), ("Thêm", x["added"]), ("Bỏ", x["removed"])) if v)
    old_copies = "".join(f"<li>{'Bộ cũ' if d['release'] == 'old' else 'Bộ mới'} · {e(d['key'])}: dùng {e(d['kept'])}, không so {e(', '.join(d['files']))}</li>" for d in r.get("duplicates") or [])
    old_copies = f"<h2>Tệp cũ hơn trong cùng một bộ</h2><ul>{old_copies}</ul>" if old_copies else ""
    pills = " · ".join(f"{STATUS[k]}: <b>{r['by_status'][k]}</b>" for k in order if r["by_status"].get(k))
    return f"""<!doctype html><html lang=vi><meta charset=utf-8><meta name=viewport content="width=device-width"><title>So sánh CAD · {e(job)}</title>
<style>:root{{--ink:#0A2540;--dim:#5C6795;--acc:#0B4FD9;--line:#d9e3f2;--paper:#F7FAFD;--bad:#D00000;--ok:#3E8914}}
body{{background:#FFFFFF;color:var(--ink);font:15px/1.5 "Segoe UI",Arial,sans-serif;margin:0 auto;max-width:1280px;padding:24px}}
h1{{font-size:24px;margin:0 0 4px}}table{{border-collapse:collapse;width:100%;margin:12px 0}}td,th{{border-bottom:1px solid var(--line);padding:8px;text-align:left;vertical-align:top;overflow-wrap:anywhere}}
th{{background:var(--paper)}}.dim{{color:var(--dim);font-size:13px}}.bad{{color:var(--bad)}}.ok{{color:var(--ok)}}.ink{{color:var(--acc)}}a{{color:var(--acc)}}summary{{cursor:pointer;color:var(--acc)}}td:nth-child(2){{white-space:nowrap}}details td{{font-size:13px}}
@media(max-width:700px){{td:nth-child(2){{white-space:normal}}body{{padding:12px}}}}</style>
<h1>So sánh CAD cũ | mới</h1><p class=dim>Cũ: {e(r['old'])}<br>Mới: {e(r['new'])}<br>{r['n_old']} tệp cũ, {r['n_new']} tệp mới (không kể xref). Ghép cặp theo: {e(r['key_rule'])}.</p>
<p>{pills}</p><table><tr><th>Bản vẽ<th>Tình trạng<th>Khác nhau</tr>{''.join(body)}</table>
{old_copies}<h2>Tệp tham chiếu (xref)</h2><p>{x['n_old']} tệp cũ, {x['n_new']} tệp mới. So theo nội dung tệp.</p>{xr}</html>"""
