# -*- coding: utf-8 -*-
"""CORE API. Dòng lệnh `xref`, lpspec.service.xref_* (REST, MCP) và mã khác đều gọi qua lớp này; không gọi thẳng các mô-đun bên trong.

    from lpspec.xref.service import XrefMep
    X = XrefMep("du-an-a")
    X.build("can-ho", ["31-33/*"]);  X.check("can-ho", ["31-33/*"]);  X.deliver("can-ho", ["31-33/*"])

Mọi hàm trả dict / list thuần (đổi thẳng ra JSON). Chỉ `deliver` ghi vào hồ sơ dự án.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import __version__, build, catalog, host, zones
from .project import BLANK, Project, ProfileError, profile_dir, profiles, xref_inserts

BATCH = 16                                       # số mục mỗi đợt dựng, để ổ đĩa tạm không phình


class XrefMep:
    def __init__(self, profile, root=None, work=None):
        self.J = Project(profile, root, work)

    # ------------------------------------------------------------ xem
    @staticmethod
    def health() -> dict:
        """Máy này đã đủ thứ để chạy chưa."""
        a, m = host.accoreconsole(), {}
        for n in ("ezdxf", "shapely", "cv2", "numpy", "openpyxl", "fitz", "PIL"):
            try:
                m[n] = getattr(__import__(n), "__version__", "có")
            except ImportError:
                m[n] = None
        return dict(version=__version__, ok=bool(a) and all(m.values()), autocad=str(a) if a else None, libs=m, profiles=profiles(), profile_dir=str(profile_dir()))

    def info(self) -> dict:
        J = self.J
        return dict(name=J.P["name"], issue=J.P.get("issue", ""), root=str(J.root), work=str(J.work), plans=list(J.P["plans"]), sources=len(J.P.get("sources", {})), protected=J.P.get("protected", []), baseline=(J.work / "moc" / "moc.json").is_file(),
                    sets={k: dict(items=len(v["items"]), systems=[n for _, n in v["systems"]]) for k, v in J.P["sets"].items()})

    def items(self, set_name: str, only=None) -> list:
        J = self.J
        R = []
        for i, it in J.items(set_name, only).items():
            n = J.names(set_name, it)
            R.append(dict(id=i, plan=it["plan"], zone=it["zone"], dwg=str(n["dwg"]), delivered=(J.root / n["dwg"]).is_file(), protected=J.protected(n["dwg"])))
        return R

    def validate(self) -> dict:
        """Soát hồ sơ dự án: đủ tệp nguồn, vùng hợp lệ, gốc toạ độ trùng điểm chèn xref, không trùng đường dẫn thành phẩm."""
        from . import update
        J, bad, seen = self.J, [], {}
        for k in list(J.P["plans"]) + list(J.P.get("sources", {})):
            try:
                J.plan_file(k) if k in J.P["plans"] else J.file(J.source(k)["file"])
            except ProfileError as x:
                bad.append(str(x))
        if bad:
            return dict(ok=False, problems=bad)
        for s in J.P["sets"]:
            sys = {x[0] for x in J.set(s)["systems"]}
            for i, it in J.items(s).items():
                try:
                    n = str(J.names(s, it)["dwg"]).lower()
                    if n in seen:
                        bad.append(f"{s}/{i} và {seen[n]} cùng ra một tệp {n}")
                    seen[n] = f"{s}/{i}"
                    zones.resolve(J, it["zone"], it["plan"])
                except ProfileError as x:
                    bad.append(f"{s}/{i}: {x}")
                if set(it["pick"]) - sys:
                    bad.append(f"{s}/{i}: hệ không khai trong 'systems': {set(it['pick']) - sys}")
        return dict(ok=not bad, problems=list(dict.fromkeys(bad)), warnings=[] if bad else update.checks(J))

    def scan(self, rel: str, plan: str | None = None) -> dict:
        """Đọc một bản vẽ chưa khai: xref, điểm chèn từng xref (gốc toạ độ), lớp, cỡ. Dùng khi lập hồ sơ dự án mới."""
        J = self.J
        key = "xem-" + hashlib.md5(rel.encode()).hexdigest()[:8]
        c = catalog.ensure([(key, J.file(rel), J.work / "nguon", [])])[key]
        import collections
        L = collections.Counter(e["l"] for e in c["e"] if not e.get("x"))
        R = dict(file=rel, entities=len(c["e"]), ltscale=c["lts"], units=c["units"], off=c["off"], xrefs=[dict(name=e["n"], insert=[round(v, 4) for v in e["i"]], scale=e["x"]) for e in c["e"] if e.get("x")], layers=L.most_common(60),
                 big_blocks=[dict(name=e["n"], n=c["blk"].get(e["n"], {}).get("n", 0)) for e in c["e"] if e["n"] and not e.get("x") and c["blk"].get(e["n"], {}).get("n", 0) > 300])
        if plan:
            R["offset"] = xref_inserts(c, J.plan_file(plan).name)
        return R

    def clips(self, source: str) -> list:
        """Khung XCLIP trên xref trong một nguồn: ranh từng căn của bản vẽ điển hình."""
        return zones.clips(self.J, source)

    # ------------------------------------------------------------ dựng, kiểm, giao
    def build(self, set_name: str, only=None, progress=None) -> list:
        ids, R = list(self.J.items(set_name, only)), []
        for i in range(0, len(ids), BATCH):
            R += build.make(self.J, set_name, ids[i:i + BATCH])
            if progress:
                progress(len(R), len(ids))
        return R

    def check(self, set_name: str, only=None, delivered: bool = False) -> list:
        """Kiểm bộ vừa dựng (mặc định) hoặc bộ đang nằm trong hồ sơ dự án. Đạt thì ghi dấu để được phép giao."""
        from . import check
        J = self.J
        R = check.many(J, set_name, only, J.root if delivered else None)
        for r in R:
            f = J.work / "so-cai" / f"{build._safe(set_name, r['id'])}.json"
            if delivered or not f.is_file():
                continue
            m = json.loads(f.read_text(encoding="utf-8"))
            m["checked"] = catalog.sha(J.out() / m["names"]["dwg"]) if r["ok"] else None
            f.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
        return R

    def deliver(self, set_name: str, only=None, replace: bool = False, dry: bool = False) -> dict:
        from . import deliver
        return deliver.deliver(self.J, set_name, only, replace, dry)

    # ------------------------------------------------------------ mặt bằng, so sánh, cập nhật
    def floor(self, plan: str, set_name: str | None = None, bind: bool = False) -> dict:
        from . import floor
        return floor.make(self.J, self.J.plan_key(plan), set_name, bind)

    def compare(self, set_name: str, only=None, ref: str | None = None, title: str | None = None) -> dict:
        from . import compare
        J = self.J
        C = compare.Compare(J, set_name, list(J.items(set_name, only)), ref)
        cfg = J.set(set_name).get("compare", {})
        whole = only is None
        t = title or (cfg.get("title") if whole else None) or f"SO SÁNH {set_name.upper()} GIỮA CÁC TẦNG"
        stem = (cfg.get("stem") if whole and not title else None) or "So sánh " + (set_name if whole else C.ids[0].split("/")[-1])
        r = compare.report(C, J.work / "so-sanh", t, stem)
        return dict(r, ref=C.ref, items=C.ids, match={s: {i: round(100 * C.M[s, i, C.ref]) for i in C.ids} for s, _ in C.sys})

    def baseline(self, sets=None, force: bool = False) -> dict:
        from . import update
        return update.moc(self.J, sets, force)

    def review(self, sets=None) -> dict:
        """So hồ sơ hiện tại với mốc. Trả danh sách bộ phải dựng lại và đường dẫn trang báo cáo."""
        from . import update
        r = update.review(self.J, sets)
        r["report"] = update.report(self.J, r)
        r["rebuild"] = {}
        for x in r["items"]:
            r["rebuild"].setdefault(x["set"], []).append(x["id"])
        return r

    def accept(self) -> dict:
        from . import update
        return update.accept(self.J)


def new_profile(name: str, root: str, out: str | None = None) -> str:
    """Tạo hồ sơ dự án trống từ bản mẫu."""
    from .project import slug
    f = Path(out) if out else profile_dir() / f"{slug(name)}.json"
    if f.exists():
        raise ProfileError(f"Đã có {f}")
    t = json.loads(BLANK.read_text(encoding="utf-8"))
    t["name"], t["root"] = name, root
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding="utf-8")
    return str(f)
