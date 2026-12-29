# Bài học: lỗi đã xảy ra thật và chỗ xử lý trong lõi

Đúc kết từ việc dựng cả trăm căn và hành lang của một công trình cao tầng (tháng 12/2026). Tên tệp mã ở cuối mỗi mục nằm trong `core/lpspec/xref`. Đọc trước khi sửa mã.

## Ghép nhiều nguồn vào một tệp

1. **Tên trùng, nội dung khác.** AutoCAD giữ định nghĩa vào trước và lặng lẽ bỏ định nghĩa vào sau: khối `gv`, `RISER`, `CHECK-VALVE`, kiểu chữ của hai bản hiện sai hình mà không báo gì. So chữ ký nội dung rồi đổi tên trước khi ghép. `names.py`
2. **Kiểu chữ `Standard`** bản nào cũng có và bản nào cũng khác. Luôn nhân bản thành `Standard-<nguồn>` và đổi cả chữ trong khối. `names.commands`
3. **Khối động có khối cha vô danh** bị thay bằng khối giống tên của bản khác. Gỡ liên kết `AcDbRepData` trước khi WBLOCK. `parts._static`
4. **LTSCALE khác nhau** (bản 50, bản 100): nét đứt dày gấp đôi. Nhân hệ số nét từng đối tượng, trả lại sau khi cắt. `parts._script`
5. **Phông thiếu trên máy** (`arial_0.ttf`): AutoCAD thay phông khác, bề rộng chữ lệch. Khai `font_alias`.
6. **Layout thừa `Layout1`** không hiện trong danh sách bình thường, phải xoá qua từ điển layout. Audit lần đầu có thể sửa vài lỗi, lần hai phải bằng 0. `build._script`

## Chọn đối tượng

7. **Nhãn nằm ngoài căn nhưng thuộc căn, và ngược lại.** Mũi tên của đường dẫn quyết định, không phải vị trí chữ. Mũi tên được cách mép vài trăm mm tuỳ thói quen vẽ từng bản (`reach`). `pick._zone`
8. **Một nhãn là nhiều mảnh rời** (khung, 2 đến 3 dòng chữ). Lấy một mảnh thì phải lấy đủ các mảnh chạm nhau.
9. **Nhãn không có đường dẫn** (mã FCU đặt cạnh máy) phải khai riêng trong `extra_tags`.
10. **Mây hiệu chỉnh nằm ở lớp 0 trong khối tên vô nghĩa** (`A$C...`). Nhận theo dấu `RevcloudProps` AutoCAD ghi trong đường, không theo tên lớp.
11. **Đừng nhận mây bằng hình dạng.** Ống gió mềm cũng là chuỗi cung tròn; luật "nhiều cung liên tiếp là mây" từng xoá mất 5 ống mềm mỗi tầng. Nay chỉ nhắc `nét lượn sóng`, người xem quyết định.
12. **Vùng "PENDING" vẽ bằng REVCLOUD** là thông tin thiết kế chưa chốt, phải giữ (`cloud_keep`).
13. **Tuyến đi ngang qua căn** ở bản cả tầng không thuộc căn. Kiểu `lev` bỏ nét dài có dưới 25% nằm trong căn.
14. **Cấp nước và thoát nước vẽ chung mặt bằng.** Chia theo lớp ống gần nhất, chữ trên nhãn và nhóm nhãn đứng cạnh nhau. Ghi chú chung thì cho vào cả hai (`both_classes`).
15. **Bản điển hình vẽ căn trên nền mặt bằng tầng khác.** Gốc toạ độ phải lấy theo ô vẽ đó, không theo tầng đang làm.

## Xref kiến trúc

16. **Khối vắt qua ranh** phải tách từng lớp cho tới khi hết khối vắt, rồi mới cắt nét. Hatch cắt bằng phép giao đa giác. `arch.py`
17. **Kiến trúc in ra đen** khi nét nằm lớp 0. Xref đặt trên lớp `KT-XREF` xám, nét 0,09.
18. **Trạng thái lớp tắt** của bản gốc phải đi theo, nếu không nét ẩn hiện ra.
19. **Đường dẫn xref tương đối** chỉ ghi được khi tệp có thật ở đúng chỗ tương đối đó lúc chạy lệnh. Dựng tạm phải bày đúng cây thư mục. `floor.py`

## AutoCAD ngầm

20. **Tệp `.scr` chỉ nhận ASCII.** Chữ có dấu đi qua `(chr n)`. `cad.lit`
21. **Dòng lệnh quá dài bị cắt.** Chia danh sách handle 40 cái, điểm 10 cái một dòng.
22. **Quá 7 phiên cùng lúc** thì có phiên tự thoát giữa chừng mà không báo lỗi. Kết quả chỉ tính khi thấy dấu `LPX-DONE`; phiên tự thoát được chạy lại đúng một lần.
23. **Không đụng phiên AutoCAD người dùng đang mở.** Chỉ dừng đúng tiến trình do lõi tạo ra.
24. **Tệp đang mở vẫn chép được để đọc**, nhưng không ghi đè được.

## Đo và kiểm

25. **Bộ kiểm cũng có thể sai.** Ba lần báo hỏng giả: điểm chèn chữ canh giữa do AutoCAD tính lại theo phông (so điểm canh); đường tự chồng lên chính nó bị phép giao gộp mất đoạn (cộng từng đoạn); đường kích thước được AutoCAD vẽ lại khi tách khối (không so nét của nó). Thấy báo hỏng thì xem tận nơi rồi mới kết luận bên nào sai.
26. **Bộ kiểm chỉ đáng tin khi đã bắt được lỗi cố tình cài vào.** `cong/gauntlet_xref.py` có 15 lỗi như vậy.
27. **So bản phát hành theo nội dung**, không theo ngày giờ, mã băm hay handle.
28. **Phần trăm trùng khớp đo trên nét vẽ**, chữ đếm riêng. Vùng dài thêm ở một số tầng không được tính vào phần trăm.

## Giao hồ sơ

29. Một mục vướng thì không chép mục nào, tránh giao nửa bộ.
30. Đường dẫn dự án rất dài: quá 250 ký tự thì Revit và AutoCAD hay lỗi.
31. Người dùng đã sửa tệp sau khi giao thì tệp đó là của họ: không ghi đè khi chưa hỏi.

## Lưới trục, ghi chú (bổ sung sau khi người dùng soát bộ hành lang)

32. **Bộ kiểm cũ chỉ so thứ đã lấy, không hỏi còn gì chưa lấy.** Bộ hành lang giao lần đầu thiếu thật: một cụm trục (nhãn và ống đứng) ở mọi tầng vì vùng cắt chưa phủ tới; một ghi chú chờ kiến trúc; 10 vùng PENDING. Nay `check.missed` quét ngược từ bản nguồn, và soát cả tầng một lượt: nhãn nào không khung nào lấy.
33. **Nhãn có khi nằm trong một khối lớn** (ca thật: một khối `A$C...` chứa 33 nhãn trục). Chỉ đọc lớp ngoài sẽ tưởng là thiếu rồi lấy thêm lần nữa từ bản khác. Đọc cả bên trong khối trước khi kết luận.
34. **Chữ sát ranh căn** (dưới 100 mm) thuộc căn có nét ống gần nó nhất, không thuộc căn chứa tâm chữ. `pick._unit`
35. **Ghi chú chữ ở xa mà mũi tên chỉ vào căn** thì lấy, nhưng nhãn trục đứng dạng khối ở xa thì để cho bộ hành lang.
36. **Khối tách ra thì nét lớp 0 phải theo lớp của khối cha**, nếu không giàn thép, cửa mất màu, mất kiểu nét. `arch.py`, hàm `xp`
37. **Lưới trục vẽ lại từ số đo của bản kiến trúc**, không cắt nét có sẵn: nét gốc dài quá khung và bóng trục nằm ngoài khung. Bóng trục trượt vào trong để không đè ghi chú. `grid.place`
38. **Đổi cỡ khung là đổi độ dời link Revit.** Bộ đã giao được ghim khung; nội dung vượt khung thì nới về phía không làm đổi bước khung.
39. **AutoCAD tự ngắt dòng lại MTEXT** khi lưu. So chữ thì bỏ qua chỗ xuống dòng.
40. **Đường tự chồng lên chính nó** (ống gió mềm, dây đèn) đưa vào phép giao của shapely sẽ vỡ thành nhiều mẩu, mẩu dưới 50 mm bị bỏ, ống mềm mất một bên. Đo và cắt theo từng đoạn, giữ thứ tự: `geom.inside`, `geom.cut`.
41. **Bộ kiểm phải tự tính lại từ bản nguồn**, không dùng danh sách nét cắt của bước dựng. Lỗi 40 từng qua kiểm vì hai bên cùng dùng một danh sách.
42. **Khối động có phần ẩn.** Khung bao tính cả phần ẩn làm máy FCU của căn khác lọt vào khung. Xét phần nhìn thấy (`vb`).
43. **Khung bao có khi sai hẳn** (khối van rộng 340 m). Đừng để một khung bao quyết định cỡ khung bản vẽ.
44. **Trục kỹ thuật có thể đứng rời khỏi hành lang** (ca thật: trục nằm giữa một căn). Khai `apart` cho vùng để giữ cả mảnh rời.
45. **Ống từ hành lang vào căn là của cả hai.** Trước đây hành lang cắt tại ranh còn căn thì bỏ vì ống dài quá, nên mất đoạn giữa. Nay ống kết thúc trong căn được cắt tại ranh và giữ phần trong căn. `pick._pipe`
46. **Dựng lại bộ đã giao thì so từng đối tượng với bản đã giao** trước khi thay: thứ gì mất đi phải giải thích được.
47. **Tắt khác đóng băng.** Khối chèn ở lớp tắt (hoặc `Defpoints`) mà ruột nằm lớp khác thì AutoCAD vẫn hiện: 13 van chặn, 9 đèn chỉ hướng nằm kiểu đó. Lớp đóng băng mới ẩn cả khối. `pick.hidden`
48. **Lớp mây hiệu chỉnh có khi chứa ghi chú thiết kế** ("PIPE THROUGH BEAM"). Chỉ bỏ mây và dấu lần hiệu chỉnh, giữ chữ có nghĩa. `cloud_mark`, `pick.mark`
49. **Khung bao tính nhanh của vòng tròn trong khối xoay sai vài mm.** Bộ kiểm so thêm điểm chèn và khung nét nhìn thấy, không nới dung sai.
50. **Lưới đầy đủ làm rối bản dùng để link Revit** (người dùng soát căn in thử 29/12/2026): trục chạy hết khung, bóng hai đầu, chữ tên giao điểm đè lên ghi chú miệng gió, và chồng lên Grid có sẵn của Revit. Mặc định đổi sang lưới rút gọn. `grid.place_short`
51. **Máy không có phông của đơn vị thiết kế thì ghi chú tiếng Việt hiện mã VNI** (`OÁNG GIOÙ`): nội dung chữ vẫn đúng như bản nguồn. Chép phông `.shx` của đơn vị thiết kế vào thư mục Fonts của AutoCAD, đừng sửa chữ.
52. **Nhãn MULTILEADER giữ kiểu chữ bằng tham chiếu, không bằng tên.** Bước tách `Standard` theo từng nguồn chỉ đổi TEXT, MTEXT, ATTRIB nên chữ của nhãn mũi tên lấy kiểu `Standard` của khung: sai phông mà bộ kiểm không thấy, vì khung cũ tình cờ có cùng bề rộng chữ. Lộ ra khi đổi khung A1. Nay đổi cả tham chiếu trong MULTILEADER và MLEADERSTYLE, và bộ kiểm so kiểu chữ của nhãn. `names.commands`, `geom.leader_style`
