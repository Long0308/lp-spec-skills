# -*- coding: utf-8 -*-
"""Khối lượng từ CAD, bước `khoi-luong-cad`: mét nét theo lớp và số khối (block) trong Model của từng cặp .dwg / .dxf.

  cad.json (cặp tệp) -> maiyulao-cad `measure --only lengths | blocks` -> khoi_luong_cad.json · khoi-luong-cad.html

Đơn vị lấy từ khai báo của tệp ($INSUNITS). Tệp không khai đơn vị thì giữ số theo đơn vị bản vẽ và gắn cờ, không tự coi là mm.
Số này là MÉT NÉT của cả Model: tuyến vẽ hai mép (ống gió, thang máng) đếm cả hai mép, Model chứa nhiều tờ thì gộp cả, xref chưa tải thì thiếu.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import engines, ext_revision, quantity
from .config import Skip, tokens

JSON, HTML = "khoi_luong_cad.json", "khoi-luong-cad.html"
PAGE = Path(__file__).with_name("khoi-luong-cad.html")
_ANON = re.compile(r"^\*|^_|^A\$C[0-9A-F]+$", re.I)            # khối vô danh, mũi tên kích thước
_RUN = re.compile(r"WIRE|CABLE|CONDUIT|(^|[-_ ])(ONG|DAY|MANG)([-_ ]|$)", re.I)      # lớp tuyến mà mẫu của phần PDF chưa có: dây điện, tên lớp tiếng Việt


def measure(path: Path) -> dict:
    a = engines._maiyulao(["measure", str(path), "--layout", "Model", "--only", "lengths"])
    b = a if "error" in a else engines._maiyulao(["measure", str(path), "--layout", "Model", "--only", "blocks"])
    if "error" in b:
        return {"error": b["error"]}
    k = (a.get("units") or {}).get("to_meters") if a.get("units_source") == "insunits" else None
    layers, blocks = Counter(), Counter()
    for r in a.get("by_layer") or []:
        layers[quantity.base_layer(r["layer"])] += (r.get("total_length") or 0) * (k or 1)
    for r in b.get("by_block") or []:
        name = quantity.base_layer(r["block"])
        if not _ANON.search(name):
            blocks[name] += r["count"]
    return {"error": "", "unit": "m" if k else "", "layers": {n: round(v, 3) for n, v in layers.items() if v > 0}, "blocks": dict(blocks), "partial": bool(a.get("degraded") or b.get("degraded"))}


def run(job_dir, workers: int = 4, **_kw) -> dict:
    job = Path(job_dir)
    if not (job / "cad.json").is_file():
        raise Skip("hai thư mục không có tệp .dwg / .dxf nào")
    if ext_revision.maiyulao_exe() is None:
        raise Skip("chưa cài maiyulao-cad — " + ext_revision.maiyulao_install_hint())
    cad, cfg = json.loads((job / "cad.json").read_text(encoding="utf-8")), tokens()["quantity"]
    need = sorted({(s, r[s]) for r in cad["files"] for s in ("old", "new") if r[s]})
    with ThreadPoolExecutor(max(1, min(workers, 6))) as ex:
        got = dict(zip(need, ex.map(lambda x: measure(Path(cad[x[0]]) / x[1]), need)))
    files, errors = [], []
    for r in cad["files"]:
        side = {s: got[(s, r[s])] for s in ("old", "new") if r[s]}
        errors += [f"{r['key']} ({s}): {d['error']}" for s, d in side.items() if d["error"]]
        ok = {s: d for s, d in side.items() if not d["error"]}
        units = {d["unit"] for d in ok.values()}
        rows = lambda part: [[n, ok["old"][part].get(n, 0) if "old" in ok else None, ok["new"][part].get(n, 0) if "new" in ok else None] for n in sorted({n for d in ok.values() for n in d[part]})]
        files.append({"key": r["key"], "group": r["group"], "status": r["status"], "old": r["old"], "new": r["new"], "split": r["matched_by"] == "tach_to",
                      "unit": "m" if units == {"m"} else "khác đơn vị" if len(units) > 1 else "chưa khai đơn vị", "partial": any(d["partial"] for d in ok.values()),
                      "error": "; ".join(d["error"] for d in side.values() if d["error"])[:300],
                      "layers": [[*x, quantity.is_candidate(x[0], cfg) or bool(_RUN.search(x[0]))] for x in rows("layers")], "blocks": rows("blocks")})
    res = {"job": job.name, "old": cad["old"], "new": cad["new"], "files": files}
    (job / JSON).write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    (job / HTML).write_text(PAGE.read_text(encoding="utf-8").replace("/*DATA*/null", json.dumps(res, ensure_ascii=False).replace("</", "<\\/"), 1), encoding="utf-8")
    return {"file": JSON, "html": HTML, "n_files": len(files), "n_no_unit": sum(f["unit"] != "m" for f in files if not f["error"]), "errors": errors[:5], "n_errors": len(errors)}
