"""Cổng đồng nhất: luật tên tệp DI viết cho IFC/hồ sơ (di-naming-config.json + vendor/iso19650_name.py)
phải cho CÙNG kết quả với luật C# trong Revit (khối <TEN_TEP> của scripts/audit_di_naming.cs).

Ca thử lấy THẲNG từ scripts/test_ten_tep.ps1 (một nguồn ca, không chép tay). Bỏ ca template (.rte / trường 2 = TPL):
mẫu CO-TPL-RO-RVT{năm}-R{xx} chỉ có 5 trường, do audit_di_naming.cs kiểm.
Chạy 2 lượt, rồi PHÁ THỬ: nới từng trường thành ".*" (hoặc bỏ danh sách mã) — mỗi lần phá phải làm ít nhất 1 ca đổi kết quả.
Chạy: py -3.11 test_ten_tep_ifc.py      exit 0 = xanh, 1 = đỏ
"""

from __future__ import annotations

import copy
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PS1 = HERE.parent / "scripts" / "test_ten_tep.ps1"
TOOL = HERE / "vendor" / "iso19650_name.py"
CFG = HERE / "di-naming-config.json"


def load_cases() -> list[tuple[str, str, bool]]:
    rx = re.compile(r"@\('([^']*)',\s*'(\.[a-z]+)',\s*(-?\d+)\)")
    cases = []
    for m in rx.finditer(PS1.read_text(encoding="utf-8")):
        name, ext, exp = m.group(1), m.group(2), int(m.group(3))
        parts = name.split("-")
        if ext == ".rte" or (len(parts) > 1 and parts[1] == "TPL"):
            continue
        cases.append((name, ext, exp == 0))
    return cases


def run(cfg_path: Path, cases) -> list[bool]:
    names = [n + e for n, e, _ in cases]
    out = subprocess.run([sys.executable, str(TOOL), "--config", str(cfg_path), "validate", "--format", "json", *names],
                         capture_output=True, text=True, encoding="utf-8")
    data = json.loads(out.stdout)
    rows = data if isinstance(data, list) else data.get("results") or data.get("names") or []
    return [bool(r.get("valid", r.get("ok"))) for r in rows]


def wrong(cfg_path: Path, cases) -> int:
    got = run(cfg_path, cases)
    if len(got) != len(cases):
        raise SystemExit(f"Công cụ trả {len(got)} dòng cho {len(cases)} ca")
    return sum(1 for g, (_, _, exp) in zip(got, cases) if g != exp)


def main() -> int:
    cases = load_cases()
    if len(cases) < 10:
        print(f"Chỉ đọc được {len(cases)} ca từ {PS1}"); return 1
    s1, s2 = wrong(CFG, cases), wrong(CFG, cases)
    got = run(CFG, cases)
    for (n, e, exp), g in zip(cases, got):
        print(("ĐẠT " if g == exp else "SAI ") + f"[{n}{e}] mong {'đúng' if exp else 'sai'} · công cụ {'đúng' if g else 'sai'}")
    print(f"Lượt 1: {s1} sai / {len(cases)} | Lượt 2: {s2} sai")
    base = json.loads(CFG.read_text(encoding="utf-8"))
    lot = 0
    for i, f in enumerate(base["fields"]):
        broken = copy.deepcopy(base)
        bf = broken["fields"][i]
        bf.pop("codes", None)
        bf["pattern"] = "^.*$"
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as t:
            json.dump(broken, t); tp = Path(t.name)
        sp = wrong(tp, cases); tp.unlink()
        print(f"Phá {f['name']:<11} => {'BẮT' if sp else 'LỌT'} ({sp} ca đổi)")
        lot += sp == 0
    ok = s1 == 0 and s2 == 0 and lot == 0
    print("XANH" if ok else "ĐỎ")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
