"""Kiểm W1/W2/W5 bằng căn tổng hợp, không gọi Revit hoặc dịch vụ."""
import copy
import math
import random
import unittest

import cao_do
import kiem
import luat
from lap_ke_hoach import KeHoach
from mau_thu import can, THONG_SO


class GeometryChecks(unittest.TestCase):
    def plan(self, tl=None):
        return KeHoach(tl or can(), copy.deepcopy(THONG_SO))

    def test_clearance_includes_slanted_cross_section(self):
        k = self.plan()
        entries = [v for v in k.giai["chi_tiet_khoang"] if v["loai"] == "mep_hop_truc"]
        self.assertTrue(entries)
        for v in entries:
            o = next(o for o in k.m.ong if o.ten == v["ong"])
            t = o.cuoi_nut["xy"]
            u = cao_do.huong(o.diem[-2], o.diem[-1])
            start = (t[0] - u[0] * k.l_truc, t[1] - u[1] * k.l_truc)
            d, _ = o.tim(start)
            run = k.l_truc - math.dist(t, v["p"])
            expected = k.giai["z"](d, start) - run - k.od[d.id] / math.sqrt(2)
            self.assertAlmostEqual(v["day"], expected, places=7)
            self.assertGreaterEqual(k.giai["khoang_can"][v["he"]] + 0.05, luat.HO_TRAN - expected)

    def test_trap_inlet_is_included_and_body_still_unknown(self):
        k = self.plan()
        traps = [v for v in k.giai["chi_tiet_khoang"] if v["loai"] == "cong_vao_bay"]
        self.assertTrue(traps)
        self.assertFalse(k.giai["khoang_day_du"])
        for v in traps:
            self.assertGreaterEqual(k.giai["khoang_can"][v["he"]] + 0.05, v["can_mm"])

    def test_clearance_update_is_idempotent(self):
        k = self.plan()
        expected = copy.deepcopy(k.giai["chi_tiet_khoang"])
        cao_do.cap_nhat_khoang(k, k.giai)
        self.assertEqual(expected, k.giai["chi_tiet_khoang"])

    def test_vent_survives_coordinate_rounding(self):
        k = self.plan()
        randomizer = random.Random(87123)
        for n, d, _ in k.m.diem_trich():
            drain = k.giai["z"](d, cao_do.cat(d, n["xy"]))
            for _ in range(1000):
                soffit = randomizer.uniform(-20000, 100000)
                drop = round(soffit + k.giai["z_vp"], 1) - round(soffit + drain, 1)
                self.assertGreaterEqual(drop, luat.NGUONG_VENT)
                self.assertGreaterEqual(drop, luat.NGUONG_VENT + cao_do.DU_VENT - 0.11)

    def test_fittings_overlap_blocks_without_moving_design(self):
        tl = can()
        toilet = next(n for n in tl["nodes"] if n.get("cua") == "bon_cau")
        vent = next(n for n in tl["nodes"] if n.get("loai") == "thong_hoi" and n.get("xy") == [0.0, 2500.0])
        # Tổng hợp khoảng 200 mm từ nhánh đứng tới tê, tương đương 75,7 mm sau bù Y.
        toilet["xy"] = [0.0, 2700.0]
        before = copy.deepcopy(tl)
        k = self.plan(tl)
        errors = [v for v in k.kiem if v["ma"] == "K10" and v["muc"] == "loi" and v.get("thieu_mm")]
        self.assertTrue(any(74 < v["thieu_mm"] < 75 for v in errors), errors)
        self.assertEqual(tl, before)

    def test_fittings_with_room_have_no_overlap(self):
        k = self.plan()
        self.assertFalse([v for v in k.kiem if v["ma"] == "K10" and v["muc"] == "loi" and v.get("thieu_mm")])

    def test_unknown_legs_are_explicit(self):
        k = self.plan()
        self.assertTrue([v for v in k.kiem if v["ma"] == "K10" and v["muc"] == "cho"])


if __name__ == "__main__":
    unittest.main()
