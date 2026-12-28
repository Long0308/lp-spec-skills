"""Resolve OCR aliases against the DI registry without modifying a drawing or profile."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


SCOPES = {"ACMV": "M", "FP": "F", "WD": "P", "WS": "P", "ELEC": "E",
          "M": "M", "F": "F", "P": "P", "E": "E", "C": "C"}


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TemplateRegistry:
    def __init__(self, registry: dict, scope: str, template_names: set[str] | None = None):
        self.scope = SCOPES.get(scope.strip().upper())
        if self.scope is None:
            raise ValueError("Discipline scope must be M, F, P, E or C (or ACMV/FP/WD/WS/ELEC)")
        self.template_names = template_names
        self.by_name = {}
        self.by_alias: dict[str, list[dict]] = {}
        for item in registry["systems"]:
            name = item["system_type"]
            if name in self.by_name:
                raise ValueError(f"Duplicate registry System Type {name}")
            self.by_name[name] = item
            for alias in {item["code"], *item.get("aliases", [])}:
                if isinstance(alias, str) and alias.strip():
                    self.by_alias.setdefault(alias.strip().upper(), []).append(item)

    def resolve(self, alias: str, info: dict, discipline: str = "") -> dict:
        alias = alias.strip().upper()
        result = {"registry_status": "blocked", "system_type": None,
                  "registry_source": None, "registry_candidates": [], "registry_warnings": []}
        # These are physical drains on WD sheets. Their spelling collides with F-Drain.
        if discipline.strip().upper() == "WD" and alias in {"FD", "FW"}:
            if self.scope != "P":
                return dict(result, registry_reason="WD fixtures require plumbing scope P")
            return dict(result, registry_status="accessory", entity_kind="floor_drain",
                        registry_reason="WD floor drain fixture, no System Type assignment")
        candidates = [r for r in self.by_alias.get(alias, []) if r["discipline"] == self.scope]
        # Profile code is also explicit input, e.g. DN labels on a verified FP sheet use FP.
        if not candidates and info.get("code") and str(info["code"]).upper() != alias:
            candidates = [r for r in self.by_alias.get(str(info["code"]).upper(), [])
                          if r["discipline"] == self.scope]
        result["registry_candidates"] = sorted(r["system_type"] for r in candidates)
        pinned = info.get("system_type")
        if pinned:
            chosen = self.by_name.get(pinned)
            if chosen is None:
                return dict(result, registry_reason="Pinned System Type is absent from registry")
            if chosen["discipline"] != self.scope:
                return dict(result, registry_reason="Pinned System Type is outside discipline scope")
            result["registry_source"] = "profile.system_type"
            if candidates and pinned not in result["registry_candidates"]:
                result["registry_warnings"].append("Profile pin overrides the registry alias convention")
        elif len(candidates) == 1:
            chosen = candidates[0]
            result["registry_source"] = "unique registry candidate within discipline"
        else:
            return dict(result, registry_reason="Ambiguous alias requires a profile pin" if candidates
                        else "No registry candidate within discipline")
        if not chosen.get("in_template"):
            return dict(result, registry_reason="Registry marks this System Type as absent from template")
        if self.template_names is not None and chosen["system_type"] not in self.template_names:
            return dict(result, registry_reason="System Type is absent from supplied template snapshot")
        result.update(registry_status="resolved", system_type=chosen["system_type"],
                      registry_code=chosen["code"], color=chosen.get("color"),
                      material=chosen.get("material"), filters=chosen.get("filters", []),
                      registry_reason=None,
                      template_verified=self.template_names is not None)
        if self.template_names is None:
            result["registry_warnings"].append("Template existence relies on registry in_template flag")
        return result

    def validate_profile(self, profile: dict) -> dict:
        rows = [{"alias": alias, **self.resolve(alias, info, profile.get("discipline", ""))}
                for alias, info in profile.get("aliases", {}).items()]
        return {"scope": self.scope, "aliases": rows,
                "blocked_count": sum(r["registry_status"] == "blocked" for r in rows),
                "resolved_count": sum(r["registry_status"] == "resolved" for r in rows),
                "accessory_count": sum(r["registry_status"] == "accessory" for r in rows)}


def template_system_names(path: Path | None) -> set[str] | None:
    if path is None:
        return None
    if path.suffix.lower() == ".tsv":
        rows = [line.split("\t") for line in path.read_text(encoding="utf-8-sig").splitlines()]
        names = {r[3] for r in rows if len(r) >= 4 and r[0] == "S"}
    else:
        data = read_json(path)
        if not isinstance(data, list) or not all(isinstance(s, str) for s in data):
            raise ValueError("Template snapshot JSON must be an array of exact System Type names")
        names = set(data)
    if not names:
        raise ValueError("Template snapshot contains no System Type names")
    return names


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", required=True, type=Path)
    parser.add_argument("--profile", required=True, type=Path)
    parser.add_argument("--scope", required=True)
    parser.add_argument("--template-snapshot", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    inputs = [args.registry, args.profile] + ([args.template_snapshot] if args.template_snapshot else [])
    before = {str(p): digest(p) for p in inputs}
    resolver = TemplateRegistry(read_json(args.registry), args.scope,
                                template_system_names(args.template_snapshot))
    report = resolver.validate_profile(read_json(args.profile))
    report.update(schema="ocr-template-resolution-v1", source_sha256=before)
    if before != {str(p): digest(p) for p in inputs}:
        raise RuntimeError("An input changed during validation")
    content = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        if args.out.resolve() in {p.resolve() for p in inputs}:
            raise ValueError("Output must differ from every input")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(content + "\n", encoding="utf-8")
    print(content)
    return 1 if report["blocked_count"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
