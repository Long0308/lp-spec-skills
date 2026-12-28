"""Quy tắc FP chỉ đọc, không phụ thuộc Revit hoặc thư viện ngoài.

API ``classify_sprinkler(record)`` nhận dict có đơn vị mm. Ví dụ tối thiểu
(mọi ID, cao độ và tên trong ví dụ là số bịa để minh hoạ cấu trúc)::

    {"id": 1001, "family": "Sprinkler DƯỚI ỐNG GIÓ",
     "connector": {"valid": True, "shape": "round", "basis_z": -1},
     "context": {"serving_level": "Hầm 1", "workset": "DAU PHUN",
                 "plan_role": "main", "z_mm": -3500.0,
                 "ceiling_z_mm": -2800.0},
     "near_hits": [{"delta_z_mm": 70.0, "duct_id": 2001,
                    "system": "SEAD 1", "source": "link 3001",
                    "source_level": "Hầm 1"}],
     "model": {"k": 5.6, "temperature_c": 68},
     "design": {"k": 8, "temperature_c": 68,
                "source": "FP-000 / chú giải ký hiệu 8"}}

``near_hits`` là giao mặt solid đã đo, không phải hộp bao. Mỗi hit giữ
``delta_z_mm = Z mặt ống - Z điểm đặt`` và ID nguồn. ``contains_point=True``
hoặc hit ở 0 xác nhận giao thân. ``far_hits`` cùng cấu trúc, chỉ là ứng viên.
``context.plan_role`` nhận ``main``, ``beam`` hoặc chuỗi trống. Khi không rõ,
có thể truyền ``context.under_duct_intent=True`` từ mapping đã xác minh.
``design`` chỉ có hiệu lực nếu có ``source``. Module không suy K từ tên K8.

Kết quả JSON có direction, installation, geometry, far_candidate, parameters,
warnings và các bằng chứng nguồn. Hướng cổng valid/round được ưu tiên. Hướng
chữ là dự phòng và các mâu thuẫn được giữ. Phân loại geometry không đổi theo
tên family. Xuất Excel giữ id gốc và không cộng lại các tập con.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections.abc import Mapping, Sequence
from typing import Any

DEFAULT_SMOKE_ALIASES = ("SEAD", "SEA", "SED", "SE")
TOLERANCE_MM = 0.1
# Chuỗi (đã bỏ dấu, chữ thường) nhận ra workset của đầu phun dưới dầm; đổi theo tên workset của dự án bạn.
BEAM_WORKSET_TOKEN = "dau phun duoi dam"


def normalize(text: Any) -> str:
    """Chuẩn hóa dấu và dấu phân cách để đối chiếu nhãn."""
    text = unicodedata.normalize("NFD", str(text or "").lower().replace("đ", "d"))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", "".join(
        c for c in text if unicodedata.category(c) != "Mn"
    )).split())


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (ValueError, TypeError):
        return None
    return result if math.isfinite(result) else None


def _mapping(value: Any, name: str) -> Mapping:
    if value is None:
        return {}
    if not isinstance(value, Mapping):
        raise ValueError(name + " must be an object")
    return value


def classify_smoke_system(text: Any, aliases: Sequence[str] = DEFAULT_SMOKE_ALIASES) -> dict:
    """Nhận đúng token và hậu tố số, giữ riêng phủ định và mâu thuẫn."""
    aliases = tuple(dict.fromkeys(normalize(a) for a in aliases if normalize(a)))
    if any(" " in a for a in aliases):
        raise ValueError("Smoke aliases must be single tokens")
    token = "|".join(re.escape(a) for a in sorted(aliases, key=len, reverse=True))
    phrase = r"smoke exhaust|smoke extract(?:ion)?|hut khoi|thoat khoi"
    pattern = re.compile(r"\b(?:" + phrase + ("|(?:" + token + r")(?:\d+)?" if token else "") + r")\b")
    value = normalize(text)
    positive, negative = [], []
    for match in pattern.finditer(value):
        before = value[:match.start()]
        target = negative if re.search(r"\b(?:khong phai|khong|not|no|without)\s+(?:(?:the|a|an)\s+)?$", before) else positive
        target.append(match.group())
    conflict = bool(positive and negative)
    return {"is_smoke": None if conflict or not value else bool(positive), "conflict": conflict,
            "matched": positive, "negated": negative, "source_text": str(text or "")}


def _text_direction(text: Any) -> list[str]:
    value = normalize(text)
    options = {"up": r"huong len|quay len|upright", "down": r"huong xuong|quay xuong|pendent|pendant",
               "horizontal": r"huong ngang|nam ngang|horizontal|sidewall"}
    result = []
    for direction, pattern in options.items():
        positive = re.sub(r"\b(?:khong phai|khong|not|no|without)\s+(?:(?:the|a|an)\s+)?(?:" + pattern + r")\b", " ", value)
        if re.search(r"\b(?:" + pattern + r")\b", positive):
            result.append(direction)
    return result


def classify_direction(connector: Mapping | None = None, labels: Mapping | None = None) -> dict:
    """Đọc Z của vector cổng đã chuẩn hóa, giữ cảnh báo khi chữ khác cổng."""
    connector, labels = _mapping(connector, "connector"), _mapping(labels, "labels")
    z = _number(connector.get("basis_z"))
    vector = None
    if connector.get("valid") is True and str(connector.get("shape", "")).lower() == "round" and z is not None and abs(z) <= 1.000001:
        vector = "up" if abs(z + 1) <= .01 else "down" if abs(z - 1) <= .01 else "horizontal" if abs(z) <= .01 else "inclined"
    evidence = [{"source": name, "directions": _text_direction(labels.get(name))}
                for name in ("comments", "type_comments", "type", "family")]
    evidence = [item for item in evidence if item["directions"]]
    text_value = next((item["directions"][0] for item in evidence if len(item["directions"]) == 1), None)
    value = vector or text_value or "unknown"
    return {"value": value, "source": "connector" if vector else "text" if text_value else "missing",
            "basis_z": z, "conflict": any(d != value for item in evidence for d in item["directions"]),
            "text_evidence": evidence}


def classify_installation(family: str = "", context: Mapping | None = None, comments: str = "") -> dict:
    """Dùng vai trò view và workset trước nhãn family dùng chung."""
    context = _mapping(context, "context")
    workset = normalize(context.get("workset"))
    role = str(context.get("plan_role", "")).lower()
    def has_under_label(value: str) -> bool:
        pattern = r"duoi ong gio|under duct|underneath duct|below duct"
        positive = re.sub(r"\b(?:khong phai|khong|not|no|without)\s+(?:(?:the|a|an)\s+)?(?:" + pattern + r")\b", " ", normalize(value))
        return bool(re.search(r"\b(?:" + pattern + r")\b", positive))

    family_under = has_under_label(family)
    explicit = context.get("under_duct_intent") is True
    comment_under = has_under_label(comments)
    beam = role == "beam" or BEAM_WORKSET_TOKEN in workset
    role_conflict = (role == "main" and BEAM_WORKSET_TOKEN in workset) or (role == "beam" and explicit)
    value = "beam" if beam else "under_duct_intent" if family_under or explicit or comment_under else "general"
    return {"value": value, "source": "plan/workset" if beam else "mapping" if explicit else "label" if value == "under_duct_intent" else "none",
            "family_under_duct": family_under, "plan_role": role, "workset": context.get("workset", ""),
            "conflict": role_conflict}


def _hits(hits: Sequence[Mapping], aliases: Sequence[str]) -> tuple[list[dict], list[str]]:
    result, errors = [], []
    for index, raw in enumerate(hits):
        if not isinstance(raw, Mapping):
            errors.append(f"Hit {index} is not an object")
            continue
        dz = _number(raw.get("delta_z_mm"))
        if dz is None or raw.get("duct_id") is None:
            errors.append(f"Hit {index} lacks finite delta_z_mm or duct_id")
            continue
        hit = dict(raw)
        hit["delta_z_mm"] = dz
        hit["smoke"] = classify_smoke_system(raw.get("system"), aliases)
        hit["key"] = str(raw.get("source", "host")) + "/" + str(raw["duct_id"])
        result.append(hit)
    systems: dict[str, set[str]] = {}
    for hit in result:
        systems.setdefault(hit["key"], set()).add(normalize(hit.get("system")))
    conflicting = {key for key, values in systems.items() if len(values) > 1}
    for key in sorted(conflicting):
        errors.append("Conflicting systems for duct " + key)
    for hit in result:
        if hit["key"] in conflicting:
            hit["smoke"] = {**hit["smoke"], "is_smoke": None, "conflict": True}
    return result, errors


def _nearest(hits: list[dict]) -> tuple[dict | None, bool]:
    if not hits:
        return None, False
    ordered = sorted(hits, key=lambda h: (abs(h["delta_z_mm"]), h["key"], normalize(h.get("system"))))
    first = ordered[0]
    tied = {h["key"] for h in ordered if abs(abs(h["delta_z_mm"]) - abs(first["delta_z_mm"])) <= TOLERANCE_MM}
    return first, len(tied) > 1


def classify_geometry(hits: Sequence[Mapping] = (), *, aliases: Sequence[str] = DEFAULT_SMOKE_ALIASES,
                      near_range_mm: float = 500.0) -> dict:
    """Phân loại từ các giao mặt solid đã đo, dương là mặt ở phía trên."""
    if not math.isfinite(near_range_mm) or near_range_mm <= 0:
        raise ValueError("near_range_mm must be positive and finite")
    valid, errors = _hits(hits, aliases)
    near = [h for h in valid if abs(h["delta_z_mm"]) <= near_range_mm + TOLERANCE_MM]
    containing = {h["key"] for h in near if h.get("contains_point") is True or abs(h["delta_z_mm"]) <= TOLERANCE_MM}
    up, up_tie = _nearest([h for h in near if h["delta_z_mm"] > TOLERANCE_MM])
    down, down_tie = _nearest([h for h in near if h["delta_z_mm"] < -TOLERANCE_MM])
    if containing:
        faces = [h for h in near if h["key"] in containing and abs(h["delta_z_mm"]) > TOLERANCE_MM]
        primary, _ = _nearest(faces or [h for h in near if h["key"] in containing])
        relation = "intersects"
        ambiguous = True
    else:
        primary = up or down
        relation = "between" if up and down else "under" if up else "above" if down else "none"
        ambiguous = bool(up_tie or down_tie or relation == "between")
    smoke = primary["smoke"]["is_smoke"] if primary else None
    if primary and primary["smoke"]["conflict"]:
        ambiguous = True
    label = {"intersects": "Giao hút khói" if smoke is True else "Giao hệ khác" if smoke is False else "Giao hệ chưa rõ",
             "between": "Giữa hai ống", "under": "Dưới hút khói" if smoke is True else "Dưới hệ khác" if smoke is False else "Dưới hệ chưa rõ",
             "above": "Trên ống", "none": "Chưa thấy ống trong ±500 mm"}[relation]
    if relation == "none" and near_range_mm != 500:
        label = f"Chưa thấy ống trong ±{near_range_mm:g} mm"
    return {"relation": relation, "label": label, "smoke": smoke, "ambiguous": ambiguous,
            "primary": primary, "above": up, "below": down, "near_range_mm": near_range_mm,
            "crossing_ducts": sorted(containing), "errors": errors,
            "confirmed_under_smoke": relation == "under" and smoke is True and not ambiguous and not errors}


def classify_parameters(model: Mapping | None = None, design: Mapping | None = None) -> dict:
    """Giữ K và nhiệt độ thành hai phép đối chiếu độc lập có nguồn thiết kế."""
    model, design = _mapping(model, "model"), _mapping(design, "design")
    has_source = isinstance(design.get("source"), str) and bool(design["source"].strip())
    result = {}
    for name, tolerance in (("k", .0001), ("temperature_c", .1)):
        actual, specified = _number(model.get(name)), _number(design.get(name)) if has_source else None
        status = "conflict" if actual is not None and specified is not None and abs(actual - specified) > tolerance else "match" if actual is not None and specified is not None else "model_only" if actual is not None else "design_only" if specified is not None else "missing"
        result[name] = {"model": actual, "design": specified, "status": status,
                        "design_source": design.get("source") if has_source else None}
    return result


def classify_sprinkler(record: Mapping, *, smoke_aliases: Sequence[str] = DEFAULT_SMOKE_ALIASES,
                       near_range_mm: float = 500.0, deep_range_mm: float = 3200.0) -> dict:
    """Phân loại một record chuẩn hóa và trả dict có thể ghi JSON/Excel."""
    if not isinstance(record, Mapping) or record.get("id") is None:
        raise ValueError("record.id is required")
    if not math.isfinite(deep_range_mm) or deep_range_mm <= near_range_mm:
        raise ValueError("deep_range_mm must exceed near_range_mm")
    context = _mapping(record.get("context"), "context")
    labels = {"family": record.get("family", ""), "type": record.get("type", ""),
              "comments": record.get("comments", ""), "type_comments": record.get("type_comments", "")}
    direction = classify_direction(record.get("connector"), labels)
    installation = classify_installation(labels["family"], context, labels["comments"])
    geometry = classify_geometry(record.get("near_hits") or (), aliases=smoke_aliases, near_range_mm=near_range_mm)
    parameters = classify_parameters(record.get("model"), record.get("design"))
    errors = list(geometry["errors"])
    candidates, rejected = _hits(record.get("far_hits") or (), smoke_aliases)
    errors.extend(rejected)
    far_candidate = None
    eligible = geometry["relation"] == "none" and not geometry["errors"] and installation["value"] == "under_duct_intent"
    level, z, ceiling = context.get("serving_level"), _number(context.get("z_mm")), _number(context.get("ceiling_z_mm"))
    if eligible and level is not None and z is not None and ceiling is not None:
        allowed = [h for h in candidates if h.get("source_level") == level
                   and near_range_mm + TOLERANCE_MM < h["delta_z_mm"] <= deep_range_mm
                   and z + h["delta_z_mm"] < ceiling - TOLERANCE_MM]
        chosen, tie = _nearest(allowed)
        if chosen:
            far_candidate = {"evidence": chosen, "status": "candidate", "ambiguous": tie or chosen["smoke"]["conflict"] or bool(rejected),
                             "confirmed_under_smoke": False, "same_level": level, "ceiling_z_mm": ceiling}
    warnings = []
    if direction["conflict"]:
        warnings.append("direction_label_conflict")
    if installation["conflict"]:
        warnings.append("plan_workset_conflict")
    if installation["value"] == "under_duct_intent" and geometry["relation"] in ("above", "between", "intersects"):
        warnings.append("under_duct_label_geometry_conflict")
    for key, value in parameters.items():
        if value["status"] == "conflict":
            warnings.append(key + "_conflict")
    if errors:
        warnings.append("invalid_geometry_evidence")
    return {"schema": "fp-sprinkler-evidence/v1", "id": record["id"], "direction": direction,
            "installation": installation, "geometry": geometry, "far_candidate": far_candidate,
            "parameters": parameters, "warnings": warnings, "errors": errors}
