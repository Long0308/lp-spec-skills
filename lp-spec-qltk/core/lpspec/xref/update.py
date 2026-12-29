# -*- coding: utf-8 -*-
"""Bản phát hành mới: bản nguồn nào đổi, mặt bằng nào đổi, và ĐÚNG những bộ nào phải dựng lại.

  moc()     ghi mốc: nội dung từng hệ và nét kiến trúc trong ranh của mọi mục theo hồ sơ hiện tại
  review()  so hồ sơ hiện tại với mốc: liệt kê thêm / bớt theo từng mục, từng hệ, kèm ảnh chồng mặt bằng

So theo NỘI DUNG (loại đối tượng, lớp, chữ, tên khối, vị trí trong mặt bằng), không theo handle hay ngày giờ tệp: tư vấn lưu lại
tệp mà không sửa gì thì không báo; mặt bằng dời chỗ trong bản MEP mà gốc toạ độ khai "auto" cũng không báo nhầm.
"""
from __future__ import annotations

import collections
import json
from datetime import datetime

import cv2
import numpy as np
from shapely import wkt

from . import build, geom, pick, host, zones
from .project import Project, ProfileError, slug, xref_inserts

PX = 10.0
STEP = 5                                         # mm: lệch dưới mức này không tính là đổi


def _tuples(cat: dict, q: dict) -> list:
    """Nội dung thấy được của một lần chọn: [loại, lớp, tên hoặc chữ, x, y, cỡ]."""
    H, (ox, oy), R = set(q["H"]) | set(q["trim"]), q["o"], []
    for e in cat["e"]:
        if e["h"] in H:
            b = e.get("k") or e["b"] or [0, 0, 0, 0]
            n = e["n"] if not e["n"].startswith("*") else "*" + cat["blk"].get(e["n"], {}).get("loose", "")[:8]
            z = cat["blk"].get(e["n"], {}).get("loose", "")[:8] if e["n"] else ""
            R.append([e["t"], e["l"], (n + z + "|" if n else "") + e.get("s", ""), round(b[0] - ox, 1), round(b[1] - oy, 1), round(b[2] - ox, 1), round(b[3] - oy, 1)])
    return R


def _arch(J: Project, plan: str, Z) -> np.ndarray:
    """Ảnh nhị phân nét kiến trúc trong ranh."""
    seg, lay = zones.plan_segments(J, plan)
    drop = set(J.rules["arch_drop_layers"] + J.rules["arch_off_layers"] + J.catalogs(["=" + plan])["=" + plan]["off"])
    if drop:
        seg = seg[~np.isin(lay, list(drop))]
    x0, y0, x1, y1 = Z.bounds
    m = (np.maximum(seg[:, 0], seg[:, 2]) >= x0) & (np.minimum(seg[:, 0], seg[:, 2]) <= x1) & (np.maximum(seg[:, 1], seg[:, 3]) >= y0) & (np.minimum(seg[:, 1], seg[:, 3]) <= y1)
    W, H = int((x1 - x0) / PX) + 2, int((y1 - y0) / PX) + 2
    im = np.zeros((H, W), np.uint8)
    for a, b, c, d in np.round(np.stack([(seg[m, 0] - x0), (y1 - seg[m, 1]), (seg[m, 2] - x0), (y1 - seg[m, 3])], 1) / PX * 8).astype(np.int64):
        if max(abs(a), abs(b), abs(c), abs(d)) < 2 ** 27:
            cv2.line(im, (int(a), int(b)), (int(c), int(d)), 1, 1, cv2.LINE_8, 3)
    mk = np.zeros_like(im)
    cv2.fillPoly(mk, [np.int32(np.round((r - [x0, y1]) * [1, -1] / PX * 8)) for r in geom.rings(Z)], 1, cv2.LINE_8, 3)
    return im & mk


def _snap(a: tuple) -> tuple:
    prof, root, work, s, i, folder = a
    J = Project(prof, root, work)
    it = J.items(s, [i])[i]
    cats = J.catalogs(pick.sources(it))
    P = pick.item_picks(J, s, it, cats)
    Z = zones.resolve(J, it["zone"], it["plan"])
    D = dict(set=s, id=i, zone=Z.wkt, sys={k: [t for q in v for t in _tuples(cats[q["key"]], q)] for k, v in P.items()}, empty=[k for k, v in P.items() if not any(q["H"] or q["trim"] for q in v)])
    f = J.work / folder / build._safe(s, i)
    cv2.imwrite(str(f) + ".png", _arch(J, it["plan"], Z) * 255)
    f.with_name(f.name + ".json").write_text(json.dumps(D, ensure_ascii=False), encoding="utf-8")
    return s, i


def _all(J: Project, sets) -> list:
    return [(s, i) for s in (sets or J.P["sets"]) for i in J.items(s)]


def _files(J: Project) -> dict:
    """{khoá: (tên tệp, mã băm)} của mọi bản nguồn đã khai."""
    K = [k for k in J.P.get("sources", {})] + ["=" + p for p in J.P["plans"]]
    C = J.catalogs(K)
    return {k: [str((J.plan_file(k[1:]) if k[0] == "=" else J.file(J.source(k)["file"])).name), C[k]["sha"]] for k in K}


def _take(J: Project, folder: str, sets=None) -> dict:
    (J.work / folder).mkdir(parents=True, exist_ok=True)
    F = _files(J)
    for p in J.P["plans"]:                       # làm trước ở tiến trình chính để các tiến trình con chỉ đọc
        zones.plan_segments(J, p)
    X = _all(J, sets)
    host.pmap(_snap, [(str(J.path), str(J.root), str(J.work.parent), s, i, folder) for s, i in X], 6, 2.0)
    return dict(files=F, items=[list(x) for x in X], issue=J.P.get("issue", ""), root=str(J.root), at=datetime.now().isoformat(timespec="seconds"))


def moc(J: Project, sets=None, force: bool = False) -> dict:
    """Ghi mốc. Đã có mốc thì chỉ ghi đè khi `force`, vì mốc cũ là thứ duy nhất để biết lần sau đổi gì."""
    f = J.work / "moc" / "moc.json"
    if f.is_file() and not force:
        old = json.loads(f.read_text(encoding="utf-8"))
        raise ProfileError(f"Đã có mốc ghi lúc {old['at']} ({old['issue']}). Chạy cap-nhat để so; muốn thay mốc thì thêm --thay.")
    m = _take(J, "moc", sets)
    f.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    return dict(items=len(m["items"]), files=len(m["files"]), at=m["at"], issue=m["issue"])


def _match(A: list, B: list) -> tuple:
    """(bớt, thêm): ghép từng cặp cùng loại, lớp, nội dung và lệch không quá STEP."""
    G = collections.defaultdict(list)
    for t in B:
        G[tuple(t[:3])].append(t)
    gone = []
    for t in A:
        L = G[tuple(t[:3])]
        j = next((k for k, u in enumerate(L) if max(abs(a - b) for a, b in zip(t[3:], u[3:])) <= STEP), None)
        if j is None:
            gone.append(t)
        else:
            L.pop(j)
    return gone, [t for L in G.values() for t in L]


def _short(L: list) -> list:
    """Gộp cho người đọc: 'TEXT DN50-WP', 'ống/nét lớp X: 5'."""
    c = collections.Counter()
    for t, la, s, *_ in L:
        c[(f"nhãn {s.split('|')[-1]}" if s.split("|")[-1].strip() else f"khối {s.split('|')[0][:-8]}") if t == "INSERT" else f"chữ {s}" if s else f"{t} lớp {la}"] += 1
    return [f"{k}" + (f" x{n}" if n > 1 else "") for k, n in c.most_common(12)]


def _arch_diff(a, b) -> tuple:
    if a is None or b is None or a.shape != b.shape:
        return None, None
    ker = np.ones((5, 5), np.uint8)
    return int(((a > 0) & (cv2.dilate(b, ker) == 0)).sum()), int(((b > 0) & (cv2.dilate(a, ker) == 0)).sum())


def _imread(p):
    return cv2.imdecode(np.fromfile(p, np.uint8), 0) if p.is_file() else None


def checks(J: Project) -> list:
    """Những chỗ hồ sơ dự án có thể không còn khớp bản nguồn: gốc toạ độ ghi tay không trùng điểm chèn xref mặt bằng nào."""
    W, seen, hand = [], set(), {}
    for s, i in _all(J, None):
        it = J.items(s, [i])[i]
        for rows in it["pick"].values():
            for r in rows:
                at, typ = r.get("at", "auto"), r.get("mode", "zone") == "typ"
                k = (r["src"], it["plan"], str(at), typ)
                if k in seen:
                    continue
                seen.add(k)
                if at == "auto":
                    try:
                        J.offset(r["src"], it["plan"])
                    except ProfileError as x:
                        W.append(str(x))
                    continue
                c = J.catalogs([r["src"]])[r["src"]]
                # bản điển hình: căn của tầng này có thể lấy từ ô vẽ trên nền mặt bằng tầng khác
                X = [p for q in (J.P["plans"] if typ else [it["plan"]]) for p in xref_inserts(c, J.plan_file(q).name)]
                if not X:
                    hand.setdefault(r["src"], set()).add(it["plan"])
                elif min(max(abs(p[0] - at[0]), abs(p[1] - at[1])) for p in X) > 1:
                    W.append(f"Nguồn {r['src']}, mặt bằng {it['plan']}: gốc ghi trong hồ sơ {at} không trùng điểm chèn {X[:4]}")
    if hand:
        W.append("Gốc toạ độ khai bằng tay vì bản vẽ không chèn thẳng xref mặt bằng: " + ", ".join(hand) + ". Có bản phát hành mới thì xem ảnh in để chắc hệ vẫn khớp kiến trúc.")
    return W


def review(J: Project, sets=None) -> dict:
    f = J.work / "moc" / "moc.json"
    if not f.is_file():
        raise ProfileError("Chưa có mốc để so. Chạy lệnh moc trên hồ sơ CŨ trước, rồi mới trỏ sang hồ sơ mới.")
    old = json.loads(f.read_text(encoding="utf-8"))
    new = _take(J, "moc-moi", sets)
    changed = [dict(key=k, file=new["files"][k][0], was=old["files"].get(k, ["(mới)", ""])[0]) for k in new["files"] if new["files"][k][1] != old["files"].get(k, ["", ""])[1]]
    R, D0, D1 = [], J.work / "moc", J.work / "moc-moi"
    for s, i in new["items"]:
        n = build._safe(s, i)
        b = json.loads((D1 / f"{n}.json").read_text(encoding="utf-8"))
        if not (D0 / f"{n}.json").is_file():
            R.append(dict(set=s, id=i, new=True, sys={}, arch=None, empty=b["empty"]))
            continue
        a = json.loads((D0 / f"{n}.json").read_text(encoding="utf-8"))
        S = {}
        for k in b["sys"]:
            g, t = _match(a["sys"].get(k, []), b["sys"][k])
            if g or t:
                S[k] = dict(removed=len(g), added=len(t), gone=_short(g), came=_short(t), where=[int(v) for v in np.array([x[3:] for x in g + t]).mean(0)[:2]])
        ia, ib = _imread(D0 / f"{n}.png"), _imread(D1 / f"{n}.png")
        ga, gb = _arch_diff(ia, ib)
        zone = wkt.loads(a["zone"]).symmetric_difference(wkt.loads(b["zone"])).area > 1e4
        arch = None if ga is not None and max(ga, gb) <= 8 else dict(removed_mm=None if ga is None else int(ga * PX), added_mm=None if gb is None else int(gb * PX))
        empty = [k for k in b["empty"] if k not in a["empty"]]
        if S or arch or zone or empty:
            R.append(dict(set=s, id=i, new=False, sys=S, arch=arch, zone=zone, empty=empty))
    res = dict(old=dict(issue=old["issue"], root=old["root"], at=old["at"]), new=dict(issue=new["issue"], root=new["root"], at=new["at"]), files=changed, items=R, total=len(new["items"]), warnings=checks(J))
    (J.work / "moc-moi" / "moc.json").write_text(json.dumps(new, ensure_ascii=False, indent=1), encoding="utf-8")
    (J.work / "moc-moi" / "ket-qua.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return res


def report(J: Project, res: dict) -> str:
    """Trang HTML tự đủ: tệp nguồn đổi, bảng các bộ phải dựng lại, ảnh chồng kiến trúc."""
    import base64
    from html import escape as E
    nm = {s: dict(map(tuple, J.set(s)["systems"])) for s in J.P["sets"]}
    H = ["<!doctype html><html lang=vi><meta charset=utf-8><title>Rà bản phát hành mới</title><style>body{font:14px Arial;margin:28px;max-width:1300px;color:#1a1a1a}table{border-collapse:collapse;width:100%;margin:10px 0 24px}td,th{border:1px solid #bbb;padding:6px 8px;text-align:left;vertical-align:top}th{background:#1f3864;color:#fff}img{max-width:420px;max-height:320px;border:1px solid #ccc}.g{color:#1e64d2}.r{color:#c81e1e}</style>",
         f"<h1>Rà bản phát hành mới: {E(J.P['name'])}</h1><p>Mốc: {E(res['old']['issue'])} (ghi {res['old']['at']}). Hồ sơ mới: {E(res['new']['issue'])}.</p>",
         f"<p><b>{len(res['files'])}</b> tệp nguồn đổi. <b>{len(res['items'])}</b> trên {res['total']} bộ có nội dung đổi và cần dựng lại.</p>"]
    if res["warnings"]:
        H.append("<h2>Cần xem trước khi dựng</h2><ul>" + "".join(f"<li>{E(w)}</li>" for w in res["warnings"]) + "</ul>")
    H.append("<h2>Tệp nguồn đổi</h2><table><tr><th>Khoá<th>Tệp mới<th>Tệp ở mốc</tr>" + "".join(f"<tr><td>{E(f['key'])}<td>{E(f['file'])}<td>{E(f['was'])}</tr>" for f in res["files"]) + "</table>")
    H.append("<h2>Bộ cần dựng lại</h2><p><span class=r>Đỏ: thêm ở bản mới</span>. <span class=g>Xanh: bản mới không còn</span>. Toạ độ theo mặt bằng kiến trúc, mm.</p><table><tr><th>Bộ<th>Hệ<th>Kiến trúc</tr>")
    for r in res["items"]:
        t = "Mục mới, chưa có mốc" if r["new"] else "<br>".join(f"<b>{E(nm[r['set']].get(k, k))}</b>: bớt {v['removed']}, thêm {v['added']} quanh X {v['where'][0]}, Y {v['where'][1]}<br><span class=g>{E('; '.join(v['gone']))}</span><br><span class=r>{E('; '.join(v['came']))}</span>" for k, v in r["sys"].items())
        t += "".join(f"<br><b class=r>Hệ {E(nm[r['set']].get(k, k))} không còn đối tượng nào</b>" for k in r.get("empty", []))
        a = ""
        if r["arch"]:
            n = build._safe(r["set"], r["id"])
            x, y = _imread(J.work / "moc" / f"{n}.png"), _imread(J.work / "moc-moi" / f"{n}.png")
            a = "Ranh vùng đổi" if x is None or x.shape != y.shape else f"bớt khoảng {r['arch']['removed_mm'] / 1000:.1f} m, thêm khoảng {r['arch']['added_mm'] / 1000:.1f} m nét<br>"
            if x is not None and x.shape == y.shape:
                ker, im = np.ones((5, 5), np.uint8), np.full((*x.shape, 3), 255, np.uint8)
                im[y > 0] = (170, 170, 170)
                im[cv2.dilate(((x > 0) & (cv2.dilate(y, ker) == 0)).astype(np.uint8), ker) > 0] = (210, 100, 30)
                im[cv2.dilate(((y > 0) & (cv2.dilate(x, ker) == 0)).astype(np.uint8), ker) > 0] = (30, 30, 200)
                k = min(1, 900 / max(im.shape[:2]))
                a += '<img src="data:image/png;base64,' + base64.b64encode(cv2.imencode(".png", cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA))[1].tobytes()).decode() + '">'
        H.append(f"<tr><td>{E(r['set'])}<br><b>{E(r['id'])}</b><td>{t}<td>{a}</tr>")
    f = J.work / "moc-moi" / "ra-ban-moi.html"
    f.write_text("\n".join(H + ["</table></html>"]), encoding="utf-8")
    return str(f)


def accept(J: Project) -> dict:
    """Sau khi đã dựng, kiểm và giao: lấy kết quả rà lần này làm mốc mới. Mốc cũ được cất lại theo ngày."""
    import shutil
    n, o = J.work / "moc-moi", J.work / "moc"
    if not (n / "moc.json").is_file():
        raise ProfileError("Chưa có kết quả rà nào. Chạy cap-nhat trước.")
    new = json.loads((n / "moc.json").read_text(encoding="utf-8"))
    if {k: v[1] for k, v in _files(J).items()} != {k: v[1] for k, v in new["files"].items()}:
        raise ProfileError("Tệp nguồn đã đổi sau lần rà gần nhất. Chạy lại cap-nhat.")
    keep = J.work / f"moc-cu-{slug(datetime.now().strftime('%Y%m%d %H%M%S'))}"
    if o.is_dir():
        o.rename(keep)
    shutil.copytree(n, o)
    return dict(at=new["at"], kept=str(keep))

