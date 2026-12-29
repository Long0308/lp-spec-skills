# -*- coding: utf-8 -*-
"""Đóng gói skill thành một tệp zip chép sang máy khác.

    python scripts/dong_goi.py [--ra <thư mục>] [--gon]

Mặc định kèm sẵn công cụ CAD và đo tuyến để máy đích không cần tải từ GitHub; --gon thì bỏ ra, bộ cài sẽ tự tải đúng SHA-256.
Hai công cụ đó giữ nguyên giấy phép AGPL-3.0 (tệp LICENSE đi cùng): chuyển trong nội bộ được; đưa gói cho bên ngoài thì dùng --gon.
Chỉ lấy tệp theo danh sách cho phép; gặp tên tệp hay nội dung giống khoá bí mật thì DỪNG.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import zipfile
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "core"))
from lpspec import __version__, quantity  # noqa: E402

import xuat_huong_dan_pdf  # noqa: E402

TAKE = ("SKILL.md", "requirements.txt", "CAI-DAT.cmd", "SO-SANH.cmd", "MO-TRANG-WEB.cmd", "GAN-SKILL.cmd", "GAN-MCP.cmd", "HUONG-DAN-CAI-DAT.md", "HUONG-DAN.html", "HUONG-DAN.pdf", "HUONG-DAN-PROMPT.html", "HUONG-DAN-PROMPT.pdf", "huong-dan/*", "ho-so-mau/**/*", "core/**/*", "scripts/*", "cong/*", "native/lpfast/*", "native/lpfast/src/*", "tests/*", "profiles/**/*", "references/*", "skill-con/**/*", "vendor/vni.py", "vendor/gsap/*")
TOOLS = ("vendor/maiyulao-cad/bin/**/*", "vendor/maiyulao-cad/LICENSE*", "vendor/opentakeoff/backend/**/*", "vendor/opentakeoff/_pydeps/**/*", "vendor/opentakeoff/docs/**/*", "vendor/opentakeoff/LICENSE", "vendor/opentakeoff/NOTICE")
CASE_DATA = re.compile(r"^(references/ca-|cong/(moc_|gauntlet_))")       # nhật ký, mốc DWG và cổng chỉ chạy được với mốc đó: có tên tờ, số liệu của khách hàng
LEAVE = re.compile(r"(^|/)(__pycache__|\.git|\.pytest_cache|_tai)(/|$)|\.(pyc|tmp|log|zip)$")
SECRET_NAME = re.compile(r"(^|/)(\.env[^/]*|[^/]*(license\d*\.json|api_key|credentials|secret)[^/]*|[^/]*\.(pem|pfx|key))$", re.I)
SECRET_TEXT = re.compile(rb"sk-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{30,}|eyJ[A-Za-z0-9_-]{20,}\.eyJ|-----BEGIN [A-Z ]*PRIVATE KEY")


def boq_extract() -> bytes | None:
    """Phần bảng hệ của MepfSettings.json mà quantity.boq_table đọc; mọi mục khác của tệp cài đặt không đi theo gói."""
    if not quantity.MEPF_SETTINGS.is_file():
        return quantity.BOQ_COPY.read_bytes() if quantity.BOQ_COPY.is_file() else None
    data = json.loads(quantity.MEPF_SETTINGS.read_text(encoding="utf-8-sig"))
    keep = ("layerKeywordsText", "systemAbbrev", "revitSystemName", "descriptionVi", "material", "tenderPackage")
    return json.dumps({fam: [{k: r.get(k) for k in keep} for r in data.get(fam) or []] for fam in quantity._FAMILY_CLS}, ensure_ascii=False, indent=1).encode("utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ra", default=str(SKILL.parent / "_goi"))
    ap.add_argument("--gon", action="store_true", help="để đưa ra ngoài: không kèm công cụ CAD / đo tuyến, nhật ký ca thật và mốc đo của khách hàng")
    a = ap.parse_args()
    files = {}
    for pat in TAKE + (() if a.gon else TOOLS):
        for f in SKILL.glob(pat):
            rel = f.relative_to(SKILL).as_posix()
            if f.is_file() and not LEAVE.search(rel) and rel != "profiles/he-boq.json" and not (a.gon and CASE_DATA.search(rel)):
                files[rel] = f
    bad = [r for r in files if SECRET_NAME.search(r)] + [r for r, f in files.items() if f.suffix.lower() in (".py", ".json", ".md", ".ps1", ".js", ".html", ".txt", ".cmd") and not r.startswith("vendor/opentakeoff/") and SECRET_TEXT.search(f.read_bytes())]
    if bad:
        print("DỪNG, tệp có dấu hiệu chứa khoá bí mật:", *bad, sep="\n  ")
        return 1
    if old := xuat_huong_dan_pdf.stale():
        print("DỪNG,", ", ".join(old), "thiếu hoặc cũ hơn trang .html: chạy python scripts/xuat_huong_dan_pdf.py")
        return 1
    for must in ("core/lpspec/cli.py", "core/lpspec/xref/service.py", "skill-con/lp-xref-mep/SKILL.md", "profiles/xref/ho-so-trong.json", "core/lpspec/native/lpfast.dll", "vendor/vni.py", "requirements.txt", "HUONG-DAN-CAI-DAT.md", "HUONG-DAN.html", "HUONG-DAN.pdf", "HUONG-DAN-PROMPT.pdf", "ho-so-mau/Cu/CAD", "ho-so-mau/Moi/CAD") + (() if a.gon else ("vendor/maiyulao-cad/LICENSE", "vendor/opentakeoff/LICENSE")):
        if not any(r == must or r.startswith(must + "/") for r in files):
            print("DỪNG, thiếu", must)
            return 1
    out = Path(a.ra)
    out.mkdir(parents=True, exist_ok=True)
    dst = out / f"lp-spec-qltk-{__version__}-{time.strftime('%Y%m%d')}{'-gon' if a.gon else ''}.zip"
    tmp, listing = dst.with_suffix(".tmp"), {}
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for rel, f in sorted(files.items()):
            data = f.read_bytes()
            listing[rel] = hashlib.sha256(data).hexdigest()
            z.writestr(f"lp-spec-qltk/{rel}", data)
        boq = boq_extract()
        if boq:
            listing["profiles/he-boq.json"] = hashlib.sha256(boq).hexdigest()
            z.writestr("lp-spec-qltk/profiles/he-boq.json", boq)
        z.writestr("lp-spec-qltk/GOI.json", json.dumps({"version": __version__, "built": time.strftime("%Y-%m-%d %H:%M"), "files": listing}, ensure_ascii=False, indent=1))
    tmp.replace(dst)
    print(f"{dst}\n  {len(listing)} tệp · {dst.stat().st_size / 1048576:.1f} MiB · SHA-256 {hashlib.sha256(dst.read_bytes()).hexdigest()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
