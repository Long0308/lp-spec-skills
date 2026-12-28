# -*- coding: utf-8 -*-
"""Chạy cả chuỗi workflow của skill bằng một lệnh, bỏ qua bước có đầu vào không đổi.

  py -3.13 scripts/chay_workflow.py --du-an da1 --ra "<thư mục làm việc>" [--ho-so "<thư mục gói hồ sơ>"]
                                    [--tu <bước>] [--den <bước>] [--ep] [--phuong-an <số>] [--ke-hoach]

Chuỗi (mã bước, theo thứ tự):
  1 quet        quét gói hồ sơ bản vẽ (cần --ho-so; không có thì "bị chặn", không đỏ) (quet_ho_so.py)
  2 trich       trích Excel nguồn                         (trich_excel.py)
  3 kiem_trich  kiểm bản trích, đối chiếu số gõ tay       (kiem_trich.py)
  4 dung        dựng Excel báo giá                        (lap_bao_gia.py)
  5 tinh_lai    Excel tính lại và lưu                     (tinh_lai.ps1)
  6 cong        cổng G1–G6                                (kiem_bao_gia.py)
  7 luat        kiểm luật tự sửa tay                      (kiem_luat.py)
  8 nhap_sai    máy gõ sai vào từng ô nhập                (kiem_nhap_sai.py; cần Excel)
  9 kich_ban    kịch bản nghiệm thu số tính tay           (kiem_kich_ban.py; cần du_an/<mã>_kich_ban.json)
 10 ban_gui     tách bản gửi chủ đầu tư, chỉ sau khi 7, 8, 9 xanh (xuat_ban_gui.py)
 11 web         xuất dữ liệu web vào thư mục làm việc     (xuat_web.py; KHÔNG ghi đè web/data/<mã>.js)
 12 web_thu     thử web trên trình duyệt                  (web/tests-trinh-duyet/chay.js)
 13 dong_goi    đóng trang web thành một tệp HTML         (dong_goi_web.py)
 14 doi_chieu   tổng file nội bộ = bản gửi = web, web/data không cũ (doi_chieu_tong.py)
 15 lich        xếp lịch; thiếu dữ liệu nhân lực thì "bị chặn", không tính là hỏng (xep_lich.py)
Xong chuỗi thì giao file bằng scripts/giao_file.py (bước riêng, không tự chạy, vì ghi ra ngoài thư mục làm việc).

Mỗi bước có dấu vân sha256 của đầu vào (tệp + lệnh + dấu vân bước nó cần) lưu ở <thư mục làm việc>/workflow_state.json.
Riêng bước quet không băm nội dung gói hồ sơ: dấu vân là danh sách tệp + kích thước + mtime (gói nặng cả trăm MB).
Lần sau dấu vân không đổi, lần trước xanh và đầu ra còn đủ thì "bỏ qua"; bước trước chạy lại thì bước sau cần nó chạy lại.
--ep ép chạy lại mọi bước trong khoảng; --ke-hoach chỉ in kế hoạch, không chạy, không ghi gì.
Bước đỏ thì dừng chuỗi và in tên bước, mã thoát, 20 dòng cuối đầu ra. Đầu ra từng bước ở <thư mục làm việc>/logs/.
Lịch sử các lượt chạy: <thư mục làm việc>/workflow_run.json. Không ghi gì ngoài --ra.

Mã thoát: 0 mọi bước chạy/bỏ qua · 1 có bước đỏ · 2 có bước bị chặn mà không bước nào đỏ · 64 sai tham số."""
import argparse
import importlib.util
import sys
from pathlib import Path
from types import ModuleType

sys.dont_write_bytecode = True  # không ghi __pycache__ vào cây skill: mọi tệp ghi đều nằm trong --ra

SKILL_ROOT = Path(__file__).resolve().parents[1]
EXIT_USAGE = 64


def load_workflow_module() -> ModuleType:
    """Nạp thẳng core/lp_baogia/workflow.py (chỉ thư viện chuẩn) để không phụ thuộc phần còn lại của gói đang được sửa."""
    path = SKILL_ROOT / "core" / "lp_baogia" / "workflow.py"
    spec = importlib.util.spec_from_file_location("lp_baogia_workflow_standalone", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"không nạp được {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class UsageParser(argparse.ArgumentParser):
    """Lỗi tham số thoát mã 64 để không lẫn với mã 2 = có bước bị chặn."""

    def error(self, message: str) -> None:  # type: ignore[override]
        self.print_usage(sys.stderr)
        self.exit(EXIT_USAGE, f"{self.prog}: lỗi tham số: {message}\n")


def build_parser() -> argparse.ArgumentParser:
    parser = UsageParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--du-an", dest="code", required=True, help="mã dự án, vd da1")
    parser.add_argument("--ra", dest="run_dir", required=True, help="thư mục làm việc (mọi tệp ghi nằm trong đây)")
    parser.add_argument("--ho-so", dest="dossier", help="thư mục gói hồ sơ bản vẽ cho bước quet; không khai thì bước quet bị chặn")
    parser.add_argument("--tu", dest="start", help="bước bắt đầu (mã hoặc số thứ tự); mặc định bước đầu")
    parser.add_argument("--den", dest="end", help="bước kết thúc (mã hoặc số thứ tự); mặc định bước cuối")
    parser.add_argument("--ep", dest="force", action="store_true", help="ép chạy lại mọi bước trong khoảng")
    parser.add_argument("--phuong-an", dest="option", type=int, default=1, help="phương án cho bước xếp lịch (mặc định 1; 1..số phương án của dự án)")
    parser.add_argument("--song-song", dest="workers", type=int, default=3, help="số bước chạy cùng lúc khi không cần nhau (mặc định 3; 1 = tuần tự); mỗi lúc chỉ một bước mở Excel")
    parser.add_argument("--ke-hoach", dest="dry_run", action="store_true", help="chỉ in kế hoạch chạy/bỏ qua, không chạy và không ghi")
    return parser


def project_option_count(code: str) -> int | None:
    """Số phương án của dự án (đọc du_an/<mã>.py); None khi không nạp được (bước dựng sẽ báo lỗi riêng, ở đây không chặn)."""
    sys.path.insert(0, str(SKILL_ROOT / "core"))
    try:
        from lp_baogia import load_project  # noqa: PLC0415 — chỉ cần ở đây, giữ workflow.py độc lập với gói

        return load_project(code).n_options
    except Exception:  # noqa: BLE001 — dự án chưa dựng được: để các bước tự báo
        return None


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    n_options = project_option_count(args.code)
    if n_options is not None and not 1 <= args.option <= n_options:
        print(f"LỖI THAM SỐ: dự án {args.code} có {n_options} phương án (1..{n_options}); --phuong-an {args.option} không có trong dự án này.", file=sys.stderr)
        return EXIT_USAGE
    wf = load_workflow_module()
    dossier = Path(args.dossier).resolve() if args.dossier else None
    ctx = wf.WorkflowContext(skill_root=SKILL_ROOT, run_dir=Path(args.run_dir).resolve(), code=args.code, option=args.option, dossier=dossier)
    meta = {"du_an": args.code, "tu": args.start, "den": args.end, "ep": args.force, "phuong_an": args.option, "ke_hoach": args.dry_run, "song_song": args.workers,
            "ho_so": str(dossier) if dossier else None}

    def say(line: str) -> None:
        print(line, flush=True)

    say(f"Workflow {args.code} · thư mục làm việc {ctx.run_dir}" + (" · KẾ HOẠCH (không chạy)" if args.dry_run else ""))
    try:
        outcome = wf.run_workflow(wf.DEFAULT_STEPS, ctx, start=args.start, end=args.end, force=args.force, dry_run=args.dry_run,
                                  log=say, meta=meta, workers=args.workers)
    except wf.WorkflowError as e:
        print(f"LỖI THAM SỐ/KHAI BÁO: {e}", file=sys.stderr)
        return EXIT_USAGE
    for line in wf.format_problems(outcome.results):
        say(line)
    say("")
    for line in wf.format_table(outcome.results, dry_run=args.dry_run, wall=None if args.dry_run else outcome.wall_seconds):
        say(line)
    say(f"Mã thoát {outcome.exit_code}")
    return outcome.exit_code


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
