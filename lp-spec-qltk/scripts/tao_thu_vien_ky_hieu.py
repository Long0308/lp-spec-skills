# -*- coding: utf-8 -*-
"""Tạo THƯ VIỆN KHỐI KÝ HIỆU ĐIỆN cho bản shop (tệp DXF mà `electrical.shop.symbols.library` trỏ tới).

Hai cách, dùng riêng hoặc nối tiếp:

  python scripts/tao_thu_vien_ky_hieu.py
        ghi profiles/cad/ky-hieu-dien.dxf với bộ ký hiệu vẽ sẵn (ổ cắm, công tắc).

  python scripts/tao_thu_vien_ky_hieu.py --tu "<tệp CAD của nhà thầu>.dwg" --lay LP-E-O-CAM=TEN_KHOI_O_CAM --lay LP-E-DEN-AM-TRAN=TEN_KHOI_DEN --out <thư viện>.dxf
        rút khối từ một tệp CAD (DWG cần AutoCAD để đổi sang DXF; tệp nguồn chỉ được đọc). Mỗi --lay là TÊN_MỚI=TÊN_KHỐI_NGUỒN.
        --liet-ke in các khối được chèn trong Model của tệp nguồn (tên, lớp, số lần, cỡ) để chọn.
        --them giữ các khối đã có trong tệp --out, chỉ thêm hoặc thay khối được nêu.

  python scripts/tao_thu_vien_ky_hieu.py --tu "<tệp CAD của nhà thầu>.dxf" --bang --out <thư viện>.dxf
        rút MỌI khối ở bảng KÝ HIỆU – MÔ TẢ của tệp nguồn: mỗi dòng có khối thì khối đó vào thư viện với tên trung tính LP-NT-<MÔ TẢ KHÔNG DẤU> (dòng nhiều khối thì đánh số -1, -2…).
        Chỉ lấy nét đang HIỆN của khối động. Cạnh thư viện ghi thêm <thư viện>.json: {names: {mô tả chuẩn hoá: tên khối}, groups: {mô tả: [các khối]}, conduits: {"D20": {color, linetype}},
        junction: [khối hộp đấu nối], junction_ways: {khối: số nhánh}, junction_straight: [khối hai nhánh thẳng hàng], source}.
        `sheet.legend_names(<thư viện>)` đọc tệp này để mô tả ở bảng ký hiệu của hồ sơ thiết kế tra ra khối. --bang dùng chung được với --lay và --them.

Khối trong thư viện: nét nằm ở lớp 0, màu theo lớp, giữ nguyên điểm chèn của khối nguồn; khi chèn vào bản shop khối nhận màu và nét của lớp thiết bị.
Sau khi thêm khối, khai tên khối cho loại thiết bị ở `electrical.shop.symbols.kinds` hoặc `names`: trong profiles/tokens.json (mọi hồ sơ), hoặc trong `<job>/du-an.json` (riêng một hồ sơ).
"""
from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core"))

from lpspec import cad_shopdrawing_sheet as sheet  # noqa: E402

OUT = ROOT / "profiles" / "cad" / "ky-hieu-dien.dxf"


def _arc(cx: float, cy: float, r: float, a0: float, a1: float, n: int = 24) -> list:
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def drawn() -> dict:
    """Bộ ký hiệu vẽ sẵn, đơn vị mm thật: {tên khối: [đường gấp khúc…]}. Điểm chèn (0, 0) nằm ở mặt tường."""
    tick = (260 * math.cos(math.radians(60)), 60 + 260 * math.sin(math.radians(60)))
    return {
        # ổ cắm: nửa hình tròn áp lưng vào tường, một chân đấu ở đỉnh
        "LP-E-O-CAM": [_arc(0, 0, 150, 0, 180) + [(150, 0)], [(0, 150), (0, 290)], [(-70, 290), (70, 290)]],
        # công tắc: vòng tròn nhỏ, cần gạt xiên 60°, một vạch ở đầu cần
        "LP-E-CONG-TAC": [_arc(0, 0, 60, 0, 360, 32), [(60 * math.cos(math.radians(60)), 60 * math.sin(math.radians(60))), tick],
                          [tick, (tick[0] + 80 * math.cos(math.radians(-30)), tick[1] + 80 * math.sin(math.radians(-30)))]],
    }


def used_blocks(doc) -> list:
    """Các khối được chèn trong Model: [(tên, lớp hay gặp nhất, số lần, rộng, cao)], nhiều lần nhất đứng trước."""
    count, layers = Counter(), {}
    for e in doc.modelspace().query("INSERT"):
        count[e.dxf.name] += 1
        layers.setdefault(e.dxf.name, Counter())[e.dxf.layer] += 1
    out = []
    for name, n in count.most_common():
        lines = sheet.block_outline(doc.blocks.get(name))
        xs, ys = [p[0] for q in lines for p in q], [p[1] for q in lines for p in q]
        out.append((name, layers[name].most_common(1)[0][0], n, round(max(xs) - min(xs)) if xs else 0, round(max(ys) - min(ys)) if ys else 0))
    return out


def shape_of(doc, name: str) -> list:
    """Nét của một khối nguồn; cung được duỗi theo cỡ khối nên khối nhỏ vài chục đơn vị vẫn tròn. Khối không có nét thì []."""
    lines = sheet.visible_outline(doc.blocks.get(name))
    size = max((max(p[i] for q in lines for p in q) - min(p[i] for q in lines for p in q) for i in (0, 1)), default=0)
    return sheet.visible_outline(doc.blocks.get(name), step=size / 400) if size > 0 else lines


def shown_names(doc, name: str, depth: int = 0) -> list:
    """Tên các khối con đang HIỆN trong một khối (khối động của nhà thầu đặt tên trạng thái vào tên khối con, ví dụ BOX-3-WAY)."""
    out = []
    for e in doc.blocks.get(name):
        if e.dxftype() == "INSERT" and not e.dxf.get("invisible", 0) and e.dxf.name in doc.blocks:
            out += [e.dxf.name] + (shown_names(doc, e.dxf.name, depth + 1) if depth < 3 else [])
    return out


def junction_ways(doc, name: str) -> tuple:
    """(số nhánh của một khối hộp đấu nối, có phải hai nhánh thẳng hàng không), đọc từ tên khối con đang hiện «…BOX-3-WAY…», «…BOX-2-WAY-S…»; không đọc được thì (None, False)."""
    for n in shown_names(doc, name):
        m = re.search(r"BOX[-_ ]?(\d)[-_ ]?WAY([-_ ]S\b)?", n.upper())
        if m:
            return int(m.group(1)), bool(m.group(2))
    return None, False


def block_name(text: str, used: set) -> str:
    """Tên khối trung tính từ một mô tả: LP-NT- cộng mô tả không dấu viết hoa, nối bằng gạch ngang; trùng thì thêm số."""
    base = "LP-NT-" + "-".join(sheet.legend_key(text).split())[:48].rstrip("-")
    name, n = base, 1
    while name in used:
        n += 1
        name = f"{base}-{n}"
    used.add(name)
    return name


def from_legend(doc, source: str) -> tuple:
    """Rút khối và quy ước ống từ bảng KÝ HIỆU – MÔ TẢ của tệp: (shapes {tên mới: nét}, info cho tệp .json, rows [(mô tả, [tên khối nguồn], [tên mới])]).

    Mỗi khối nguồn chỉ vào thư viện một lần dù nhiều dòng cùng dùng nó; mô tả trùng thì dòng đầu thắng. Dòng chỉ có nét mà mô tả nêu cỡ ống (D20…) cho `conduits`
    màu và kiểu nét của nét vẽ trong ô ký hiệu. Dòng «hộp đấu nối», «box điện» (JUNCTION BOX), hoặc khối có khối con «…BOX-n-WAY» cho `junction`, kèm `junction_ways` {khối: số nhánh} và `junction_straight`
    (khối hai nhánh thẳng hàng) khi tên khối con của nhà thầu nói rõ."""
    shapes, names, groups, junction, conduits, rows, given, used, ways, straight = {}, {}, {}, [], {}, [], {}, set(), {}, []
    for r in sheet.read_legend(doc):
        key = sheet.legend_key(r["description"])
        if not key or key in names:
            continue
        got, many = [], len(r["blocks"]) > 1
        for i, old in enumerate(r["blocks"], 1):
            if old not in given:
                lines = shape_of(doc, old) if old in doc.blocks else []
                if not lines:
                    continue
                given[old] = block_name(r["description"] + (f" {i}" if many else ""), used)
                shapes[given[old]] = lines
            got.append(given[old])
        rows.append((r["description"], r["blocks"], got))
        if got:
            names[key] = got[0]
            if len(got) > 1:
                groups[key] = got
            found = [(new, *junction_ways(doc, old)) for old, new in zip(r["blocks"], got)]
            if any(n for _, n, _ in found) or re.search(r"HOP (DAU )?NOI|BOX DIEN", key) or "JUNCTION BOX" in sheet.legend_key(r["description_en"]):
                junction += [n for n in got if n not in junction]
                for new, n, line in found:
                    if n:
                        ways[new] = n
                    if line and new not in straight:
                        straight.append(new)
            continue
        size = re.search(r"\bONG\b.*\b(D\d{2,3})\b", key)
        wire = next((x for x in r["lines"] if x["kind"] in ("LINE", "LWPOLYLINE")), None)
        if size and wire and size.group(1) not in conduits:
            conduits[size.group(1)] = {"color": wire["color"], "linetype": wire["linetype"]}
    return shapes, {"names": names, "groups": groups, "conduits": conduits, "junction": junction, "junction_ways": ways, "junction_straight": straight, "source": source}, rows


def write(library: Path, shapes: dict, keep: bool = False) -> dict:
    """Ghi các khối {tên: [đường gấp khúc…]} vào tệp thư viện. keep: giữ khối đang có trong tệp, khối trùng tên bị thay."""
    import ezdxf
    doc = ezdxf.readfile(library) if keep and library.is_file() else ezdxf.new("R2018", setup=False)
    doc.units = ezdxf.units.MM
    for name, lines in shapes.items():
        if name in doc.blocks:
            doc.blocks.delete_block(name, safe=False)
        blk = doc.blocks.new(name)
        for q in lines:
            blk.add_lwpolyline(q, dxfattribs={"layer": "0"})
    library.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(library)
    return {"library": str(library), "blocks": sheet.symbol_names(library)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tu", help="tệp CAD nguồn (.dxf, hoặc .dwg khi máy có AutoCAD)")
    ap.add_argument("--lay", action="append", default=[], metavar="TÊN_MỚI=TÊN_KHỐI_NGUỒN")
    ap.add_argument("--liet-ke", action="store_true", help="in các khối được chèn trong Model của tệp nguồn rồi thoát")
    ap.add_argument("--bang", action="store_true", help="rút mọi khối ở bảng KÝ HIỆU – MÔ TẢ của tệp nguồn, ghi thêm tệp .json kèm thư viện")
    ap.add_argument("--them", action="store_true", help="giữ các khối đã có trong tệp --out")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()
    out = Path(a.out)
    if not a.tu:
        print(write(out, drawn(), a.them))
        return 0
    import ezdxf
    src = Path(a.tu)
    if not src.is_file():
        print(f"không thấy tệp nguồn: {src}", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory() as tmp:
        if src.suffix.lower() in (".dwg", ".dwt"):                    # đổi trên BẢN SAO, không chạm tệp nguồn
            copy = Path(tmp) / "nguon.dwg"
            shutil.copyfile(src, copy)
            dxf = sheet.convert(copy, Path(tmp) / "nguon.dxf")
            if not dxf:
                print("không đổi được DWG sang DXF (máy cần AutoCAD); hãy đưa tệp .dxf", file=sys.stderr)
                return 2
            src = dxf
        doc = ezdxf.readfile(src)
        if a.liet_ke:
            for row in used_blocks(doc)[:200]:
                print(*row, sep=" | ")
            return 0
        shapes, missing, info = {}, [], None
        if a.bang:
            shapes, info, rows = from_legend(doc, Path(a.tu).name)
            for desc, old, new in rows:
                print(f"{desc[:60]:60s} | {', '.join(old)[:50] or '-':50s} -> {', '.join(new) or '-'}")
            print(f"bảng ký hiệu: {len(rows)} dòng, {sum(1 for r in rows if r[2])} dòng có khối, {len(shapes)} khối vào thư viện, ống {sorted(info['conduits'])}, hộp đấu nối {info['junction']}")
        for pair in a.lay:
            new, _, old = pair.partition("=")
            if not old or old not in doc.blocks:
                missing.append(pair)
                continue
            lines = shape_of(doc, old)
            if not lines:
                missing.append(pair)
                continue
            shapes[new] = lines
        if missing:
            print("không lấy được: " + ", ".join(missing), file=sys.stderr)
        if not shapes:
            return 2
        print(write(out, shapes, a.them))
        if info is not None:
            side = sheet.legend_sidecar(out)
            if a.them and side.is_file():                              # thêm vào thư viện có sẵn: giữ phần cũ, phần mới đè khi trùng khoá
                old = json.loads(side.read_text(encoding="utf-8"))
                info = {"names": {**old.get("names", {}), **info["names"]}, "groups": {**old.get("groups", {}), **info["groups"]}, "conduits": {**old.get("conduits", {}), **info["conduits"]},
                        "junction": [*old.get("junction", []), *[n for n in info["junction"] if n not in old.get("junction", [])]],
                        "junction_ways": {**old.get("junction_ways", {}), **info["junction_ways"]},
                        "junction_straight": [*old.get("junction_straight", []), *[n for n in info["junction_straight"] if n not in old.get("junction_straight", [])]], "source": info["source"]}
            side.write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print("đã ghi", side)
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
