"""Kiểm tích hợp lập kế hoạch, nguồn đầu vào và phụ thuộc trước khi gọi Revit."""
import contextlib
import copy
import io
import hashlib
import json
import os
import tempfile
import unittest
from unittest.mock import Mock

import lap_ke_hoach as lap
import lap_tang
import mau_thu
import kiem
from chay_ke_hoach import BoChay, TuChoi, bam, main as chay


class IntegrationChecks(unittest.TestCase):
    def plan(self, ts=None, cao=True):
        tl = mau_thu.can()
        return lap.lap(tl, ts or copy.deepcopy(mau_thu.THONG_SO), mau_thu.cao_do(tl) if cao else None)

    def test_routes_have_current_command_and_material(self):
        routes = [b for b in self.plan()["buoc"] if b["chi_tiet"] == "ong_tuyen"]
        self.assertTrue(routes)
        for b in routes:
            self.assertEqual("drainage.route_build", b["lenh"]["op"])
            self.assertTrue(b["co_lenh"])
            self.assertIn(b["tham_so"]["material"], ("PP", "uPVC"))

    def mapped(self):
        tl = mau_thu.can()
        ts = copy.deepcopy(mau_thu.THONG_SO)
        raw = ts.pop("phep_doi")
        frame = next(e for e in tl["edges"] if e["type"] == "doi_ve_goc")
        ts["link_check"] = dict(
            id="10.12", ok=True, document="CAN UAT", view_id=42, can=tl["key"], khop=True,
            link=dict(id=99, path="D:/CAD/A.dwg", dung_duoc=True, transform=raw), so_diem=4, lech_lon_nhat_mm=0.1,
            khung_trung_model=dict(id=frame["from"], bo_mon="THOAT", doi=frame["doi"]),
            top_ra_revit=dict(raw, goc_mm=[5300.0, 6000.0]))
        return ts

    def test_top_transform_applies_rotated_shift_exactly_once(self):
        k = lap.KeHoach(mau_thu.can(), self.mapped())
        self.assertEqual([5300, 6000], k.rv((0, 0)))
        self.assertEqual([5000, 7000], k.rv((1000, 300)))
        self.assertEqual(self.model().rv((1850, 900)), k.rv((1850, 900)))

    def test_link_evidence_fails_closed(self):
        for delta in ({"khop": False}, {"ok": False}, {"id": "10.10"}, {"can": {}},
                      {"lech_lon_nhat_mm": 1.01}, {"lech_lon_nhat_mm": float("nan")},
                      {"top_ra_revit": None}, {"top_ra_revit": mau_thu.THONG_SO["phep_doi"]},
                      {"khung_trung_model": {}}, {"view_id": None}, {"link": None}):
            ts = self.mapped()
            ts["link_check"].update(delta)
            with self.subTest(delta=delta), self.assertRaises(lap.TuChoi):
                self.plan(ts)
        with self.assertRaises(lap.TuChoi):
            self.plan(dict(self.mapped(), phep_doi=mau_thu.THONG_SO["phep_doi"]))

    def graph(self):
        tl = mau_thu.can()
        tl["nguon_da_doi"] = False
        tl["nodes"].append(dict(id="src", type="tep_nguon", vai="ban-ve", ten="A.dwg", sha256="a" * 64))
        return tl

    def disk_graph(self, folder):
        """Hai bộ tệp tạm có cùng nội dung, bản link được phép đổi tên DWG."""
        graph, ts = self.graph(), self.mapped()
        dirs = [os.path.join(folder, name) for name in ("source", "link")]
        for directory in dirs:
            os.makedirs(os.path.join(directory, "Xref"))
        for directory, name in zip(dirs, ("A.dwg", "Copy.dwg")):
            with open(os.path.join(directory, name), "wb") as f:
                f.write(b"drawing")
            with open(os.path.join(directory, "Xref", "KT.dwg"), "wb") as f:
                f.write(b"background")
        graph["nguon"] = {"duong_dan": os.path.join(dirs[0], "A.dwg")}
        graph["nodes"][-1]["sha256"] = hashlib.sha256(b"drawing").hexdigest()
        graph["nodes"].append(dict(id="background", type="tep_nguon", vai="nen", ten="KT.dwg",
                                   sha256=hashlib.sha256(b"background").hexdigest()))
        ts["link_check"]["link"]["path"] = os.path.join(dirs[1], "Copy.dwg")
        return graph, ts

    def test_runner_rechecks_pinned_map_before_dispatch(self):
        ts = self.mapped()
        ts["cad_store"] = "C:/UAT/store"
        kh = lap.lap(self.graph(), ts)
        receipt = ts["link_check"]
        for delta in ({}, {"khop": False}, {"document": "other"}, {"view_id": 43},
                      {"top_ra_revit": dict(receipt["top_ra_revit"], goc_mm=[0, 0])},
                      {"link": dict(receipt["link"], path="D:/CAD/B.dwg")},
                      {"link": dict(receipt["link"], id=123)}):
            with self.subTest(delta=delta), tempfile.TemporaryDirectory() as tmp:
                graph, live_ts = self.disk_graph(tmp)
                live_ts["cad_store"] = ts["cad_store"]
                kh = lap.lap(graph, live_ts)
                receipt = live_ts["link_check"]
                transport = Mock()
                transport.call.side_effect = [dict(ok=True, document="CAN UAT", path="C:/UAT/x.rvt",
                                                   view_info={"id": 42}), dict(ok=True, data=graph),
                                              dict(receipt, **delta)]
                run = BoChay(kh, transport, tmp, doc="CAN UAT", duong="C:/UAT/x.rvt",
                             chi=["DOC-03"], noi=lambda _: None)
                if delta:
                    with self.assertRaises(TuChoi):
                        run.mo_cua()
                else:
                    run.mo_cua()
                self.assertEqual(3, transport.call.call_count)
                mod, op, args = transport.call.call_args.args
                self.assertEqual(("cad_reader", "link_check"), (mod, op))
                self.assertEqual(("CAN UAT", "C:/UAT/x.rvt", 42, 99, ts["cad_store"]),
                                 tuple(args[k] for k in ("expect_document", "expect_path", "expect_view_id",
                                                         "link_id", "store")))
                self.assertTrue(os.path.isfile(run.nhat_ky))

    def test_disk_source_or_link_change_stops_before_map_dispatch(self):
        for location in ("source/A.dwg", "source/Xref/KT.dwg", "link/Copy.dwg", "link/Xref/KT.dwg"):
            with self.subTest(location=location), tempfile.TemporaryDirectory() as tmp:
                graph, ts = self.disk_graph(tmp)
                kh = lap.lap(graph, ts)
                with open(os.path.join(tmp, *location.split("/")), "wb") as f:
                    f.write(b"changed on disk")
                transport = Mock()
                transport.call.side_effect = [dict(ok=True, document="CAN UAT", path="C:/UAT/x.rvt",
                                                   view_info={"id": 42}), dict(ok=True, data=graph)]
                run = BoChay(kh, transport, tmp, doc="CAN UAT", duong="C:/UAT/x.rvt", chi=["DOC-03"])
                with self.assertRaises(TuChoi):
                    run.mo_cua()
                self.assertEqual(2, transport.call.call_count)

    def test_disk_background_missing_ambiguous_or_unsafe_stops_before_map(self):
        for problem in ("missing", "ambiguous", "../KT.dwg", r"..\KT.dwg", "C:KT.dwg", "folder/KT.dwg"):
            with self.subTest(problem=problem), tempfile.TemporaryDirectory() as tmp:
                graph, ts = self.disk_graph(tmp)
                if problem == "missing":
                    os.unlink(os.path.join(tmp, "source", "Xref", "KT.dwg"))
                elif problem == "ambiguous":
                    with open(os.path.join(tmp, "source", "KT.dwg"), "wb") as f:
                        f.write(b"background")
                else:
                    graph["nodes"][-1]["ten"] = problem
                kh = lap.lap(graph, ts)
                transport = Mock()
                transport.call.side_effect = [dict(ok=True, document="CAN UAT", path="C:/UAT/x.rvt",
                                                   view_info={"id": 42}), dict(ok=True, data=graph)]
                run = BoChay(kh, transport, tmp, doc="CAN UAT", duong="C:/UAT/x.rvt", chi=["DOC-03"])
                with self.assertRaises(TuChoi):
                    run.mo_cua()
                self.assertEqual(2, transport.call.call_count)

    def test_background_change_during_map_stops_before_next_operation(self):
        with tempfile.TemporaryDirectory() as tmp:
            graph, ts = self.disk_graph(tmp)
            kh = lap.lap(graph, ts)
            def reply(module, op, args):
                if op == "status":
                    return dict(ok=True, document="CAN UAT", path="C:/UAT/x.rvt", view_info={"id": 42})
                if op == "load":
                    return dict(ok=True, data=graph)
                self.assertEqual("link_check", op)
                with open(os.path.join(tmp, "link", "Xref", "KT.dwg"), "wb") as f:
                    f.write(b"changed during mapping")
                return ts["link_check"]
            transport = Mock()
            transport.call.side_effect = reply
            run = BoChay(kh, transport, tmp, doc="CAN UAT", duong="C:/UAT/x.rvt", chi=["DOC-03"])
            with self.assertRaises(TuChoi):
                run.mo_cua()
            self.assertEqual(3, transport.call.call_count)

    def test_background_can_be_beside_dwg_or_in_one_child_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            graph, ts = self.disk_graph(tmp)
            os.rename(os.path.join(tmp, "source", "Xref", "KT.dwg"), os.path.join(tmp, "source", "KT.dwg"))
            os.rename(os.path.join(tmp, "link", "Xref"), os.path.join(tmp, "link", "Architecture"))
            transport = Mock()
            transport.call.side_effect = [dict(ok=True, document="CAN UAT", path="C:/UAT/x.rvt",
                                               view_info={"id": 42}), dict(ok=True, data=graph), ts["link_check"]]
            run = BoChay(lap.lap(graph, ts), transport, tmp, doc="CAN UAT", duong="C:/UAT/x.rvt", chi=["DOC-03"])
            run.mo_cua()
            self.assertEqual(3, transport.call.call_count)

    def test_source_change_stops_before_link_check(self):
        kh = lap.lap(self.graph(), self.mapped())
        changed = self.graph()
        changed["nodes"][-1]["sha256"] = "b" * 64
        for graph in (changed, dict(self.graph(), khoa_doc="different"), dict(self.graph(), nguon_da_doi=True),
                      dict(self.graph(), key={}), None):
            with tempfile.TemporaryDirectory() as tmp:
                transport = Mock()
                transport.call.side_effect = [dict(ok=True, document="CAN UAT", path="C:/UAT/x.rvt",
                                                   view_info={"id": 42}), dict(ok=True, data=graph)]
                run = BoChay(kh, transport, tmp, doc="CAN UAT", duong="C:/UAT/x.rvt", chi=["DOC-03"])
                with self.assertRaises(TuChoi):
                    run.mo_cua()
                self.assertEqual(("cad_reader", "load"), transport.call.call_args.args[:2])
                self.assertTrue(transport.call.call_args.args[2]["full"])

    def test_route_missing_nested_coordinates_is_explicit(self):
        ts = copy.deepcopy(mau_thu.THONG_SO)
        ts.pop("phep_doi", None)
        routes = [b for b in self.plan(ts, cao=False)["buoc"] if b["chi_tiet"] == "ong_tuyen"]
        for b in routes:
            missing = {t["truong"] for t in b["thieu"]}
            self.assertIn("points[0].x_mm", missing)
            self.assertIn("points[0].y_mm", missing)
            self.assertIn("points[0].z_mm", missing)
            self.assertEqual("thieu_du_lieu", b["trang_thai"])

    def test_fixture_route_joint_is_explicit_and_blocks_full_build(self):
        kh = self.plan()
        joints = [b for b in kh["buoc"] if b["chi_tiet"] == "noi_dau_thiet_bi"]
        self.assertTrue(joints)
        for b in joints:
            self.assertEqual("chua_co_lenh", b["trang_thai"])
            self.assertIn(b["ong"] + ".ONG", b["phu_thuoc"])
            self.assertEqual(2, len(b["phu_thuoc"]))
        self.assertFalse(kh["dung_duoc"])

    def test_network_check_waits_for_entire_wp_build(self):
        kh = self.plan()
        check = next(b for b in kh["buoc"] if b["id"] == "KIEM-01")
        expected = {b["id"] for b in kh["buoc"] if b["vai"] == "WP" and b["chang"] == "W5"}
        self.assertEqual(expected, set(check["phu_thuoc"]))

    def test_clearance_export_describes_controlling_geometry(self):
        cd = self.plan()["cao_do_giai"]
        self.assertFalse(cd["khoang_day_du"])
        self.assertTrue(cd["chi_tiet_khoang"])
        self.assertEqual("mep_hop_truc", cd["sau_nhat"]["WP"]["loai"])
        self.assertAlmostEqual(451.6, cd["khoang_tran_can"]["WP"])

    def test_fp_catalog_is_loaded_without_claiming_apartment_build(self):
        self.assertIn("fp.connect_heads", lap.doc_lenh())
        fp = next(b for b in self.plan()["bang_thieu"] if b["chi_tiet"] == "chua_chay")
        self.assertFalse(fp["mo"])

    def model(self):
        tl = mau_thu.can()
        return lap.KeHoach(tl, copy.deepcopy(mau_thu.THONG_SO), mau_thu.cao_do(tl))

    def checked(self, k, ma, text=""):
        k.kiem.clear()
        kiem.kiem_het(k)
        return [v for v in k.kiem if v["ma"] == ma and v["muc"] == "loi" and text in v["chu"]]

    def test_size_validator_rejects_branch_larger_than_main(self):
        k = self.model()
        branch = next(o for o in k.ong if o.ten == "WP-1")
        k.co[branch.doan[-1].id]["od"] = 110
        self.assertTrue(self.checked(k, "K04", "WP-1"))

    def test_crossing_validator_rejects_insufficient_separation(self):
        k = self.model()
        k.giai["giao_cat"][0]["chenh"] = k.giai["giao_cat"][0]["can"] - 1
        self.assertTrue(self.checked(k, "K06"))

    def test_two_close_bends_are_rejected(self):
        k = self.model()
        o = next(o for o in k.ong if o.ten == "WP-0")
        o.doan[1].b = o.doan[2].a = (610, 3000)
        self.assertTrue(self.checked(k, "K10", "hai lơi"))

    def test_trap_clearance_is_rejected_below_inlet_bound(self):
        k = self.model()
        k.cao["mat_tren_tran_z"] = k.c0 - k.bay["P1"] + 0.1
        self.assertTrue(self.checked(k, "K07", "phễu P1"))

    def test_slope_validator_checks_points_independently(self):
        k = self.model()
        b = next(b for b in k.buoc if b["id"] == "WP-0.ONG")
        b["diem"][0]["cao_hon_truc"] += 5
        self.assertTrue(self.checked(k, "K09", "WP-0"))

    def test_drainage_same_lane_is_error(self):
        k = self.model()
        a = next(o for o in k.ong if o.ten == "WP-0").doan[0]
        b = next(o for o in k.ong if o.ten == "SP-0").doan[0]
        b.a, b.b = a.a, a.b
        self.assertTrue(self.checked(k, "K05", "hai ống thoát"))

    def test_vent_junction_groups_three_pipes_once(self):
        k = self.plan()
        te = [b for b in k["buoc"] if b["chi_tiet"] == "vent_te"]
        self.assertEqual(1, len(te))
        self.assertEqual(3, len(te[0]["phu_thuoc"]))
        self.assertEqual(1, len(te[0]["buoc_gop"]))

    def write(self, folder, name, value):
        p = os.path.join(folder, name)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(value, f)
        return p

    def test_single_cli_pins_all_inputs_and_runner_rejects_stale_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            tl = mau_thu.can()
            can = self.write(tmp, "can.json", tl)
            ts = self.write(tmp, "ts.json", mau_thu.THONG_SO)
            cd = self.write(tmp, "cd.json", mau_thu.cao_do(tl))
            ke = self.write(tmp, "ke.json", dict(tl, key=dict(tl["key"], can="CAN-KE")))
            out = os.path.join(tmp, "kh.json")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(0, lap.main(["--can", can, "--thong-so", ts, "--cao-do", cd, "--can-ke", ke, "--ra", out]))
            with open(out, encoding="utf-8") as f:
                kh = json.load(f)
            self.assertEqual({can, ts, cd, ke}, {v["duong"] for v in kh["nguon_tep"]})
            self.assertEqual(bam(kh), kh["ma_bam"])
            for v in kh["nguon_tep"]:
                self.assertRegex(v["sha256"], "^[0-9a-f]{64}$")
            with open(ke, "a", encoding="utf-8") as f:
                f.write(" ")
            class NoNetwork:
                def call(self, *args, **kwargs):
                    raise AssertionError("không được gọi dịch vụ khi nguồn đã cũ")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = chay(["--ke-hoach", out, "--log", os.path.join(tmp, "log"), "--expect-doc", "CAN UAT", "--expect-path", "C:/UAT/can.rvt"], cua=NoNetwork(), so_ben=os.path.join(tmp, "so"))
            self.assertEqual(2, code)
            self.assertIn("đã đổi", output.getvalue())

    def test_floor_cli_pins_inputs_from_other_apartments(self):
        with tempfile.TemporaryDirectory() as tmp:
            tl = mau_thu.can()
            other = copy.deepcopy(tl)
            other["key"]["can"] = "CAN-KE"
            files = [self.write(tmp, name, value) for name, value in (("a.json", tl), ("b.json", other), ("ts.json", mau_thu.THONG_SO))]
            manifest = self.write(tmp, "tang.json", {"can": [{"can": name, "thong_so": "ts.json"} for name in ("a.json", "b.json")]})
            out = os.path.join(tmp, "out")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(0, lap_tang.main(["--tang", manifest, "--ra", out]))
            plans = os.listdir(out)
            self.assertEqual(2, len(plans))
            for name in plans:
                with open(os.path.join(out, name), encoding="utf-8") as f:
                    kh = json.load(f)
                self.assertEqual(set(files + [manifest]), {v["duong"] for v in kh["nguon_tep"]})
                self.assertEqual(bam(kh), kh["ma_bam"])


if __name__ == "__main__":
    unittest.main()
