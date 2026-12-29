# -*- coding: utf-8 -*-
"""Dòng lệnh của lõi.  python -m lpspec <lệnh> ...

  kiem-ke   quét hai bộ phát hành, lập bảng tờ bản vẽ          -> <job>/inventory_{old,new}.json
  cad       so .dwg / .dxf hai thư mục: thực thể, lớp, chữ; PDF khoanh chỗ đổi -> <job>/cad.json, cad/, so-sanh-cad.html
  khoi-luong-cad mét nét theo lớp, số khối trong từng tệp CAD, bộ cũ | mới (sau cad) -> <job>/khoi_luong_cad.json, khoi-luong-cad.html
  kiem-may  máy này có đủ thư viện, công cụ, phông chữ chưa
  so-sanh   ghép cặp, so chữ + hình, tô PDF sai khác            -> <job>/pairs.json, <job>/pdf/
  phan-tich từ điển dự án, loại phòng, hệ thống, sơ đồ, độ đủ   -> <job>/analysis.json
  thiet-bi  thiết bị theo mã: thông số, đoạn ống, luồng gió, nguồn cấp   -> <job>/equipment.json
  he-thong  nhãn theo hệ: cỡ ống, ống gió, thang máng, busduct, tủ điện sơ đồ nguyên lý, thiết bị lớn -> <job>/systems.json
  truc-dung trục đứng trên sơ đồ nguyên lý: tên trục, mã hệ, cỡ theo từng khoảng tầng (--only KHOÁ…) -> <job>/truc-dung.json
  khoi-luong khối lượng sơ bộ: opentakeoff đo tuyến trên mặt bằng (--only KHOÁ…) -> <job>/quantity.json, boq_so_bo.json
  tuyen      tô tuyến đã đo lên bản vẽ (--only KHOÁ…) -> <job>/tuyen/<khoá>.html tích chọn từng ống, <khoá>.pdf có chú thích
  mat-bang  đọc mặt bằng cơ điện theo căn (DWG, DXF không mở AutoCAD, hoặc PDF): mat-bang doc-can | doc-du-an | doc-lai | liet-ke | cho-de | truc | ghep-so-do | hoc-ky-hieu;
            tham số cùng tên với service.plan_*, REST /v1/mat-bang/<thao tác> và MCP qltk_plan_* (xem references/mat-bang-co-dien.md)
  xref      dựng xref căn hộ nhiều hệ, hành lang, mặt bằng tổng thể từ bản vẽ cả tầng (cần AutoCAD bản đầy đủ): xref kiem-may | tao-ho-so | ho-so | liet-ke | xem | khung-cat | dung | kiem | giao | mat-bang | so-sanh | moc | cap-nhat;
            `xref <lệnh> --help` để xem tham số; cùng lõi với service.xref_*, REST /v1/xref/<tên> và MCP qltk_xref_* (xem skill-con/lp-xref-mep/SKILL.md)
  dien-cad  dựng lại bản shop điện dạng CAD theo thiết lập của hồ sơ (<job>/cad-shop.json: khổ, tỉ lệ, khung tên), không bốc điện lại -> dien/cad.json
  dien      bốc điện: thiết bị, mạch, về tủ, tuyến thi công, lên xuống -> <job>/dien/index.html (thiết lập, duyệt), dien/<khoá>.html|pdf|dxf|dwg (bản shop theo mẫu CAD của nhà thầu), dien.json
  shop-chua-chay  bộ shop chữa cháy dạng CAD từ tuyến đã đo (--only KHOÁ…) -> <job>/shop/fp/<khoá>.dxf|dwg, shop/fp.json
  shop-acmv bộ shop điều hoà thông gió dạng CAD từ tuyến đã đo (--only KHOÁ…) -> <job>/shop/acmv/<khoá>.dxf|dwg, shop/acmv.json
  kien-truc kiểm soát thiết kế kiến trúc năm nội dung, khối lượng cửa -> <job>/kiem-soat-kien-truc.html|xlsx, kiem-soat-thiet-ke.pdf, pdf_kien_truc/
  hai-ben   PDF hai bên toàn tờ: bản cũ | bản mới + bảng thay đổi -> <job>/pdf_split/
  the       thẻ từng điểm: ảnh cắt cũ | mới + mây + chữ đổi gì    -> <job>/pdf_cards/, so-sanh-tung-diem.html
  may       mây đánh dấu ngay trên tờ mới và tờ cũ + bảng kê điểm  -> <job>/pdf_cloud/
  san-pham  hai-ben + the + may
  bang-layout  bảng layout loại căn theo tầng (cần loai_can_goc.json) -> <job>/bang-layout-loai-can.pdf
  du-lieu   bộ dữ liệu chuẩn: bảng JSONL + Parquet, lược đồ, digest   -> <job>/dataset/
  can-ho    đếm căn hộ, phòng theo mã và tầng ở hai bộ           -> <job>/room_schedule.json
  excel     sổ Excel: bản vẽ, căn hộ, loại căn gốc, khối lượng, nguồn -> <job>/thay-doi.xlsx
  goi-xem   gói xem nhẹ để gửi người khác: chỉ trang HTML và tệp trang cần [--pdf khong|nhe|day-du] [--cad] [--max-mb N] [--thu] -> <LPSPEC_OUT>/_goi-xem/<job>, <job>-xem.zip
  tom-tat   in digest của bộ dữ liệu (JSON) — đọc trước khi hỏi sâu
  bao-cao   dựng báo cáo HTML                                   -> <job>/bao-cao.html
  chay      --old <thư mục cũ> --new <thư mục mới> [--du-an <hồ sơ>]: PDF và CAD cùng nằm trong hai thư mục đó, thư mục con tuỳ ý
            kiem-ke -> so-sanh -> phan-tich -> lần lượt service.ORDER:
            cad, khoi-luong-cad, can-ho, thiet-bi, he-thong, khoi-luong, tuyen, dien, shop-chua-chay, shop-acmv, kien-truc, hai-ben, the, may, du-lieu, excel, bao-cao
            (--no-products bỏ hai-ben, the, may; bước hỏng thì in rõ, chạy tiếp, mã thoát 2 ở cuối)

Các lệnh thiet-bi · he-thong · truc-dung · khoi-luong · dien · kien-truc · may · du-lieu · can-ho · excel · tom-tat đi qua lpspec.service — cùng lõi với REST /v1 và MCP.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import caddiff, inventory, numbering
from .config import OUT_DIR, use_job


def _job_dir(name: str) -> Path:
    d = OUT_DIR / name
    d.mkdir(parents=True, exist_ok=True)
    return d


def _progress(tag):
    def fn(i, n, sec):
        print(f"  [{tag}] {i}/{n}  {sec:6.1f}s", flush=True)
    return fn


def _project(job: Path, a) -> dict:
    """Hồ sơ dự án của job: người dùng chỉ định > du-an.json đã có trong job > nhận theo tên tệp. Ghi du-an.json để mọi bước sau dùng cùng một bản."""
    f = job / numbering.PROJECT_FILE
    if f.is_file() and not a.du_an:
        prof = {**json.loads(f.read_text(encoding="utf-8")), "chosen_by": "du-an.json có sẵn trong job"}
    else:
        files = [Path(r) / x for r in (a.old, a.new) for x in inventory.pdf_files(Path(r))] or [Path(r) / x for r in (a.old, a.new) for x in caddiff.cad_files(Path(r))]
        prof = numbering.choose(files, a.du_an)
    f.write_text(json.dumps(prof, ensure_ascii=False, indent=1), encoding="utf-8")
    use_job(job)
    print(f"hồ sơ dự án: {prof['name']} ({prof['chosen_by']})", flush=True)
    return prof


def cmd_inventory(a) -> int:
    for root in (a.old, a.new):
        if not Path(root).is_dir():
            print(f"LỖI: không thấy thư mục {root}")
            return 2
    ghep = [[x.strip() for x in s.split("=", 1)] for s in a.ghep]
    if any(len(g) != 2 or not all(g) for g in ghep):
        print("LỖI: --ghep cần dạng CŨ=MỚI, ví dụ --ghep P-105=P-106")
        return 2
    a.old, a.new = str(Path(a.old).resolve()), str(Path(a.new).resolve())
    n_pdf, n_cad = ([len(fn(Path(r))) for r in (a.old, a.new)] for fn in (inventory.pdf_files, caddiff.cad_files))
    for i, (lab, root) in enumerate((("CŨ", a.old), ("MỚI", a.new))):
        if not n_pdf[i] and not n_cad[i]:
            print(f"LỖI: thư mục bộ {lab} không có tệp .pdf, .dwg hoặc .dxf nào: {root}")
            return 2
        if not n_pdf[i] and n_pdf[1 - i]:
            print(f"CẢNH BÁO: bộ {lab} không có PDF, mọi tờ PDF của bộ kia sẽ không có gì để so; chỉ so được CAD")
    if not any(min(n) for n in (n_pdf, n_cad)):
        print("LỖI: hai bộ không có cùng loại tệp (một bộ chỉ có PDF, bộ kia chỉ có CAD) nên không so được")
        return 2
    job = _job_dir(a.job)
    (job / "job.json").write_text(json.dumps({"old": a.old, "new": a.new, **({"ghep": ghep} if ghep else {})}, ensure_ascii=False), encoding="utf-8")
    prof, both = _project(job, a), {}
    for tag, root in (("old", a.old), ("new", a.new)):
        t0 = time.perf_counter()
        rows = both[tag] = inventory.scan(Path(root), tag, workers=a.workers, progress=_progress(tag), pages_dir=job / "tach-trang" / tag)
        err = [r for r in rows if r["error"]]
        print(f"{tag}: {len(rows)} file, {len(err)} lỗi, {time.perf_counter() - t0:.1f}s")
        for r in err[:10]:
            print("   LỖI", r["rel"], r["error"])
    if (prof.get("numbering") or {}).get("mode") == "auto":
        pick = numbering.assign(both["old"], both["new"], prof)
        prof["numbering"] = {**prof["numbering"], "found": pick}
        (job / numbering.PROJECT_FILE).write_text(json.dumps(prof, ensure_ascii=False, indent=1), encoding="utf-8")
        s = pick["scores"][pick["rule"]]
        print(f"số bản vẽ lấy theo: {pick['label']} — ghép được {s['pairs']} tờ, {s['duplicates']} tờ trùng số")
    for tag, rows in both.items():
        inventory.save(rows, job / f"inventory_{tag}.json")
    return 0


def _plan_parsers(parent) -> None:
    """Mỗi thao tác của service.PLAN_OPS một lệnh con; tham số sinh từ chính chữ ký hàm nên không thể lệch tên với REST và MCP."""
    import inspect

    from . import service
    sub = parent.add_subparsers(dest="op", required=True)
    for op, name in service.PLAN_OPS.items():
        fn = getattr(service, name)
        p = sub.add_parser(op, help=(fn.__doc__ or "").strip().splitlines()[0], description=fn.__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
        for arg in inspect.signature(fn).parameters.values():
            flag, kind = "--" + arg.name.replace("_", "-"), str(arg.annotation)
            if arg.default is inspect.Parameter.empty:
                p.add_argument(flag, dest=arg.name, required=True)
            elif kind == "bool":
                p.add_argument(flag, dest=arg.name, action="store_true")
            elif kind.startswith("list"):
                p.add_argument(flag, dest=arg.name, nargs="*", default=arg.default)
            else:
                p.add_argument(flag, dest=arg.name, type=int if kind == "int" else float if kind.startswith("float") else str, default=arg.default)


def _plan_run(a) -> int:
    from . import service
    given = {k: v for k, v in vars(a).items() if k not in ("job", "cmd", "op")}
    if a.op == "ghep-so-do":
        given["job"] = a.job                                              # --job của lệnh con: hồ sơ đã chạy truc-dung
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        info = getattr(service, service.PLAN_OPS[a.op])(**given)
    except service.ServiceError as exc:
        print(f"LỖI ({exc.code}): {exc.message}")
        return 2
    print(json.dumps(info, ensure_ascii=False, indent=1))
    return 2 if a.op == "doc-du-an" and info["hong"] else 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] == ["xref"]:                    # có bộ lệnh con riêng, không dùng --job
        from .xref import cli as xref
        return xref.main(argv[1:])
    ap = argparse.ArgumentParser(prog="lpspec", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--job", default="so-sanh", help="tên thư mục kết quả trong LPSPEC_OUT")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--old", required=True, help="thư mục bộ phát hành CŨ")
        p.add_argument("--new", required=True, help="thư mục bộ phát hành MỚI")
        p.add_argument("--workers", type=int, default=5)
        p.add_argument("--du-an", default="", help="hồ sơ dự án: tên trong profiles/du-an hoặc đường dẫn .json (bỏ trống = tự nhận)")
        p.add_argument("--ghep", nargs="*", default=[], metavar="CŨ=MỚI", help="ép ghép cặp khi máy ghép nhầm: số bản vẽ cũ = số bản vẽ mới, nhiều cặp cách nhau bằng dấu cách")

    common(sub.add_parser("kiem-ke"))
    p = sub.add_parser("so-sanh"); p.add_argument("--workers", type=int, default=6)
    p.add_argument("--dpi", type=int, default=144); p.add_argument("--no-external", action="store_true")
    sub.add_parser("phan-tich")
    sub.add_parser("bao-cao")
    sub.add_parser("bang-layout")
    sub.add_parser("tinh-trang", help="thiếu / đủ từng hệ theo loại căn và tầng (chạy trước bang-layout)")
    sub.add_parser("kiem-may", help="máy này có đủ thư viện và công cụ chưa")
    for name in ("cad", "khoi-luong-cad", "thiet-bi", "he-thong", "du-lieu", "can-ho", "excel", "tom-tat"):
        sub.add_parser(name)
    p = sub.add_parser("khoi-luong"); p.add_argument("--only", nargs="*", default=[])
    p = sub.add_parser("truc-dung", help="trục đứng trên sơ đồ nguyên lý: tên trục, mã hệ, cỡ theo từng khoảng tầng"); p.add_argument("--only", nargs="*", default=[])
    for name in ("tuyen", "dien", "dien-cad", "shop-chua-chay", "shop-acmv", "kien-truc", "hai-ben", "the", "may", "san-pham"):
        p = sub.add_parser(name); p.add_argument("--workers", type=int, default=6)
        p.add_argument("--only", nargs="*", default=[]); p.add_argument("--force", action="store_true")
    p = sub.add_parser("goi-xem", help="gói xem nhẹ: trang HTML và tệp trang cần, kèm zip")
    p.add_argument("--pdf", choices=("khong", "nhe", "day-du"), default="khong"); p.add_argument("--cad", action="store_true")
    p.add_argument("--max-mb", type=float, default=25.0); p.add_argument("--trang", nargs="*", default=[], help="chỉ gói các trang này")
    p.add_argument("--thu", action="store_true", help="chỉ tính số tệp và dung lượng, không chép")
    _plan_parsers(sub.add_parser("mat-bang", help="đọc mặt bằng cơ điện theo căn"))
    sub.add_parser("xref", help="dựng xref căn hộ, hành lang, mặt bằng tổng thể: xref --help")
    p = sub.add_parser("chay"); common(p)
    p.add_argument("--dpi", type=int, default=144); p.add_argument("--no-external", action="store_true")
    p.add_argument("--no-products", action="store_true", help="không dựng PDF hai bên, thẻ từng điểm và mây (tuyen, hai-ben, the, may)")

    a = ap.parse_args(argv)
    if a.cmd == "xref":                         # chỉ tới đây khi có --job đứng trước
        ap.error("lệnh xref không gắn với job: gõ xref ngay sau lpspec, bỏ --job")
    if a.cmd == "kiem-may":
        from . import doctor
        return doctor.main()
    if a.cmd == "kiem-ke":
        return cmd_inventory(a)
    if a.cmd == "goi-xem":
        from . import service
        try:
            info = service.view_pack(a.job, a.pdf, a.cad, a.max_mb, a.trang or None, a.thu)
        except service.ServiceError as exc:
            print("LỖI", exc.message)
            return 2
        print(json.dumps(info, ensure_ascii=False, indent=1))
        return 0
    if a.cmd == "mat-bang":
        return _plan_run(a)
    if a.cmd == "truc-dung":
        from . import service
        try:
            info = service.run_step(a.job, "truc-dung", only=a.only or None)
        except service.ServiceError as exc:
            print(f"LỖI ({exc.code}): {exc.message}")
            return 2
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps(info, ensure_ascii=False, indent=1))
        return 0
    from . import pipeline                      # nạp muộn: các bước sau cần OpenCV
    return pipeline.dispatch(a)


if __name__ == "__main__":
    sys.exit(main())
