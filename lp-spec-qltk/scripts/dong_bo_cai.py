# -*- coding: utf-8 -*-
"""Dựng bộ cài một tệp .msi: Python + thư viện + công cụ CAD và đo tuyến + skill. Máy nhận chỉ bấm đúp, không cần Internet, không cần quyền quản trị.

    python scripts/dong_bo_cai.py --thu-vien <…/site-packages sạch> [--ra <thư mục>] [--tam <thư mục dựng>]

  --thu-vien  site-packages của một môi trường chỉ có requirements.txt (tạo bằng scripts/cai_dat.ps1 -Venv <chỗ mới>). Từng tệp được so SHA-256 với RECORD của gói.
  Cần trên máy dựng: Python 3.13 bản python.org, WiX 4 (`dotnet tool install --global wix --version 4.0.5`), Visual Studio có phần C++ (lấy msvcp140.dll).
Bộ cài có công cụ AGPL-3.0 nên chỉ dùng trong nội bộ; đưa ra ngoài thì dùng dong_goi.py --gon.
"""
from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
import zipfile
from pathlib import Path
from xml.sax.saxutils import quoteattr as q

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "core"))
from lpspec import __version__  # noqa: E402

UPGRADE = "6C0B7C1E-6E0B-4C52-9B0E-0F5D6B0B7A21"          # giữ nguyên mãi: bản sau cài đè đúng bản trước
STD_SKIP = {"test", "idlelib", "tkinter", "turtledemo", "ensurepip", "site-packages", "__pycache__", "lib2to3"}
DLL_SKIP = re.compile(r"^(_tkinter|tcl|tk|_test|_ctypes_test|xxlimited)", re.I)
LIB_SKIP = re.compile(r"(^|/)(__pycache__|pyarrow/(tests|include|src)|numpy/.*/tests|PyWin32\.chm|pythonwin)(/|$)|\.(pyc|lib|pdb|whl)$")
DIST_SKIP = {"pip"}
APP_SKIP = {"CAI-DAT.cmd", "scripts/cai_dat.ps1", "scripts/cai_cong_cu.ps1", "scripts/dong_bo_cai.py"}
VC_DLL = ("msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll", "concrt140.dll", "vcruntime140.dll", "vcruntime140_1.dll")
SHORTCUTS = (("SO-SANH.cmd", "So sánh bản vẽ cũ mới", "Chọn hai thư mục cũ và mới, xong thì mở báo cáo"), ("MO-TRANG-WEB.cmd", "So sánh bản vẽ - trang web", "Mở trang so sánh trên trình duyệt, chỉ máy này truy cập được"), ("HUONG-DAN.html", "So sánh bản vẽ - hướng dẫn", "Cách dùng và ý nghĩa từng tệp kết quả"),
             ("GAN-SKILL.cmd", "So sánh bản vẽ - gắn skill vào IDE", "Để Claude Code, Codex, Cursor, Gemini... dùng được lệnh /lp-spec-qltk"),
             ("GAN-MCP.cmd", "So sánh bản vẽ - đăng ký máy chủ MCP", "Để Claude Desktop, Claude Code, Codex, Cursor, VS Code... gọi thẳng các công cụ qltk_"))


def stage_python(dst: Path) -> None:
    home = Path(sys.base_prefix)
    dst.mkdir(parents=True)
    for n in ("python.exe", "pythonw.exe", "python3.dll", f"python{sys.version_info[0]}{sys.version_info[1]}.dll", "LICENSE.txt"):
        shutil.copy2(home / n, dst / n)
    vc = sorted(Path(os.environ.get("ProgramFiles", r"C:\Program Files")).glob("Microsoft Visual Studio/*/*/VC/Redist/MSVC/*/x64/Microsoft.VC*.CRT"))
    if not vc:
        raise SystemExit("DỪNG: không thấy Visual C++ Redistributable của Visual Studio (msvcp140.dll)")
    for n in VC_DLL:
        shutil.copy2(vc[-1] / n, dst / n)
    shutil.copytree(home / "DLLs", dst / "DLLs", ignore=lambda _d, names: [n for n in names if DLL_SKIP.match(n) or n == "__pycache__"])
    shutil.copytree(home / "Lib", dst / "Lib", ignore=lambda d, names: [n for n in names if n == "__pycache__" or (Path(d) == home / "Lib" and n in STD_SKIP)])


def stage_libs(src: Path, dst: Path) -> list[str]:
    """Chép đúng các tệp có trong RECORD và so băm; tệp lạ nằm trong site-packages thì không theo."""
    names, bad = [], []
    for info in sorted(src.glob("*.dist-info")):
        name = info.name.split("-")[0]
        if name.lower() in DIST_SKIP:
            continue
        names.append(info.name[:-len(".dist-info")])
        for rel, digest, _size in csv.reader((info / "RECORD").read_text(encoding="utf-8").splitlines()):
            rel = rel.replace("\\", "/")
            if rel.startswith("..") or Path(rel).is_absolute() or LIB_SKIP.search(rel):
                continue
            f = src / rel
            if not f.is_file():
                bad.append(f"thiếu {rel}")
                continue
            data = f.read_bytes()
            if digest.startswith("sha256=") and base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode() != digest[7:]:
                bad.append(f"sai băm {rel}")
            (dst / rel).parent.mkdir(parents=True, exist_ok=True)
            (dst / rel).write_bytes(data)
    if bad:
        raise SystemExit("DỪNG, thư viện không khớp RECORD:\n  " + "\n  ".join(bad[:20]))
    return names


def stage_app(dst: Path, tmp: Path) -> None:
    """Lấy đúng danh sách tệp cho phép của dong_goi.py, kể cả bước dò khoá bí mật."""
    subprocess.run([sys.executable, "-X", "utf8", str(SKILL / "scripts" / "dong_goi.py"), "--ra", str(tmp)], check=True)
    z, = tmp.glob("*.zip")
    with zipfile.ZipFile(z) as f:
        f.extractall(dst.parent)
    for n in APP_SKIP:
        (dst / n).unlink(missing_ok=True)


def wxs(root: Path) -> str:
    ids: dict = {}

    def sid(kind: str, rel: str) -> str:
        i = f"{kind}{hashlib.md5(rel.encode('utf-8')).hexdigest()}"
        assert ids.setdefault(i, rel) == rel
        return i

    comps = []

    def walk(d: Path, depth: int) -> str:
        out = []
        for p in sorted(d.iterdir()):
            rel = p.relative_to(root).as_posix()
            if p.is_dir():
                out.append(f"<Directory Id='{sid('d', rel)}' Name={q(p.name)}>{walk(p, depth + 1)}</Directory>")
            else:
                c = sid("c", rel)
                comps.append(c)
                out.append(f"<Component Id='{c}' Guid='{uuid.uuid5(uuid.UUID(UPGRADE), rel)}'><File Id='{sid('f', rel)}' Name={q(p.name)} Source={q(str(p))} KeyPath='yes'/></Component>")
        return "".join(out)

    tree = walk(root, 0)
    links = ""
    for where in ("DesktopFolder", "ProgramMenuFolder"):
        items = "".join(f"<Shortcut Id='s{where[:2]}{i}' Name={q(name)} Description={q(desc)} Target='[INSTALLFOLDER]lp-spec-qltk\\{cmd}' WorkingDirectory='INSTALLFOLDER'/>" for i, (cmd, name, desc) in enumerate(SHORTCUTS))
        comps.append(f"link{where}")
        links += (f"<StandardDirectory Id='{where}'><Component Id='link{where}' Guid='{uuid.uuid5(uuid.UUID(UPGRADE), where)}'>{items}"
                  f"<RegistryValue Root='HKCU' Key='Software\\lp-spec-qltk' Name='{where}' Type='integer' Value='1' KeyPath='yes'/></Component></StandardDirectory>")
    refs = "".join(f"<ComponentRef Id='{c}'/>" for c in comps)
    return f"""<Wix xmlns="http://wixtoolset.org/schemas/v4/wxs">
<Package Name="So sánh bản vẽ cũ mới (lp-spec-qltk)" Manufacturer="LPOpenBIM" Version="{__version__}" UpgradeCode="{UPGRADE}" Scope="perUser" Language="1066" Codepage="65001" Compressed="yes">
<SummaryInformation Codepage="1258" Description="So sanh hai bo ban ve PDF va CAD"/>
<MajorUpgrade AllowSameVersionUpgrades="yes" DowngradeErrorMessage="Máy đang có bản mới hơn."/><MediaTemplate EmbedCab="yes" CompressionLevel="high" MaximumUncompressedMediaSize="90"/>
<Property Id="ARPNOMODIFY" Value="1"/>
<CustomAction Id="MoHuongDan" Directory="INSTALLFOLDER" ExeCommand='explorer.exe "[INSTALLFOLDER]lp-spec-qltk\\HUONG-DAN.html"' Return="asyncNoWait"/>
<CustomAction Id="GoSkill" Directory="INSTALLFOLDER" ExeCommand='powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "[INSTALLFOLDER]lp-spec-qltk\\scripts\\gan_skill.ps1" -Go' Execute="deferred" Impersonate="yes" Return="ignore"/>
<InstallExecuteSequence><Custom Action="GoSkill" Before="RemoveFiles" Condition="REMOVE~=&quot;ALL&quot; AND NOT UPGRADINGPRODUCTCODE"/></InstallExecuteSequence>
<InstallUISequence><Custom Action="MoHuongDan" After="ExecuteAction" Condition="NOT Installed"/></InstallUISequence>
<StandardDirectory Id="LocalAppDataFolder"><Directory Id="Programs" Name="Programs"><Directory Id="INSTALLFOLDER" Name="lp-spec-qltk">{tree}</Directory></Directory></StandardDirectory>
{links}<Feature Id="Main" Title="lp-spec-qltk">{refs}</Feature></Package></Wix>"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--thu-vien", required=True)
    ap.add_argument("--ra", default=str(SKILL.parent / "_goi"))
    ap.add_argument("--tam", required=True, help="thư mục dựng, phải chưa có hoặc trống")
    a = ap.parse_args()
    wix = shutil.which("wix") or str(Path.home() / ".dotnet" / "tools" / "wix.exe")
    tmp, t0 = Path(a.tam), time.perf_counter()
    if tmp.exists() and any(tmp.iterdir()):
        raise SystemExit(f"DỪNG: {tmp} không trống")
    root = tmp / "cai"
    stage_python(root / "python")
    names = stage_libs(Path(a.thu_vien), root / "python" / "Lib" / "site-packages")
    stage_app(root / "lp-spec-qltk", tmp / "zip")
    n, size = 0, 0
    for f in root.rglob("*"):
        if f.is_file():
            n, size = n + 1, size + f.stat().st_size
    print(f"gom {n} tệp · {size / 1048576:.0f} MiB · {len(names)} thư viện · {time.perf_counter() - t0:.0f}s", flush=True)
    (tmp / "bo_cai.wxs").write_text(wxs(root), encoding="utf-8")
    out = Path(a.ra)
    out.mkdir(parents=True, exist_ok=True)
    msi = out / f"CAI-DAT-so-sanh-ban-ve-{__version__}-{time.strftime('%Y%m%d')}.msi"
    cp = subprocess.run([wix, "build", str(tmp / "bo_cai.wxs"), "-arch", "x64", "-intermediateFolder", str(tmp / "obj"), "-pdbtype", "none", "-o", str(msi)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if cp.returncode:
        print("DỪNG, WiX báo lỗi:\n" + "\n".join((cp.stdout + cp.stderr).splitlines()[:20]))
        return 1
    print(json.dumps({"msi": str(msi), "MiB": round(msi.stat().st_size / 1048576, 1), "sha256": hashlib.sha256(msi.read_bytes()).hexdigest(), "giay": round(time.perf_counter() - t0)}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
