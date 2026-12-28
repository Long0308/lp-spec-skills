# -*- coding: utf-8 -*-
"""CỔNG cho lõi thiết bị + bóc nhãn theo hệ: đọc lại PDF GỐC bằng một đường KHÁC với lõi rồi so.

    python cong/kiem_he_thong.py --job prj-30_7-vs-30_11 [--n 16]

Lõi đọc chữ qua kho trích `extract.read_pdf` (đã gộp dòng, đã giải mã VNI, có nhớ đệm). Cổng này mở thẳng file PDF bằng
PyMuPDF, lấy chữ thô của lớp text và của chú thích "AutoCAD SHX Text", không qua kho trích, rồi kiểm:

  K1  mọi MÃ THIẾT BỊ lõi báo trên tờ mẫu đều có mặt nguyên văn trong chữ thô của tờ đó;
  K2  mọi cỡ ỐNG `DNxx-HỆ` lõi đếm được: số nhãn lõi đếm ≤ số lần chuỗi đó xuất hiện trong chữ thô (lõi không được đếm thừa);
  K3  số tủ điện trên 6 tờ sơ đồ nguyên lý trong systems.json = số mã tủ khác nhau ĐỌC LẠI TỪ PDF GỐC (kể cả mã nằm
      trong câu dẫn `TO MSB-2-C`). Bản đầu của phép kiểm này đếm lại từ equipment.json — cùng nguồn với lõi — nên giám khảo
      độc lập mới là người bắt được lõi sót 5 / 47 tủ ở tờ E-00103-GEN;
  K4  cấy lỗi: thêm một mã thiết bị không có thật, tăng một dòng đếm lên 10 000, cộng 5 tủ vào một tờ — cổng phải tố cáo cả ba.

Tờ mẫu lấy đều theo khoá (tất định). Mã thoát 0 = xanh.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
import pymupdf                                            # noqa: E402

from lpspec import vni                                    # noqa: E402
from lpspec.config import OUT_DIR                         # noqa: E402

_WS = re.compile(r"\s+")


def raw_text(pdf: Path) -> str:
    """Chữ thô của trang 1: lớp text + chú thích SHX, viết hoa, gộp khoảng trắng. Không qua kho trích của lõi."""
    with pymupdf.open(pdf) as doc:
        pg = doc[0]
        parts = [pg.get_text("text")]
        for a in pg.annots() or []:
            c = (a.info or {}).get("content") or ""
            if c.strip():
                parts.append(c)
    text = "\n".join(parts)
    try:
        text = text + "\n" + vni.decode(text)[0]          # chữ VNI: thêm bản đã giải mã để so được cả hai dạng
    except (ImportError, OSError):                        # thiếu bảng giải mã thì vẫn so được dạng thô
        pass
    return _WS.sub(" ", text).upper()


def check(job_dir: Path, n: int, seed_fault: bool = False) -> tuple[int, int, list]:
    meta = json.loads((job_dir / "job.json").read_text(encoding="utf-8"))
    pairs = {p["key"]: p for p in json.loads((job_dir / "pairs.json").read_text(encoding="utf-8"))["pairs"]}
    eq = json.loads((job_dir / "equipment.json").read_text(encoding="utf-8"))
    sy = json.loads((job_dir / "systems.json").read_text(encoding="utf-8"))
    rows = [r for r in sy["rows"] if r["side"] == "new" and r["cls"] == "ong" and r["system"]]
    # nửa mẫu lấy từ tờ có thiết bị, nửa từ tờ có nhãn ống ghi hệ — để K1 và K2 đều có thứ để kiểm
    def spread(keys, k):
        keys = sorted(keys)
        return keys[::max(1, len(keys) // k)][:k]
    sample = sorted(set(spread(eq["sheets"]["new"], n // 2)) | set(spread({r["key"] for r in rows}, n - n // 2)))
    for key in sample:
        eq["sheets"]["new"].setdefault(key, [])
    if seed_fault:
        eq["sheets"]["new"][sample[0]] = eq["sheets"]["new"][sample[0]] + [{"tag": "ZZZ-KHONG-CO-99", "family": "Quạt"}]
        first = next(r for r in rows if r["key"] in sample)
        first["n"] = 10_000
    n_check, bad = 0, []
    for key in sample:
        row = pairs[key]["new"]
        text = raw_text(Path(meta["new"]) / row["rel"])
        flat = text.replace(" ", "")
        for tag in sorted({e["tag"] for e in eq["sheets"]["new"][key]}):
            n_check += 1
            if tag not in text and tag.replace(" ", "") not in flat:
                bad.append(("K1", key, tag, "mã thiết bị không có trong chữ thô của PDF"))
        for r in rows:
            if r["key"] != key:
                continue
            n_check += 1
            m = re.match(r"DN(\d+)", r["size"])
            have = len(re.findall(rf"DN\s*{m.group(1)}\s*-\s*{re.escape(r['system'])}(?![A-Z0-9])", text))
            if r["n"] > have:
                bad.append(("K2", key, f"{r['size']}-{r['system']}", f"lõi đếm {r['n']} > chữ thô có {have}"))
    # K3 — đếm lại tủ điện từ PDF GỐC (không qua equipment.json) trên các tờ sơ đồ nguyên lý điện
    prof = json.loads((Path(__file__).resolve().parents[1] / "profiles" / "tokens.json").read_text(encoding="utf-8"))
    panel_rx = re.compile(r"(?<![A-Z0-9/.~,-])(" + "|".join(sorted(prof["equipment_families"]["Tủ điện"], key=len, reverse=True))
                          + r")((?:-[A-Z0-9/.]{1,14}){1,6})(?![A-Z0-9-])")
    sld = sorted(sy["panels_sld"]["new"]["per_sheet"])
    for key in sld[::max(1, len(sld) // 6)][:6]:
        row = pairs[key]["new"]
        lx = row.get("strip_x0") or 1e9
        found = set()
        with pymupdf.open(Path(meta["new"]) / row["rel"]) as doc:
            pg = doc[0]
            if pg.rotation:
                pg.remove_rotation()
            lines = [(b[4], (b[0] + b[2]) / 2) for b in pg.get_text("blocks")]
            lines += [((a.info or {}).get("content") or "", (a.rect.x0 + a.rect.x1) / 2) for a in pg.annots() or []]
        for text, cx in lines:
            if cx >= lx:
                continue
            for line in text.upper().splitlines():
                for m in panel_rx.finditer(_WS.sub(" ", line)):
                    found.add(m.group(0).split("/")[0])
        n_check += 1
        core = sy["panels_sld"]["new"]["per_sheet"][key] + (5 if seed_fault and key == sld[0] else 0)
        if len(found) != core:
            bad.append(("K3", key, "tủ điện SĐNL", f"lõi {core} ≠ đọc lại PDF gốc {len(found)}"))
    n_k2 = sum(1 for r in rows if r["key"] in sample)
    if not n_k2:
        bad.append(("K2", "-", "-", "mẫu không có dòng ống nào — cổng không kiểm được K2"))
    return n_check, len(sample), bad


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", default="prj-30_7-vs-30_11")
    ap.add_argument("--n", type=int, default=16)
    a = ap.parse_args()
    job_dir = OUT_DIR / a.job
    n_check, n_sheets, bad = check(job_dir, a.n)
    print(f"{n_sheets} tờ mẫu · {n_check} phép kiểm · hỏng {len(bad)}")
    for kind, n in Counter(b[0] for b in bad).items():
        print(f"  {kind}: {n}")
    for b in bad[:25]:
        print("   HỎNG", *b)
    _n, _s, seeded = check(job_dir, a.n, seed_fault=True)
    extra = len(seeded) - len(bad)
    print(f"K4 cấy 3 lỗi: cổng thấy thêm {extra} -> {'BẮT ĐƯỢC CẢ BA' if extra >= 3 else 'KHÔNG BẮT ĐỦ'}")
    ok = not bad and extra >= 3
    print("CỔNG XANH" if ok else "CỔNG ĐỎ")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
