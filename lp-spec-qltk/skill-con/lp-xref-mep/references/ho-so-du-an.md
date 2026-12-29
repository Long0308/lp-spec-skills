# Hồ sơ dự án (JSON)

Một dự án một tệp trong thư mục hồ sơ xref: `<LPSPEC_OUT>\xref\_ho-so` (lệnh `kiem-may` in ra; đổi bằng biến `LPXREF_PROFILES`). Hồ sơ là dữ liệu dự án, **không** để trong thư mục skill. Bản trống: lệnh `tao-ho-so "<tên>" "<thư mục CAD>"`. Mọi số đo là mm.

## Lập hồ sơ cho dự án mới

1. `xem -p <hồ sơ> "<bản MEP>.dwg" --mat-bang <tầng>`: biết xref nào được chèn ở đâu, khối nào gộp cả tầng, lớp nào nhiều đối tượng.
2. Khai `plans`, `sources`. Chạy `ho-so`.
3. Khai `zones`. Bản điển hình có XCLIP thì `khung-cat` liệt kê sẵn ranh từng căn.
4. Khai một mục trong `sets`, `dung` rồi mở PDF xem. Đúng rồi mới khai cả loạt.

## Các mục

| Mục | Nghĩa |
|---|---|
| `name`, `issue`, `root` | Tên dự án, dòng ghi nguồn in trên bản vẽ, thư mục CAD gốc |
| `protected` | Thư mục không bao giờ được ghi vào |
| `ltscale` | LTSCALE của bản vẽ giao (mặc định 100). Nguồn khác LTSCALE được tự quy đổi |
| `plans` | `{"31-33": "Xref/....dwg"}`: mặt bằng kiến trúc từng tầng |
| `sources` | `{"P_37": {"file", "label", "explode", "skip_layers"}}`: `explode` là tên khối gộp cả tầng cần tách ra trước; `label` in ở dòng nguồn |
| `grid` | Trục dùng làm điểm gốc đối chiếu trong Revit. Bỏ trống thì lõi tự chọn giao điểm trục gần nhất. **Không** quyết định lưới trục vẽ trong khung: lưới đọc thẳng từ bản kiến trúc |
| `zones` | Ranh cắt, xem dưới |
| `pipe_layers` | Danh sách lớp ống cho kiểu chọn `pipe` |
| `rules` | Ghi đè luật mặc định (`RULES` trong `core\lpspec\xref\project.py`) |
| `sets` | Các bộ bản vẽ |

## Vùng cắt

```json
"zones": {
  "CH01":  {"poly": [[0,0],[8000,0],[8000,6000],[0,6000]]},
  "HL 37": {"rects": [[x0,y0,x1,y1]], "polys": [], "close": 350,
            "shafts": {"box": [x0,y0,x1,y1], "size": [280,3200], "near": 700, "grow": 180}},
  "CH02":  {"dwg": "ranh.dwg", "layer": "RANH-CAT", "at": [x,y]},
  "CH03":  {"clip": {"source": "M_DH", "insert": [x,y]}}
}
```

`shafts` tự tìm trục kỹ thuật (ô chữ nhật có hai đường chéo) nằm sát vùng rồi gộp vào. `"apart": true` giữ cả các mảnh rời, dùng khi trục kỹ thuật đứng tách khỏi hành lang; không khai thì chỉ giữ mảnh lớn nhất.

## Bộ bản vẽ

```json
"can-ho": {
  "folder": "TANG {level}/Căn {unit}", "file": "Căn {unit}", "xref": "KT {unit}", "title": "CĂN {unit} (TẦNG {level})",
  "systems": [["C","CẤP NƯỚC"],["T","THOÁT NƯỚC"],["A","ACMV"],["F","CHỮA CHÁY"]],
  "frame": {"cols": 2, "limits": "auto", "min": [18000,12000], "strip": 1000, "text": [550,320,180], "mark": [150,160], "layer": "KHUNG-4HE"},
  "sheet": {"tile": [2,2], "scales": [50,75,100,125], "border": [15,10,826,584], "strip": 40},
  "items": {
    "37/CH02": {"plan": "37", "zone": "CH02", "vars": {"level": "37", "unit": "D1 - CH02"},
      "pick": {"C": [{"src": "P_DH1", "at": [149393.8818, 2647.2026], "mode": "typ"},
                     {"src": "P_37", "at": "auto", "mode": "pipe", "layers": "cap", "optional": true}]}}
  }
}
```

- `at`: gốc của mặt bằng trong bản MEP, bằng điểm chèn xref mặt bằng. `"auto"` để lõi tự tìm; chèn nhiều chỗ thì lõi dừng và bảo ghi rõ.
- `limits`, `pitch`: `"auto"` hoặc bỏ `pitch` thì khung vừa nội dung, bước khung tròn 10 m. Hành lang nên khai cứng để mọi tầng cùng độ dời.
- Mục nào cũng có thể mang `frame` riêng, ghi đè `frame` của bộ. **Bộ đã giao và đã link Revit thì ghim `limits` và `pitch`** (ca thật: mọi căn đã giao đều ghim), để dựng lại từ bản mới vẫn đúng độ dời cũ. Nội dung vượt khung đã ghim thì `dung` nhắc.
- Nhiều dòng trong một hệ được vẽ chồng vào cùng khung.
- `frame.axes`: `"gon"` (mặc định) mỗi trục đi qua vùng một bóng và một đoạn ngắn, giao điểm gốc là một vòng tròn chữ thập, dùng để link Revit; `"day-du"` lưới chạy hết khung, bóng hai đầu, dùng khi in riêng; `false` không vẽ. Đổi kiểu lưới không đổi độ dời link.
- Tầng có **hai mặt bằng cấp thoát nước** (ca thật: ba tầng như vậy): phải mở cả hai rồi khai đúng bản cho từng hệ. Nhãn trục có khi nằm trong một khối lớn, đọc cả bên trong khối trước khi kết luận là thiếu.
- `compare` (tuỳ chọn): `ref`, `group`, `ignore_layers`, `scope`, `title`, `stem`, `counts` (`sys`, `name`, `unit`, `block`, `value` là biểu thức tìm), `notes` (tệp ghi chú cạnh hồ sơ).

## Kiểu chọn `mode`

| Kiểu | Dùng cho | Điểm chính |
|---|---|---|
| `typ` | Bản điển hình từng căn | Lấy đối tượng trong ranh, chữ và nhãn nối đường dẫn |
| `lev` | Lấy một căn từ bản cả tầng | Thêm: bỏ tuyến đi ngang, bỏ nhãn trục ở xa |
| `pipe` | Bổ sung ống chỉ có ở bản cả tầng | Chỉ lấy lớp trong `pipe_layers`, kèm nhãn trên ống; ống dài từ khu khác tới và kết thúc trong căn thì cắt tại ranh |
| `zone` | Hành lang, khu vực lớn | Mũi tên quyết định nhãn; nét dài cắt tại mép; `cls` chia hai hệ vẽ chung bản |

## Luật hay phải chỉnh

`cloud_layers`, `cloud_blocks`, `skip_layers`, `skip_blocks`, `skip_handles`: thứ không lấy. `cloud_mark`: chữ ở lớp mây khớp biểu thức này là dấu lần hiệu chỉnh, bỏ; chữ khác là ghi chú thiết kế, giữ. `cloud_keep`: lớp vẫn giữ dù vẽ bằng REVCLOUD (mặc định lớp có chữ PENDING, vì đó là vùng thiết kế chưa chốt). `reach`: mũi tên được cách mép vùng bao nhiêu, theo từng nguồn. `classes`: lớp và chữ nhận ra từng hệ khi hai hệ vẽ chung. `font_alias`: phông thiếu thay bằng phông nào. `arch_drop_layers`, `arch_off_layers`: lớp kiến trúc bỏ hẳn hoặc tắt. `grid_layers`: biểu thức nhận lớp trục (mặc định tên có TRUC, GRID, AXIS). `grid_min`: đường ngắn hơn số này không phải trục. `grid_label`: tên trục tìm quanh đầu đường trong khoảng này. `both_classes.text`: chữ của ghi chú chung cho cả hai hệ, nhận một chữ hoặc danh sách. `note_far`: ghi chú bằng chữ có mũi tên chỉ vào căn được lấy khi cách căn tối đa chừng này.
