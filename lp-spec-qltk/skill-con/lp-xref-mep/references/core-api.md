# CORE API

Một cửa vào: `lpspec.xref.service.XrefMep`. Dòng lệnh, `lpspec.service.xref_*` (REST, MCP) chỉ là lớp mỏng gọi lớp này. Mọi hàm trả dict hoặc list đổi thẳng ra JSON.

```python
import sys; sys.path.insert(0, r"<lp-spec-qltk>\core")
from lpspec.xref.service import XrefMep

if __name__ == "__main__":                      # bắt buộc trên Windows: lõi chạy nhiều tiến trình
    X = XrefMep("du-an-a")                      # hoặc đường dẫn tệp JSON; root=..., work=... để ghi đè
    X.build("can-ho", ["37/*"])
    if all(r["ok"] for r in X.check("can-ho", ["37/*"])):
        print(X.deliver("can-ho", ["37/*"], dry=True))
```

| Hàm | Trả về | Ghi gì |
|---|---|---|
| `health()` | `ok, autocad, libs, profiles, profile_dir` | không |
| `info()`, `validate()` | thông tin; `ok, problems, warnings` | kho đọc |
| `items(set, only)` | `[{id, plan, zone, dwg, delivered, protected}]` | không |
| `scan(file, plan)` | xref, điểm chèn, lớp, khối lớn, `offset` | kho đọc |
| `clips(source)` | khung XCLIP `[{name, insert, poly}]` | kho đọc |
| `build(set, only)` | `[{id, ok, dwg, xref, objects, notes, problem}]` | thư mục làm việc |
| `check(set, only, delivered)` | `[{id, ok, objects, cut, shift, arch_m, axes, missed, problems}]` | dấu "đã kiểm" |
| `deliver(set, only, replace, dry)` | `ok, copied, stopped, backup, opened` | **hồ sơ dự án** |
| `floor(plan, set, bind)` | `ok, dwg, layouts, xref` | thư mục làm việc |
| `compare(set, only, ref, title)` | `xlsx, pdf, groups, counts, match` | thư mục làm việc |
| `baseline(force)` | số mục đã ghi mốc | `moc` |
| `review()` | `files, items, rebuild, warnings, report` | `moc-moi` |
| `accept()` | mốc mới, chỗ cất mốc cũ | `moc` |

`only` nhận danh sách mã hoặc mẫu có dấu `*`. Lỗi hồ sơ là `ProfileError`, lỗi AutoCAD là `CadError`, thông báo tiếng Việt.

## Bên trong

| Mô-đun | Việc |
|---|---|
| `host` | Gọi lại lõi `lpspec`: tìm AutoCAD, số tiến trình theo bộ nhớ |
| `cad` | Chạy accoreconsole, chuỗi có dấu, các đoạn LISP chung |
| `geom`, `catalog` | Đọc DXF, danh mục đối tượng cất theo mã băm tệp gốc |
| `project`, `zones` | Hồ sơ dự án, vùng cắt |
| `pick` | Chọn đối tượng theo bốn kiểu |
| `names`, `parts`, `arch`, `build` | Đổi tên trùng, cắt mảnh, cắt kiến trúc, ghép khung và tờ in |
| `grid` | Đọc lưới trục từ bản kiến trúc, đặt bóng trục, vẽ, kiểm lại |
| `check` | Kiểm độc lập; `missed` tìm ghi chú chưa khung nào lấy |
| `floor`, `compare`, `update`, `deliver` | Mặt bằng, so tầng, bản phát hành mới, giao |

## Thư mục làm việc

`<LPSPEC_OUT>\xref\<dự án>` (đổi bằng `--work` hoặc biến `LPXREF_WORK`; phải là đường dẫn không dấu). `nguon` bản chép và danh mục nguồn, `kientruc` và `manh` kho dùng lại, `ban-dung` thành phẩm chờ giao, `so-cai` sổ của từng mục, `tam` tệp tạm và PDF in thử, `moc` mốc phát hành, `so-sanh` kết quả so sánh, `sao-luu` bản cũ khi thay. Xoá `nguon`, `manh`, `kientruc`, `tam` thì lõi tự làm lại; **không xoá `moc`**.

Biến môi trường: `LPXREF_ROOT`, `LPXREF_WORK`, `LPXREF_PROFILES`, `LPSPEC_ACCORECONSOLE`.

## REST và MCP

| Lệnh | REST | MCP |
|---|---|---|
| `kiem-may` | `GET /v1/xref/kiem-may` | `qltk_xref_health` |
| `tao-ho-so` | `POST /v1/xref/tao-ho-so` | `qltk_xref_new_profile` |
| `ho-so` | `GET /v1/xref/ho-so` | `qltk_xref_info` |
| `liet-ke` | `GET /v1/xref/liet-ke` | `qltk_xref_items` |
| `xem` | `GET /v1/xref/xem` | `qltk_xref_scan` |
| `khung-cat` | `GET /v1/xref/khung-cat` | `qltk_xref_clips` |
| `dung` | `POST /v1/xref/dung` | `qltk_xref_build` |
| `kiem` | `POST /v1/xref/kiem` | `qltk_xref_check` |
| `giao` | `POST /v1/xref/giao` | `qltk_xref_deliver` |
| `mat-bang` | `POST /v1/xref/mat-bang` | `qltk_xref_floor` |
| `so-sanh` | `POST /v1/xref/so-sanh` | `qltk_xref_compare` |
| `moc` | `POST /v1/xref/moc` | `qltk_xref_baseline` |
| `cap-nhat` | `POST /v1/xref/cap-nhat` | `qltk_xref_review` |
| `cap-nhat --chap-nhan` | `POST /v1/xref/chap-nhan` | `qltk_xref_accept` |

`giao` qua REST, MCP mặc định chỉ liệt kê tệp sẽ chép; phải đặt `confirm` mới chép. Trong một tiến trình, mỗi lúc chỉ một việc xref chạy.
