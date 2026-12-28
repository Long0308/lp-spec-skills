# Đếm và đối chiếu đầu phun sprinkler từ Revit, mặt bằng, mặt cắt và CAD

> Bản công khai: đã lược dữ liệu dự án. Tài liệu này giữ **quy trình** đọc mô hình và đối chiếu; mọi con số, bảng kết quả và hồ sơ của dự án gốc đã bỏ. Các công cụ nội bộ được nhắc tới (bộ đọc bản vẽ, bộ dò ống gió trong add-in) không kèm kho này.

Phạm vi: chỉ đọc mô hình. Không ghi vào model, không sửa view.

**Cách đọc số liệu.** Đếm từng Element ID thuộc phạm vi sprinkler đúng một lần. Mặt bằng xác định tầng phục vụ, loại ký hiệu và phạm vi của bảng thống kê. Mặt cắt hoặc view 3D kiểm chứng cao độ và vật cản. Số lượng từ ghi chú, block CAD, bảng khối lượng mời thầu và mô hình được giữ riêng để đối chiếu. Trước khi cộng, chọn rõ đang dùng số ID mô hình, số theo tờ đại diện hay khối lượng đã nhân tầng.

## 1. Xác nhận hồ sơ và lưu nguồn

| Nguồn | Đọc gì và dùng vào đâu |
|---|---|
| Bảng khối lượng gốc của bộ môn chữa cháy (Excel) | Sheet đầu phun. Lưu các cột mô tả, cột ID và cột số lượng cùng số dòng. Tách ID theo dấu phẩy, chấm phẩy hoặc khoảng trắng. Kiểm cột số lượng bằng số ID riêng của từng dòng. |
| Bảng khối lượng mời thầu (nếu có) | Đọc mô tả, số lượng đầu vào, công thức, hệ số nhân và ô trống. Giữ riêng, không dùng làm số mô hình. |
| Mô hình chữa cháy (Revit) | Category, FamilyInstance, Type ID, Mark, Level ID, workset, Comments của type và instance, K, nhiệt độ, LocationPoint, connector và phần tử nối. Lưu ID nguồn, XYZ theo mm, trạng thái kết nối, hướng và DN độc lập với nhau. |
| Mô hình cơ (ống gió, Revit) | Duct, flex duct, fitting, đường dẫn link, transform, mặt solid, System Name / System Type / System Abbreviation, tầng và giới hạn cao độ. Phân biệt link bị tháo với trường hợp thật sự không gặp ống trong vùng dò. |
| Sheet, view, chú giải và chi tiết | Số tờ, tên, ViewId, ViewType, viewport, crop và view range, tập ID hiển thị, tờ dưới dầm, mã ký hiệu, K và nhiệt độ, số lượng ghi trên tờ, ghi chú. Chỉ coi là đã đọc chú giải khi có nguyên văn hoặc ảnh kiểm được. |

Lưu SHA-256 của tệp gốc và ghi dấu phiên bản mới mỗi khi nguồn thay đổi. Khi đọc qua MCP, xác nhận đúng tên document trước mỗi đợt; chỉ dùng truy vấn chỉ đọc, lần lượt; sau timeout kiểm lại trạng thái Revit và tài liệu rồi mới thử tiếp. Không xuất ảnh hàng loạt hoặc sửa view để đếm.

Bằng chứng đo (bản đọc lại từ Revit, danh sách vị trí, tập ID theo mặt bằng, mặt cắt, link CAD, hệ, giao hình học, ứng viên xa, trùng, peer, ảnh chú giải) là ảnh chụp tại thời điểm kiểm. Bóc revision mới thì phải thu bằng chứng mới trước khi chạy quy tắc.

## 2. Đọc mặt bằng và kiểm mặt cắt

1. Từ từng ViewSheet lấy danh sách viewport. Tách FloorPlan, Legend, Section, ThreeD, ảnh và CAD link. ID hiển thị theo view là tập ứng viên. Kiểm thêm crop, workset, phase, bộ lọc, tầng phục vụ và tờ chi tiết. Giữ cả Level gốc lẫn tầng phục vụ. Tính hợp và hiệu của các tập ID; không cộng các lần xuất hiện của cùng một phần tử.
2. Đọc bảng ký hiệu của từng tờ. Ghép ký hiệu với nguyên văn, DN, K, °C, kiểu lắp, số ghi trên tờ và vị trí minh chứng. Tách đầu lên thường, đầu lên dưới ống gió, đầu dưới dầm, đầu ngang nhà xe, đầu xuống âm trần và các nhãn K hoặc nhiệt độ riêng. Chữ trong tên family chỉ là dấu hiệu. Trường thiếu thì ghi rõ nguồn chưa đủ. Tờ nào chưa đọc trực tiếp chú giải thì chỉ có số ID theo view, chưa coi là đã xác minh ký hiệu trên giấy.
3. Mặt cắt dùng để kiểm quan hệ theo Z. Lưu ID view, số viewport thật, ID đầu phun nhìn thấy, ID vật cản, khoảng cách có dấu và nguồn đo. Crop và tên view giúp định vị. Đo bằng solid ở cùng XY trong hệ toạ độ của host. Tách ảnh minh hoạ với dữ liệu đo từ model. Không suy số lượng cả tầng từ một chi tiết điển hình.

Tên nội bộ của Section, số viewport và tiêu đề ghi trên tờ là ba trường khác nhau; lưu riêng, đừng gộp.

## 3. Quy tắc phân loại từng Element ID

Hàm `classify_sprinkler` trong [`scripts/fp_sprinkler_rules.py`](../scripts/fp_sprinkler_rules.py) nhận một record có bằng chứng đã chuẩn hoá. Module không tự khởi động Revit. Docstring đầu tệp ghi cấu trúc đầu vào. Kết quả giữ riêng hướng, kiểu lắp, quan hệ gần, ứng viên xa, K và nhiệt độ, cùng cảnh báo.

- **Hướng.** Lấy cổng piping tròn hợp lệ, đọc vector BasisZ đã chuẩn hoá của cổng. Với family trong ca mẫu, Z gần −1 là phun lên, +1 là phun xuống, 0 là ngang, ngưỡng 0,01; giá trị khác là nghiêng. Chỉ khi thiếu cổng hợp lệ mới dùng chữ theo thứ tự Comments → Type Comments → Type → Family. Lưu xung đột giữa cổng và chữ. Xác minh quy ước cổng trước khi áp dụng cho family khác.
- **Kiểu lắp.** Tờ riêng cho đầu dưới dầm và workset có ưu tiên cao hơn tên family dùng chung. Một family tên "dưới ống gió" có thể vừa nằm trên tờ chính vừa nằm trên tờ dưới dầm; không đồng nhất số đầu của family đó với số đầu thật sự dưới ống hút khói.
- **DN và K/T.** Kiểm DN ở cổng và cổng đối diện; DN ghi trong bảng khối lượng có thể khác DN của cổng. Chỉ chấp nhận K và nhiệt độ thiết kế khi có nguồn rõ (tờ và chú giải). So từng trường độc lập: chú giải có thể ghi một K, type trong model đọc ra K khác. Không lấy số trong tên family để ghi đè tham số. Giá trị mặc định vô nghĩa (K0, −273 °C) phải chuẩn hoá thành thiếu trước khi gọi hàm.
- **Hình học.** Lọc ứng viên bằng hộp bao trước. Tại XY của điểm đặt, đổi đoạn dò thẳng đứng ±500 mm sang hệ toạ độ của link. Dùng `Solid.IntersectWithCurve` kiểm điểm có nằm trong thân ống và `Face.Intersect` lấy mặt thật, rồi đổi về hệ host. ΔZ = Z mặt ống − Z điểm đặt. Mặt nằm trên điểm đặt là ứng viên "dưới ống"; điểm nằm trong thân hoặc sát mặt là "giao thân". Điểm đặt nằm trong thân ống, nhiều mặt cách nhau dưới dung sai, điểm nằm giữa hai ống, hoặc bằng chứng hệ hút khói tự mâu thuẫn thì bật cờ mơ hồ. Hệ của ống chưa xác định thì kết quả mang nhãn "… hệ chưa rõ" và không bật cờ; trường hợp đó vẫn không được khẳng định. Khoảng đo theo điểm đặt và thân ống, chưa tính bảo ôn hay khoảng cách tới đĩa tán nước.
- **Hệ hút khói.** Đọc System Name, System Type và System Abbreviation của chính ống hoặc fitting. Nhận theo token và hậu tố số (ví dụ `SEA-01`, `SEA1`, `L2_SEAD_001`), kiểm phủ định, tránh nhầm với từ chứa cùng chuỗi như SEASON, SEALED. Tên ống "exhaust" chung chưa đủ căn cứ xác định hút khói. Danh sách alias hút khói cấu hình riêng theo model.
- **Dò sâu.** Chỉ với đầu phun có chủ đích "dưới ống gió" mà chưa gặp hình học gần, kiểm tiếp cùng tầng, dưới mặt sàn giới hạn, tối đa 3.200 mm. Lưu ứng viên xa riêng. Ngưỡng này là cấu hình đối chiếu, không dùng để kết luận tuân thủ kỹ thuật.

## 4. Đọc thêm layout CAD bằng code

Bộ đọc CAD (không kèm kho này) ghép block trên mặt bằng với ký hiệu và các ô chữ cùng hàng trên layout; nhận diện đầu phun, bình chữa cháy, tủ vách tường, trụ chữa cháy và đầu báo khói; lưu handle ký hiệu, handle chữ, tên layout, nguồn phân loại và nội dung. Đọc hướng, kiểu lắp, K, nhiệt độ khi có bằng chứng. Gặp hai chú giải mâu thuẫn hoặc thiếu ký hiệu thì không ép gán loại; kiểm cờ trên từng hàng và cờ hoàn chỉnh. "Dưới hút khói" ghi trong ghi chú là mô tả thiết kế, vẫn cần xác nhận bằng hình học. Mỗi lượt đếm chỉ chọn một nguồn; giữ handle CAD riêng với Element ID Revit. Không lấy con số ở cột số lượng làm K hoặc nhiệt độ.

Khi chỉ có ảnh chú giải, lập chỉ mục vùng ảnh theo cấu trúc của [`legend-index.mau.json`](legend-index.mau.json) (tệp mẫu, giá trị bịa) và chạy [`scripts/export_legend_catalog.py`](../scripts/export_legend_catalog.py); script kiểm SHA-256 của ảnh trước khi ghép từng nhóm ID với dòng chú giải. Số ghi trên chú giải, số ID trong model và số block CAD là ba con số khác nhau; ghi chênh lệch theo từng tờ và từng nhóm, không bù trừ giữa các nhóm. Các dòng thiết bị không phải đầu phun (bình, tủ) chỉ là số ghi trên bảng; không suy chúng từ tập ID sprinkler.

Khi có DXF, trích nét vector và dấu nhận dạng hình của block rồi ghép với kết quả phân loại theo hash nguồn và tên block. Ký hiệu mẫu nằm ở layout không cộng vào khối lượng. Chưa tự nhận dạng hình rời đã explode hoặc ký hiệu chỉ có trong ảnh. Với revision có CAD: kiểm hash, đơn vị, XREF và transform; ghép từng handle và instance path vào Element ID theo phạm vi tầng, vị trí và ký hiệu; giữ danh sách không khớp hoặc nhiều khả năng. Đầu phun dưới ống hút khói cần thêm bằng chứng 3D từ mô hình cơ.

## 5. Chạy bộ kiểm

Bộ quy tắc phân loại có test chạy bằng dữ liệu tự tạo, không cần Revit:

~~~powershell
python -B -m unittest discover -s "<thư mục skill>/scripts/tests" -v
~~~

## 6. Đối chiếu theo form khối lượng

Phân biệt ba đại lượng: số ID đếm từ model, lượng bóc lại từ tờ đại diện đã nhân theo hồ sơ, và lượng mời thầu. Chỉ so Revit với số thủ công đúng phạm vi ID; tách riêng phép so bóc lại với mời thầu. Không dùng số dự toán đã nhân làm số Revit. Không dùng STT làm khoá duy nhất khi có hai dòng cùng số. Kiểm riêng các tờ dưới dầm, đầu dưới ống gió, đầu dưới hút khói và trạng thái chưa xác minh. Trùng vị trí XYZ và cổng hở là lỗi mô hình: giữ ID để người thiết kế quyết định, không tự loại khỏi khối lượng.
