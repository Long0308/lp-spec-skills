# -*- coding: utf-8 -*-
"""TÔ và TÍCH CHỌN tuyến đã đo ngay trên bản vẽ.

  save_runs   (gọi từ quantity.run)  tuyen/<bộ>/<khoá tờ>.json — từng tuyến: hệ, cỡ, layer, mét, hình học, mạng nối nhau
  write_index khoi-luong.html        trang chung của cả hồ sơ: danh sách bản vẽ | tổng theo hệ, cỡ | bản vẽ đang đo
  build       tuyen/<khoá tờ>.html   bản vẽ + lớp tuyến bấm được: tích theo hệ / cỡ, bấm từng ống, chọn cả mạng, gán lại cỡ và hệ,
                                     tổng mét chạy theo, xuất CSV và dòng BOQ
              tuyen/<khoá tờ>.pdf    cùng các tuyến đó là CHÚ THÍCH đường trong PDF, mỗi hệ và cỡ một lớp bật tắt (Acrobat, Bluebeam, Foxit)

Số mét trên trang luôn bằng quantity.json vì cùng lấy từ quantity.size_pieces. Đoạn đo là của opentakeoff; ở đây chỉ gộp các vạch
thẳng hàng nối nhau thành một ống để một lần bấm là một ống, không đo lại.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from collections import defaultdict
from pathlib import Path

SCHEMA = 1
DPI = 150
JOIN_PT = 0.7                        # hai vạch cùng hướng chạm đầu nhau trong khoảng này là một ống
KINDS = ("ong", "ong_gio", "thang_mang")
NET_PT = 1.5                         # đầu ống chạm thân ống cùng hệ trong khoảng này là cùng mạng (tê, cút)
SHORT_M = 2.0                        # đoạn ngắn hơn thế này gom chung một bước khi đi kiểm từng tuyến
PARALLEL = 0.035                     # sin góc lệch, khoảng 2 độ
TEMPLATE = Path(__file__).with_name("tuyen.html")
INDEX = Path(__file__).with_name("khoi-luong.html")               # trang chung: danh sách tờ, tổng theo hệ và cỡ, mở từng tờ trong khung
HAND = Path(__file__).with_name("do-tay.js")                     # đo tay, dùng chung với trang điện
# Không cam, vàng, be. Hệ chưa rõ luôn màu xám.
PALETTE = ("#0B4FD9", "#D00000", "#3E8914", "#8A2BE2", "#0E7C86", "#C2187A", "#134611", "#5B9BF5", "#5E3FBE", "#7A0F2B")
GREY = "#5C6795"
FITTING_COLOR = {"co": "#0B4FD9", "côn": "#3E8914", "tê": "#D00000", "chữ": "#C2187A", "nút": "#0A2540", "ống": "#0E7C86"}      # theo chữ đầu của loại phụ kiện
SIDE_VI = {"new": "mới", "old": "cũ"}


class _Union:
    def __init__(self, n: int):
        self.p = list(range(n))

    def find(self, i: int) -> int:
        while self.p[i] != i:
            self.p[i] = self.p[self.p[i]]
            i = self.p[i]
        return i

    def join(self, a: int, b: int) -> None:
        a, b = self.find(a), self.find(b)
        self.p[max(a, b)] = min(a, b)


def collinear(lines: list, gap: float = JOIN_PT) -> list:
    """lines = [(x0, y0, x1, y1)] -> [[số vạch, …], …]: các vạch cùng hướng, đầu cách nhau không quá `gap` DỌC theo ống, xếp chung một nhóm.
    Lệch ngang quá JOIN_PT là hai ống song song (cặp cấp và hồi), không gộp."""
    u, grid, dirs, cell = _Union(len(lines)), defaultdict(list), [], max(2.0, gap)
    for i, (x0, y0, x1, y1) in enumerate(lines):
        ln = math.hypot(x1 - x0, y1 - y0) or 1.0
        dirs.append(((x1 - x0) / ln, (y1 - y0) / ln))
        for x, y in ((x0, y0), (x1, y1)):
            for gx in (-1, 0, 1):
                for gy in (-1, 0, 1):
                    for j, a, b in grid[(int(x // cell) + gx, int(y // cell) + gy)]:
                        if j != i and math.hypot(a - x, b - y) <= gap and abs(dirs[i][0] * dirs[j][1] - dirs[i][1] * dirs[j][0]) <= PARALLEL \
                                and abs(dirs[i][0] * (b - y) - dirs[i][1] * (a - x)) <= JOIN_PT:
                            u.join(i, j)
        for x, y in ((x0, y0), (x1, y1)):
            grid[(int(x // cell), int(y // cell))].append((i, x, y))
    groups = defaultdict(list)
    for i in range(len(lines)):
        groups[u.find(i)].append(i)
    return list(groups.values())


def straight_runs(segs: list) -> list:
    """segs = [(dài pt, (x0, y0, x1, y1))] cùng layer, cùng cỡ -> [(tổng dài pt, [x0, y0, x1, y1])], gộp vạch thẳng hàng chạm đầu nhau.
    Tổng dài cộng từ các đoạn gốc nên không đổi dù gộp thế nào."""
    out = []
    for ids in collinear([line for _pt, line in segs]):
        pts = [p for i in ids for p in (segs[i][1][:2], segs[i][1][2:])]
        x0, y0, x1, y1 = segs[max(ids, key=lambda i: segs[i][0])][1]
        ln = math.hypot(x1 - x0, y1 - y0) or 1.0
        dx, dy = (x1 - x0) / ln, (y1 - y0) / ln
        a, b = min(pts, key=lambda p: p[0] * dx + p[1] * dy), max(pts, key=lambda p: p[0] * dx + p[1] * dy)
        ln = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
        bend = max(abs((p[0] - a[0]) * (b[1] - a[1]) - (p[1] - a[1]) * (b[0] - a[0])) / ln for p in pts)
        if bend <= 1.0:
            out.append((sum(segs[i][0] for i in ids), [*a, *b]))
        else:                                                    # chuỗi vạch cong dần: giữ nguyên từng vạch, không kéo thẳng
            out += [(segs[i][0], list(segs[i][1])) for i in ids]
    return out


def _wide(runs: list) -> list | None:
    """Bề rộng (điểm PDF) của ống gió, thang máng: tim của nhánh dừng ở mép ống chính, tim hai bên co dừng trước góc, nên phải với thêm theo bề rộng."""
    if not runs or runs[0]["cls"] == "ong":
        return None
    out = []
    for r in runs:
        x0, y0, x1, y1 = r["line"]
        mm = r["m"] * 1000 / max(math.hypot(x1 - x0, y1 - y0), 1e-6)            # mm thật của một điểm PDF
        out.append(max((int(n) for n in re.findall(r"\d+", r["size"])), default=0) / max(mm, 1e-6))
    return out


def networks_of(lines: list, wide: list | None = None, tol: float = NET_PT) -> list:
    """lines = [[x0, y0, x1, y1]] cùng một hệ -> số mạng của từng ống: đầu ống này chạm thân hoặc đầu ống kia là cùng mạng.
    Có `wide` thì tầm chạm cộng thêm 3/4 tổng bề rộng hai ống."""
    import numpy as np
    u = _Union(len(lines))
    if len(lines) > 1:
        L = np.asarray(lines, dtype=float)
        a, d = L[:, :2], L[:, 2:] - L[:, :2]
        dd = np.maximum((d ** 2).sum(1), 1e-9)
        w = np.asarray(wide if wide else [0.0] * len(lines), dtype=float) * 0.75
        for ends in (L[:, :2], L[:, 2:]):
            for i, p in enumerate(ends):
                t = np.clip(((p - a) * d).sum(1) / dd, 0, 1)
                for j in np.nonzero(((a + d * t[:, None] - p) ** 2).sum(1) <= (tol + w + w[i]) ** 2)[0]:
                    u.join(i, int(j))
    return [u.find(i) for i in range(len(lines))]


def steps_of(runs: list) -> list:
    """Thứ tự đi kiểm từng tuyến: [[số ống, …], …]. Một bước là các ống nối liền nhau cùng hệ, cùng cỡ; đoạn dưới SHORT_M cùng mạng và cỡ
    gom chung một bước. Mạng dài đi trước, trong mạng đi từ cỡ lớn xuống cỡ nhỏ. Mỗi ống nằm trong đúng một bước."""
    groups, net_m = defaultdict(list), defaultdict(float)
    for i, r in enumerate(runs):
        if r.get("ngoai_cum"):                                   # KL-10: mẫu nét của bảng chú thích không cộng, không phải tuyến để đi kiểm
            continue
        groups[(r["net"], r["flow"], r["cls"], r["size"])].append(i)
        net_m[r["net"]] += r["m"]
    steps = []
    for (net, flow, cls, size), ids in groups.items():
        legs = defaultdict(list)
        for i, leg in zip(ids, networks_of([runs[i]["line"] for i in ids], _wide([runs[i] for i in ids]))):
            legs[leg].append(i)
        length = {leg: sum(runs[i]["m"] for i in v) for leg, v in legs.items()}
        rest = sorted(i for leg, v in legs.items() if length[leg] < SHORT_M for i in v)
        nums = [int(n) for n in re.findall(r"\d+", size)]
        rank = (list(KINDS).index(cls), -net_m[net], net, flow, -max(nums, default=0), size)
        steps += [(*rank, 0, -length[leg], v) for leg, v in legs.items() if length[leg] >= SHORT_M] + ([(*rank, 1, 0.0, rest)] if rest else [])
    return [s[-1] for s in sorted(steps)]


def runs_of(sized: list, info: dict, group: str, k: float) -> list:
    """Đoạn đã có cỡ (quantity.size_pieces) -> tuyến [{layer, cls, flow, code, size, m, line, net}]."""
    from .quantity import NO_SYSTEM
    by, runs = defaultdict(list), []
    for lay, cls, size, pt, seg in sized:
        by[(lay, cls, size)].append((pt, seg))
    for (lay, cls, size), segs in sorted(by.items()):
        i = info[(group, lay)]
        for pt, line in straight_runs(segs):
            runs.append({"layer": lay, "cls": cls, "flow": i["flow"] or NO_SYSTEM, "code": i["code"], "size": size,
                         "m": round(pt * k, 4), "line": [round(v, 2) for v in line]})
    by_flow, base = defaultdict(list), 0
    for n, r in enumerate(runs):
        by_flow[(r["flow"], r["cls"])].append(n)
    for ids in by_flow.values():
        for n, net in zip(ids, networks_of([runs[n]["line"] for n in ids], _wide([runs[n] for n in ids]))):
            runs[n]["net"] = base + net
        base += len(ids)
    return runs


def runs_path(job_dir: Path, side: str, key: str) -> Path:
    return Path(job_dir) / "tuyen" / side / f"{key}.json"


def stamp_of(runs: list) -> str:
    """Dấu của một bản đo: đổi bất kỳ ống, hệ hay cỡ nào thì dấu đổi. Trang của tờ và trang tổng cùng dùng dấu này."""
    return hashlib.sha1(json.dumps([[r.get(k) for k in ("layer", "cls", "flow", "code", "size", "m", "line")] for r in runs], ensure_ascii=False).encode()).hexdigest()[:16]


def dem_stamp(items: list) -> str:
    """Dấu của phần đếm, tách khỏi dấu của tuyến để sửa phần này không làm phần kia thành cũ."""
    return hashlib.sha1(json.dumps(items, ensure_ascii=False).encode()).hexdigest()[:16]


def drop_stale(job_dir: Path, sheets: dict) -> None:
    """Sau khi đo lại cả hồ sơ: bỏ tuyến và trang của tờ không còn đo được, để trang tổng không cộng số của lần đo trước."""
    folder = Path(job_dir) / "tuyen"
    for side in ("old", "new"):
        for f in (folder / side).glob("*.json"):
            if f.stem not in sheets[side]:
                f.unlink()
    for f in [*folder.glob("*.html"), *folder.glob("*.pdf")]:
        if f.stem not in sheets["old"] and f.stem not in sheets["new"]:
            f.unlink()


def save_runs(job_dir: Path, m: dict, sized: list, info: dict, runs: list | None = None, phu_kien: dict | None = None) -> None:
    """`runs` đã dựng sẵn (quantity.run dùng chung cho phụ kiện) thì không dựng lại; `phu_kien` = fittings.of_sheet của đúng các tuyến đó."""
    from .quantity import K_MM
    p = runs_path(job_dir, m["side"], m["key"])
    p.parent.mkdir(parents=True, exist_ok=True)
    data = {"schema": SCHEMA, "key": m["key"], "side": m["side"], "group": m["group"], "scale": m["scale"]["scale"],
            "desc": {la: (i["boq"] or {}).get("desc") or "" for (g, la), i in info.items() if g == m["group"]},
            "scale_source": m["scale"]["source"], "scale_title": m["scale"]["title"], "le_m": m.get("le_m", {}),
            "runs": runs if runs is not None else runs_of(sized, info, m["group"], K_MM / 1000 * m["scale"]["scale"]), "dem": m.get("dem", []),
            "phu_kien": phu_kien or {}}
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def palette_of(runs: list) -> dict:
    """{"by": "flow" | "size", "flow": {hệ: màu}, "size": {cỡ: màu}}. Tờ chỉ có một hệ thì tô theo cỡ, không thì cả tờ một màu."""
    from .quantity import NO_SYSTEM, UNSIZED

    def order(z):
        return tuple(int(n) for n in re.findall(r"\d+", z)) + (0,), z

    flows, sizes = sorted({r["flow"] for r in runs} - {NO_SYSTEM}), sorted({r["size"] for r in runs} - {UNSIZED}, key=order)
    return {"by": "flow" if len(flows) > 1 else "size",
            "flow": {**{f: PALETTE[i % len(PALETTE)] for i, f in enumerate(flows)}, NO_SYSTEM: GREY},
            "size": {**{z: PALETTE[i % len(PALETTE)] for i, z in enumerate(sizes)}, UNSIZED: GREY}}


# ------------------------------------------------------------------ xuất một cặp tờ

def _rgb(h: str) -> tuple:
    return tuple(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))


def _annotate(out, page, runs: list, colors: dict, ocgs: dict) -> None:
    """Mỗi ống một chú thích Line. Ghi thẳng đối tượng PDF rồi gắn /Annots một lần: `page.add_line_annot` duyệt lại mọi chú thích đã có ở mỗi lần thêm
    (2.000 ống mất 16 s, tờ thang máng tầng hầm có hơn 20.000 ống)."""
    import pymupdf
    back, refs = ~page.transformation_matrix, []
    gs = out.get_new_xref()
    out.update_object(gs, "<</Type/ExtGState/CA 0.5/ca 0.5>>")
    for r in runs:
        x0, y0, x1, y1 = r["line"]
        p, q = pymupdf.Point(x0, y0) * back, pymupdf.Point(x1, y1) * back
        rgb = "%.3f %.3f %.3f" % _rgb(colors[colors["by"]][r[colors["by"]]])
        box = "%.2f %.2f %.2f %.2f" % (min(p.x, q.x) - 3, min(p.y, q.y) - 3, max(p.x, q.x) + 3, max(p.y, q.y) + 3)
        name = f"Khối lượng · {r['flow']} · {r['size']}"
        if name not in ocgs:
            ocgs[name] = out.add_ocg(name, on=True)
        note = f"{r['m']:.2f} m · {r['flow']} · {r['size']} · layer {r['layer']}"
        look, a = out.get_new_xref(), out.get_new_xref()
        out.update_object(look, f"<</Type/XObject/Subtype/Form/BBox[{box}]/Resources<</ExtGState<</G {gs} 0 R>>>>>>")
        out.update_stream(look, f"/G gs {rgb} RG 4 w {p.x:.2f} {p.y:.2f} m {q.x:.2f} {q.y:.2f} l S".encode(), new=True, compress=False)
        out.update_object(a, f"<</Type/Annot/Subtype/Line/F 4/Rect[{box}]/L[{p.x:.2f} {p.y:.2f} {q.x:.2f} {q.y:.2f}]/C[{rgb}]/CA 0.5/BS<</Type/Border/W 4>>/P {page.xref} 0 R/OC {ocgs[name]} 0 R"
                             f"/AP<</N {look} 0 R>>/NM(lpspec-{a})/T(lp-spec-qltk)/Subj{pymupdf.get_pdf_str(r['flow'] + ' · ' + r['size'])}"
                             f"/Contents{pymupdf.get_pdf_str(note)}>>")
        refs.append(f"{a} 0 R")
    out.xref_set_key(page.xref, "Annots", "[" + " ".join(refs) + "]")


def _annotate_counts(out, page, items: list, colors: dict, ocgs: dict) -> None:
    """Mỗi cái đếm được một vòng tròn chú thích, mỗi mục một lớp bật tắt."""
    import pymupdf
    back, refs = ~page.transformation_matrix, []
    for it in items:
        name = f"Đếm · {it['name']}"
        if name not in ocgs:
            ocgs[name] = out.add_ocg(name, on=True)
        rgb = "%.3f %.3f %.3f" % _rgb(colors[it["name"]])
        for x, y, tag, n in it["pts"]:
            p, r, look, a = pymupdf.Point(x, y) * back, 8.0, out.get_new_xref(), out.get_new_xref()
            c, box = 0.5523 * r, f"{p.x - r - 1:.2f} {p.y - r - 1:.2f} {p.x + r + 1:.2f} {p.y + r + 1:.2f}"
            path = (f"{p.x + r:.2f} {p.y:.2f} m {p.x + r:.2f} {p.y + c:.2f} {p.x + c:.2f} {p.y + r:.2f} {p.x:.2f} {p.y + r:.2f} c "
                    f"{p.x - c:.2f} {p.y + r:.2f} {p.x - r:.2f} {p.y + c:.2f} {p.x - r:.2f} {p.y:.2f} c "
                    f"{p.x - r:.2f} {p.y - c:.2f} {p.x - c:.2f} {p.y - r:.2f} {p.x:.2f} {p.y - r:.2f} c "
                    f"{p.x + c:.2f} {p.y - r:.2f} {p.x + r:.2f} {p.y - c:.2f} {p.x + r:.2f} {p.y:.2f} c s")
            out.update_object(look, f"<</Type/XObject/Subtype/Form/BBox[{box}]/Resources<<>>>>")
            out.update_stream(look, f"{rgb} RG 1.6 w {path}".encode(), new=True, compress=False)
            note = f"{it['name']}{' · ' + tag if tag else ''} · {n} cái"
            out.update_object(a, f"<</Type/Annot/Subtype/Circle/F 4/Rect[{box}]/C[{rgb}]/BS<</Type/Border/W 1.6>>/P {page.xref} 0 R/OC {ocgs[name]} 0 R"
                                 f"/AP<</N {look} 0 R>>/NM(lpspec-{a})/T(lp-spec-qltk)/Subj{pymupdf.get_pdf_str(it['name'])}/Contents{pymupdf.get_pdf_str(note)}>>")
            refs.append(f"{a} 0 R")
    if refs:
        kind, now = out.xref_get_key(page.xref, "Annots")
        out.xref_set_key(page.xref, "Annots", "[" + (now[1:-1] + " " if kind == "array" else "") + " ".join(refs) + "]")


def _annotate_fittings(out, page, pk: dict, ocgs: dict) -> None:
    """Mỗi phụ kiện một chú thích Square, mỗi loại (co, tê, côn, chữ thập, ống mềm) một lớp bật tắt; ghi chú có cỡ, góc, các tuyến liên quan."""
    import pymupdf
    back, refs = ~page.transformation_matrix, []
    items = [*(pk.get("items") or []), *((pk.get("flex") or {}).get("items") or [])]
    for it in items:
        kind = it["kind"].split(" (")[0]
        name = f"Phụ kiện · {kind}"
        if name not in ocgs:
            ocgs[name] = out.add_ocg(name, on=True)
        rgb = "%.3f %.3f %.3f" % _rgb(FITTING_COLOR.get(kind.split(" ")[0], GREY))
        p, r, look, a = pymupdf.Point(it["x"], it["y"]) * back, 6.0, out.get_new_xref(), out.get_new_xref()
        box = f"{p.x - r - 1:.2f} {p.y - r - 1:.2f} {p.x + r + 1:.2f} {p.y + r + 1:.2f}"
        out.update_object(look, f"<</Type/XObject/Subtype/Form/BBox[{box}]/Resources<<>>>>")
        out.update_stream(look, f"{rgb} RG 1.4 w {p.x - r:.2f} {p.y - r:.2f} {2 * r:.2f} {2 * r:.2f} re S".encode(), new=True, compress=False)
        bits = [it["kind"], it["size"] + (" / " + it["size2"] if it.get("size2") else "")]
        if it.get("angle"):
            bits.append(f"{it['angle']}°")
        if "m" in it:
            bits.append("%.2f m" % it["m"])
        bits.append(f"tuyến {it['runs']}")
        if it.get("note"):
            bits.append(it["note"])
        note = " · ".join(bits)
        out.update_object(a, f"<</Type/Annot/Subtype/Square/F 4/Rect[{box}]/C[{rgb}]/BS<</Type/Border/W 1.4>>/P {page.xref} 0 R/OC {ocgs[name]} 0 R"
                             f"/AP<</N {look} 0 R>>/NM(lpspec-{a})/T(lp-spec-qltk)/Subj{pymupdf.get_pdf_str(name)}/Contents{pymupdf.get_pdf_str(note)}>>")
        refs.append(f"{a} 0 R")
    if refs:
        kind, now = out.xref_get_key(page.xref, "Annots")
        out.xref_set_key(page.xref, "Annots", "[" + (now[1:-1] + " " if kind == "array" else "") + " ".join(refs) + "]")


def build_sheet(job_dir: str, key: str, sources: dict, head: dict) -> dict:
    """sources = {"new" | "old": đường dẫn PDF}. Ghi tuyen/<key>.html và tuyen/<key>.pdf, trả tóm tắt."""
    import base64

    import pymupdf

    from . import markcloud
    job = Path(job_dir)
    sides = {s: json.loads(runs_path(job, s, key).read_text(encoding="utf-8")) for s in ("new", "old") if s in sources and runs_path(job, s, key).is_file()}
    if not sides:
        return {"key": key, "skipped": "chưa có tuyến — chạy bước khoi-luong"}
    colors = palette_of([r for d in sides.values() for r in d["runs"]])
    colors["dem"] = {n: PALETTE[i % len(PALETTE)] for i, n in enumerate(sorted({it["name"] for d in sides.values() for it in d.get("dem", [])}))}
    out, ocgs, page_data = pymupdf.open(), {}, {}
    for s, d in sides.items():
        page = markcloud._copy_page(out, Path(sources[s]))
        pix = page.get_pixmap(dpi=DPI, colorspace=pymupdf.csGRAY, annots=False)
        page_data[s] = {**d, "dem": d.get("dem", []), "dem_stamp": dem_stamp(d.get("dem", [])), "stamp": stamp_of(d["runs"]), "steps": steps_of(d["runs"]), "w": page.rect.width, "h": page.rect.height, "img": "data:image/png;base64," + base64.b64encode(pix.tobytes("png")).decode()}
        _annotate(out, page, d["runs"], colors, ocgs)
        _annotate_counts(out, page, d.get("dem", []), colors["dem"], ocgs)
        _annotate_fittings(out, page, d.get("phu_kien") or {}, ocgs)
        page.insert_text((14, 16), f"{head.get('no', {}).get(s) or key} · bộ {SIDE_VI[s]} · khối lượng sơ bộ, chỉ tuyến nằm ngang · tỉ lệ 1/{d['scale']} · "
                         f"bấm vào tuyến để xem hệ, cỡ, mét", fontname="lpuni", fontsize=9, color=markcloud.INK)
    folder = job / "tuyen"
    out.save(folder / f"{key}.pdf", garbage=2, deflate=True)
    out.close()
    payload = json.dumps({"key": key, "head": head, "colors": colors, "sides": page_data}, ensure_ascii=False).replace("</", "<\\/")
    (folder / f"{key}.html").write_text(TEMPLATE.read_text(encoding="utf-8").replace("/*DO-TAY*/", HAND.read_text(encoding="utf-8"), 1).replace("/*DATA*/null", payload, 1), encoding="utf-8")
    return {"key": key, "html": f"tuyen/{key}.html", "pdf": f"tuyen/{key}.pdf",
            **{s: {"n_runs": len(d["runs"]), "n_dem": sum(len(it["pts"]) for it in d.get("dem", [])), "m": round(sum(r["m"] for r in d["runs"] if not r.get("ngoai_cum")), 1)} for s, d in sides.items()}}


def write_index(job_dir) -> dict:
    """khoi-luong.html: mọi tờ đã dựng trang đo. Tổng lấy từ đúng các tuyến mà trang của tờ hiện, nên hai nơi luôn khớp."""
    from . import counts
    job = Path(job_dir)
    sheets = []
    for p in json.loads((job / "pairs.json").read_text(encoding="utf-8"))["pairs"]:
        key, agg, stamps, group = p["key"], defaultdict(lambda: [0.0, 0.0]), [], ""
        dem, dem_stamps, out = {}, [], [0.0, 0.0, 0, 0]
        pk, mem, bo, floors = defaultdict(lambda: [0, 0]), defaultdict(lambda: [0, 0, 0.0, 0.0]), defaultdict(lambda: [0.0, 0.0, None, None, None, None]), {}
        sides = [s for s in ("old", "new") if p.get(s) and runs_path(job, s, key).is_file()]
        if not sides:
            continue
        for s in sides:
            d = json.loads(runs_path(job, s, key).read_text(encoding="utf-8"))
            group = d["group"]
            for r in d["runs"]:
                if r.get("ngoai_cum"):                           # KL-10: ngoài cụm vẽ chính, không cộng; ghi riêng để trang báo
                    out[s == "new"] += r["m"]
                    continue
                agg[(r["flow"], r["cls"], r["size"])][s == "new"] += r["m"]
            stamps.append(stamp_of(d["runs"]))
            dem_stamps.append(dem_stamp(d.get("dem", [])))
            for it in d.get("dem", []):
                out[2 + (s == "new")] += len(it.get("ngoai_cum") or [])
                dem.setdefault((it["name"], it["sheet"]), [0, 0])[s == "new"] = counts.value_of(it)
            f = d.get("phu_kien") or {}
            floors[s] = (f.get("floors") or {}).get("n", 1)
            for it in f.get("items") or []:
                pk[(it["flow"], it["kind"], it["size"] + (" / " + it["size2"] if it.get("size2") else ""))][s == "new"] += 1
            for it in (f.get("flex") or {}).get("items") or []:
                v = mem[(it["flow"], it["kind"])]
                v[s == "new"] += 1
                v[2 + (s == "new")] += it["m"]
            for g in f.get("insulation") or []:
                v = bo[(g["name"], g["flow"], g["size"])]
                v[s == "new"] += g["m"]
                v[2 + (s == "new")] = g["bare_m2"]
                v[4 + (s == "new")] = g["m2"]
        if not agg and not dem:
            continue
        last = p[sides[-1]]
        sheets.append({"key": key, "no": last.get("drawing_no") or key, "name": last.get("title") or "", "group": group, "levels": p.get("levels") or "", "sides": sides, "page": (job / "tuyen" / f"{key}.html").is_file(),
                       "store": "lpspec-tuyen:" + ":".join(_uid(job, p, s) for s in ("new", "old") if s in sides) + ":" + key, "stamp": "|".join(stamps), "dem_stamp": "|".join(dem_stamps), "dem": [[*k, *v] for k, v in sorted(dem.items())],
                       "rows": [[*k, round(a, 3), round(b, 3)] for k, (a, b) in sorted(agg.items())],
                       # KL-07: [hệ, loại phụ kiện, cỡ, cũ, mới] · ống mềm [hệ, nguồn, cái cũ, cái mới, m cũ, m mới] · bảo ôn [tên, hệ, cỡ, m cũ, m mới, m² trần cũ, mới, m² ngoài cũ, mới] · số tầng
                       "pk": [[*k, *v] for k, v in sorted(pk.items())], "mem": [[*k, v[0], v[1], round(v[2], 2), round(v[3], 2)] for k, v in sorted(mem.items())],
                       "bo": [[*k, round(v[0], 2), round(v[1], 2), *v[2:]] for k, v in sorted(bo.items())], "floors": floors,
                       # KL-10: [m cũ, m mới, số ký hiệu cũ, số ký hiệu mới] nằm ngoài cụm vẽ chính, đã bị loại khỏi các tổng trên
                       "out": [round(out[0], 2), round(out[1], 2), out[2], out[3]]})
    q = job / "quantity.json"
    errors = json.loads(q.read_text(encoding="utf-8")).get("errors", []) if q.is_file() else []
    data = {"job": job.name, "errors": [{"key": e["key"], "side": e["side"], "why": e["error"][:160]} for e in errors], "dien": (job / "dien" / "index.html").is_file(), "sheets": sorted(sheets, key=lambda s: (len(s["sides"]) < 2, s["group"], s["key"]))}
    (job / "khoi-luong.html").write_text(INDEX.read_text(encoding="utf-8").replace("/*DATA*/null", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"), 1), encoding="utf-8")
    return {"file": "khoi-luong.html", "n_sheets": len(sheets), "n_no_page": sum(not s["page"] for s in sheets)}


def _uid(job: Path, p: dict, s: str) -> str:
    return f"{job.name}:{p[s]['sha256'][:8]}"


def _try_sheet(*job) -> dict:
    try:
        return build_sheet(*job)
    except Exception as e:  # một tờ hỏng không được làm mất các tờ khác; lỗi trả về cho người gọi
        return {"key": job[1], "error": f"{type(e).__name__}: {e}"}


def build(job_dir, workers: int = 6, only=None, force: bool = False, log=None) -> dict:
    """Dựng cho các tờ `only`; không ghi thì mọi tờ có tuyến. Tờ đã có và mới hơn dữ liệu thì bỏ qua, trừ khi `force`."""
    from . import parallel
    job = Path(job_dir)
    meta = json.loads((job / "job.json").read_text(encoding="utf-8"))
    jobs = []
    fresh = 0
    for p in json.loads((job / "pairs.json").read_text(encoding="utf-8"))["pairs"]:
        key = p["key"]
        if only and key not in only:
            continue
        have = [s for s in ("new", "old") if p.get(s) and runs_path(job, s, key).is_file()]
        if not have:
            continue
        html, need = job / "tuyen" / f"{key}.html", max(f.stat().st_mtime for f in [TEMPLATE, HAND, *(runs_path(job, s, key) for s in have)])
        if not force and html.is_file() and html.stat().st_mtime >= need:
            fresh += 1
            continue
        head = {"no": {s: p[s].get("drawing_no") or key for s in have}, "name": {s: p[s].get("title") or "" for s in have}, "levels": p.get("levels", ""), "uid": {s: _uid(job, p, s) for s in have}}
        jobs.append((str(job), key, {s: str(Path(meta[s]) / p[s]["rel"]) for s in have}, head))
    if len(jobs) <= 2:
        done = [_try_sheet(*j) for j in jobs]
    else:
        with parallel.pool(workers) as ex:
            done = list(ex.map(_try_sheet, *zip(*jobs)))
        done = [_try_sheet(*j) if "error" in d else d for j, d in zip(jobs, done)]  # hết bộ nhớ khi chạy song song thì dựng lại một mình
    bad = [d for d in done if "error" in d]
    done = [d for d in done if "error" not in d]
    index = write_index(job)
    return {"file": "khoi-luong.html", "n_index": index["n_sheets"], "n_built": len(done), "n_fresh": fresh, "errors": len(bad), "failed": bad, "sheets": done[:20]}
