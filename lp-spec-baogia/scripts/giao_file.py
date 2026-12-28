# -*- coding: utf-8 -*-
"""Giao file: chép ba bản (nội bộ, gửi Chủ đầu tư, web) từ thư mục làm việc của chuỗi ra thư mục giao, cất bản cũ vào thư mục lưu.

  py -3.13 giao_file.py --du-an da1 --tu "<thư mục làm việc>" [--ngay YYYYMMDD] [--lam]

Mặc định CHỈ IN KẾ HOẠCH; thêm --lam mới chép. Nơi giao khai ở du_an/<mã>_giao.json. Script không gửi đi đâu.
Từ chối khi: một bước của chuỗi chưa xanh hoặc đã cũ so với mã, số liệu hiện tại; tệp cũ đang mở trong Excel.
Mã thoát: 0 xong (hoặc in xong kế hoạch) · 1 bị từ chối · 2 khai báo thiếu, hỏng."""
import argparse
import sys
from datetime import datetime
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "core"))

from lp_baogia import workflow as wf  # noqa: E402
from lp_baogia.delivery import DeliveryError, deliver, open_files, plan_delivery  # noqa: E402

MAY_BE_BLOCKED = ("quet", "lich")  # thiếu gói hồ sơ hoặc chưa có nhân lực: không ảnh hưởng số tiền trên ba file


def stale_steps(code: str, run_dir: Path) -> list[str]:
    """Bước chưa xanh hoặc phải chạy lại nếu chạy chuỗi bây giờ (lập kế hoạch, không chạy gì)."""
    ctx = wf.WorkflowContext(skill_root=SKILL_ROOT, run_dir=run_dir, code=code)
    outcome = wf.run_workflow(wf.DEFAULT_STEPS, ctx, dry_run=True, log=lambda _line: None)
    return [f"{r.step_id}: {r.reason}" for r in outcome.results if r.step_id not in MAY_BE_BLOCKED and r.status != wf.SKIPPED]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--du-an", dest="code", required=True)
    parser.add_argument("--tu", dest="run_dir", required=True, help="thư mục làm việc của chay_workflow.py")
    parser.add_argument("--ngay", dest="day", default=datetime.now().strftime("%Y%m%d"))
    parser.add_argument("--lam", dest="apply", action="store_true", help="chép thật; không có cờ này thì chỉ in kế hoạch")
    args = parser.parse_args(argv)
    run_dir = Path(args.run_dir).resolve()
    stale = stale_steps(args.code, run_dir)
    if stale:
        print("TỪ CHỐI: chạy lại chay_workflow.py, còn bước chưa xanh hoặc đã cũ:")
        print("\n".join(f"  {s}" for s in stale))
        return 1
    try:
        items = plan_delivery(SKILL_ROOT / "du_an" / f"{args.code}_giao.json", run_dir, args.code, args.day, datetime.now().strftime("%Y%m%d-%H%M%S"))
        for item in items:
            print(f"{'GIỮ ' if item.unchanged else 'GIAO'} {item.source.name} → {item.target}")
            for old, kept in item.archived:
                print(f"     cất bản cũ {old.name} → {kept.name}")
        if not args.apply:
            busy = open_files(items)
            print("KẾ HOẠCH, chưa chép gì; thêm --lam để chép." + (f" Đang mở, phải đóng trước: {', '.join(p.name for p in busy)}" if busy else ""))
            return 0
        print("\n".join(deliver(items)))
    except DeliveryError as e:
        print(f"TỪ CHỐI: {e}")
        return 1 if "đang mở" in str(e) else 2
    print("ĐÃ GIAO")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
