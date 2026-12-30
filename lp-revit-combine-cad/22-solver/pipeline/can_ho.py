# -*- coding: utf-8 -*-
"""MỘT LỆNH cho một căn hộ: xref đã đọc + không gian → chia làn → MILP cao độ → tham số lệnh dựng từng hệ → IFC → mô hình 3D trong trình duyệt.

  python -X utf8 can_ho.py --can can.json --khong-gian kg.json --thong-so ts.json --ra <thư mục> [--viewer <thư mục app>] [--mo]

Đầu ra trong --ra: ket-qua.json (tuyến 3D, chỗ nhấc, kết quả chấm) · lenh.json (danh sách lệnh dựng có thứ tự) · can.ifc · mo-hinh/ (gói viewer).
Không chạm Revit. Mã thoát: 0 đạt · 1 còn chỗ chưa đạt (xem ket-qua.json) · 2 thiếu đầu vào hoặc công cụ.
"""
import argparse
import glob
import hashlib
import json
import os
import subprocess
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed

import bo_tri_fp
import chi_tiet
import giai_can
import ho_so_loai
import lenh_dung
import phu_kien
import tach_cad
import xuat_ifc

DAY = os.path.dirname(os.path.abspath(__file__))
CSC = [r"C:\Program Files*\Microsoft Visual Studio\2022\*\MSBuild\Current\Bin\Roslyn\csc.exe", r"C:\Program Files*\Microsoft Visual Studio\*\*\MSBuild\Current\Bin\Roslyn\csc.exe"]
BANG_MAU = os.path.join(DAY, "bang-mau.json")


def doc(t):
    with open(t, encoding="utf-8-sig") as f:
        return json.load(f)


def exe_lan():
    """Tệp chạy chia làn; dựng lại khi ClashRules.cs hoặc giai_lan.cs đổi nội dung."""
    nguon = [os.path.join(DAY, "..", "modules", "clash", "ClashRules.cs"), os.path.join(DAY, "giai_lan.cs")]
    san = os.path.join(DAY, "bin", "giai-lan.exe")          # gói phát hành mang sẵn
    if not all(os.path.isfile(n) for n in nguon):
        return san if os.path.isfile(san) else None
    ma = hashlib.sha256(b"".join(open(n, "rb").read() for n in nguon)).hexdigest()[:12]
    kho = os.path.join(os.environ.get("LOCALAPPDATA", DAY), "lp-revit-combine-cad", "giai-lan-" + ma)
    tep = os.path.join(kho, "giai-lan.exe")
    if os.path.isfile(tep):
        return tep
    csc = next((p for m in CSC for p in glob.glob(m)), None)
    json_dll = next((p for p in (os.path.join(DAY, "bin", "Newtonsoft.Json.dll"), os.path.join(DAY, "..", "..", "..", "References", "Newtonsoft.Json.dll")) if os.path.isfile(p)), None)
    if not csc or not json_dll:
        return san if os.path.isfile(san) else None
    os.makedirs(kho, exist_ok=True)
    with open(json_dll, "rb") as f, open(os.path.join(kho, "Newtonsoft.Json.dll"), "wb") as g:
        g.write(f.read())
    r = subprocess.run([csc, "/nologo", "/o+", "/langversion:latest", "/out:" + tep, "/r:" + os.path.join(kho, "Newtonsoft.Json.dll")] + [os.path.abspath(n) for n in nguon], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise giai_can.Loi("biên dịch bộ chia làn hỏng: " + r.stdout[-400:])
    return tep


def chia_lan(tep_can, bao_on):
    e = exe_lan()
    if not e:
        return None
    r = subprocess.run([e, os.path.abspath(tep_can), json.dumps(bao_on)], capture_output=True, timeout=90)
    if r.returncode:
        raise giai_can.Loi("bộ chia làn hỏng: " + r.stderr.decode("utf-8", "replace")[-400:])
    return json.loads(r.stdout.decode("utf-8"))


def mau_he(tep=None):
    """Màu theo hệ và nhóm (PHU_KIEN, VAN, THIET_BI, DAU_PHUN). tep = bảng đọc từ filter của view trong dự án (luoi_revit.py --mau), thắng bảng template."""
    b = doc(BANG_MAU)
    if tep:
        b.update(doc(tep))
    for a, c in (("HW", "HWS"), ("SPK", "FP"), ("EA", "TE")):       # xref và Revit gọi khác tên cùng một hệ
        if tep and c in b:
            b[a] = b[c]
    thieu = set()

    def mau(k):
        if k not in b:
            thieu.add(k)
        return b.get(k, "#FF00FF")
    mau.thieu = thieu
    return mau


def mo_hinh(ra, kq, kg, ten, exe, tep_mau=None):
    """IFC và gói viewer. Trả (tệp ifc, số vật, số tam giác, thư mục gói hoặc None)."""
    m = mau_he(tep_mau)
    vat = xuat_ifc.vat_can(kq, m)
    if m.thieu:
        raise giai_can.Loi("bảng màu thiếu: " + ", ".join(sorted(m.thieu)))
    x = [p[0] for v in vat for p in v["P"]]
    y = [p[1] for v in vat for p in v["P"]]
    vat += xuat_ifc.vat_khong_gian(kg, (min(x), min(y), max(x), max(y)))
    tep = os.path.join(ra, "can.ifc")
    n, tg = xuat_ifc.ghi_ifc(tep, ten, vat)
    if not exe:
        return tep, n, tg, None
    goi = os.path.join(ra, "mo-hinh")
    r = subprocess.run([exe, tep, goi, os.path.join(ra, "ifc-bao-cao.json")], capture_output=True, timeout=90)
    if r.returncode:
        raise giai_can.Loi("đổi IFC sang gói viewer hỏng (mã %d): %s" % (r.returncode, r.stderr.decode("utf-8", "replace")[-300:]))
    return tep, n, tg, goi


def mot_cach(tl, kg, ts, khoi, tep, tep_thu, khong_lan, gio, fp_k):
    """Một cách bố trí: chữa cháy → nối thẳng → chia làn → giải. → (số chỗ chưa đạt, tệp căn, làn, kết quả, nối thẳng, bố trí fp)."""
    goc, thang, fp = tl, [], None
    if ts.get("fp"):                                           # chữa cháy: dời cả ống chính theo đầu chờ thật, né ống gió và thiết bị, không theo nét CAD
        tl, fp = bo_tri_fp.ap_dung(tl, ts, khoi, **fp_k)
    if ts.get("noi_thang", True):                              # ống đi thẳng trước, rồi mới chia làn cho hệ khác né theo
        tl, thang = giai_can.noi_thang_can(tl, ts)
    if tl is not goc:
        tep = tep_thu
        with open(tep, "w", encoding="utf-8", newline="\n") as f:
            json.dump(tl, f, ensure_ascii=False)
    lan = None if khong_lan else chia_lan(tep, ts.get("bao_on", {}))
    kq = giai_can.chay(tl, kg, ts, (lan or {}).get("tim"), gio)
    kem = len(kq["cham"]["cham"]) + len(kq["cham"]["nuoc_tren"]) + len(kq["bu"]) + len(kq["mat_top"]["con"]) + len(kq["mat_top"]["cheo_cap"])
    return kem, tl, lan, kq, thang, fp


def chay(a):
    os.makedirs(a.ra, exist_ok=True)
    tl, kg, ts = doc(a.can), doc(a.khong_gian), doc(a.thong_so) if a.thong_so else {}
    ho_so = doc(a.ho_so_loai) if a.ho_so_loai else None
    if ho_so:                                                  # bảo ôn học từ model cho hệ chưa khai
        ts["bao_on"] = {**ho_so_loai.HoSo(ho_so).bao_on(ts.get("bao_on", {})), **ts.get("bao_on", {})}
    pheu = chi_tiet.nhan_pheu(tl)                               # FT hay FD trước khi giải: có bẫy thì cao độ phải chừa thân bẫy
    goc_tl = tl
    khoi = [k["g"] for k in giai_can.doc_can(tl, {**giai_can.MAC_DINH, **ts, "bao_on": ts.get("bao_on", {})})[1]] if ts.get("fp") else []
    lam = lambda ten, **k: mot_cach(tl, kg, ts, khoi, a.can, os.path.join(a.ra, "can-thu-%s.json" % ten), a.khong_chia_lan, a.gio, k)
    tot = lam("0")                                             # dời sang chỗ trống trên mặt bằng trước
    if tot[0] and tot[5] and ts["fp"].get("chinh") is None:
        # dời rồi mà hệ khác hết cao độ: thử song song cách giữ thẳng và các chỗ trống khác, gặp cách đạt thì dừng
        thu = ([] if tot[5]["thang_tu_dau_cho"] else [{"giu_thang": True}]) + [{"chinh": v} for v in bo_tri_fp.cho_thu(ts["fp"], khoi)]
        with ProcessPoolExecutor(max_workers=min(13, max(1, (os.cpu_count() or 2) // 2))) as ex:
            viec = [ex.submit(mot_cach, tl, kg, ts, khoi, a.can, os.path.join(a.ra, "can-thu-v%d.json" % i), a.khong_chia_lan, min(a.gio, 12.0), k) for i, k in enumerate(thu)]
            for v in as_completed(viec):
                try:
                    r = v.result()
                except (giai_can.Loi, subprocess.TimeoutExpired):
                    continue
                if r[0] < tot[0]:
                    tot = r
                if not r[0]:
                    for w in viec:
                        w.cancel()
                    break
    for t in glob.glob(os.path.join(a.ra, "can-thu-*.json")):
        os.remove(t)
    _, tl, lan, kq, thang, fp = tot
    if tl is not goc_tl:
        with open(os.path.join(a.ra, "can-da-sua.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(tl, f, ensure_ascii=False)
    kq["chia_lan"] = {k: v for k, v in lan.items() if k != "tim"} if lan else None
    kq["mat_top"]["noi_thang"], kq["mat_top"]["bo_tri_fp"] = thang, fp
    kq["dat_3d"], kq["dat_mat_top"] = kq["dat"], not kq["mat_top"]["con"] and not kq["mat_top"]["cheo_cap"]      # hai cổng riêng: không va, và nhìn từ trên xuống không chồng
    kq["dat"] = kq["dat_3d"] and kq["dat_mat_top"]
    ten = tl["key"]["can"]
    kq["dau_cho"] = {"pheu": pheu, **chi_tiet.dau_cho(tl, kq, ts, lenh_dung._nut_doan), "thoat": chi_tiet.dau_thoat(tl, ts)}
    kq["ong"] += chi_tiet.ong_dung(kq["dau_cho"])
    tt_day = kq["thong_so"]
    kq["phu_kien"] = phu_kien.phan_loai(kq["ong"], tl, tt_day)
    kq["gia_treo"] = phu_kien.gia_treo(kq["ong"], kq["khoi"], giai_can.doc_khong_gian(kg, ts.get("day_san"))[1], tt_day)
    z0 = ts.get("cot_san", min(x["day"] for x in kg if x["loai"] == "tran"))      # cốt để ghi BOP; bỏ trống thì tính từ mặt trần thấp nhất
    cad = tach_cad.xuat(os.path.join(a.ra, "cad"), ten, kq, kq["phu_kien"], kq["gia_treo"], kg, mau_he(a.mau), z0)
    lenh = lenh_dung.lap(tl, {**kq, "tep_can": os.path.abspath(a.can)}, ts, ho_so, doc(a.co_san) if a.co_san else None)
    for t, d in (("ket-qua.json", kq), ("lenh.json", lenh)):
        with open(os.path.join(a.ra, t), "w", encoding="utf-8", newline="\n") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
    ifc, n, tg, goi = mo_hinh(a.ra, kq, kg, ten, a.ifc_exe, a.mau)
    import trang_xem                                           # nạp muộn: trang_xem dùng lại bảng màu của tệp này
    trang = trang_xem.ghi(os.path.join(a.ra, "can.html"), kq, tl, a.mau, "Căn " + ten)
    tt = {"ok": True, "can": ten, "dat": kq["dat"], "dat_3d": kq["dat_3d"], "dat_mat_top": kq["dat_mat_top"], "cao_do": kq["cao_do"], "nhac": len(kq["nhac"]), "bay_rut_mm": kq["bay_rut_mm"], "cham": len(kq["cham"]["cham"]), "sat": len(kq["cham"]["sat"]), "nuoc_tren": len(kq["cham"]["nuoc_tren"]), "bu": kq["bu"], "mat_top": {k: len(v) if isinstance(v, list) else v for k, v in kq["mat_top"].items()}, "lan": kq["chia_lan"] and {k: v if not isinstance(v, list) else len(v) for k, v in kq["chia_lan"].items()},
          "lenh": {k: len(v) if isinstance(v, list) else v for k, v in lenh["tom_tat"].items()}, "phu_kien": dict(Counter(p["ten"] for p in kq["phu_kien"])), "gia_treo": len(kq["gia_treo"]), "dau_cho": len(kq["dau_cho"]["dau_cho"]), "dau_cho_thieu": len(kq["dau_cho"]["thieu"]), "dau_cho_vuong": sum(bool(r.get("vuong")) for r in kq["dau_cho"]["dau_cho"]), "thoat_thieu": len(kq["dau_cho"]["thoat"]["thieu"]), "pheu": {p["ma"]: p["kieu"] for p in pheu}, "cad": len(cad), "ifc": ifc, "vat": n, "tam_giac": tg, "goi": goi, "trang": trang}
    print(json.dumps(tt, ensure_ascii=False))
    return 0 if kq["dat"] else 1


def main(argv=None):
    p = argparse.ArgumentParser(description="Giải và dựng mô hình 3D một căn hộ từ xref")
    p.add_argument("--can", required=True)
    p.add_argument("--khong-gian", required=True)
    p.add_argument("--thong-so")
    p.add_argument("--ra", required=True)
    p.add_argument("--ifc-exe", default=os.environ.get("LP_IFC_TO_VIEWER"))
    p.add_argument("--co-san", help="kết quả route.unit_existing: trục đứng, đầu phun, thiết bị đã có trong khung căn")
    p.add_argument("--ho-so-loai", help="kết quả route.type_profile: loại ống, hệ, Level đang dùng trong model")
    p.add_argument("--mau", help="bảng màu theo filter view của dự án")
    p.add_argument("--khong-chia-lan", action="store_true")
    p.add_argument("--gio", type=float, default=60.0)
    try:
        return chay(p.parse_args(argv))
    except (giai_can.Loi, OSError, KeyError, ValueError, subprocess.TimeoutExpired) as e:
        print(json.dumps({"ok": False, "error": "%s: %s" % (type(e).__name__, e)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    sys.exit(main())
