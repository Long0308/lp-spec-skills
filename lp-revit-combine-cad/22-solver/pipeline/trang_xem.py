# -*- coding: utf-8 -*-
"""Trang xem MỘT TỆP cho một căn đã giải: mặt bằng TOP, 3D, nhật ký giải. Mở thẳng bằng trình duyệt, không cần máy chủ, không cần mạng.

  python -X utf8 trang_xem.py --ket-qua <thư mục>/ket-qua.json --can can.json --mau mau.json --ra can.html
"""
import argparse
import html
import json
import math
import os

import can_ho

DAY = os.path.dirname(os.path.abspath(__file__))


def nhat_ky(kq):
    """Bảng số lấy thẳng từ ket-qua.json; dùng cho cả trang HTML và tệp .md."""
    t, c = kq["mat_top"], kq["cham"]
    cap = lambda ds: "; ".join("%s (%s mm)" % (x["ten"], x["ho_mm"]) for x in ds) or "không có"
    hang = [("Chạm nhau trong 3D", len(c["cham"]), "; ".join("%s × %s" % (x["a"], x["b"]) for x in c["cham"]) or "không có"),
            ("Sát nhau dưới 25 mm trong 3D, không chạm", len(c["sat"]), "; ".join("%s × %s hở %s mm" % (x["a"], x["b"], x["ho_mm"]) for x in c["sat"]) or "không có"),
            ("Cặp song song hở dưới 50 mm trên mặt bằng", len(t["con"]), cap(t["con"])),
            ("Cặp dưới 50 mm nhưng nằm quanh trục đứng, cổng máy", len(t["quanh_truc"]), cap(t["quanh_truc"])),
            ("Cặp nhánh nước chéo nhau", len(t["cheo_cap"]), "; ".join(x["ten"] for x in t["cheo_cap"]) or "không có"),
            ("Ống nước nằm trên hệ khác", len(c["nuoc_tren"]), "; ".join("%s trên %s" % (x["nuoc"], x["he_khac"]) for x in c["nuoc_tren"]) or "không có"),
            ("Phạm giới hạn trần, kết cấu", len(c["gioi_han"]), "; ".join("%s tới %s %s mm" % (x["tuyen"], x["mat"], x["ho_mm"]) for x in c["gioi_han"]) or "không có")]
    lam = [("Nối thẳng ống ra %s" % x["pheu"], "%s vào %s, dài %d mm xuống %d mm" % (x["tuyen"], x["vao"], x["dai_cu_mm"], x["dai_moi_mm"])) for x in t.get("noi_thang", [])]
    if t.get("bo_tri_fp"):
        lam.append(("Bố trí lại chữa cháy", "ống chính tại %s, nhánh tại %s; cắt ống gió, thiết bị trên mặt bằng %d chỗ" % (t["bo_tri_fp"]["chinh"], ", ".join(str(n[0]) for n in t["bo_tri_fp"]["nhanh"]), t["bo_tri_fp"]["cat"])))
    lam += [("Dời song song %s" % x["tuyen"], "%+.0f mm, không thêm co" % x["doi_mm"]) for x in t.get("truot", [])]
    lam += [("Đi vòng %s" % x["tuyen"], "thêm %d co" % x["them_co"]) for x in t["doi_tuyen"]]
    lam += [("Rút đoạn đứng bẫy %s" % k, "còn %s mm" % v) for k, v in kq["bay_rut_mm"].items()]
    lam += [("Đổi cao độ %s" % x["tuyen"], "%+.0f mm để qua %d chỗ" % (x["nhac"], x["qua"])) for x in kq["nhac"]]
    return hang, lam, sorted(kq["cao_do"].items())


def _bang(dau, ds):
    e = lambda v: html.escape(str(v))
    return "<table><tr>%s</tr>%s</table>" % ("".join("<th>%s</th>" % e(d) for d in dau), "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % e(v) for v in r) for r in ds))


def md(ten, kq):
    h, l, z = nhat_ky(kq)
    b = lambda dau, ds: "\n".join(["| " + " | ".join(dau) + " |", "|" + "---|" * len(dau)] + ["| " + " | ".join(str(v) for v in r) + " |" for r in ds])
    return "# Nhật ký giải · %s\n\nKết quả: 3D **%s** · mặt bằng TOP **%s**\n\n## Kết quả chấm\n\n%s\n\n## Việc bộ giải đã làm so với bản vẽ\n\n%s\n\n## Cao độ tim tại gốc mỗi nhóm\n\n%s\n" % (ten, "đạt" if kq["dat_3d"] else "chưa đạt", "đạt" if kq["dat_mat_top"] else "chưa đạt", b(("Mục", "Số chỗ", "Chi tiết"), h), b(("Việc", "Chi tiết"), l) if l else "Không phải dời ống nào.", b(("Nhóm", "Cao độ mm"), z))


def lap(kq, tl, mau, ten):
    dx, dy = kq["thong_so"]["doi_khong_gian"]
    d2 = lambda p: [round(p[0] + dx, 1), round(p[1] + dy, 1)]
    z0 = kq["thong_so"].get("cot_san") or 0.0
    ha = lambda p: [p[0], p[1], round(p[2] - z0, 1)]
    ong = [{**{k: o[k] for k in ("tuyen", "he", "dn", "od", "bo")}, "diem": [ha(p) for p in o["diem"]]} for o in kq["ong"]]
    khoi = [{**{k: o[k] for k in ("id", "he", "nc", "bo", "hinh")}, "z": round(o["z"] - z0, 1)} for o in kq["khoi"]]
    diem = [p for o in ong for p in o["diem"]] + [p for o in khoi for p in o["hinh"]]
    khung = [min(p[0] for p in diem), min(p[1] for p in diem), max(p[0] for p in diem), max(p[1] for p in diem)]
    trong = lambda ps: any(khung[0] - 400 < p[0] < khung[2] + 400 and khung[1] - 400 < p[1] < khung[3] + 400 for p in ps)
    tuong = [h for h in ([d2(p) for p in n["hinh"]] for n in tl["nodes"] if n["type"] in ("tuong", "cot_be_tong") and n.get("hinh")) if trong(h)]
    h, l, z = nhat_ky(kq)
    nk = "<h2>Kết quả chấm</h2>" + _bang(("Mục", "Số chỗ", "Chi tiết"), h) + "<h2>Việc bộ giải đã làm so với bản vẽ</h2>" + (_bang(("Việc", "Chi tiết"), l) if l else "<p>Không phải dời ống nào.</p>") + "<h2>Cao độ tim tại gốc mỗi nhóm</h2>" + _bang(("Nhóm", "Cao độ mm"), z)
    kieu = {p["ma"]: p["kieu"] for p in kq["dau_cho"]["pheu"]}
    loc = can_ho.doc(os.path.join(DAY, "bo-loc-template.json"))["he"]      # tên filter, màu, view template đúng template DI
    rieng = can_ho.doc(mau) if mau else {}                     # chỉ khi người dùng đưa bảng màu riêng của dự án
    he = {o["he"] for o in ong + khoi}
    bl = {k: {**loc.get(k, {"filter": None, "he_thong": "thiết bị, không có filter theo hệ", "mau": "#C0C0C0", "view_template": []}), **({"mau": rieng[k]} if k in rieng else {})} for k in he}
    return {"khung": khung, "ong": ong, "khoi": khoi, "tuong": tuong, "loc": bl,
            "thiet_bi": [{"ten": n["ten"], "bb": d2(n["bb"][:2]) + d2(n["bb"][2:])} for n in tl["nodes"] if n["type"] == "thiet_bi" and n.get("bb")],
            "pheu": [{"ten": "%s %s" % (n["ma"], kieu.get(n["ma"], "")), "xy": d2(n["xy"])} for n in tl["nodes"] if n["type"] == "pheu"],
            "cong": [{"ten": "không chạm 3D", "dat": kq["dat_3d"]}, {"ten": "mép–mép 50 trên mặt bằng, không chéo cặp", "dat": kq["dat_mat_top"]}], "nhat_ky": nk}


def ghi(tep, kq, tl, mau, ten):
    doc = lambda t: open(os.path.join(DAY, t), encoding="utf-8").read()
    an = lambda s: s.replace("</script", "<\\/script")
    s = doc("trang_xem.html").replace("__TIEU_DE__", html.escape(ten))
    for k, v in (("__DU_LIEU__", json.dumps(lap(kq, tl, mau, ten), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")), ("__CORE__", an(doc("thu-vien/three.core.min.js"))), ("__MODULE__", an(doc("thu-vien/three.module.min.js")))):
        s = s.replace(k, v, 1)
    with open(tep, "w", encoding="utf-8", newline="\n") as f:
        f.write(s)
    with open(os.path.splitext(tep)[0] + "-nhat-ky.md", "w", encoding="utf-8", newline="\n") as f:
        f.write(md(ten, kq))
    return tep


def main():
    p = argparse.ArgumentParser()
    for a in ("--ket-qua", "--can", "--mau", "--ra", "--ten"):
        p.add_argument(a, required=a in ("--ket-qua", "--can", "--ra"))
    a = p.parse_args()
    kq, tl = can_ho.doc(a.ket_qua), can_ho.doc(a.can)
    print(ghi(a.ra, kq, tl, a.mau, a.ten or "Căn %s" % kq["can"]["can"]))


if __name__ == "__main__":
    main()
