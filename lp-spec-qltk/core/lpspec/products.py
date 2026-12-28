"""SẢN PHẨM XEM của một job, dựng hàng loạt sau bước so-sanh (không so lại bản vẽ):

    build_split   PDF hai bên toàn tờ: bản CŨ | bản MỚI + bảng thay đổi     -> <job>/pdf_split/
    build_cards   thẻ từng điểm: ảnh cắt cũ | mới + mây + chữ "đổi gì"      -> <job>/pdf_cards/, <job>/cards/, so-sanh-tung-diem.html
    build_cloud   mây đánh dấu ngay trên tờ MỚI và tờ CŨ + bảng kê điểm         -> <job>/pdf_cloud/
    build_all     cả ba

Dùng từ dòng lệnh (`python -m lpspec --job <job> hai-ben | the | san-pham`), từ API (`POST /jobs/{job}/products/{loại}`)
hoặc gọi thẳng hàm. Chạy lại thì bỏ qua file đã có, trừ khi force=True.
"""
from __future__ import annotations

import json
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

from . import parallel
from pathlib import Path

from .config import Skip
from .pipeline import safe_name


def _split_one(old_pdf: str, new_pdf: str, out_path: str, pair: dict) -> dict:
    """Trong tiến trình con: một cặp -> một file. Lỗi trả về dạng chữ, không làm sập cả lô."""
    from . import splitpdf
    t0 = time.perf_counter()
    try:
        res = splitpdf.write_split_pdf(old_pdf, new_pdf, out_path, pair)
        res.update({"key": pair["key"], "error": "", "seconds": round(time.perf_counter() - t0, 2)})
        return res
    except Exception as exc:                             # ghi lại theo từng tờ rồi chạy tiếp
        return {"key": pair["key"], "error": f"{type(exc).__name__}: {exc}", "seconds": round(time.perf_counter() - t0, 2)}


def _cards_one(args) -> dict:
    pair, old_root, new_root, job = args
    from . import cards
    t = time.perf_counter()
    try:
        r = cards.build_pair(pair, old_root, new_root, job)
    except Exception as exc:
        r = {"key": pair["key"], "error": f"{type(exc).__name__}: {exc}", "n_cards": 0}
    r["seconds"] = round(time.perf_counter() - t, 1)
    return r


def _load(job_dir: Path) -> tuple[dict, list]:
    pairs_path = job_dir / "pairs.json"
    if not pairs_path.is_file():
        raise FileNotFoundError(f"không thấy {pairs_path} — chạy bước so-sanh trước")
    return (json.loads((job_dir / "job.json").read_text(encoding="utf-8")),
            json.loads(pairs_path.read_text(encoding="utf-8"))["pairs"])


def _pick(pairs: list, only) -> list:
    todo = [p for p in pairs if p.get("old") and p.get("new") and (p.get("diff") or {}).get("text") and not p["diff"].get("error")]
    if only:
        want = set(only)
        missing = want - {p["key"] for p in todo}
        if missing:
            raise KeyError(f"khoá không có trong job hoặc không có kết quả so sánh: {', '.join(sorted(missing))}")
        todo = [p for p in todo if p["key"] in want]
    return todo


def _rest(job_dir: Path, pairs: list, only) -> list:
    """Tờ kiến trúc đã có PDF cũ | mới kèm mây và ghi chú của bước kien-truc: không dựng bộ thứ hai với cách đếm điểm khác. Muốn dựng thì chỉ đích danh (`--only`)."""
    todo = _pick(pairs, only)
    rest = todo if only else [p for p in todo if not (job_dir / "pdf_kien_truc" / f"{safe_name(p['key'])}.pdf").is_file()]
    if todo and not rest:
        raise Skip("mọi tờ đã có PDF cũ | mới kèm mây của bước kien-truc, xem pdf_kien_truc/")
    return rest


def build_split(job_dir: Path, workers: int = 6, only=None, force: bool = False, log=print) -> dict:
    import pymupdf
    job_dir = Path(job_dir)
    meta, pairs = _load(job_dir)
    todo = _rest(job_dir, pairs, only)
    out_dir = job_dir / "pdf_split"
    out_dir.mkdir(exist_ok=True)
    t0, results, jobs = time.perf_counter(), {}, []
    for p in todo:
        out_path = out_dir / f"{safe_name(p['key'])}.pdf"
        if out_path.is_file() and not force:
            try:
                with pymupdf.open(out_path) as doc:
                    results[p["key"]] = {"key": p["key"], "error": "", "pages": len(doc), "n_numbered": None,
                                         "bytes": out_path.stat().st_size, "skipped": True}
                continue
            except Exception:                            # file cũ không mở được thì làm lại
                pass
        jobs.append((str(Path(meta["old"]) / p["old"]["rel"]), str(Path(meta["new"]) / p["new"]["rel"]), str(out_path), p))
    log(f"[hai-ben] {len(todo)} cặp · làm mới {len(jobs)} · bỏ qua {len(todo) - len(jobs)} file đã có")
    if jobs:
        with parallel.pool(max(1, workers)) as ex:
            futs = [ex.submit(_split_one, *j) for j in jobs]
            for i, f in enumerate(as_completed(futs), 1):
                r = f.result()
                results[r["key"]] = r
                if i % 20 == 0 or i == len(futs):
                    log(f"  [hai-ben] {i}/{len(futs)}  {time.perf_counter() - t0:6.1f}s")
    errors = [r for r in results.values() if r["error"]]
    ok = [r for r in results.values() if not r["error"]]
    index_path, index = out_dir / "index.json", {}
    if index_path.is_file():                              # giữ mục của các khoá không chạy lần này
        try:
            index = {e["key"]: e for e in json.loads(index_path.read_text(encoding="utf-8")) if (out_dir / e["file"]).is_file()}
        except (ValueError, KeyError, TypeError):
            index = {}
    for r in ok:
        entry = {"key": r["key"], "file": f"{safe_name(r['key'])}.pdf", "pages": r["pages"], "n_numbered": r["n_numbered"], "bytes": r["bytes"]}
        if r.get("skipped") and r["key"] in index:
            entry["n_numbered"] = index[r["key"]].get("n_numbered")
        index[r["key"]] = entry
    for r in errors:
        index.pop(r["key"], None)
    order = {p["key"]: i for i, p in enumerate(pairs)}
    entries = sorted(index.values(), key=lambda e: order.get(e["key"], 1 << 30))
    index_path.write_text(json.dumps(entries, ensure_ascii=False, indent=1), encoding="utf-8")
    fresh = [r for r in ok if not r.get("skipped")]
    log(f"hai-ben: {len(ok)} file đạt ({len(ok) - len(fresh)} đã có), {len(errors)} lỗi, {time.perf_counter() - t0:.1f}s · "
        f"{sum(e['bytes'] for e in entries) / 1048576:.1f} MB -> {out_dir}")
    for r in errors:
        log(f"   LỖI {r['key']} {r['error']}")
    return {"ok": len(ok), "fresh": len(fresh), "errors": [{"key": r["key"], "error": r["error"]} for r in errors],
            "n_files": len(entries), "seconds": round(time.perf_counter() - t0, 1),
            "files": {r["key"]: f"pdf_split/{safe_name(r['key'])}.pdf" for r in ok}}


def _drop_stale(out_dir: Path, index: dict) -> None:
    """Tờ không còn điểm thay đổi thì xoá PDF của lần dựng trước: để lại là người xem tưởng tờ vẫn đổi."""
    from .pipeline import safe_name
    for key, r in index.items():
        if r.get("error"):
            (out_dir / f"{safe_name(key)}.pdf").unlink(missing_ok=True)


def build_cards(job_dir: Path, workers: int = 8, only=None, force: bool = False, log=print) -> dict:
    from . import cards
    job_dir = Path(job_dir)
    meta, pairs = _load(job_dir)
    todo = _rest(job_dir, pairs, only)
    (job_dir / "cards").mkdir(exist_ok=True)
    idx_path = job_dir / "cards" / "index.json"
    index = json.loads(idx_path.read_text(encoding="utf-8")) if idx_path.is_file() else {}
    if not force:
        todo = [p for p in todo if not (index.get(p["key"], {}).get("pdf") and (job_dir / index[p["key"]]["pdf"]).is_file())
                and not index.get(p["key"], {}).get("error")]
    log(f"[the] {len(todo)} cặp cần dựng · {workers} tiến trình")
    t0, done = time.perf_counter(), 0
    if todo:
        with parallel.pool(max(1, workers)) as ex:
            futs = [ex.submit(_cards_one, (p, meta["old"], meta["new"], str(job_dir))) for p in todo]
            for f in as_completed(futs):
                r = f.result()
                index[r["key"]] = r
                done += 1
                if r["error"]:
                    log(f"  [the] bỏ qua {r['key']}: {r['error']}")
                if done % 20 == 0 or done == len(todo):
                    idx_path.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
                    log(f"  [the] {done}/{len(todo)}  {time.perf_counter() - t0:6.1f}s")
    idx_path.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    _drop_stale(job_dir / "pdf_cards", index)
    page = cards.write_gallery(job_dir, index, pairs)
    ok = [r for r in index.values() if not r.get("error") and r.get("n_cards")]
    log(f"the: {len(ok)} tờ có thẻ · {sum(r['n_cards'] for r in ok)} điểm · "
        f"{sum(1 for r in index.values() if r.get('error'))} tờ không có thẻ · {page.name} · {time.perf_counter() - t0:.1f}s")
    return {"sheets": len(ok), "points": sum(r["n_cards"] for r in ok),
            "skipped": [{"key": k, "error": r["error"]} for k, r in index.items() if r.get("error")],
            "page": page.name, "seconds": round(time.perf_counter() - t0, 1),
            "files": {r["key"]: r["pdf"] for r in ok}}


def _cloud_one(args) -> dict:
    pair, old_root, new_root, job, eq_old, eq_new = args
    from . import markcloud
    t = time.perf_counter()
    try:
        r = markcloud.build_pair(pair, old_root, new_root, job, eq_old, eq_new)
    except Exception as exc:
        r = {"key": pair["key"], "error": f"{type(exc).__name__}: {exc}", "n_points": 0}
    r["seconds"] = round(time.perf_counter() - t, 1)
    return r


def build_cloud(job_dir: Path, workers: int = 6, only=None, force: bool = False, log=print) -> dict:
    """Mây đánh dấu trên PDF cho mọi cặp có thay đổi. Có equipment.json thì mỗi điểm được gắn mã thiết bị gần nhất."""
    job_dir = Path(job_dir)
    meta, pairs = _load(job_dir)
    todo = _rest(job_dir, pairs, only)
    out_dir = job_dir / "pdf_cloud"
    out_dir.mkdir(exist_ok=True)
    idx_path = out_dir / "index.json"
    index = json.loads(idx_path.read_text(encoding="utf-8")) if idx_path.is_file() else {}
    if not force:
        todo = [p for p in todo if not (index.get(p["key"], {}).get("file") and (job_dir / index[p["key"]]["file"]).is_file())
                and not index.get(p["key"], {}).get("error")]
    eq_path = job_dir / "equipment.json"
    eq = json.loads(eq_path.read_text(encoding="utf-8"))["sheets"] if eq_path.is_file() else {"old": {}, "new": {}}
    log(f"[may] {len(todo)} cặp cần dựng · {workers} tiến trình · thiết bị: {'có' if eq_path.is_file() else 'chưa chạy lõi thiết bị'}")
    t0, done = time.perf_counter(), 0
    if todo:
        with parallel.pool(max(1, workers)) as ex:
            futs = [ex.submit(_cloud_one, (p, meta["old"], meta["new"], str(job_dir), eq["old"].get(p["key"]), eq["new"].get(p["key"]))) for p in todo]
            for f in as_completed(futs):
                r = f.result()
                index[r["key"]] = r
                done += 1
                if done % 20 == 0 or done == len(todo):
                    idx_path.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
                    log(f"  [may] {done}/{len(todo)}  {time.perf_counter() - t0:6.1f}s")
    idx_path.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    _drop_stale(out_dir, index)
    ok = [r for r in index.values() if not r.get("error") and r.get("n_points")]
    by_kind: dict = {}
    for r in ok:
        k = by_kind.setdefault(r.get("kind", ""), {"sheets": 0, "points": 0})
        k["sheets"] += 1
        k["points"] += r["n_points"]
    log(f"may: {len(ok)} tờ · {sum(r['n_points'] for r in ok)} mây · theo loại tờ {by_kind} · {time.perf_counter() - t0:.1f}s -> {out_dir}")
    return {"sheets": len(ok), "points": sum(r["n_points"] for r in ok), "by_sheet_kind": by_kind,
            "skipped": [{"key": k, "error": r["error"]} for k, r in index.items() if r.get("error")],
            "seconds": round(time.perf_counter() - t0, 1), "files": {r["key"]: r["file"] for r in ok}}


def build_all(job_dir: Path, workers: int = 6, only=None, force: bool = False, log=print) -> dict:
    return {"split": build_split(job_dir, workers, only, force, log), "cards": build_cards(job_dir, workers, only, force, log),
            "cloud": build_cloud(job_dir, workers, only, force, log)}
