# Đánh dấu thống nhất — một lõi cho mọi bộ môn, và phóng tới điểm trên trang kiểm soát

Người dùng chốt 24/12/2026: *"các note số màu đỏ như cũ đâu rồi, sao không chung format đỏ tròn số"*, *"dùng chung 1 lõi nhận diện,
nhưng bên kiến trúc kết cấu có thể chia theo loại markcloud màu để quản lý, MEPF cũng vậy"*, *"các số thay đổi phải nổi"*,
*"bấm 1 lỗi là zoom tới và chọn mark cloud tại 2 bản mới và cũ, đã có toạ độ hết rồi"*. Mô-đun: `core/lpspec/marker.py`.

## 1. Một điểm sai khác trông thế nào (mọi bộ môn)

| Thành phần | Trên PDF (chú thích sửa được) | Trên ảnh thẻ (PIL) | Trên trang HTML |
|---|---|---|---|
| **Số tròn** nền đặc, chữ trắng, mặc định đỏ `#D00000` | chú thích `Circle`; con số ghi trong appearance stream của chính nó (`pdf_badge`) | `pil_badge` (viên tròn, kéo dài khi 2–3 chữ số) | `.bd` trong bảng + `.pin` trên hai khung |
| **Mây / khung** quanh vùng đổi, màu theo loại | chú thích `Polygon` viền mây (`pdf_frame`; `clouds=0` ra khung thẳng) | `pil_frame` (mây) · `pil_dashed` (nét đứt: chỗ chưa có / đã mất) | `<rect>` SVG trên ảnh từng bên |
| **Nhãn ngắn** có đường dẫn | `FreeText` "số · chữ" + `Line` dẫn khi nhãn đứng xa mây (`pdf_label`) | `pil_callout` | dòng trạng thái trên thanh của khung |
| **Dòng bảng kê** cùng số, cùng màu | ô ghi chú dưới tờ (kiến trúc) · trang bảng kê (mây cơ điện) đều mở đầu bằng số tròn | bảng "đổi gì" dưới thẻ | hàng bảng, bấm được |

Số thứ tự, mã điểm (`<số tờ>-<nn>`, chỗ nhỏ `n<nn>`) và thứ tự đánh số **giữ nguyên** như trước (bài học 45, 74).

## 2. Bảng màu: một chỗ, ba tầng ghi đè

`profiles/tokens.json › marker` là nguồn; `du-an.json › marker` của hồ sơ ghi đè từng khoá (qua `config.tokens()`); biến môi trường
`LPSPEC_MARKER` (JSON) ghi đè tiếp; tham số `over` của hàm ghi đè sau cùng. Chỉ nhận `#RRGGBB`, sai là `ValueError` ngay.

```json
"marker": {
  "badge":   {"fill": "#D00000", "text": "#FFFFFF", "mode": "fixed"},
  "types":   {"sua": "#0B4FD9", "them": "#3E8914", "bo": "#D00000", "net": "#9D9BF5", "may": "#134611"},
  "text":    {"net": "#4A47C9"},
  "systems": {},
  "scheme":  {"kien_truc": "types", "ket_cau": "types", "co_dien": "types"},
  "pale": 0.92
}
```

- `badge.mode = fixed`: mọi số tròn một màu (đỏ) — số nổi, loại đọc ở màu mây. `by_type`: số tròn theo màu mây.
- `types`: màu mây theo loại thay đổi; kiến trúc, kết cấu dùng bảng này ("chia theo loại markcloud màu").
- `systems` + `scheme.co_dien = "systems"`: cơ điện chia mây theo hệ (`FP`, `CHW`…) khi điểm có `system`; hệ không có trong bảng thì về theo loại. Lõi mây cơ điện hiện **chưa gán `system` cho điểm** (`markcloud.plan_points`), nên khai bảng này chưa đổi gì cho tới khi bước đó gán hệ — ghi ở đây để khỏi tưởng là đã chạy.
- Cấm cam, vàng, be (luật nền trắng Blue Web).

Hàm: `marker.palette(over)`, `marker.colors(kind, system, discipline, over)` → `{"frame", "text", "badge_fill", "badge_text", "pale"}`.

## 3. Ai gọi lõi

| Sản phẩm | Gọi | Ghi chú |
|---|---|---|
| Tờ kiến trúc `pdf_kien_truc/*.pdf` (`arch.draw`) | `marker.pdf_mark(... discipline="kien_truc")` cho từng mây; ô ghi chú vẽ số tròn + màu nền `pale` | mây thứ hai trở đi của cùng điểm: không số tròn (`badge=False`) |
| Mây cơ điện `pdf_cloud/*.pdf` (`markcloud._draw_side`) | `marker.pdf_mark(... discipline="co_dien", system=p.get("system"))`; chú giải `legend()`; bảng kê có số tròn | `_cloud`, `_label` còn giữ chữ ký cũ cho `caddiff` |
| Thẻ từng điểm `cards/*.png` (`cards.draw_card`, `draw_overview`) | `_kc(kind)` lấy màu; `_badge/_cloud/_dashed/_callout` gọi `pil_*` | `C_CHG` chỉ còn là màu nhấn tiêu đề "BẢN MỚI" |
| Trang `kiem-soat-kien-truc.html` | đọc `pdf_kien_truc/toa-do.js` (`marker.sidecar`) | xem mục 4 |

**Chưa gộp**: `splitpdf` (PDF hai bên) và `diff`/`caddiff` vẫn dùng `config.COLOR_*` (cùng mã màu mặc định nhưng không đọc bảng `marker`). Đổi màu trong bảng thì hai sản phẩm này không đổi theo.

## 4. Phóng tới điểm trên trang kiểm soát (hàm lõi, trang chỉ dùng số đã tính)

Dữ liệu: `arch._one` ghi vào mỗi tờ `view = {"w", "h", "img": {"old": ".cu.jpg", "new": ".moi.jpg"}}` (khổ tờ pt đã quy về cỡ chữ chuẩn, ảnh
từng bên 2.400 px dựng từ chính trang PDF nên có mây và số tròn). `arch.run` ghi `pdf_kien_truc/toa-do.js` = `window.LPSPEC_KT = marker.sidecar(sheets)`:
mỗi điểm (kể cả chỗ nhỏ) có khung `b`/`o`, mây con `c`/`co`, loại `t`, số `no`, và **vùng nhìn hai bên đã tính** `v = view_of_point(...)`.
Tệp là JS chứ không phải JSON vì trang mở bằng `file://`, trình duyệt không cho `fetch` JSON cục bộ.

Hàm thuần (chữ ký ổn định, có ca thử; phiên gốc mở ra service/REST/MCP):

```python
marker.view_of_point(point, page_old, page_new, pad=0.35, min_size=220.0) -> {"old": [x0,y0,x1,y1] | None, "new": [...] | None}
marker.fit_view(view, pane_w, pane_h, max_scale=8.0) -> (scale, tx, ty)      # trang HTML tính lại đúng công thức này (cổng Playwright so hai bản)
marker.viewport(scale, tx, ty, pane_w, pane_h) -> [x0,y0,x1,y1]
marker.contains(outer, inner, tol=0.5) -> bool
marker.sidecar(sheets, over=None) -> dict
```

Luật của `view_of_point`: hợp các mây con (hay khung) nới 35 % cạnh lớn, không nhỏ hơn 220 pt, **hai bên cùng cỡ** để cùng tỉ lệ; bên cũ lấy `box_old`/`clouds_old`,
điểm chỉ có ở bản mới thì bên cũ nhìn cùng chỗ trừ `shift`; kẹp vào khổ tờ; không có tờ bên nào thì bên đó `None`.

Trang HTML: hai khung cũ | mới dùng **một tỉ lệ**, mỗi khung dời riêng theo vùng nhìn của mình (hình dời trên tờ vẫn cùng nhìn vào một điểm); cuộn để phóng quanh con trỏ,
kéo để dời (cả hai khung cùng đi), nút "Toàn tờ"; bấm hàng trong bảng, mã điểm ở "Điểm chính", hay bấm mây trên hình đều chọn điểm; hàng "Cần hỏi thiết kế" có vị trí
(`checks[].boxes`, `checks[].view` do `arch.checks` tính) cũng phóng tới. `window.LPKT.state(short)` và `LPKT.contains(short, id)` để cổng đo.

Giới hạn: chưa có pinch hai ngón; ảnh 2.400 px/bên nên phóng quá 3× bắt đầu mờ (PDF vẫn là vector); tờ chỉ có một bên thì khung bên kia để trống.

## 5. Ràng buộc với các cổng (không được phá)

- `cong/kiem_may.py` M3: **số FreeText = số Polygon** trên trang mây cơ điện ⇒ số tròn là `Circle`, không phải FreeText; đường dẫn là `Line`. M5: nền dựng không kèm chú thích phải trùng tờ gốc ⇒ không vẽ gì vào nội dung trang mây.
- `cong/kiem_may_pdf.py`: nhãn tìm theo `subject = "nhãn điểm <số>"`, mây theo `subject` mở đầu bằng mã điểm — giữ nguyên.
- `tests/test_core.py › test_pdf_text_is_searchable`: `fastpdf.searchable` vẫn gọi trước khi lưu.
- `add_freetext_annot(callout=...)` của PyMuPDF 1.27.1 **làm MuPDF sập** (0xC0000409) trên máy này — vì thế đường dẫn là chú thích `Line` riêng.

## 6. Số đo (hồ sơ kiến trúc 77 tờ, 24/12/2026)

Xem bản bàn giao của việc KT-DANH-DAU; tờ nặng nhất (0151, 35 điểm + 26 chỗ nhỏ): 40,3 s một tiến trình, trang có 132 Polygon · 132 FreeText · 122 Circle · 8 Line.
