# -*- coding: utf-8 -*-
"""Dòng lệnh. Mã thoát: 0 đạt, 1 có mục không đạt, 2 lỗi hồ sơ / thiếu AutoCAD."""
from __future__ import annotations

import argparse
import json
import sys
import time

from . import __version__
from .project import ProfileError
from .service import XrefMep, new_profile


def _args(argv):
    p = argparse.ArgumentParser(prog="lpspec xref", description="Xử lý xref MEP: mặt bằng tổng thể, căn hộ nhiều hệ trong một bản vẽ, hành lang, so sánh tầng, cập nhật bản phát hành mới.")
    p.add_argument("--version", action="version", version=__version__)
    s = p.add_subparsers(dest="cmd", required=True, metavar="LỆNH")

    def add(name, text, prof=True):
        q = s.add_parser(name, help=text, description=text)
        if prof:
            q.add_argument("-p", "--ho-so", required=True, help="tên hồ sơ trong thư mục hồ sơ xref (xem kiem-may) hoặc đường dẫn tệp JSON")
            q.add_argument("--root", help="thư mục CAD, thay cho 'root' trong hồ sơ (dùng khi có bản phát hành mới)")
            q.add_argument("--work", help="thư mục làm việc (đường dẫn không dấu)")
        q.add_argument("--json", action="store_true", help="in kết quả dạng JSON")
        return q

    def group(q, need=True):
        q.add_argument("bo", nargs=None if need else "?", help="tên bộ: can-ho, hanh-lang, ...")
        q.add_argument("muc", nargs="*", help="mã mục hoặc mẫu có dấu *, bỏ trống là tất cả")

    add("kiem-may", "Kiểm máy có đủ AutoCAD, thư viện, hồ sơ dự án", False)
    q = add("tao-ho-so", "Tạo hồ sơ dự án trống", False)
    q.add_argument("ten")
    q.add_argument("goc", help="thư mục CAD của dự án")
    add("ho-so", "Xem và soát hồ sơ dự án: tệp nguồn, vùng, gốc toạ độ")
    group(add("liet-ke", "Liệt kê các mục của một bộ và mục nào đã giao"))
    q = add("xem", "Đọc một bản vẽ: xref, điểm chèn, lớp, khối lớn")
    q.add_argument("tep", help="đường dẫn tính từ thư mục CAD")
    q.add_argument("--mat-bang", help="tìm gốc của mặt bằng này trong bản vẽ")
    q = add("khung-cat", "Liệt kê khung XCLIP (ranh từng căn) trong một nguồn")
    q.add_argument("nguon")
    group(add("dung", "Dựng các bộ vào thư mục làm việc (chưa đụng hồ sơ dự án)"))
    q = add("kiem", "Kiểm độc lập: so từng đối tượng của thành phẩm với bản nguồn")
    group(q)
    q.add_argument("--da-giao", action="store_true", help="kiểm bộ đang nằm trong hồ sơ dự án")
    q = add("giao", "Chép bộ đã kiểm đạt vào hồ sơ dự án")
    group(q)
    q.add_argument("--thay", action="store_true", help="cho thay tệp đã có; bản cũ được cất lại")
    q.add_argument("--thu", action="store_true", help="chỉ nói sẽ làm gì, không chép")
    q = add("mat-bang", "Bản vẽ mặt bằng tổng thể: link xref sống hoặc bản độc lập")
    q.add_argument("tang", nargs="+")
    q.add_argument("--bo", help="thêm layout cho từng vùng của bộ này")
    q.add_argument("--doc-lap", action="store_true", help="gộp hẳn xref vào tệp")
    q = add("so-sanh", "So một khu vực giữa các tầng, xuất Excel và PDF")
    group(q)
    q.add_argument("--nen", help="mục làm nền so sánh")
    q.add_argument("--tieu-de")
    q = add("moc", "Ghi mốc nội dung hồ sơ hiện tại, để lần phát hành sau biết đổi gì")
    q.add_argument("--thay", action="store_true")
    q = add("cap-nhat", "So hồ sơ mới với mốc, liệt kê đúng các bộ phải dựng lại")
    q.add_argument("--chap-nhan", action="store_true", help="sau khi giao xong: lấy lần rà gần nhất làm mốc mới")
    return p.parse_args(argv)


def _run(a) -> tuple:
    if a.cmd == "kiem-may":
        r = XrefMep.health()
        return r, r["ok"], [f"xref {r['version']}", f"AutoCAD: {r['autocad'] or 'KHÔNG THẤY accoreconsole.exe'}", "Thư viện: " + ", ".join(f"{k} {v or 'THIẾU'}" for k, v in r["libs"].items()), f"Hồ sơ dự án trong {r['profile_dir']}: " + (", ".join(r["profiles"]) or "chưa có")]
    if a.cmd == "tao-ho-so":
        f = new_profile(a.ten, a.goc)
        return dict(profile=f), True, [f"Đã tạo {f}. Khai tiếp theo skill-con/lp-xref-mep/references/ho-so-du-an.md"]
    X = XrefMep(a.ho_so, a.root, a.work)
    only = getattr(a, "muc", None) or None
    if a.cmd == "ho-so":
        r = dict(X.info(), **X.validate())
        T = [f"{r['name']}. {r['issue']}", f"Thư mục CAD: {r['root']}", f"Thư mục làm việc: {r['work']}", f"{len(r['plans'])} mặt bằng, {r['sources']} nguồn MEP, mốc phát hành: {'đã ghi' if r['baseline'] else 'chưa ghi'}"]
        T += [f"Bộ {k}: {v['items']} mục, {len(v['systems'])} hệ ({', '.join(v['systems'])})" for k, v in r["sets"].items()]
        return r, r["ok"], T + ["SAI: " + x for x in r["problems"]] + ["Cần xem: " + x for x in r.get("warnings", [])] + (["Hồ sơ hợp lệ"] if r["ok"] else [])
    if a.cmd == "liet-ke":
        r = X.items(a.bo, only)
        return r, True, [f"{x['id']:16} {x['dwg']}" + ("  [đã giao]" if x["delivered"] else "") + ("  [không đụng]" if x["protected"] else "") for x in r]
    if a.cmd == "xem":
        r = X.scan(a.tep, a.mat_bang)
        return r, True, [f"{r['entities']} đối tượng, LTSCALE {r['ltscale']}, lớp tắt: {', '.join(r['off']) or 'không'}"] + [f"xref {x['name']} tại {x['insert']}" + ("" if x["scale"] == [1, 1, 0] else f" tỉ lệ/xoay {x['scale']}") for x in r["xrefs"]] + [f"khối lớn {x['name']}: {x['n']} đối tượng" for x in r["big_blocks"]] + ([f"gốc mặt bằng: {r['offset']}"] if a.mat_bang else []) + ["Lớp: " + ", ".join(f"{k} ({n})" for k, n in r["layers"][:25])]
    if a.cmd == "khung-cat":
        r = X.clips(a.nguon)
        return r, True, [f"{x['name']} tại {x['insert']}: {len(x['poly'])} đỉnh" for x in r]
    if a.cmd == "dung":
        t = time.time()
        r = X.build(a.bo, only, lambda k, n: print(f"  {k}/{n} mục, {time.time() - t:.0f} s", file=sys.stderr, flush=True))
        ok = all(x["ok"] for x in r)
        return r, ok, [("ĐẠT  " if x["ok"] else "HỎNG ") + f"{x['id']}: " + ", ".join(f"{k} {v}" for k, v in x["objects"].items()) + f", tỉ lệ 1:{x['scale']}" + ("" if x["ok"] else f"\n     {x['problem']}") + "".join(f"\n     xem lại: {n}" for n in x["notes"]) for x in r] + [f"Thành phẩm: {X.J.out()}"]
    if a.cmd == "kiem":
        r = X.check(a.bo, only, a.da_giao)
        return r, all(x["ok"] for x in r), [("ĐẠT  " if x["ok"] else "HỎNG ") + f"{x['id']}: {x['objects']} đối tượng" + (f", {x['cut']} nét cắt, lệch lớn nhất {x['shift']} mm, kiến trúc {x['arch_m']} m, {x['axes']} trục" if "cut" in x else "") + "".join(f"\n     {p}" for p in x["problems"][:12]) + (f"\n     xem lại {len(x['missed'])} ghi chú trong vùng không lấy: " + "; ".join(x["missed"][:6]) if x.get("missed") else "") for x in r]
    if a.cmd == "giao":
        r = X.deliver(a.bo, only, a.thay, a.thu)
        T = [f"Sẽ chép {len(r['plan'])} tệp"] + ["  " + x for x in r["plan"]] if "plan" in r else [f"Đã chép {r['copied']} tệp, {r['same']} tệp đã giống sẵn, mở lại {r['opened']} bản vẽ"] + ([f"Bản cũ cất tại {r['backup']}"] if r["backup"] else [])
        return r, r["ok"], T + ["VƯỚNG: " + x for x in r["stopped"]]
    if a.cmd == "mat-bang":
        r = [X.floor(t, a.bo, a.doc_lap) for t in a.tang]
        return r, all(x["ok"] for x in r), [("ĐẠT  " if x["ok"] else "HỎNG ") + f"{x['dwg']}: {len(x['layouts'])} layout" + (f", link {x['xref']}" if x["xref"] else ", bản độc lập") + ("" if x["ok"] else "\n     " + x["problem"]) for x in r]
    if a.cmd == "so-sanh":
        r = X.compare(a.bo, only, a.nen, a.tieu_de)
        return r, True, [f"Excel: {r['xlsx']}", f"PDF: {r['pdf']}", f"Nền: {r['ref']}"] + [f"{s}: " + " | ".join(",".join(g) for g in G) for s, G in r["groups"].items()]
    if a.cmd == "moc":
        r = X.baseline(None, a.thay)
        return r, True, [f"Đã ghi mốc {r['items']} mục từ {r['files']} tệp nguồn, {r['issue']}"]
    if a.cmd == "cap-nhat":
        if a.chap_nhan:
            r = X.accept()
            return r, True, [f"Mốc mới: {r['at']}. Mốc cũ cất tại {r['kept']}"]
        r = X.review()
        return r, True, [f"{len(r['files'])} tệp nguồn đổi: " + ", ".join(f["key"] for f in r["files"]), f"{len(r['items'])} trên {r['total']} bộ phải dựng lại"] + [f"  xref dung -p {a.ho_so} {s} " + " ".join(v) for s, v in r["rebuild"].items()] + ["Cần xem: " + w for w in r["warnings"]] + [f"Báo cáo: {r['report']}"]
    raise SystemExit(2)


def main(argv=None) -> int:
    for f in (sys.stdout, sys.stderr):
        if hasattr(f, "reconfigure"):
            f.reconfigure(encoding="utf-8")
    a = _args(argv)
    try:
        r, ok, T = _run(a)
    except (ProfileError, RuntimeError) as x:       # CadError và lỗi từ tiến trình con đều là RuntimeError
        print(json.dumps(dict(error=str(x)), ensure_ascii=False) if a.json else f"DỪNG: {x}", file=sys.stdout if a.json else sys.stderr)
        return 2
    print(json.dumps(r, ensure_ascii=False, default=str) if a.json else "\n".join(T))
    return 0 if ok else 1
