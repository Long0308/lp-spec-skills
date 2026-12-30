# Kế hoạch dựng thoát nước cho cả căn (WF-01)

Đi từ JSON đọc CAD của một căn tới danh sách lệnh dựng có thứ tự, rồi chạy danh sách đó qua REST. Lập kế hoạch không cần Revit.

## Vẽ gì trước, vẽ gì sau

WF-01 sinh kế hoạch chi tiết cho thoát nước. Bảng này đặt kế hoạch đó trong quy trình phối hợp cả căn. Một DOT giữ cổng Revit. Các DOT còn lại tính tuyến, kiểm CAD và đối chiếu kết quả trên cùng một lần đọc.

| Thứ tự | Công việc | Điều kiện chuyển bước |
|---|---|---|
| 1 | Đọc mặt bằng, cao độ và bộ tờ mẫu. Tạo view cha, Dependent, link nền kiến trúc và bốn khung hệ, crop, xoay, Zoom to Fit, keyplan. | Đúng tệp, tầng, tỷ lệ, chủ view. Gốc và hướng từng link khớp nét CAD và lưới thật. |
| 2 | Định vị thiết bị, FCU, quạt, cửa gió, đầu phun, phễu và thiết bị vệ sinh. Chừa chỗ cho ống gió, cửa thăm và bảo trì. | Tách riêng tâm CAD, điểm đặt family, cổng nối và cao độ trần. Chưa có cao độ thì để trống. |
| 3 | Đối chiếu nhãn trục và cỡ từ mặt bằng riser với sơ đồ nguyên lý. Kiểm lỗ sàn và đoạn cũ trước khi dựng từng đoạn đứng giữa hai Level rồi ra đầu chờ. | Đủ chỗ cho phụ kiện, bọc và dốc. Lưu cổng hai đầu. Không gộp trục theo tên trong bảng tiến độ. |
| 4 | Dựng VP phẳng, WP rồi SP. Trong từng hệ xác định tuyến chính từ trục ngược lên, dựng tuyến chính rồi nhánh, Y, bẫy, CO và đầu nối. RP kiểm riêng. | Gửi điểm 03.50 từ đầu xa về trục, 03.32 dựng thử cùng dữ liệu. WP và SP dốc 1% về trục, lơi và Y 45°. Kiểm OD thực, chiều chân lơi, hướng, cao độ và cổng sau dựng. |
| 5 | Phối hợp các tuyến còn lại. Đặt máy và cửa gió theo cao độ đã kiểm, gió chính rồi nhánh, nước lạnh và nước ngưng. Cấp nước nhường thoát. FP từ ống chính qua nhánh tới từng đầu phun. | Kiểm khoảng hở theo toàn tuyến và giao cắt giữa các hệ. Chỉ dùng co sát máy theo chi tiết bẫy nước ngưng, tuyến dốc sau bẫy dùng lơi. |
| 6 | Đọc lại ID, thông số, kết nối, va chạm và phần tử trùng. Kiểm mặt bằng, keyplan, cắt, 3D, DIM, TAG và bản in. | Chạy lại phải giữ ID không đổi. Tách kết quả preview, dựng thử đã lùi và phần tử còn thật sau ghi. |

```text
JSON đọc CAD ─┐
thông số ─────┼─ lap_ke_hoach.py ─→ kế hoạch JSON ─┬─ ve_ke_hoach.py ─→ trang xem (mặt TOP)
cao độ Revit ─┘        ↑                           └─ chay_ke_hoach.py ─→ log, trạng thái từng bước
                       └──────── --ghi-cao-do ─────────────┘
```

## Chạy

```powershell
python -X utf8 lap_ke_hoach.py --can can.json --thong-so thong-so.json --can-ke canh.json --ra ke-hoach.json
python -X utf8 ve_ke_hoach.py  --ke-hoach ke-hoach.json --can can.json --bang-mau bang-mau-he-thong.json --ra ke-hoach.html
python -X utf8 chay_ke_hoach.py --ke-hoach ke-hoach.json --base http://127.0.0.1:<cổng> --log <thư mục> --expect-doc "<tên>" --expect-path "<đường dẫn RVT>" --chi DOC-03 --ghi-cao-do cao-do.json
python -X utf8 lap_ke_hoach.py ... --cao-do cao-do.json          # lập lại khi đã có cao độ
python -X utf8 lap_tang.py --tang tang.json --ra <thư mục>       # nhiều căn, ống và trục vẽ trùng chỉ dựng một lần
python -X utf8 tu_kiem.py                                        # ca tính tay, máy chủ giả, phá thử
python -X utf8 doi_chieu_cs.py 200                               # so luat.py với DrainageRules.cs
```

Đầu vào `--can` là tài liệu `lp-spec-qltk/mat-bang` 1.x. Để kế hoạch và thông số dự án ở ngoài kho này.

| Tệp | Việc |
|---|---|
| `luat.py` | bản offline của công thức trong `DrainageRules.cs`; đổi bên đó thì `doi_chieu_cs.py` báo lệch |
| `mang.py` | ghép đoạn CAD thành ống liền: qua Y đi theo hai cổng thẳng hàng |
| `vi_tri_cad.py` | API `bo_sung_vi_tri(raw, graph)` và CLI `--raw --can --ra` bổ sung vị trí ứng viên đầu phun, miệng gió, quạt, FCU từ raw cùng SHA với graph. Giữ điểm chữ tách khỏi tâm hình, giữ Z trống và nguồn handle. |

| `cao_do.py` | giải cao độ xuôi dòng |
| `lap_ke_hoach.py`, `kiem.py` | các bước, trạng thái, phép kiểm |
| `chi-tiet-lenh.json` | từng loại chi tiết → lệnh ghi, lệnh xem trước, phần thiếu |
| `lap_tang.py` | nhiều căn của một tầng: chủ của ống vẽ trùng là `thuoc_can`, không có thì là căn có thiết bị đổ vào ống đó |
| `chay_ke_hoach.py` | chạy, dừng, chạy tiếp |

## Thông số

`doi_chieu_vi_tri(truoc, sau)` ghép snapshot bằng căn, hệ khung ACMV/FP, loại và handle. Kết quả gồm `giu`, `chua_co`, `can_kiem_doi`, `khong_con_trong_nguon`, `mo_ho`. Khóa trùng hoặc thiếu không được tự ghép. `vi_tri_cad.hien_hanh` và `them` giữ tập ID ứng viên hiện hành, `them_luot_nay` chỉ các node vừa thêm. Graph giữ node lịch sử khi ký hiệu mất hoặc thay đổi. Nguồn đổi SHA luôn cần kiểm lại. Các nhóm ACMV chưa xác nhận hệ SA/RA/EA riêng.

| Khoá | Bắt buộc | Nghĩa |
|---|---|---|
| `vat_lieu` `{"WP","SP"}` | có | `PP` hoặc `uPVC`, do người dùng chọn. Thiếu thì từ chối (`material_required`) |
| `cum_truc` `[số]` | khi căn có nhiều cụm trục | cụm nhận ống. Chưa điền thì mọi lệnh ghi ở trạng thái `cho_nguoi_chot` |
| `co_da_xac_nhan` `true` hoặc danh sách id đoạn | trước khi ghi | người đã duyệt các cỡ suy ra ở `co_can_xac_nhan`. Đoạn có cờ `suy` hoặc không có nhãn gắn đúng đoạn đều tính là suy ra |
| `cho_chot` | không | câu hỏi thêm cho chủ dự án: `[{ma, cau_hoi, chan, tam_tinh, cach_chot}]`, `chan: true` thì chặn ghi thật |
| `link_check` | khi dùng module 10 | Phản hồi JSON đầy đủ của `cad_reader.link_check` (10.12) sau khi xác định link qua 10.10. Bộ chạy đọc lại 10.04, đối chiếu khóa đọc và SHA-256 các tệp nguồn, rồi kiểm lại 10.12 về căn, tài liệu, view, đường dẫn link, khung và vị trí mỗi lần mở hoặc chạy tiếp. |
| `cad_store` | khi dùng kho riêng | Đường dẫn kho đã dùng để đo 10.12. Bỏ trống để dùng kho mặc định. |
| `phep_doi` `{goc_mm, truc_x, truc_y}` | thông số cũ | Chỉ dùng cho phép dời thô của link đặt theo khung THOAT. Không điền cùng `link_check`. Đưa `top_ra_revit` vào đây sẽ trừ độ dời khung lần thứ hai. |
| `kieu_ong`, `he_ong` `{"WP","SP","VP"}` | trước khi ghi | ElementId của PipeType, PipingSystemType |
| `level_quet_id`, `level_ong_id` | trước khi chạy | Level tầng có trần đang xét; Level gán cho ống |
| `chan_loi` `{"90":[ngắn,dài]}` | khi cỡ không có trong bộ mẫu | số đo lơi 45°, OD90 và uPVC phải tự đo |
| `od_upvc` `{"50":60}` | khi chọn uPVC | đường kính ngoài đọc từ PipeType |

Khi dùng 10.12, lấy kết quả có `khop=true` trên đúng căn, tối thiểu hai điểm, sai số lớn nhất 1 mm. Hãy dùng lưới của model để có thể kiểm lại tự động. Nếu không có lưới, bộ chạy chưa truyền bộ điểm nhập tay. Khi thiếu cả hai nguồn tọa độ, các bước cần XY vẫn bị chặn. Sau DOC-03, bổ sung mặt trên trần từ `10.11 ceiling_levels` theo từng vùng trước khi lập lại kế hoạch.
| `od_truc`, `truc_co_san`, `family_upvc`, `vai_doan`, `l_truc_mm` | không | cỡ trục; ElementId trục có sẵn; family CO uPVC; vai của đoạn bản vẽ không rõ; L đoạn xiên vào trục (200) |

Cao độ (`--cao-do`): `day_san_tren_z`, `day_dam_z` (danh sách; `[]` là đã đọc và căn không có đà, `null` là chưa đọc), `mat_tren_tran_z` (một số, hoặc theo id vùng trần), `dau_cho` theo id đầu ống lavabo. Thiếu số nào thì `z` để trống và kế hoạch nêu phải đọc bằng lệnh nào.

## Cách tính cao độ

- Mọi z tính so với **mặt khống chế**: đáy đà thấp nhất trong căn (V02), không có đà thì đáy sàn tầng trên (V01).
- Ống thông hơi: đỉnh cách mặt khống chế 50, phẳng, giữ nguyên.
- Mỗi trục là một mặt phẳng dốc: `z = z0 + 1 % × chiều dài ống về trục`. `z0` lấy lớn nhất mà mọi ống còn cách mặt khống chế 50, chui dưới ống thông hơi đủ chênh tim, và thấp hơn ống thông hơi 150 ở chỗ trích (ngưỡng của `03.26`).
- Ống phía trên phễu có bẫy là mặt phẳng riêng, treo cao nhất có thể, không thấp hơn phần dưới phễu.
- WP giải trước. SP nhường: mỗi chỗ cắt thử đi trên và đi dưới, lấy cách ít tốn khoang trần nhất.
- `khoang_tran_can` là khoảng từ mặt khống chế xuống mặt trên trần mà căn cần. `khoang_can_tai_bay` mới tính tới cổng vào của bẫy; thân bẫy thấp hơn nữa và chưa có số đo.

## Trạng thái của một bước

`san_sang` · `cho_buoc_truoc` (cần ElementId của bước trước) · `thieu_du_lieu` (xem `thieu`) · `cho_nguoi_chot` · `chua_co_lenh` (xem `thieu_lenh`) · `da_co_san` · `dung_o_can_khac` (trục dùng chung, căn đứng trước dựng).

Lệnh có mở hay không đọc từ `catalog.json` của từng module mỗi lần lập. Khi có lệnh mới, điền tên lệnh vào `ghi` trong `chi-tiet-lenh.json`, và sửa phần dựng `tham_so` nếu tên tham số khác.

## Bộ chạy

- Mặc định dry run, luôn gửi `dry_run` tường minh. Dry run không để lại phần tử, nên bước cần id của bước trước được ghi là bỏ qua.
- Ghi thật (`--ghi`) chỉ chạy khi đủ: `--expect-doc`, `--expect-path`, tên tài liệu có chữ UAT đứng riêng, không workshared, máy chủ bật ghi, kế hoạch không còn lỗi hay điểm chờ chốt, và mọi bước dựng đều chạy được.
- Phần chưa có lệnh mà đã dựng tay thì khai `--id-san id.json` (`{"WP-0.ONG": [123, 124]}`).
- Bước lỗi thì dừng. `--tiep` chạy tiếp, không gửi lại bước đã đạt.
- Mất kết nối giữa một lệnh ghi: bước thành `khong_ro`. Phải mở model kiểm rồi khai `--xac-nhan BƯỚC=chua_dung` hoặc `BƯỚC=<id>` mới chạy tiếp được.
- Y và tê cắt ống thành khúc mới mà lệnh không trả id. Bộ chạy tìm lại ống theo hệ, vị trí và cao độ; không ra đúng một ống thì bỏ bước.

## WF-01 · Thứ tự phối hợp và chạy lại qua một cổng Revit

1. **Chụp hiện trạng một lần.** Ghim document, path, level và view. Đọc ID, loại, XYZ, hướng, cổng, bảo ôn và trạng thái link. Lưu lại request và response. Chỉ một tác nhân gửi lệnh vào Revit.
2. **Chia việc ngoài Revit.** Các tác nhân đọc CAD, kiểm thiết bị và giải tuyến dùng chung ảnh chụp. Kiểm SHA cả DWG lẫn nền Xref. Đối chiếu nét thật và lưới sau đổi hệ tọa độ cho từng khung. Với CAD 2D phải kiểm cả hướng của view.
3. **Khóa các điểm cần giữ.** Dùng `vi_tri_cad.bo_sung_vi_tri`, `10.11` và `10.13`. Phân biệt tâm ký hiệu, điểm đặt, cổng nối, mặt trần hoàn thiện và mặt trên trần. Giữ riêng cửa gió, thiết bị, đầu phun, cửa thăm và vùng bảo trì. Đọc hình học tại đúng vị trí đi qua dầm, lỗ mở và chỗ đổi cốt. Ghi rõ phần nào chưa đo được.
4. **Trục trước, nhánh sau.** Đối chiếu sơ đồ nguyên lý theo khoảng tầng, tránh dựng lặp trục dùng chung. Giới hạn đoạn đứng từ Level hiện tại đến Level kế, giữ XYZ và ID cổng ở hai đầu. Đầu chờ cao nhất phải còn đủ chỗ cho phụ kiện, phần bọc, độ dốc và khoảng hở. Không cắt trục cũ chỉ vì giao vùng chọn.
5. **Giải phối hợp trước khi ghi.** Khóa vùng dành cho thiết bị và ống gió lớn. Giải VP rồi WP rồi SP. Kiểm RP theo trục riêng. Thoát trong trần phục vụ tầng trên. Rà cấp nước, FCU, gió, nước lạnh và nước ngưng, mạng chữa cháy tới từng đầu phun. Kiểm giao cắt và thứ tự thi công giữa các hệ trước khi phát lệnh dựng.
6. **Ghi theo lô có kiểm soát.** Dùng `doi_chieu_vi_tri` và ID Revit đã xác minh. Giữ phần khớp. Tách phần mới, phần đã đổi, phần mất dấu và phần mơ hồ. Khi Xref được tạo lại có thể đổi handle, cần so bổ sung theo hình học và hệ trước khi quyết định. Không tự xóa phần tử bị mất liên kết. Chạy preview theo điều kiện của từng lệnh. Chỉ ghi phần đủ dữ liệu và được cổng UAT cho phép. Khi timeout, đọc lại trước khi thử ghi lại.
7. **Đọc lại sau giao dịch.** Kiểm ID, cổng, dốc, vật liệu, cao độ, va chạm và trùng. Chạy lại cùng nguồn phải giữ ID và không sinh thêm. Hoàn tất mặt bằng, keyplan, mặt cắt, 3D, DIM và TAG rồi mới kiểm bản in. Lưu thời gian cả lượt riêng với thời gian xử lý trong Revit.

## Giới hạn

- Các bước đọc không gian, đối chiếu hình CAD và đánh dấu 2D đã chạy trong Revit. Chưa nghiệm thu tự động dựng trọn căn. Bản DLL mở rộng nhóm thiết bị cần được kiểm lại sau cài đặt.
- Có `03.50 drainage.route_build_preview` và `03.32 drainage.route_build` cho các đoạn WP, SP, VP, RP. `03.32` còn khóa ghi UAT. Kiểm `transaction_group`, `committed`, `created_ids_valid` và đọc lại sau mỗi lần dựng. Không dùng ID tạm sau rollback để nối nhánh.
- Với PipeType có nhiều cỡ danh nghĩa cùng OD, giữ DN thiết kế riêng và đối chiếu OD do Revit đọc lại. Khi tên type chưa rõ, chỉ xác nhận vật liệu sau khi kiểm segment. `confirm_pipe_type` thuộc cấp ngoài của yêu cầu theo lô, không đặt trong từng phần tử `routes`.
- `03.30 riser_layout_build`, `03.31 riser_support_place` cùng một số chi tiết thiết bị chưa mở. Xem `bang_thieu` và catalog đang nạp để biết từng chỗ còn thiếu. Chưa tự động dựng trọn căn.
- Chưa kiểm va với ống gió, chữa cháy, cấp nước theo cao độ; chỉ nêu dải cao độ mà các hệ đó phải tránh.
