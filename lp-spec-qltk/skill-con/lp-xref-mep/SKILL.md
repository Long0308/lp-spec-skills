---
name: lp-xref-mep
description: Skill con của lp-spec-qltk, chạy thẳng trên lõi của skill đó. Tách, dựng và cập nhật xref CAD cho hồ sơ MEP trên AutoCAD chạy ngầm. Ba việc chính - (1) mặt bằng tổng thể từng tầng dạng link xref sống hoặc bản độc lập, và rà bản phát hành mới xem đúng những bộ nào phải dựng lại; (2) mỗi căn hộ một DWG chứa 4 hệ (cấp nước, thoát nước, ACMV, chữa cháy) trong 4 khung cùng một xref kiến trúc chỉ còn căn đó, đặt tên để link Revit đúng vị trí; (3) hành lang từng tầng 10 hệ một DWG, kèm so sánh các tầng giống khác nhau ra Excel và PDF. Khung nào cũng có lưới trục rút gọn đọc từ bản kiến trúc và một điểm gốc để đối chiếu khi link Revit. Có kiểm độc lập từng đối tượng, tự báo ghi chú thiết kế chưa được lấy, không ghi đè, gọi được qua dòng lệnh, Python API, MCP. Dùng khi nghe "/lp-xref-mep", "xref cad", "làm xref", "xref căn hộ", "xref hành lang", "tách căn hộ", "tách xref", "xref kiến trúc", "4 hệ 1 căn", "chia 4 khung", "căn TYPE", "hành lang các tầng", "so sánh hệ hành lang", "cập nhật xref", "bản phát hành mới thì căn nào phải làm lại", "link Revit theo căn", "lưới trục", "thiếu ghi chú", "tách bản vẽ theo hệ".
---

# lp-xref-mep: từ mặt bằng cả tầng ra từng bộ bản vẽ sạch, và biết bộ nào phải làm lại

Mọi đối tượng trong bộ giao đi ra từ bản vẽ nguồn bằng lệnh AutoCAD thật, rồi được đọc lại và so từng cái với nguồn. Không bước nào để mô hình ngôn ngữ đoán hay vẽ thêm. Lõi không chứa tên tầng, tên căn: mọi thứ của dự án nằm trong **một tệp hồ sơ JSON**, để ngoài thư mục skill.

Đây là **skill con** của `lp-spec-qltk`: mã nằm trong lõi của skill đó (`core\lpspec\xref`), thư mục này chỉ có hướng dẫn và lệnh gọi. Người dùng nói tới xref CAD thì dùng ngay các lệnh dưới đây, không viết script AutoCAD hay ezdxf mới. Muốn **so hai bộ phát hành để tìm thay đổi thiết kế** thì dùng `/lp-spec-qltk`; skill này **làm ra** bản vẽ và giữ chúng khớp với bản phát hành mới.

Xem [luồng dữ liệu, vai trò của Rust, bộ nhớ đệm và cách kiểm](../../references/kien-truc-loi.md#xref-dataflow) khi cần giải thích kiến trúc hoặc đo thời gian dựng.

## Khi người dùng gọi

1. Chạy `kiem-may`: thấy AutoCAD chưa, có sẵn hồ sơ dự án nào.
2. Đã có hồ sơ của dự án: chạy `ho-so`, rồi làm đúng việc được yêu cầu. Người dùng chưa nói tầng, căn thì hỏi đúng một câu: "Làm căn nào, tầng nào? Hay hành lang tầng nào?"
3. Chưa có hồ sơ: hỏi thư mục CAD của dự án, chạy `tao-ho-so`, rồi lập theo [references/ho-so-du-an.md](references/ho-so-du-an.md). Gốc toạ độ, ranh căn phải đọc từ bản vẽ (`xem`, `khung-cat`), không đoán.

## Lệnh chung

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "<skill>\scripts\xref.ps1" <lệnh> -p <hồ sơ> ...
```

Lệnh tự tìm lõi `lp-spec-qltk`. Gọi thẳng lõi cũng được, cùng tham số: `lpspec.ps1 xref <lệnh> …`; REST `/v1/xref/<lệnh>`; MCP `qltk_xref_*`.

Thêm `--json` để đọc kết quả bằng máy. Mã thoát 0 đạt, 1 có mục hỏng, 2 lỗi hồ sơ hoặc thiếu AutoCAD. Việc nhiều mục thì chạy nền rồi chờ báo xong.

| Người dùng muốn | Lệnh |
|---|---|
| Máy này chạy được chưa | `kiem-may` |
| Hồ sơ dự án có gì, có sai gì | `ho-so -p du-an-a` |
| Danh sách mục và mục nào đã giao | `liet-ke -p du-an-a can-ho "31-33/*"` |
| Căn hộ 4 hệ trong 1 bản vẽ | `dung` rồi `kiem` rồi `giao`, bộ `can-ho` |
| Hành lang các tầng | như trên, bộ `hanh-lang` |
| So hành lang các tầng | `so-sanh -p du-an-a hanh-lang` (đã `dung` trước) |
| Mặt bằng tổng thể một tầng | `mat-bang -p du-an-a 37 --bo can-ho`, thêm `--doc-lap` nếu cần gửi đi một tệp |
| Có bản phát hành mới | xem mục dưới |
| Dự án khác | `tao-ho-so`, rồi [references/ho-so-du-an.md](references/ho-so-du-an.md) |

## Luôn theo thứ tự này

1. `ho-so`: đọc hết dòng `SAI` và `Cần xem` trước khi dựng.
2. `dung <bộ> <mục>`: thành phẩm nằm trong thư mục làm việc, **chưa** vào hồ sơ dự án. Làm thử một mục trước khi làm cả loạt.
3. Mở PDF trong thư mục `tam` của ít nhất một mục mỗi loại, nhìn bằng mắt: hệ có khớp kiến trúc không, có nhãn của căn bên cạnh không.
4. `kiem <bộ> <mục>`: phải ĐẠT. Chưa đạt thì `giao` tự từ chối. Đọc cả dòng `xem lại N ghi chú trong vùng không lấy`, xem mục dưới.
5. `giao <bộ> <mục> --thu`: đọc danh sách tệp sẽ chép cho người dùng, rồi mới `giao`.

Ranh giới an toàn, không nới:

- Không ghi vào thư mục khai trong `protected`, kể cả khi có `--thay`.
- `--thay` chỉ dùng khi người dùng đồng ý thay tệp đã giao. Bản cũ được cất trong `sao-luu`.
- Tệp đang mở trong AutoCAD thì lệnh dừng. Báo người dùng đóng, không tự đóng AutoCAD của họ.
- Lõi không có lệnh xoá. Cần dọn thư mục cũ thì hỏi người dùng.

## Đủ ghi chú và đủ lưới trục

`kiem` liệt kê mọi chữ, nhãn nằm trong vùng hoặc có mũi tên chỉ vào vùng mà không khung nào lấy. Không tính là hỏng, nhưng phải giải thích được từng cái:

- Chữ `FT`, `DN15-HW` sát ranh căn: thuộc nét ống gần nhất, thường là của căn kế bên. Đúng ý.
- Nhãn trục đứng (`DN100|SP-H.09`) đứng xa căn: thuộc bộ hành lang. Tìm nó trong bộ hành lang cùng tầng, có là đúng.
- Còn lại là sót thật: xem lại `pick` của hệ đó, `reach`, `both_classes`, hoặc dòng `cls` khi một mặt bằng cấp nước vẽ kèm trục thoát nước.

Mặc định là **lưới rút gọn** để link Revit: Revit đã có Grid của nó, bản vẽ chỉ cần đủ để đối chiếu. Mỗi trục đi qua vùng có một bóng trục và một đoạn ngắn sát mép; giao điểm gốc là một vòng tròn chữ thập ở lớp `DIEM-GOC-REVIT`, bắt điểm vào đó để soát link. Cần lưới chạy hết khung thì đặt `"axes": "day-du"` trong `frame`. Bộ đã giao trước khi có kiểu này vẫn kiểm được như cũ.

Lưới trục đọc thẳng từ lớp trục của mặt bằng kiến trúc, vẽ thành khối `LUOI-TRUC` chèn vào từng khung, lớp `LUOI-TRUC` (nét) và `TEN-TRUC` (bóng trục, tên). Tắt hai lớp này nếu cần bản sạch. `kiem` so lại vị trí và tên trục với bản kiến trúc.

## Có bản phát hành mới

```text
1. Trên hồ sơ CŨ, làm một lần:   moc -p du-an-a
2. Trỏ sang hồ sơ mới:           cap-nhat -p du-an-a --root "<thư mục CAD mới>"
3. Mở ra-ban-moi.html, xem từng bộ bị đổi: hệ nào, thêm bớt gì, kiến trúc đổi chỗ nào
4. Sửa root, issue trong hồ sơ JSON; sửa tên tệp nào tư vấn đã đổi
5. dung, kiem, giao --thay ĐÚNG những bộ được liệt kê
6. cap-nhat -p du-an-a --chap-nhan   (lấy bản mới làm mốc cho lần sau)
```

So theo nội dung nhìn thấy, nên tư vấn chỉ lưu lại tệp thì không báo nhầm. **Chưa có mốc thì không thể biết bản mới khác gì**: nếu hồ sơ dự án chưa ghi mốc, đề nghị người dùng ghi ngay trên bản hiện có.

## Bố cục bộ giao

- Một thư mục mỗi mục: `Căn A1\Căn A1.dwg` và `Xref\KT A1.dwg`. Chép đi phải chép cả thư mục.
- Khung đầu nằm đúng toạ độ kiến trúc. Mỗi khung in sẵn độ dời link Revit (`DỜI LINK X = ..., Y = ...`) và một điểm gốc trục để đối chiếu. `X`, `Y` là số phải cộng vào vị trí link.
- Tên trùng mà nội dung khác nhau giữa các nguồn được đổi thành `<tên>-<khoá nguồn>`; mọi thứ khác giữ tên gốc.

## Trước khi sửa lõi

Đọc [references/bai-hoc.md](references/bai-hoc.md): các lỗi đã xảy ra thật và chỗ xử lý trong mã. Hàm cho mã khác gọi: [references/core-api.md](references/core-api.md). Sửa xong chạy `python cong/gauntlet_xref.py` ở thư mục `lp-spec-qltk`, phải đạt hết.

## Chưa làm được, nói thẳng với người dùng

- Chưa thử link vào Revit thật; độ dời đã tính và in sẵn, người dùng cần kiểm một căn trước khi làm loạt.
- Bản nguồn không chèn thẳng xref mặt bằng thì gốc toạ độ phải khai tay. Khi `cap-nhat`, nhóm này cần nhìn ảnh in.
- Lõi giữ nguyên nội dung gốc, kể cả chỗ tư vấn vẽ sai. Chỗ nghi sai thì ghi vào tệp ghi chú để hỏi thiết kế.
- Bảng ghi chú chung đặt ngoài mặt bằng (GENERAL NOTES, bảng độ dốc) không vào khung nào. Cần thì mở bản nguồn.
- Nhận xét trong bảng so sánh lấy từ tệp `*.ghi-chu.json` do người viết. Không có tệp đó thì lõi chỉ nêu số đếm.
