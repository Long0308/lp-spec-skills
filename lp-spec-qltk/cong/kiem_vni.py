# -*- coding: utf-8 -*-
"""CỔNG — bảng giải mã VNI chỉ có MỘT nguồn.

vendor/vni.py phải là bản sao NGUYÊN BYTE của lpopenbim-ai/core/vni.py. Lệch SHA = đỏ.
Thêm `--dong-bo` để chép lại từ nguồn (chỉ khi người dùng muốn cập nhật).
"""
from __future__ import annotations

import hashlib
import os
import shutil
import sys
from pathlib import Path

# Cổng của máy phát triển: nguồn bảng VNI nằm ở kho lpopenbim-ai. Lõi không ghi sẵn đường dẫn này, cổng đặt trước khi nạp lõi.
os.environ.setdefault("LPSPEC_VNI_SOURCE", r"D:\50.LOpenBIMAI\LPOpenBIM-RevitMCPSkill\lpopenbim-ai\core\vni.py")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
from lpspec import vni  # noqa: E402
from lpspec.config import VNI_SOURCE, VNI_VENDORED  # noqa: E402


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    if "--dong-bo" in sys.argv:
        if not VNI_SOURCE.is_file():
            print(f"HỎNG: không thấy nguồn {VNI_SOURCE}")
            return 1
        shutil.copyfile(VNI_SOURCE, VNI_VENDORED)
        print(f"đã chép {VNI_SOURCE} -> {VNI_VENDORED}")
    ok = True
    if not VNI_VENDORED.is_file():
        print(f"HỎNG: thiếu {VNI_VENDORED} — chạy lại với --dong-bo")
        return 1
    if VNI_SOURCE.is_file():
        a, b = sha(VNI_SOURCE), sha(VNI_VENDORED)
        ok = a == b
        print(f"nguồn  {a[:16]}  {VNI_SOURCE}\nvendor {b[:16]}  {VNI_VENDORED}\n=> {'TRÙNG' if ok else 'LỆCH'}")
    else:
        print(f"nguồn không có trên máy này, dùng bản vendor: {VNI_VENDORED}")
    # ca thử phải tách được bảng đúng khỏi bảng sai (ba mục skill cũ từng chép sai: AÄ, AÊ, Ò)
    cases = {"TAÀNG 24": "TẦNG 24", "VÒ TRÍ": "VỊ TRÍ", "OÁNG GIOÙ ÑIEÀU AÙP THANG BOÄ": "ỐNG GIÓ ĐIỀU ÁP THANG BỘ",
             "THIEÁT BÒ": "THIẾT BỊ", "%%UNOTE/GHI CHUÙ :": "NOTE/GHI CHÚ :", "LEVEL 24": "LEVEL 24"}
    for raw, want in cases.items():
        got, left = vni.decode(raw)
        good = got == want and not left
        ok &= good
        print(f"  [{'ĐẠT' if good else 'HỎNG'}] {raw!r} -> {got!r}" + ("" if good else f"  (cần {want!r})"))
    print("KẾT QUẢ:", "CỔNG XANH" if ok else "CỔNG ĐỎ")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
