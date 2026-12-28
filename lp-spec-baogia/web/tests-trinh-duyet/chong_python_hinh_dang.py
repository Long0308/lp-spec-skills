# Đọc các dự án dạng dữ liệu web (JSON, stdin), tính tổng chưa VAT từng phương án bằng MÔ HÌNH CỦA core/lp_baogia/calibration.py
# (chỉ đọc; mô hình tổng theo số phương án, mã hệ, khối đế/tháp), in kết quả JSON. KHÔNG dùng lõi JS, không dùng tên khối hay mã hệ nào.
import importlib.util
import json
import os
import sys

PATH = os.path.join(os.environ.get("SKILL_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."), "core", "lp_baogia", "calibration.py")
spec = importlib.util.spec_from_file_location("calibration", PATH)
cal = importlib.util.module_from_spec(spec)
sys.modules["calibration"] = cal  # dataclass cần module đã đăng ký
spec.loader.exec_module(cal)


def expected(d):
    blocks = []
    for b in d["khoi"]:
        floors = [f for f in d["tang"] if f["khoi"] == b["ten"]]
        blocks.append(cal.BlockArea(b["ten"], sum(f["dt_san"] for f in floors), sum(f["dt_tmdv"] for f in floors), len({f["nhom"] for f in floors})))
    prices = {code: float(meta["gia_tri"]) for code, meta in d["don_gia"].items()}
    role = {b["vai_tro"]: b["ten"] for b in d["khoi"]}
    # trục đứng theo `truc_dung` nếu khai, không thì theo `phoi_hop`; phương án theo khối (`khoi`) chỉ tính các khối đó (kể cả bản vẽ combine)
    rules = {pa["so"]: cal.OptionRule(combine=pa["phoi_hop"], vertical=pa.get("truc_dung", pa["phoi_hop"]), deduct=pa["giam_tru"], blocks=tuple(pa.get("khoi", ())),
                                       package_quantities=tuple(pa.get("ma_sl_rieng", {}).items()), services_by_ratio=pa.get("phoi_hop_theo_ty_le", False))
             for pa in d["phuong_an"]}
    # đơn giá cơ điện riêng của khối (khối -> {mã hệ: mã riêng}) và tỷ lệ phòng kỹ thuật của từng khu vực (diện tích khu vực = cộng tầng cùng nhóm)
    block_codes = {own["khoi"]: dict(own["ma_he"]) for own in d.get("gia_rieng_khoi", [])}
    rooms = tuple(cal.RoomRate(r["khoi"], sum(f["dt_san"] for f in d["tang"] if f["khoi"] == r["khoi"] and f["nhom"] == r["nhom"]), r["ma"]) for r in d.get("ty_le_phong_kt", []))
    # chi phí theo gói (mọi phương án): (mã số lượng, mã giá gói) của từng dòng
    packages = tuple((line["ma_sl"], line["ma_gia"]) for line in d.get("chi_phi_goi", {}).get("dong", []))
    data = cal.QuoteData(tuple(blocks), prices, role.get("de", ""), role.get("thap", ""), tuple(h["ma"] for h in d["he_co_dien"]), rules, block_codes, rooms, packages)
    out = {}
    for k in sorted(data.options):
        out[str(k)] = float(cal.linear_total(data, k, ()).constant)  # mọi mã đơn giá là hằng: tổng chỉ có phần constant
    return out


projects = json.load(sys.stdin)
json.dump([expected(p) for p in projects], sys.stdout)
