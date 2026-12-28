# -*- coding: utf-8 -*-
"""TRANG BỐC ĐIỆN và bản vẽ tuyến thi công, dựng từ dien.json và dien/<bộ>/<tờ>.json.

  dien/index.html    thiết lập và duyệt cả job: tờ, tỉ lệ, cao độ, số tầng · hạng mục bốc · câu cần người trả lời · bảng ký hiệu · khối lượng · tra cứu
  dien/<tờ>.html     bản vẽ + thiết bị, dây, mạch, tuyến thi công bấm được; đo tay (dài, diện tích, đếm, trừ)
  dien/<tờ>.pdf      cùng nội dung là chú thích PDF, mỗi loại một lớp bật tắt
  dien/<tờ>-<bộ>.dxf|dwg  bộ shop điện của tờ theo mẫu của nhà thầu: một tệp nhiều layout (electrical_shop + cad_shopdrawing_sheet)
  dien/cad.json      bảng kê bản shop: khổ, tỉ lệ, layout, tệp .dxf và .dwg của từng tờ
"""
from __future__ import annotations

import base64
import hashlib
import json
import time
from concurrent.futures import ProcessPoolExecutor

from . import parallel
from pathlib import Path

from . import cad_shopdrawing_sheet as sheet_cad
from . import electrical_job as ej
from .engines import PT_MM

HERE = Path(__file__).parent
KIND_COLOR = {"đèn": "#0B4FD9", "đèn thoát hiểm": "#3E8914", "ổ cắm": "#D00000", "công tắc": "#8A2BE2", "cảm biến": "#0E7C86", "tủ": "#0A2540", "cầu dao": "#C2187A", "hộp": "#7A0F2B",
              "loa": "#5E3FBE", "camera": "#134611", "đầu báo": "#D00000", "nút báo cháy": "#C2187A", "chuông còi báo cháy": "#7A0F2B", "đầu đọc thẻ": "#0E7C86", "ổ mạng điện thoại": "#5B9BF5", "kiểm soát cửa": "#8A2BE2"}
GREY = "#5C6795"
ROUTE = {"shop": ("Tuyến thi công", "#0B4FD9"), "new": ("Đề xuất nối thêm", "#C2187A"), "home": ("Tuyến về tủ", "#0A2540"), "wire": ("Dây trên bản vẽ", "#5B9BF5")}
SIDE_VI = {"new": "mới", "old": "cũ"}
DPI = 150


def _png(pix) -> str:
    return "data:image/png;base64," + base64.b64encode(pix.tobytes("png")).decode()


def _html(template: str, data: dict) -> str:
    text = (HERE / template).read_text(encoding="utf-8").replace("/*DO-TAY*/", (HERE / "do-tay.js").read_text(encoding="utf-8"), 1)
    return text.replace("/*DATA*/null", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"), 1)


def _crop(job: tuple) -> str:
    """Ảnh nhỏ quanh một ký hiệu cần người gọi tên, có khung đỏ."""
    import pymupdf
    pdf, box = job
    with pymupdf.open(pdf) as doc:
        page = doc[0]
        if page.rotation:
            page.remove_rotation()
        r = pymupdf.Rect(box)
        pad = max(38, 0.6 * max(r.width, r.height))
        page.draw_rect(r + (-3, -3, 3, 3), color=(0.816, 0, 0), width=1)
        return _png(page.get_pixmap(clip=(r + (-pad * 1.6, -pad, pad * 1.6, pad)) & page.rect, dpi=130))


def _cad() -> dict:
    """Lớp CAD của bản shop điện (`electrical.cad` trong profile): tên lớp, màu ACI, bề dày nét, lớp của từng loại thiết bị, ghi chú in ở layout."""
    from . import equipment
    return equipment.load_profile()["electrical"].get("cad") or {}


def _dxf(path: Path, s: dict, items: dict, page_pt: tuple, head: dict, opts: dict | None = None, nen: list | None = None, axes: tuple | None = None, walls: list | None = None) -> dict | None:
    """Bộ shop điện của tờ dạng DXF theo mẫu của nhà thầu: một tệp nhiều layout (bìa, danh mục, ký hiệu, bố trí thiết bị, phân line, ống + kéo dây, các phần).

    Việc dựng nằm ở `electrical_shop.build`; khổ giấy, tỉ lệ, khung tên theo `cad_shopdrawing_sheet`. Tờ không có gì để vẽ thì không ghi tệp và trả None.
    """
    from . import electrical_shop
    return electrical_shop.build(path, s, items, page_pt, head, opts, nen, axes, walls)


def _source(pdf: str, sha: str, limit_x: float) -> tuple:
    """(nét nền kiến trúc, trục, mặt tường) đọc từ tờ PDF thiết kế gốc, cùng hệ toạ độ với kết quả bốc điện."""
    import pymupdf

    from . import electrical_shop, equipment, extract
    cfg = equipment.load_profile()["electrical"]
    with pymupdf.open(pdf) as doc:
        page = doc[0]
        nen = electrical_shop.background(page, cfg, limit_x) if cfg["shop"]["background"].get("on", True) else []
        texts = extract.read_pdf(Path(pdf), sha=sha)["pages"][0]["items"]
        return nen, electrical_shop.grid_axes(texts, page.rect.width, page.rect.height), electrical_shop.wall_faces(page, cfg, limit_x)


def _annotate(out, page, s: dict, items: dict, ocgs: dict) -> None:
    import pymupdf
    rgb = lambda h: tuple(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))

    def put(a, layer, color, text, width):
        if layer not in ocgs:
            ocgs[layer] = out.add_ocg(layer, on=True)
        a.set_colors(stroke=rgb(color))
        a.set_border(width=width)
        a.set_opacity(0.6)
        a.set_info(title="lp-spec-qltk", subject=layer, content=text)
        a.set_oc(ocgs[layer])
        a.update()
    for rows, key in ((s["wires"], "wire"), ([q for q in s["shop"] if not q["new"]], "shop"), ([q for q in s["shop"] if q["new"]], "new"), (s["homes"], "home")):
        name, color = ROUTE[key]
        for q in rows:
            put(page.add_polyline_annot([pymupdf.Point(*p) for p in q["pts"]]), "Điện · " + name, color,
                f"{name} · {q['m']:.2f} m" + (f" · {q['circuit']}" if q.get("circuit") else "") + (f" · {q['to']}" if q.get("to") else "") + (f" · mã {q['code']}" if q.get("code") else ""), 2.5 if key != "wire" else 5)
    for d in s["devices"]:
        it = items[d["g"]]
        put(page.add_rect_annot(pymupdf.Rect(d["box"]) + (-1.5, -1.5, 1.5, 1.5)), "Điện · " + (it["kind"] or "chưa có tên"), KIND_COLOR.get(it["kind"], GREY), f"{it['name'] or 'chưa có tên'} · {it['by']}", 1.2)


def build_sheet(job_dir: str, key: str, sources: dict, head: dict, items: dict, rows: dict) -> dict:
    """sources = {bộ: đường dẫn PDF}; items = {nhóm: danh mục}; rows = {bộ: dòng tổng của tờ trong dien.json}."""
    import pymupdf

    from . import markcloud
    folder, out, ocgs, sides = Path(job_dir) / "dien", pymupdf.open(), {}, {}
    spent, clock = {"page": 0.0, "source": 0.0, "cad": 0.0, "write": 0.0}, time.perf_counter()

    def lap(name: str) -> None:                                         # cộng thời gian của khâu vừa xong
        nonlocal clock
        now = time.perf_counter()
        spent[name] += now - clock
        clock = now
    for side, pdf in sources.items():
        s = ej._json(folder / side / f"{key}.json")
        raw = ej._json(folder / "goc" / side / f"{key}.json")
        polys = {tuple(d["box"]): d["polys"] for d in raw["devices"]}
        s["devices"] = [{**d, "polys": polys[tuple(d["box"])]} for d in s["devices"]]
        page = markcloud._copy_page(out, Path(pdf))
        pix = page.get_pixmap(dpi=DPI, colorspace=pymupdf.csGRAY, annots=False)
        _annotate(out, page, s, items, ocgs)
        page.insert_text((14, 16), f"{head['no'].get(side) or key} · bộ {SIDE_VI[side]} · bốc điện sơ bộ từ PDF · tỉ lệ 1/{s['scale']} · tuyến thi công là đề xuất, chưa duyệt", fontname="lpuni", fontsize=9, color=markcloud.INK)
        lap("page")
        nen, axes, walls = _source(pdf, raw["sha"], (head.get("strip") or {}).get(side) or 1e9) if s["scale"] else ([], None, [])
        lap("source")
        cad = _dxf(folder / f"{key}-{side}.dxf", s, items, (page.rect.width, page.rect.height), {"no": head["no"].get(side) or key, "title": head["title"].get(side) or ""},
                   sheet_cad.sheet_options(head.get("cad") or {}, key, side), nen, axes, walls) if s["scale"] else None
        lap("cad")
        sides[side] = {**{k: v for k, v in s.items() if k not in ("devices", "schema")}, "devices": [{k: v for k, v in d.items() if k != "polys"} for d in s["devices"]],
                       "w": page.rect.width, "h": page.rect.height, "uid": f"{Path(job_dir).name}:{raw['sha'][:8]}", "img": _png(pix), "k": PT_MM / 1000 * (s["scale"] or 0), "row": rows[side], "cad": cad}
    out.save(folder / f"{key}.pdf", garbage=3, deflate=True)
    out.close()
    used = {d["g"] for s in sides.values() for d in s["devices"]}
    keep = ("id", "name", "en", "kind", "mount", "tag", "by", "no", "row", "height_mm", "thumb", "layer")
    data = {"key": key, "head": head, "items": {g: {k: items[g][k] for k in keep} for g in used}, "kindColor": KIND_COLOR, "grey": GREY, "route": ROUTE, "sides": sides}
    (folder / f"{key}.html").write_text(_html("dien-to.html", data), encoding="utf-8")
    lap("write")
    return {"key": key, "html": f"dien/{key}.html", "cad": {side: v["cad"] for side, v in sides.items() if v.get("cad")}, "spent": {k: round(v, 2) for k, v in spent.items()}}


# ------------------------------------------------------------------ bộ nhớ đệm theo tờ
CACHE_FILE = "cache.json"                                               # <job>/dien/cache.json: dấu của từng tờ ở lượt dựng gần nhất
CACHE_WHY = {"sheet": "dữ liệu bốc của tờ đổi", "options": "tên tờ hoặc thiết lập riêng của tờ đổi", "rules": "quy định đổi (tokens.json, du-an.json)", "library": "thư viện khối đổi",
             "code": "mã lõi dựng shop đổi", "missing": "chưa dựng hoặc thiếu tệp", "force": "người gọi yêu cầu dựng lại"}


def _mark(*chunks) -> str:
    h = hashlib.sha1()
    for c in chunks:
        h.update(c if isinstance(c, bytes) else json.dumps(c, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8"))
        h.update(b"\0")
    return h.hexdigest()[:16]


def shared_marks(dwg: bool = True) -> dict:
    """Dấu của những thứ dùng chung cho mọi tờ: quy định (tokens.json đã gộp du-an.json), thư viện khối, mã lõi. Một trong ba đổi thì mọi tờ phải dựng lại."""
    from .config import tokens
    prof = tokens()
    lib = sheet_cad.symbol_library(((prof.get("electrical") or {}).get("shop") or {}).get("symbols"))
    files = [p for p in ([lib, sheet_cad.legend_sidecar(lib)] if lib else []) if Path(p).is_file()]
    code = [HERE / n for n in ("electrical_view.py", "electrical_shop.py", "electrical_wall.py", "electrical_route.py", "shop_questions.py", "cad_shopdrawing_sheet.py", "dien-to.html", "do-tay.js")]
    return {"rules": _mark(prof.get("electrical"), prof.get("cad"), bool(dwg)), "library": _mark(*[Path(p).read_bytes() for p in files]),
            "code": _mark(*[p.read_bytes() for p in code if p.is_file()])}


def sheet_marks(job: Path, key: str, sides, head: dict, items: dict, rows: dict, shared: dict) -> dict:
    """Dấu của một tờ: dữ liệu bốc (tệp của tờ, danh mục thiết bị mà tờ dùng, dòng tổng), tên tờ và thiết lập riêng, cộng ba dấu dùng chung."""
    folder, data = Path(job) / "dien", []
    for side in sorted(sides):
        own = folder / side / f"{key}.json"
        data += [own.read_bytes() if own.is_file() else b"", (folder / "goc" / side / f"{key}.json").read_bytes() if (folder / "goc" / side / f"{key}.json").is_file() else b""]
        used = sorted({d["g"] for d in ej._json(own, {}).get("devices", [])})
        data += [{g: items.get(g) for g in used}, rows.get(side)]
    options = {side: sheet_cad.sheet_options(head.get("cad") or {}, key, side) for side in sorted(sides)}
    return {"sheet": _mark(*data), "options": _mark({k: v for k, v in head.items() if k != "cad"}, options), **shared}


def stale(job: Path, key: str, marks: dict, cache: dict, cad_rows: dict) -> str | None:
    """Vì sao tờ phải dựng lại (khoá của CACHE_WHY); None là dùng lại được: dấu trùng lượt trước và các tệp đã dựng còn đủ."""
    folder, old = Path(job) / "dien", cache.get(key)
    if not old or not all((folder / f"{key}{ext}").is_file() for ext in (".html", ".pdf")):
        return "missing"
    for r in cad_rows.get(key, []):
        if not (folder / r["dxf"]).is_file() or (r.get("dwg") and not (folder / r["dwg"]).is_file()):
            return "missing"
    return next((part for part in ("code", "rules", "library", "sheet", "options") if old.get(part) != marks[part]), None)


def build(job_dir, workers: int = 12, only=None, log=None, dwg: bool = True, force: bool = False) -> dict:
    """Dựng trang tờ và bản shop CAD. Tờ nào đầu vào không đổi so với lượt trước thì giữ nguyên tệp (bộ nhớ đệm `dien/cache.json`); `force` dựng lại hết các tờ được nêu.

    Kết quả có `cache`: số tờ dựng lại, số tờ dùng lại, lý do dựng lại của từng tờ, và `timing`: giây của từng khâu cộng trên mọi tờ đã dựng.
    """
    job, began = Path(job_dir), time.perf_counter()
    from . import config
    config.use_job(job)                                                 # gọi thẳng hàm này (không qua CLI, service) vẫn phải dùng quy định của hồ sơ: thiếu thì ra bản shop theo mặc định mà không báo gì
    d, meta = ej._json(job / "dien.json"), ej._json(job / "job.json")
    if not d:
        raise FileNotFoundError("chưa có dien.json, chạy bước dien trước")
    pairs, items = {p["key"]: p for p in ej._json(job / "pairs.json")["pairs"]}, {c["id"]: c for c in d["catalog"]}
    pdf = lambda side, key: str(Path(meta[side]) / pairs[key][side]["rel"])
    by = {}
    for s in d["sheets"]:
        by.setdefault(s["key"], {})[s["side"]] = s
    heads = {k: {"no": {s: pairs[k][s].get("drawing_no") or k for s in v}, "title": {s: pairs[k][s].get("title") or "" for s in v},
                 "strip": {s: pairs[k][s].get("strip_x0") for s in v}} for k, v in by.items()}
    skip = {k: d["answers"].get(k) or [] for k in ("off", "off_wire", "off_route")}      # trang tờ cũng không cộng mục đã bỏ ở trang thiết lập
    custom = sheet_cad.settings(job)                                                     # khổ, tỉ lệ, khung tên do người đặt cho cả hồ sơ hoặc từng tờ
    asked = [c for c in d["catalog"] if c["raw_row"] is None or c["status"] != "khớp"]
    asked_for = [k for k in by if not only or k in only]
    can_dwg = bool(dwg and sheet_cad.converter())
    cache, shared = ej._json(job / "dien" / CACHE_FILE, {}), shared_marks(can_dwg)
    cad_rows = {}
    for r in ej._json(job / "dien" / "cad.json", {}).get("sheets", []):
        cad_rows.setdefault(r["key"], []).append(r)
    marks = {k: sheet_marks(job, k, by[k], {**heads[k], "skip": skip, "cad": custom}, items, by[k], shared) for k in asked_for}
    why = {k: "force" if force else stale(job, k, marks[k], cache, cad_rows) for k in asked_for}
    todo = [k for k in asked_for if why[k]]
    workers = parallel.safe_workers(workers)                           # số tiến trình theo bộ nhớ còn cấp được, không theo số nhân
    if log:
        log(f"dựng {len(todo)} tờ, dùng lại {len(asked_for) - len(todo)} tờ, bằng {workers} tiến trình (bộ nhớ còn cấp được: {parallel.free_memory_gb() or 0:.1f} GB)")
        for part in CACHE_WHY:
            hit = [k for k in todo if why[k] == part]
            if hit:
                log(f"  {len(hit)} tờ dựng lại vì {CACHE_WHY[part]}: {', '.join(hit[:6])}{' …' if len(hit) > 6 else ''}")
    with parallel.pool(max(1, min(workers, len(todo) + len(asked)))) as ex:
        crops = ex.map(_crop, [(pdf(c["at"][0], c["at"][1]), c["at"][2]) for c in asked])     # guard: lỗi của tiến trình con về tới đây còn nguyên tên việc và chỗ hỏng
        sheets = list(ex.map(build_sheet, [str(job)] * len(todo), todo, [{s: pdf(s, k) for s in by[k]} for k in todo], [{**heads[k], "skip": skip, "cad": custom, "dwg": can_dwg} for k in todo], [items] * len(todo), [by[k] for k in todo]))
        crops = dict(zip([c["id"] for c in asked], crops))
    page = {"job": job.name, **{k: d[k] for k in ("sig", "answers", "catalog", "sheets", "legend", "questions", "answers_lost", "totals", "panels_moved", "skipped", "errors")}, "heads": heads, "crops": crops, "kindColor": KIND_COLOR, "grey": GREY,
            "shop_questions": __import__(f"{__package__}.shop_questions", fromlist=["questions"]).questions(job)}     # DI-38: câu còn thiếu của hồ sơ, trang chỉ hiển thị
    (job / "dien" / "index.html").write_text(_html("dien-index.html", page), encoding="utf-8")
    built = time.perf_counter()
    cad = write_cad_index(job, sheets, dwg)
    done = time.perf_counter()
    cache.update({k: marks[k] for k in todo})
    (job / "dien" / CACHE_FILE).write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    spent = {name: round(sum(s.get("spent", {}).get(name, 0) for s in sheets), 1) for name in ("page", "source", "cad", "write")}       # giây cộng trên các tiến trình, không phải giờ đồng hồ
    timing = {"wall_s": round(done - began, 1), "build_wall_s": round(built - began, 1), "dwg_wall_s": round(done - built, 1), "workers": workers, "sum_in_sheets_s": spent}
    info = {"built": len(todo), "reused": len(asked_for) - len(todo), "why": {k: why[k] for k in todo}, "reasons": {part: sum(1 for k in todo if why[k] == part) for part in CACHE_WHY if any(why[k] == part for k in todo)}}
    if log:
        log(f"xong {timing['wall_s']} s: dựng hình {timing['build_wall_s']} s, đổi DWG {timing['dwg_wall_s']} s; cộng trong các tờ: trang PDF {spent['page']} s, đọc nền {spent['source']} s, dựng CAD {spent['cad']} s, ghi trang {spent['write']} s")
    return {"file": "dien/index.html", "n_sheets": len(sheets), "n_asked": len(asked), "cache": info, "timing": timing,
            "cad": {**{k: cad[k] for k in ("n_dxf", "n_dwg", "n_layouts", "n_dims", "converter", "papers", "scales", "n_changed")}, "built": info["built"], "reused": info["reused"], "reasons": info["reasons"], "timing": timing}}


def write_cad_index(job: Path, sheets: list, dwg: bool = True) -> dict:
    """Đổi các bản shop .dxf vừa dựng sang .dwg (máy có AutoCAD) và ghi bảng kê dien/cad.json: khổ, tỉ lệ, layout, tệp của từng tờ.

    Chỉ dựng lại một phần tờ thì các tờ khác giữ nguyên dòng cũ trong bảng kê.
    """
    folder = Path(job) / "dien"
    rows = {(r["key"], r["side"]): r for r in ej._json(folder / "cad.json", {}).get("sheets", [])}
    fresh = [{"key": s["key"], "side": side, **c} for s in sheets for side, c in (s.get("cad") or {}).items()]
    for s in sheets:                                                   # tờ vừa dựng lại mà không còn bản shop (không có gì để vẽ): bỏ dòng cũ
        for side in ("new", "old"):
            if side not in (s.get("cad") or {}):
                rows.pop((s["key"], side), None)
    exe = sheet_cad.converter() if dwg else None
    made = sheet_cad.convert_many([(folder / r["dxf"], (folder / r["dxf"]).with_suffix(".dwg")) for r in fresh]) if exe else [None] * len(fresh)
    for r, out in zip(fresh, made):
        rows[(r["key"], r["side"])] = {**r, "dwg": out.name if out else None}
    data = sorted(rows.values(), key=lambda r: (r["key"], r["side"]))
    count = lambda field: {str(v): sum(1 for r in data if r[field] == v) for v in sorted({r[field] for r in data}, key=str)}
    out = {"schema": 2, "converter": str(exe) if exe else None, "n_dxf": len(data), "n_dwg": sum(1 for r in data if r.get("dwg")), "papers": count("paper"), "scales": count("scale"),
           "n_layouts": sum(len(r.get("layouts") or []) for r in data), "n_dims": sum(sum((r.get("dims") or {}).values()) for r in data),
           "n_changed": sum(1 for r in data if r["paper"] != r["design_paper"] or r["scale"] != r["design_scale"]), "sheets": data}
    (folder / "cad.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out
