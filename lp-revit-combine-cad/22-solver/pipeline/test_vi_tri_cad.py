"""Kiểm nhận dạng điểm, nguồn và phép dời bằng dữ liệu độc lập."""
import copy
import unittest

from vi_tri_cad import bo_sung_vi_tri, doi_chieu_vi_tri


class PositionTests(unittest.TestCase):
    def setUp(self):
        self.files = [dict(vai="ban-ve", ten="unit.dwg", sha256="a" * 64, byte=123),
                      dict(vai="nen", ten="arch.dwg", sha256="b" * 64, byte=456)]
        self.graph = dict(schema="lp-spec-qltk/mat-bang", schema_version="1.0.0",
                          key={"du_an": "demo", "tang": 2, "can": "A"},
                          nodes=[dict(id="a", type="khung", bo_mon="ACMV", bb=[0, 100, 100, 200]),
                                 dict(id="f", type="khung", bo_mon="FP", bb=[100, 100, 200, 200])]
                          + [dict(id="s" + str(i), type="tep_nguon", **f) for i, f in enumerate(self.files)],
                          edges=[dict(type="doi_ve_goc", **{"from": "a"}, doi=[0, -100]),
                                 dict(type="doi_ve_goc", **{"from": "f"}, doi=[-100, -100])])

    def entity(self, handle="h", kind="CIRCLE", layer="F-N-FITTING-25", name="F-PENDANT SPRINKLER EXPOSED", box=None, **more):
        return dict(id=handle + kind, chen=[handle] if handle else [], khoi=[name] if name else [],
                    t=kind, lop=layer, bb=box or [110, 120, 130, 140], p=[[110, 120], [130, 140]], **more)

    def run_data(self, entities):
        return bo_sung_vi_tri(dict(files=self.files, entities=entities), self.graph)

    def test_circle_point_shift_and_source_are_preserved(self):
        before = copy.deepcopy(self.graph)
        out = self.run_data([self.entity(), self.entity(kind="HATCH")])
        pts = [n for n in out["nodes"] if n.get("loai") == "dau_phun"]
        self.assertEqual(len(pts), 1)
        self.assertEqual(pts[0]["xy"], [20, 30])
        self.assertEqual(pts[0]["cach_lay_diem"], "tam_vong_tron")
        self.assertEqual(pts[0]["nguon_tep"][1]["sha256"], "b" * 64)
        self.assertIsNone(pts[0]["z"])
        self.assertFalse(pts[0]["duoc_dung"])
        self.assertEqual(self.graph, before)

    def test_source_change_refuses(self):
        changed = copy.deepcopy(self.files)
        changed[1]["sha256"] = "c" * 64
        with self.assertRaisesRegex(ValueError, "source_mismatch"):
            bo_sung_vi_tri(dict(files=changed, entities=[]), self.graph)

    def test_text_marker_access_panel_and_foreign_frame_excluded(self):
        entities = [self.entity(kind="TEXT", chu="FCU-1"),
                    self.entity(name="DIEM-GOC-REVIT", layer="DIEM-GOC-REVIT"),
                    self.entity(name="AP", layer="MEP-M-GENERAL-25DA"),
                    self.entity(box=[110, 20, 130, 40])]
        self.assertEqual(self.run_data(entities)["vi_tri_cad"]["them"], [])

    def test_door_grille_and_standalone_closed_grille(self):
        es = [self.entity(handle="door", kind="LWPOLYLINE", name="M-DOOR-GRILLE", layer="MEP-M-GRILLES-50", box=[10, 110, 30, 130]),
              self.entity(handle="", kind="LWPOLYLINE", name="", layer="MEP-M-GRILLES-50", box=[40, 110, 50, 130], kin=True)]
        ps = [n for n in self.run_data(es)["nodes"] if n.get("loai") == "mieng_gio"]
        self.assertEqual({n["vi_tri_lap"] for n in ps}, {"cua", "chua_xac_nhan"})

    def test_idempotent_and_two_heads_do_not_merge(self):
        raw = dict(files=self.files, entities=[self.entity("h1"), self.entity("h2", box=[140, 140, 160, 160])])
        first = bo_sung_vi_tri(raw, self.graph)
        second = bo_sung_vi_tri(raw, first)
        self.assertEqual(first["nodes"], second["nodes"])
        self.assertEqual(first["edges"], second["edges"])
        self.assertEqual(len(first["vi_tri_cad"]["them"]), 2)
        self.assertEqual(first["vi_tri_cad"]["them"], second["vi_tri_cad"]["them"])
        self.assertEqual(second["vi_tri_cad"]["them_luot_nay"], [])
        self.assertEqual(len(second["vi_tri_cad"]["doi_chieu"]["giu"]), 2)
        self.assertTrue(second["vi_tri_cad"]["doi_chieu"]["ghep_duoc"])

    def test_coordinate_change_retains_history_and_is_flagged(self):
        first = self.run_data([self.entity()])
        moved = self.entity(box=[120, 120, 140, 140])
        second = bo_sung_vi_tri(dict(files=self.files, entities=[moved]), first)
        diff = second["vi_tri_cad"]["doi_chieu"]
        self.assertEqual(len(diff["can_kiem_doi"]), 1)
        self.assertIn("xy", diff["can_kiem_doi"][0]["truong_doi"])
        self.assertNotEqual(first["vi_tri_cad"]["them"], second["vi_tri_cad"]["them"])
        self.assertTrue(set(first["vi_tri_cad"]["them"]) <= {n["id"] for n in second["nodes"]})
        third = bo_sung_vi_tri(dict(files=self.files, entities=[moved]), second)
        self.assertEqual(second["nodes"], third["nodes"])
        self.assertEqual(second["vi_tri_cad"]["them"], third["vi_tri_cad"]["them"])
        self.assertEqual(len(third["vi_tri_cad"]["doi_chieu"]["giu"]), 1)

    def test_changed_sha_matches_stable_handle_and_requires_review(self):
        first = self.run_data([self.entity()])
        changed_graph = copy.deepcopy(first)
        changed_files = copy.deepcopy(self.files)
        changed_files[0]["sha256"] = "c" * 64
        next(n for n in changed_graph["nodes"] if n.get("id") == "s0")["sha256"] = "c" * 64
        second = bo_sung_vi_tri(dict(files=changed_files, entities=[self.entity()]), changed_graph)
        diff = doi_chieu_vi_tri(first, second)
        self.assertEqual(len(diff["can_kiem_doi"]), 1)
        self.assertEqual(diff["can_kiem_doi"][0]["truong_doi"], ["nguon_tep"])
        self.assertNotEqual(first["vi_tri_cad"]["them"], second["vi_tri_cad"]["them"])

    def test_missing_symbol_is_reported_without_deletion(self):
        first = self.run_data([self.entity()])
        second = bo_sung_vi_tri(dict(files=self.files, entities=[]), first)
        self.assertEqual(second["nodes"], first["nodes"])
        self.assertEqual(second["vi_tri_cad"]["them"], [])
        self.assertEqual(len(second["vi_tri_cad"]["doi_chieu"]["khong_con_trong_nguon"]), 1)

    def test_legacy_empty_metadata_recovers_candidates(self):
        first = self.run_data([self.entity()])
        first["vi_tri_cad"] = {"version": "1.0.0", "them": []}
        second = bo_sung_vi_tri(dict(files=self.files, entities=[self.entity()]), first)
        self.assertEqual(len(second["vi_tri_cad"]["them"]), 1)
        self.assertEqual(len(second["vi_tri_cad"]["doi_chieu"]["giu"]), 1)

    def test_duplicate_stable_key_blocks_automatic_match(self):
        first = self.run_data([self.entity()])
        ambiguous = copy.deepcopy(first)
        dup = copy.deepcopy(next(n for n in ambiguous["nodes"] if n.get("loai") == "dau_phun"))
        dup["id"] += "-duplicate"
        ambiguous["nodes"].append(dup)
        ambiguous["vi_tri_cad"]["hien_hanh"].append(dup["id"])
        diff = doi_chieu_vi_tri(first, ambiguous)
        self.assertFalse(diff["ghep_duoc"])
        self.assertEqual(len(diff["mo_ho"]), 1)
        self.assertEqual(diff["giu"], [])

    def test_fcu_geometry_uses_body_centre(self):
        es = [self.entity("body", kind=k, name="*U77", layer="MEP-M-GENERAL-50", box=[10, 110, 30, 130])
              for k in ["LWPOLYLINE", "LWPOLYLINE", "CIRCLE", "CIRCLE"]]
        es.append(self.entity("label", kind="TEXT", name="M-EQUIP_NAME", layer="MEP-M-TXT-25", box=[40, 140, 60, 160], chu="FCU-1"))
        n = next(n for n in self.run_data(es)["nodes"] if n.get("loai") == "fcu")
        self.assertEqual(n["xy"], [20, 20])
        self.assertEqual(n["nhan_gan"], "FCU-1")


if __name__ == "__main__":
    unittest.main()
