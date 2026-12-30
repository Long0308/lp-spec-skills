"""Trang xem kế hoạch: mặt bằng TOP nền trắng, màu hệ theo template, mũi tên dốc một chiều về trục, số thứ tự bước.

    python -X utf8 ve_ke_hoach.py --ke-hoach kh.json --can can.json --bang-mau bang-mau-he-thong.json --ra trang.html
"""
import argparse
import json
import math
import sys
from html import escape

from mang import doc_tep, huong

CHU = {"san_sang": "Sẵn sàng", "cho_buoc_truoc": "Chờ bước trước", "thieu_du_lieu": "Thiếu dữ liệu", "cho_nguoi_chot": "Chờ người chốt", "chua_co_lenh": "Chưa có lệnh", "da_co_san": "Đã có trong model", "dung_o_can_khac": "Dựng ở căn khác"}
MAU_TT = {"dung_o_can_khac": "#5C6795", "san_sang": "#3E8914", "da_co_san": "#3E8914", "cho_buoc_truoc": "#0B4FD9", "thieu_du_lieu": "#5C6795", "cho_nguoi_chot": "#0A2540", "chua_co_lenh": "#D00000"}
MAU_TB = "#0B4FD9"
TEN_TB = {"bon_cau": "Bồn cầu", "lavabo": "Lavabo", "bon_tam": "Bồn tắm", "sen": "Sen", "may_giat": "Máy giặt"}


def bang_mau(tl):
    ra = {}
    for s in tl["systems"]:
        for ma in str(s.get("ma") or "").split(","):
            if ma.strip():
                ra.setdefault(ma.strip(), s["mau"])
    ra.update(tl.get("override") or {})
    return ra


def ve(kh, tl, mau, rong=1180):
    dung = [o for o in kh["ong"] if o["trong_ke_hoach"]]
    xem_het = any(c["ma"] == "CUM-TRUC" for c in kh["can_nguoi_chot"])        # đang chờ chốt cụm trục thì phải thấy đủ các cụm
    truc = [n for n in tl["nodes"] if n["type"] == "truc_riser"]
    pts = [p for o in dung for p in o["diem"]] + [n["xy"] for n in truc if xem_het or n["cum"] in kh["cum_truc"]]
    for n in tl["nodes"]:
        if n["type"] == "thiet_bi" and n.get("bb"):
            pts += [n["bb"][:2], n["bb"][2:]]
    x0, y0, x1, y1 = min(p[0] for p in pts) - 420, min(p[1] for p in pts) - 420, max(p[0] for p in pts) + 420, max(p[1] for p in pts) + 420
    k = rong / (x1 - x0)
    cao = round((y1 - y0) * k)
    T = lambda p: (round((p[0] - x0) * k, 1), round((y1 - p[1]) * k, 1))
    poly = lambda ps: " ".join("%s,%s" % T(p) for p in ps)
    o, nhan, chiem = [], [], []

    def dat(x, y, w, h, cach, vuot=False):
        """Chỗ trống cho một hộp w×h quanh (x, y); `cach` là các độ lệch thử lần lượt."""
        for dx, dy in cach:
            r = (x + dx - w / 2, y + dy - h / 2, x + dx + w / 2, y + dy + h / 2)
            if r[0] > 2 and r[1] > 2 and r[2] < rong - 2 and r[3] < cao - 2 and all(r[2] <= q[0] or q[2] <= r[0] or r[3] <= q[1] or q[3] <= r[1] for q in chiem):
                chiem.append(r)
                return x + dx, y + dy
        return None if vuot else (x + cach[0][0], y + cach[0][1])

    def chu(p, s, c, co=13, gan=16):
        x, y = T(p)
        w = len(s) * co * .56 + 6
        v = dat(x, y, w, co + 5, [(0, -gan), (0, gan + 4), (gan + w / 2, 0), (-gan - w / 2, 0), (gan + w / 2, -gan), (-gan - w / 2, -gan), (gan + w / 2, gan), (-gan - w / 2, gan), (0, -2 * gan), (0, 2 * gan + 4)])
        nhan.append('<text x="%.1f" y="%.1f" font-size="%s" font-weight="700" fill="%s" text-anchor="middle" paint-order="stroke" stroke="#fff" stroke-width="4">%s</text>' % (v[0], v[1] + co * .36, co, c, escape(s)))
    for n in tl["nodes"]:
        if n["type"] == "tuong":
            o.append('<polygon points="%s" fill="#E6ECF5"/>' % poly(n["hinh"]))
    for n in tl["nodes"]:
        if (n["type"] == "hop_truc" and n.get("so_truc")) or (n["type"] == "thiet_bi" and n.get("bb")):
            p, q = T((n["bb"][0], n["bb"][3])), T((n["bb"][2], n["bb"][1]))
            hop = n["type"] == "hop_truc"
            o.append('<rect x="%s" y="%s" width="%.1f" height="%.1f" fill="none" stroke="%s" stroke-width="2" stroke-dasharray="8 5"/>' % (*p, q[0] - p[0], q[1] - p[1], MAU_TB if hop else "#9AA8C7"))
    # vẽ ống thấp trước, ống cao sau, để chỗ giao cắt nhìn đúng ống nào nằm trên
    zt = {}
    for b in kh["buoc"]:
        if b["ong"] and b["diem"] and b["diem"][0]["z_so_khong_che"] is not None:
            zt[b["ong"]] = max(zt.get(b["ong"], -1e9), b["diem"][0]["z_so_khong_che"])
    lop = {}                                      # ống cùng mặt phẳng dốc vẽ chung một lớp, viền trắng chỉ hiện ở chỗ chui qua nhau
    for q in kh["ong"]:
        lop.setdefault((q["trong_ke_hoach"], q["mat_phang"] if q["he"] != "VP" else "VP"), []).append(q)
    rong_ong = lambda q: max(5, (q["co"]["od"] or 60) * k)
    for (tr, _), ds in sorted(lop.items(), key=lambda t: (t[0][0], max(zt.get(q["ten"], {"SP": -3e5, "WP": -2e5}.get(q["he"], -1)) for q in t[1]))):
        if tr:
            o += ['<polyline points="%s" fill="none" stroke="#fff" stroke-width="%.1f" stroke-linejoin="round"/>' % (poly(q["diem"]), rong_ong(q) + 4) for q in ds]
        for q in ds:
            o.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="%.1f" stroke-linejoin="round" stroke-linecap="round"%s/>' % (poly(q["diem"]), mau.get(q["he"], "#5C6795") if tr else "#9AA8C7", rong_ong(q) if tr else 4, "" if tr else ' stroke-dasharray="7 6"'))
    for q in dung:                                # một mũi tên mỗi đoạn thẳng, luôn theo chiều chảy về trục
        if q["he"] == "VP":
            continue
        for a, b in zip(q["diem"], q["diem"][1:]):
            if math.dist(a, b) * k < 34:
                continue
            u = huong(a, b)
            x, y = T((a[0] + (b[0] - a[0]) * .62, a[1] + (b[1] - a[1]) * .62))
            chiem.append((x - 11, y - 11, x + 11, y + 11))
            o.append('<path class="doc" transform="translate(%s,%s) rotate(%.1f)" d="M-9,-8 L10,0 L-9,8 Z" fill="#fff" stroke="%s" stroke-width="2.5"/>' % (x, y, -math.degrees(math.atan2(u[1], u[0])), mau.get(q["he"])))
    for n in truc:
        tr = n["cum"] in kh["cum_truc"]
        x, y = T(n["xy"])
        chiem.append((x - 9, y - 9, x + 9, y + 9))
        o.append('<circle cx="%s" cy="%s" r="9" fill="%s" stroke="#fff" stroke-width="2"/>' % (x, y, mau.get(n["he"]) if tr else "#9AA8C7"))
    for n in tl["nodes"]:
        if n["type"] == "pheu":
            x, y = T(n["xy"])
            chiem.append((x - 10, y - 10, x + 10, y + 10))
            o.append('<rect x="%.1f" y="%.1f" width="20" height="20" fill="#fff" stroke="%s" stroke-width="2.5"/>' % (x - 10, y - 10, mau["WP"]))
    for q in dung:
        a, b = max(zip(q["diem"], q["diem"][1:]), key=lambda t: math.dist(*t))
        w, c = 12 + 8.4 * len(q["ten"]), mau.get(q["he"])
        cho = [T((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)) for f in (.34, .25, .45, .8, .1)]
        x, y = cho[0]
        x, y = dat(x, y, w, 22, [(p[0] - x, p[1] - y) for p in cho] + [(0, -30), (0, 30), (w, 0), (-w, 0)])
        nhan.append('<rect x="%.1f" y="%.1f" width="%.1f" height="22" rx="5" fill="%s" stroke="#fff" stroke-width="2"/><text x="%.1f" y="%.1f" font-size="14" font-weight="700" fill="%s" text-anchor="middle">%s</text>' % (x - w / 2, y - 11, w, c, x, y + 5, "#0A2540" if q["he"] in ("SP", "VP") else "#fff", q["ten"]))
    for n in truc:
        tr = n["cum"] in kh["cum_truc"]
        chu(n["xy"], "Trục " + n["he"] + ("" if tr else " (cụm %d)" % n["cum"]), {"WP": mau["WP"], "RP": mau["RP"]}.get(n["he"], "#0A2540") if tr else "#5C6795", 12, 18)
    for n in tl["nodes"]:
        if n["type"] == "pheu":
            chu(n["xy"], "Phễu " + n["ma"], mau["WP"], 13, 19)
        if n.get("loai") == "thong_tac":
            chu(n["xy"], "CO", "#0A2540", 13, 20)
        if n["type"] == "thiet_bi" and n.get("bb"):
            chu(((n["bb"][0] + n["bb"][2]) / 2, n["bb"][3]), TEN_TB.get(n["loai"], n["loai"]), "#5C6795", 13, 12)
    vong = [(r * math.cos(g * math.pi / 8), -r * math.sin(g * math.pi / 8)) for r in range(18, 150, 6) for g in range(16)]
    for b in kh["buoc"]:
        if not b["diem"]:
            continue
        ds = [p["xy"] for p in b["diem"]]
        x, y = T(ds[0] if len(ds) < 2 else [(ds[0][i] + ds[1][i]) / 2 for i in (0, 1)])
        v = dat(x, y, 23, 23, vong)
        nhan.append('<g class="so" data-b="%s"><title>%s</title><line x1="%s" y1="%s" x2="%.1f" y2="%.1f" stroke="#5C6795" stroke-width="1.2"/><circle cx="%.1f" cy="%.1f" r="11" fill="#fff" stroke="%s" stroke-width="2.2"/><text x="%.1f" y="%.1f" font-size="11.5" font-weight="700" text-anchor="middle" fill="#0A2540">%d</text></g>'
                    % (escape(b["id"]), escape(b["viec"]), x, y, *v, *v, MAU_TT[b["trang_thai"]], v[0], v[1] + 4, b["thu_tu"]))
    return '<svg viewBox="0 0 %d %d" width="100%%" role="img" aria-label="Mặt bằng TOP kế hoạch dựng" font-family="Segoe UI, Arial">%s</svg>' % (rong, cao, "".join(o + nhan))


def _z(p):
    if p["z"] is not None:
        return "%.0f" % p["z"]
    return "" if p["z_so_khong_che"] is None else "MKC %+.0f" % p["z_so_khong_che"]


def trang(kh, tl, mau):
    e = lambda s: escape(str(s))
    g = kh["cao_do_giai"]
    hang = []
    for b in kh["buoc"]:
        c = b["co"] or {}
        hang.append('<tr data-b="%s" class="b"><td>%d</td><td><b>%s</b><br><span class="mo">%s · %s</span></td><td>%s%s</td><td>%s</td><td>%s</td><td>%s</td><td><b style="color:%s">%s</b><br><span class="mo">%s</span></td></tr>' % (
            e(b["id"]), b["thu_tu"], e(b["id"]), e(b["vai"]), e(b["nhom"]), e(b["viec"]), "".join('<br><span class="mo">%s</span>' % e(x) for x in b["ghi_chu"]),
            e("%s %s" % (b["lenh"]["id"], b["lenh"]["op"].split(".")[1]) if b["lenh"] else "chưa có"),
            ("DN%g" % c["dn"] if c.get("dn") else "") + ("<br><span class=mo>OD%g %s</span>" % (c["od"], c["vat_lieu"]) if c.get("od") else "") + ("<br><span class=mo>%s</span>" % e(c["nguon"]) if c.get("nguon") else ""),
            "<br>".join("(%.0f, %.0f) %s" % (*p["xy"], _z(p)) for p in ([b["dau"]] + ([b["cuoi"]] if len(b["diem"]) > 1 else []) if b["dau"] else [])),
            MAU_TT[b["trang_thai"]], CHU[b["trang_thai"]], e(b["thieu_lenh"] if b["trang_thai"] == "chua_co_lenh" else "; ".join(dict.fromkeys(t["truong"] for t in b["thieu"])))))
    muc = {"loi": ("Lỗi", "#D00000"), "canh_bao": ("Cảnh báo", "#0A2540"), "cho": ("Chờ số đo", "#5C6795"), "dat": ("Đạt", "#3E8914")}
    kiem = "".join('<tr><td>%s</td><td style="color:%s"><b>%s</b></td><td>%s</td></tr>' % (k["ma"], muc[k["muc"]][1], muc[k["muc"]][0], e(k["chu"])) for m in muc for k in kh["kiem"] if k["muc"] == m)
    thieu = "".join('<tr><td>%s</td><td>%d</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (e(t["ten"]), t["so_trong_can"], e(t["lenh_ghi"] or "chưa có"), "mở" if t["mo"] else "chưa", e(t["xem_truoc"] or ""), e(t["thieu"])) for t in kh["bang_thieu"])
    chot = "".join("<li><b>%s</b><br>%s%s<br><span class=mo>Tạm tính: %s. Cách chốt: %s.</span></li>" % (e(c["cau_hoi"]), " · ".join(e(_so(x)) for x in c["so_do"]), "<br>" + e(c["bang_chung"]) if c.get("bang_chung") else "", e(c.get("tam_tinh")), e(c.get("cach_chot"))) for c in kh["can_nguoi_chot"])
    can = "".join("<li>%s: <b>%.0f mm</b></li>" % (h, v) for h, v in (g or {}).get("khoang_tran_can", {}).items()) + "".join("<li>Bẫy phễu %s: <b>hơn %.0f mm</b></li>" % (h, v) for h, v in ((g or {}).get("khoang_can_tai_bay") or {}).items())
    tt = kh["tom_tat"]["theo_trang_thai"]
    xn = kh["co_can_xac_nhan"]
    xn = "" if not xn else "<h2>Cỡ ống cần người xác nhận</h2><p class=mo>Bản vẽ không có nhãn gắn đúng các đoạn này; cỡ lấy theo gợi ý ghi ở cột cuối.</p><table><tr><th>Ống</th><th>Từ</th><th>Tới</th><th>Cỡ thiết kế</th><th>Lấy từ</th></tr>%s</table>" % "".join(
        "<tr><td>%s</td><td>(%.0f, %.0f)</td><td>(%.0f, %.0f)</td><td>%s</td><td>%s</td></tr>" % (e(x["ong"]), *x["a"], *x["b"], "DN%g" % x["dn"] if x["dn"] else "chưa có", e(x["nguon"])) for x in xn)
    leg = "".join('<span class="k"><i style="background:%s"></i>%s</span>' % (mau[h], n) for h, n in (("WP", "WP nước thải"), ("SP", "SP thoát phân"), ("VP", "VP thông hơi"), ("RP", "RP nước mưa")))
    leg += "".join('<span class="k"><i class="o" style="border-color:%s"></i>%s %d</span>' % (MAU_TT[t], CHU[t], n) for t, n in tt.items())
    return """<!doctype html><html lang="vi"><meta charset="utf-8"><title>Kế hoạch dựng %s</title><style>
:root{--n:#0B4FD9}body{margin:0;background:#fff;color:#0A2540;font:15px/1.45 Segoe UI,Arial}main{max-width:1320px;margin:0 auto;padding:22px}h1{font-size:25px;margin:0 0 4px}h2{font-size:18px;margin:26px 0 8px}
.mo{color:#5C6795;font-size:13px}table{border-collapse:collapse;width:100%%;font-size:13.5px}td,th{padding:6px 9px;border-bottom:1px solid #E1E8F2;text-align:left;vertical-align:top}th{color:#5C6795;position:sticky;top:0;background:#fff}
.k{display:inline-block;margin:0 16px 6px 0}.k i{display:inline-block;width:26px;height:7px;margin-right:6px;vertical-align:middle}.k i.o{width:11px;height:11px;border:2.5px solid;border-radius:50%%;background:#fff}
svg{border:1px solid #C9D2DD;margin-top:8px}.b{cursor:pointer}.chon td{background:#EAF1FE}.so.chon circle{fill:#0B4FD9}.so.chon text{fill:#fff}.cot{display:grid;grid-template-columns:1fr 1fr;gap:26px}li{margin-bottom:8px}</style>
<main><h1>Kế hoạch dựng thoát nước: %s</h1><div class="mo">Ống trong trần tầng %s, phục vụ tầng %s · WP %s, SP %s, VP uPVC%s · %d bước</div><p>%s</p>%s
<div class="mo">Mũi tên: chiều dốc %g %% về trục. Số trong vòng: thứ tự bước. Nét xám đứt: có trên bản vẽ nhưng không đưa vào kế hoạch. MKC: cao độ so với mặt khống chế (đáy đà thấp nhất, hoặc đáy sàn khi căn không có đà).</div>
%s<div class="cot"><div><h2>Mặt trên trần phải thấp hơn mặt khống chế ít nhất</h2><ul>%s</ul></div><div><h2>Phải đọc từ Revit</h2><ul>%s</ul></div></div>
%s<h2>Các bước</h2><table><tr><th>Số</th><th>Bước</th><th>Việc</th><th>Lệnh</th><th>Cỡ</th><th>Hai đầu (TOP, mm) và cao độ</th><th>Trạng thái</th></tr>%s</table>
<h2>Kiểm trước khi dựng</h2><table>%s</table><h2>Chi tiết và lệnh</h2><table><tr><th>Chi tiết</th><th>Số trong căn</th><th>Lệnh ghi</th><th>Mở</th><th>Xem trước</th><th>Còn thiếu</th></tr>%s</table></main>
<script>document.querySelectorAll('[data-b]').forEach(e=>e.onclick=()=>{document.querySelectorAll('.chon').forEach(x=>x.classList.remove('chon'));document.querySelectorAll('[data-b="'+CSS.escape(e.dataset.b)+'"]').forEach(x=>x.classList.add('chon'))})</script></html>""" % (
        e(kh["can"]["can"]), e(kh["can"]["can"]), kh["tang"]["tran"], kh["tang"]["thoat_phuc_vu"], kh["vat_lieu"]["WP"], kh["vat_lieu"]["SP"], ", PHƯƠNG ÁN: chủ dự án chưa chọn vật liệu" if kh["thong_so"].get("phuong_an") else "", len(kh["buoc"]), leg, ve(kh, tl, mau), kh["doc_phan_tram"],
        "<h2 style='color:#D00000'>Cần người chốt</h2><ul>%s</ul>" % chot if chot else "", can or "<li>Chưa tính được: thiếu đường kính ngoài</li>", "".join("<li>%s <span class=mo>%s</span></li>" % (e(t["truong"]), e(t["doc_tu"])) for t in kh["can_doc_tu_revit"]), xn, "".join(hang), kiem, thieu)


def _so(x):
    if "cum" in x:
        return "Cụm %d: %s, %d mm ống, %d ống nhận nước thiết bị" % (x["cum"], " ".join(t["he"] for t in x["truc"]), x["ong_mm"], x["ong_nhan_nuoc_thiet_bi"])
    if "xy" in x:
        return "(%.0f, %.0f) %s" % (*x["xy"], "có ống" if x.get("co_ong") else "không có ống")
    return ", ".join("%s: %s" % kv for kv in x.items())


def main(argv=None):
    a = argparse.ArgumentParser()
    for k in ("ke-hoach", "can", "bang-mau", "ra"):
        a.add_argument("--" + k, required=True)
    a = a.parse_args(argv)
    kh, tl = doc_tep(a.ke_hoach), doc_tep(a.can)
    if kh["khoa_doc"] != tl.get("khoa_doc") or kh["can"] != tl["key"]:
        print("TỪ CHỐI: kế hoạch không lập từ tệp căn này")
        return 2
    with open(a.ra, "w", encoding="utf-8", newline="\n") as f:
        f.write(trang(kh, tl, bang_mau(doc_tep(a.bang_mau))))
    print(a.ra)
    return 0


if __name__ == "__main__":
    sys.exit(main())
