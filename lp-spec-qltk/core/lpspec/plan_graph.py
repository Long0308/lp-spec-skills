# -*- coding: utf-8 -*-
"""Khuôn dữ liệu của bước `mat-bang`: nút + cạnh có kiểu. Lược đồ: profiles/mat-bang/mat-bang.schema.json.

`id` băm từ nội dung (mã căn, loại, vị trí làm tròn 1 mm, hệ…), không lấy thứ tự hay thời gian: đọc lại cùng tệp ra cùng `id`. Hai vật trùng hệt nội dung thì vật
sau thêm `.2`, `.3`. Người đọc phải bỏ qua loại nút, loại cạnh và trường mình không biết; thêm loại mới chỉ tăng số giữa của `schema_version`.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from functools import lru_cache

from .config import PROFILE_DIR
from .plan_source import digest

SCHEMA = "lp-spec-qltk/mat-bang"
SCHEMA_VERSION = "1.1.0"
SCHEMA_FILE = PROFILE_DIR / "mat-bang" / "mat-bang.schema.json"


def r1(v):
    """Làm tròn 0,1 mm cho số, điểm, danh sách điểm."""
    if v is None:
        return None
    return [r1(x) for x in v] if isinstance(v, (list, tuple)) else round(float(v), 1)


def _part(v):
    if isinstance(v, (list, tuple)):
        return "[" + ",".join(_part(x) for x in v) + "]"
    return str(int(round(v))) if isinstance(v, float) else str(v)


class Graph:
    def __init__(self, scope: str):
        self.scope, self.nodes, self.edges, self._used, self.by = scope, [], [], Counter(), {}

    def _id(self, kind: str, parts) -> str:
        base = f"{kind}-{digest(self.scope, kind, *map(_part, parts))}"
        self._used[base] += 1
        return base if self._used[base] == 1 else f"{base}.{self._used[base]}"

    def node(self, kind: str, *parts, **props) -> str:
        n = {"id": self._id(kind, parts), "type": kind, **props}
        self.nodes.append(n)
        self.by[n["id"]] = n
        return n["id"]

    def edge(self, kind: str, a: str, b: str, **props) -> str:
        e = {"id": self._id(kind, (a, b)), "type": kind, "from": a, "to": b, **props}
        self.edges.append(e)
        return e["id"]

    def of(self, kind: str) -> list:
        return [n for n in self.nodes if n["type"] == kind]

    def counts(self) -> dict:
        return {"nut": dict(sorted(Counter(n["type"] for n in self.nodes).items())), "canh": dict(sorted(Counter(e["type"] for e in self.edges).items()))}


@lru_cache(maxsize=1)
def schema() -> dict:
    return json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))


def problems(doc: dict, limit: int = 20) -> list:
    """Lỗi khuôn (JSON Schema) và lỗi quan hệ (id trùng, cạnh trỏ vào nút không có)."""
    import jsonschema
    out = [f"{'/'.join(map(str, e.absolute_path)) or '(gốc)'}: {e.message[:200]}" for e in jsonschema.Draft202012Validator(schema()).iter_errors(doc)]
    ids = Counter(n.get("id") for n in doc.get("nodes") or [])
    out += [f"id trùng: {i}" for i, n in ids.items() if n > 1]
    out += [f"cạnh {e.get('id')} trỏ vào nút không có: {e.get(k)}" for e in doc.get("edges") or [] for k in ("from", "to") if e.get(k) not in ids]
    return out[:limit]


def index(doc: dict) -> tuple[dict, dict]:
    """({id: nút}, {id nút: [cạnh đi ra]}) để đi theo quan hệ."""
    go = defaultdict(list)
    for e in doc["edges"]:
        go[e["from"]].append(e)
    return {n["id"]: n for n in doc["nodes"]}, go
