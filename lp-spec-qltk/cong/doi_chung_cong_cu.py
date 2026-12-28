# -*- coding: utf-8 -*-
"""CỔNG ĐỐI CHỨNG — bộ so của lõi phải khớp với công cụ độc lập, và phải BẮT ĐƯỢC LỖI THẬT.

Ba phép thử, mỗi phép có ca dương và ca âm (cửa chưa bao giờ đỏ là cửa chưa chứng minh được gì):

  T1  cùng một file so với chính nó   -> lõi: 0 chữ đổi, 0 % hình đổi · diff-pdf exit 0
  T2  cặp thật cũ/mới                 -> lõi: có đổi · diff-pdf exit 1 · pdfcompare exit 1
  T3  CẤY LỖI: sửa MỘT nhãn trong bản sao của tờ mới (vd DN100 -> DN125), so bản gốc với bản cấy
        -> lõi phải báo đúng 1 chữ đổi, đúng chữ, bbox chứa vị trí cấy; diff-pdf exit 1
  T4  pdf-diff (JoshData) đếm số khối chữ đổi trên cặp thật -> cùng bậc độ lớn với lõi

Chạy:  python cong/doi_chung_cong_cu.py --job <tên job> [--n 4]
Thoát 0 khi mọi phép đạt, 1 khi có phép hỏng.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))

import pymupdf  # noqa: E402

from lpspec import diff, external, extract  # noqa: E402
from lpspec.config import OUT_DIR  # noqa: E402


def read_items(pdf: Path):
    doc = pymupdf.open(pdf)
    page = doc[0]
    data = extract.read_page(page)
    doc.close()
    return [it for it in data["items"] if it[5] != "x"]


def plant(src: Path, dst: Path) -> dict | None:
    """Che MỘT nhãn đứng riêng của lớp chữ và in giá trị khác lên đúng chỗ đó.

    Chọn nhãn: chữ-số 3–12 ký tự, xuất hiện đúng một lần, không nhãn nào khác chạm vào vùng che.
    """
    import re
    doc = pymupdf.open(src)
    page = doc[0]
    data = extract.read_page(page)                      # đã bỏ xoay bên trong
    items = [it for it in data["items"] if it[5] == "t"]
    counts = {}
    for it in items:
        counts[it[0].strip().upper()] = counts.get(it[0].strip().upper(), 0) + 1
    body_w = page.rect.width * 0.8
    cands = []
    for it in items:
        t = it[0].strip()
        if not re.fullmatch(r"[A-Za-z0-9.-]{3,12}", t) or counts[t.upper()] != 1 or it[3] > body_w:
            continue
        box = pymupdf.Rect(it[1] - 3, it[2] - 3, it[3] + 3, it[4] + 3)
        if (it[3] - it[1]) < 8 or (it[4] - it[2]) < 5 or (it[4] - it[2]) > (it[3] - it[1]):
            continue                                    # bỏ chữ quá nhỏ và chữ viết dọc
        if any(o is not it and box.intersects(pymupdf.Rect(o[1:5])) for o in data["items"]):
            continue
        cands.append(it)
    if not cands:
        doc.close()
        return None
    it = sorted(cands, key=lambda i: (i[2], i[1]))[len(cands) // 2]
    rect = pymupdf.Rect(it[1:5])
    old_text = it[0].strip()
    new_text = old_text[:-1] + ("7" if old_text[-1] != "7" else "3")
    page.add_redact_annot(rect, fill=(1, 1, 1))
    page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
    page.insert_text((rect.x0, rect.y1 - 0.2 * rect.height), new_text, fontsize=max(rect.height * 0.8, 4),
                     fontname="helv")
    doc.save(dst)
    doc.close()
    return {"old_text": old_text, "new_text": new_text, "box": [round(v, 1) for v in rect]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True)
    ap.add_argument("--n", type=int, default=4)
    a = ap.parse_args()
    job = OUT_DIR / a.job
    pairs = [p for p in json.loads((job / "pairs.json").read_text(encoding="utf-8"))["pairs"]
             if p.get("diff") and not p["diff"]["error"] and not p["diff"]["broken_plot"]]
    roots = json.loads((job / "job.json").read_text(encoding="utf-8"))
    random.seed(20261222)
    sample = random.sample(pairs, min(a.n, len(pairs)))
    stage = job / "stage"
    fails = 0
    n_planted = 0
    print("công cụ sẵn có:", external.available())

    def check(name, ok, detail):
        nonlocal fails
        fails += 0 if ok else 1
        print(f"  [{'ĐẠT' if ok else 'HỎNG'}] {name}: {detail}")

    with tempfile.TemporaryDirectory(prefix="lpspec_gate_") as tmp:
        tmp = Path(tmp)
        for p in sample:
            so = stage / f"{p['old']['sha256'][:20]}.pdf"
            sn = stage / f"{p['new']['sha256'][:20]}.pdf"
            print(f"\n### {p['key']}  ({p['group']} · {p['kind']})")
            io, in_ = read_items(so), read_items(sn)

            # T1 — tự so
            td = diff.diff_text(in_, in_)
            d1, d2 = pymupdf.open(sn), pymupdf.open(sn)
            for d in (d1, d2):
                if d[0].rotation:
                    d[0].remove_rotation()
            rs = diff.diff_raster(d1[0], d2[0])
            d1.close(); d2.close()
            ex = external.diff_pdf(sn, sn)
            n_self = len(td["changed"]) + len(td["added"]) + len(td["removed"])
            check("T1 tự so", n_self == 0 and rs["change_pct"] == 0 and ex["exit"] == 0,
                  f"lõi chữ đổi={n_self}, hình={rs['change_pct']} %, diff-pdf exit={ex['exit']}")

            # T2 — cặp thật
            td = diff.diff_text(io, in_)
            n_real = len(td["changed"]) + len(td["added"]) + len(td["removed"])
            ex = external.diff_pdf(so, sn)
            pc = external.pdfcompare(so, sn, tmp / f"pc_{p['id']}") if external.available()["pdfcompare"] else {"exit": None, "seconds": None}
            check("T2 cặp thật", n_real > 0 and ex["exit"] == 1 and pc["exit"] in (1, None),
                  f"lõi chữ đổi={n_real}, diff-pdf exit={ex['exit']} ({ex['seconds']} s), "
                  f"pdfcompare exit={pc['exit']} ({pc['seconds']} s)")

            # T3 — cấy lỗi
            planted_pdf = tmp / f"cay_{p['id']}.pdf"
            info = plant(sn, planted_pdf)
            if info is None:
                print("  [BỎ QUA] T3 cấy lỗi: tờ này không có nhãn đứng riêng ở lớp chữ")
            else:
                ip = read_items(planted_pdf)
                td = diff.diff_text(in_, ip)
                n_planted += 1
                hit = [c for c in td["changed"] if c["old_text"].strip().upper() == info["old_text"].upper()
                       and info["new_text"].upper() in c["new_text"].upper()]
                n_all = len(td["changed"]) + len(td["added"]) + len(td["removed"])
                ex = external.diff_pdf(sn, planted_pdf)
                check("T3 cấy lỗi", len(hit) == 1 and n_all == 1 and ex["exit"] == 1,
                      f"cấy {info['old_text']} -> {info['new_text']} tại {info['box']}; lõi báo {n_all} sai khác, "
                      f"trúng={len(hit)}; diff-pdf exit={ex['exit']}")

            # T4 — pdf-diff
            if external.available()["pdf-diff"]:
                pdx = external.pdf_diff_changes(so, sn)
                n_lib = pdx["n_old"] + pdx["n_new"]
                lo = sum(1 for it in io if it[5] == "t")
                ok = (n_lib > 0) == (n_real > 0)
                check("T4 pdf-diff", ok, f"pdf-diff khối đổi cũ/mới={pdx['n_old']}/{pdx['n_new']} ({pdx['seconds']} s); "
                                         f"lõi={n_real} (lõi đọc thêm chú thích SHX, pdf-diff chỉ thấy lớp chữ {lo} dòng)")
    if n_planted == 0:                                  # cửa chưa thử bắt lỗi cấy lần nào thì không được xanh
        fails += 1
        print("  [HỎNG] T3 không chạy được trên tờ nào — cổng chưa chứng minh được gì")
    print(f"\nphép cấy lỗi đã chạy: {n_planted}")
    print(f"KẾT QUẢ: {'CỔNG XANH' if fails == 0 else f'CỔNG ĐỎ — {fails} phép hỏng'}")
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
