# Bước `mat-bang`: đọc mặt bằng cơ điện theo căn

Đọc bản vẽ CAD hoặc PDF của một căn hộ thành một JSON nút + cạnh (tuyến từng hệ, cỡ, phễu, thông tắc, thiết bị, trục đứng, hướng chảy, mã tuyến, phòng, tường, chỗ đè), kèm ba bản vẽ SVG nền trắng. Bước này không gắn với một lượt so sánh hai bộ bản vẽ, nên không nằm trong `service.ORDER`; nó có kho riêng theo dự án và căn.

Đọc trước khi sửa: mục [Luật đọc bản vẽ](#luật-đọc-bản-vẽ) và cổng `cong/gauntlet_mat_bang.py`.

## Gọi

Tám thao tác, ba cửa, cùng tên và cùng tham số (`service.PLAN_OPS`; dòng lệnh sinh cờ từ chính chữ ký hàm).

| Thao tác | `service` | REST | MCP |
|---|---|---|---|
| đọc một căn | `plan_read` | `POST /v1/mat-bang/doc-can` | `qltk_plan_read` |
| đọc cả dự án theo tiến độ | `plan_project` | `POST /v1/mat-bang/doc-du-an` | `qltk_plan_project` |
| đọc lại căn đã cất | `plan_load` | `GET /v1/mat-bang/doc-lai` | `qltk_plan_load` |
| liệt kê căn | `plan_list` | `GET /v1/mat-bang/liet-ke` | `qltk_plan_list` |
| trùng làn, giao cắt, sát nhau | `plan_overlaps` | `GET /v1/mat-bang/cho-de` | `qltk_plan_overlaps` |
| trục đứng, hướng về trục | `plan_risers` | `GET /v1/mat-bang/truc` | `qltk_plan_risers` |
| ghép sơ đồ nguyên lý | `plan_link_schematic` | `POST /v1/mat-bang/ghep-so-do` | `qltk_plan_link_schematic` |
| học dấu hiệu ký hiệu | `plan_learn_symbol` | `POST /v1/mat-bang/hoc-ky-hieu` | `qltk_plan_learn_symbol` |

```powershell
& $lp mat-bang doc-can --source can.dwg --profile ho-so.json --project du-an-a --unit A-01
& $lp mat-bang doc-du-an --schedule tien-do.json
& $lp mat-bang cho-de --project du-an-a --unit A-01 --limit-mm 50
& $lp mat-bang hoc-ky-hieu --source can.dwg --profile ho-so.json --kind pheu --x 1200 --y 3000
```

Thử ngay không cần bản vẽ thật: `python scripts/tao_mau_mat_bang.py <thư mục trống>` sinh `can-mau.dxf`, `can-mau.pdf`, `so-do.pdf`, hồ sơ, bảng cỡ và tệp tiến độ mẫu.

## Tệp đầu vào

**Hồ sơ dự án** (JSON, để NGOÀI kho này): mọi thứ theo dự án nằm ở đây, mã không biết tên lớp nào. Trộn đè lên `profiles/mat-bang/mac-dinh.json` (ngưỡng mặc định kèm lý do). Mẫu đầy đủ: `profiles/mat-bang/mau.json`.

| Khoá | Nội dung |
|---|---|
| `khung` | lớp khung bộ môn, tiêu đề, điểm gốc; mẫu chữ mã căn, tầng, phép dời |
| `he[]` | mã hệ, bộ môn, mô tả, màu, `vai`, `luat` (lớp, màu ACI, màu RGB, kiểu nét, loại thực thể; luật khai trước thắng), `dn_lop_rx` khi cỡ nằm trong tên lớp, `net: "mep"` khi vẽ hai mép |
| `nhan` | mẫu nhãn cỡ ("DN trước, hệ sau" và ngược lại), đổi mã |
| `ky_hieu[]` | dấu hiệu hình: số thực thể từng loại, tổng dài, bán kính, khoảng cách; `chu` là chữ để đối chiếu |
| `thiet_bi[]` | từ khoá tên khối nền → bồn cầu, lavabo, bồn tắm, sen; hệ nhận nước; `gom_mm` |
| `mang` | bộ môn dựng mạng, hệ đổ vào phễu, hệ thông hơi, `doc` (dốc, mặc định 1 %) |
| `kien_truc` | nghĩa vùng HATCH, lớp bỏ qua, khối vỏ, cửa, vách kính, luật đặt tên phòng |
| `khoang_tran`, `tang_dien_hinh` | bộ môn của tầng trên, ghi chú đi trên sàn, tầng nào giống tầng nào (bắt buộc ghi `nguon`) |
| `chong_he`, `vat_the` | vật liệu giả định cho bản chồng, đường kính ngoài, ngưỡng, thứ tự giữ làn; ống gió, máy |

**Tệp tiến độ** (JSON, ngoài kho): `du_an`, `goc`, `ho_so`, `kho`, `bang_co`, `bang_mau`, `vat_lieu`, `can[]` gồm `ma`, `thu_muc` hoặc `tep`, `thu_tu`, `bat_dau`, `xong`, `truc`. Tên trục dùng chung lấy từ đây, không suy từ bản vẽ.

**Bảng cỡ** (JSON, truyền vào): `{"<vật liệu>": {"rule": …}}` là giữ DN thiết kế; `{"<vật liệu>": [{"role", "design_dn", "od_mm", "dn_pp", "status"}]}` là tra theo vai. **Bảng màu**: `{"override": {mã: màu}, "systems": [{"ma": "WP,WW", "mau"}]}`.

## Đầu ra

Kho mặc định `<LPSPEC_OUT>/mat-bang/<dự án>/`, đổi bằng `store`:

| Tệp | Nội dung |
|---|---|
| `<CĂN>.json` | tài liệu nút + cạnh |
| `<CĂN>.thoat.svg` | hệ thoát nước: mã tuyến, thiết bị, hộp trục, phễu, mũi tên dốc về trục, độ cao phải có thêm, tim bồn cầu |
| `<CĂN>.chong.svg` | chồng các hệ đúng đường kính ngoài: trùng làn khung đỏ có chữ, giao cắt chấm có số |
| `<CĂN>.khong-gian.svg` | phòng, tường, cửa, bê tông, hộp trục, hướng về trục |
| `<CĂN>.mang.json` | bản chép nét, ký hiệu ống của riêng bản vẽ đó, dùng để tách ống giữa các căn |
| `<CĂN>.khoang-ho.json` | tuyến (id, hệ, đường kính ngoài, tim, `z: null`), trùng làn, giao cắt, sát nhau cho lõi khoảng hở trong Revit |
| `chi-muc.json`, `TANG-<n>.md` | chỉ mục và bảng tầng của cả dự án; thêm bảng ống của ai, phép đo giữa hai căn (`giua_hai_can`), câu hỏi cho chủ dự án (`cau_hoi`) |

## Mô hình dữ liệu

JSON Schema: `profiles/mat-bang/mat-bang.schema.json`. `schema_version` theo ba số: thêm loại nút, loại cạnh, trường thì tăng số giữa; đổi nghĩa hoặc bỏ thì tăng số đầu. Người đọc phải bỏ qua thứ mình không biết.

- `id` băm từ nội dung (căn, loại, vị trí làm tròn 1 mm, hệ), không theo thứ tự hay thời gian. Đọc lại cùng tệp ra cùng `id`; sửa một nhãn chỉ đổi nút nhãn và cạnh của nó.
- Toạ độ là mm trên mặt bằng TOP: mỗi khung bộ môn đã dời về một gốc, phép dời nằm ở cạnh `doi_ve_goc` (`goc_revit` để null tới khi bước Revit đọc phép dời thật).
- `do_chac`: `do` là đọc thẳng, `suy` là suy ra. Mọi chỗ suy có lý do kèm theo.
- **Chỉ `doan_tuyen` là ống phải dựng.** Ống có trên bản vẽ nhưng căn khác dựng là `doan_tuyen_can_ben`; ký hiệu, đầu ống của căn khác là `ky_hieu_can_ben`. `thuoc_can` là căn DỰNG đoạn đó, hoặc null kèm câu hỏi; `chung_cua` liệt kê các căn có nước đi qua khi từ hai căn trở lên; `ve_tren_ban` là các bản vẽ có vẽ đoạn đó.
- Đoạn khuất dưới ký hiệu ngắt nét là `doan_tuyen` có `do_chac: suy`, `net_ve: null`; vẫn vào chiều dài, trùng làn, giao cắt.
- `chieu_dai_ve_truc`: đầu chưa nối tới trục có `toi_truc: false` và `cao_them_mm: null`.
- `dn_thiet_ke` chỉ có khi một nhãn gắn chắc vào đúng đoạn đó: có đường dóng, hoặc chữ song song với ống trong 250 mm. Nhãn xa hơn chỉ thành gợi ý. Đoạn khác là null và có `dn_goi_y` kèm nguồn: đoạn cùng vai nối liền, cỡ duy nhất của hệ trong căn, căn dùng chung trục, cỡ duy nhất ở các căn khác.
- `vai` suy từ mạng: `lavabo_ve_pheu`, `pheu_ve_pheu`, `pheu_ve_ong_chinh`, `pheu_tam_ve_ong_chinh`, `bon_tam_ve_ong_chinh`, `ong_chinh_wp`, `ong_sp`, `thong_hoi`. Không rõ thì null kèm lý do.
- `co_dung` chỉ có khi đã chọn vật liệu.
- Phễu là một loại nút `pheu`; FD, FT là `kieu`, `co_bay` là có đuôi bẫy hay không.

## Luật đọc bản vẽ

1. **Hình trước, chữ sau.** Ký hiệu nhận theo số thực thể, tổng dài, bán kính, không đổi khi xoay hay lật. Chữ chỉ đối chiếu: `nguon` là `hinh`, `ca_hai`; hình không chữ, chữ không hình, chữ sai kiểu đều thành cảnh báo.
2. **Phễu.** Ống đổ vào chạm tâm lưới; ống ra của phễu có bẫy bắt đầu ở đuôi bẫy. Tâm lưới là trung bình tâm các cung; trung vị toạ độ thì lệch khi ký hiệu xoay xiên.
3. **Ngắt nét.** Kéo dài ống qua ký hiệu ngắt tới đầu hở hoặc tâm phễu cùng hướng, không nối vào nút gần nhất. Phần khuất là ống thật, thành một đoạn suy.
4. **Trục đứng.** Đầu ống đứng thành cụm từ ba hệ. Đầu ống lẻ là của thiết bị; đầu ống mà mạng của nó không dẫn tới phễu, trục, thông tắc hay điểm trích thì để `chua_ro`, dù đứng cạnh thiết bị.
5. **Ống chính.** Từ thông tắc về trục, hai đoạn thẳng hàng qua mỗi nút, nhánh nhập xiên. Nhiều thông tắc thì chọn đường ít gãy nhất, bằng nhau thì thông tắc xa hơn. Đường chọn vẫn gãy thì cảnh báo `ong_chinh_gay`. Thiếu thông tắc thì suy theo hướng thẳng và cảnh báo `thieu_thong_tac`. Phễu không theo ống về được trục: `pheu_khong_ve_truc`.
6. **Mã tuyến.** Ống chính `WP-0`; nhánh `WP-1`, `WP-2`… theo thứ tự nhập từ thông tắc về trục; ống đổ vào phễu là cấp dưới của ống ra phễu đó (`WP-3.1` gần, `WP-3.2` xa). Trong một nhánh, ở mỗi nút ống thẳng hàng giữ mã, ống nhập xiên là nhánh con, dù ống xiên dài hơn. Hệ thông hơi không chia nhánh. Mạng riêng thứ hai của cùng hệ thêm chữ: `WPb-0`.
7. **Khoang trần tầng N.** Ống thoát là của tầng N+1, hệ khác là của chính tầng N. Mặt bằng thoát tầng N chỉ dùng thay tầng N+1 khi hồ sơ khai hai tầng giống nhau và ghi nguồn; không khai thì không chồng ống thoát với hệ khác, báo `thieu_dien_hinh`. Nhánh cấp nước mà đường dóng của ghi chú "trên sàn" chỉ tới thì nằm âm trong nền, tách khỏi khoang trần; phần còn lại vẫn tính.
8. **Chồng các hệ.** *Trùng làn*: song song trục X hoặc Y, mép–mép âm trên quãng chung từ 60: lỗi, kể cả khác cao độ; ống thoát giữ làn, hệ khác nhường (`giu_lan`). *Giao cắt*: được phép, chờ cao độ, kèm chênh tim tối thiểu = hai bán kính ngoài + khe + bảo ôn. *Sát nhau*: cảnh báo.
9. **Tường và phòng.** Tường là vùng HATCH khai trong hồ sơ, rồi cặp nét song song; nét mây sửa đổi nằm ở lớp bỏ qua. Phòng tô loang trên lưới 20 mm, bịt khe dưới 180. Tim thoát bồn cầu cách mặt tường sau 300, lệch quá 10 thì cảnh báo.
10. **Ống của căn nào.** Hai căn chung trục vẽ kèm ống của nhau. Đọc cả dự án thì bản nào trùng khít nhau (ống trùng từ 100 mm hoặc ba ký hiệu ống đứng trùng chỗ) được chồng thành một mạng, rồi đi ngược dòng: nước trong đoạn đến từ thiết bị của căn nào thì đoạn thuộc căn đó. Không gán theo bản vẽ. Đoạn nhận nước của nhiều căn mang `chung_cua`, căn có thứ tự tiến độ nhỏ nhất dựng, vai tính theo nước của mọi căn. Mã tuyến đánh sau khi tách, nên `WP-0` là ống chính của chính căn. Hệ chưa dựng mạng: cụm nét nằm trọn trong một cụm dài hơn trên bản kia thì của căn kia. Đọc lẻ một căn (`doc-can`) dùng lại các căn bên của lần đọc dự án gần nhất; căn chưa từng đọc trong dự án thì không tách được.
11. **Trục dùng chung.** Cụm trục của căn là cụm nhận nhiều ống của chính căn nhất. Hai căn cùng tên trục trong tiến độ mà đổ về hai cụm khác nhau thì không ghi cạnh `can_dung_truc`, nêu thành câu hỏi.
12. **Cao độ.** Mặt bằng không có: `tran_z`, `day_san_z`, `day_dam_z`, `z` là null kèm lý do. Không điền số quen dùng.

## Lõi cũ được gọi

| Lõi | Dùng cho | Nơi gọi |
|---|---|---|
| `engines._maiyulao` | đọc DWG, DXF không mở AutoCAD; đổi DWG sang DXF tạm để lấy kiểu nét | `plan_source.from_cad`, `layer_table` |
| `extract.read_page`, `fastpdf.segments`, `electrical.clusters` | chữ có toạ độ, nét thẳng, gom nét cong thành cụm đóng vai khối | `plan_source.from_pdf` |
| `caddiff.clean_text` | bỏ mã MTEXT, giải mã VNI (chỉ khi chữ còn trong bảng 8 bit) | `plan_source.clean_text` |
| `systems.resolve_code`, `flow_of_description` | nghĩa mã hệ trong nhãn; mã lạ thì cảnh báo và đề xuất | `mep_plan._codes` |
| `equipment.read_sheet` | mã thiết bị ghi bằng chữ | `mep_plan._tags` |
| `symbols.groups_of` | hình lặp lại chưa có dấu hiệu, để người dùng chỉ và học | `mep_plan._unknown_shapes` |
| `fittings.items_of`, `settings` | co, tê, côn suy từ mạng; bảng đường kính ngoài | `mep_plan._fittings`, `_routes` |
| `electrical_shop.split_faces`, `electrical_route.crossings`, `summary` | chỗ xuyên tường, vuông góc hay xiên | `plan_space.build` |
| `twoedge.centerlines` | ống gió vẽ hai mép rời | `plan_clearance.shapes` |
| `riser_stack.read_pdf`, `level_rank` | trục trên sơ đồ nguyên lý | `plan_store.link_schematic` |
| `parallel.pool` | chạy nhiều căn, số tiến trình theo bộ nhớ còn trống | `plan_store.run_project` |

`splitpdf` chỉ có hàm dựng PDF hai bên, không có hàm đọc, nên bước này không gọi. Mã mới: `mep_plan` (ghép các phần), `plan_source`, `plan_symbols`, `plan_network`, `plan_share`, `plan_clearance`, `plan_space`, `plan_graph`, `plan_view`, `plan_store`.

## Giới hạn

- Đường PDF chỉ thử trên PDF mẫu còn màu theo hệ. PDF xuất từ mô hình 3D vẽ ống bằng hai mép và mảng tô thì chỉ đọc được nhãn.
- Mạng, hướng, vai mới dựng cho bộ môn khai ở `mang.bo_mon`. Hệ khác có nét, cỡ, khoảng hở.
- Phòng nối nhau qua cửa kính không vẽ ngưỡng thì gộp làm một.
- Tách ống giữa hai căn cần hai bản cùng toạ độ. Căn vẽ lật gương hoặc đặt chỗ khác thì chỉ đối chiếu được khoảng cách giữa các trục, và có câu hỏi kèm.
- Ống gió hai mép, ống gió đứng vẽ chéo và thiết bị gió chưa tách theo căn.
- Dầm chưa đọc; hồ sơ khai `lop_dam_rx` chỉ được ghi lại trong tóm tắt.
- Bản chồng chưa cộng bảo ôn, trừ khi khai `chong_he.bao_on_mm`.

## Kiểm

`python cong/gauntlet_mat_bang.py`: đọc bản vẽ mẫu tổng hợp có đáp án tính tay, 18 ca, rồi phá thử 67 cách; mã thoát 0 khi mọi ca đạt và mọi cách phá bị bắt. Một ca: `--ca nen`. Một cách phá: `--pha ngat-net-nut-gan-nhat`.
