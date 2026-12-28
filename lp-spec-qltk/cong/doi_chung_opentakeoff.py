# -*- coding: utf-8 -*-
"""CỔNG ĐỐI CHỨNG với opentakeoff — bộ so revision độc lập (vector + đám mây + khung tên + chữ).

Với mỗi cặp mẫu (cũ/mới trong stage/, tên ASCII):

  S1  tự so (tờ mới với chính nó)   -> opentakeoff 0 thay đổi (đám mây gợi ý chỉ cảnh báo) · lõi 0 chữ đổi, 0 % hình
  S2  cặp thật                      -> hai bên cùng kết luận "có đổi"; in số thay đổi theo loại và
        tỉ lệ GIAO hai chiều:  OT->lõi = phần thay đổi của opentakeoff có bbox chạm >= 1 sai khác của lõi
                               lõi->OT = phần sai khác của lõi có bbox chạm >= 1 thay đổi (hoặc đám mây) của opentakeoff
  S3  CẤY LỖI (cặp đầu có nhãn cấy được): sửa MỘT nhãn trên bản sao tờ mới
        -> opentakeoff phải báo >= 1 thay đổi chạm đúng chỗ cấy (cửa phải có lần bắt lỗi thật)

Mọi hộp so trong khung tờ MỚI (điểm PDF, trang đã bỏ xoay): opentakeoff dùng `box_new`, lõi dùng
hộp của bản mới; mục "bỏ" của lõi được dời bằng độ lệch trang lõi tự ước lượng.

Chạy:  python cong/doi_chung_opentakeoff.py --job <tên job> [--n 3] [--keys K1,K2] [--no-self] [--no-plant]
Thoát 0 khi mọi phép đạt, 1 khi có phép hỏng.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pymupdf  # noqa: E402

from lpspec import diff, ext_revision, extract  # noqa: E402
from lpspec.config import OUT_DIR  # noqa: E402

DEFAULT_KEYS = ["P-00101-GEN", "M-10108.1-ZNA", "E-10314-ZNA"]
PAD = 2.0                                   # pt — hai hộp cách nhau trong khoảng này vẫn tính là chạm


def touch(a, b, pad: float = PAD) -> bool:
    return not (a[2] + pad < b[0] or b[2] + pad < a[0] or a[3] + pad < b[1] or b[3] + pad < a[1])


def core_compare(old: Path, new: Path) -> dict:
    """Bộ so của lõi trên một cặp: chữ (diff_text) + hình (diff_raster), mọi hộp ở khung tờ MỚI."""
    t0 = time.perf_counter()
    docs = [pymupdf.open(old), pymupdf.open(new)]
    try:
        items = []
        for d in docs:
            data = extract.read_page(d[0])              # read_page tự bỏ xoay trang
            items.append([it for it in data["items"] if it[5] != "x"])
        td = diff.diff_text(items[0], items[1])
        for d in docs:
            if d[0].rotation:
                d[0].remove_rotation()
        rs = diff.diff_raster(docs[0][0], docs[1][0], offset=td["offset"], text_old=[i[1:5] for i in items[0]], text_new=[i[1:5] for i in items[1]])
    finally:
        for d in docs:
            d.close()
    dx, dy = td["offset"]
    boxes = [("sua", list(c["new"])) for c in td["changed"]]
    boxes += [("them", list(a["box"])) for a in td["added"]]
    boxes += [("bo", [r["box"][0] + dx, r["box"][1] + dy, r["box"][2] + dx, r["box"][3] + dy]) for r in td["removed"]]
    boxes += [("hinh", list(g["box"])) for g in rs["regions"]]
    return {"seconds": round(time.perf_counter() - t0, 2), "offset": td["offset"],
            "n_sua": len(td["changed"]), "n_them": len(td["added"]), "n_bo": len(td["removed"]),
            "n_doi_cho": td["n_moved"], "n_hinh": rs["n_regions"], "hinh_pct": rs["change_pct"], "boxes": boxes}


def overlap_rates(ot: dict, core: dict) -> dict:
    ot_boxes = [c["box_new"] for c in ot["changes"]]
    hint_boxes = [h["box_new"] for h in ot["hints"]]
    core_boxes = [b for _, b in core["boxes"]]
    ot_hit = sum(1 for b in ot_boxes if any(touch(b, c) for c in core_boxes))
    # hạt nét < 1 pt (cờ `tiny` của lớp bọc): lõi bỏ vùng có tổng nét ngắn hơn MIN_LINE_PT nên không thể thấy -> tính riêng
    big = [c["box_new"] for c in ot["changes"] if not c.get("tiny")]
    big_hit = sum(1 for b in big if any(touch(b, c) for c in core_boxes))
    core_hit = sum(1 for c in core_boxes if any(touch(c, b) for b in ot_boxes))
    core_hit_h = sum(1 for c in core_boxes if any(touch(c, b) for b in ot_boxes + hint_boxes))
    by_kind_hit: dict[str, list] = {}
    for kind, c in core["boxes"]:
        got = by_kind_hit.setdefault(kind, [0, 0])
        got[1] += 1
        got[0] += any(touch(c, b) for b in ot_boxes + hint_boxes)
    pct = lambda a, b: round(100.0 * a / b, 1) if b else None  # noqa: E731
    return {"ot_n": len(ot_boxes), "ot_hit": ot_hit, "ot_pct": pct(ot_hit, len(ot_boxes)),
            "ot_big_n": len(big), "ot_big_hit": big_hit, "ot_big_pct": pct(big_hit, len(big)),
            "core_n": len(core_boxes), "core_hit": core_hit, "core_pct": pct(core_hit, len(core_boxes)),
            "core_hit_with_hints": core_hit_h, "core_pct_with_hints": pct(core_hit_h, len(core_boxes)),
            "core_by_kind": {k: f"{v[0]}/{v[1]}" for k, v in by_kind_hit.items()}}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True)
    ap.add_argument("--n", type=int, default=3)
    ap.add_argument("--keys", default="", help="danh sách key cách nhau dấu phẩy; mặc định 3 tờ mẫu rồi lấy ngẫu nhiên")
    ap.add_argument("--no-self", action="store_true", help="bỏ phép tự so (tiết kiệm ~1 lượt so mỗi cặp)")
    ap.add_argument("--no-plant", action="store_true", help="bỏ phép cấy lỗi")
    a = ap.parse_args()
    job = OUT_DIR / a.job
    pairs = [p for p in json.loads((job / "pairs.json").read_text(encoding="utf-8"))["pairs"]
             if p.get("old") and p.get("new") and p.get("diff") and not p["diff"]["error"]
             and not p["diff"]["broken_plot"]]
    by_key = {p["key"]: p for p in pairs}
    keys = [k.strip() for k in a.keys.split(",") if k.strip()] or list(DEFAULT_KEYS)
    missing = [k for k in keys if k not in by_key]
    sample = [by_key[k] for k in keys if k in by_key][:a.n]
    if len(sample) < a.n:
        random.seed(20261222)
        rest = [p for p in pairs if p["key"] not in keys]
        sample += random.sample(rest, min(a.n - len(sample), len(rest)))
    stage = job / "stage"
    fails = 0
    rows = []
    n_planted = 0
    print("công cụ sẵn có:", ext_revision.available(), "· commit ghim:", ext_revision.OPENTAKEOFF_COMMIT[:12])
    if missing:
        print("không có trong job (bỏ qua):", missing)

    def check(name, ok, detail):
        nonlocal fails
        fails += 0 if ok else 1
        print(f"  [{'ĐẠT' if ok else 'HỎNG'}] {name}: {detail}")

    with tempfile.TemporaryDirectory(prefix="lpspec_gate_ot_") as tmp:
        tmp = Path(tmp)
        for p in sample:
            so = stage / f"{p['old']['sha256'][:20]}.pdf"
            sn = stage / f"{p['new']['sha256'][:20]}.pdf"
            print(f"\n### {p['key']}  ({p['group']} · {p['kind']})")

            # S1 — tự so
            if not a.no_self:
                ot = ext_revision.opentakeoff_compare(sn, sn)
                core = core_compare(sn, sn)
                if "error" in ot:
                    check("S1 tự so", False, f"opentakeoff lỗi: {ot['error']}")
                else:
                    n_core = core["n_sua"] + core["n_them"] + core["n_bo"]
                    # "đám mây gợi ý" của opentakeoff KHÔNG phải thay đổi (chính nó ghi "shown as hints, not counted"):
                    # tự so mà vẫn ra gợi ý là nhược điểm của công cụ ngoài -> CẢNH BÁO, không đánh hỏng lõi.
                    check("S1 tự so", ot["n_changes"] == 0 and n_core == 0 and core["hinh_pct"] == 0,
                          f"opentakeoff thay đổi={ot['n_changes']}, đám mây mới={ot['n_hints']} ({ot['seconds']} s) · "
                          f"lõi chữ đổi={n_core}, hình={core['hinh_pct']} %")
                    if ot["n_hints"]:
                        print(f"  [CẢNH BÁO] opentakeoff tự so vẫn báo {ot['n_hints']} đám mây gợi ý — "
                              "đừng dùng 'đám mây mới' của nó làm bằng chứng thay đổi")

            # S2 — cặp thật
            ot = ext_revision.opentakeoff_compare(so, sn)
            core = core_compare(so, sn)
            if "error" in ot:
                check("S2 cặp thật", False, f"opentakeoff lỗi: {ot['error']}")
                rows.append((p["key"], None, None, None, core, None))
                continue
            rate = overlap_rates(ot, core)
            n_core = core["n_sua"] + core["n_them"] + core["n_bo"] + core["n_hinh"]
            print(f"  opentakeoff  {ot['seconds']} s · phương pháp {ot['method']} · căn chỉnh {ot['alignment']['method']} "
                  f"(dx={ot['alignment']['dx_pt']} pt, dy={ot['alignment']['dy_pt']} pt, khớp nét "
                  f"{ot['alignment']['matched_length_fraction']}) · cảnh báo={ot['alignment']['warning']}")
            print(f"               thay đổi={ot['n_changes']} {ot['by_kind']} · gợi ý={ot['n_hints']} "
                  f"(đám mây mới={ot['stats'].get('clouds_new')}, giữ={ot['stats'].get('clouds_kept')}, "
                  f"bỏ={ot['stats'].get('clouds_removed')}, tam giác delta={ot['stats'].get('delta_tags')})")
            print(f"  lõi          {core['seconds']} s · lệch trang {core['offset']} · sửa={core['n_sua']} thêm={core['n_them']} "
                  f"bỏ={core['n_bo']} dời chỗ={core['n_doi_cho']} · vùng hình={core['n_hinh']} ({core['hinh_pct']} % mực)")
            print(f"  giao OT->lõi {rate['ot_hit']}/{rate['ot_n']} = {rate['ot_pct']} %  (bỏ {ot['n_tiny']} hạt nét < 1 pt: "
                  f"{rate['ot_big_hit']}/{rate['ot_big_n']} = {rate['ot_big_pct']} %)   ·   lõi->OT {rate['core_hit']}/"
                  f"{rate['core_n']} = {rate['core_pct']} %  (tính cả đám mây: {rate['core_hit_with_hints']}/{rate['core_n']} "
                  f"= {rate['core_pct_with_hints']} %)   theo loại của lõi: {rate['core_by_kind']}")
            for n in ot["notes"][:4]:
                print(f"               ghi chú: {n}")
            check("S2 cặp thật", (ot["n_changes"] > 0) == (n_core > 0),
                  f"opentakeoff {'CÓ' if ot['n_changes'] else 'KHÔNG'} đổi ({ot['n_changes']}) · lõi "
                  f"{'CÓ' if n_core else 'KHÔNG'} đổi ({n_core})")
            rows.append((p["key"], ot["seconds"], ot["n_changes"], ot["by_kind"], core, rate))

            # S3 — cấy lỗi (một lần là đủ để cửa có lần bắt lỗi thật)
            if not a.no_plant and n_planted == 0:
                from doi_chung_cong_cu import plant
                planted = tmp / f"cay_{p['id']}.pdf"
                info = plant(sn, planted)
                if info is None:
                    print("  [BỎ QUA] S3 cấy lỗi: tờ này không có nhãn đứng riêng ở lớp chữ")
                else:
                    n_planted += 1
                    ot3 = ext_revision.opentakeoff_compare(sn, planted)
                    if "error" in ot3:
                        check("S3 cấy lỗi", False, f"opentakeoff lỗi: {ot3['error']}")
                    else:
                        hit = [c for c in ot3["changes"] if touch(c["box"], info["box"], 4.0)]
                        check("S3 cấy lỗi", len(hit) >= 1,
                              f"cấy {info['old_text']} -> {info['new_text']} tại {info['box']}; opentakeoff báo "
                              f"{ot3['n_changes']} thay đổi {ot3['by_kind']}, chạm chỗ cấy={len(hit)}"
                              + (f" · mục chạm: {hit[0]['kind']} «{hit[0]['detail'][:80]}»" if hit else ""))

    if not a.no_plant and n_planted == 0:
        fails += 1
        print("  [HỎNG] S3 không chạy được trên tờ nào — cổng chưa chứng minh được gì")

    print("\n| cặp | OT (s) | OT thay đổi theo loại | lõi sửa/thêm/bỏ/vùng hình | OT->lõi (bỏ hạt < 1 pt) | lõi->OT (cả đám mây) |")
    print("|---|---|---|---|---|---|")
    for key, sec, n, kinds, core, rate in rows:
        core_s = f"{core['n_sua']}/{core['n_them']}/{core['n_bo']}/{core['n_hinh']}"
        if rate is None:
            print(f"| {key} | lỗi | — | {core_s} | — | — |")
        else:
            print(f"| {key} | {sec} | {n} {kinds} | {core_s} | {rate['ot_pct']} % ({rate['ot_big_pct']} %) | {rate['core_pct']} % "
                  f"({rate['core_pct_with_hints']} %) |")
    print(f"\nphép cấy lỗi đã chạy: {n_planted}")
    print(f"KẾT QUẢ: {'CỔNG XANH' if fails == 0 else f'CỔNG ĐỎ — {fails} phép hỏng'}")
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
