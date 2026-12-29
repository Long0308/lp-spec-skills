# -*- coding: utf-8 -*-
"""Cổng của bước mat-bang: đọc bản vẽ MẪU TỔNG HỢP (scripts/tao_mau_mat_bang.py) rồi so với đáp án tính tay, sau đó PHÁ THỬ từng luật xem cổng có tố cáo không.

  python cong/gauntlet_mat_bang.py                    mọi ca + mọi lượt phá thử (chạy song song); mã thoát 0 khi mọi ca đạt VÀ mọi lượt phá đều bị bắt
  python cong/gauntlet_mat_bang.py --ca <tên>         một ca
  python cong/gauntlet_mat_bang.py --pha <tên>        một lượt phá
  python cong/gauntlet_mat_bang.py --workers 1        chạy tuần tự

Ca nào cũng đọc tệp DXF hoặc PDF thật qua đúng bộ đọc của lõi. Phá thử thay một hàm hoặc một ngưỡng bằng cách làm dễ dãi hơn rồi chạy lại đúng ca có chỗ hai cách tách nhau.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import math
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "core"), str(ROOT / "scripts")]

import tao_mau_mat_bang as mau  # noqa: E402
from lpspec import caddiff, mep_plan, plan_clearance, plan_graph, plan_network, plan_share, plan_source, plan_space, plan_store, plan_symbols, plan_view, service  # noqa: E402

DA = mau.DAP_AN
_seen: dict = {}


def read(tmp: Path, prof: dict | None = None, turn: tuple | None = None, material: str = "", **opt) -> dict:
    """Tài liệu của một biến thể bản vẽ. `turn` = (độ, lật?) áp lên toạ độ mọi thực thể sau khi đọc."""
    key = json.dumps(opt, sort_keys=True)
    if key not in _seen:
        path = mau.build(tmp / f"m{len(_seen)}.dxf", **opt)
        _seen[key] = (path, plan_source.read(path, {"pdf": {}}))
    path, src = _seen[key]
    if turn:
        src = {**src, "entities": [_turned(e, *turn) for e in src["entities"]]}
    return mep_plan.read_unit(path, prof or profile(), project="mau", material=material, size_table=mau.SIZES, _src=src)


def profile(**over) -> dict:
    p = mep_plan.profile(mau.PROFILE)
    for k, v in over.items():
        p[k] = {**p[k], **v} if isinstance(v, dict) and isinstance(p.get(k), dict) else v
    return p


def _turned(e: dict, deg: float, flip: bool) -> dict:
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    f = lambda q: ((q[0] * (-1 if flip else 1)) * c - q[1] * s, (q[0] * (-1 if flip else 1)) * s + q[1] * c)
    p, b = [f(q) for q in e["p"]], [f(q) for q in ((e["bb"][0], e["bb"][1]), (e["bb"][2], e["bb"][1]), (e["bb"][2], e["bb"][3]), (e["bb"][0], e["bb"][3]))]
    h = {**e["hatch"], "vong": [[f(q) for q in v] for v in e["hatch"]["vong"]]} if e["hatch"] else None
    return {**e, "p": p, "bb": plan_source.bbox(b), "hatch": h, "goc": (180 - e["goc"] if flip else e["goc"]) + deg}


# ------------------------------------------------------------------ các phép kiểm trên một tài liệu

def of(d: dict, kind: str) -> list:
    return [n for n in d["nodes"] if n["type"] == kind]


def same(name: str, got, want) -> list:
    return [] if got == want else [f"{name}: ra {got}, đáp án {want}"]


def near(name: str, got: dict, want: dict, tol: float) -> list:
    out = [f"{name}: thiếu {k}" for k in want if k not in got] + [f"{name}: thừa {k} = {got[k]}" for k in got if k not in want]
    return out + [f"{name} {k}: ra {got[k]:.1f}, đáp án {want[k]:.1f}" for k in want if k in got and abs(got[k] - want[k]) > tol]


def check_core(d: dict) -> list:
    """Số nét, nhãn, ký hiệu, trục, mạng, vai, mã tuyến, chiều dài: không phụ thuộc hướng đặt bản vẽ."""
    t, N = d["tom_tat"], {n["id"]: n for n in d["nodes"]}
    bad = plan_graph.problems(d)
    bad += same("số nét", {h: t["net_theo_he"][h] for h in DA["net"]}, DA["net"]) + same("số nhãn", t["nhan_dn"], DA["nhan"])
    bad += same("nhãn gắn tuyến", sorted((N[e["from"]]["chu"], N[e["to"]]["tuyen"]) for e in d["edges"] if e["type"] == "nhan_gan_doan" and N[e["from"]]["bo_mon"] in ("THOAT", "")), DA["nhan_tuyen"])
    bad += same("trục đứng", sorted(n["he"] for n in of(d, "truc_riser")), DA["truc"]) + same("phễu", (t["pheu"], t["pheu_co_bay"]), DA["pheu"]) + same("thông tắc", t["thong_tac"], DA["thong_tac"])
    routes = {}
    for n in of(d, "doan_tuyen"):
        if n["tuyen"]:
            routes.setdefault(n["tuyen"], set()).add(n["vai"])
    bad += same("mã tuyến", sorted(routes), DA["tuyen"]) + same("vai", {k: sorted(map(str, v)) for k, v in routes.items() if k in DA["vai"]}, {k: [v] for k, v in DA["vai"].items()})
    bad += near("dài về trục", {(x["tuyen"], x["loai"]): x["dai_mm"] for x in d["chieu_dai_ve_truc"]["dau"]}, DA["dai"], 1.0)
    bad += same("đoạn có cỡ đọc được", sum(n["dn_thiet_ke"] is not None for n in of(d, "doan_tuyen") if n["he"] in DA["net"]), DA["doc_duoc"])
    bad += near("ống chung của hai chậu mang mã chậu xa", {c: sum(n["dai_mm"] for n in of(d, "doan_tuyen") if n["tuyen"] == c) for c in DA["dai_ma"]}, DA["dai_ma"], 1.0)
    bad += near("độ cao dốc 1 %", {(x["tuyen"], x["loai"]): x["cao_them_mm"] for x in d["chieu_dai_ve_truc"]["dau"]}, {k: v / 100 for k, v in DA["dai"].items()}, 0.1)
    bad += same("mũi tên", (t["mui_ten"]["thuan"], t["mui_ten"]["nguoc"]), (sum(map(len, mau.ARROWS.values())), 0))
    bad += same("đầu ống chưa rõ", t["dau_ong_chua_ro"], DA["chua_ro"]) + same("thiết bị", t["thiet_bi"], {"bon_cau": 1, "bon_tam": 1, "lavabo": 1, "sen": 1})
    bad += same("số chậu", [n["so_chau"] for n in of(d, "thiet_bi") if n["loai"] == "lavabo"], [2]) + same("mạng không về trục", t["mang_khong_ve_truc"], 2)
    bad += same("đè tim–tim", t["cho_de"], DA["de_tim"])
    return bad


def check_flow(d: dict) -> list:
    """Chuỗi nước: phễu nhận từ đâu; mọi đoạn trong mạng về trục đều có hướng và đi tới được trục qua cạnh chay_ve, do_vao_pheu, pheu_do_ra."""
    N, bad = {n["id"]: n for n in d["nodes"]}, []
    bad += same("nước vào phễu", sorted((p["kieu"], p["canh_sen"], sorted(N[e["to"]].get("kieu") or N[e["to"]]["cua"] for e in d["edges"] if e["type"] == "nuoc_tu" and e["from"] == p["id"])) for p in of(d, "pheu")), DA["nuoc_vao_pheu"])
    go = {}
    for e in d["edges"]:
        if e["type"] in ("chay_ve", "do_vao_pheu", "pheu_do_ra"):
            go.setdefault(e["from"], []).append(e["to"])
    ends = {e["from"] for e in d["edges"] if e["type"] == "keo_ve_riser"}
    touch = {e["to"] for e in d["edges"] if e["type"] == "dau_ong_noi_doan" and N[e["from"]]["type"] == "truc_riser"}
    for i in ends:
        x, step = i, 0
        while x not in touch and go.get(x) and step < 60:
            x, step = go[x][0], step + 1
        if x not in touch:
            bad.append(f"đoạn {N[i]['tuyen']} không đi tới trục theo cạnh chảy")
            break
    return bad


def check_clear(d: dict) -> list:
    k, got = d["khoang_ho"], None
    bad = same("trùng làn", [(t["a"], t["b"], t["tim_tim"], t["dai_mm"]) for t in ({**t, "a": min(t["a"], t["b"]), "b": max(t["a"], t["b"])} for t in k["trung_lan"])], DA["trung_lan"])
    got = {tuple(sorted((x["a"], x["b"]))): x["chenh_tim_toi_thieu_mm"] for x in k["giao_cat"]}
    bad += same("giao cắt", sorted(tuple(sorted((x["a"], x["b"]))) for x in k["giao_cat"]), DA["giao_cat"])
    bad += [f"chênh tim {p}: ra {got.get(p)}, đáp án {v}" for p, v in DA["chenh"].items() if got.get(p) != v]
    bad += near("sát", {tuple(sorted((x["a"], x["b"]))): x["mep_mep"] for x in k["sat"]}, {tuple(sorted(p)): v for p, v in DA["sat"].items()}, 0.2)
    bad += same("âm nền", [(r["ten"], len(r["tim"]), r["day_ong_cach_san_mm"], r["khoang_tran"]) for r in k["tuyen"] if r["am_nen"]], [("LANH DN20", 2, 50, None)])
    bad += same("đường kính ngoài", {r["ten"]: r["od_mm"] for r in k["tuyen"] if r["ten"] in DA["od"]}, DA["od"])
    bad += same("khoang trần", {r["bo_mon"]: (r["tang_phuc_vu"], r["khoang_tran"]) for r in k["tuyen"] if not r["am_nen"]}, {"THOAT": (13, 12), "CAP": (12, 12), "CHAY": (12, 12)})
    bad += [] if all(x["trang_thai"].startswith("cho_cao_do") for x in k["giao_cat"]) and not k["co_cao_do"] else ["giao cắt phải ở trạng thái chờ cao độ"]
    return bad


def check_space(d: dict) -> list:
    t, N = d["tom_tat"], {n["id"]: n for n in d["nodes"]}
    bad = same("tường (hatch, cặp nét)", (t["tuong"] - t["tuong_cap_net"], t["tuong_cap_net"]), DA["tuong"])
    bad += near("phòng m²", {p["ten"]: p["m2"] for p in t["phong"]}, DA["phong"], 0.35)
    bad += same("thiết bị thuộc phòng", sorted((N[e["from"]]["ten"], N[e["to"]]["ten"]) for e in d["edges"] if e["type"] == "thiet_bi_thuoc_phong"), DA["trong_phong"])
    bad += same("xuyên tường (tổng, xiên)", (sum(1 for n in of(d, "cho_xuyen_tuong") if n["he"] in DA["net"]), sum(1 for n in of(d, "cho_xuyen_tuong") if n["he"] in DA["net"] and not n["vuong_goc"])), DA["xuyen"])
    bad += same("bồn cầu cách tường", t["bon_cau_cach_tuong"], DA["bon_cau"]) + same("trục trong hộp", [n["so_truc"] for n in of(d, "hop_truc")], [4])
    way = [e for e in d["edges"] if e["type"] == "huong_ve_truc" and N[e["from"]].get("cua") == "bon_cau"]
    bad += same("hướng bồn cầu về trục", [e["vecto"] for e in way], [DA["huong_bon_cau"]]) + same("trục đích cùng hệ", {N[e["to"]]["he"] == N[e["from"]]["he"] for e in d["edges"] if e["type"] == "huong_ve_truc"}, {True})
    bad += same("kề phòng", len({tuple(sorted((e["from"], e["to"]))) for e in d["edges"] if e["type"] == "phong_ke_phong"}), 1)
    bad += same("cao độ để trống", {n[k] for n in of(d, "vung_tran") for k in ("tran_z", "day_san_z", "day_dam_z")}, {None})
    return bad


def codes(d: dict) -> Counter:
    return Counter(w["ma"] for w in d["canh_bao"])


# ------------------------------------------------------------------ ca

def ca_nen(tmp):
    d = read(tmp)
    return check_core(d) + check_flow(d) + check_clear(d) + check_space(d)


def ca_canh_bao(tmp):
    """Hình không chữ, chữ không hình, chữ sai kiểu, cặp nét sai khoảng cách, lưới thiếu một nét."""
    c = codes(read(tmp))
    bad = same("nét lạc khung", c["lac_khung"], 1)
    bad += same("mũi tên ngược", (codes(read(tmp, mui_ten_nguoc=True))["mui_ten_nguoc"], c["mui_ten_nguoc"]), (1, 0)) + same("hai nhãn khác cỡ", (codes(read(tmp, nhan_trai=True))["nhan_tranh_chap"], c["nhan_tranh_chap"]), (1, 0))
    bad += same("phép dời lệch ghi chú", (codes(read(tmp, doi_sai=True))["doi_lech"], c["doi_lech"]), (1, 0))
    few = read(tmp, hai_he=True)
    bad += same("hai hệ chưa thành cụm trục", {n["do_chac"] for n in of(few, "truc_riser")} - {"suy"}, set())
    blind = profile(vat_the=[{**z, "hinh": "bao_khoi"} if z["ma"] == "GIO-THAI" else z for z in profile()["vat_the"]])
    bad += same("vật có nét mà không ra hình", (codes(read(tmp, blind))["vat_the_khong_hinh"], c["vat_the_khong_hinh"], sorted(len(z["hinh"]) for z in read(tmp)["khoang_ho"]["vat_the"])), (1, 0, [4, 4, 4]))
    bad += same("hình không chữ", c["hinh_khong_chu"], 1) + same("chữ không hình", c["chu_khong_hinh"], 1) + same("chữ sai kiểu", c["chu_sai_kieu"], 0)
    d = read(tmp, doi_chu=True, cap_net_gia=True)
    kinds = sorted((n["kieu"], n["nguon"], n["chu"]) for n in of(d, "pheu") if n["chu"])
    return bad + same("chữ FD cạnh phễu có bẫy", (codes(d)["chu_sai_kieu"], kinds), (1, [("FD", "ca_hai", "FD"), ("FT", "ca_hai", "FD")])) + same("cặp nét cách 70", d["tom_tat"]["thong_tac"], 2)


def ca_xoay(tmp):
    """Xoay 90°, 37°, lật gương: ký hiệu, mạng, vai, mã tuyến, chiều dài không đổi. Ở 37° khung và tường không còn song song trục nên chỉ kiểm phần mạng."""
    out = []
    for turn in ((90, False), (0, True), (180, True)):
        out += [f"xoay {turn}: {b}" for b in check_core(read(tmp, turn=turn)) + check_flow(read(tmp, turn=turn))]
    out += [f"tệp vẽ bằng mét: {b}" for b in check_core(read(tmp, don_vi=True))]
    p = profile(khung={"lop_khung": ""})                             # khung chữ nhật xoay xiên thì hình bao chồng nhau: đọc riêng bộ môn thoát nước, không khung
    path, src = _seen["{}"]
    only = {**src, "entities": [_turned(e, 37, False) for e in src["entities"] if e["bb"][2] < 12500 and e["bb"][3] < 9500]}
    return out + [f"xoay 37: {b}" for b in check_core(mep_plan.read_unit(path, p, project="mau", _src=only)) if not b.startswith("đè")]


def ca_id(tmp):
    """Đọc hai lần cùng tệp: cùng id, cùng thứ tự; id không trùng; đổi một nhãn chỉ đổi phần liên quan."""
    a, b = (mep_plan.read_unit(mau.build(tmp / f"id{n}.dxf"), profile(), project="mau", size_table=mau.SIZES) for n in (1, 2))
    ids = lambda d: [x["id"] for x in d["nodes"] if x["type"] != "tep_nguon"] + [x["id"] for x in d["edges"] if x["type"] != "doc_tu"]
    bad = same("id hai lần đọc", ids(a) == ids(b), True) + same("id trùng", [i for i, n in Counter(ids(a)).items() if n > 1], [])
    c = read(tmp, khong_dn_sp=True)
    gone = set(ids(a)) - set(ids(c))
    return bad + same("bỏ một nhãn thì mất", sorted(i.split("-")[0] for i in gone), ["nhan", "nhan_gan_doan"])


def ca_khong_nhan(tmp):
    """Hệ không có nhãn cỡ: dn_thiet_ke null, không có số đọc được; nhãn hệ khác không được mượn."""
    d = read(tmp, khong_dn_sp=True)
    sp = [n for n in of(d, "doan_tuyen") if n["he"] == "SP"]
    return same("SP không nhãn", ({n["dn_thiet_ke"] for n in sp}, [n["dn_goi_y"] for n in sp if n["dn_goi_y"]]), ({None}, []))


def ca_khong_truc(tmp):
    """Căn không có cụm trục: không nhận đầu ống thiết bị làm trục; hướng lấy theo mũi tên, đầu ra nêu trong cảnh báo; vai và mã tuyến vẫn có."""
    d = read(tmp, thieu_truc=True)
    t = d["tom_tat"]
    routes = {n["tuyen"]: n["vai"] for n in of(d, "doan_tuyen") if n["tuyen"] and n["tuyen"].startswith("WP-") and n["vai"]}
    return same("chưa tới trục thì không có độ cao", ({x["cao_them_mm"] for x in d["chieu_dai_ve_truc"]["dau"]}, {x["toi_truc"] for x in d["chieu_dai_ve_truc"]["dau"]}, len(d["chieu_dai_ve_truc"]["dau"]) > 5), ({None}, {False}, True)) + same("trục", t["truc"], []) + same("mạng không về trục", t["mang_khong_ve_truc"], 5) + same("mũi tên ngược", t["mui_ten"]["nguoc"], 0) + same("mũi tên thuận", t["mui_ten"]["thuan"], 8) + same("vai", routes, {k: v for k, v in DA["vai"].items() if k.startswith("WP-")})


def ca_ong_chinh(tmp):
    """Bỏ thông tắc: báo riêng, ống chính suy theo hướng thẳng qua nút (không phải đường dài nhất: từ phễu cạnh bồn cầu về dài hơn). Bỏ ống ra của phễu: báo riêng phễu đó."""
    d = read(tmp, thieu_co=True)
    main = {n["net_ve"] and tuple(n["b"]) for n in of(d, "doan_tuyen") if n["tuyen"] == "WP-0"}
    bad = same("cảnh báo thiếu thông tắc", (codes(d)["thieu_thong_tac"], codes(read(tmp))["thieu_thong_tac"]), (1, 0)) + same("ống chính suy", (2500.0, 3500.0) in main and (2500.0, 2900.0) in main, True)
    two = read(tmp, hai_co=True)                                     # hai thông tắc: thẳng hàng qua nút thắng, dù thông tắc kia xa hơn 1,4 m
    top = {tuple(n["a"]): n["tuyen"] for n in of(two, "doan_tuyen") if n["he"] == "WP"}
    bad += same("hai thông tắc", (top.get((2500.0, 5000.0)), top.get((6900.0, 4500.0)), codes(two)["ong_chinh_gay"], two["tom_tat"]["thong_tac"]), ("WP-0", "WP-1", 0, 3))
    bad += same("vai nhánh có thông tắc riêng", {n["vai"] for n in of(two, "doan_tuyen") if n["tuyen"] == "WP-1"}, {"ong_chinh_wp"})
    e = read(tmp, pheu_cut=True)
    bad += same("phễu không về trục", (codes(e)["pheu_khong_ve_truc"], codes(e)["pheu_cut"], codes(read(tmp))["pheu_khong_ve_truc"], codes(read(tmp))["ong_chinh_gay"]), (1, 1, 0, 0))
    return bad + same("bên nhường làn", [(t["giu"], t["nhuong"]) for t in read(tmp)["khoang_ho"]["trung_lan"]], [(None, None), ("SP-0", "LANH DN20")])


def ca_co(tmp):
    """Cỡ theo vật liệu: chưa chọn thì trống; uPVC giữ DN đọc được; PP tra theo vai, không theo DN; thông hơi luôn uPVC."""
    none, up, pp = read(tmp), read(tmp, material="upvc"), read(tmp, material="pp")
    size = lambda d, code: {(n["co_dung"] or {}).get("dn") for n in of(d, "doan_tuyen") if n["tuyen"] == code}
    od = lambda d, code: {(n["co_dung"] or {}).get("od_mm") for n in of(d, "doan_tuyen") if n["tuyen"] == code}
    bad = same("chưa chọn", {n["co_dung"] is None and bool(n["co_dung_thieu"]) for n in of(none, "doan_tuyen")}, {True})
    bad += same("uPVC WP-0", size(up, "WP-0"), {"DN80"}) + same("uPVC WP-3.2", size(up, "WP-3.2"), {"DN40"})
    bad += same("PP WP-1 và WP-3.2", (od(pp, "WP-1"), od(pp, "WP-3.2")), ({75}, {50})) + same("thông hơi", {n["co_dung"]["vat_lieu"] for n in of(pp, "doan_tuyen") if n["he"] == "VP"}, {"uPVC"})
    bad += same("DN thiết kế không đổi", [n["dn_thiet_ke"] for n in of(pp, "doan_tuyen")], [n["dn_thiet_ke"] for n in of(none, "doan_tuyen")])
    return bad + same("đoạn chưa rõ vai không có cỡ", {n["co_dung"] for n in of(pp, "doan_tuyen") if n["tuyen"] == "WPb-0"} if not any(n["co_dung"] for n in of(pp, "doan_tuyen") if n["tuyen"] == "WPb-0") else "có cỡ", {None})


def ca_tang(tmp):
    """Hồ sơ không khai tầng điển hình (hoặc khai mà không ghi nguồn): không chồng ống thoát với hệ khác, phải báo thiếu."""
    out = []
    for rule in ([], [{"tang": [12, 13], "nguon": ""}], [{"tang": [11, 12], "nguon": "x"}]):
        d = read(tmp, profile(tang_dien_hinh=rule))
        k, wet = d["khoang_ho"], ("WP", "SP", "VP")
        mixed = [x for g in ("trung_lan", "giao_cat", "sat") for x in k[g] if x["a"].startswith(wet) != x["b"].startswith(wet)]
        out += same(f"tầng điển hình {rule}", (len(mixed), codes(d)["thieu_dien_hinh"], {r["khoang_tran"] for r in k["tuyen"] if r["bo_mon"] == "THOAT"}), (0, 1, {11}))
    return out


def ca_phong(tmp):
    """Góc tường hở 100 vẫn khép được phòng; tường sau bồn cầu lùi 40 thì cảnh báo; không có nền thì báo, không dựng phòng."""
    d, e = read(tmp, ho_goc=True), read(tmp, bon_cau_lech=True)
    bad = same("hở góc", sorted(p["ten"] for p in d["tom_tat"]["phong"]), ["ngăn vệ sinh", "phòng tắm"]) + same("bồn cầu lệch", (e["tom_tat"]["bon_cau_cach_tuong"], codes(e)["bon_cau"]), ([340.0], 1))
    lean = read(tmp, hop_lech=True)
    bad += same("hộp trục có đường chéo lệch 33", [(n["so_truc"], n["nguon"][:3]) for n in of(lean, "hop_truc")], [(4, "khu")])
    f = read(tmp, profile(kien_truc={"lop_nen_rx": ""}))
    return bad + same("không nền", (f["tom_tat"]["phong"], codes(f)["khong_nen"]), ([], 1))


def ca_pdf(tmp):
    """Cùng căn qua đường PDF: trang xoay 90°, hệ theo màu nét, tỉ lệ đọc từ chữ; ra cùng khuôn và cùng số nét, nhãn, thông tắc."""
    f = mau.pdf(tmp / "m.pdf")
    d, base = mep_plan.read_unit(f, profile(), "MẪU-1", "mau", size_table=mau.SIZES), read(tmp)
    t = d["tom_tat"]
    bad = plan_graph.problems(d) + same("khuôn PDF và DXF", sorted(set(base) ^ set(d)), []) + same("đường đọc", d["path_used"], "pdf")
    bad += same("số nét", {h: t["net_theo_he"][h] for h in DA["net"]}, DA["net"]) + same("nhãn", t["nhan_dn"], len(mau.LABELS)) + same("thông tắc", t["thong_tac"], 2)
    length = sum(t["dai_mm_theo_he"].values()) / sum(n["dai_mm"] for n in of(base, "doan_tuyen") if n["he"] in DA["net"] and n.get("do_chac") != "suy")          # PDF mẫu không vẽ ký hiệu ngắt nét
    bad += [] if abs(length - 1) < 0.002 else [f"tổng dài PDF / DXF = {length:.4f}"]
    N = {n["id"]: n for n in d["nodes"]}
    return bad + same("nhãn theo hệ", sorted((N[e["from"]]["chu"], N[e["to"]]["he"]) for e in d["edges"] if e["type"] == "nhan_gan_doan"), sorted((s, "SP" if "SP" in s else "VP" if "VP" in s else "WP") for s, _, _ in mau.LABELS))


def _project(tmp: Path) -> Path:
    """Dự án mẫu: ba căn chung trục T1 (căn thứ ba có trục nước mưa xa hơn 70), hai căn chung T2 lệch (một căn thiếu trục nước mưa), một căn trỏ vào tệp hỏng."""
    root = tmp / "du-an"
    root.mkdir(exist_ok=True)
    mau.build(root / "a.dxf", can="MẪU-A")                             # mỗi căn một chỗ: khác toạ độ thì chỉ so được khoảng cách giữa các ống
    mau.build(root / "b.dxf", can="MẪU-B", khong_dn_sp=True, doi=(40000, 0))
    mau.build(root / "c.dxf", can="MẪU-C", bo_rp=True, doi=(80000, 0))
    mau.build(root / "d.dxf", can="MẪU-D", doi=(120000, 0))
    mau.build(root / "f.dxf", can="MẪU-F", rp_xa=True, doi=(160000, 0))
    (root / "hong.dxf").write_text("không phải DXF", encoding="utf-8")
    (root / "bang-co.json").write_text(json.dumps(mau.SIZES), encoding="utf-8")
    rows = [("MAU-C", "c.dxf", "T2", 3), ("MAU-A", "a.dxf", "T1", 1), ("MAU-B", "b.dxf", "T1", 2), ("MAU-D", "d.dxf", "T2", 4), ("MAU-E", "hong.dxf", "T3", 5), ("MAU-F", "f.dxf", "T1", 6)]
    (root / "tien-do.json").write_text(json.dumps({"du_an": "DU-AN-MAU", "goc": ".", "ho_so": str(mau.PROFILE), "bang_co": "bang-co.json", "kho": "kho", "can": [{"ma": m, "tep": f, "truc": s, "thu_tu": n} for m, f, s, n in rows]}, ensure_ascii=False), encoding="utf-8")
    return root


def ca_du_an(tmp):
    """Cả dự án: đúng thứ tự tiến độ, căn hỏng ghi lỗi nguyên văn, trục dùng chung đối chiếu, gợi ý cỡ từ căn chung trục, đọc lại không đọc CAD, bản vẽ đổi thì gắn cờ."""
    root = _project(tmp)
    r = plan_store.run_project(str(root / "tien-do.json"), workers=1)
    idx = json.loads(Path(r["chi_muc"]).read_text(encoding="utf-8"))
    bad = same("thứ tự", [c["ma"] for c in idx["can"]], ["MAU-A", "MAU-B", "MAU-C", "MAU-D", "MAU-E", "MAU-F"]) + same("căn hỏng", (list(r["hong"]), "LỖI" in Path(r["bang"]).read_text(encoding="utf-8")), (["MAU-E"], True))
    bad += same("trục dùng chung", {n["ten"]: (n["doi_chieu"], n["lech"]) for n in idx["truc_dung_chung"]}, {"T1": ("lệch", [f"khoảng cách RP-{h}: {v} ở MAU-A, {v + 70} ở MAU-F" for h, v in (("SP", 750), ("VP", 500), ("WP", 250))]), "T2": ("lệch", ["hệ RP chỉ có ở MAU-D"]), "T3": ("lệch", ["MAU-E: chưa đọc được căn"])})
    bad += same("khác toạ độ thì không tách ống", ([p["can"] for p in idx["giua_hai_can"]], plan_store.load("DU-AN-MAU", "MAU-A", str(root / "kho"))["can_ben"]), ([], []))
    bad += same("hỏi khi hai bản không trùng chỗ nào", sum("không có ống hay trục nào trùng chỗ" in q["hoi"] for q in idx["cau_hoi"]), 2)
    store = str(root / "kho")
    b = plan_store.load("DU-AN-MAU", "MAU-B", store)
    hint = [n["dn_goi_y"] for n in of(b, "doan_tuyen") if n["he"] == "SP"]
    bad += same("gợi ý SP từ căn chung trục", ({n["dn_thiet_ke"] for n in of(b, "doan_tuyen") if n["he"] == "SP"}, {h and (h["dn"], h["do_chac"], "chung trục T1" in h["nguon"]) for h in hint}), ({None}, {(100, "suy", True)}))
    again = plan_store.run_project(str(root / "tien-do.json"), only=["MAU-A", "MAU-C"], workers=1)
    bad += same("đọc lại khi không đổi", again["doc_lai"], 0) + same("chưa đổi", plan_store.load("DU-AN-MAU", "MAU-A", store)["nguon_da_doi"], False)
    with swap(plan_store, "reader_mark", lambda: "mã đã sửa"):
        bad += same("mã đọc đã sửa thì đọc lại", plan_store.run_project(str(root / "tien-do.json"), only=["MAU-A"], workers=1)["doc_lai"], 1)
    mau.build(root / "a.dxf", can="MẪU-A", khong_dn_sp=True)
    bad += same("bản vẽ đã đổi", plan_store.load("DU-AN-MAU", "MAU-A", store)["nguon_da_doi"], True)
    return bad


def ca_so_do(tmp):
    """Ghép sơ đồ nguyên lý: có tên trục thì khớp đúng một, đúng khoảng tầng và cỡ; không cho tên thì hai trục WP cùng hợp phải để nhieu_ung_vien; hệ sơ đồ không có thì khong_thay."""
    f = mau.build(tmp / "sd.dxf")
    pdf = mau.schematic(tmp / "so-do.pdf")
    store = str(tmp / "kho-sd")
    plan_store.read(str(f), str(mau.PROFILE), "SD", "MAU-1", store)
    one = plan_store.link_schematic("SD", "MAU-1", str(pdf), shaft="T1", store=store)
    doc = plan_store.load("SD", "MAU-1", store)
    links = {plan_graph.index(doc)[0][e["from"]]["he"]: (e["trang_thai"], e["khoang_tang"], e["co"]) for e in doc["edges"] if e["type"] == "riser_ghep_so_do"}
    bad = same("theo tên T1", {k: v for k, v in links.items() if k in ("WP", "SP")}, {"WP": ("khop", ["L12", "L13"], "DN100"), "SP": ("khop", ["L12", "L13"], "DN150")})
    bad += same("hệ không có trên sơ đồ", {x["he"]: x["trang_thai"] for x in one["ket_qua"] if x["he"] in ("VP", "RP")}, {"VP": "khong_thay", "RP": "khong_thay"})
    before = (tmp / "kho-sd" / "SD" / "MAU-1.json").read_bytes()
    wrong = plan_store.link_schematic("SD", "MAU-1", str(pdf), shaft="KHONG-CO", store=store)           # sơ đồ của nơi khác: không trục nào khớp thì không được trộn vào căn
    bad += same("sơ đồ không khớp", (wrong["da_luu"], (tmp / "kho-sd" / "SD" / "MAU-1.json").read_bytes() == before), (False, True))
    two = plan_store.link_schematic("SD", "MAU-1", str(pdf), store=store)
    return bad + same("không cho tên", {x["he"]: (x["trang_thai"], x["so_ung_vien"]) for x in two["ket_qua"] if x["he"] == "WP"}, {"WP": ("nhieu_ung_vien", 2)}) + plan_graph.problems(plan_store.load("SD", "MAU-1", store))


def ca_hoc(tmp):
    """Học dấu hiệu từ một ký hiệu mẫu: dấu hiệu học được phải tìm lại đúng số chỗ, kể cả chỗ xoay khác."""
    f = str(mau.build(tmp / "hoc.dxf"))
    trap = plan_store.learn(f, str(mau.PROFILE), "pheu", x=1200, y=3000, code="hoc-bay", words=["FT"])
    plain = plan_store.learn(f, str(mau.PROFILE), "pheu", x=1200, y=5100)
    co = plan_store.learn(f, str(mau.PROFILE), "thong_tac", x=2550, y=5000)
    head = plan_store.learn(f, str(mau.PROFILE), "dau_ong", x=1500, y=1000)
    bad = same("có bẫy", (trap["dau_hieu"]["co_bay"], trap["so_cho_khop"]), (True, 2)) + same("không bẫy", (plain["dau_hieu"]["co_bay"], plain["so_cho_khop"]), (False, 1))
    bad += same("thông tắc", (co["dau_hieu"]["dai_mm"], co["dau_hieu"]["cach_mm"], co["so_cho_khop"]), ([90.0, 130.0], 45.0, 2)) + same("ống lớn", head["so_cho_khop"], 5)
    try:
        plan_store.learn(f, str(mau.PROFILE), "pheu", x=10500, y=500)
        return bad + ["chỉ vào chỗ trống mà không báo lỗi"]
    except ValueError:
        return bad


def ca_cua_goi(tmp):
    """Ba cửa cùng tên thao tác, cùng tham số: chữ ký service, trường REST, tham số MCP, cờ dòng lệnh; lỗi có mã; đường dẫn mạng bị từ chối."""
    import asyncio
    import inspect

    from lpspec import api, cli, mcp_server
    out = []
    routes = {r.path.rsplit("/", 1)[1]: r for r in api.app.routes if getattr(r, "path", "").startswith("/v1/mat-bang/")}
    out += same("REST", sorted(routes), sorted(service.PLAN_OPS))
    tools = asyncio.run(mcp_server.mcp.list_tools())
    tools = {t.name: t for t in getattr(tools, "tools", tools)}
    for op, name in service.PLAN_OPS.items():
        want = list(inspect.signature(getattr(service, name)).parameters)
        end = inspect.signature(routes[op].endpoint).parameters if op in routes else {}
        body = next(iter(end.values())).annotation if len(end) == 1 else None
        if isinstance(body, str):
            body = getattr(api, body)
        out += same(f"REST {op}", list(body.model_fields) if body is not None and hasattr(body, "model_fields") else list(end), want)
        t = tools.get(f"qltk_{name}")
        spec = (getattr(t, "inputSchema", None) or getattr(t, "input_schema", None)) if t else None
        out += same(f"MCP {op}", list((spec or {}).get("properties") or {}), want)
        with contextlib.redirect_stdout(open(tmp / "help.txt", "w", encoding="utf-8")) as h:
            try:
                cli.main(["mat-bang", op, "--help"])
            except SystemExit:
                pass
        h.close()
        text = (tmp / "help.txt").read_text(encoding="utf-8")
        out += [f"dòng lệnh {op} thiếu --{p.replace('_', '-')}" for p in want if f"--{p.replace('_', '-')}" not in text]
    for call, code in ((lambda: service.plan_load("khong-co", "x", str(tmp)), "not_found"), (lambda: service.plan_read(str(tmp / "khong.dwg"), str(mau.PROFILE)), "not_found"),
                       (lambda: service.plan_read("\\\\may\\x\\a.dwg", str(mau.PROFILE)), "bad_request"), (lambda: service.plan_link_schematic("a", "b"), "bad_request"), (lambda: service.plan_learn_symbol(str(mau.build(tmp / "e.dxf")), str(mau.PROFILE), "la"), "bad_request")):
        try:
            call()
            out.append(f"không báo lỗi {code}")
        except service.ServiceError as exc:
            out += same("mã lỗi", exc.code, code)
    return out


def ca_ban_ve(tmp):
    """Ba bản SVG: nền trắng, đọc được XML, đủ mã tuyến, mã thiết bị, màu theo bảng truyền vào (override thắng), trùng làn có chữ, giao cắt đủ số."""
    import xml.etree.ElementTree as ET
    prof, keep = profile(), {}
    path, src = (read(tmp), _seen["{}"])[1]
    d = mep_plan.read_unit(path, prof, project="mau", size_table=mau.SIZES, _src=src, keep=keep)
    colour = plan_view.colours(prof, {"override": {"WP": "#4C2626"}, "systems": [{"ma": "SP,SW", "mau": "#FF7F00"}, {"ma": "WP,WW", "mau": "#000000"}]})
    out = same("màu", (colour["WP"], colour["SP"], colour["VP"]), ("#4C2626", "#FF7F00", "#3E8914"))
    svg = {k: plan_view.sheet(k, d, prof, colour, keep["nen"]) for k in plan_view.SHEETS}
    for k, s in svg.items():
        texts = ["".join(t.itertext()) for t in ET.fromstring(s).iter("{http://www.w3.org/2000/svg}text")]
        out += [] if '<rect width="100%" height="100%" fill="#FFFFFF"/>' in s else [f"{k}: nền không trắng"]
        if k == "thoat":
            out += [f"thoat thiếu {w}" for w in [*DA["tuyen"][:9], "TB1 bồn cầu", "TB2 bồn tắm", "Hộp trục 1", "300", "CO"] if w not in texts] + [f"thoat thiếu phễu {p}" for p in ("P1 (FD)", "P2 (FT)", "P3 (FT)") if not any(t.startswith(p) for t in texts)]
        if k == "chong":
            out += same("chữ trùng làn", "A" in texts, True) + [f"chong thiếu số {n}" for n in range(1, len(DA["giao_cat"]) + 1) if str(n) not in texts]
        if k == "khong-gian":
            out += [f"khong-gian thiếu phòng {p}" for p in DA["phong"] if not any(t.startswith(p) for t in texts)]
    return out


def ca_ba_can(tmp):
    """Ba căn chung hộc trục vẽ kèm ống của nhau: mỗi ống thuộc đúng một căn, đoạn chung dựng một lần, chiều dài nối tiếp sang bản kia tới trục, WP-0 là ống chính của chính căn, căn có cụm riêng thì không ghi cạnh trục."""
    want, files = mau.DAP_AN_BA_CAN, mau.trio(tmp)
    (tmp / "bang-co.json").write_text(json.dumps(mau.SIZES), encoding="utf-8")
    (tmp / "ba.json").write_text(json.dumps({"du_an": "BA", "goc": ".", "ho_so": str(mau.PROFILE), "bang_co": "bang-co.json", "kho": "kho-ba", "can": [{"ma": m, "tep": files[m].name, "truc": t, "thu_tu": n} for n, (m, t) in enumerate((("C1", "T9"), ("C2", "T8"), ("C3", "T9")), 1)]}), encoding="utf-8")
    r = plan_store.run_project(str(tmp / "ba.json"), workers=1)
    if r["hong"]:
        return [f"hỏng: {r['hong']}"]
    D = {u: plan_store.load("BA", u, str(tmp / "kho-ba")) for u in files}
    idx = json.loads(Path(r["chi_muc"]).read_text(encoding="utf-8"))
    pipe = lambda d, kind: [n for n in of(d, kind) if n["he"] == "WP"]
    bad = [f"{u}: {b}" for u, d in D.items() for b in plan_graph.problems(d)]
    bad += near("dài phải dựng", {u: sum(n["dai_mm"] for n in pipe(d, "doan_tuyen")) for u, d in D.items()}, want["dai_dung"], 1.0)
    bad += near("dài của căn khác trên bản", {u: sum(n["dai_mm"] for n in pipe(d, "doan_tuyen_can_ben")) for u, d in D.items()}, want["dai_ben"], 1.0)
    ends = [tuple(sorted((tuple(n["a"]), tuple(n["b"])))) for d in D.values() for n in pipe(d, "doan_tuyen")]
    bad += same("ống dựng hai lần", [e for e, n in Counter(ends).items() if n > 1], []) + same("mã tuyến", {u: sorted({n["tuyen"] for n in pipe(d, "doan_tuyen")}) for u, d in D.items()}, want["tuyen"])
    bad += same("đoạn chung", {u: sorted((n["tuyen"], n["vai"], sorted(n["ve_tren_ban"])) for n in pipe(d, "doan_tuyen") if n.get("chung_cua") == ["C1", "C2"]) for u, d in D.items()},
                {"C1": [("WP-0", "ong_chinh_wp", ["C1"]), ("WP-0", "ong_chinh_wp", ["C1", "C2", "C3"]), ("WP-1", "ong_chinh_wp", ["C1"]), ("WP-1", "ong_chinh_wp", ["C1"])], "C2": [], "C3": []})
    bad += same("mọi đoạn phải dựng mang mã của chính căn", {u: {n["thuoc_can"] for n in of(d, "doan_tuyen")} for u, d in D.items()}, {u: {u} for u in D})
    bad += same("đoạn chung trên bản khác trỏ về căn dựng", {n["thuoc_can"] for u in ("C2", "C3") for n in pipe(D[u], "doan_tuyen_can_ben")}, {"C1"})
    bad += same("ống chính của C2 chỉ có trên bản C1", sorted(round(n["dai_mm"]) for n in pipe(D["C2"], "doan_tuyen") if n["ve_tren_ban"] == ["C1"]), [900, 1000])
    runs = {(x["ten"], x["loai"]): x for x in D["C2"]["chieu_dai_ve_truc"]["dau"]}
    bad += near("C2 về trục", {k[0]: x["dai_mm"] for k, x in runs.items() if k[1] == "dau_ong"}, {"bồn tắm": want["bon_tam_C2"], "lavabo": want["lavabo_C2"]}, 1.0) + near("C2 độ cao", {k[0]: x["cao_them_mm"] or 0 for k, x in runs.items() if k[1] == "dau_ong"}, {"bồn tắm": want["bon_tam_C2"] / 100, "lavabo": want["lavabo_C2"] / 100}, 0.1)
    bad += same("đầu ống của căn bên", [(n["loai"], n["thuoc_can"]) for n in of(D["C1"], "ky_hieu_can_ben") if n["loai"] == "dau_ong"], [("dau_ong", "C2")]) + same("đầu ống chưa rõ", {d["tom_tat"]["dau_ong_chua_ro"] for d in D.values()}, {0})
    bad += same("nét lạnh của C2 trên bản C1", [(n["thuoc_can"], n["dai_mm"]) for n in of(D["C1"], "doan_tuyen_can_ben") if n["he"] == "LANH"], [("C2", 500.0)])
    bad += same("trong từng căn không có trùng làn", {u: len(d["khoang_ho"]["trung_lan"]) for u, d in D.items()}, {"C1": 0, "C2": 0, "C3": 0})
    bad += same("trùng làn giữa hai căn", [(x["a"], x["b"], x["tim_tim"], x["dai_mm"]) for p in idx["giua_hai_can"] if p["can"] == ["C1", "C2"] for x in p["do"]["trung_lan"]], [("C1 · LANH DN20", "C2 · WP-0", 30.0, 600.0)])
    bad += same("cạnh trục", ([e["can"] for e in idx["can_dung_truc"]], sum("hai cụm trục khác nhau" in q["hoi"] for q in idx["cau_hoi"])), (["C2"], 1))
    alone = mep_plan.read_unit(files["C2"], profile(), "C2", "BA", size_table=mau.SIZES)                 # đọc riêng C2: ống chưa tới trục nên không được in độ cao
    bad += same("C2 đọc riêng", {x["cao_them_mm"] for x in alone["chieu_dai_ve_truc"]["dau"]} - {None}, set())
    svg = (tmp / "kho-ba" / "BA" / "C1.thoat.svg").read_text(encoding="utf-8")
    return bad + same("SVG nói rõ ống căn bên", "ống của căn bên" in svg and 'stroke-dasharray="8 6"' in svg, True)


def _small(lines: list, syms: list, **limits_) -> plan_network.Net:
    """Mạng nhỏ dựng thẳng từ nét và ký hiệu, để thử một luật mà không cần bản vẽ."""
    p = profile()
    p["nguong"] = {**p["nguong"], **limits_}
    ln = [{"id": str(n), "bo_mon": "THOAT", "he": he, "a": a, "b": b, "lop": "", "mau": 0, "net": "", "k": 0} for n, (he, a, b) in enumerate(lines)]
    sy = [{"he": "WP", "ban_kinh": 30, "co_hatch": True, "co_bay": False, "kieu": "FD", **s} for s in syms]
    net = plan_network.Net(ln, sy, p)
    net.solve([s for s in sy if s["loai"] == "mui_ten"], [])
    return net


def ca_luat_nho(tmp):
    """Từng luật trên mạng vài nét: bẫy một chiều, cỡ không đi xuyên phễu, ngắt nét phải thẳng hàng, nhãn chồng chữ, nhãn xa, vật trùm kín ống, quãng trùng ngắn, nhánh thẳng hàng giữ mã, tuyến đổi cỡ không tự cắt."""
    shaft = [{"loai": "dau_ong", "he": h, "xy": (x, 0.0), "ban_kinh": 57} for h, x in (("WP", 0.0), ("SP", 300.0), ("VP", 600.0))]
    trap = lambda x, y, dx: {"loai": "pheu", "xy": (x, y), "co_bay": True, "kieu": "FT", "bay": (x + dx, y)}
    net = _small([("WP", (0, 0), (0, 2000)), ("WP", (175, 2000), (1500, 2000))], [*shaft, trap(0.0, 2000.0, 175)])      # ống về trục chạm TÂM phễu, đuôi bẫy quay ra ngoài: nước không đi ngược bẫy
    bad = same("bẫy một chiều", sorted(net.way), [0])
    drain = lambda y: {"loai": "pheu", "xy": (0.0, float(y))}
    chain = _small([("WP", (0, 0), (0, 1000)), ("WP", (0, 1000), (0, 3000)), ("WP", (0, 3000), (0, 5000))], [*shaft, drain(1000), drain(3000), drain(5000)])
    chain.sizes([{"doan": 1, "dn": 50, "do_chac": "do", "he": "WP"}, {"doan": 0, "dn": 80, "do_chac": "do", "he": "WP"}])
    bad += same("vai hai bên phễu", (chain.role[1][0], chain.role[2][0]), ("pheu_ve_pheu", "pheu_ve_pheu"))
    bad += same("cỡ không đi xuyên phễu", chain.hint.get(2), None)
    cut = _small([("WP", (0, 0), (0, 1000)), ("WP", (45, 1600), (45, 2500)), ("WP", (0, 1900), (0, 3000))], [*shaft, {"loai": "ngat_net", "xy": (0.0, 1000.0)}])
    bad += same("ngắt nét bỏ đầu lệch 45", [round(p["dai"]) for p in cut.pieces if p.get("suy")], [900])
    T = profile()["nguong"]
    P = [{"he": "WP", "a": (0, 0), "b": (2000, 0)}, {"he": "WP", "a": (0, -300), "b": (2000, -300)}]
    tag = lambda s, x, y, he="WP", dn=50, w=300: {"chu": s, "dn": dn, "he": he, "xy": (x + w / 2, y + 50), "bb": (x, y, x + w, y + 100), "goc": 0.0, "k": 0}
    two = [tag("DN80-WP", 1100, 500, dn=80), tag("DN50-WP", 1100, 380)]
    plan_network.attach_labels(two, P, [{"p": [(1050, 550), (1050, 0), (1050, -300)], "k": 0}], T, lambda i: 0)
    bad += same("chồng chữ: trên ứng với trên", [lb["doan"] for lb in two], [0, 1])
    Q = [{"he": "WP", "a": (0, 0), "b": (2000, 0)}, {"he": "WP", "a": (1150, 200), "b": (1150, 1500)}]
    far = [tag("DN50-WP", 1300, 300, w=100)]
    plan_network.attach_labels(far, Q, [], T, lambda i: 0)
    bad += same("nhãn xa theo ống gần nhất, ghi suy", (far[0]["doan"], far[0]["do_chac"]), (1, "suy"))
    weak = _small([("WP", (0, 0), (0, 1000))], shaft)
    weak.sizes([{"doan": 0, "dn": 50, "do_chac": "suy", "he": "WP"}])
    bad += same("nhãn suy không thành cỡ đọc được", (weak.dn, [(h["dn"], h["do_chac"]) for h in weak.hint.values()]), ({}, [(50, "suy")]))
    route = lambda name, a, b, od=60, disc="THOAT": {"ten": name, "he": name, "bo_mon": disc, "od": od, "tim": [(a, b, name)]}
    box = [{"ten": "hộp", "bo_mon": "GIO", "p": [(-500, -500), (2500, -500), (2500, 500), (-500, 500)], "ma": "H", "nua_cao": 100}]
    bad += same("ống nằm trọn trong vật", [(h["b"], h["cat_tim"]) for h in plan_clearance.measure([route("A", (0, 0), (2000, 0))], box, lambda *a: False)["giao_cat"]], [("hộp", True)])
    lap = lambda n: len(plan_clearance.measure([route("A", (0, 0), (1000, 0)), route("B", (1000 - n, 10), (2000, 10), disc="CAP")], [], lambda *a: False)["trung_lan"])
    bad += same("quãng trùng 40 và 80", (lap(40), lap(80)), (0, 1))
    skew = plan_clearance.same_lane((0, 0), (0, 1000), (12, 0), (0, 700), 60)
    bad += same("đoạn xiên nhẹ vẫn là một làn", skew and round(skew[2], 1), 6.0) + same("đoạn xiên 10 % thì không", plan_clearance.same_lane((0, 0), (0, 1000), (100, 0), (0, 1000), 60), None)
    co = lambda x, y: {"loai": "thong_tac", "xy": (float(x), float(y))}
    fork = _small([("WP", (0, 0), (0, 4000)), ("WP", (0, 1000), (1000, 2000)), ("WP", (1000, 2000), (1700, 2700)), ("WP", (1000, 2000), (3500, 2000))], [*shaft, co(0, 4000)])
    bad += same("nhánh thẳng hàng giữ mã, dù ngắn hơn", (fork.code[3], fork.code[4]), ("WP-1", "WP-1.1"))
    d = read(tmp, doi_co=True)
    return bad + same("tuyến đổi cỡ không tự cắt", [x for x in d["khoang_ho"]["giao_cat"] if x["a"] == x["b"]], []) + same("tuyến đổi cỡ có hai đường kính", sorted(r["od_mm"] for r in d["khoang_ho"]["tuyen"] if r["ten"] == "WP-1"), [75, 90])


CASES = {f.__name__[3:]: f for f in (ca_nen, ca_canh_bao, ca_xoay, ca_id, ca_khong_nhan, ca_khong_truc, ca_ong_chinh, ca_co, ca_tang, ca_phong, ca_pdf, ca_du_an, ca_so_do, ca_hoc, ca_cua_goi, ca_ban_ve, ca_ba_can, ca_luat_nho)}


# ------------------------------------------------------------------ phá thử: (ca phải đỏ, cách phá)

@contextlib.contextmanager
def swap(owner, name, new):
    old = getattr(owner, name) if not isinstance(owner, dict) else owner[name]
    (owner.__setitem__ if isinstance(owner, dict) else lambda n, v: setattr(owner, n, v))(name, new)
    try:
        yield
    finally:
        (owner.__setitem__ if isinstance(owner, dict) else lambda n, v: setattr(owner, n, v))(name, old)


def limits(**kw):
    """Đổi ngưỡng của hồ sơ trong lượt phá."""
    base = mep_plan.profile
    return swap(mep_plan, "profile", lambda p: (lambda q: {**q, "nguong": {**q["nguong"], **kw}})(base(p)))


def marks(edit):
    base = mep_plan.profile
    return swap(mep_plan, "profile", lambda p: (lambda q: {**q, "ky_hieu": [edit(dict(s)) for s in q["ky_hieu"]]})(base(p)))


def _nearest_any(self, n, targets, limit, side):
    return min(((math.dist(self.xy[m], self.xy[n]), m) for m in range(len(self.xy)) if self.he[m] == self.he[n] and m != n and self.comp_of(m) != self.comp_of(n)), default=(0, None))[1]


def _comp_of(self, n):
    seen, q = {n}, [n]
    while q:
        x = q.pop()
        for e in (*self.pieces, *self.links):
            if x in (e["u"], e["v"]):
                y = e["v"] if e["u"] == x else e["u"]
                if y not in seen:
                    seen.add(y)
                    q.append(y)
    return min(seen)


@contextlib.contextmanager
def _break_nearest():
    plan_network.Net.comp_of = _comp_of
    with swap(plan_network.Net, "_ahead", _nearest_any):
        yield
    del plan_network.Net.comp_of


_attach = plan_network.attach_labels
_roles, _devices, _number, _measure, _digest = plan_network.Net._roles, plan_network.Net._devices, plan_network.Net._number, plan_clearance.measure, plan_source.digest


def _no_system(labels, *a):
    keep = [lb["he"] for lb in labels]
    for lb in labels:
        lb["he"] = ""
    _attach(labels, *a)
    for lb, he in zip(labels, keep):
        lb["he"] = he


def _by_distance(self):
    self.shaft_of, old = {**self.shaft_of}, self.at
    _devices(self)
    for i, d in self.device.items():
        if d["tb"] is None and d["cach"] is not None and d["cach"] <= self.T["thiet_bi_mm"]:
            d["tb"] = min(range(len(self.fix)), key=lambda j: plan_source.gap_to_box(self.fix[j]["bb"], self.sym[i]["xy"]) if self.sym[i]["he"] in self.fix[j]["he"] else 1e9)
    self.at = old


def _far_first(self):
    far, self.far = self.far, {k: -v for k, v in self.far.items()}
    _number(self)
    self.far = far


def _longest(self, root):
    return max((n for n in self.par if self.comp[n] == self.comp[root]), key=lambda n: self.far[n])


def _size_by_dn(table, material, role, dn, hint):
    want = dn or (hint or {}).get("dn")
    row = next((r for r in table["pp"] if r["design_dn"] == f"DN{want}"), None) if material and table else None
    return ({"vat_lieu": material, "dn": row["dn_pp"], "od_mm": row["od_mm"], "nguon": "theo DN", "do_chac": "do", "trang_thai": ""}, "") if row else (None, "chưa chọn vật liệu" if not material else "không có")


def _clock_digest(*parts):
    return _digest(*parts, time.perf_counter_ns())


def _lanes_as_cross(*a, **k):
    with swap(plan_clearance, "same_lane", lambda *x: None):
        return _measure(*a, **k)


_match = plan_symbols.match_text


def _word_wins(symbols, texts, prof):
    out = _match(symbols, texts, prof)
    for s in symbols:
        if s["loai"] == "pheu" and s.get("chu"):
            s["kieu"], s["co_bay"] = s["chu"], s["chu"] == "FT"
    return out


@contextlib.contextmanager
def edit(module, old: str, new: str):
    """Sửa đúng MỘT chỗ trong mã nguồn của một mô-đun lõi rồi nạp lại định nghĩa; hết lượt thì trả nguyên. Không tìm thấy chỗ sửa thì báo lỗi, không im lặng bỏ qua."""
    src = Path(module.__file__).read_text(encoding="utf-8")
    if src.count(old) != 1:
        raise RuntimeError(f"chỗ phá xuất hiện {src.count(old)} lần trong {Path(module.__file__).name}: {old[:60]}")
    keep = dict(module.__dict__)
    exec(compile(src.replace(old, new), module.__file__, "exec"), module.__dict__)
    try:
        yield
    finally:
        module.__dict__.clear()
        module.__dict__.update(keep)


MUTANTS = {
    # người duyệt độc lập 29/12 tìm ra: trước đó các chỗ này phá mà cổng vẫn xanh
    "goi-y-thanh-co-doc-duoc": ("nen", lambda: edit(mep_plan, "dn_thiet_ke=dn[0] if dn else None", "dn_thiet_ke=dn[0] if dn else (hint or {}).get('dn')")),
    "doc-2-phan-tram": ("nen", lambda: edit(mep_plan, "round(net.far[n] * slope, 1) if", "round(net.far[n] * slope * 2, 1) if")),
    "bo-loc-net-chong": ("nen", lambda: edit(mep_plan, "return [s for n, s in enumerate(out) if not any(", "return [s for n, s in enumerate(out) if True or not any(")),
    "net-lac-khung-van-dua-vao-mang": ("nen", lambda: edit(mep_plan, 'if ln["bo_mon"] in netd and not ln["lac"]]', 'if ln["bo_mon"] in netd]')),
    "bo-ghep-chong-chu": ("luat_nho", lambda: edit(plan_network, "if len(same) >= 2 and len(order) == len(same)", "if False and len(order) == len(same)")),
    "co-di-xuyen-pheu": ("luat_nho", lambda: edit(plan_network, 'if any(t[0] == "pheu" for t in self.at[n]):\n                        continue', "if False:\n                        continue")),
    "mui-ten-nguoc-im-lang": ("canh_bao", lambda: edit(plan_network, "self.arrow_bad.append(k)", "pass")),
    "bay-di-hai-chieu": ("luat_nho", lambda: edit(plan_network, '"qua bẫy của phễu", one_way=True)', '"qua bẫy của phễu")')),
    "bo-xung-dot-nhan": ("canh_bao", lambda: edit(plan_network, 'self.clash.append((k, self.dn[k][0], lb["dn"]))', "pass")),
    "vat-the-khong-tinh": ("luat_nho", lambda: edit(plan_clearance, "if inner:", "if False:")),
    "trung-lan-moi-doan-ngan": ("luat_nho", lambda: edit(plan_clearance, "if hi - lo >= least:", "if hi - lo >= 1:")),
    "khong-soi-khoang-cach-truc": ("du_an", lambda: edit(plan_store, "if abs(sx[k] - sy[k]) > tol:", "if False:")),
    "khong-soi-can-do-ve-cum-khac": ("ba_can", lambda: edit(plan_store, "if gap > tol:", "if False:")),
    "khong-soi-phep-doi-ghi-chu": ("canh_bao", lambda: edit(plan_source, 'f["khop_ghi_chu"] = math.dist(f["doi"], f["doi_ghi_chu"]) <= 1.0', 'f["khop_ghi_chu"] = True')),
    "don-vi-coi-la-mm": ("xoay", lambda: edit(plan_source, "if k is None:\n        k = 1.0", "if True:\n        k = 1.0")),
    "ngat-net-khong-kiem-lech": ("luat_nho", lambda: edit(plan_network, "off <= side and", "True and")),
    "cum-truc-hai-he": ("canh_bao", lambda: limits(cum_truc_so_he=2)),
    # ống của căn nào, ống khuất, và các lỗi H1–H4, M1–M5
    "khong-tach-ong-can-ben": ("ba_can", lambda: swap(plan_share, "neighbours", lambda packs: {u: {} for u in packs})),
    "ong-theo-ban-ve-khong-theo-nuoc": ("ba_can", lambda: swap(plan_share, "owners", lambda net, m: [(u, "do", "", (u,)) for k in range(len(net.pieces)) for u in plan_share.drawn_on(net, k)[:1]])),
    "doan-chung-ca-hai-cung-dung": ("ba_can", lambda: swap(plan_share, "builder", lambda who, users, sheets: None)),
    "vai-doan-chung-theo-mot-can": ("ba_can", lambda: edit(plan_share, 'net.role[k] if who[k][0] == SHARED else None', "None")),
    "net-he-khac-cua-can-ben-van-giu": ("ba_can", lambda: swap(plan_share, "other_lines", lambda *a: {None: []})),
    "do-cao-khi-chua-toi-truc": ("khong_truc", lambda: edit(mep_plan, 'round(net.far[n] * slope, 1) if root[0] == "truc" else None', "round(net.far[n] * slope, 1)")),
    "ong-khuat-chi-la-lien-ket": ("nen", lambda: swap(plan_network.Net, "hidden", lambda self, u, v, why: self.link(u, v, why, sure="suy"))),
    "cum-truc-giong-can-kia-nhat": ("ba_can", lambda: swap(plan_store, "_load", lambda c: -c["WP"]["xy"][0])),
    "nhan-xa-thanh-co-doc-duoc": ("luat_nho", lambda: edit(plan_network, 'if lb["do_chac"] != "do":', "if False:")),
    "nhan-xa-theo-huong-chu": ("luat_nho", lambda: limits(nhan_chac_mm=600.0)),
    "tuyen-doi-co-tu-cat": ("luat_nho", lambda: edit(mep_plan, "if a == b and disc[a] in netd:", "if False:")),
    "nhanh-dai-nhat-giu-ma": ("luat_nho", lambda: edit(plan_network, "best = min(kids[n], key=lambda m: (turned(m) > 10, -far[m])", "best = min(kids[n], key=lambda m: (False, -far[m])")),
    "chau-gan-gianh-ong-chung": ("nen", lambda: edit(plan_network, "for t in sorted(tops, key=key, reverse=True):", "for t in sorted(tops, key=key):")),
    "duong-cheo-phai-trung-tam": ("phong", lambda: swap(plan_space.DEFAULTS, "hop_truc_lech", 0.0)),
    "vat-the-mat-im-lang": ("canh_bao", lambda: swap(plan_clearance, "silent", lambda *a: [])),
    "so-do-khong-khop-van-tron": ("so_do", lambda: edit(plan_store, 'if not any(r["so_ung_vien"] for r in rows):', "if False:")),
    # các lượt có từ đầu
    "nhan-khong-xet-he": ("nen", lambda: swap(plan_network, "attach_labels", _no_system)),
    "ngat-net-nut-gan-nhat": ("nen", _break_nearest),
    "truc-khong-can-cum": ("nen", lambda: limits(cum_truc_so_he=1)),
    "dau-ong-gan-bua": ("nen", lambda: swap(plan_network.Net, "_devices", _by_distance)),
    "danh-so-nguoc": ("nen", lambda: swap(plan_network.Net, "_number", _far_first)),
    "trung-lan-coi-la-giao-cat": ("nen", lambda: swap(plan_clearance, "measure", _lanes_as_cross)),
    "bo-ghi-chu-tren-san": ("nen", lambda: swap(plan_network, "pointed_by", lambda *a: set())),
    "chi-net-bi-chi-am-nen": ("nen", lambda: swap(mep_plan, "_whole_branch", lambda others, touched, T: set(touched))),
    "bo-duoi-bay": ("nen", lambda: limits(duoi_bay_mm=-1.0)),
    "giai-ma-vni-moi-chu": ("nen", lambda: swap(plan_source, "clean_text", caddiff.clean_text)),
    "de-tim-moi-he": ("nen", lambda: limits(de_cach_mm=30.0)),
    "tuong-bo-cap-net": ("nen", lambda: swap(plan_space, "pair_walls", lambda *a: [])),
    "bon-cau-do-lung-khoi": ("phong", lambda: swap(plan_space, "edges_of", lambda p: [])),
    "luoi-thieu-net-van-nhan": ("nen", lambda: marks(lambda s: {**s, "sai_so": {"dem": 1}} if s["ma"] == "pheu-a" else s)),
    "cap-net-sai-khoang-cach": ("canh_bao", lambda: marks(lambda s: {**s, "sai_so_mm": 30} if s["loai"] == "thong_tac" else s)),
    "tin-chu-hon-hinh": ("canh_bao", lambda: swap(plan_symbols, "match_text", _word_wins)),
    "tam-luoi-theo-trung-vi": ("xoay", lambda: swap(plan_symbols, "_hub", lambda es, kind="ARC": plan_symbols._median_point([plan_symbols.mid(e) for e in es if e["t"] == "ARC"]))),
    "khong-tach-duoi-bay-khi-xoay": ("xoay", lambda: swap(plan_symbols, "arc_centre", lambda pts: pts[0])),
    "id-theo-thoi-gian": ("id", lambda: swap(plan_graph, "digest", _clock_digest)),
    "muon-co-he-khac": ("khong_nhan", lambda: swap(plan_network, "attach_labels", _no_system)),
    "truc-la-dau-ong-xa-nhat": ("khong_truc", lambda: limits(cum_truc_so_he=1)),
    "ong-chinh-la-duong-dai-nhat": ("ong_chinh", lambda: swap(plan_network.Net, "_straight_up", _longest)),
    "ong-chinh-tu-thong-tac-xa-nhat": ("ong_chinh", lambda: swap(plan_network.Net, "_pick_clean_out", lambda self, ends: max(ends, key=lambda m: self.far[m]))),
    "ong-thoat-nhuong-lan": ("ong_chinh", lambda: swap(plan_clearance, "_yields", lambda p, r, o: {"giu": "LANH DN20", "nhuong": "SP-0"})),
    "co-pp-theo-dn": ("co", lambda: swap(mep_plan, "build_size", _size_by_dn)),
    "tu-coi-la-dien-hinh": ("tang", lambda: swap(plan_clearance, "typical", lambda p, n: (True, "tự coi là giống"))),
    "khong-bit-khe": ("phong", lambda: swap(plan_space.DEFAULTS, "bit_khe_mm", 0.0)),
    "pdf-bo-xoay-trang": ("pdf", lambda: swap(plan_source, "_scale_text", lambda items: 35.0)),
    "trung-truc-khong-doi-chieu": ("du_an", lambda: swap(plan_store, "_spread", lambda c: {})),
    "khong-soi-ban-ve-doi": ("du_an", lambda: swap(plan_store, "changed", lambda d: False)),
    "khoa-cat-quen-ma-doc": ("du_an", lambda: edit(plan_store, "mep_plan.__version__, reader_mark())", "mep_plan.__version__)")),
    "so-do-chon-ho": ("so_do", lambda: swap(plan_store, "_span_at", lambda s, r, m: s["spans"][0] if s["name"] == "T1" else None)),
    "hoc-khong-do-bay": ("hoc", lambda: swap(plan_symbols, "_median_point", lambda pts: pts[0])),
    "mau-gan-cung": ("ban_ve", lambda: swap(plan_view, "colours", lambda p, t: {h["ma"]: "#000000" for h in [*p["he"], *p["vat_the"]]})),
}


def run_case(name: str) -> tuple:
    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="lpspec_matbang_", ignore_cleanup_errors=True) as tmp:
        _seen.clear()
        try:
            bad = CASES[name](Path(tmp))
        except Exception as exc:                                         # ca ném lỗi là ca hỏng, không được làm dừng cả cổng
            import traceback
            where = traceback.extract_tb(exc.__traceback__)[-1]
            bad = [f"{type(exc).__name__}: {exc} ({Path(where.filename).name}:{where.lineno})"]
    return name, bad, time.perf_counter() - t0


def run_mutant(name: str) -> tuple:
    case, patch = MUTANTS[name]
    with patch():
        _, bad, sec = run_case(case)
    return name, case, bad, sec


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ca", choices=CASES)
    ap.add_argument("--pha", choices=MUTANTS)
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    cases = [a.ca] if a.ca else [] if a.pha else list(CASES)
    mutants = [a.pha] if a.pha else [] if a.ca else list(MUTANTS)
    if a.workers > 1 and len(cases) + len(mutants) > 1:
        with ProcessPoolExecutor(a.workers) as ex:
            f1, f2 = [ex.submit(run_case, c) for c in cases], [ex.submit(run_mutant, m) for m in mutants]
            done, broken = [f.result() for f in f1], [f.result() for f in f2]
    else:
        done, broken = [run_case(c) for c in cases], [run_mutant(m) for m in mutants]
    red = 0
    for name, bad, sec in done:
        red += bool(bad)
        print(f"  {'HỎNG ' if bad else 'ĐẠT  '} {name}  ({sec:.1f}s)" + "".join(f"\n          {b}" for b in bad[:12]))
    if done:
        print(f"ca: {len(done) - red}/{len(done)} đạt")
    missed = 0
    for name, case, bad, sec in broken:
        missed += not bad
        print(f"  {'BẮT ĐƯỢC' if bad else 'LỌT     '} {name} -> ca {case}  ({sec:.1f}s)" + (f": {bad[0][:150]}" if bad else ""))
    if broken:
        print(f"phá thử: {len(broken) - missed}/{len(broken)} bị bắt")
    return 1 if red or missed else 0


if __name__ == "__main__":
    raise SystemExit(main())
