"""PDF bản vẽ → nhãn OCR + nét DXF có tọa độ CAD → overlay so với DWG.

Pipeline dùng chung cho mọi bộ môn (ACMV, FP, WD/WS, điện...). Phần riêng của
từng bộ môn nằm trong profiles/<bo-mon>.json: alias nhãn, System Type, layer DWG.

Lệnh con (chạy tuần tự, mỗi lệnh ghi JSON/receipt vào --out-dir):
  probe    Phân loại trang: raster/vector, số nét, lớp chữ, annot SHX, góc xoay.
  grid     Tìm bóng trục trong vùng --clip, đọc tên bằng RapidOCR, giải phép căn
           trục thẳng (X = ax*u + bx, Y = ay*v + by) từ tọa độ trục CAD.
  vectors  Xuất nét vector trong --clip ra DXF R12 (mm CAD nếu có registration,
           ngược lại mm giấy) + JSON đoạn thẳng theo layer màu/độ dày.
  ocr      Render --clip theo ô chồng mép, RapidOCR từng ô, đổi bbox về điểm trang
           và mm CAD, map nhãn theo profile.
  overlay  So đoạn PDF đã căn với hình học DWG (inventory ACadSharp) theo dung sai,
           báo tỷ lệ trùng theo layer và vẽ PNG chồng nét.

Tọa độ trang dùng hệ "displayed" của PyMuPDF (đã xoay theo page.rotation, X phải,
Y xuống). Interpreter cần pymupdf, rapidocr_onnxruntime, numpy, pillow
(SetupAgent: D:/61.SetupAgent/.runtime/pdf-cad-venv/Scripts/python.exe).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import sys
import time
from pathlib import Path

import pymupdf

SCRIPT_DIR = Path(__file__).resolve().parent
PROFILE_DIR = SCRIPT_DIR.parent / "profiles"
PT_TO_MM = 25.4 / 72.0


# ---------------------------------------------------------------- tiện ích chung

def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def load_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def open_page(pdf: Path, page_no: int):
    doc = pymupdf.open(pdf)
    if not 1 <= page_no <= len(doc):
        raise SystemExit(f"Trang {page_no} ngoài phạm vi 1..{len(doc)} của {pdf}")
    return doc, doc[page_no - 1]


def parse_clip(text: str | None, page) -> pymupdf.Rect:
    if not text:
        return pymupdf.Rect(page.rect)
    vals = [float(v) for v in text.split(",")]
    if len(vals) != 4:
        raise SystemExit("--clip cần 4 số x0,y0,x1,y1 theo điểm trang đã xoay")
    return pymupdf.Rect(*vals)


def load_profile(name_or_path: str | None) -> dict:
    if not name_or_path:
        return {}
    p = Path(name_or_path)
    if not p.exists():
        p = PROFILE_DIR / f"{name_or_path}.json"
    if not p.exists():
        raise SystemExit(f"Không thấy profile {name_or_path} (đã tìm {p})")
    prof = load_json(p)
    prof["_path"] = str(p)
    return prof


class Registration:
    """Phép căn trục thẳng: X = ax*u + bx, Y = ay*v + by (u,v điểm trang đã xoay)."""

    def __init__(self, data: dict | None):
        self.data = data
        if data:
            t = data["transform"]
            self.ax, self.bx, self.ay, self.by = t["ax"], t["bx"], t["ay"], t["by"]

    @property
    def active(self) -> bool:
        return self.data is not None

    def to_cad(self, u: float, v: float) -> tuple[float, float]:
        if not self.active:
            return u * PT_TO_MM, -v * PT_TO_MM  # mm giấy, Y lên
        return self.ax * u + self.bx, self.ay * v + self.by

    @classmethod
    def load(cls, path: str | None) -> "Registration":
        return cls(load_json(Path(path)) if path else None)


def rapid_engine():
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError as exc:  # fail fast, chỉ rõ cách sửa
        raise SystemExit("Thiếu rapidocr_onnxruntime. Dùng .runtime/pdf-cad-venv hoặc "
                         "pip install rapidocr_onnxruntime") from exc
    return RapidOCR()


def ocr_pixmap(engine, pix) -> list[tuple[list, str, float]]:
    import numpy as np
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    if pix.n == 4:
        img = img[:, :, :3]
    result, _ = engine(img[:, :, ::-1].copy())  # RGB -> BGR cho OpenCV
    return [(box, text, float(score)) for box, text, score in (result or [])]


def flatten_items(items, matrix) -> list[tuple[float, float, float, float]]:
    """Đổi các item của get_drawings thành đoạn thẳng theo điểm trang đã xoay."""
    segs = []

    def p(pt):
        q = pymupdf.Point(pt) * matrix
        return q.x, q.y

    for it in items:
        kind = it[0]
        if kind == "l":
            (x1, y1), (x2, y2) = p(it[1]), p(it[2])
            segs.append((x1, y1, x2, y2))
        elif kind == "c":
            pts = [p(it[i]) for i in range(1, 5)]
            prev = pts[0]
            for k in range(1, 9):
                t = k / 8
                mt = 1 - t
                x = mt**3 * pts[0][0] + 3 * mt * mt * t * pts[1][0] + 3 * mt * t * t * pts[2][0] + t**3 * pts[3][0]
                y = mt**3 * pts[0][1] + 3 * mt * mt * t * pts[1][1] + 3 * mt * t * t * pts[2][1] + t**3 * pts[3][1]
                segs.append((prev[0], prev[1], x, y))
                prev = (x, y)
        elif kind == "re":
            r = it[1]
            c = [p((r.x0, r.y0)), p((r.x1, r.y0)), p((r.x1, r.y1)), p((r.x0, r.y1))]
            for a, b in zip(c, c[1:] + c[:1]):
                segs.append((a[0], a[1], b[0], b[1]))
        elif kind == "qu":
            q = it[1]
            c = [p(q.ul), p(q.ur), p(q.lr), p(q.ll)]
            for a, b in zip(c, c[1:] + c[:1]):
                segs.append((a[0], a[1], b[0], b[1]))
    return segs


def layer_key(drawing) -> str:
    col = drawing.get("color")
    if not col:
        col = drawing.get("fill")
        prefix = "FILL"
    else:
        prefix = "PDF"
    if not col:
        return "PDF_NONE"
    if max(col) - min(col) < 0.02:
        c = f"K{col[0]:.2f}"
    else:
        c = "RGB" + "-".join(f"{v:.2f}" for v in col)
    w = drawing.get("width") or 0
    return f"{prefix}_{c}_W{w:.2f}"


def inside(seg, clip: pymupdf.Rect) -> bool:
    return (clip.x0 <= seg[0] <= clip.x1 and clip.y0 <= seg[1] <= clip.y1) or \
           (clip.x0 <= seg[2] <= clip.x1 and clip.y0 <= seg[3] <= clip.y1)


# ---------------------------------------------------------------- probe

def cmd_probe(args) -> dict:
    doc, page = open_page(args.pdf, args.page)
    drawings = page.get_drawings()
    words = page.get_text("words")
    sample = "".join(w[4] for w in words[:80])
    garbled = sum(ch in "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~" for ch in sample) / max(1, len(sample))
    res = {
        "pdf": str(args.pdf), "sha256": sha256(args.pdf), "page": args.page,
        "pages": len(doc), "rotation_deg": page.rotation,
        "displayed_size_pt": [page.rect.width, page.rect.height],
        "displayed_size_mm": [round(page.rect.width * PT_TO_MM, 1), round(page.rect.height * PT_TO_MM, 1)],
        "images": len(page.get_images()),
        "vector_paths": len(drawings),
        "vector_items": sum(len(d["items"]) for d in drawings),
        "words": len(words), "words_punctuation_ratio": round(garbled, 3),
        "shx_annots": sum(1 for a in (page.annots() or []) if "SHX" in (a.info.get("title", "") + a.info.get("subject", ""))),
    }
    if res["vector_items"] == 0:
        res["route"] = "raster: chỉ OCR nhãn, không có tỷ lệ để đo"
    elif res["words"] == 0 or garbled > 0.4:
        res["route"] = "vector + lớp chữ hỏng/thiếu: nét → DXF, chữ phải OCR"
    else:
        res["route"] = "vector + lớp chữ dùng được: nét → DXF, chữ lấy từ get_text"
    write_json(args.out_dir / "probe.json", res)
    return res


# ---------------------------------------------------------------- grid / registration

def normalize_label(texts: list[str]) -> str:
    s = "".join(texts).replace(" ", "").replace(",", ".").upper()
    s = s.rstrip(".")
    return s


def grid_cad_from_args(args) -> dict:
    if args.grid_cad:
        g = load_json(args.grid_cad)
        return {"x": {k.upper(): float(v) for k, v in g.get("x", {}).items()},
                "y": {k.upper(): float(v) for k, v in g.get("y", {}).items()}}
    if args.grid_from_inventory:
        fr = load_json(args.grid_from_inventory)["derived"]["frame"]
        return {"x": {k.upper(): float(v) for k, v in fr["gridX_dwg"].items()},
                "y": {k.upper(): float(v) for k, v in fr["gridY_dwg"].items()}}
    raise SystemExit("grid cần --grid-cad <json {x:{},y:{}}> hoặc --grid-from-inventory <ACMV_inventory.json>")


def fit_axis(pairs: list[tuple[float, float]]) -> dict:
    """Bình phương tối thiểu cad = a*page + b, kèm sai số leave-one-out."""
    n = len(pairs)
    mx = sum(p for p, _ in pairs) / n
    my = sum(c for _, c in pairs) / n
    sxx = sum((p - mx) ** 2 for p, _ in pairs)
    a = sum((p - mx) * (c - my) for p, c in pairs) / sxx
    b = my - a * mx
    loo = []
    if n >= 3:
        for i in range(n):
            rest = pairs[:i] + pairs[i + 1:]
            m2x = sum(p for p, _ in rest) / len(rest)
            m2y = sum(c for _, c in rest) / len(rest)
            s2 = sum((p - m2x) ** 2 for p, _ in rest)
            a2 = sum((p - m2x) * (c - m2y) for p, c in rest) / s2
            b2 = m2y - a2 * m2x
            loo.append(abs(a2 * pairs[i][0] + b2 - pairs[i][1]))
    return {"a": a, "b": b, "fit_residual_mm": [abs(a * p + b - c) for p, c in pairs], "leave_one_out_mm": loo}


def cmd_grid(args) -> dict:
    doc, page = open_page(args.pdf, args.page)
    clip = parse_clip(args.clip, page)
    cad = grid_cad_from_args(args)
    m = page.rotation_matrix
    engine = rapid_engine()
    bubbles = []
    for d in page.get_drawings():
        it, r = d["items"], d["rect"]
        if len(it) < 4 or not all(x[0] == "c" for x in it):
            continue
        if abs(r.width - r.height) > 0.5 or not args.bubble_min <= r.width <= args.bubble_max:
            continue
        c = pymupdf.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2) * m
        if not clip.contains(c):
            continue
        h = r.width / 2 + 2
        pix = page.get_pixmap(dpi=600, clip=pymupdf.Rect(c.x - h, c.y - h, c.x + h, c.y + h))
        lines = ocr_pixmap(engine, pix)
        label = normalize_label([t for _, t, _ in lines])
        bubbles.append({"u": round(c.x, 3), "v": round(c.y, 3), "diameter_pt": round(r.width, 2),
                        "ocr": [[t, round(s, 3)] for _, t, s in lines], "label": label})
    xs, ys = {}, {}
    for b in bubbles:
        if b["label"] in cad["x"]:
            xs.setdefault(b["label"], []).append(b["u"])
        elif b["label"] in cad["y"]:
            ys.setdefault(b["label"], []).append(b["v"])
    if len(xs) < 2 or len(ys) < 2:
        write_json(args.out_dir / "grid-bubbles.json", {"bubbles": bubbles, "matched_x": xs, "matched_y": ys})
        raise SystemExit(f"Cần ≥2 trục mỗi chiều; đọc được X={list(xs)} Y={list(ys)}. Xem grid-bubbles.json")
    px = [(sum(v) / len(v), cad["x"][k]) for k, v in sorted(xs.items())]
    py = [(sum(v) / len(v), cad["y"][k]) for k, v in sorted(ys.items())]
    fx, fy = fit_axis(px), fit_axis(py)
    nominal = args.scale * PT_TO_MM if args.scale else None
    res = {
        "schema": "pdf-to-cad-registration-v1",
        "pdf": str(args.pdf), "sha256": sha256(args.pdf), "page": args.page,
        "coordinates": "displayed PDF points (rotated), u right, v down -> CAD mm, Y up",
        "clip_pt": [clip.x0, clip.y0, clip.x1, clip.y1],
        "grid_x": {k: {"u_pt": sum(v) / len(v), "bubbles": len(v), "cad_mm": cad["x"][k]} for k, v in sorted(xs.items())},
        "grid_y": {k: {"v_pt": sum(v) / len(v), "bubbles": len(v), "cad_mm": cad["y"][k]} for k, v in sorted(ys.items())},
        "transform": {"ax": fx["a"], "bx": fx["b"], "ay": fy["a"], "by": fy["b"]},
        "scale_mm_per_pt": {"x": fx["a"], "y": -fy["a"],
                            "uniformity_pct": abs(fx["a"] + fy["a"]) / abs(fx["a"]) * 100},
        "nominal_mm_per_pt": nominal,
        "fit_residual_mm": {"x": fx["fit_residual_mm"], "y": fy["fit_residual_mm"]},
        "leave_one_out_mm": {"x": fx["leave_one_out_mm"], "y": fy["leave_one_out_mm"]},
        "limits": ["Phép căn trục thẳng: giả định trang và CAD không xoay lệch nhau ngoài bội số 90° đã khử bởi page.rotation.",
                   "Sai số leave-one-out chỉ có khi một chiều có ≥3 trục.",
                   "Mỗi bản vẽ/revision mới phải căn lại."],
        "bubbles": bubbles,
    }
    write_json(args.out_dir / "registration.json", res)
    return {k: res[k] for k in ("grid_x", "grid_y", "scale_mm_per_pt", "nominal_mm_per_pt",
                                "fit_residual_mm", "leave_one_out_mm")}


# ---------------------------------------------------------------- vectors → DXF

def write_dxf(path: Path, layers: dict[str, list], texts: list[dict]) -> None:
    out = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009", "9", "$INSUNITS", "70", "4",
           "0", "ENDSEC", "0", "SECTION", "2", "TABLES", "0", "TABLE", "2", "LAYER", "70", str(len(layers) + 1)]
    names = list(layers) + (["PDF_OCR"] if texts else [])
    for i, name in enumerate(names):
        out += ["0", "LAYER", "2", name, "70", "0", "62", str(1 + i % 254), "6", "CONTINUOUS"]
    out += ["0", "ENDTAB", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"]
    for name, segs in layers.items():
        for x1, y1, x2, y2 in segs:
            out += ["0", "LINE", "8", name, "10", f"{x1:.3f}", "20", f"{y1:.3f}", "30", "0",
                    "11", f"{x2:.3f}", "21", f"{y2:.3f}", "31", "0"]
    for t in texts:
        out += ["0", "TEXT", "8", "PDF_OCR", "10", f"{t['x']:.3f}", "20", f"{t['y']:.3f}", "30", "0",
                "40", f"{t['h']:.3f}", "1", t["text"]]
    out += ["0", "ENDSEC", "0", "EOF"]
    path.write_text("\n".join(out) + "\n", encoding="ascii", errors="replace")


def cmd_vectors(args) -> dict:
    doc, page = open_page(args.pdf, args.page)
    clip = parse_clip(args.clip, page)
    reg = Registration.load(args.registration)
    m = page.rotation_matrix
    layers: dict[str, list] = {}
    for d in page.get_drawings():
        key = layer_key(d)
        if key.startswith("FILL") and not args.include_fills:
            continue
        for s in flatten_items(d["items"], m):
            if not inside(s, clip):
                continue
            a = reg.to_cad(s[0], s[1])
            b = reg.to_cad(s[2], s[3])
            if a == b:
                continue
            layers.setdefault(key, []).append((a[0], a[1], b[0], b[1]))
    texts = []
    if args.ocr_json:
        for lab in load_json(args.ocr_json)["labels"]:
            texts.append({"x": lab["cad_xy"][0], "y": lab["cad_xy"][1], "h": lab.get("cad_height_mm") or 100,
                          "text": lab["text"]})
    stem = args.out_dir / "pdf-vectors"
    write_dxf(stem.with_suffix(".dxf"), layers, texts)
    summary = {name: {"segments": len(segs),
                      "length_mm": round(sum(math.hypot(x2 - x1, y2 - y1) for x1, y1, x2, y2 in segs), 1)}
               for name, segs in sorted(layers.items(), key=lambda kv: -len(kv[1]))}
    res = {"schema": "pdf-to-cad-vectors-v1", "pdf": str(args.pdf), "sha256": sha256(args.pdf), "page": args.page,
           "clip_pt": [clip.x0, clip.y0, clip.x1, clip.y1], "units": "CAD mm" if reg.active else "paper mm, Y up",
           "registration": args.registration, "dxf": str(stem.with_suffix(".dxf")),
           "segments": sum(len(v) for v in layers.values()), "ocr_texts": len(texts), "layers": summary}
    write_json(stem.with_suffix(".json"), res)
    write_json(args.out_dir / "pdf-segments.json", {k: v for k, v in layers.items()})
    return {k: res[k] for k in ("units", "segments", "ocr_texts")} | {"top_layers": dict(list(summary.items())[:12])}


# ---------------------------------------------------------------- OCR theo ô

def tile_positions(length: int, tile: int, overlap: int) -> list[int]:
    if length <= tile:
        return [0]
    pos = list(range(0, length - tile + 1, tile - overlap))
    if pos[-1] != length - tile:
        pos.append(length - tile)
    return pos


def map_label(text: str, profile: dict, registry=None) -> dict:
    t = text.upper().replace("×", "X")
    if profile.get("discipline") == "ACMV":
        # RAD-300x200 on a Revit sheet is a rectangular size. Leave equipment IDs intact.
        t = re.sub(r"\b([A-Z]{2,6})\s*[-–]\s*(?=\d{2,4}\s*X\s*\d{2,4}\b)", r"\1 ", t)
    for rule in profile.get("label_rules", []):
        mt = re.search(rule["pattern"], t)
        if not mt:
            continue
        alias = mt.group(rule.get("alias_group", 1))
        info = profile.get("aliases", {}).get(alias, {})
        size = rule.get("size", "").format(*mt.groups()) if rule.get("size") else None
        result = {"alias": alias, "code": info.get("code"), "system_type": info.get("system_type"),
                  "size": size, "rule": rule.get("name")}
        if registry is not None:
            result.update(registry.resolve(alias, info, profile.get("discipline", "")))
        return result
    return {}


def cmd_ocr(args) -> dict:
    registry = None
    profile = load_profile(args.profile)
    if getattr(args, "template_registry", None):
        from template_registry import TemplateRegistry, template_system_names
        registry = TemplateRegistry(load_json(args.template_registry), args.discipline_scope or "",
                                    template_system_names(args.template_snapshot))
        validation = registry.validate_profile(profile)
        sources = [Path(args.template_registry), Path(profile["_path"])]
        if args.template_snapshot:
            sources.append(Path(args.template_snapshot))
        validation["source_sha256"] = {str(path): sha256(path) for path in sources}
        report = args.out_dir / "template-resolution.json"
        protected = sources + [Path(p) for p in (getattr(args, "pdf", None), getattr(args, "registration", None)) if p]
        if any(report.resolve() == src.resolve() or
               (report.exists() and src.exists() and report.samefile(src)) for src in protected):
            raise ValueError("Template validation report must differ from every input")
        write_json(report, validation)
        if validation["blocked_count"]:
            raise SystemExit("Template aliases unresolved. See template-resolution.json before running OCR")
    elif getattr(args, "discipline_scope", None) or getattr(args, "template_snapshot", None):
        raise SystemExit("--discipline-scope and --template-snapshot require --template-registry")
    doc, page = open_page(args.pdf, args.page)
    clip = parse_clip(args.clip, page)
    reg = Registration.load(args.registration)
    engine = rapid_engine()
    zoom = args.dpi / 72.0
    w_px, h_px = int(clip.width * zoom), int(clip.height * zoom)
    raw = []
    t0 = time.time()
    for top in tile_positions(h_px, args.tile_px, args.overlap_px):
        for left in tile_positions(w_px, args.tile_px, args.overlap_px):
            tclip = pymupdf.Rect(clip.x0 + left / zoom, clip.y0 + top / zoom,
                                 clip.x0 + min(left + args.tile_px, w_px) / zoom,
                                 clip.y0 + min(top + args.tile_px, h_px) / zoom)
            pix = page.get_pixmap(dpi=args.dpi, clip=tclip)
            for box, text, score in ocr_pixmap(engine, pix):
                us = [tclip.x0 + p[0] / zoom for p in box]
                vs = [tclip.y0 + p[1] / zoom for p in box]
                raw.append({"text": text.strip(), "score": round(score, 3),
                            "bbox_pt": [min(us), min(vs), max(us), max(vs)]})
    # khử trùng ở vùng chồng mép: giữ bản điểm cao hơn khi trùng chữ và chồng bbox
    raw.sort(key=lambda r: -r["score"])
    labels = []
    for r in raw:
        if r["score"] < args.min_score or not r["text"]:
            continue
        b = r["bbox_pt"]
        dup = False
        for k in labels:
            kb = k["bbox_pt"]
            ix = max(0, min(b[2], kb[2]) - max(b[0], kb[0]))
            iy = max(0, min(b[3], kb[3]) - max(b[1], kb[1]))
            area = (b[2] - b[0]) * (b[3] - b[1]) or 1
            if ix * iy / area > 0.5:
                dup = True
                break
        if dup:
            continue
        cu, cv = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        x, y = reg.to_cad(cu, cv)
        hh = abs(reg.ay) * (b[3] - b[1]) if reg.active else (b[3] - b[1]) * PT_TO_MM
        lab = dict(r, cad_xy=[round(x, 1), round(y, 1)], cad_height_mm=round(hh, 1))
        lab.update(map_label(r["text"], profile, registry))
        labels.append(lab)
    labels.sort(key=lambda l: (l["bbox_pt"][1], l["bbox_pt"][0]))
    res = {"schema": "pdf-to-cad-ocr-v1", "engine": "rapidocr_onnxruntime", "pdf": str(args.pdf),
           "sha256": sha256(args.pdf), "page": args.page, "dpi": args.dpi, "tile_px": args.tile_px,
           "overlap_px": args.overlap_px, "clip_pt": [clip.x0, clip.y0, clip.x1, clip.y1],
           "profile": profile.get("_path"), "registration": args.registration,
           "seconds": round(time.time() - t0, 1), "raw_count": len(raw), "labels": labels}
    if registry is not None:
        res["template_resolution"] = validation
    write_json(args.out_dir / "ocr-labels.json", res)
    with open(args.out_dir / "ocr-labels.csv", "w", newline="", encoding="utf-8-sig") as f:
        wr = csv.writer(f)
        wr.writerow(["text", "score", "u_pt", "v_pt", "cad_x", "cad_y", "alias", "code", "system_type", "size"])
        for l in labels:
            wr.writerow([l["text"], l["score"], round((l["bbox_pt"][0] + l["bbox_pt"][2]) / 2, 2),
                         round((l["bbox_pt"][1] + l["bbox_pt"][3]) / 2, 2), *l["cad_xy"],
                         l.get("alias"), l.get("code"), l.get("system_type"), l.get("size")])
    mapped = [l for l in labels if l.get("system_type")] if registry is not None else [l for l in labels if l.get("code")]
    by_code: dict[str, int] = {}
    for l in mapped:
        by_code[l["code"]] = by_code.get(l["code"], 0) + 1
    return {"raw": len(raw), "labels": len(labels), "mapped_to_system": len(mapped), "by_code": by_code,
            "seconds": res["seconds"]}


# ---------------------------------------------------------------- overlay với DWG

def dwg_segments(inventory: dict, layer_filter: list[str]) -> dict[str, list]:
    out: dict[str, list] = {}
    for layer, ents in inventory["geometryByLayer"].items():
        short = layer.split("$")[-1]
        if layer_filter and short not in layer_filter:
            continue
        for e in ents:
            if e.get("t") == "LINE":
                out.setdefault(short, []).append((e["x1"], e["y1"], e["x2"], e["y2"]))
            elif e.get("t") == "LWPOLYLINE":
                pts = e["pts"] + ([e["pts"][0]] if e.get("closed") else [])
                for a, b in zip(pts, pts[1:]):
                    out.setdefault(short, []).append((a[0], a[1], b[0], b[1]))
    return out


class SegIndex:
    def __init__(self, segs: list, cell: float):
        self.cell, self.segs, self.grid = cell, segs, {}
        for i, (x1, y1, x2, y2) in enumerate(segs):
            for gx in range(int(math.floor(min(x1, x2) / cell)), int(math.floor(max(x1, x2) / cell)) + 1):
                for gy in range(int(math.floor(min(y1, y2) / cell)), int(math.floor(max(y1, y2) / cell)) + 1):
                    self.grid.setdefault((gx, gy), []).append(i)

    def near(self, x: float, y: float, tol: float) -> bool:
        gx, gy = int(math.floor(x / self.cell)), int(math.floor(y / self.cell))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for i in self.grid.get((gx + dx, gy + dy), ()):
                    if seg_dist(x, y, self.segs[i]) <= tol:
                        return True
        return False


def seg_dist(px, py, s) -> float:
    x1, y1, x2, y2 = s
    dx, dy = x2 - x1, y2 - y1
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((px - x1) * dx + (py - y1) * dy) / L))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def samples(segs, step):
    for x1, y1, x2, y2 in segs:
        n = max(1, int(math.hypot(x2 - x1, y2 - y1) / step))
        for k in range(n + 1):
            t = k / n
            yield x1 + t * (x2 - x1), y1 + t * (y2 - y1)


def cmd_overlay(args) -> dict:
    pdf_layers = load_json(args.segments)
    inv = load_json(args.inventory)
    profile = load_profile(args.profile)
    dwg_filter = list(profile.get("dwg_layers", {}).keys())
    dwg = dwg_segments(inv, dwg_filter)
    if not dwg:
        raise SystemExit("Không có đoạn DWG nào khớp layer trong profile.dwg_layers")
    all_dwg = [s for v in dwg.values() for s in v]
    dwg_idx = SegIndex(all_dwg, max(args.tol * 4, 100))
    xs = [c for s in all_dwg for c in (s[0], s[2])]
    ys = [c for s in all_dwg for c in (s[1], s[3])]
    box = (min(xs) - args.margin, min(ys) - args.margin, max(xs) + args.margin, max(ys) + args.margin)

    def in_box(s):
        return box[0] <= s[0] <= box[2] and box[1] <= s[1] <= box[3]

    pdf_stats, pdf_in = {}, []
    layer_re = re.compile(args.pdf_layer) if args.pdf_layer else None
    for name, segs in pdf_layers.items():
        if layer_re and not layer_re.search(name):
            continue
        segs = [tuple(s) for s in segs if in_box(s)]
        if not segs:
            continue
        pts = list(samples(segs, args.step))
        hit = sum(1 for x, y in pts if dwg_idx.near(x, y, args.tol))
        pdf_stats[name] = {"segments": len(segs), "samples": len(pts), "on_dwg_pct": round(100 * hit / len(pts), 1)}
        pdf_in.extend(segs)
    pdf_idx = SegIndex(pdf_in, max(args.tol * 4, 100))
    dwg_stats = {}
    tot_hit = tot = 0
    for name, segs in dwg.items():
        pts = list(samples(segs, args.step))
        hit = sum(1 for x, y in pts if pdf_idx.near(x, y, args.tol))
        tot_hit, tot = tot_hit + hit, tot + len(pts)
        dwg_stats[name] = {"segments": len(segs), "samples": len(pts), "covered_by_pdf_pct": round(100 * hit / len(pts), 1)}
    res = {"schema": "pdf-to-cad-overlay-v1", "segments": args.segments, "inventory": args.inventory,
           "inventory_sha256": sha256(Path(args.inventory)), "profile": profile.get("_path"),
           "tolerance_mm": args.tol, "sample_step_mm": args.step, "window_mm": [round(v, 1) for v in box],
           "pdf_layer_filter": args.pdf_layer,
           "dwg_covered_by_pdf_pct": round(100 * tot_hit / max(1, tot), 1),
           "dwg_layers": dwg_stats,
           "pdf_layers": dict(sorted(pdf_stats.items(), key=lambda kv: -kv[1]["samples"])),
           "limits": ["So hình chiếu 2D trong dung sai; không chứng minh hệ, kích thước hay kết nối.",
                      "DWG lấy LINE/LWPOLYLINE của layer trong profile; HATCH/LEADER/TEXT bỏ qua.",
                      "Nét nền kiến trúc làm chỉ số cao giả: lọc --pdf-layer về layer MEP và luôn chạy "
                      "đối chứng lệch (--control-shift) để biết khoảng phân biệt."]}
    if args.control_shift:
        ctrl = {}
        for sh in args.control_shift:
            shifted = [(x1 + sh, y1 + sh, x2 + sh, y2 + sh) for x1, y1, x2, y2 in pdf_in]
            idx = SegIndex(shifted, max(args.tol * 4, 100))
            h = n = 0
            for segs in dwg.values():
                for x, y in samples(segs, args.step):
                    n += 1
                    h += idx.near(x, y, args.tol)
            ctrl[str(sh)] = round(100 * h / max(1, n), 1)
        res["control_shift_covered_pct"] = ctrl
        res["discrimination_pct_points"] = round(res["dwg_covered_by_pdf_pct"] - max(ctrl.values()), 1)
    write_json(args.out_dir / "overlay.json", res)
    if args.png:
        render_overlay(args.out_dir / "overlay.png", box, pdf_in, dwg, profile)
        res["png"] = str(args.out_dir / "overlay.png")
    keys = ("tolerance_mm", "pdf_layer_filter", "dwg_covered_by_pdf_pct", "control_shift_covered_pct",
            "discrimination_pct_points", "dwg_layers")
    return {k: res[k] for k in keys if k in res}


def render_overlay(path: Path, box, pdf_segs, dwg, profile) -> None:
    from PIL import Image, ImageDraw
    W = 2000
    sx = W / (box[2] - box[0])
    H = int((box[3] - box[1]) * sx)
    img = Image.new("RGB", (W, H), "white")
    dr = ImageDraw.Draw(img)

    def P(x, y):
        return (x - box[0]) * sx, H - (y - box[1]) * sx

    # DWG = dải màu nhạt rộng bên dưới; PDF = nét đen mảnh bên trên.
    # Nét đen nằm trong dải màu là trùng, nét đen trơ trọi hoặc dải màu không có nét đen là lệch.
    colors = profile.get("dwg_layers", {})
    for name, segs in dwg.items():
        rgb = colors.get(name, {}).get("rgb", [11, 79, 217])
        col = tuple(int(c + (255 - c) * 0.55) for c in rgb)
        for x1, y1, x2, y2 in segs:
            dr.line([P(x1, y1), P(x2, y2)], fill=col, width=7)
    for x1, y1, x2, y2 in pdf_segs:
        dr.line([P(x1, y1), P(x2, y2)], fill=(10, 37, 64), width=1)
    img.save(path)


# ---------------------------------------------------------------- CLI

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p, pdf=True):
        if pdf:
            p.add_argument("pdf", type=Path)
            p.add_argument("--page", type=int, default=1)
            p.add_argument("--clip", help="x0,y0,x1,y1 theo điểm trang đã xoay (mặc định cả trang)")
        p.add_argument("--out-dir", type=Path, required=True)

    p = sub.add_parser("probe"); common(p)
    p = sub.add_parser("grid"); common(p)
    p.add_argument("--grid-cad", type=Path, help='JSON {"x":{"C":0,"B":7250},"y":{"2.2":2264.715}}')
    p.add_argument("--grid-from-inventory", type=Path, help="inventory ACadSharp có derived.frame.gridX_dwg/gridY_dwg")
    p.add_argument("--bubble-min", type=float, default=10.0)
    p.add_argument("--bubble-max", type=float, default=20.0)
    p.add_argument("--scale", type=float, help="tỷ lệ bản vẽ danh nghĩa, ví dụ 50 cho 1:50 (chỉ để đối chiếu)")
    p = sub.add_parser("vectors"); common(p)
    p.add_argument("--registration", help="registration.json từ lệnh grid")
    p.add_argument("--ocr-json", help="ocr-labels.json để ghi TEXT vào DXF")
    p.add_argument("--include-fills", action="store_true")
    p = sub.add_parser("ocr"); common(p)
    p.add_argument("--registration")
    p.add_argument("--profile", help="tên profile trong profiles/ hoặc đường dẫn JSON")
    p.add_argument("--template-registry", type=Path, help="DI registry; enable guarded System Type resolution")
    p.add_argument("--discipline-scope", help="M/F/P/E/C or ACMV/FP/WD/WS/ELEC, required with registry")
    p.add_argument("--template-snapshot", type=Path, help="exact names JSON or read-only template TSV")
    p.add_argument("--dpi", type=int, default=300)
    p.add_argument("--tile-px", type=int, default=2000)
    p.add_argument("--overlap-px", type=int, default=200)
    p.add_argument("--min-score", type=float, default=0.5)
    p = sub.add_parser("overlay"); common(p, pdf=False)
    p.add_argument("--segments", required=True, help="pdf-segments.json từ lệnh vectors (đã căn)")
    p.add_argument("--inventory", required=True, help="inventory DWG từ ACadSharp (geometryByLayer)")
    p.add_argument("--profile", required=True)
    p.add_argument("--tol", type=float, default=30.0)
    p.add_argument("--step", type=float, default=50.0)
    p.add_argument("--margin", type=float, default=500.0)
    p.add_argument("--png", action="store_true")
    p.add_argument("--pdf-layer", help="regex chọn layer PDF đem so, ví dụ 'K0.00_W0.(84|30|12)'")
    p.add_argument("--control-shift", type=float, nargs="*", default=[100.0, 300.0],
                   help="đối chứng: dịch nét PDF các khoảng mm này và đo lại (mặc định 100 300)")

    args = ap.parse_args(argv)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    fn = {"probe": cmd_probe, "grid": cmd_grid, "vectors": cmd_vectors, "ocr": cmd_ocr, "overlay": cmd_overlay}[args.cmd]
    print(json.dumps(fn(args), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
