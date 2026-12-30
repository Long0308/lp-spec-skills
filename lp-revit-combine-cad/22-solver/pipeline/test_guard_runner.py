"""Kiểm cổng chạy bằng đường gửi giả, không gọi Revit hay TCP."""
import copy
import json
import os
import tempfile
import unittest

from chay_ke_hoach import BoChay, TuChoi, bam


class MayGia:
    def __init__(self):
        self.calls = []
        self.path = "C:/UAT/can.rvt"
        self.doc = "CAN UAT"
        self.error = None

    def call(self, mod, op, ts, allow_write=False):
        self.calls.append((op, ts.copy()))
        if op == "status":
            return dict(ok=True, document=self.doc, path=self.path, workshared=False)
        if op == "catalog":
            return dict(api="0.3.0", module=mod, ops=[dict(op="route_build", write=True, uat_pending=True, input_schema=dict(type="object", properties={}))])
        if self.error:
            return self.error
        return dict(ok=True, committed=not ts["dry_run"], dry_run=ts["dry_run"], transaction_group="RolledBack" if ts["dry_run"] else "Committed", created_ids_valid=not ts["dry_run"], created_ids=[123])

    def server_allows_write(self):
        return True


def ke_hoach():
    k = dict(schema="lp-revit-combine-cad/ke-hoach-dung", kiem=[], can_nguoi_chot=[], buoc=[dict(id="WP.ONG", thu_tu=1, co_lenh=True, lenh=dict(op="drainage.route_build", ghi=True), trang_thai="san_sang", phu_thuoc=[], thieu=[], tham_so={})])
    k["ma_bam"] = bam(k)
    return k


class GuardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fake = MayGia()
        self.kh = ke_hoach()

    def runner(self, ghi=True, log="one", kh=None, path=None, doc="CAN UAT"):
        r = BoChay(kh or self.kh, self.fake, os.path.join(self.tmp.name, log), ghi, doc, path or self.fake.path, noi=lambda _: None, so_ben=os.path.join(self.tmp.name, "durable"))
        self.addCleanup(r.dong)
        return r

    def run_one(self, r):
        r.mo_cua()
        try:
            return r.chay()
        finally:
            r.dong()

    def test_catalog_and_uat(self):
        self.run_one(self.runner())
        sent = next(ts for op, ts in self.fake.calls if op == "route_build")
        self.assertTrue(sent["uat_run"])
        self.assertEqual("CAN UAT", sent["expect_document"])
        self.assertEqual(self.fake.path, sent["expect_path"])

    def test_changed_log_never_resends(self):
        self.run_one(self.runner())
        self.run_one(self.runner(log="two"))
        self.assertEqual(1, sum(op == "route_build" for op, _ in self.fake.calls))

    def test_changed_plan_refused(self):
        self.run_one(self.runner())
        kh = copy.deepcopy(self.kh)
        kh["revision"] = 2
        kh["ma_bam"] = bam(kh)
        with self.assertRaises(TuChoi):
            self.runner(kh=kh, log="two").mo_cua()

    def test_replanned_import_ids_cannot_bypass_hash(self):
        self.run_one(self.runner())
        kh = copy.deepcopy(self.kh)
        kh["revision"] = 2
        kh["ma_bam"] = bam(kh)
        r = self.runner(kh=kh, log="two")
        r.id_san = {"WP.ONG": [123]}
        with self.assertRaises(TuChoi):
            r.mo_cua()
        self.assertEqual(1, sum(op == "route_build" for op, _ in self.fake.calls))

    def test_uncertain_error_cannot_resend(self):
        self.fake.error = dict(ok=False, transaction_group="Error", error=dict(code="readback_failed"))
        self.assertEqual("WP.ONG", self.run_one(self.runner())["dung_tai"])
        with self.assertRaises(TuChoi):
            self.runner(log="two").mo_cua()

    def test_confirmed_rollback_can_retry(self):
        self.fake.error = dict(ok=False, transaction_group="RolledBack", error=dict(code="readback_failed"))
        self.run_one(self.runner())
        self.fake.error = None
        self.assertIsNone(self.run_one(self.runner(log="two"))["dung_tai"])

    def test_lock_prevents_parallel_writer(self):
        self.runner().mo_cua()
        with self.assertRaises(TuChoi):
            self.runner(log="two").mo_cua()

    def test_dry_run_real_file_refused(self):
        self.fake.doc = "REAL MODEL"
        with self.assertRaises(TuChoi):
            self.runner(ghi=False, doc="REAL MODEL").mo_cua()
        self.assertFalse(any(op == "route_build" for op, _ in self.fake.calls))

    def test_dry_requires_pins(self):
        with self.assertRaises(TuChoi):
            self.runner(ghi=False, doc=None).mo_cua()
        self.assertEqual([], self.fake.calls)

    def test_resume_same_name_other_path_refused(self):
        first = self.runner()
        self.run_one(first)
        self.fake.path = "C:/elsewhere/can.rvt"
        second = self.runner(path=self.fake.path, log="one")
        second.mo_lai({})
        with self.assertRaises(TuChoi):
            second.mo_cua()

    def test_timeout_recorded_before_send(self):
        original = self.fake.call
        def fail(mod, op, ts, allow_write=False):
            if op == "route_build":
                with open(r.so_tep, encoding="utf-8") as f:
                    self.assertEqual("dang_ghi", json.load(f)["buoc"]["WP.ONG"]["ket_qua"])
                raise TimeoutError("lost response")
            return original(mod, op, ts, allow_write)
        self.fake.call = fail
        r = self.runner()
        self.run_one(r)
        with open(r.so_tep, encoding="utf-8") as f:
            self.assertEqual("khong_ro", json.load(f)["buoc"]["WP.ONG"]["ket_qua"])

    def test_dry_commit_blocks_later_write(self):
        self.fake.error = dict(ok=True, dry_run=True, committed=True)
        self.run_one(self.runner(ghi=False))
        with self.assertRaises(TuChoi):
            self.runner(log="two").mo_cua()

    def test_resume_confirmation_reconciles_durable_record(self):
        self.fake.error = dict(ok=False, transaction_group="Error", error=dict(code="timeout"))
        self.run_one(self.runner())
        r = self.runner()
        r.mo_lai({"WP.ONG": "123"})
        self.fake.error = None
        self.run_one(r)
        self.assertEqual("co_san", r.tt["buoc"]["WP.ONG"]["ket_qua"])

    def test_raw_catalog_has_no_ok_field(self):
        catalog = self.fake.call("drainage", "catalog", {})
        self.assertNotIn("ok", catalog)
        self.run_one(self.runner())
        self.assertEqual(1, sum(op == "route_build" for op, _ in self.fake.calls))

    def test_catalog_wrong_module_or_schema_is_refused(self):
        catalog = self.fake.call("drainage", "catalog", {})
        invalid = []
        wrong = copy.deepcopy(catalog)
        wrong["module"] = "acmv"
        invalid.append(wrong)
        wrong = copy.deepcopy(catalog)
        wrong["ops"][0]["input_schema"] = {}
        invalid.append(wrong)
        wrong = copy.deepcopy(catalog)
        wrong["ops"].append(wrong["ops"][0].copy())
        invalid.append(wrong)
        invalid.extend((dict(catalog, ok=False), dict(catalog, error={"code": "bad"})))
        for value in invalid:
            with self.subTest(value=value):
                with self.assertRaises(TuChoi):
                    BoChay._doc_catalog(value, "drainage")

    def test_wrapped_catalog_is_supported(self):
        catalog = self.fake.call("drainage", "catalog", {})
        self.assertIn("route_build", BoChay._doc_catalog(dict(ok=True, data=catalog), "drainage"))

    def test_dry_rollback_group_error_blocks_next_run(self):
        self.fake.error = dict(ok=True, dry_run=True, committed=False, created_ids_valid=False, transaction_group="Error", rollback_verified=False)
        r = self.runner(ghi=False)
        self.assertEqual("WP.ONG", self.run_one(r)["dung_tai"])
        self.assertEqual("khong_ro", r.tt["buoc"]["WP.ONG"]["ket_qua"])
        with self.assertRaises(TuChoi):
            self.runner(log="two").mo_cua()

    def test_dry_rollback_verified_false_blocks_despite_group_rolledback(self):
        self.fake.error = dict(ok=True, dry_run=True, committed=False, created_ids_valid=False, transaction_group="RolledBack", rollback_verified=False)
        r = self.runner(ghi=False)
        self.run_one(r)
        self.assertEqual("khong_ro", r.tt["buoc"]["WP.ONG"]["ket_qua"])

    def test_failed_response_with_dirty_rollback_cannot_retry(self):
        self.fake.error = dict(ok=False, transaction_group="RolledBack", rollback_verified=False, error=dict(code="readback_failed"))
        self.run_one(self.runner())
        with self.assertRaises(TuChoi):
            self.runner(log="two").mo_cua()

    def test_write_requires_committed_group(self):
        self.fake.error = dict(ok=True, dry_run=False, committed=True, created_ids_valid=True, transaction_group="Error", created_ids=[123])
        r = self.runner()
        self.run_one(r)
        self.assertEqual("khong_ro", r.tt["buoc"]["WP.ONG"]["ket_qua"])

    def test_find_pipe_uses_elevation_and_system(self):
        rows = {1: dict(ok=True, orientation="horizontal", system_abbrev="WP", start=dict(x=0,y=0,z=100), end=dict(x=100,y=0,z=99)),
                2: dict(ok=True, orientation="horizontal", system_abbrev="WP", start=dict(x=0,y=0,z=300), end=dict(x=100,y=0,z=299)),
                3: dict(ok=True, orientation="horizontal", system_abbrev="SP", start=dict(x=0,y=0,z=100), end=dict(x=100,y=0,z=99))}
        original = self.fake.call
        self.fake.call = lambda mod, op, ts, **kw: rows[ts["pipe_id"]] if op == "pipe_info" else original(mod, op, ts, **kw)
        r = self.runner()
        self.assertEqual(1, r._tim_ong([2, 3, 1], [50, 0], 99.5, "WP"))
        self.assertIsNone(r._tim_ong([1], [50, 0], 200, "WP"))
        self.assertIsNone(r._tim_ong([1], [50, 0], None, "WP"))

    def test_ambiguous_known_pipes_refused(self):
        original = self.fake.call
        row = dict(ok=True, orientation="horizontal", system_abbrev="WP", start=dict(x=0,y=0,z=100), end=dict(x=100,y=0,z=99))
        self.fake.call = lambda mod, op, ts, **kw: row if op == "pipe_info" else original(mod, op, ts, **kw)
        with self.assertRaises(TuChoi):
            self.runner()._tim_ong([1, 2], [50, 0], 99.5, "WP")

    def test_fallback_refuses_incomplete_pipe_list(self):
        row = dict(id=1, system_abbrev="WP", start=dict(x=0,y=0,z=100), end=dict(x=100,y=0,z=99))
        self.fake.call = lambda *args, **kw: dict(ok=True, pipes=[row], total=5001, returned=1)
        self.assertIsNone(self.runner()._tim_quanh(dict(he="WP", tai=[50, 0], z=99.5)))

    def test_acmv_and_fp_dry_runs_require_verified_rollback(self):
        for mod, op in (("acmv", "chiller_set_build"), ("fp", "connect_heads")):
            for verified in (None, False, True):
                with self.subTest(module=mod, verified=verified):
                    kh = copy.deepcopy(self.kh)
                    kh["buoc"][0]["lenh"]["op"] = mod + "." + op
                    kh["ma_bam"] = bam(kh)
                    def call(module, operation, ts, allow_write=False):
                        if operation == "status":
                            return dict(ok=True, document=self.fake.doc, path=self.fake.path, workshared=False)
                        if operation == "catalog":
                            return dict(api="0.1.0", module=mod, ops=[dict(op=op, write=True, uat_pending=True, input_schema=dict(type="object", properties={}))])
                        return dict(ok=True, dry_run=True, committed=False, created_ids_valid=False, transaction_group="RolledBack", rollback_verified=verified)
                    self.fake.call = call
                    r = self.runner(ghi=False, kh=kh, log=mod + str(verified), path="C:/UAT/%s-%s.rvt" % (mod, verified))
                    self.fake.path = r.duong
                    self.run_one(r)
                    self.assertEqual("dat" if verified is True else "khong_ro", r.tt["buoc"]["WP.ONG"]["ket_qua"])


if __name__ == "__main__":
    unittest.main()
