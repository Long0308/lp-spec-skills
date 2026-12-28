# -*- coding: utf-8 -*-
"""Rút bộ mẫu CAD của nhà thầu thành một tệp DXF nhỏ để lõi dựng bản shop trên đó.

Chỉ giữ phần CHUẨN của tệp mẫu: lớp `NTC-…`, kiểu chữ `NTC_…`, kiểu kích thước `NTC_DIM_…`, kiểu nét và các khối
tiêu đề, đầu trục, nhãn, cao độ, mặt cắt. Bỏ toàn bộ nội dung trong Model, khung tên và lớp của dự án cũ nằm trong tệp mẫu.

  python scripts/tao_mau_cad.py "<thư mục mẫu>/NTC-TEMPLATE_CAD.dwg"            ghi profiles/cad/ntc-mau.dxf
  python scripts/tao_mau_cad.py mau.dxf --out noi-khac.dxf

Tệp `.dwg` cần AutoCAD (accoreconsole) để đổi sang DXF; tệp gốc không bị đụng, chương trình làm trên bản sao ở thư mục tạm.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))

KEEP_LAYER = re.compile(r"^(NTC-(?!TEMPLATE)|Defpoints$)")
KEEP_STYLE = re.compile(r"^NTC_")
KEEP_DIM = re.compile(r"^NTC_DIM_")
KEEP_BLOCK = re.compile(r"^(M_NTC_|NTC_TAG)")
KEEP_LTYPE = ("Center", "CENTER2", "Grid Line", "DASHED", "DASHED2", "HIDDEN", "HIDDEN2", "DASHDOT")


def slim(src_dxf: Path, out: Path) -> dict:
    import ezdxf
    from ezdxf import xref
    src = ezdxf.readfile(src_dxf)
    dst = ezdxf.new("R2018", setup=False)
    dst.units = ezdxf.units.MM
    dst.header["$MEASUREMENT"] = 1
    names = lambda table, rule: [e.dxf.name for e in table if rule.search(e.dxf.name)]
    layers, styles, dims = names(src.layers, KEEP_LAYER), names(src.styles, KEEP_STYLE), names(src.dimstyles, KEEP_DIM)
    blocks = [b.name for b in src.blocks if KEEP_BLOCK.search(b.name)]
    ltypes = [n for n in KEEP_LTYPE if n in src.linetypes]
    loader = xref.Loader(src, dst)
    loader.load_linetypes(ltypes)
    loader.load_layers(layers)
    loader.load_text_styles(styles)
    loader.load_dim_styles(dims)
    for name in blocks:
        loader.load_block_layout(src.blocks.get(name))
    loader.execute()
    lost = [n for n in layers if n not in dst.layers] + [n for n in styles if n not in dst.styles] + [n for n in dims if n not in dst.dimstyles] + [n for n in blocks if n not in dst.blocks]
    if lost:
        raise RuntimeError(f"không mang sang được {len(lost)} mục của mẫu: {lost[:8]}")
    auditor = dst.audit()
    out.parent.mkdir(parents=True, exist_ok=True)
    dst.saveas(out)
    info = {"source": src_dxf.name, "layers": len(layers), "text_styles": styles, "dim_styles": dims, "blocks": blocks, "linetypes": ltypes,
            "audit_errors": len(auditor.errors), "bytes": out.stat().st_size}
    out.with_suffix(".json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    return info


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("template", help="NTC-TEMPLATE_CAD.dwg hoặc bản DXF của nó")
    ap.add_argument("--out", default=str(ROOT / "profiles" / "cad" / "ntc-mau.dxf"))
    a = ap.parse_args()
    src = Path(a.template)
    if not src.is_file():
        print(f"không thấy tệp mẫu: {src}", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory(prefix="lpspec-mau-") as tmp:
        if src.suffix.lower() in (".dwg", ".dwt"):
            from lpspec import cad_shopdrawing_sheet as cad_sheet
            copy = Path(tmp) / "mau.dwg"                                # làm trên bản sao, đường dẫn không dấu
            shutil.copyfile(src, copy)
            dxf = cad_sheet.convert(copy, Path(tmp) / "mau.dxf")
            if not dxf:
                print("không đổi được tệp mẫu sang DXF: máy cần AutoCAD (accoreconsole.exe). Hoặc tự lưu tệp mẫu thành DXF rồi đưa tệp DXF vào.", file=sys.stderr)
                return 1
            src = dxf
        info = slim(src, Path(a.out))
    print(json.dumps(info, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
