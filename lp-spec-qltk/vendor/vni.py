"""GIẢI MÃ TIẾNG VIỆT HỆ CŨ (VNI-Windows) → Unicode dựng sẵn.

VÌ SAO CẦN: AutoCAD đời cũ ghi chữ Việt bằng phông VNI. Khi Acrobat nhận dạng
chữ SHX và gắn vào PDF thành chú thích, chuỗi giữ nguyên mã VNI. Đọc thô ra là:

    'TAÀNG 33'              →  'TẦNG 33'
    'CAÊN HOÄ 2 P.NGUÛ'     →  'CĂN HỘ 2 P.NGỦ'
    'ÑAËT DAØN NOÙNG'       →  'ĐẶT DÀN NÓNG'
    'KYÕ THUAÄT'            →  'KỸ THUẬT'

⚠ LUẬT SẮT: đây là **BẢNG TRA CỐ ĐỊNH**, KHÔNG phải LLM đoán. Chữ trong hồ sơ
thiết kế là dữ liệu pháp lý — đoán sai một dấu là sai tên phòng, sai tên tầng.

CÁCH MÃ VNI-Windows HOẠT ĐỘNG: mỗi chữ có dấu = **2 ký tự** (nguyên âm gốc +
một ký tự "dấu"), trừ vài chữ có ký tự riêng:

    Ñ → Đ        Ô → Ơ        Ö → Ư        Æ → Ỉ

Ký tự "dấu" (đứng SAU nguyên âm gốc) chia 3 họ:

    họ THANH TRƠN   Ù=sắc  Ø=huyền  Û=hỏi  Õ=ngã  Ï=nặng
    họ DẤU MŨ (â/ê/ô)   Â=trơn  Á=sắc  À=huyền  Å=hỏi  Ã=ngã  Ä=nặng
    họ DẤU Á/TRĂNG (ă)  Ê=trơn  É=sắc  È=huyền  Ú=hỏi  Ó=ngã  Ë=nặng

Ví dụ đọc bảng: `AÀ` = A + (mũ + huyền) = `Ầ`.  `AË` = A + (trăng + nặng) = `Ặ`.

⚠ NHẬP NHẰNG CÓ THẬT: `Ù` vừa là "dấu sắc" vừa là chữ `Ù` đứng một mình. Giải
quyết bằng **khớp cặp trước, ký tự lẻ sau** — chỉ coi là dấu khi ký tự ĐỨNG
TRƯỚC là nguyên âm gốc hợp lệ. Vì vậy `LYÙ`→`LÝ` (Y là nguyên âm) còn `Ù` sau
phụ âm thì giữ nguyên.

ĐỘ PHỦ ĐO THẬT (chạy `python -m core.vni` trên `1.SCHEMATIC.pdf`):
xem hàm `tu_kiem()` — nó tự đối chiếu và in ra số chuỗi còn sót ký tự lạ.
"""
from __future__ import annotations

# ── ký tự đứng một mình ──────────────────────────────────────────────────────
#: `Ò` = `Ị` — KHÔNG phải `Ò`. Đã đối chứng 12 ngữ cảnh trong hồ sơ thật, không
#: có phản ví dụ nào:  VÒ TRÍ→VỊ TRÍ · THIEÁT BÒ→THIẾT BỊ · ÑÒNH→ĐỊNH ·
#: CHÒU→CHỊU · XAÙC ÑÒNH→XÁC ĐỊNH. Chữ `ò` thật (o+huyền) trong VNI viết là `OØ`.
DON: dict[str, str] = {
    "Ñ": "Đ", "ñ": "đ",
    "Ô": "Ơ", "ô": "ơ",
    "Ö": "Ư", "ö": "ư",
    "Æ": "Ỉ", "æ": "ỉ",
    "Ò": "Ị", "ò": "ị",
}

#: Ký tự KHÔNG THỂ tồn tại trong tiếng Việt. Còn sót lại sau khi giải mã ⇒ bảng
#: tra thiếu. Đây mới là thước đo đúng — `Á À Â Ê Ó Ô Ú Ù Í Ì É È Õ Ã` đều là
#: chữ Việt HỢP LỆ nên KHÔNG được coi là "còn sót".
KY_TU_BAT_KHA_THI = frozenset("ÄÅÆËÏÑÖØÛÜÇäåæëïñöøûüç")

#: Thứ tự thanh dùng chung cho mọi bảng bên dưới: sắc · huyền · hỏi · ngã · nặng
_THANH = ("sac", "huyen", "hoi", "nga", "nang")

#: Ký tự dấu → (họ, thanh). Họ: "" = thanh trơn, "mu" = dấu mũ, "trang" = dấu á.
_DAU: dict[str, tuple[str, str]] = {
    "Ù": ("", "sac"), "Ø": ("", "huyen"), "Û": ("", "hoi"),
    "Õ": ("", "nga"), "Ï": ("", "nang"),
    "Â": ("mu", ""), "Á": ("mu", "sac"), "À": ("mu", "huyen"),
    "Å": ("mu", "hoi"), "Ã": ("mu", "nga"), "Ä": ("mu", "nang"),
    "Ê": ("trang", ""), "É": ("trang", "sac"), "È": ("trang", "huyen"),
    "Ú": ("trang", "hoi"), "Ó": ("trang", "nga"), "Ë": ("trang", "nang"),
}

#: (nguyên âm gốc, họ) → 6 chữ kết quả theo thứ tự: trơn · sắc · huyền · hỏi · ngã · nặng
_BANG: dict[tuple[str, str], str] = {
    ("A", ""):      "AÁÀẢÃẠ",
    ("A", "mu"):    "ÂẤẦẨẪẬ",
    ("A", "trang"): "ĂẮẰẲẴẶ",
    ("E", ""):      "EÉÈẺẼẸ",
    ("E", "mu"):    "ÊẾỀỂỄỆ",
    ("I", ""):      "IÍÌỈĨỊ",
    ("O", ""):      "OÓÒỎÕỌ",
    ("O", "mu"):    "ÔỐỒỔỖỘ",
    ("U", ""):      "UÚÙỦŨỤ",
    ("Y", ""):      "YÝỲỶỸỴ",
    # Ơ và Ư đã là ký tự đơn (Ô / Ö) — thanh gắn thêm bằng họ thanh trơn.
    ("Ơ", ""):      "ƠỚỜỞỠỢ",
    ("Ư", ""):      "ƯỨỪỬỮỰ",
}

_VI_TRI = {"": 0, "sac": 1, "huyen": 2, "hoi": 3, "nga": 4, "nang": 5}


def _dung_bang() -> dict[str, str]:
    """Dựng bảng tra CẶP → chữ Unicode, cả HOA lẫn thường. Chạy 1 lần lúc nạp."""
    ra: dict[str, str] = {}
    for (goc, ho), chuoi in _BANG.items():
        for dau_ky_tu, (ho_dau, thanh) in _DAU.items():
            if ho_dau != ho:
                continue
            ket_qua = chuoi[_VI_TRI[thanh]]
            ra[goc + dau_ky_tu] = ket_qua
            ra[goc.lower() + dau_ky_tu.lower()] = ket_qua.lower()
            # Chữ gốc HOA + ký tự dấu thường (gặp trong hồ sơ trộn hoa/thường).
            ra[goc + dau_ky_tu.lower()] = ket_qua
            ra[goc.lower() + dau_ky_tu] = ket_qua.lower()
    # Ơ/Ư viết bằng ký tự đơn Ô/Ö ⇒ cặp thật trong tệp là "ÔÙ", "ÖÏ"…
    for don_ky_tu, chuan in (("Ô", "Ơ"), ("Ö", "Ư")):
        for dau_ky_tu, (ho_dau, thanh) in _DAU.items():
            if ho_dau != "":
                continue
            ket_qua = _BANG[(chuan, "")][_VI_TRI[thanh]]
            ra[don_ky_tu + dau_ky_tu] = ket_qua
            ra[don_ky_tu.lower() + dau_ky_tu.lower()] = ket_qua.lower()
    return ra


CAP: dict[str, str] = _dung_bang()

#: Mọi ký tự có thể đóng vai "dấu" — dùng để dò chuỗi còn sót.
_KY_TU_DAU = frozenset(_DAU) | {c.lower() for c in _DAU}


def giai_ma(s: str) -> str:
    """VNI-Windows → Unicode dựng sẵn. Khớp CẶP trước, ký tự LẺ sau.

    Chuỗi không phải VNI thì trả về NGUYÊN VẸN — hàm này an toàn để gọi lên mọi
    chuỗi, không cần biết trước nó có phải hệ cũ hay không.
    """
    if not s:
        return s
    ra: list[str] = []
    i = 0
    n = len(s)
    while i < n:
        if i + 1 < n:
            thay = CAP.get(s[i : i + 2])
            if thay is not None:
                ra.append(thay)
                i += 2
                continue
        ra.append(DON.get(s[i], s[i]))
        i += 1
    return "".join(ra)


def con_sot(s: str) -> str:
    """Ký tự BẤT KHẢ THI còn sót sau khi giải mã — rỗng là sạch.

    Chỉ tính ký tự KHÔNG THỂ có trong tiếng Việt. Cố ý KHÔNG tính `Á Ó Ô Ê …`
    vì đó là chữ Việt hợp lệ; tính vào là báo động giả.
    """
    return "".join(sorted({c for c in s if c in KY_TU_BAT_KHA_THI}))


def co_ve_la_vni(s: str) -> bool:
    """Đoán nhanh chuỗi có phải mã VNI không (để quyết định có giải mã hay không).

    Dùng khi cần BÁO CÁO; còn `giai_ma()` thì gọi vô điều kiện cũng an toàn.
    """
    return any(s[i : i + 2] in CAP for i in range(len(s) - 1)) or any(c in DON for c in s)


# ── tự kiểm trên hồ sơ thật ──────────────────────────────────────────────────


def tu_kiem(cac_chuoi: list[str]) -> dict[str, object]:
    """Chấm điểm bộ giải mã trên một tập chuỗi THẬT.

    Trả về số chuỗi sạch / còn sót, kèm ví dụ — để báo cáo con số đo được chứ
    không nói suông "đã hỗ trợ tiếng Việt".
    """
    tong = len(cac_chuoi)
    co_vni = [s for s in cac_chuoi if co_ve_la_vni(s)]
    sot: list[tuple[str, str, str]] = []
    for s in co_vni:
        d = giai_ma(s)
        c = con_sot(d)
        if c:
            sot.append((s, d, c))
    return {
        "tong_chuoi": tong,
        "so_chuoi_vni": len(co_vni),
        "so_chuoi_sach": len(co_vni) - len(sot),
        "so_chuoi_con_sot": len(sot),
        "ty_le_sach": (len(co_vni) - len(sot)) / max(1, len(co_vni)),
        "vi_du_sot": sot[:10],
    }
