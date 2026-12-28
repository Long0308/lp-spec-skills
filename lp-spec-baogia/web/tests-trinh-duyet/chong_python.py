# Đọc các kịch bản (JSON, stdin), tính bằng core/lp_baogia/payment_logic.py (chỉ đọc), in kết quả JSON.
import os
import importlib.util
import json
import sys

PATH = os.path.join(os.environ.get("SKILL_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."), "core", "lp_baogia", "payment_logic.py")
spec = importlib.util.spec_from_file_location("payment_logic", PATH)
mod = importlib.util.module_from_spec(spec)
sys.modules["payment_logic"] = mod  # dataclass cần module đã đăng ký
spec.loader.exec_module(mod)

cases = json.load(sys.stdin)
out = []
for c in cases:
    sched = tuple(mod.Installment(no=d["dot"], kind=d["loai"], threshold=d["nguong"], share=d["ty_le"]) for d in c["schedule"])
    inp = mod.PaymentInputs(
        base_value=c["base"], schedule=sched, period=c["period"], progress=c["progress"],
        vo_value=c["voValue"], vo_executed=c["voDone"], vo_paid_before=c["voPaidBefore"],
        retention_rate=c["retention"], advance_repayment=c["advanceRepayment"],
        other_deductions=c["otherDeduct"],
        section_e=mod.SectionE(materials_deduction=c["e"]["materials"], ppe_deduction=c["e"]["ppe"], bonus=c["e"]["bonus"],
                               penalty=c["e"]["penalty"], support=c["e"]["support"], management_fee=c["e"]["mgmt"]),
        vat_rate=c["vatRate"],
        penalties=c["legacy"]["penalties"], bonuses=c["legacy"]["bonuses"], supports=c["legacy"]["supports"],
        paid_override={int(k): v for k, v in c["paidOverride"].items()},
    )
    r = mod.compute_payment(inp)
    out.append({
        "values": {str(k): v for k, v in r.values.items()},
        "paid": {str(k): v for k, v in r.paid_by_installment.items()},
        "sumOk": r.sum_ok, "milestoneOk": r.milestone_ok, "overpaid": r.overpaid, "eValue": r.section_e_value,
        "statuses": {str(k): v for k, v in r.statuses.items()},
    })
json.dump(out, sys.stdout)
