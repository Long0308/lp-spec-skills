# -*- coding: utf-8 -*-
"""CHẠY CẢ HỒ SƠ bộ shop chữa cháy và ACMV: mỗi tờ thiết kế có số đo một tệp nhiều layout, dựng song song, đổi sang DWG, ghi bảng kê.

Đầu vào là kết quả bước khối lượng của hồ sơ (`<job>/tuyen/<bộ>/<khoá>.json`, `pairs.json`, `job.json`); PDF thiết kế gốc để đọc nền kiến trúc, lưới trục, mặt tường.
Đầu ra CHỈ nằm trong `<job>/shop/`:

  shop/<bộ môn>/<khoá>.dxf | .dwg         bộ shop của một tờ (bộ cũ: `<khoá>-old.dxf`); bộ môn là `fp` hoặc `acmv`
  shop/<bộ môn>.json                      bảng kê: khổ, tỉ lệ, layout, số tuyến, số kích thước, nhãn, mét ống, thiết bị, thời gian từng tờ; tờ bỏ qua kèm lý do

Không đọc ghi gì khác của hồ sơ. Tờ không có tuyến hay thiết bị của bộ môn thì bỏ qua và ghi lý do, không xuất tệp rỗng.

  sheets_of(job, discipline, side)       khoá các tờ có số đo của bộ môn
  build_sheet(job, discipline, key, side) dựng một tờ (chạy được trong tiến trình con)
  build(job, discipline, keys, side, workers, dwg, log)   cả hồ sơ: song song theo bộ nhớ, đổi DWG, ghi bảng kê
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from . import cad_shopdrawing_sheet as sheet
from . import config, mep_shop, parallel

DISCIPLINES = ("fp", "acmv")
SIDES = ("new", "old")


def _json(path: Path, default=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def _folder(job: Path, discipline: str) -> Path:
    return job / "shop" / discipline


def _stem(key: str, side: str) -> str:
    return key if side == "new" else f"{key}-{side}"


def sheets_of(job_dir, discipline: str, side: str = "new") -> list:
    """Khoá các tờ có số đo của bộ môn trong hồ sơ: tệp `tuyen/<bộ>/<khoá>.json` có nhóm khớp `mep_shop.disciplines.<bộ môn>.group`. Sắp theo khoá."""
    _check(discipline, side)
    job = Path(job_dir)
    group = mep_shop.shop_cfg(discipline)["d"]["group"]
    return sorted(f.stem for f in (job / "tuyen" / side).glob("*.json") if (_json(f) or {}).get("group") == group)


def _check(discipline: str, side: str) -> None:
    if discipline not in DISCIPLINES:
        raise ValueError(f"bộ môn '{discipline}' không có, chỉ có {list(DISCIPLINES)}")
    if side not in SIDES:
        raise ValueError(f"bộ '{side}' không có, chỉ có {list(SIDES)}")


def _source(pdf: Path, sha: str, qcfg: dict, cfg: dict, limit_x: float) -> tuple:
    """(nét nền kiến trúc, trục, mặt tường, khổ trang) đọc từ tờ PDF thiết kế gốc, cùng hệ toạ độ với tuyến đã đo (đã xoay về hướng nhìn)."""
    import pymupdf

    from . import electrical_shop, extract
    with pymupdf.open(pdf) as doc:
        page = doc[0]
        if page.rotation:
            page.remove_rotation()
        size = (page.rect.width, page.rect.height)
        nen = mep_shop.background(page, qcfg, cfg, limit_x) if cfg["background"].get("on", True) else []
        texts = extract.read_pdf(Path(pdf), sha=sha)["pages"][0]["items"]
        axes = electrical_shop.grid_axes(texts, *size)
        walls = electrical_shop.wall_faces(page, {"shop": cfg}, limit_x)
    return nen, axes, walls, size


def build_sheet(job_dir: str, discipline: str, key: str, side: str = "new") -> dict:
    """Dựng bộ shop của một tờ thiết kế. Trả một dòng bảng kê: {key, side, status: built | skipped, reason, seconds, ...số đo của mep_shop.build}.

    Bỏ qua (kèm lý do) khi: chưa có số đo của tờ, tờ thuộc bộ môn khác, tờ không có tuyến hay thiết bị của bộ môn, tờ không có tỉ lệ.
    Tệp ghi ở `<job>/shop/<bộ môn>/<khoá>.dxf` (bộ cũ: `<khoá>-old.dxf`).
    """
    _check(discipline, side)
    t0, job = time.perf_counter(), Path(job_dir)
    base = {"key": key, "side": side, "discipline": discipline}
    skipped = lambda why: {**base, "status": "skipped", "reason": why, "seconds": round(time.perf_counter() - t0, 1)}
    config.use_job(job)
    cfg = mep_shop.shop_cfg(discipline)
    s = _json(job / "tuyen" / side / f"{key}.json")
    if not s:
        return skipped(f"chưa có số đo tuyen/{side}/{key}.json: chạy bước khoi-luong trước")
    if s.get("group") != cfg["d"]["group"]:
        return skipped(f"tờ thuộc bộ môn '{s.get('group')}', bộ shop {discipline} chỉ dựng tờ '{cfg['d']['group']}'")
    if not s.get("scale"):
        return skipped("tờ chưa có tỉ lệ nên không chốt được layout")
    if not s.get("runs") and not s.get("dem"):
        return skipped("tờ không có tuyến ống, đầu phun hay thiết bị nào đã đo")
    pairs = {p["key"]: p for p in _json(job / "pairs.json")["pairs"]}
    row, meta = pairs[key][side], _json(job / "job.json")
    pdf = Path(meta[side]) / row["rel"]
    from . import equipment
    qcfg = equipment.load_profile()["quantity"]
    nen, axes, walls, size = _source(pdf, row["sha256"], qcfg, cfg, row.get("strip_x0") or 1e9)
    opts = sheet.sheet_options(sheet.settings(job), key, side)
    head = {"no": opts.get("no") or row.get("drawing_no") or key, "title": opts.get("title") or row.get("title") or ""}
    folder = _folder(job, discipline)
    folder.mkdir(parents=True, exist_ok=True)
    info = mep_shop.build(folder / f"{_stem(key, side)}.dxf", s, size, head, discipline, opts, nen, axes, walls)
    if info is None:
        return skipped("không có tuyến hay thiết bị nào của bộ môn để vẽ")
    return {**base, "status": "built", "reason": "", "seconds": round(time.perf_counter() - t0, 1), "head": head, "dwg": None, **{k: v for k, v in info.items() if k not in ("all_counters",)}}


def build(job_dir, discipline: str, keys: list | None = None, side: str = "new", workers: int = 3, dwg=True, log=None) -> dict:
    """Dựng bộ shop của nhiều tờ trong hồ sơ, ghi `<job>/shop/<bộ môn>.json`.

    keys: danh sách khoá tờ; bỏ trống là mọi tờ có số đo của bộ môn. workers: số tiến trình xin (lõi giảm theo bộ nhớ còn cấp được, `parallel.safe_workers`).
    dwg: True đổi mọi tệp vừa dựng sang .dwg (cần AutoCAD), False bỏ qua, số nguyên N thì đổi N tệp đầu. Đổi DWG chạy tối đa 3 tiến trình AutoCAD cùng lúc.
    Chỉ dựng lại một phần tờ thì các tờ khác giữ nguyên dòng cũ trong bảng kê. Trả tóm tắt: {file, discipline, side, n_built, n_skipped, skipped, n_dxf, n_dwg, n_layouts, n_dims, n_runs, total_m, heads, seconds}.
    """
    _check(discipline, side)
    t0, job = time.perf_counter(), Path(job_dir)
    config.use_job(job)
    todo = list(keys) if keys else sheets_of(job, discipline, side)
    free = parallel.free_memory_gb()
    workers = parallel.safe_workers(workers)
    if log:
        log(f"dựng {len(todo)} tờ {discipline} bằng {workers} tiến trình (bộ nhớ còn cấp được: {free or 0:.1f} GB)")
    rows = []
    if todo:
        with parallel.pool(max(1, min(workers, len(todo)))) as ex:
            rows = list(ex.map(build_sheet, [str(job)] * len(todo), [discipline] * len(todo), todo, [side] * len(todo)))
    built = [r for r in rows if r["status"] == "built"]
    exe = sheet.converter() if dwg else None
    pick = [] if not dwg or not exe else built if dwg is True else built[: int(dwg)]
    folder = _folder(job, discipline)
    made = sheet.convert_many([(folder / r["dxf"], (folder / r["dxf"]).with_suffix(".dwg")) for r in pick], workers=3) if pick else []
    for r, out in zip(pick, made):
        r["dwg"] = out.name if out else None
    summary_file = job / "shop" / f"{discipline}.json"
    old = {(r["key"], r["side"]): r for r in (_json(summary_file, {}) or {}).get("sheets", [])}
    for r in rows:                                                     # lượt này thay dòng cũ của chính tờ đó; tờ lượt này bỏ qua thì dòng cũ và tệp cũ bị dọn
        old.pop((r["key"], r["side"]), None)
        if r["status"] == "built":
            old[(r["key"], r["side"])] = r
        else:
            for ext in (".dxf", ".dwg"):
                (folder / f"{_stem(r['key'], r['side'])}{ext}").unlink(missing_ok=True)
    keep = sorted(old.values(), key=lambda r: (r["key"], r["side"]))
    skipped = [{"key": r["key"], "side": r["side"], "reason": r["reason"]} for r in rows if r["status"] == "skipped"]
    out = {"schema": 1, "discipline": discipline, "side": side, "converter": str(exe) if exe else None, "n_dxf": len(keep), "n_dwg": sum(1 for r in keep if r.get("dwg")),
           "n_layouts": sum(len(r.get("layouts") or []) for r in keep), "n_dims": sum(sum((r.get("dims") or {}).values()) for r in keep),
           "n_runs": sum(r["counts"]["runs"] for r in keep), "total_m": round(sum(r["total_m"] for r in keep), 2),
           "heads": {k: sum(r["heads"][k] for r in keep) for k in ("solid", "hollow")}, "skipped": skipped, "workers": workers,
           "seconds": round(time.perf_counter() - t0, 1), "sheets": keep}
    summary_file.parent.mkdir(parents=True, exist_ok=True)
    summary_file.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"file": f"shop/{discipline}.json", "discipline": discipline, "side": side, "n_built": len(built), "n_skipped": len(skipped), "skipped": skipped,
            **{k: out[k] for k in ("n_dxf", "n_dwg", "n_layouts", "n_dims", "n_runs", "total_m", "heads", "seconds", "converter")}}
