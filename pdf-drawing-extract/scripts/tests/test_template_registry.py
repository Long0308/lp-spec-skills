"""Meaningful alias collisions and backwards-compatible OCR mapping checks."""

import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
from template_registry import TemplateRegistry, main, template_system_names


def system(name, code, discipline, aliases=(), present=True):
    return dict(system_type=name, code=code, discipline=discipline, aliases=list(aliases),
                in_template=present, color="#00FF00", material="DI_MAT_" + name, filters=[])


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.data = {"systems": [
            system("P-Soil Pipe", "SP", "P"), system("P-Storm Water", "SW", "P", ["SP"]),
            system("F-Drain", "FD", "F"), system("F-Sprinkler", "FP", "F"),
            system("M-Fresh Air", "FA", "M", ["FAD"]),
            system("M-Outside Air", "OA", "M", ["OAD"]),
            system("C-FA", "FA", "C"), system("M-Proposed", "NEW", "M", present=False)]}

    def test_ambiguous_even_with_same_discipline(self):
        result = TemplateRegistry(self.data, "WD").resolve("SP", {})
        self.assertEqual(result["registry_status"], "blocked")
        self.assertIsNone(result["system_type"])
        self.assertEqual(len(result["registry_candidates"]), 2)

    def test_pin_selects_ambiguous_name(self):
        result = TemplateRegistry(self.data, "P").resolve("SP", {"system_type": "P-Soil Pipe"})
        self.assertEqual(result["system_type"], "P-Soil Pipe")
        self.assertEqual(result["material"], "DI_MAT_P-Soil Pipe")

    def test_wd_drains_remain_fixtures_even_if_pinned_wrong(self):
        for alias in ["FW", "FD"]:
            result = TemplateRegistry(self.data, "P").resolve(alias, {"system_type": "F-Drain"}, "WD")
            self.assertEqual(result["registry_status"], "accessory")
            self.assertEqual(result["entity_kind"], "floor_drain")
            self.assertIsNone(result["system_type"])

    def test_scope_is_required(self):
        with self.assertRaises(ValueError):
            TemplateRegistry(self.data, "")

    def test_scope_disambiguates_cross_discipline(self):
        self.assertEqual(TemplateRegistry(self.data, "M").resolve("FA", {})["system_type"], "M-Fresh Air")

    def test_cross_discipline_pin_rejected(self):
        self.assertEqual(TemplateRegistry(self.data, "P").resolve("FD", {"system_type": "F-Drain"})["registry_status"], "blocked")

    def test_oad_profile_pin_has_priority_and_trace(self):
        resolved = TemplateRegistry(self.data, "M").resolve("OAD", {"system_type": "M-Fresh Air"})
        self.assertEqual(resolved["system_type"], "M-Fresh Air")
        self.assertTrue(any("overrides" in s for s in resolved["registry_warnings"]))
        self.assertEqual(TemplateRegistry(self.data, "M").resolve("OAD", {})["system_type"], "M-Outside Air")

    def test_dn_requires_context_code(self):
        resolver = TemplateRegistry(self.data, "F")
        self.assertEqual(resolver.resolve("DN", {"code": "FP"})["system_type"], "F-Sprinkler")
        self.assertEqual(resolver.resolve("DN", {})["registry_status"], "blocked")

    def test_unverified_names_never_mark_verified(self):
        self.assertFalse(TemplateRegistry(self.data, "M").resolve("OAD", {})["template_verified"])
        self.assertEqual(TemplateRegistry(self.data, "M", {"M-Fresh Air"}).resolve("OAD", {})["registry_status"], "blocked")
        self.assertTrue(TemplateRegistry(self.data, "M", {"M-Outside Air"}).resolve("OAD", {})["template_verified"])

    def test_proposed_and_unknown_names_block(self):
        resolver = TemplateRegistry(self.data, "M")
        self.assertEqual(resolver.resolve("NEW", {})["registry_status"], "blocked")
        self.assertEqual(resolver.resolve("EX-RP", {})["registry_status"], "blocked")
        self.assertEqual(resolver.resolve("OAD", {"system_type": "M-Typo"})["registry_status"], "blocked")

    def test_duplicate_registry_name_rejected(self):
        self.data["systems"].append(self.data["systems"][0])
        with self.assertRaises(ValueError):
            TemplateRegistry(self.data, "P")

    def test_registry_uncoded_category_is_ignored_as_alias(self):
        self.data["systems"].append(system("Other", None, "P"))
        self.assertEqual(TemplateRegistry(self.data, "M").resolve("OAD", {})["system_type"], "M-Outside Air")

    def test_cli_reports_blocked_and_protects_inputs(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            registry, profile, output = folder / "registry.json", folder / "profile.json", folder / "out.json"
            registry.write_text(json.dumps(self.data), encoding="utf-8")
            profile.write_text(json.dumps({"discipline": "WD", "aliases": {"SP": {}}}), encoding="utf-8")
            before = profile.read_bytes()
            self.assertEqual(main(["--registry", str(registry), "--profile", str(profile), "--scope", "WD", "--out", str(output)]), 1)
            self.assertEqual(profile.read_bytes(), before)
            self.assertEqual(json.loads(output.read_text())["blocked_count"], 1)
            with self.assertRaises(ValueError):
                main(["--registry", str(registry), "--profile", str(profile), "--scope", "WD", "--out", str(profile)])

    def test_ocr_report_cannot_replace_input(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        spec = importlib.util.spec_from_file_location("pdf_to_cad", SCRIPTS / "pdf_to_cad.py")
        engine = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(engine)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            registry = root / "template-resolution.json"
            registry.write_text(json.dumps(self.data), encoding="utf-8")
            profile = root / "profile.json"
            profile.write_text("{}", encoding="utf-8")
            args = SimpleNamespace(template_registry=registry, profile=profile, out_dir=root,
                                   discipline_scope="P", template_snapshot=None)
            before = registry.read_bytes()
            fixture = {"_path": str(profile), "discipline": "WD", "aliases": {"SP": {}}}
            with patch.object(engine, "load_profile", return_value=fixture):
                with self.assertRaisesRegex(ValueError, "differ from every input"):
                    engine.cmd_ocr(args)
            self.assertEqual(registry.read_bytes(), before)

    def test_snapshot_formats(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp) / "template.tsv"
            p.write_text("N\t123\tnoise\nS\t1\tPipingSystemType\tF-Sprinkler\tFP\n", encoding="utf-8")
            self.assertEqual(template_system_names(p), {"F-Sprinkler"})
            p = Path(temp) / "template.json"
            p.write_text('["M-Outside Air"]', encoding="utf-8")
            self.assertEqual(template_system_names(p), {"M-Outside Air"})
            p.write_text('{}', encoding="utf-8")
            with self.assertRaises(ValueError):
                template_system_names(p)

    def test_actual_map_label_optional_registry(self):
        spec = importlib.util.spec_from_file_location("pdf_to_cad", SCRIPTS / "pdf_to_cad.py")
        engine = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(engine)
        profile = {"discipline": "WD", "aliases": {"FD": {"code": "FD", "system_type": None}},
                   "label_rules": [{"name": "wd-drain", "pattern": r"\b(FD)\s*(\d{2,3})", "size": "DN{1}"}]}
        legacy = engine.map_label("FD50", profile)
        self.assertEqual(legacy, {"alias": "FD", "code": "FD", "system_type": None, "size": "DN50", "rule": "wd-drain"})
        resolved = engine.map_label("FD50", profile, TemplateRegistry(self.data, "P"))
        self.assertEqual(resolved["size"], "DN50")
        self.assertEqual(resolved["registry_status"], "accessory")

    def test_acmv_tag_separator_keeps_size(self):
        spec = importlib.util.spec_from_file_location("pdf_to_cad", SCRIPTS / "pdf_to_cad.py")
        engine = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(engine)
        profile = json.loads((SCRIPTS.parent / "profiles" / "acmv.json").read_text(encoding="utf-8"))
        for text in ("RAD-300X200", "RAD- 300×200 (EI )", "RAD – 300x200"):
            self.assertEqual(engine.map_label(text, profile)["size"], "300x200")
        self.assertEqual(engine.map_label("FCU-3F-01", profile), {})


if __name__ == "__main__":
    unittest.main()
