# Đọc các kịch bản lộ trình (JSON, stdin, cùng khuôn đầu vào của computeRoadmap), tính bằng core/lp_baogia/roadmap_logic.py
# (chỉ đọc) và in kết quả JSON cùng khuôn kết quả của computeRoadmap.
import importlib.util
import json
import os
import sys

PATH = os.path.join(os.environ.get("SKILL_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."), "core", "lp_baogia", "roadmap_logic.py")
spec = importlib.util.spec_from_file_location("roadmap_logic", PATH)
mod = importlib.util.module_from_spec(spec)
sys.modules["roadmap_logic"] = mod  # dataclass cần module đã đăng ký
spec.loader.exec_module(mod)

sys.stdin.reconfigure(encoding="utf-8")
cases = json.load(sys.stdin)
out = [mod.roadmap_result_to_dict(mod.compute_roadmap(mod.roadmap_input_from_dict(c))) for c in cases]
json.dump(out, sys.stdout)
