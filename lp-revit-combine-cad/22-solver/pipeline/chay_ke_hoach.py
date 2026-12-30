"""Chạy kế hoạch dựng từng bước qua REST. Mặc định chỉ dry run.

    python -X utf8 chay_ke_hoach.py --ke-hoach kh.json --base http://127.0.0.1:<cổng> --log <thư mục> [--expect-doc ... --expect-path ...]
    thêm --ghi để ghi thật (chỉ trên tài liệu có dấu UAT đứng riêng trong tên) · --tiep để chạy tiếp từ bước dở
Mã thoát: 0 xong, không bước nào bị bỏ · 1 dừng vì bước lỗi · 2 bị từ chối, chưa gọi bước nào · 3 xong nhưng còn bước chưa chạy được.
"""
import argparse
import hashlib
import json
import math
import os
import re
import sys
import time
import tempfile
from pathlib import Path

import lap_ke_hoach as planner

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "uat"))
from lp_uat_core import RestTransport, norm_path  # noqa: E402

DAU_UAT = re.compile(r"(?:^|[\W\d_])UAT(?:[\W\d_]|$)", re.I)       # cùng nghĩa với WriteGate.HasUatMarker: hai bên không phải chữ cái
XONG = ("dat", "co_san")


class TuChoi(Exception):
    pass


def bam(kh):
    d = {k: v for k, v in kh.items() if k != "ma_bam"}
    return hashlib.sha256(json.dumps(d, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def kiem_tep_cad(graph, linked_path):
    """Đọc băm thật của DWG và nền ở cả nguồn lẫn bản link, không dùng băm cache."""
    files = planner.nguon_cad(graph)
    if any(role not in ("ban-ve", "nen") for role, _, _ in files):
        raise TuChoi("loại tệp nguồn CAD chưa được hỗ trợ")
    for _, name, _ in files:
        if (not name or name in (".", "..") or any(c in '<>:"/\\|?*' or ord(c) < 32 for c in name)
                or name[-1:] in (".", " ")):
            raise TuChoi("tên tệp nguồn CAD phải là tên tệp đơn, không chứa đường dẫn")
    source = graph.get("nguon")
    source_path = source.get("duong_dan") if isinstance(source, dict) else None
    measured = []
    try:
        for label, main in (("nguon", source_path), ("link", linked_path)):
            if not isinstance(main, str) or not os.path.isabs(main):
                raise TuChoi("thiếu đường dẫn tuyệt đối của bộ CAD " + label)
            main = Path(main).resolve(strict=True)
            parent = main.parent
            for role, name, expected in files:
                if role == "ban-ve":
                    path = main  # Tên bản DWG sao chép có thể khác tên trong graph.
                else:
                    candidates = [parent / name]
                    candidates.extend(d / name for d in parent.iterdir() if d.is_dir())
                    hits = [p for p in candidates if p.is_file()]
                    if len(hits) != 1:
                        raise TuChoi("nền CAD %s trong bộ %s có %d tệp khớp, cần đúng một" % (name, label, len(hits)))
                    path = hits[0].resolve(strict=True)
                    if not path.is_relative_to(parent) or len(path.relative_to(parent).parts) > 2:
                        raise TuChoi("nền CAD nằm ngoài thư mục nguồn và một cấp con")
                digest = hashlib.sha256()
                with path.open("rb") as f:
                    before = os.fstat(f.fileno())
                    for chunk in iter(lambda: f.read(1024 * 1024), b""):
                        digest.update(chunk)
                    after = os.fstat(f.fileno())
                current = path.stat()
                identity = lambda st: (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns)
                if identity(before) != identity(after) or identity(after) != identity(current):
                    raise TuChoi("tệp CAD đổi trong lúc đọc băm: " + str(path))
                actual = digest.hexdigest()
                if actual != expected:
                    raise TuChoi("SHA-256 tệp CAD trên đĩa khác kế hoạch: " + str(path))
                measured.append(dict(bo=label, vai=role, duong=str(path), sha256=actual))
    except (OSError, RuntimeError, ValueError) as e:
        raise TuChoi("không kiểm được tệp nguồn CAD trên đĩa: " + str(e)) from e
    return measured


class BoChay:
    def __init__(self, kh, cua, log, ghi=False, doc=None, duong=None, id_san=None, chi=None, noi=print, so_ben=None):
        self.kh, self.cua, self.ghi, self.doc, self.duong, self.noi = kh, cua, ghi, doc, duong, noi
        self.id_san, self.chi, self.log = id_san or {}, set(chi or []), log
        self.tt = {"ma_bam": kh.get("ma_bam"), "ghi": ghi, "tai_lieu": None, "duong": None, "buoc": {}}
        self.view = None
        self.catalog = {}
        self.so_ben = so_ben or os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "lp-revit-combine-cad", "runs")
        self.so_tep = self.khoa = None
        self.so = None
        self.xac_nhan = {}
        os.makedirs(log, exist_ok=True)
        self.tep = os.path.join(log, "trang-thai.%s.json" % ("ghi" if ghi else "dry-run"))
        self.nhat_ky = os.path.join(log, "nhat-ky.jsonl")

    # ── trạng thái trên đĩa ──
    def luu(self):
        if self.so_tep:
            for ma, b in self.tt["buoc"].items():
                buoc = next((x for x in self.kh["buoc"] if x["id"] == ma), {})
                if not (buoc.get("co_lenh") and (buoc.get("lenh") or {}).get("ghi")):
                    continue
                if self.ghi or b.get("ket_qua") in ("dang_ghi", "khong_ro"):
                    self.so["buoc"][ma] = b
                elif ma in self.so["buoc"] and self.so["buoc"][ma].get("dry_run"):
                    del self.so["buoc"][ma]
            self._luu_json(self.so_tep, self.so)
        self._luu_json(self.tep, self.tt)

    @staticmethod
    def _luu_json(tep, du_lieu):
        fd, tam = tempfile.mkstemp(prefix=".state-", dir=os.path.dirname(tep))
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                json.dump(du_lieu, f, ensure_ascii=False, indent=1)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tam, tep)
        finally:
            if os.path.exists(tam):
                os.unlink(tam)

    def dong(self):
        if self.khoa:
            self.khoa.close()
            self.khoa = None

    def _mo_so(self):
        """Khoá hệ điều hành được thả cả khi tiến trình chết, sổ nằm ngoài thư mục log."""
        os.makedirs(self.so_ben, exist_ok=True)
        khoa = hashlib.sha256(norm_path(self.duong).casefold().encode()).hexdigest()
        self.so_tep = os.path.join(self.so_ben, khoa + ".json")
        self.khoa = open(self.so_tep + ".lock", "a+b")
        self.khoa.seek(0)
        if os.name == "nt":
            import msvcrt
            if os.path.getsize(self.so_tep + ".lock") == 0:
                self.khoa.write(b"0")
                self.khoa.flush()
            self.khoa.seek(0)
            try:
                msvcrt.locking(self.khoa.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as e:
                self.dong()
                raise TuChoi("đã có bộ chạy giữ tài liệu này") from e
        else:
            import fcntl
            try:
                fcntl.flock(self.khoa, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as e:
                self.dong()
                raise TuChoi("đã có bộ chạy giữ tài liệu này") from e
        if os.path.isfile(self.so_tep):
            with open(self.so_tep, encoding="utf-8") as f:
                cu = json.load(f)
            if cu.get("buoc"):
                if cu.get("ma_bam") != self.kh.get("ma_bam"):
                    raise TuChoi("tài liệu đã có lượt ghi theo kế hoạch khác; đối chiếu sổ bền và model trước khi lập lượt mới: " + self.so_tep)
                if norm_path(cu.get("duong")) != norm_path(self.duong) or cu.get("tai_lieu", "").casefold() != self.doc.casefold():
                    raise TuChoi("sổ bền thuộc tài liệu hoặc đường dẫn khác")
                for ma, b in cu["buoc"].items():
                    if b.get("ket_qua") in ("dang_ghi", "khong_ro") and ma in self.xac_nhan:
                        v = self.xac_nhan[ma]
                        b = {"ket_qua": "loi"} if v == "chua_dung" else {"ket_qua": "co_san", "ids": [int(x) for x in v.split(",")]}
                        cu["buoc"][ma] = b
                    if self.ghi:
                        self.tt["buoc"][ma] = b
        else:
            cu = dict(self.tt, tai_lieu=self.doc, duong=self.duong, buoc={})
        self.so = cu
        for ma, b in cu["buoc"].items():
            if b.get("ket_qua") in ("dang_ghi", "khong_ro"):
                raise TuChoi("bước %s chưa rõ kết quả; kiểm model rồi chạy --tiep --xac-nhan" % ma)

    def ghi_log(self, **k):
        k["luc"] = time.strftime("%Y-%m-%d %H:%M:%S")
        with open(self.nhat_ky, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(k, ensure_ascii=False) + "\n")

    def mo_lai(self, xac_nhan):
        self.xac_nhan = xac_nhan
        if not os.path.isfile(self.tep):
            raise TuChoi("không có lượt dở để chạy tiếp: %s" % self.tep)
        with open(self.tep, encoding="utf-8") as f:
            cu = json.load(f)
        if cu["ma_bam"] != self.kh.get("ma_bam"):
            raise TuChoi("kế hoạch đã đổi so với lượt dở; phải chạy lượt mới")
        self.tt = cu
        for ma, b in cu["buoc"].items():
            if b["ket_qua"] in ("dang_ghi", "khong_ro"):
                v = xac_nhan.get(ma)
                if v is None:
                    raise TuChoi("bước %s đã gửi lệnh ghi nhưng chưa biết kết quả. Mở model kiểm rồi khai --xac-nhan %s=chua_dung hoặc %s=<id,id>" % (ma, ma, ma))
                b.update({"ket_qua": "loi"} if v == "chua_dung" else {"ket_qua": "co_san", "ids": [int(x) for x in v.split(",")]})

    # ── cổng ──
    def mo_cua(self):
        if self.kh.get("schema") != "lp-revit-combine-cad/ke-hoach-dung" or bam(self.kh) != self.kh.get("ma_bam"):
            raise TuChoi("tệp kế hoạch sai schema hoặc đã bị sửa tay (mã băm không khớp)")
        if not self.doc or not self.duong:
            raise TuChoi("mọi lượt chạy bắt buộc --expect-doc và --expect-path")
        st = self.cua.call("drainage", "status", {"expect_document": self.doc, "expect_path": self.duong})
        if st.get("ok") is not True:
            raise TuChoi("status không đạt: %s" % json.dumps(st.get("error"), ensure_ascii=False))
        ten, duong = st.get("document"), st.get("path")
        if not ten:
            raise TuChoi("status không trả tên tài liệu")
        if self.doc and self.doc.lower() != ten.lower():
            raise TuChoi("tài liệu đang mở '%s' khác --expect-doc '%s'" % (ten, self.doc))
        if self.duong and norm_path(self.duong) not in {norm_path(p) for p in (st.get("paths") or [duong]) if p}:
            raise TuChoi("đường dẫn đang mở khác --expect-path")
        if self.tt["tai_lieu"] and self.tt["tai_lieu"] != ten:
            raise TuChoi("lượt dở chạy trên '%s', đang mở '%s'" % (self.tt["tai_lieu"], ten))
        if self.tt.get("duong") and norm_path(self.tt["duong"]) != norm_path(duong):
            raise TuChoi("đường dẫn lượt dở khác tài liệu đang mở")
        if any(self._can_ghi(b) for b in self._trong_luot()):
            if not self.duong:
                raise TuChoi("ghi thật bắt buộc --expect-path")
            if not DAU_UAT.search(ten):
                raise TuChoi("ghi thật chỉ trên tài liệu có chữ UAT đứng riêng trong tên; đang mở '%s'" % ten)
            if st.get("workshared") is not False:
                raise TuChoi("ghi thật chỉ trên bản sao không workshared")
            if self.cua.server_allows_write() is not True:
                raise TuChoi("máy chủ chưa bật --allow-write")
            self._mo_so()
        if self.ghi:
            loi = [k["chu"] for k in self.kh["kiem"] if k["muc"] == "loi"]
            chot = [c["ma"] for c in self.kh["can_nguoi_chot"] if c.get("chan")]
            if loi or chot:
                raise TuChoi("kế hoạch chưa đóng: %d lỗi %s, chờ chốt %s" % (len(loi), loi[:3], chot))
            ket = [b["id"] for b in self._trong_luot() if self._can_ghi(b) and self._chua_san(b)]
            if ket:
                raise TuChoi("còn %d bước dựng chưa chạy được (%s…). Khai id đã dựng tay bằng --id-san, hoặc chọn bước bằng --chi" % (len(ket), ", ".join(ket[:4])))
            if self.tt.get("tai_lieu") and self.tt["tai_lieu"] != ten:
                raise TuChoi("sổ bền thuộc tài liệu khác")
            if self.tt.get("duong") and norm_path(self.tt["duong"]) != norm_path(duong):
                raise TuChoi("sổ bền thuộc đường dẫn khác")
        self.tt["tai_lieu"], self.tt["duong"] = ten, duong
        self.view = (st.get("view_info") or {}).get("id")
        if "link_check" in self.kh.get("thong_so", {}):
            self._kiem_link()
        self.noi("Tài liệu '%s' · view %s · %s" % (ten, self.view, "GHI THẬT" if self.ghi else "dry run"))

    def _kiem_link(self):
        """Đọc lại cả khi --tiep. Phép ghép cũ chỉ dùng để đối chiếu."""
        ts, can = self.kh["thong_so"], self.kh["can"]
        cu = ts["link_check"]
        try:
            before = planner.kiem_link(cu, can)
            if cu["document"] != self.tt["tai_lieu"] or cu["view_id"] != self.view:
                raise TuChoi("tài liệu hoặc view khác lần đo 10.12")
            unit = self._ghim(dict(project=can["du_an"], unit=can["can"]))
            if ts.get("cad_store"):
                unit["store"] = ts["cad_store"]
            load_args = dict(unit, full=True)
            loaded = self.cua.call("cad_reader", "load", load_args)
            self.ghi_log(buoc="10.04", tham_so=load_args, tra_ve=loaded)
            graph = loaded.get("data") if isinstance(loaded, dict) and loaded.get("ok") is True else None
            if (not isinstance(graph, dict) or graph.get("key") != can or graph.get("nguon_da_doi") is not False
                    or graph.get("khoa_doc") != self.kh.get("khoa_doc")
                    or planner.nguon_cad(graph) != self.kh.get("nguon_cad")):
                raise TuChoi("10.04 không xác nhận đúng khóa đọc, bản vẽ và nền của căn. Cần lập lại kế hoạch.")
            measured = kiem_tep_cad(graph, cu["link"]["path"])
            self.ghi_log(buoc="kiem-tep-cad", tep=measured)
            args = dict(unit, link_id=cu["link"]["id"], frame=cu["khung_trung_model"]["bo_mon"], tol_mm=1.0)
            moi = self.cua.call("cad_reader", "link_check", args)
            self.ghi_log(buoc="10.12", tham_so=args, tra_ve=moi)
            after = planner.kiem_link(moi, can)
        except planner.TuChoi as e:
            raise TuChoi(str(e)) from e
        if (before != after or cu["khung_trung_model"] != moi["khung_trung_model"]
                or norm_path(cu["link"]["path"]) != norm_path(moi["link"]["path"])
                or cu["link"]["id"] != moi["link"]["id"] or cu["document"] != moi["document"]
                or cu["view_id"] != moi["view_id"]):
            raise TuChoi("10.12 đã đổi tài liệu, view, nguồn link, khung hoặc vị trí. Đọc lại và lập lại kế hoạch.")
        measured = kiem_tep_cad(graph, moi["link"]["path"])
        self.ghi_log(buoc="kiem-tep-cad-sau-10.12", tep=measured)

    def _trong_luot(self):
        return [b for b in self.kh["buoc"] if (not self.chi or b["id"] in self.chi)]

    @staticmethod
    def _can_ghi(b):
        return not b["co_lenh"] or b["lenh"]["ghi"]

    def _chua_san(self, b):
        if b["id"] in self.id_san or b.get("da_co_san") or self.tt["buoc"].get(b["id"], {}).get("ket_qua") in XONG:
            return False
        return b["trang_thai"] not in ("san_sang", "cho_buoc_truoc")

    # ── tham chiếu ──
    def id_cua(self, ma):
        b = next((b for b in self.kh["buoc"] if b["id"] == ma), None)
        return self.id_san.get(ma) or (b or {}).get("da_co_san") or (self.tt["buoc"].get(ma) or {}).get("ids") or []

    def giai_tham_so(self, b):
        """Thay $ong, $truc, $moi_ong bằng ElementId. Trả (tham số, lý do chưa giải được)."""
        ra = {}
        for k, v in b["tham_so"].items():
            if isinstance(v, dict) and "$truc" in v:
                ids = self.id_cua(v["$truc"])
                if not ids:
                    return None, "chưa có id của %s" % v["$truc"]
                ra[k] = ids[0]
            elif isinstance(v, dict) and "$ong" in v:
                t = v["$ong"]
                ids = [i for x in self.kh["buoc"] if x["ong"] == t["ong"] or (x["chi_tiet"] in ("y_nhanh", "y_thang", "vent_trich", "noi_truc", "vent_te")) for i in self.id_cua(x["id"])]
                if not ids:
                    return None, "chưa có id ống %s" % t["ong"]
                try:
                    chon = self._tim_ong(ids, t["tai"], t.get("z"), t.get("he")) or self._tim_quanh(t)
                except TuChoi as e:
                    return None, str(e)
                if chon is None:
                    return None, "không xác định được đúng một ống của %s tại (%s, %s)" % (t["ong"], *t["tai"])
                ra[k] = chon
            elif isinstance(v, dict) and "$moi_ong" in v:
                ids = sorted({i for x in self.kh["buoc"] if x["chi_tiet"] == "ong_tuyen" for i in self.id_cua(x["id"])})
                if not ids:
                    return None, "chưa có ống nào được dựng"
                ra[k] = ids
            elif v is not None:
                ra[k] = v
        return ra, None

    def _tim_ong(self, ids, p, z=None, he=None):
        """Tìm duy nhất một ống đúng hệ trong 5 mm theo XYZ sau khi Y hoặc tê cắt ống."""
        if z is None:
            return None
        khop = []
        for i in dict.fromkeys(ids):
            r = self.cua.call("drainage", "pipe_info", self._ghim({"pipe_id": i}))
            if r.get("ok") is not True or r.get("orientation") != "horizontal" or (he and r.get("system_abbrev") != he):
                continue
            d, cao = self._cach(r, p)
            if math.hypot(d, cao - z) <= 5:
                khop.append(i)
        if len(khop) > 1:
            raise TuChoi("nhiều ống cùng khớp vị trí XYZ của %s: %s" % (he, khop))
        return khop[0] if khop else None

    @staticmethod
    def _cach(r, p):
        a, b = r["start"], r["end"]
        dx, dy = b["x"] - a["x"], b["y"] - a["y"]
        t = max(0, min(1, ((p[0] - a["x"]) * dx + (p[1] - a["y"]) * dy) / (dx * dx + dy * dy or 1e-9)))
        return ((p[0] - a["x"] - t * dx) ** 2 + (p[1] - a["y"] - t * dy) ** 2) ** 0.5, a["z"] + t * (b["z"] - a["z"])

    def _tim_quanh(self, t):
        """Y và tê cắt ống thành khúc mới mà lệnh không trả id: tìm trong mọi ống ngang cùng hệ, phải khớp cả cao độ và chỉ có đúng một ống."""
        if t.get("z") is None:
            return None
        r = self.cua.call("drainage", "pipes_list", self._ghim({"system_abbrev": t["he"], "orientation": "horizontal", "limit": 5000}))
        if r.get("ok") is not True or r.get("truncated") is True:
            return None
        if isinstance(r.get("total"), int) and r["total"] > len(r.get("pipes") or []):
            return None
        khop = [x["id"] for x in r.get("pipes") or [] for d, z in [self._cach(x, t["tai"])]
                if x.get("system_abbrev") == t["he"] and math.hypot(d, z - t["z"]) <= 5]
        return khop[0] if len(khop) == 1 else None

    @staticmethod
    def _doc_catalog(cat, mod):
        """Catalog lõi trả api/module/ops, một số đường gửi bọc nó trong data."""
        if not isinstance(cat, dict) or cat.get("ok") is False or cat.get("error"):
            raise TuChoi("không đọc được catalog để kiểm cổng UAT")
        data = cat.get("data") if isinstance(cat.get("data"), dict) else cat
        if data.get("module") != mod or not isinstance(data.get("api"), str) or not data["api"].strip():
            raise TuChoi("catalog sai module hoặc thiếu phiên bản API")
        ops = data.get("ops")
        if not isinstance(ops, list) or not ops:
            raise TuChoi("catalog thiếu danh sách thao tác")
        ra = {}
        for x in ops:
            if not isinstance(x, dict) or not isinstance(x.get("op"), str) or not x["op"] or x["op"] in ra:
                raise TuChoi("catalog có tên thao tác sai hoặc trùng")
            schema = x.get("input_schema")
            if (not isinstance(x.get("write"), bool) or ("uat_pending" in x and not isinstance(x["uat_pending"], bool))
                    or not isinstance(schema, dict) or schema.get("type") != "object" or not isinstance(schema.get("properties"), dict)):
                raise TuChoi("catalog có schema hoặc cờ ghi sai ở %s" % x["op"])
            ra[x["op"]] = x
        return ra

    @staticmethod
    def _da_lui(r):
        return (r.get("transaction_group") == "RolledBack" and r.get("committed") is not True
                and ("rollback_verified" not in r or r["rollback_verified"] is True))

    def _ghim(self, ts):
        ts = dict(ts, expect_document=self.tt["tai_lieu"])
        if self.duong:
            ts["expect_path"] = self.duong
        if self.view is not None:
            ts["expect_view_id"] = self.view
        return ts

    # ── chạy ──
    def chay(self):
        t0, dung = time.perf_counter(), None
        for b in self._trong_luot():
            cu = self.tt["buoc"].get(b["id"])
            if cu and cu["ket_qua"] in XONG:
                continue
            kq = self._mot_buoc(b)
            self.tt["buoc"][b["id"]] = kq
            self.luu()
            self.ghi_log(buoc=b["id"], **kq)
            self.noi("  %3d %-20s %-12s %7s ms  %s" % (b["thu_tu"], b["id"], kq["ket_qua"], kq.get("ms_khu_hoi", "-"), kq.get("ly_do") or ""))
            if kq["ket_qua"] in ("loi", "khong_ro"):
                dung = b["id"]
                break
        dem = {}
        for b in self._trong_luot():
            k = self.tt["buoc"].get(b["id"], {}).get("ket_qua", "chua_toi")
            dem[k] = dem.get(k, 0) + 1
        ket = {"dung_tai": dung, "dem": dem, "tong_ms": round((time.perf_counter() - t0) * 1000), "ghi": self.ghi, "tai_lieu": self.tt["tai_lieu"]}
        self.tt["ket"] = ket
        self.luu()
        self.ghi_log(ket=ket)
        return ket

    def _mot_buoc(self, b):
        san = self.id_san.get(b["id"]) or b.get("da_co_san")
        if san:
            return {"ket_qua": "co_san", "ids": san, "ly_do": "người dùng khai id"}
        for p in b["phu_thuoc"]:
            k = self.tt["buoc"].get(p, {}).get("ket_qua")
            truoc = next(x for x in self.kh["buoc"] if x["id"] == p)
            if k not in XONG and not self.id_cua(p) and (not self.chi or p in self.chi or self._can_ghi(truoc)):
                return {"ket_qua": "bo_qua", "ly_do": "chờ bước %s" % p}
        if b.get("o_can"):
            return {"ket_qua": "bo_qua", "ly_do": "dựng ở căn %s: khai id bằng --id-san" % b["o_can"]}
        if not b["co_lenh"]:
            return {"ket_qua": "bo_qua", "ly_do": "chưa có lệnh"}
        if b["trang_thai"] == "cho_nguoi_chot":
            return {"ket_qua": "bo_qua", "ly_do": "chờ người chốt"}
        if b["thieu"]:
            return {"ket_qua": "bo_qua", "ly_do": "thiếu %s" % ", ".join(sorted({t["truong"] for t in b["thieu"]}))}
        ts, ly = self.giai_tham_so(b)
        if ts is None:
            return {"ket_qua": "bo_qua", "ly_do": ly}
        mod, op = b["lenh"]["op"].split(".")
        ts = self._ghim(ts)
        la_ghi = b["lenh"]["ghi"]
        if la_ghi:
            ts["dry_run"] = not self.ghi
            if mod not in self.catalog:
                cat = self.cua.call(mod, "catalog", self._ghim({}))
                try:
                    self.catalog[mod] = self._doc_catalog(cat, mod)
                except TuChoi as e:
                    return {"ket_qua": "loi", "ly_do": str(e)}
            if op not in self.catalog[mod]:
                return {"ket_qua": "loi", "ly_do": "thao tác không có trong catalog"}
            if self.catalog[mod][op]["write"] is not True:
                return {"ket_qua": "loi", "ly_do": "catalog không xác nhận đây là thao tác ghi"}
            if self.catalog[mod][op].get("uat_pending"):
                ts["uat_run"] = True
        if la_ghi:                      # đánh dấu trước khi gửi, kể cả dry run có thể Commit rồi rollback
            self.tt["buoc"][b["id"]] = {"ket_qua": "dang_ghi", "dry_run": not self.ghi}
            self.luu()
        t = time.perf_counter()
        try:
            r = self.cua.call(mod, op, ts, allow_write=la_ghi)
        except Exception as e:
            return {"ket_qua": "khong_ro" if la_ghi else "loi", "ly_do": "ngoại lệ đường gửi: %s" % str(e)[:300]}
        kq = {"op": b["lenh"]["op"], "ms_khu_hoi": round((time.perf_counter() - t) * 1000), "ms_revit": r.get("ms"), "tham_so": ts}
        loi = r.get("error") or {}
        if r.get("ok") is not True:
            kq.update(ket_qua="khong_ro" if la_ghi and not self._da_lui(r) else "loi",
                      ly_do="%s: %s" % (loi.get("code"), str(loi.get("message"))[:300]))
            return kq
        if la_ghi and self.ghi:
            if r.get("committed") is not True or r.get("created_ids_valid") is not True or r.get("dry_run") is not False or r.get("transaction_group") != "Committed":
                kq.update(ket_qua="khong_ro", ly_do="lệnh báo ok nhưng không xác nhận đã ghi (committed, created_ids_valid)")
                return kq
            kq["ids"] = r.get("created_ids") or []
        elif la_ghi and (r.get("dry_run") is not True or r.get("committed") is not False or r.get("created_ids_valid") is not False
                         or not self._da_lui(r) or (mod in ("acmv", "fp") and r.get("rollback_verified") is not True)):
            kq.update(ket_qua="khong_ro", ly_do="dry run chưa xác nhận lùi sạch nhóm giao dịch hoặc ID tạo mới còn hiệu lực")
            return kq
        kq["ket_qua"] = "dat"
        if not la_ghi:
            kq["tra_ve"] = {k: v for k, v in r.items() if not k.startswith("_") and k not in ("messages",)}
        return kq

    def cao_do_doc_duoc(self):
        """DOC-03 đo sàn và dầm. Mặt trên trần cần bổ sung từ 10.11 ceiling_levels theo vùng."""
        r = (self.tt["buoc"].get("DOC-03") or {}).get("tra_ve")
        if not r:
            return None
        da = [x["bot_z_mm"] for x in r.get("beams") or []] + [x["bot_z_mm"] for x in ((r.get("beam_sources") or {}).get("bbox") or {}).get("beams") or [] if "bot_z_mm" in x]
        if not da and r.get("beam_count"):
            da = [r["beam_bot_z_min_mm"]]
        return {"nguon": "drainage.zone_scan trên '%s'" % self.tt["tai_lieu"], "day_san_tren_z": r.get("floor_bot_z_min_mm"), "day_dam_z": sorted(da), "mat_san_tren_z": r.get("floor_top_z_max_mm"), "mat_tren_tran_z": None, "dau_cho": {}}


def main(argv=None, cua=None, so_ben=None):
    a = argparse.ArgumentParser(description="Chạy kế hoạch dựng, mặc định dry run")
    a.add_argument("--ke-hoach", required=True)
    a.add_argument("--base", required=cua is None, help="địa chỉ REST của lp-revit-combine-cad; không có mặc định để tránh gọi nhầm")
    a.add_argument("--log", required=True)
    a.add_argument("--ghi", action="store_true")
    a.add_argument("--expect-doc")
    a.add_argument("--expect-path")
    a.add_argument("--tiep", action="store_true")
    a.add_argument("--xac-nhan", action="append", default=[], metavar="BƯỚC=chua_dung|id,id")
    a.add_argument("--id-san", help="JSON {bước: [ElementId]} cho phần đã dựng tay")
    a.add_argument("--chi", action="append", help="chỉ chạy bước này, lặp được")
    a.add_argument("--ghi-cao-do", help="ghi cao độ đọc được ra tệp để lập lại kế hoạch")
    a.add_argument("--timeout", type=float, default=300)
    a = a.parse_args(argv)
    try:
        with open(a.ke_hoach, encoding="utf-8") as f:
            kh = json.load(f)
        nguon = kh.get("nguon_tep")
        if not isinstance(nguon, list) or not nguon:
            raise TuChoi("kế hoạch thiếu nguon_tep, cần lập lại từ nguồn hiện tại")
        for n in nguon:
            if not isinstance(n, dict) or not os.path.isabs(n.get("duong", "")):
                raise TuChoi("nguon_tep cần đường dẫn tuyệt đối")
            with open(n["duong"], "rb") as f:
                thuc = hashlib.sha256(f.read()).hexdigest()
            if thuc != n.get("sha256"):
                raise TuChoi("nguồn kế hoạch đã đổi: " + n["duong"])
        san = json.load(open(a.id_san, encoding="utf-8")) if a.id_san else None
        la = set((san or {})) | set(a.chi or [])
        if la - {b["id"] for b in kh["buoc"]}:
            raise TuChoi("bước không có trong kế hoạch: %s" % ", ".join(sorted(la - {b["id"] for b in kh["buoc"]})))
        c = BoChay(kh, cua or RestTransport(a.base, a.timeout), a.log, a.ghi, a.expect_doc, a.expect_path, san, a.chi, so_ben=so_ben)
        if a.tiep:
            c.mo_lai(dict(x.split("=", 1) for x in a.xac_nhan))
        elif a.ghi and os.path.isfile(c.tep):
            raise TuChoi("đã có lượt ghi trước ở %s: dùng --tiep" % c.tep)
        c.mo_cua()
    except (TuChoi, OSError, ValueError, KeyError) as e:
        if "c" in locals():
            c.dong()
        print("TỪ CHỐI: %s" % e)
        return 2
    try:
        k = c.chay()
    finally:
        c.dong()
    if a.ghi_cao_do and c.cao_do_doc_duoc():
        with open(a.ghi_cao_do, "w", encoding="utf-8", newline="\n") as f:
            json.dump(c.cao_do_doc_duoc(), f, ensure_ascii=False, indent=1)
    print(json.dumps(k, ensure_ascii=False))
    return 1 if k["dung_tai"] else 3 if k["dem"].get("bo_qua") else 0


if __name__ == "__main__":
    sys.exit(main())
