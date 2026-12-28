"""Kiểm quy tắc phân loại đầu phun bằng dữ liệu tự tạo, không cần Revit hay dữ liệu dự án."""
import importlib.util
import math
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "fp_sprinkler_rules.py"
SPEC = importlib.util.spec_from_file_location("fp_sprinkler_rules", SCRIPT)
rules = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rules)


def hit(delta, system="SEAD 1", duct=1, **values):
    return {"delta_z_mm": delta, "system": system, "duct_id": duct, **values}


class RulesTests(unittest.TestCase):
    def test_vector_first_and_labels(self):
        for z, expected in [(-1, "up"), (1, "down"), (0, "horizontal"), (.5, "inclined")]:
            result = rules.classify_direction({"valid": True, "shape": "round", "basis_z": z}, {"family": "hướng lên"})
            self.assertEqual(expected, result["value"])
            self.assertEqual(expected != "up", result["conflict"])
        self.assertEqual("down", rules.classify_direction({"valid": True, "shape": "rectangular", "basis_z": -1}, {"family": "hướng xuống"})["value"])
        self.assertEqual("unknown", rules.classify_direction({"valid": True, "shape": "round", "basis_z": math.nan})["value"])
        self.assertEqual("unknown", rules.classify_direction(labels={"family": "not the upright"})["value"])
        self.assertEqual("unknown", rules.classify_direction(labels={"family": "not an upright"})["value"])
        self.assertEqual("unknown", rules.classify_direction(labels={"family": "not a pendant"})["value"])

    def test_smoke_aliases_and_negation(self):
        for name in ["SEA", "SEA-01", "L2_SEAD_001", "SE12", "SED", "Smoke Exhaust", "hút khói"]:
            self.assertIs(True, rules.classify_smoke_system(name)["is_smoke"], name)
        for name in ["SEAT", "EAD", "FAD", "PAD", "not SEAD", "không phải SEA", "without smoke exhaust"]:
            self.assertIs(False, rules.classify_smoke_system(name)["is_smoke"], name)
        self.assertTrue(rules.classify_smoke_system("SEAD; not SEA")["conflict"])
        self.assertFalse(rules.classify_smoke_system("SEA", ("SEAD",))["is_smoke"])

    def test_beam_context_beats_shared_family(self):
        result = rules.classify_installation("Hướng lên dưới ống gió", {"plan_role": "beam"})
        self.assertEqual("beam", result["value"])
        self.assertEqual("general", rules.classify_installation("not under duct")["value"])
        self.assertEqual("general", rules.classify_installation("không dưới ống gió")["value"])
        result = rules.classify_installation("Hướng lên dưới ống gió", {"workset": "ĐẦU PHUN DƯỚI DẦM"})
        self.assertEqual("beam", result["value"])

    def test_true_geometry_and_ambiguity(self):
        self.assertEqual("under", rules.classify_geometry([hit(50)])["relation"])
        self.assertEqual("above", rules.classify_geometry([hit(-50)])["relation"])
        cross = rules.classify_geometry([hit(-40), hit(360), hit(0)])
        self.assertEqual("intersects", cross["relation"])
        self.assertEqual(-40, cross["primary"]["delta_z_mm"])
        self.assertFalse(cross["confirmed_under_smoke"])
        self.assertTrue(rules.classify_geometry([hit(50), hit(50.05, duct=2)])["ambiguous"])
        self.assertFalse(rules.classify_geometry([hit(50), hit(150)])["ambiguous"])
        self.assertEqual("between", rules.classify_geometry([hit(50), hit(-25, duct=2)])["relation"])
        self.assertEqual("none", rules.classify_geometry([hit(500.2)])["relation"])
        self.assertEqual("intersects", rules.classify_geometry([hit(.05)])["relation"])
        self.assertTrue(rules.classify_geometry([hit(math.inf)])["errors"])
        self.assertFalse(rules.classify_geometry([hit(50), hit(math.inf)])["confirmed_under_smoke"])
        self.assertEqual("Dưới hệ chưa rõ", rules.classify_geometry([hit(50, "")])["label"])
        conflicting = [hit(10, "SEAD"), hit(10, "FAD")]
        first = rules.classify_geometry(conflicting)
        second = rules.classify_geometry(list(reversed(conflicting)))
        self.assertEqual(first, second)
        self.assertTrue(first["ambiguous"])
        self.assertFalse(first["confirmed_under_smoke"])

    def test_parameters_independent_and_source_required(self):
        actual = rules.classify_parameters({"k": 5.6, "temperature_c": 68}, {"k": 8, "temperature_c": 68, "source": "FP-000"})
        self.assertEqual("conflict", actual["k"]["status"])
        self.assertEqual("match", actual["temperature_c"]["status"])
        actual = rules.classify_parameters({}, {"k": 8, "temperature_c": 68})
        self.assertEqual("missing", actual["k"]["status"])
        self.assertEqual("missing", rules.classify_parameters({}, {"k": 8, "source": None})["k"]["status"])
        for source in ["   ", 123, False]:
            self.assertEqual("missing", rules.classify_parameters({}, {"k": 8, "source": source})["k"]["status"])

    def test_deep_candidates_cannot_override_near(self):
        base = {"id": 1, "family": "DƯỚI ỐNG GIÓ", "context": {"serving_level": "Hầm 1", "z_mm": -8000, "ceiling_z_mm": -4600}, "far_hits": [hit(1035, source_level="Hầm 1")]}
        self.assertIsNotNone(rules.classify_sprinkler(base)["far_candidate"])
        incomplete = rules.classify_sprinkler({**base, "far_hits": base["far_hits"] + [hit("bad")]})
        self.assertTrue(incomplete["far_candidate"]["ambiguous"])
        for change in [{"near_hits": [hit(-100)]}, {"near_hits": [hit(0)]}, {"family": "normal"}, {"far_hits": [hit(1035, source_level="Hầm 2")]}, {"far_hits": [hit(3400, source_level="Hầm 1")]}, {"context": {"serving_level": "Hầm 1", "z_mm": -8000, "ceiling_z_mm": -7000}}, {"context": {"serving_level": "Hầm 1"}}, {"near_hits": [hit("invalid")]}]:
            self.assertIsNone(rules.classify_sprinkler({**base, **change})["far_candidate"], change)

    def test_invalid_nested_data_names_field(self):
        for name in ["context", "connector", "model", "design"]:
            with self.assertRaisesRegex(ValueError, name):
                rules.classify_sprinkler({"id": 1, name: "invalid"})


if __name__ == "__main__":
    unittest.main()
