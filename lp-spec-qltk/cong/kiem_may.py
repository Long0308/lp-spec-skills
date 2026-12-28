# -*- coding: utf-8 -*-
"""CỔNG cho lõi MÂY ĐÁNH DẤU: mở lại từng file pdf_cloud bằng PyMuPDF và đối chiếu với bảng `points` của bộ dữ liệu.

    python cong/kiem_may.py --job prj-30_7-vs-30_11 [--n 24]

  M1  số mây (chú thích Polygon) trên trang 1 = số điểm của tờ trong dataset/points.jsonl;
  M0  trang 1 = dải tiêu đề + tờ gốc: cao hơn tờ gốc đúng bằng bề cao dải (44 pt với A3, tăng theo khổ giấy), rộng bằng tờ gốc;
  M2  mỗi điểm có ĐÚNG một mây mà bốn đỉnh = khung điểm nới PAD (7 pt) rồi dời xuống bằng bề cao dải, sai ≤ 0,6 pt. Mây của hai điểm sát nhau có thể
      chồng lên nhau (điểm bị tách vì vượt cỡ tối đa) — đó không phải lỗi định vị, cổng chỉ đếm và in ra số cặp chồng;
  M3  mỗi mây có một nhãn FreeText, nhãn có chữ, mở đầu bằng số điểm, và KHÔNG bị khoá (cờ ReadOnly / Locked tắt) —
      tức bấm vào sửa được;
  M4  nội dung ghi chú của mây nêu đúng số điểm;
  M5  bản vẽ nền không bị đụng: phần dưới dải tiêu đề của trang 1, dựng không kèm chú thích, phải trùng tờ MỚI gốc (so điểm ảnh);
  M7  số số tròn (chú thích Circle) = số mây; mỗi mây có số tròn bám vào nó và mỗi số tròn bám vào ít nhất một mây; nền đỏ #D00000
      theo bảng màu chung. "Bám" theo luật đặt của lõi (marker.badge_spot): tâm nằm trên đường của một cạnh khung, ở góc trước, kín chỗ thì
      trượt dọc cạnh không quá 4,5 lần cỡ số tròn; hết chỗ thì kẹp vào trong tờ, khi đó tâm cách khung không quá một cỡ số tròn;
  M6  cấy lỗi: dời khung kỳ vọng 300 pt, đổi số điểm kỳ vọng, sai bề cao dải 20 pt, sai màu số tròn — cổng phải tố cáo cả bốn;
  M8  không tờ nào dựng mây lỗi, và mọi tờ có điểm trong bộ dữ liệu đều có tệp mây (tờ ngoài mẫu cũng tính).

Tờ mẫu lấy đều theo khoá, đủ cả mặt bằng và sơ đồ nguyên lý. Mã thoát 0 = xanh.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
import numpy as np                                        # noqa: E402
import pymupdf                                            # noqa: E402

from lpspec.config import OUT_DIR                         # noqa: E402

READONLY, LOCKED = 64, 128
PAD = 7.0                                                 # = markcloud.PAD; ghi lại ở đây để cổng không phụ thuộc lõi
BAND = 44.0                                               # bề cao dải tiêu đề trên tờ A3; tờ lớn hơn nhân min(rộng, cao) / 842
BADGE = (0xD0 / 255, 0.0, 0.0)                            # nền số tròn mặc định của bảng màu chung


def check(job_dir: Path, n: int, fault: str = "") -> tuple[int, Counter, list]:
    meta = json.loads((job_dir / "job.json").read_text(encoding="utf-8"))
    pairs = {p["key"]: p for p in json.loads((job_dir / "pairs.json").read_text(encoding="utf-8"))["pairs"]}
    index = json.loads((job_dir / "pdf_cloud" / "index.json").read_text(encoding="utf-8"))
    pts = defaultdict(list)
    with (job_dir / "dataset" / "points.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            pts[r["key"]].append(r)
    ok_keys = sorted(k for k, r in index.items() if not r.get("error"))
    by_kind = defaultdict(list)
    for k in ok_keys:
        by_kind[pairs[k]["kind"]].append(k)
    sample = []
    for kind, keys in sorted(by_kind.items()):
        take = max(1, round(n * len(keys) / len(ok_keys)))
        sample += keys[::max(1, len(keys) // take)][:take]
    n_check, bad, kinds, overlaps = 0, [], Counter(), [0]
    # M8: tờ dựng lỗi và tờ có điểm mà không có tệp mây đều là lỗi của bước, không phải thứ được bỏ qua khi lấy mẫu
    n_check += 1
    for k, r in sorted(index.items()):
        if r.get("error") and "không có điểm" not in str(r["error"]):
            bad.append(("M8", k, f"dựng mây lỗi: {str(r['error'])[:80]}"))
    for k in sorted(set(pts) - set(ok_keys)):
        if pts[k]:
            bad.append(("M8", k, f"có {len(pts[k])} điểm trong bộ dữ liệu mà không có tệp mây"))
    for key in sample:
        kinds[pairs[key]["kind"]] += 1
        want = pts[key]
        if fault == "doi_khung" and key == sample[0]:
            want = [{**w, "x0": w["x0"] + 300, "x1": w["x1"] + 300} for w in want]
        if fault == "doi_so" and key == sample[0]:
            want = want + [dict(want[0], no=9999)]
        with pymupdf.open(Path(meta["new"]) / pairs[key]["new"]["rel"]) as src:
            if src[0].rotation:
                src[0].remove_rotation()
            sw, sh = src[0].rect.width, src[0].rect.height
        band = BAND * max(1.0, min(sw, sh) / 842.0) + (20.0 if fault == "sai_dai" and key == sample[0] else 0.0)
        badge = (0.0, 0.0, 1.0) if fault == "sai_mau" and key == sample[0] else BADGE
        with pymupdf.open(job_dir / index[key]["file"]) as doc:
            pg = doc[0]
            n_check += 1
            if abs(pg.rect.width - sw) > 0.5 or abs(pg.rect.height - sh - band) > 0.5:
                bad.append(("M0", key, f"trang {pg.rect.width:.0f}×{pg.rect.height:.0f} ≠ tờ gốc {sw:.0f}×{sh:.0f} + dải {band:.0f}"))
            sheet = pymupdf.Rect(0, band, sw, sh + band)
            dots = [a for a in pg.annots() if a.type[1] == "Circle"]
            polys = [a for a in pg.annots() if a.type[1] == "Polygon"]
            texts = [a for a in pg.annots() if a.type[1] == "FreeText"]
            n_check += 1
            if len(polys) != len(want):
                bad.append(("M1", key, f"{len(polys)} mây ≠ {len(want)} điểm"))
            rects = []
            for a in polys:
                vs = a.vertices
                rects.append((pymupdf.Rect(min(v[0] for v in vs), min(v[1] for v in vs), max(v[0] for v in vs), max(v[1] for v in vs)),
                              a.info.get("content", "")))
            overlaps[0] += sum(1 for i in range(len(rects)) for j in range(i) if rects[i][0].intersects(rects[j][0]))
            for w in want:
                n_check += 1
                box = pymupdf.Rect(w["x0"] - PAD, w["y0"] - PAD + band, w["x1"] + PAD, w["y1"] + PAD + band) & sheet
                hit = [c for r, c in rects if max(abs(r.x0 - box.x0), abs(r.y0 - box.y0), abs(r.x1 - box.x1), abs(r.y1 - box.y1)) <= 0.6]
                if len(hit) != 1:
                    bad.append(("M2", key, f"điểm {w['no']}: {len(hit)} mây đúng khung"))
                elif not hit[0].startswith(f"Điểm {w['no']} "):
                    bad.append(("M4", key, f"điểm {w['no']}: ghi chú mây là «{hit[0][:30]}»"))
            n_check += 1
            if len(dots) != len(polys):
                bad.append(("M7", key, f"{len(dots)} số tròn ≠ {len(polys)} mây"))
            centres = [((a.rect.x0 + a.rect.x1) / 2, (a.rect.y0 + a.rect.y1) / 2) for a in dots]
            size = max((a.rect.width for a in dots), default=0.0)

            def on_edge(x, y, r, tol=1.5):                 # tâm nằm trên đường của một cạnh, trượt không quá 4,5 cỡ; hoặc bị kẹp, cách khung không quá một cỡ
                reach = 4.5 * size
                in_x, in_y = r.x0 - reach <= x <= r.x1 + reach, r.y0 - reach <= y <= r.y1 + reach
                if (in_x and min(abs(y - r.y0), abs(y - r.y1)) <= tol) or (in_y and min(abs(x - r.x0), abs(x - r.x1)) <= tol):
                    return True
                dx, dy = max(r.x0 - x, 0, x - r.x1), max(r.y0 - y, 0, y - r.y1)
                gap = (dx * dx + dy * dy) ** 0.5 if dx or dy else min(x - r.x0, r.x1 - x, y - r.y0, r.y1 - y)
                return gap <= size
            for r, c in rects:
                if not any(on_edge(x, y, r) for x, y in centres):
                    bad.append(("M7", key, f"mây «{c[:16].splitlines()[0]}» không có số tròn trên viền"))
            for x, y in centres:
                if not any(on_edge(x, y, r) for r, _c in rects):
                    bad.append(("M7", key, f"số tròn tại ({x:.0f}, {y:.0f}) không nằm trên viền mây nào"))
            for a in dots:
                fill = (a.colors or {}).get("fill") or ()
                if len(fill) != 3 or max(abs(fill[i] - badge[i]) for i in range(3)) > 0.02:
                    bad.append(("M7", key, f"số tròn nền {tuple(round(x, 2) for x in fill)} không phải đỏ #D00000"))
                    break
            n_check += 1
            if len(texts) != len(polys):
                bad.append(("M3", key, f"{len(texts)} nhãn ≠ {len(polys)} mây"))
            nos = Counter()
            for a in texts:
                c = a.info.get("content", "")
                head = c.split(" ")[0]
                if not c.strip() or not head.isdigit():
                    bad.append(("M3", key, f"nhãn không mở đầu bằng số: «{c[:30]}»"))
                else:
                    nos[int(head)] += 1
                if a.flags & (READONLY | LOCKED):
                    bad.append(("M3", key, f"nhãn «{c[:20]}» bị khoá (cờ {a.flags})"))
            if fault == "" and set(nos) != {w["no"] for w in want}:
                bad.append(("M3", key, "tập số trên nhãn khác tập số điểm"))
            # M5 — nền
            n_check += 1
            with pymupdf.open(Path(meta["new"]) / pairs[key]["new"]["rel"]) as src:
                sp = src[0]
                if sp.rotation:
                    sp.remove_rotation()
                a_px = pg.get_pixmap(dpi=36, clip=sheet, annots=False, colorspace=pymupdf.csGRAY)
                b_px = sp.get_pixmap(dpi=36, annots=False, colorspace=pymupdf.csGRAY)
                if (a_px.width, a_px.height) != (b_px.width, b_px.height):
                    bad.append(("M5", key, "khổ trang khác tờ gốc"))
                else:
                    da = np.frombuffer(a_px.samples, dtype=np.uint8).astype(np.int16)
                    db = np.frombuffer(b_px.samples, dtype=np.uint8).astype(np.int16)
                    diff = int((np.abs(da - db) > 40).sum())
                    if diff > 0.0005 * da.size:
                        bad.append(("M5", key, f"nền khác tờ gốc {diff} / {da.size} điểm ảnh"))
    kinds["_chong"] = overlaps[0]
    return n_check, kinds, bad


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", default="prj-30_7-vs-30_11")
    ap.add_argument("--n", type=int, default=24)
    a = ap.parse_args()
    job_dir = OUT_DIR / a.job
    n_check, kinds, bad = check(job_dir, a.n)
    n_over = kinds.pop("_chong", 0)
    print(f"{sum(kinds.values())} tờ mẫu {dict(kinds)} · {n_check} phép kiểm · hỏng {len(bad)} · cặp mây chồng nhau (thông tin): {n_over}")
    for k, v in Counter(b[0] for b in bad).items():
        print(f"  {k}: {v}")
    for b in bad[:20]:
        print("   HỎNG", *b)
    caught = True
    for f in ("doi_khung", "doi_so", "sai_dai", "sai_mau"):
        _n, _k, seeded = check(job_dir, a.n, fault=f)
        extra = len(seeded) - len(bad)
        print(f"M6 cấy lỗi «{f}»: cổng thấy thêm {extra} -> {'BẮT ĐƯỢC' if extra > 0 else 'KHÔNG BẮT ĐƯỢC'}")
        caught = caught and extra > 0
    ok = not bad and caught
    print("CỔNG XANH" if ok else "CỔNG ĐỎ")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
