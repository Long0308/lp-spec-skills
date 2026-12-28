# Đọc các ca (JSON, stdin) của bốn hàm thêm cho trang web: check_repeat_factor, format_date, calendar_days_between, roadmap_quantity
# (core/lp_baogia/roadmap_logic.py, chỉ đọc) và in kết quả JSON cùng khuôn với bản JavaScript trong web/core/bao-gia-core.js.
import importlib.util
import json
import os
import sys

PATH = os.path.join(os.environ.get("SKILL_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."), "core", "lp_baogia", "roadmap_logic.py")
spec = importlib.util.spec_from_file_location("roadmap_logic", PATH)
mod = importlib.util.module_from_spec(spec)
sys.modules["roadmap_logic"] = mod  # dataclass cần module đã đăng ký
spec.loader.exec_module(mod)


def error_dict(error):
    return None if error is None else {"code": error.code, "field": error.field, "message": error.message, "step": error.step}


def run(case):
    fn, args = case["fn"], case["args"]
    if fn == "check_repeat_factor":
        r = mod.check_repeat_factor(args[0])
        return {"state": r.state, "value": r.value, "error": error_dict(r.error)}
    if fn == "format_date":
        return mod.format_date(args[0])
    if fn == "calendar_days_between":
        return mod.calendar_days_between(args[0], args[1])
    if fn == "roadmap_quantity":
        try:
            return {"value": mod.roadmap_quantity(args[0], args[1], args[2])}
        except ValueError:
            return {"error": True}  # hai bản chỉ cần cùng báo lỗi; câu chữ khác nhau theo ngôn ngữ
    raise SystemExit("hàm lạ: " + fn)


sys.stdin.reconfigure(encoding="utf-8")
cases = json.load(sys.stdin)
json.dump([run(c) for c in cases], sys.stdout)
