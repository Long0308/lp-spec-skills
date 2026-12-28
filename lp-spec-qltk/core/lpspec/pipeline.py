# -*- coding: utf-8 -*-
"""Điều phối các tầng sau kiểm kê: ghép cặp -> so sánh -> phân tích -> báo cáo.

Luồng dữ liệu (mỗi mũi tên là một file JSON trong thư mục job, chạy lại được từng bước):

  inventory_old.json ─┐
                      ├─> pairs.json ──> analysis.json ──> bao-cao.html
  inventory_new.json ─┘      │
                             ├─> pdf/<khoá>.pdf      tờ mới + khung tô sai khác
                             └─> img/<khoá>.jpg      ảnh thu nhỏ có khung tô (cho báo cáo)
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

from . import parallel
from pathlib import Path

from . import extract, inventory, match
from .config import DIFF_PDF_EXE, OUT_DIR, Skip, tokens, use_job

_SCALE = re.compile(r"1\s*[:/]\s*(\d+)")
_SAFE = re.compile(r"[^A-Za-z0-9._-]+")
LIST_MAX = 3000                 # trần danh sách lưu mỗi loại, mỗi cặp (ca PRJ cao nhất 566)


def safe_name(key: str) -> str:
    return _SAFE.sub("_", key)


def _stage(src: Path, sha: str, stage_dir: Path) -> Path:
    """Đưa file về đường dẫn ASCII (diff-pdf không mở được đường dẫn có dấu tiếng Việt)."""
    dst = stage_dir / f"{sha[:20]}.pdf"
    if not dst.exists():
        try:
            os.link(src, dst)
        except OSError:
            shutil.copyfile(src, dst)
    return dst


def _items_of(path: Path, sha: str):
    data = extract.read_pdf(path, sha=sha)
    page = data["pages"][0]
    return page, [it for it in page["items"] if it[5] != extract.SRC_XREF]


def _words(row: dict) -> set:
    data = extract.read_pdf(Path(""), sha=row["sha256"])
    return match.word_set(it[0] for it in data["pages"][0]["items"])


def _compare_one(job: str, old_root: str, new_root: str, p: dict, dpi: int, external: bool) -> dict:
    import numpy as np
    import pymupdf
    from . import diff

    job_dir = Path(job)
    t0 = time.perf_counter()
    o, n = p["old"], p["new"]
    op, np_ = Path(old_root) / o["rel"], Path(new_root) / n["rel"]
    res = {"id": p["id"], "error": ""}
    ext_run = None
    try:
        if external and DIFF_PDF_EXE.is_file():                      # đối chứng ngoài chạy song song trong lúc lõi so, cuối bài mới lấy kết quả
            so, sn = _stage(op, o["sha256"], job_dir / "stage"), _stage(np_, n["sha256"], job_dir / "stage")
            ext_run = subprocess.Popen([str(DIFF_PDF_EXE), str(so), str(sn)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        page_o, items_o = _items_of(op, o["sha256"])
        page_n, items_n = _items_of(np_, n["sha256"])
        broken = bool(page_o.get("plot_error") or page_n.get("plot_error"))
        strip = n.get("strip_x0") or page_n["w"]
        td = diff.diff_text(items_o, items_n, positional=not broken, strip_x0=strip,
                            sizes=(diff.paper_of(page_o["w"], page_o["h"]), diff.paper_of(page_n["w"], page_n["h"])))

        def zone(box, side=n):
            x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
            stamp = any(a - 3 <= x <= c + 3 and b - 3 <= y <= d + 3 for a, b, c, d in side.get("stamp") or ())       # ô REV, ô ngày của khung tên không khai dải
            return "khung_ten" if x >= strip or stamp else "vung_ve"

        for c in td["changed"]:
            c["zone"] = zone(c["new"])
        for a in td["added"]:
            a["zone"] = zone(a["box"])
        for r in td["removed"]:
            r["zone"] = zone(r["box"], o)
        body = {k: sum(1 for x in td[k] if x["zone"] == "vung_ve") for k in ("changed", "added", "removed")}

        raster, clouds = None, None
        if not broken:
            do, dn = pymupdf.open(op), pymupdf.open(np_)
            po, pn = do[0], dn[0]
            if po.rotation:
                po.remove_rotation()
            if pn.rotation:
                pn.remove_rotation()
            raster = diff.diff_raster(po, pn, offset=td["offset"], dpi=dpi, scale=td.get("scale", 1.0),
                                      text_old=[i[1:5] for i in items_o], text_new=[i[1:5] for i in items_n])
            m = _SCALE.search(n.get("scale") or "") if n.get("kind") == "mat_bang" else None
            for g in raster["regions"]:
                if m:
                    g["m_per_pt"] = 0.0254 / 72 * int(m[1])
            clouds = diff.diff_clouds(diff.revision_clouds(po, items_o), diff.revision_clouds(pn, items_n), td)
            for c in clouds["new"]:
                c["zone"] = zone(c["box"])
            for g in raster["regions"]:
                g["zone"] = zone(g["box"])
            body_regions = [g for g in raster["regions"] if g["zone"] == "vung_ve"]
            body_px = sum(g["added_px"] + g["removed_px"] for g in body_regions)
            raster["body_change_pct"] = round(100.0 * body_px / raster["ink_union_px"], 3)
            raster["n_body_regions"] = len(body_regions)
            # ảnh thu nhỏ có khung tô, cho báo cáo
            import cv2
            pix = pn.get_pixmap(dpi=36, colorspace=pymupdf.csRGB, annots=False)
            img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3).copy()
            img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
            k = 36 / 72.0

            def box(b, bgr, pad=2, th=2):
                cv2.rectangle(img, (int(b[0] * k) - pad, int(b[1] * k) - pad),
                              (int(b[2] * k) + pad, int(b[3] * k) + pad), bgr, th)
            for g in raster["regions"][:60]:
                box(g["box"], (245, 155, 157), 1, 1)
            for c in clouds["new"]:
                box(c["box"], (17, 70, 19), 3, 2)
            for a in td["added"]:
                box(a["box"], (20, 137, 62))
            for c in td["changed"]:
                box(c["new"], (217, 79, 11))
            for r in td["removed"]:
                box(diff.to_new(r["box"], td), (0, 0, 208))
            (job_dir / "img" / f"{safe_name(p['key'])}.jpg").write_bytes(cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 72])[1].tobytes())      # cv2.imwrite hỏng im lặng khi đường dẫn có dấu
            do.close(); dn.close()

        n_body_text = sum(body.values())
        if broken:
            verdict = "khong_so_hinh_duoc"
        elif n_body_text == 0 and not raster["n_body_regions"] and not any(c["zone"] == "vung_ve" for c in clouds["new"]):
            verdict = "khong_doi_noi_dung"
        else:
            verdict = "co_thay_doi"

        hl = ""
        if verdict != "khong_doi_noi_dung":
            hl = f"pdf/{safe_name(p['key'])}.pdf"
            header = f"{p['key']}  |  CŨ {o['file']}  ->  MỚI {n['file']}"
            diff.write_highlight_pdf(np_, job_dir / hl, td, raster, header, clouds=(clouds or {}).get("new", ()))

        ext = {}
        if ext_run:
            ext["diff_pdf_exit"] = ext_run.wait(timeout=180)          # 0 = giống hệt, 1 = có khác

        res.update({
            "verdict": verdict, "broken_plot": broken,
            "text": {"offset": td["offset"], "scale": td.get("scale", 1.0), **({"paper_scale": td["paper_scale"]} if "paper_scale" in td else {}), "strip_x0": strip, "n_anchor": td["n_anchor"], "n_old": td["n_old"],
                     "n_new": td["n_new"], "n_same": td["n_same"], "n_moved": td["n_moved"],
                     "n_regrouped": td.get("n_regrouped", 0),
                     "n_block_moved": td.get("n_block_moved", 0),
                     "body": body, "n_changed": len(td["changed"]), "n_added": len(td["added"]),
                     "n_removed": len(td["removed"]),
                     "changed": td["changed"][:LIST_MAX], "added": td["added"][:LIST_MAX], "removed": td["removed"][:LIST_MAX],
                     "moved": td["moved"][:td.get("n_block_moved", 0) + 60]},
            "raster": ({k: raster[k] for k in ("dpi", "size", "change_pct", "body_change_pct", "n_regions",
                                               "n_body_regions", "added_px", "removed_px")}
                       | {"regions": raster["regions"]}) if raster else None,
            "clouds": clouds,
            "highlight_pdf": hl,
            "thumb": f"img/{safe_name(p['key'])}.jpg" if raster else "",
            "external": ext, "seconds": round(time.perf_counter() - t0, 2),
        })
    except Exception as exc:
        res["error"] = f"{type(exc).__name__}: {exc}"
        if ext_run and ext_run.poll() is None:
            ext_run.kill()
    return res


def run_compare(job_dir: Path, workers: int = 6, dpi: int = 144, external: bool = True) -> dict:
    meta = json.loads((job_dir / "job.json").read_text(encoding="utf-8"))
    old = inventory.load(job_dir / "inventory_old.json")
    new = inventory.load(job_dir / "inventory_new.json")
    m = match.pair(old, new, words_of=_words if tokens().get("match_by_content") else None, forced=meta.get("ghep") or ())
    for d in ("pdf", "img", "stage"):
        (job_dir / d).mkdir(exist_ok=True)
    for side, rows in (("old", old), ("new", new)):
        inventory.save(rows, job_dir / f"inventory_{side}.json")          # match.pair đánh lại khoá cho các tờ trùng số
    todo = [p for p in m["pairs"] if p["old"] and p["new"]]
    t0 = time.perf_counter()
    done = {}
    with parallel.pool(workers) as ex:
        futs = [ex.submit(_compare_one, str(job_dir), meta["old"], meta["new"], p, dpi, external) for p in todo]
        for i, f in enumerate(as_completed(futs), 1):
            r = f.result()
            done[r["id"]] = r
            if i % 20 == 0 or i == len(futs):
                print(f"  [so-sanh] {i}/{len(futs)}  {time.perf_counter() - t0:6.1f}s", flush=True)
    for p in m["pairs"]:
        p["diff"] = done.get(p["id"])
        if p["diff"] and not p["diff"]["error"] and p["status"] in ("co_thay_doi", "doi_so"):
            if p["diff"]["verdict"] == "khong_doi_noi_dung":
                p["status"] = "khong_doi_noi_dung" if p["status"] == "co_thay_doi" else "doi_so"
    m["seconds"] = round(time.perf_counter() - t0, 1)
    m["params"] = {"dpi": dpi, "external": external}
    (job_dir / "pairs.json").write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
    return m


STEP_COMMANDS = ("cad", "khoi-luong-cad", "thiet-bi", "he-thong", "khoi-luong", "tuyen", "dien", "dien-cad", "shop-chua-chay", "shop-acmv", "kien-truc", "may", "du-lieu", "can-ho", "excel")      # đi qua service.run_step
PRODUCT_STEPS = ("tuyen", "hai-ben", "the", "may")                            # --no-products bỏ các bước này khỏi `chay`


def _brief(result, limit: int = 240) -> str:
    text = json.dumps(result, ensure_ascii=False, default=str)
    return text if len(text) <= limit else text[:limit] + "…"


def _run_step(a, step: str, **kw) -> bool:
    """Chạy một bước qua service.run_step (cùng lõi với REST /v1 và MCP) và in một dòng kết quả.
    Trả True nếu xong; False nếu bước không chạy được (đã in mã lỗi + lý do) — người gọi quyết định dừng hay chạy tiếp."""
    from . import service
    print(f"[{step}] bắt đầu", flush=True)
    try:
        r = service.run_step(a.job, step, **kw)
    except service.ServiceError as exc:
        if exc.code == "skipped":                               # không áp dụng cho hồ sơ này: không tính là hỏng
            print(f"BỎ QUA [{step}]: {exc.message}", flush=True)
            return True
        print(f"LỖI [{step}] ({exc.code}): {exc.message}", flush=True)
        return False
    except Exception as exc:                                    # một bước vỡ không được kéo theo các bước sau
        print(f"LỖI [{step}] {type(exc).__name__}: {exc}", flush=True)
        return False
    print(f"{step}: {r['seconds']}s · {_brief(r['result'])}", flush=True)
    return True


def _run_chain(a) -> int:
    """Phần sau phan-tich của `chay`: lần lượt service.ORDER. Bước hỏng thì in rõ rồi chạy tiếp; mã thoát 2 nếu có bước hỏng."""
    from . import service
    skip = set(PRODUCT_STEPS) if getattr(a, "no_products", False) else set()
    failed = [s for s in service.ORDER if s not in skip and not _run_step(a, s, workers=a.workers)]
    if failed:
        print(f"chay: xong nhưng {len(failed)} bước hỏng: {', '.join(failed)}", flush=True)
    return 2 if failed else 0


def _cmd_digest(a) -> int:
    from . import service
    try:
        d = service.digest(a.job)
    except service.ServiceError as exc:
        print(f"LỖI ({exc.code}): {exc.message}")
        return 2
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(d, ensure_ascii=False, indent=1))
    return 0


def dispatch(a) -> int:
    if a.cmd == "tom-tat":                                          # chỉ đọc: không tạo thư mục job
        return _cmd_digest(a)
    if a.cmd in STEP_COMMANDS:
        ok = _run_step(a, a.cmd, only=getattr(a, "only", None) or None, force=getattr(a, "force", False),
                       workers=getattr(a, "workers", 6))
        return 0 if ok else 2
    job_dir = OUT_DIR / a.job
    job_dir.mkdir(parents=True, exist_ok=True)
    if a.cmd == "chay":
        from .cli import cmd_inventory
        if cmd_inventory(a):
            return 2
        if not any(json.loads((job_dir / f"inventory_{s}.json").read_text(encoding="utf-8")) for s in ("old", "new")):
            print("hai thư mục không có PDF nào: chỉ so CAD", flush=True)
            return 0 if _run_step(a, "cad", workers=a.workers) and _run_step(a, "khoi-luong-cad", workers=a.workers) else 2
    use_job(job_dir)
    if a.cmd in ("so-sanh", "chay"):
        try:
            m = run_compare(job_dir, workers=a.workers, dpi=a.dpi, external=not a.no_external)
        except ValueError as exc:
            if "--ghep" not in str(exc):
                raise
            print("LỖI", exc)
            return 2
        errs = [p for p in m["pairs"] if p.get("diff") and p["diff"]["error"]]
        print(f"so-sanh: {sum(1 for p in m['pairs'] if p.get('diff'))} cặp, {len(errs)} lỗi, {m['seconds']}s")
        for p in errs[:10]:
            print("   LỖI", p["key"], p["diff"]["error"])
        skipped = [d for d in m["duplicates"] if not d.get("conflict")]
        if skipped:                                         # tệp có trong thư mục mà không được so thì phải nói ra
            print(f"CẢNH BÁO: {sum(len(d['files']) - 1 for d in skipped)} tệp không đem so vì cùng bộ đã có bản mới hơn của đúng tờ đó:")
            for d in skipped[:20]:
                print(f"   {'bộ cũ' if d['release'] == 'old' else 'bộ mới'} · {d['key']}: dùng {d['kept']}, bỏ {', '.join(x for x in d['files'] if x != d['kept'])}")
        for p in m["pairs"]:
            if p["status"] == "khong_doc_duoc":
                print(f"CẢNH BÁO: {p['key']} không so được, tệp hỏng hoặc có mật khẩu: {p['unreadable']['file']}")
    if a.cmd in ("phan-tich", "chay"):
        from . import analyze
        an = analyze.run(job_dir)
        print("phan-tich:", {k: (len(v) if hasattr(v, "__len__") else v) for k, v in an.items()})
    if a.cmd == "chay":
        return _run_chain(a)
    if a.cmd in ("hai-ben", "the", "san-pham"):
        from . import products
        only, force = getattr(a, "only", None) or None, getattr(a, "force", False)
        try:
            if a.cmd in ("hai-ben", "san-pham"):
                products.build_split(job_dir, a.workers, only, force)
            if a.cmd in ("the", "san-pham"):
                products.build_cards(job_dir, a.workers, only, force)
        except Skip as exc:
            print(f"BỎ QUA [{a.cmd}]: {exc}")
            return 0
        except (FileNotFoundError, KeyError) as exc:
            print("LỖI:", exc)
            return 2
        if a.cmd == "san-pham" and not _run_step(a, "may", only=only, force=force, workers=a.workers):
            return 2
    if a.cmd == "tinh-trang":
        from . import drawstatus
        try:
            print(drawstatus.run(job_dir))
        except Skip as exc:
            print(f"BỎ QUA [tinh-trang]: {exc}")
        return 0
    if a.cmd == "bang-layout":
        from . import layoutboard
        try:
            r = layoutboard.build(job_dir)
        except (FileNotFoundError, RuntimeError) as exc:
            print("LỖI:", exc)
            return 2
        print(f"bang-layout: {r['pages']} trang -> {job_dir / r['pdf']}")
    if a.cmd == "bao-cao":
        from . import report
        out = report.build(job_dir)
        print("bao-cao:", out)
    return 0
