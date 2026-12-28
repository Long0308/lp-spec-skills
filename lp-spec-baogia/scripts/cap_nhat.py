# -*- coding: utf-8 -*-
"""Một lệnh sau khi đổi giá, phạm vi hay mã lõi: làm mới mọi thứ sinh ra, chạy chuỗi và test song song, xuất chữ để soát.

  py -3.13 scripts/cap_nhat.py --du-an da1 --ra "<thư mục làm việc>" [--ho-so "<gói hồ sơ>"] [--cap-moc] [--bo-test]

Thứ tự: xuất web/data/<mã>.js → so dấu vân từng sheet với mốc (tests/moc/dau_van_<mã>.txt) → dựng lại trang lab, tài liệu kiến trúc
→ chuỗi chay_workflow (các bước độc lập chạy cùng lúc) → pytest, test lõi web, test lab → xuất chữ hai file Excel ra <ra>/chu/ và
so từng ô với bản đang ở nơi giao, ghi <ra>/khac_ban_dang_giao.txt. Dấu vân khác mốc mà không có --cap-moc thì dừng, in sheet nào đổi:
đổi có chủ đích thì chạy lại với --cap-moc (có cổng đỏ thì mốc cũ được trả lại). Script không giao file; xong thì đưa <ra>/chu cho giám khảo rồi chạy giao_file.py.

Mã thoát: 0 mọi cổng xanh (chỉ bước lich được bị chặn vì chưa có nhân lực, và bước quet khi không đưa --ho-so) · 1 có cổng đỏ · 2 dấu vân khác mốc, chưa cho phép cập nhật."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "core"))

from lp_baogia import build_workbook, load_project, resolve_logo_path  # noqa: E402
from lp_baogia.delivery import DeliveryError, plan_delivery  # noqa: E402
from lp_baogia.shape import shape_of_project  # noqa: E402
from lp_baogia.text_dump import diff_cells, read_cells, write_dump  # noqa: E402
from lp_baogia.totals_check import excel_totals  # noqa: E402
from lp_baogia.workflow import BLOCKED, RUN_FILE  # noqa: E402

PYTEST_GROUPS = 3
WORKFLOW_OK = (0, 2)  # 2 = có bước bị chặn, không bước nào đỏ; bước nào được phép bị chặn thì unexpected_blocks kiểm
CHILD_ENV = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}


def run(argv: Sequence[str], cwd: Path = SKILL_ROOT) -> tuple[int, str]:
    """Chạy một lệnh, gộp đầu ra; không tìm thấy lệnh thì mã 127."""
    exe = shutil.which(argv[0]) or argv[0]
    try:
        done = subprocess.run([exe, *argv[1:]], cwd=cwd, env=CHILD_ENV, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, check=False)
    except FileNotFoundError as e:
        return 127, str(e)
    return done.returncode, done.stdout.decode("utf-8", errors="replace")


def fingerprints(code: str) -> list[str]:
    """Dấu vân từng sheet của file vừa dựng từ số liệu hiện tại (chưa qua Excel)."""
    with tempfile.TemporaryDirectory() as tmp:
        out = build_workbook(load_project(code), Path(tmp) / f"{code}.xlsx", resolve_logo_path())
        exit_code, text = run([sys.executable, str(SKILL_ROOT / "scripts" / "so_sanh_xlsx.py"), "--dau-van", str(out)])
    if exit_code != 0:
        raise RuntimeError(f"so_sanh_xlsx.py --dau-van lỗi: {text[-300:]}")
    return text.split("\n")[:-1] if text.endswith("\n") else text.split("\n")


def baseline_path(code: str) -> Path:
    return SKILL_ROOT / "tests" / "moc" / f"dau_van_{code}.txt"


def unexpected_blocks(run_dir: Path, has_dossier: bool) -> list[str]:
    """Bước bị chặn ngoài dự kiến ở lượt chuỗi vừa chạy (vd máy thiếu node nên web_thu không chạy): không được coi là xanh."""
    allowed = {"lich"} if has_dossier else {"lich", "quet"}
    last = json.loads((run_dir / RUN_FILE).read_text(encoding="utf-8"))["luot"][-1]
    return [f"{b['id']}: {b['ly_do']}" for b in last["buoc"] if b["trang_thai"] == BLOCKED and b["id"] not in allowed]


def check_baseline(code: str, update: bool) -> bool:
    """So dấu vân với mốc; trả False khi khác mà chưa cho phép cập nhật. Dự án không có mốc thì bỏ qua."""
    path = baseline_path(code)
    now = [line.rstrip("\r") for line in fingerprints(code)]
    if not path.is_file():
        print(f"mốc dấu vân: dự án {code} chưa có mốc, bỏ qua")
        return True
    old = path.read_text(encoding="utf-8").splitlines()
    changed = [line.split(" ", 2)[2] for line in now if line not in old]
    if not changed and len(now) == len(old):
        print("mốc dấu vân: giống hệt")
        return True
    print(f"mốc dấu vân: {len(changed)} sheet đổi: {', '.join(changed)}" + ("; đã cập nhật mốc" if update else ""))
    if update:
        path.write_text("\n".join(now) + "\n", encoding="utf-8", newline="\n")
    return update


def refresh_lab() -> tuple[int, str]:
    """Dựng lại trang lab để bản chép lõi web và số liệu khớp bản gốc; máy không có node_modules của lab thì bỏ qua."""
    lab = SKILL_ROOT / "lab"
    if not (lab / "node_modules").is_dir() or not (lab / "viewer").is_dir():
        return 0, "bỏ qua: máy này chưa có node_modules hoặc lõi viewer của lab"
    exit_code, text = run(["npx", "vite", "build", "-c", "vite.page.config.mjs"], lab)
    return run(["node", "tools/chep_trang.mjs"], lab) if exit_code == 0 else (exit_code, text)


def test_jobs() -> dict[str, tuple[list[str], Path]]:
    files = sorted(str(p.relative_to(SKILL_ROOT)) for p in (SKILL_ROOT / "tests").glob("test_*.py"))
    jobs = {f"pytest {k + 1}/{PYTEST_GROUPS}": ([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *files[k::PYTEST_GROUPS]], SKILL_ROOT)
            for k in range(PYTEST_GROUPS)}
    jobs["lõi web"] = (["node", "--test", *sorted(f"core/{p.name}" for p in (SKILL_ROOT / "web" / "core").glob("*.test.js"))], SKILL_ROOT / "web")
    if (SKILL_ROOT / "lab" / "data").is_dir():  # dữ liệu mô hình chỉ có trên máy đã đo
        jobs["lab"] = (["node", "--test", *sorted(f"tests/{p.name}" for p in (SKILL_ROOT / "lab" / "tests").glob("*.test.mjs"))], SKILL_ROOT / "lab")
    return jobs


def run_tests(log_dir: Path) -> bool:
    jobs = test_jobs()
    log_dir.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        results = dict(zip(jobs, pool.map(lambda job: run(*job), jobs.values())))
    for name, (exit_code, text) in results.items():
        (log_dir / f"{name.replace(' ', '_').replace('/', '-')}.log").write_text(text, encoding="utf-8")
        lines = [ln for ln in text.splitlines() if ln.startswith(("FAILED", "ERROR", "✖")) or " passed" in ln or ln.startswith(("ℹ pass", "ℹ fail"))]
        print(f"{'XANH' if exit_code == 0 else 'ĐỎ  '} {name}: {' · '.join(dict.fromkeys(ln.strip()[:160] for ln in lines)) or text[-200:].strip()}")
    return all(exit_code == 0 for exit_code, _text in results.values())


def dump_and_compare(code: str, run_dir: Path) -> None:
    """Xuất chữ hai file Excel và so với bản đang nằm ở nơi giao."""
    lines: list[str] = []
    try:
        items = plan_delivery(SKILL_ROOT / "du_an" / f"{code}_giao.json", run_dir, code, datetime.now().strftime("%Y%m%d"), "so-sanh")
    except DeliveryError as e:
        items = ()
        print(f"so với bản đang giao: bỏ qua ({e})")
    for source in (run_dir / f"{code}_bao_gia.xlsx", run_dir / "ban_gui" / f"{code}_gui_cdt.xlsx"):
        folder = run_dir / "chu" / source.stem
        for stale in folder.glob("*.txt"):
            stale.unlink()
        print(f"chữ để soát: {folder} ({len(write_dump(source, folder))} sheet)")
        item = next((i for i in items if i.source == source), None)
        previous = item.target if item and item.unchanged else (item.archived[-1][0] if item and item.archived else None)
        if previous:
            changes = diff_cells(read_cells(previous), read_cells(source))
            lines += [f"== {source.name} so với {previous.name}: {len(changes)} ô khác", *changes]
            print(f"so với {previous.name}: {len(changes)} ô khác")
    (run_dir / "khac_ban_dang_giao.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    path = baseline_path(args.code)
    before = path.read_bytes() if path.is_file() else None
    exit_code = 1
    try:
        exit_code = update_all(args)
    finally:
        if exit_code != 0 and before is not None and path.read_bytes() != before:
            path.write_bytes(before)
            print("đã trả lại mốc dấu vân cũ vì chưa xanh hết")
    return exit_code


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--du-an", dest="code", required=True)
    parser.add_argument("--ra", dest="run_dir", required=True, help="thư mục làm việc của chuỗi")
    parser.add_argument("--ho-so", dest="dossier", help="gói hồ sơ bản vẽ (cho bước quet)")
    parser.add_argument("--cap-moc", dest="update_baseline", action="store_true", help="đổi có chủ đích: ghi dấu vân mới làm mốc")
    parser.add_argument("--bo-test", dest="skip_tests", action="store_true", help="bỏ pytest, test web, test lab (chỉ khi vừa chạy xong và chưa sửa mã)")
    return parser.parse_args(argv)


def update_all(args: argparse.Namespace) -> int:
    began, run_dir = time.perf_counter(), Path(args.run_dir).resolve()
    py = lambda script, *rest: run([sys.executable, str(SKILL_ROOT / "scripts" / script), *rest])  # noqa: E731
    exit_code, text = py("xuat_web.py", "--du-an", args.code)
    if exit_code != 0:
        print(f"ĐỎ   xuất dữ liệu web:\n{text[-800:]}")
        return 1
    if not check_baseline(args.code, args.update_baseline):
        print("DỪNG: file dựng ra khác mốc. Đổi có chủ đích thì chạy lại với --cap-moc; không thì tìm chỗ mã làm đổi file.")
        return 2
    ok = True
    for name, (exit_code, text) in {"trang lab": refresh_lab(), "tài liệu kiến trúc": py("ve_kien_truc.py")}.items():
        ok = ok and exit_code == 0
        print(f"{'XANH' if exit_code == 0 else 'ĐỎ  '} {name}: {text.strip().splitlines()[-1][:160] if text.strip() else ''}")
    exit_code, text = py("chay_workflow.py", "--du-an", args.code, "--ra", str(run_dir), *(("--ho-so", args.dossier) if args.dossier else ()))
    print(text[text.rfind("| Bước |"):].rstrip() if "| Bước |" in text else text[-1500:])
    if exit_code not in WORKFLOW_OK:
        print("\n".join(ln for ln in text.splitlines() if ln.startswith(("ĐỎ", "    ")))[:3000])
        return 1
    blocked = unexpected_blocks(run_dir, bool(args.dossier))
    if blocked:
        ok = False
        print("ĐỎ   bước bị chặn ngoài dự kiến: " + " · ".join(blocked))
    if not args.skip_tests:
        ok = run_tests(run_dir / "logs" / "test") and ok
    dump_and_compare(args.code, run_dir)
    totals = excel_totals(run_dir / f"{args.code}_bao_gia.xlsx", shape_of_project(load_project(args.code)).quote_sheets)
    for k, (net, _tax, gross) in enumerate(totals, 1):
        print(f"phương án {k}: {net:,.0f} đ chưa thuế · {gross:,.0f} đ gồm thuế".replace(",", "."))
    print(f"{'MỌI CỔNG XANH' if ok else 'CÓ CỔNG ĐỎ'} · {time.perf_counter() - began:.0f} giây. Tiếp theo: giám khảo đọc {run_dir / 'chu'}, đạt thì "
          f"scripts/giao_file.py --du-an {args.code} --tu \"{run_dir}\" --lam")
    return 0 if ok else 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    sys.exit(main())
