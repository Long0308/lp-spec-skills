# -*- coding: utf-8 -*-
"""Đọc nguồn của bước `mat-bang`: DWG, DXF (maiyulao-cad, không mở AutoCAD) hoặc PDF, ra CÙNG một danh sách thực thể ở mm.

  read(path, prof)      -> {"path_used", "entities", "files", "warnings", "layers"}
  frames(ents, prof)    -> khung bộ môn, điểm gốc, phép dời về một mặt bằng TOP
  place(ents, frames)   -> dời từng thực thể về TOP, ghi khung của nó

Thực thể: {"t" loại, "lop", "mau", "net" kiểu nét hoặc None, "p" [(x, y)], "chu", "cao", "goc", "khoi" [tên block], "chen" [handle INSERT],
"id" handle, "bb" (x0, y0, x1, y1), "nen" (từ xref / nền), "hatch", "dai"}. Đọc hình học là việc của `engines` và `fastpdf`; ở đây chỉ đổi khuôn.
"""
from __future__ import annotations

import hashlib
import math
import re
import tempfile
from pathlib import Path

from . import caddiff, engines, extract, fastpdf

CAD = (".dwg", ".dxf")
TEXTS = ("TEXT", "MTEXT", "ATTRIB", "MULTILEADER")
LINES = ("LINE", "LWPOLYLINE", "POLYLINE")


def sha256(path: Path) -> str:
    return extract.sha256_of(Path(path))


def bbox(points) -> tuple:
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def centre(b) -> tuple:
    return (b[0] + b[2]) / 2, (b[1] + b[3]) / 2


def inside(b, p, grow: float = 0.0) -> bool:
    return b[0] - grow <= p[0] <= b[2] + grow and b[1] - grow <= p[1] <= b[3] + grow


def gap_to_box(b, p) -> float:
    return math.hypot(max(b[0] - p[0], 0.0, p[0] - b[2]), max(b[1] - p[1], 0.0, p[1] - b[3]))


# ------------------------------------------------------------------ CAD

def clean_text(s: str) -> str:
    """Bỏ mã định dạng MTEXT; chỉ giải mã VNI khi chữ còn nằm trọn trong bảng 8 bit. `caddiff.clean_text` luôn giải mã, nên chữ đã là Unicode bị đổi nghĩa:
    "THOÁT NƯỚC" thành "THỐT NƯỚC" (OÁ của Unicode trùng mã Ố của VNI)."""
    if any(ord(c) > 0xFF for c in s):
        return " ".join(caddiff._MT.sub(" ", s.replace("\\P", "\n")).split())
    return caddiff.clean_text(s)


def layer_table(path: Path) -> dict:
    """{lớp: {"net": kiểu nét, "mau": ACI}} — thứ `maiyulao-cad query` không trả. DXF đọc thẳng; DWG đổi sang DXF tạm bằng `annotate --allow-lossy`
    (bản ghi không có thân DXF bị bỏ, không ảnh hưởng bảng lớp). Lỗi trả {"error"}."""
    import logging

    import ezdxf
    logging.getLogger("ezdxf").setLevel(logging.ERROR)
    path = Path(path)
    with tempfile.TemporaryDirectory(prefix="lpspec_net_", ignore_cleanup_errors=True) as tmp:
        src = path
        if path.suffix.lower() == ".dwg":
            src = Path(tmp) / "bang-lop.dxf"
            d = engines._maiyulao(["annotate", str(path), "--out", str(src), "--allow-lossy"])
            if not src.is_file():
                return {"error": d.get("error") or "không đổi được DWG sang DXF để lấy bảng lớp"}
        try:
            doc = ezdxf.readfile(str(src))
        except (OSError, ezdxf.DXFError) as exc:
            return {"error": f"ezdxf không đọc được bảng lớp: {type(exc).__name__}: {exc}"}
        table = {la.dxf.name: {"net": la.dxf.linetype, "mau": abs(la.dxf.color)} for la in doc.layers}
        own = {e.dxf.handle: e.dxf.linetype for e in doc.modelspace() if e.dxf.hasattr("linetype") and e.dxf.linetype.upper() not in ("BYLAYER", "BYBLOCK")}
    return {"layers": table, "own": own}


def from_cad(path: Path, linetypes: bool = True) -> dict:
    path = Path(path)
    q = engines._maiyulao(["query", str(path), "--layout", "Model", "--include-points", "--include-hidden", "--limit", "0"])
    if "error" in q:
        raise RuntimeError(q["error"])
    return convert_cad(q, path, layer_table(path) if linetypes else {"error": "không yêu cầu đọc kiểu nét"})


def convert_cad(q: dict, path: Path, table: dict) -> dict:
    units, warn = q.get("units") or {}, []
    k = units.get("to_mm") if units.get("units_source") == "insunits" else None
    if k is None:
        k = 1.0
        warn.append({"ma": "don_vi", "chu": "tệp không khai đơn vị ($INSUNITS): đang coi 1 đơn vị là 1 mm"})
    if q.get("degraded") or q.get("degraded_reasons"):
        warn.append({"ma": "doc_thieu", "chu": f"bộ đọc CAD báo thiếu dữ liệu: {q.get('degraded_reasons')}"})
    layers, own = table.get("layers") or {}, table.get("own") or {}
    if table.get("error"):
        warn.append({"ma": "kieu_net", "chu": f"không có kiểu nét: {table['error']}"})
    ents, xrefs = [], set()
    for e in q.get("entities") or []:
        pts = [(p[0] * k, p[1] * k) for p in e.get("points") or []]
        b = tuple(v * k for v in e["bbox"]) if e.get("bbox") else (bbox(pts) if pts else None)
        if b is None:
            continue
        lay, under = e.get("layer") or "", e.get("source_document_id", 0) != 0
        if under and e.get("block_path"):
            xrefs.add(e["block_path"][0])
        h = e.get("hatch")
        ents.append({"t": e["etype"], "lop": lay, "mau": e.get("aci"), "net": own.get(e.get("handle_hex")) or (layers.get(lay) or {}).get("net"), "p": pts,
                     "chu": clean_text(e["text"]) if e.get("text") else "", "cao": (e.get("height") or 0.0) * k, "goc": e.get("rotation_deg") or 0.0,
                     "khoi": e.get("block_path") or [], "chen": e.get("insert_handle_path") or [], "id": e.get("handle_hex") or "", "bb": b, "nen": under,
                     "hatch": {"mau": h["pattern"]["name"], "dac": h["pattern"]["is_solid"],
                               "vong": [[(p[0] * k, p[1] * k) for p in lp["points"]] for lp in h.get("boundary_loops") or [] if len(lp.get("points") or []) >= 3]} if h else None,
                     "dai": (e.get("length") or 0.0) * k, "kin": bool(e.get("closed"))})
    files = [{"vai": "ban-ve", "ten": path.name, "sha256": sha256(path), "byte": path.stat().st_size}]
    for name in sorted(xrefs):                                        # nền kiến trúc: tệp cùng tên cạnh bản vẽ hoặc trong thư mục con một cấp
        hit = next((p for s in CAD for p in (path.parent / f"{name}{s}", *path.parent.glob(f"*/{_glob(name)}{s}")) if p.is_file()), None)
        files.append({"vai": "nen", "ten": hit.name if hit else name, "sha256": sha256(hit) if hit else None, "byte": hit.stat().st_size if hit else None})
    return {"path_used": "cad-khong-mo-autocad", "entities": ents, "files": files, "warnings": warn, "layers": layers}


def _glob(name: str) -> str:
    return re.sub(r"([\[\]*?])", r"[\1]", name)


# ------------------------------------------------------------------ PDF

def from_pdf(path: Path, prof: dict, page: int = 1, mm_pt: float | None = None) -> dict:
    """Một trang PDF: chữ có toạ độ (extract, kể cả chú thích SHX), nét thẳng nhìn thấy được (fastpdf.segments), màu, lớp, đường tròn, vùng tô (get_cdrawings).

    PDF không có block: nét không thẳng gom thành cụm bằng electrical.clusters, mỗi cụm đóng vai một block để bảng ký hiệu dùng chung."""
    import pymupdf

    from . import electrical as el
    path, warn = Path(path), []
    if not 1 <= page:
        raise ValueError("số trang tính từ 1")
    with pymupdf.open(path) as doc:
        if page > doc.page_count:
            raise ValueError(f"tệp chỉ có {doc.page_count} trang")
        pg = doc[page - 1]
        items = extract.read_page(pg)["items"]
        mm = mm_pt or prof["pdf"].get("mm_moi_pt")
        if not mm:
            mm = _scale_text(items)
            if mm is None:
                raise ValueError("PDF không cho biết tỉ lệ: khai pdf.mm_moi_pt trong hồ sơ hoặc truyền mm_pt (1:50 là 17.639)")
            warn.append({"ma": "ti_le", "chu": f"tỉ lệ PDF lấy theo chữ trên trang: 1 điểm = {mm:.3f} mm"})
        rot, h = pg.rotation_matrix, pg.rect.height
        P = lambda x, y: ((lambda q: (q.x * mm, (h - q.y) * mm))(pymupdf.Point(x, y) * rot))
        straight = {_key(s) for s in fastpdf.segments(pg, prof["pdf"].get("net_ngan_nhat_pt", 1.0)).tolist()}
        ents, strokes = [], []
        for n, d in enumerate(pg.get_cdrawings()):
            col, lay = d.get("color") or d.get("fill"), d.get("layer") or ""
            rgb = "#%02X%02X%02X" % tuple(round(c * 255) for c in col) if col else None
            base = {"lop": lay, "mau": rgb, "net": (d.get("dashes") or "").strip() or None, "chu": "", "cao": 0.0, "goc": 0.0, "khoi": [], "chen": [], "nen": False, "hatch": None, "kin": False}
            curve = [it for it in d["items"] if it[0] == "c"]
            for i, it in enumerate(d["items"]):
                if it[0] == "l" and d["type"] != "f" and _key((*it[1], *it[2])) in straight:
                    a, b = P(*it[1]), P(*it[2])
                    ents.append({**base, "t": "LINE", "p": [a, b], "id": f"{n}.{i}", "bb": bbox([a, b]), "dai": math.dist(a, b)})
            if curve:
                pts = [P(*q) for it in curve for q in _bezier(it)]
                b = bbox(pts)
                ring = math.dist(pts[0], pts[-1]) < 0.05 * max(b[2] - b[0], 1e-6) and abs((b[2] - b[0]) - (b[3] - b[1])) < 0.05 * max(b[2] - b[0], 1e-6)
                kind = "HATCH" if d["type"] == "f" else "CIRCLE" if ring else "ARC"
                ents.append({**base, "t": kind, "p": pts, "id": f"{n}.c", "bb": b, "kin": ring, "dai": sum(math.dist(p, q) for p, q in zip(pts, pts[1:])),
                             "hatch": {"mau": "SOLID", "dac": True, "vong": [pts]} if kind == "HATCH" else None})
                strokes.append(len(ents) - 1)
        if strokes:
            boxes = [{"box": tuple(v / mm for v in ents[i]["bb"]), "pts": ents[i]["p"], "layer": ents[i]["lop"], "fill": ents[i]["t"] == "HATCH"} for i in strokes]
            for c, group in enumerate(el.clusters(boxes, 0.8)):
                for j in group:
                    ents[strokes[j]]["khoi"], ents[strokes[j]]["chen"] = [f"cum-{c}"], [f"cum-{c}"]
        for n, it in enumerate(items):
            a, b = P(it[1], it[2]), P(it[3], it[4])
            bb = bbox([a, b])
            ents.append({"t": "TEXT", "lop": "", "mau": None, "net": None, "p": [centre(bb)], "chu": extract.clean(str(it[0])).strip(), "cao": min(bb[2] - bb[0], bb[3] - bb[1]),
                         "goc": 90.0 if bb[3] - bb[1] > 1.5 * (bb[2] - bb[0]) else 0.0, "khoi": [], "chen": [], "id": f"chu-{n}", "bb": bb, "nen": False, "hatch": None, "dai": 0.0, "kin": False})
    if not any(e["lop"] for e in ents):
        warn.append({"ma": "pdf_khong_lop", "chu": "PDF không còn lớp CAD: hệ chỉ gán được theo màu nét (khoá mau_rgb của luật hệ)"})
    return {"path_used": "pdf", "entities": ents, "files": [{"vai": "ban-ve", "ten": path.name, "sha256": sha256(path), "byte": path.stat().st_size, "trang": page}],
            "warnings": warn, "layers": {}}


def _key(s) -> tuple:
    a, b = (round(s[0], 1), round(s[1], 1)), (round(s[2], 1), round(s[3], 1))
    return (a, b) if a <= b else (b, a)


def _bezier(it, n: int = 6) -> list:
    a, b, c, d = it[1:5]
    return [tuple((1 - t) ** 3 * a[k] + 3 * (1 - t) ** 2 * t * b[k] + 3 * (1 - t) * t * t * c[k] + t ** 3 * d[k] for k in (0, 1)) for t in (i / n for i in range(n + 1))]


def _scale_text(items: list) -> float | None:
    found = {int(m.group(1)) for it in items if (m := re.search(r"\b1\s*[:/]\s*(20|25|30|40|50|75|100|125|150|200)\b", str(it[0])))}
    return found.pop() * 25.4 / 72 if len(found) == 1 else None


def read(path, prof: dict, page: int = 1, mm_pt: float | None = None, linetypes: bool = True) -> dict:
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"không thấy tệp: {path}")
    ext = path.suffix.lower()
    if ext in CAD:
        return from_cad(path, linetypes)
    if ext == ".pdf":
        return from_pdf(path, prof, page, mm_pt)
    raise ValueError(f"chỉ đọc .dwg, .dxf, .pdf; nhận {ext or 'tệp không có đuôi'}")


# ------------------------------------------------------------------ khung bộ môn

def frames(ents: list, prof: dict) -> tuple[list, dict, list]:
    """([khung], {"can", "tang", "chu"} đọc từ chữ, [cảnh báo]). Khung: {"ten", "bo_mon", "bb", "goc", "goc_ten", "doi", "doi_ghi_chu", "khop_ghi_chu", "id"}.

    Bản vẽ không có khung (hoặc hồ sơ không khai lớp khung) thì cả Model là một khung không dời. Khung chuẩn là khung có ghi chú không dời; không khung nào ghi
    thì lấy khung đầu tiên có điểm gốc, theo thứ tự trên xuống, trái sang."""
    k, warn = prof["khung"], []
    top = [e for e in ents if not e["khoi"] and not e["nen"]]
    on = lambda e, rx: bool(rx) and re.search(rx, e["lop"]) is not None
    boxes = [e for e in top if on(e, k["lop_khung"]) and e["t"] in ("LWPOLYLINE", "POLYLINE") and (e["kin"] or (e["p"] and math.dist(e["p"][0], e["p"][-1]) < 1))]
    texts = [e for e in top if e["t"] in TEXTS and e["chu"]]
    who = {"can": "", "tang": None, "chu": ""}
    if not boxes:
        warn.append({"ma": "khong_khung", "chu": "không thấy khung bộ môn: coi cả Model là một mặt bằng, không dời"})
        whole = bbox([q for e in ents for q in (e["bb"][:2], e["bb"][2:])]) if ents else (0, 0, 0, 0)
        out = [{"id": "", "ten": "", "bo_mon": "", "bb": whole, "goc": None, "goc_ten": "", "doi": (0.0, 0.0), "doi_ghi_chu": None, "khop_ghi_chu": None}]
        _who(texts, k, who)
        return out, who, warn
    out = []
    for e in sorted(boxes, key=lambda e: (-round(e["bb"][3]), round(e["bb"][0]))):
        titles = [x for x in texts if on(x, k["lop_tieu_de"]) and inside(e["bb"], centre(x["bb"]))]
        disc = next(((d["ma"], x["chu"]) for d in k["bo_mon"] for x in titles if re.search(d["rx"], x["chu"], re.I)), ("", ""))
        note = None
        for x in titles:
            if (m := re.search(k["doi_rx"], x["chu"])):
                note = (float(m["x"]), float(m["y"]))
            elif re.search(k["khong_doi_rx"], x["chu"]):
                note = (0.0, 0.0)
        ring = next((x for x in top if on(x, k["lop_goc"]) and x["t"] == "CIRCLE" and inside(e["bb"], centre(x["bb"]))), None)
        name = next((x["chu"] for x in texts if on(x, k["lop_goc"]) and inside(e["bb"], centre(x["bb"]))), "")
        _who(titles, k, who)
        if not disc[0]:
            warn.append({"ma": "khung_la", "chu": f"khung {e['id']} không khớp bộ môn nào trong hồ sơ: {[x['chu'] for x in titles][:4]}"})
        out.append({"id": e["id"], "ten": disc[1], "bo_mon": disc[0], "bb": e["bb"], "goc": centre(ring["bb"]) if ring else None, "goc_ten": name, "doi": None, "doi_ghi_chu": note, "khop_ghi_chu": None})
    ref = next((f for f in out if f["doi_ghi_chu"] == (0.0, 0.0) and f["goc"]), None) or next((f for f in out if f["goc"]), None)
    for f in out:
        if f["goc"] and ref:
            f["doi"] = (ref["goc"][0] - f["goc"][0], ref["goc"][1] - f["goc"][1])
            if f["doi_ghi_chu"]:
                f["khop_ghi_chu"] = math.dist(f["doi"], f["doi_ghi_chu"]) <= 1.0
                if not f["khop_ghi_chu"]:
                    warn.append({"ma": "doi_lech", "chu": f"khung {f['bo_mon'] or f['id']}: phép dời đo được {_xy(f['doi'])} khác ghi chú {_xy(f['doi_ghi_chu'])}"})
        elif f["doi_ghi_chu"]:
            f["doi"] = f["doi_ghi_chu"]
            warn.append({"ma": "thieu_goc", "chu": f"khung {f['bo_mon'] or f['id']} không có điểm gốc: dời theo ghi chú trên bản vẽ"})
        else:
            f["doi"] = (0.0, 0.0)
            warn.append({"ma": "thieu_goc", "chu": f"khung {f['bo_mon'] or f['id']} không có điểm gốc lẫn ghi chú dời: để nguyên chỗ, không chồng được lên khung khác"})
    return out, who, warn


def _xy(p) -> str:
    return f"({p[0]:.0f}, {p[1]:.0f})"


def _who(texts: list, k: dict, who: dict) -> None:
    for x in texts:
        if not who["can"] and (m := re.search(k["ma_can_rx"], x["chu"])):
            who["can"], who["chu"] = m["can"].strip(), x["chu"]
        if who["tang"] is None and (m := re.search(k["tang_rx"], x["chu"])):
            who["tang"] = int(m["tang"])


def place(ents: list, fr: list) -> tuple[list, int]:
    """(thực thể đã dời về TOP kèm chỉ số khung `k`, số thực thể nằm ngoài mọi khung)."""
    out, lost = [], 0
    for e in ents:
        c = centre(e["bb"])
        i = next((i for i, f in enumerate(fr) if inside(f["bb"], c)), None)
        if i is None:
            lost += 1
            continue
        dx, dy = fr[i]["doi"]
        if dx or dy:
            mv = lambda q: (q[0] + dx, q[1] + dy)
            e = {**e, "p": [mv(q) for q in e["p"]], "bb": (e["bb"][0] + dx, e["bb"][1] + dy, e["bb"][2] + dx, e["bb"][3] + dy)}
            if e["hatch"]:
                e["hatch"] = {**e["hatch"], "vong": [[mv(q) for q in v] for v in e["hatch"]["vong"]]}
        e["k"] = i
        out.append(e)
    return out, lost


def digest(*parts) -> str:
    return hashlib.sha1("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:12]
