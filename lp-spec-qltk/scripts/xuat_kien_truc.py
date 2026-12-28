# -*- coding: utf-8 -*-
"""Bảng Excel và trang báo cáo KIỂM SOÁT THIẾT KẾ KIẾN TRÚC, từ kien-truc.json (bước `kien-truc`).

Dùng:  python scripts/xuat_kien_truc.py --job <tên job>   ->  <job>/kiem-soat-kien-truc.xlsx + <job>/kiem-soat-kien-truc.html

Thứ tự cố định: năm nội dung kiểm soát -> số tờ -> số điểm. Có nhan-xet.json thì các nhận xét đã đọc bằng mắt đứng đầu mỗi nội dung:
  [{"topic": 1, "sheets": ["0151"], "points": ["0151-11"], "text": "...", "old": "...", "new": "..."}]
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from openpyxl import Workbook  # noqa: E402
from openpyxl.styles import Alignment  # noqa: E402

from xuat_excel import BAD_FONT, BOLD, KIND_FONT, OUT_DIR, sheet  # noqa: E402
from lpspec.arch import TOPICS, TYPE_VI, WHAT_VI, area_vi  # noqa: E402
from lpspec.numbering import plain  # noqa: E402

STATUS = {"moi": "Tờ mới", "bo": "Không còn trong bộ mới"}


def rooms(sheets: list) -> list[dict]:
    """Mỗi mã phòng một dòng, theo tờ mặt bằng tầng. Tờ có bảng diện tích thì lấy bảng, không thì lấy thẻ phòng."""
    out = []
    for s in sheets:
        if not any(o["kind"] == "bang" for v in ("old", "new") for o in s.get(f"objects_{v}", ())):
            continue
        d, names = defaultdict(dict), defaultdict(set)
        for v in ("old", "new"):
            for o in s.get(f"objects_{v}", ()):
                if o["kind"] == "bang":
                    names[v, o["key"]].add(plain(o["name"]))
        twice = {c for (_, c), n in names.items() if len(n) > 1}        # một mã dùng cho hai phòng: tách theo tên
        for v in ("old", "new"):
            for kind in ("phong", "bang"):                              # bảng ghi sau nên thắng
                for o in s.get(f"objects_{v}", ()):
                    if o["kind"] == kind:
                        k = (o["key"], plain(o["name"]) if o["key"] in twice else "")
                        d[k][v] = {**d[k].get(v, {}), "name": o["name"], "area": o["area"], **({"ffl": o.get("ffl", ""), "st": o.get("st", ""), "loc": o["loc"]} if kind == "phong" else {})}
        for (code, _), row in sorted(d.items()):
            a, b = row.get("old"), row.get("new")
            what = "THÊM" if not a else "BỎ" if not b else " + ".join(t for t, c in (("đổi tên", plain(a["name"]) != plain(b["name"])), ("đổi diện tích", a["area"] != b["area"])) if c) or "giữ nguyên"
            out.append({"sheet": s["short"], "code": code, "what": what, "old": a, "new": b})
    return out


def walls(sheets: list) -> list[dict]:
    """Mã vách kính, lam, lan can: số chỗ ghi ký hiệu trên từng tờ, cũ | mới."""
    d = defaultdict(lambda: {"old": Counter(), "new": Counter()})
    for s in sheets:
        for v in ("old", "new"):
            for o in s.get(f"objects_{v}", ()):
                if o["kind"] == "vach":
                    d[o["key"]][v][s["short"]] += 1
    f = lambda c: ", ".join(f"{k} ({n})" for k, n in sorted(c.items()))
    return [{"code": k, "old": sum(x["old"].values()), "new": sum(x["new"].values()), "at_old": f(x["old"]), "at_new": f(x["new"]),
             "what": "MÃ MỚI" if not x["old"] else "MÃ BỎ" if not x["new"] else ""} for k, x in sorted(d.items())]


def excel(job: Path, data: dict, notes: list, rm: list, wl: list) -> Path:
    S, doors = data["sheets"], data["doors"]
    wb = Workbook()
    wb.remove(wb.active)
    n_by = Counter((p["topic"], p["type"]) for s in S for p in s["points"])
    d_old, d_new = sum(r["old"] for r in doors["rows"]), sum(r["new"] for r in doors["rows"])
    ws = sheet(wb, "TONG_HOP", ["Nội dung kiểm soát", "Số điểm", *TYPE_VI.values(), "Số tờ có điểm"],
               [[f"{t}. {name}", sum(n for (a, _), n in n_by.items() if a == int(t)), *[n_by[int(t), k] for k in TYPE_VI], sum(any(p["topic"] == int(t) for p in s["points"]) for s in S)] for t, name in TOPICS.items()],
               [52, 12, 12, 12, 12, 14, 16],
               pre_rows=[["Số tờ bộ cũ | bộ mới", f"{sum(s['status'] != 'moi' for s in S)} | {sum(s['status'] != 'bo' for s in S)}"], ["Tờ mới", ", ".join(s["short"] for s in S if s["status"] == "moi") or "không"],
                         ["Tờ không còn", ", ".join(s["short"] for s in S if s["status"] == "bo") or "không"], ["Tờ không đổi điểm nào", ", ".join(s["short"] for s in S if s["status"] not in STATUS and not s["points"]) or "không"],
                         ["Số bộ cửa cũ | mới (đếm ký hiệu trên tờ định vị cửa)", f"{d_old} | {d_new} (chênh {d_new - d_old:+d})"], ["Điều cần hỏi thiết kế", len(data["checks"])]])
    if notes:
        sheet(wb, "NHAN_XET", ["Nội dung", "Tờ", "Mã điểm", "Nhận xét đã xem trên bản vẽ", "Bản cũ", "Bản mới"],
              [[f"{n['topic']}. {TOPICS[n['topic']]}", ", ".join(n.get("sheets", ())), ", ".join(n.get("points", ())), n["text"], n.get("old", ""), n.get("new", "")] for n in notes], [34, 16, 20, 70, 44, 44])
    sheet(wb, "DANH_MUC", ["Số bản vẽ", "Tên bản vẽ", "Tình trạng", "Bản cũ", "Bản mới", "Số điểm", "Chỗ nhỏ (mã n…)", "PDF hai bên"],
          [[s["key"], s["title"], STATUS.get(s["status"], "Có ở cả hai bộ" if s["points"] else "Có ở cả hai bộ, không thấy đổi"), s["old_rev"], s["new_rev"], len(s["points"]), s["small"], s.get("pdf", "")] for s in S], [24, 48, 30, 40, 40, 10, 14, 44])
    viec = lambda p: (WHAT_VI.get(p.get("what"), "") + (" · trong mây điều chỉnh của thiết kế" if p.get("cloud_tk") else "") + (" · không khoanh" if p.get("cloud") is False else "") + (f" · cùng thay đổi ở {len(p['same_as'])} tờ khác: {', '.join(p['same_as'][:12])}" if p.get("same_as") else "")).strip(" ·")      # điểm chỉ có nét: việc gọi tên theo luật A–F
    ws = sheet(wb, "THAY_DOI", ["Nội dung", "Tờ", "Tên tờ", "Mã điểm", "Loại", "Việc", "Vị trí", "Bản cũ", "Bản mới"],
               [[f"{p['topic']}. {TOPICS[p['topic']]}", s["short"], s["title"], p["id"], TYPE_VI[p["type"]], viec(p), p["loc"] or ("Bảng thống kê" if p["table"] else ""),
                 "\n".join(t for t in p["old_lines"] if t), "\n".join(t for t in p["new_lines"] if t)] for t in range(1, 6) for s in S for p in s["points"] if p["topic"] == t], [30, 8, 34, 11, 13, 26, 30, 60, 60])
    for row in ws.iter_rows(min_row=2):
        row[4].font = KIND_FONT.get(row[4].value, BOLD)
        for c in row:
            c.alignment = Alignment(vertical="top", wrap_text=True)
    sheet(wb, "CHO_NHO", ["Tờ", "Tên tờ", "Mã điểm", "Loại", "Việc", "Vị trí", "Bản cũ", "Bản mới", "Trên PDF"],
          [[s["short"], s["title"], q["id"], TYPE_VI[q["type"]], viec(q), q["loc"], q["old"], q["new"], "có mây" if q.get("cloud", True) else "không khoanh"] for s in S for q in s.get("small_items", ())], [8, 40, 12, 13, 26, 34, 60, 60, 14],
          pre_rows=[["Chỗ chỉ có một hai chữ hoặc kích thước: trong PDF khoanh mây mảnh, đánh số n1, n2… Chỗ chỉ là nét vẽ lại, dải kích thước vẽ lại, chữ dời chỗ hoặc hình dời chỗ nguyên dạng thì không khoanh trên PDF, chỉ ghi ở đây."]])
    tot = defaultdict(lambda: [0, 0])
    for r in doors["rows"]:
        for k, v in enumerate(("old", "new")):
            tot[r["code"], r["fire"], r["stc"], r["access"]][k] += r[v]
    ws = sheet(wb, "CUA_TONG", ["Mã cửa", "Chống cháy", "Cách âm", "Kiểm soát ra vào", "Cũ (bộ)", "Mới (bộ)", "Chênh"],
               [[*k, a, b, b - a] for k, (a, b) in sorted(tot.items())] + [["TỔNG", "", "", "", d_old, d_new, d_new - d_old]], [18, 14, 12, 18, 12, 12, 10],
               pre_rows=[["Mỗi ký hiệu cửa trên tờ định vị cửa tính 1 bộ. Bộ hồ sơ không có bảng thống kê kích thước cửa nên chưa ra m²."]])
    for c in ws[ws.max_row]:
        c.font = BOLD
    sheet(wb, "CUA_THEO_TANG", ["Tờ", "Tên tờ", "Mã cửa", "Chống cháy", "Cách âm", "Kiểm soát ra vào", "Cũ (bộ)", "Mới (bộ)", "Chênh"],
          [[r["sheet"], r["title"], r["code"], r["fire"], r["stc"], r["access"], r["old"], r["new"], r["new"] - r["old"]] for r in doors["rows"]], [8, 42, 16, 14, 12, 18, 12, 12, 10])
    sheet(wb, "CUA_TUNG_BO", ["Bản", "Tờ", "Vị trí trục", "Mã cửa", "Chống cháy", "Cách âm", "Kiểm soát ra vào"],
          [["Cũ" if d["side"] == "old" else "Mới", d["sheet"], d["loc"], d["code"], d["fire"], d["stc"], d["access"]] for d in sorted(doors["doors"], key=lambda d: (d["sheet"], d["side"] == "new", d["code"], d["loc"]))], [8, 8, 26, 16, 14, 12, 18])
    sheet(wb, "VACH_LAM", ["Mã", "Tình trạng", "Cũ (chỗ ghi)", "Mới (chỗ ghi)", "Có ở tờ (cũ)", "Có ở tờ (mới)"], [[w["code"], w["what"], w["old"], w["new"], w["at_old"], w["at_new"]] for w in wl], [14, 12, 13, 13, 70, 70])
    ar = lambda x: "" if not x else x["area"]
    sheet(wb, "PHONG", ["Tờ", "Mã phòng", "Thay đổi", "Tên cũ", "Tên mới", "Diện tích cũ (m²)", "Diện tích mới (m²)", "Chênh (m²)", "Vị trí trục"],
          [[r["sheet"], r["code"], r["what"], (r["old"] or {}).get("name", ""), (r["new"] or {}).get("name", ""), ar(r["old"]), ar(r["new"]),
            round((r["new"] or {"area": 0})["area"] - (r["old"] or {"area": 0})["area"], 2), ((r["new"] or r["old"]) or {}).get("loc", "")] for r in rm], [8, 12, 26, 40, 40, 16, 16, 12, 24])
    ws = sheet(wb, "CAN_HOI_THIET_KE", ["Tờ", "Loại", "Nội dung"], [[c["sheet"], c["type"], c["text"]] for c in data["checks"]], [8, 24, 110])
    for r in range(2, ws.max_row + 1):
        ws.cell(r, 2).font = BAD_FONT
    out = job / "kiem-soat-kien-truc.xlsx"
    wb.save(out)
    return out


def page(job: Path, data: dict, notes: list, rm: list, wl: list) -> Path:
    tpl = Path(__file__).resolve().parents[1] / "core" / "lpspec" / "kien-truc.html"
    sheets = [{**{k: s.get(k, "") for k in ("short", "key", "title", "status", "old_rev", "new_rev", "topic", "small", "pdf", "thumb", "view_note")},
               "points": [{**{k: p[k] for k in ("id", "type", "loc", "table", "topic")}, "o": [t for t in p["old_lines"] if t], "n": [t for t in p["new_lines"] if t], "w": p.get("what", ""), "sa": p.get("same_as") or [], "tk": int(bool(p.get("cloud_tk"))), "c": int(p.get("cloud", True))} for p in s["points"]],
               "minor": [{**{k: q[k] for k in ("id", "type", "loc")}, "o": q["old"], "n": q["new"], "c": int(q.get("cloud", True)), "w": q.get("what", ""), "tk": int(bool(q.get("cloud_tk")))} for q in s.get("small_items", ())]} for s in data["sheets"]]
    cut = lambda r: r and {"name": r["name"], "area": area_vi(r["area"])}
    d = {"job": job.name, "topics": {str(k): v for k, v in TOPICS.items()}, "types": TYPE_VI, "whats": WHAT_VI, "status": STATUS, "sheets": sheets, "notes": notes, "doors": data["doors"]["rows"], "walls": wl, "checks": data["checks"],
         "rooms": [{**r, "old": cut(r["old"]), "new": cut(r["new"])} for r in rm if r["what"] != "giữ nguyên"], "pdf": (job / "kiem-soat-thiet-ke.pdf").is_file()}
    out = job / "kiem-soat-kien-truc.html"
    out.write_text(tpl.read_text(encoding="utf-8").replace("/*DATA*/null", json.dumps(d, ensure_ascii=False).replace("</", "<\\/"), 1), encoding="utf-8")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True)
    a = ap.parse_args()
    job = Path(a.job) if Path(a.job).is_dir() else OUT_DIR / a.job
    data = json.loads((job / "kien-truc.json").read_text(encoding="utf-8"))
    f = job / "nhan-xet.json"
    notes = sorted(json.loads(f.read_text(encoding="utf-8")), key=lambda n: (n["topic"], n.get("sheets") or [""])) if f.is_file() else []
    rm, wl = rooms(data["sheets"]), walls(data["sheets"])
    print(excel(job, data, notes, rm, wl))
    print(page(job, data, notes, rm, wl))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
