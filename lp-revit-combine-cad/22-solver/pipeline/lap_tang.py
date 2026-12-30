"""Lập kế hoạch cho nhiều căn của một tầng, loại ống và trục vẽ trùng: mỗi thứ chỉ dựng một lần.

    python -X utf8 lap_tang.py --tang tang.json --ra <thư mục>
tang.json: {"can": [{"can": "a.json", "thong_so": "ts-a.json", "cao_do": null}, …]} theo thứ tự dựng.
"""
import argparse
import json
import os
import sys

from lap_ke_hoach import KeHoach, TuChoi, cung_cho, bam_nguon, gan_nguon
from mang import Mang, doc_tep


def chu_so_huu(ds):
    """{tên căn: {id đoạn: căn sở hữu}} cho mọi đoạn vẽ ở hơn một căn.

    Chủ là căn bộ đọc ghi ở thuoc_can; không có thì là căn mà ống đó nhận nước của thiết bị; vẫn chưa rõ thì căn đứng trước."""
    nhom, mang = [], {}
    for tl in ds:
        ten, m = tl["key"]["can"], Mang(tl)
        mang[ten] = m
        # ống nhận nước thiết bị: đi xuôi dòng từ mọi ống có thiết bị hoặc phễu ở đầu
        uot, xet = set(), [o for o in m.ong if o.dau_loai in ("pheu", "bon_cau", "lavabo", "bon_tam", "may_giat", "trich") or m.thiet_bi_giua(o)]
        while xet:
            o = xet.pop()
            if o in uot:
                continue
            uot.add(o)
            if o.nhap_vao:
                xet.append(o.nhap_vao.ong)
        for d in m.doan.values():
            n = m.nut[d.id]
            v = next((v for x, v in nhom if cung_cho(x, n)), None)
            if v is None:
                nhom.append((n, v := []))
            v.append((ten, d.id, d.ong in uot, n.get("thuoc_can")))
    ra, trung, chua_ro = {t: {} for t in mang}, 0, []
    for _, v in nhom:
        if len({x[0] for x in v}) < 2:
            continue
        trung += 1
        khai = {x[3] for x in v if x[3]}
        nuoc = [x[0] for x in v if x[2]]
        if len(khai) == 1:
            chu = khai.pop()
        elif len(set(nuoc)) == 1:
            chu = nuoc[0]
        else:
            chu = v[0][0]
            chua_ro.append({"doan": [x[1] for x in v], "can": [x[0] for x in v], "tam_tinh": chu})
        for ten, i, _, _ in v:
            ra[ten][i] = chu
    return ra, trung, chua_ro


def lap_tang(ds):
    """ds: [(tài liệu, thông số, cao độ)] theo thứ tự dựng."""
    so_huu, trung, chua_ro = chu_so_huu([tl for tl, _, _ in ds])
    da, ra = [], []
    for tl, ts, cao in ds:
        ma = tl["key"]["can"]
        k = KeHoach(tl, ts, cao, chu=so_huu[ma], truc_da_dung=da)
        for n in k.m.truc:
            if n["cum"] in k.cum_lay and not any(cung_cho(x, n) for x, _ in da):
                da.append((n, ma))
        ra.append(k.ra())
    return {"schema": "lp-revit-combine-cad/ke-hoach-tang", "trung": {"doan_dung_mot_lan": trung, "chua_ro_chu": chua_ro}, "can": ra}


def main(argv=None):
    a = argparse.ArgumentParser(description="Lập kế hoạch dựng cho nhiều căn, loại trùng")
    a.add_argument("--tang", required=True)
    a.add_argument("--ra", required=True)
    a = a.parse_args(argv)
    goc = os.path.dirname(os.path.abspath(a.tang))
    mo = lambda p: doc_tep(os.path.join(goc, p)) if p else None
    try:
        manifest_nguon = bam_nguon([a.tang])
        manifest = doc_tep(a.tang)
        tep_nguon = [a.tang] + [os.path.join(goc, c[k]) for c in manifest["can"] for k in ("can", "thong_so", "cao_do") if c.get(k)]
        nguon = bam_nguon(tep_nguon)
        if nguon[0] != manifest_nguon[0]:
            raise TuChoi("source_changed", "tệp tầng đổi trong lúc đọc, cần lập lại")
        kq = lap_tang([(mo(c["can"]), mo(c["thong_so"]), mo(c.get("cao_do"))) for c in manifest["can"]])
        if nguon != bam_nguon(tep_nguon):
            raise TuChoi("source_changed", "đầu vào đã đổi trong lúc lập kế hoạch tầng, cần lập lại")
        for k in kq["can"]:
            gan_nguon(k, nguon)
    except (TuChoi, OSError, ValueError, KeyError) as e:
        print("TỪ CHỐI: %s: %s" % (getattr(e, "ma", type(e).__name__), e))
        return 2
    os.makedirs(a.ra, exist_ok=True)
    for k in kq["can"]:
        p = os.path.join(a.ra, "%s.%s.ke-hoach.json" % (k["can"]["can"], "-".join(sorted(set(k["vat_lieu"].values())))))
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            json.dump(k, f, ensure_ascii=False, indent=1)
        print(json.dumps({"ra": p, **k["tom_tat"], "can_nguoi_chot": [c["ma"] for c in k["can_nguoi_chot"]], "co_can_xac_nhan": len(k["co_can_xac_nhan"])}, ensure_ascii=False))
    print(json.dumps(kq["trung"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
