# -*- coding: utf-8 -*-
"""Hồ sơ dự án (JSON) và thư mục làm việc. Mọi thứ riêng của dự án nằm ở đây, mã lõi không chứa tên tầng, tên căn, đường dẫn nào.

Cấu trúc hồ sơ: skill-con/lp-xref-mep/references/ho-so-du-an.md. Kiểm tra hồ sơ: lệnh `ho-so`.
"""
from __future__ import annotations

import difflib
import json
import os
import re
import unicodedata
from pathlib import Path

from . import catalog
from ..config import OUT_DIR, PROFILE_DIR

BLANK = PROFILE_DIR / "xref" / "ho-so-trong.json"  # đi kèm skill chỉ có bản mẫu trống; hồ sơ dự án thật KHÔNG để ở đây

RULES = {                                        # luật mặc định; hồ sơ dự án ghi đè từng mục
    "cloud_layers": r"CLOUD|^REV",               # lớp mây hiệu chỉnh
    "cloud_blocks": r"^rev",
    "auto_cloud": True,                          # bỏ đường vẽ bằng lệnh REVCLOUD và khối chứa nó, dù nằm lớp nào
    "cloud_mark": r"\W*(REV\w*\W*)?\d{0,3}[A-Z]?\W*",   # chữ nằm ở lớp mây chỉ là dấu lần hiệu chỉnh thì bỏ; chữ khác là ghi chú thiết kế, phải giữ
    "cloud_keep": r"PENDING",                    # lớp vẫn giữ dù là mây: khoanh vùng thiết kế chưa chốt
    "skip_layers": ["defpoints"],                # lớp không lấy
    "skip_blocks": [],
    "skip_handles": {},                          # {khoá nguồn: [handle]}
    "arch_drop_layers": [],                      # lớp bỏ hẳn khi cắt kiến trúc (ví dụ nhãn diện tích)
    "arch_off_layers": [],                       # lớp tắt trong xref kiến trúc
    "grid_layers": r"TRUC|GRID|AXIS",            # lớp đường trục trong bản kiến trúc; trục phải có tên ở đầu thì mới lấy
    "grid_min": 8000, "grid_label": 2500,        # trục ngắn hơn mức này là đoạn gãy; tên trục cách đầu trục tối đa bao nhiêu mm
    "classes": {},                               # {"S": {"layers": regex, "text": regex}, ...}: tách hai hệ vẽ chung một mặt bằng
    "both_classes": {"handles": [], "text": ""}, # ghi chú chung cho mọi lớp hệ
    "reach": {"*": 200},                         # đầu mũi tên được cách mép vùng bao nhiêu mm
    "extra_tags": [],                            # nhãn không có đường dẫn: {"block", "text", "box"}
    "font_alias": {},                            # {"arial_0.ttf": "arial.ttf"}
    "note_far": 9000, "annotation_max": 9000, "tag_max": 3500, "tail": 4500, "trim_margin": 300, "long_run": 30000,
}


class ProfileError(ValueError):
    """Hồ sơ dự án sai hoặc thiếu; thông báo nói rõ mục nào."""


def profile_dir() -> Path:
    """Hồ sơ từng dự án nằm cạnh kết quả, ngoài thư mục skill: gói cài và kho mã không bao giờ mang theo dữ liệu dự án."""
    return Path(os.environ.get("LPXREF_PROFILES") or OUT_DIR / "xref" / "_ho-so")


def profiles() -> list:
    """Tên các hồ sơ có sẵn (bỏ tệp phụ dạng <tên>.<gì đó>.json)."""
    return sorted(x.stem for x in profile_dir().glob("*.json") if "." not in x.stem)


def slug(s: str) -> str:
    s = unicodedata.normalize("NFD", s.replace("đ", "d").replace("Đ", "D"))
    return re.sub(r"[^A-Za-z0-9]+", "-", "".join(c for c in s if not unicodedata.combining(c))).strip("-").lower() or "du-an"


def _merge(a: dict, b: dict) -> dict:
    out = dict(a)
    for k, v in b.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def norm(name: str) -> str:
    """Tên xref để so: bỏ phần thư mục, đuôi, gộp khoảng trắng."""
    return re.sub(r"\s+", " ", re.sub(r"\.dwg$", "", str(name).replace("/", "\\").split("\\")[-1], flags=re.I)).strip().lower()


def blank_sheet(out: Path) -> Path:
    """Bản vẽ trống có một layout A1 ngang in ra PDF đúng tỉ lệ 1:1. Dựng lúc chạy nên skill không phải kèm tệp .dwg (tệp .dwg ghi tên người lưu)."""
    if out.is_file():
        return out
    import ezdxf

    from .cad import CadError
    from ..cad_shopdrawing_sheet import convert
    d = ezdxf.new("R2018", setup=["linetypes"])
    # Đúng giá trị mặc định của bản vẽ trống AutoCAD. Để theo mặc định của ezdxf thì nhãn MULTILEADER chép từ nguồn sang bị tính lại hình (bộ kiểm bắt được).
    for k, v in {"$INSUNITS": 4, "$MEASUREMENT": 0, "$CMLSCALE": 1.0, "$TEXTSIZE": 0.2}.items():
        d.header[k] = v
    s = d.mleader_styles.get("Standard")
    s.dxf.align_space = s.dxf.arrow_head_size = s.dxf.char_height = 0.18
    s.dxf.break_gap_size, s.dxf.dogleg_length, s.dxf.landing_gap_size, s.dxf.text_right_attachment_type = 0.125, 0.36, 0.09, 6
    s.dxf.leader_linetype_handle, s.dxf.text_style_handle = d.linetypes.get("ByBlock").dxf.handle, d.styles.get("Standard").dxf.handle
    d.layouts.rename("Layout1", "A1T")
    d.layouts.get("A1T").page_setup(size=(841, 594), margins=(0, 0, 0, 0), units="mm", scale=(1, 1), name="ISO_A1_(841.00_x_594.00_MM)", device="DWG To PDF.pc3")
    out.parent.mkdir(parents=True, exist_ok=True)
    src = out.with_suffix(".goc.dxf")
    d.saveas(src)
    made = convert(src, out, version="2018")
    if made is None or not out.is_file():
        raise CadError("Không dựng được khung A1 trống. Kiểm AutoCAD bằng lệnh kiem-may, hoặc khai một tệp .dwg ở mục \"template\" của hồ sơ.")
    return out


class Project:
    def __init__(self, profile, root=None, work=None):
        self.path = self._find(profile)
        try:
            self.P = json.loads(self.path.read_text(encoding="utf-8-sig"))
        except ValueError as x:
            raise ProfileError(f"{self.path.name} không đúng cú pháp JSON: {x}") from None
        for k in ("name", "plans", "sets"):
            if k not in self.P:
                raise ProfileError(f"{self.path.name} thiếu mục '{k}'")
        self.root = Path(root or os.environ.get("LPXREF_ROOT") or self.P.get("root") or self.path.parent)
        if not self.root.is_dir():
            raise ProfileError(f"Không thấy thư mục gốc hồ sơ CAD: {self.root}")
        base = Path(work or os.environ.get("LPXREF_WORK") or OUT_DIR / "xref")
        self.work = base / slug(self.P["name"])
        if not str(self.work).isascii():
            raise ProfileError(f"Thư mục làm việc phải là đường dẫn không dấu: {self.work}. Đặt biến LPXREF_WORK, ví dụ D:\\xref")
        for d in ("nguon", "manh", "kientruc", "ban-dung", "tam", "so-sanh", "so-cai", "kiem", "moc"):
            (self.work / d).mkdir(parents=True, exist_ok=True)
        self.rules = _merge(RULES, self.P.get("rules", {}))
        self.ltscale = float(self.P.get("ltscale", 100))
        t = self.P.get("template")
        self._template = (self.path.parent / t) if t else None

    @property
    def template(self) -> Path:
        """Bản vẽ khởi đầu của mỗi bộ: tệp khai ở "template" trong hồ sơ, không thì khung A1 trống do lõi tự dựng một lần."""
        return self._template or blank_sheet(self.work / "nguon" / "khung-a1.dwg")

    @staticmethod
    def _find(p) -> Path:
        for q in (Path(p), profile_dir() / str(p), profile_dir() / f"{p}.json"):
            if q.is_file():
                return q.resolve()
        raise ProfileError(f"Không thấy hồ sơ dự án: {p}. Có sẵn trong {profile_dir()}: {', '.join(profiles()) or 'chưa có'}")

    # ------------------------------------------------------------ tệp
    def out(self) -> Path:
        """Thư mục dựng thử; chỉ lệnh `giao` mới chép sang hồ sơ dự án."""
        return self.work / "ban-dung"

    def file(self, rel: str) -> Path:
        f = self.root / rel
        if not f.is_file():
            near = []
            if f.parent.is_dir():                # tư vấn hay đổi tên tệp giữa hai lần phát hành: gợi ý tên gần giống
                near = difflib.get_close_matches(f.name, [x.name for x in f.parent.glob(f"*{f.suffix}")], 3, .6)
            raise ProfileError(f"Không thấy tệp nguồn: {f}" + (". Tên gần giống trong cùng thư mục: " + "; ".join(near) if near else ""))
        return f

    def plan_key(self, plan: str) -> str:
        """Khoá mặt bằng của một tầng: "28" cũng tìm ra mặt bằng dùng chung "26-30"."""
        if plan in self.P["plans"] or not plan.isdigit():
            return plan
        return next((k for k in self.P["plans"] if (m := re.fullmatch(r"(\d+)-(\d+)", k)) and int(m[1]) <= int(plan) <= int(m[2])), plan)

    def plan_file(self, plan: str) -> Path:
        if plan not in self.P["plans"]:
            raise ProfileError(f"Chưa khai mặt bằng '{plan}'. Có: {', '.join(self.P['plans'])}")
        return self.file(self.P["plans"][plan])

    def source(self, key: str) -> dict:
        s = self.P.get("sources", {}).get(key)
        if s is None:
            raise ProfileError(f"Chưa khai nguồn '{key}'")
        return {"file": s} if isinstance(s, str) else s

    def catalogs(self, keys) -> dict:
        """Danh mục các bản MEP nguồn; khoá '#khung' là bản khung A1, '=<mặt bằng>' là mặt bằng kiến trúc."""
        todo = []
        for k in dict.fromkeys(keys):
            if k == "#khung":
                todo.append((k, self.template, self.work / "nguon", []))
            elif k.startswith("="):
                todo.append((k, self.plan_file(k[1:]), self.work / "nguon", []))
            else:
                s = self.source(k)
                todo.append((k, self.file(s["file"]), self.work / "nguon", s.get("explode", [])))
        return catalog.ensure(todo)

    def stem(self, key: str) -> Path:
        return self.work / "nguon" / key

    # ------------------------------------------------------------ bộ bản vẽ
    def set(self, name: str) -> dict:
        s = self.P["sets"].get(name)
        if s is None:
            raise ProfileError(f"Không có bộ '{name}'. Có: {', '.join(self.P['sets'])}")
        for k in ("folder", "file", "xref", "systems", "frame", "items"):
            if k not in s:
                raise ProfileError(f"Bộ '{name}' thiếu mục '{k}'")
        return s

    def items(self, name: str, only=None) -> dict:
        """{mã: mục}. `only`: danh sách mã hoặc mẫu có dấu * (ví dụ '26-30/*')."""
        import fnmatch
        I = self.set(name)["items"]
        if not only:
            return dict(I)
        pats = [only] if isinstance(only, str) else list(only)
        got = {k: v for k, v in I.items() if any(fnmatch.fnmatch(k, p) for p in pats)}
        if not got:
            raise ProfileError(f"Bộ '{name}' không có mục nào khớp {pats}. Ví dụ mã: {', '.join(list(I)[:5])}")
        return got

    def names(self, name: str, item: dict) -> dict:
        """Thư mục, tên tệp, tên xref, tiêu đề đã điền biến của một mục."""
        s, v = self.set(name), {"plan": item["plan"], **item.get("vars", {})}
        try:
            r = {k: s[k].format(**v) for k in ("folder", "file", "xref")}
            r["title"], r["short"] = s.get("title", "{file}").format(file=r["file"], **v), s.get("short", s.get("title", "{file}")).format(file=r["file"], **v)
        except KeyError as x:
            raise ProfileError(f"Bộ '{name}': thiếu biến {x} trong 'vars' của mục") from None
        r["dir"] = Path(r["folder"])
        r["dwg"], r["ref"] = r["dir"] / f"{r['file']}.dwg", r["dir"] / "Xref" / f"{r['xref']}.dwg"
        return r

    def protected(self, rel) -> bool:
        """Thư mục người dùng đã yêu cầu không đụng vào."""
        p = str(rel).replace("/", "\\").lower()
        return any(p == x or p.startswith(x + "\\") for x in (str(q).replace("/", "\\").rstrip("\\").lower() for q in self.P.get("protected", [])))

    # ------------------------------------------------------------ gốc toạ độ của từng nguồn
    def offset(self, key: str, plan: str, value="auto") -> tuple:
        """Gốc của mặt bằng trong bản MEP. 'auto': lấy điểm chèn xref mặt bằng đó trong bản MEP; có nhiều chỗ chèn thì báo để người dùng chọn."""
        if value != "auto":
            return float(value[0]), float(value[1])
        got = xref_inserts(self.catalogs([key])[key], self.plan_file(plan).name)
        if len(got) != 1:
            raise ProfileError(f"Nguồn '{key}': mặt bằng '{plan}' {'không được chèn' if not got else 'được chèn ở nhiều chỗ ' + str(got)}. Ghi rõ gốc [x, y] trong hồ sơ.")
        return got[0]


def xref_inserts(cat: dict, plan: str) -> list:
    """Các điểm chèn (không xoay, không co) của xref mặt bằng trong một bản vẽ. So theo tên khối hoặc đường dẫn xref."""
    w = norm(plan)
    short = re.sub(r" floor plan$", "", w)
    ok = lambda n: norm(n) in (w, short) or norm(cat["xpath"].get(n, "")) == w
    return sorted({(round(e["i"][0], 4), round(e["i"][1], 4)) for e in cat["e"] if e.get("x") and ok(e["n"]) and all(abs(a - b) < 1e-3 for a, b in zip(e["x"], (1, 1, 0)))})
