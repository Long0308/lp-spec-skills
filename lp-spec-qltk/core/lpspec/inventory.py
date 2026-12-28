# -*- coding: utf-8 -*-
"""Tầng KIỂM KÊ — quét một bộ phát hành, đọc từng tờ (song song), lập bảng tờ bản vẽ.

Một dòng = một file PDF. Mỗi dòng có: số hiệu theo TÊN FILE, số hiệu theo KHUNG TÊN,
tên bản vẽ, loại tờ, tầng, lần nộp, số chữ đọc được theo từng bậc, SHA-256.
"""
from __future__ import annotations

import json
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

from . import parallel
from pathlib import Path

from . import extract, sheetname, titleblock


def _read_one(args: tuple[str, str, str]) -> dict:
    root, rel, release, src_rel, page_no = args
    path = Path(root) / rel
    row = {"release": release, "rel": rel, "file": path.name, "error": "", "stem": path.stem}
    if page_no:                                    # trang tách từ PDF nhiều trang: tên hiển thị là tệp gốc + số trang
        row.update(src_rel=src_rel, page_no=page_no, stem=Path(src_rel).stem, file=f"{Path(src_rel).name} · trang {page_no}")
    try:
        try:
            sha = extract.sha256_of(path)
            data = extract.read_pdf(path, sha=sha)
        except OSError:                            # tệp đang bị chương trình khác giữ (đồng bộ, quét virus): chờ một nhịp, đọc lại một lần
            time.sleep(1.5)
            sha = extract.sha256_of(path)
            data = extract.read_pdf(path, sha=sha)
        sid = sheetname.parse_filename(path.stem)
        page = data["pages"][0]
        tb = titleblock.read(page, sid.key)
        if page_no and not sid.ok and tb["drawing_no_key"]:        # tệp gộp: số bản vẽ của trang nằm ở khung tên
            sid = sheetname.parse_filename(tb["drawing_no_key"])
        title = tb["title"]
        row.update({
            "sha256": sha, "bytes": data["bytes"], "n_pages": data["n_pages"],
            "mm": page["mm"], "rotation": page["rotation"],
            "n_text": sum(p["n_text"] for p in data["pages"]),
            "n_shx": sum(p["n_shx"] for p in data["pages"]),
            "n_vni_unresolved": sum(p["n_vni_unresolved"] for p in data["pages"]),
            "plot_error": page.get("plot_error", ""),
            "mod_date": data.get("mod_date", ""),
            "group": sheetname.group_of(src_rel or rel),
            "sid": sid.to_dict(), "key": sid.key,
            "tb": tb,
            "kind": titleblock.classify(title or sid.suffix),
            "levels": titleblock.levels_of(f"{title} {sid.suffix}"),
            # tên file và khung tên phải chỉ cùng một số hiệu
            "name_mismatch": bool(tb["drawing_no_key"] and sid.ok and tb["drawing_no_key"] != sid.key),
            "read_seconds": data["read_seconds"],
        })
    except Exception as exc:                       # ghi lỗi theo từng file rồi đi tiếp
        row["error"] = f"{type(exc).__name__}: {exc}"
        sid = sheetname.parse_filename(path.stem)  # vẫn cần số bản vẽ và bộ môn để biết tờ nào ở bộ kia không so được
        row.update(sha256="", bytes=0, n_text=0, n_shx=0, group=sheetname.group_of(src_rel or rel), sid=sid.to_dict(), key=sid.key, tb=titleblock.blank(),
                   kind="khac", levels="", name_mismatch=False)
    return row


def _split_one(args: tuple[str, str, str]) -> list:
    """PDF nhiều trang -> mỗi trang một tệp trong <job>/tach-trang/ (mọi bước sau chỉ đọc trang đầu của tệp). Trả [(rel dùng để đọc, rel gốc, số trang)]."""
    import hashlib

    import pymupdf
    root, rel, out = args
    src = Path(root) / rel
    try:
        doc = pymupdf.open(src)
        n = doc.page_count
    except Exception:
        return [(rel, "", 0)]                      # tệp hỏng: để _read_one ghi lỗi
    if n <= 1 or not out:
        doc.close()
        return [(rel, "", 0)]
    st = src.stat()
    d = Path(out) / hashlib.sha1(f"{rel}|{st.st_size}|{st.st_mtime_ns}".encode("utf-8")).hexdigest()[:12]
    d.mkdir(parents=True, exist_ok=True)
    rows = []
    for i in range(n):
        f = d / f"trang-{i + 1:03d}.pdf"
        if not f.is_file():
            one = pymupdf.open()
            one.insert_pdf(doc, from_page=i, to_page=i)
            tmp = f.with_suffix(".tmp")
            one.save(tmp, garbage=3, deflate=True, no_new_id=True)          # mã ngẫu nhiên của PDF làm hai trang y hệt có SHA khác nhau
            one.close()
            tmp.replace(f)
        rows.append((str(f.resolve()), rel, i + 1))     # đường dẫn tuyệt đối: Path(gốc) / rel vẫn mở đúng tệp ở mọi bước
    doc.close()
    return rows


def pdf_files(root: Path) -> list[str]:
    return sorted(str(p.relative_to(root)) for p in Path(root).rglob("*") if p.suffix.lower() == ".pdf" and p.is_file() and not p.name.startswith("~$"))


def scan(root: Path, release: str, workers: int = 6, progress=None, pages_dir: Path | None = None) -> list[dict]:
    root = Path(root)
    rels = pdf_files(root)
    rows: list[dict] = []
    t0 = time.perf_counter()
    with parallel.pool(workers) as ex:
        units = [u for part in ex.map(_split_one, [(str(root), rel, str(pages_dir) if pages_dir else "") for rel in rels]) for u in part]
        jobs = [(str(root), rel, release, src, no) for rel, src, no in units]
        futs = [ex.submit(_read_one, j) for j in jobs]
        for i, f in enumerate(as_completed(futs), 1):
            rows.append(f.result())
            if progress and (i % 50 == 0 or i == len(futs)):
                progress(i, len(futs), time.perf_counter() - t0)
    rows.sort(key=lambda r: (r.get("src_rel") or r["rel"], r.get("page_no") or 0))
    return rows


def save(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


def load(path: Path) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))
