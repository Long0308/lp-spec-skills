---
name: revit-agent-drainage
description: Dựng thoát nước và thông hơi trong Revit bằng agent (nước thải, thoát phân, thông hơi, nước mưa ban công, nước ngưng liên quan). Đọc cỡ và nhãn độ dốc từ PDF/DWG làm bằng chứng nguồn, chốt tuyến offline rồi mới ghi model theo vai vẽ VP → WP → SP, dốc 1% về trục đứng; luật lơi 45° và Y 45°, chi tiết bẫy phễu, khoảng hở trần, bẫy Revit API khi đặt fitting, nghiệm thu bằng đọc lại graph kết nối.
---

<!-- lp-combine-id:start -->
> **Module 03 của bộ `lp-revit-combine-cad`** (thao tác sẽ mang ID `03.NN` khi có lõi lệnh; hiện là skill, ghi model qua một bộ ghi model theo lô lệnh không kèm kho này). Sổ module: skill `lp-revit-combine-cad`.
> - Trước khi dựng: kiểm template và màu hệ; giữ bộ tờ và khung căn; module `01` (selection) chỉ giữ hệ cần nhìn và crop đúng tầng bằng lệnh (`01.27 system_visibility`, `01.25 keep_only`, `01.30 crop_by_level`) thay cho bấm tay.
> - Thứ tự dựng căn hộ (chủ dự án chốt): `03` thoát nước (VP → WP → SP) đi TRƯỚC `02` (`revit-agent-acmv`) và `04` (`revit-agent-fp`); hệ dựng sau phải nhường, trừ ngoại lệ đã ghi số đo trong skill (mục 2). `05` (`revit-gauntlet-loop`) chấm kết quả.
> - Dùng chung với `02` và `04` khung "Chốt layout trước khi ghi" (mục 5 của skill này).
<!-- lp-combine-id:end -->

# Revit Agent Drainage

> Bản công khai: đã lược dữ liệu dự án. Các công cụ nội bộ được nhắc tới (bộ ghi model, bộ giải tuyến, bộ đọc bản vẽ) không kèm kho này; skill mô tả cách làm và luật, đủ để tự dựng lại bằng công cụ của bạn.

Skill này còn có nhánh bóc khối lượng (BOQ), không kèm trong bản công khai.

## 1. Phạm vi và ký hiệu

WD là bộ môn thoát nước và thông hơi. Trên tờ mặt bằng thoát nước của căn hộ thường gặp:

| Ký hiệu | Nghĩa |
|---|---|
| WP | Nước thải từ thiết bị (lavabo, phễu sàn, tắm, bồn tắm, máy giặt, rửa chén, chậu bếp) |
| SP | Thoát phân (WC); đi dưới WP tại điểm giao |
| VP | Thông hơi; ngang 0%, co và tê thông hơi 90°, co đổi hướng đứng luôn hướng lên |
| RP | Nước mưa; nhãn ống nước mưa hiện hữu (gán tạm cho một nét trên bản vẽ) phải truy riêng về đúng trục hiện hữu |
| CDP | Nước ngưng FCU; do skill ACMV dựng, dùng chung phép kiểm thoát trọng lực |
| FW, FD | Phễu thu sàn (trên tờ thoát nước `FD` là phễu, không phải van ngăn lửa của ACMV) |
| CO | Thông tắc, cửa thăm (cleanout); phân biệt với co và lơi |
| Y / Wye | Chạc Y nhập nhánh 45°, ba cổng |
| Lơi 45° | Co 45° đổi hướng, hai cổng |

Viết tắt thiết bị: SHR phễu tắm, BTH bồn tắm, WM máy giặt, DW máy rửa chén, SK chậu bếp.

Mỗi hệ gán đúng System Type của template dự án. Màu lấy từ legend hoặc catalog template đã đối chiếu, không lấy từ lời mô tả; khi hai nguồn khác nhau, giữ cả hai chứng cứ và dùng nguồn đã đối chiếu.

## 1b. Vai vẽ và luật gốc

Đây là luật gốc do chủ dự án chốt; chỗ nào trong skill trái với mục này thì theo mục này. Các ngoại lệ được phép đều nêu ngay trong từng dòng dưới đây; ngoài chúng ra không có ngoại lệ nào khác.

- **Vai 0, đọc bản vẽ:** luôn đọc bản vẽ, xác định hướng tuyến và tô màu nước thoát theo hệ trước khi dựng (mục 4, bước 1 đến 4).
- **Vai 1, thông hơi (VP):** dựng ống thông hơi trước. LUÔN xác định cao độ ống thông hơi: lấy cao độ thông thủy của sàn, đỉnh ống cách đáy sàn tầng trên 50 mm; nếu trong căn có dầm thì theo đáy dầm thấp nhất. Ống thông hơi chỉ vẽ co đi LÊN (mục 3.2).
- **Vai 2, nước thải (WP) và thông tắc (CO):** chi tiết thoát lavabo về phễu trước, rồi bồn tắm, máy giặt, rồi trục chính, toàn bộ hệ nước thải (mục 2, 3.5, 3.8).
- **Vai 3, thoát bồn cầu (SP) và thông tắc:** chi tiết thoát bồn cầu dựng SAU CÙNG.
- **Chung:** ống thoát (WP, SP, nước mưa, nước ngưng) dốc 1% về trục đứng (ngoại lệ nâng dốc duy nhất ở mục 2), ống thông hơi ngang 0% (mục 3.2); ống thoát đổi hướng luôn bằng hai lơi 45°, trừ ba chỗ đã ghi rõ: chi tiết bẫy và chi tiết thiết bị theo mẫu (mục 3.1, 3.5), và trường hợp một lơi 45° cộng ống xiên đi thẳng vào Y (mục 3.1); ống thông hơi dùng co và tê thông hơi 90° theo mục 3.2; Y của ống thoát luôn góc 45° hoặc 135° (góc giữa nhánh và thân chính, đo từ hai phía của thân).
- **Ký hiệu cần nhận trên bản vẽ:** FD = phễu thu sàn (floor drain), CO = thông tắc (clean out); SP, WP, VP là nhãn hệ; thiết bị lavabo, bồn cầu (toilet, WC).

## 2. Thứ tự dựng và quan hệ với hệ khác

- Thứ tự trong căn hộ: VP → WP → SP → phối hợp ACMV và PCCC; trong SP, chi tiết thoát bồn cầu dựng sau cùng. Thoát nước dựng trước; hệ dựng sau phải nhường.
- **Ngoại lệ nhường:** khi ống nước ngưng của ACMV không còn khe chui dưới một nhánh thoát nước, được nâng độ dốc nhánh đó (ví dụ lên 2%) hoặc dời ngang nhánh, với điều kiện dốc ≥ 1%, chỉ lơi 45°, dựng lại cụm thông tắc liên quan, Y và nhánh khác không đổi, không sinh đầu hở mới.
- Trong hệ WP: dựng trước từng cụm lavabo → phễu thu sàn (Y lavabo) → bẫy → ống ra; rồi phễu tắm, bồn tắm, máy giặt, rửa chén, chậu bếp; sau đó là trục chính (ống chính) cùng các Y nhập trục, hoàn tất toàn bộ hệ WP. Cao độ ống chính suy từ chuỗi nhánh (mục 3.4).
- Xác nhận từng cụm với người dùng trước khi ghi model: tuyến XY, cỡ, Z hai đầu, fitting và peer.

## 3. Luật vẽ

### 3.1 Đổi hướng và nhập nhánh (WP, SP, RP, CDP)

- Ống thoát dùng lơi, không dùng co: đổi hướng trên mặt bằng bằng **hai lơi 45°**; nhập nhánh bằng **Y 45° xuôi dòng**. Co 90° chỉ còn trong chi tiết mẫu tại thiết bị và bẫy; tê trích thông hơi 90° (mục 3.2, 3.6) là ngoại lệ duy nhất của luật Y 45°.
- Đoạn lệch giữa hai lơi 45° phải đủ dài (ví dụ DN80/OD90 cần khoảng ≥ 170 mm); ngắn hơn thì dùng một lơi 45° + ống xiên, chỉ khi ống xiên đi thẳng vào Y.
- Thiết bị xuống ống: đoạn đứng → lơi 45° → ống xiên 45° → lơi 45° → ống ngang. Không dùng một co 90° ở chân thiết bị, trừ chi tiết bẫy và chi tiết thiết bị theo mẫu ở mục 3.5. Nhánh WC cũng theo cách này.

### 3.2 Thông hơi (VP)

- VP dùng co và tê thông hơi 90°, tuyến ngang 0%; mọi co đổi hướng đứng của VP luôn hướng lên (mục 1b). Nhánh trên mạng VP và điểm nhập trục VP dùng family tê thông hơi chuyên dụng; chọn đúng cỡ cổng DN và OD theo Pipe Segment, rồi đọc ba hướng connector cùng peer sau khi dựng.
- **Không dùng family Y hay family ghép Tê+Y cho VP**, kể cả khi Angle đang là 90°; Y dành cho nhánh thoát nước WP/SP/RP/CDP. Cổng kiểm: tên family có token `Y` hoặc `Wye` trên VP là FAIL; tê VP thiếu góc connector hoặc tên family không có dấu hiệu Vent là WARN, bổ sung bằng chứng trước nghiệm thu.
- Cao độ VP (luôn xác định trước khi dựng): đỉnh ngoài ống cách đáy sàn tầng trên 50 mm, tức mặt dưới thấp nhất của sàn; nếu trong căn có dầm thì theo đáy dầm thấp nhất trong căn. Tim ống = `z_under_min - 50 - OD/2` (`z_under_min`: cao độ mặt dưới đã chọn ở trên). Ưu tiên đi thẳng.
- Dọc từng nhánh về trục, ống VP chỉ đi ngang hoặc đi lên; cấm túi tụt xuống, cấm lên rồi xuống. Không vẽ co đổi hướng xuống theo chiều vẽ từ điểm nối tuyến thải về phía trục: chân VP nối với tê trích trên tuyến thải được vẽ từ tê đi lên rồi mới co ngang, có ID, cổng và peer (hoặc điểm chờ) rõ.
- Tê trích: giữ co đứng–ngang hai cổng trên VP; tê trích nằm trên tuyến SP/WP phía dưới, chọn family, cỡ, vật liệu, độ dốc theo tuyến thoát thực, cổng nhánh hướng lên theo cỡ VP. Đây là ngoại lệ của luật Y 45° ở mục 3.1.
- Audit sau dựng: từng đoạn ngang VP phải có sàn hoặc dầm phía trên với khe ≥ 50 mm và ID mặt khống chế; chưa xác nhận thì không báo đạt.

### 3.3 Độ dốc và cỡ ống

- Dựng với dốc **1% về trục đứng** cho mọi đoạn thoát (WP, SP, nước mưa, nước ngưng); VP ngang 0% (mục 3.2). Nhãn độ dốc trên bản vẽ thiết kế (theo cỡ và nhánh) vẫn đọc và giữ làm bằng chứng nguồn trong bản ghi OCR/CAD; khi nhãn khác 1% thì ghi lại nhãn đó và ghi `slope_authority` là ai chốt dùng 1%. Nhãn không dùng để dựng.
- Vật liệu và OD lấy từ Pipe Segment của dự án, không suy từ nhãn. Ví dụ quy ước một căn hộ mẫu: nhánh lavabo DN50 (OD50) nhập phễu; phễu thu sàn và ống ra phễu DN65 (OD75); nhánh phễu tắm DN65; ống chính DN80 (OD90).
- Nước ngưng: dốc 1%, thông tắc trên ống góp, chỉ lơi 45°; cỡ dựng theo Pipe Segment (ví dụ nguồn DN25 → OD27 uPVC).
- Nhánh ban công: phễu thu sàn ban công → nhánh nước mưa (ví dụ DN50 dốc 1%) → trục nước mưa hiện hữu (ví dụ DN100). Không được bỏ nhánh này ra ngoài phạm vi.

### 3.4 Cao độ, khoảng hở, xếp lớp

- Cao độ đi từ điểm xa nhất: đặt đầu lavabo xa nhất ở mức cao nhất cho phép (50 mm dưới sàn hoặc dầm, dưới VP, tránh SP), dốc 1% qua phễu rồi ra ống chính; cao độ ống chính lấy theo chuỗi này. Nhánh khác tính ngược từ điểm nhập lên và kiểm giới hạn trên.
- Xếp lớp tại điểm giao: WP trên, SP dưới, nghĩa là hạ SP và nâng WP. Không ép WP xuống dưới SP vì bẫy phễu sẽ chạm trần. Không nâng riêng bẫy phễu (cửa ra bẫy đã gần ngang tim ống lavabo nhập phễu): chỉ nâng cả cụm trục + bẫy cùng nhau.
- Cách trần tối thiểu: đáy ống SP cách đáy trần 50 mm + 30 mm xương trần, tức **đáy ống ≥ trần + 80**, đo tại điểm thấp nhất còn trần bên dưới. Chốt với chủ dự án mốc đo là đáy trần hay mặt trên tấm trần: hai mốc lệch nhau bề dày tấm trần (ví dụ 20 mm); SP cao thêm thì WP nâng theo.
- Khe giữa đỉnh SP và đáy bẫy phễu WP phải ≥ 25 mm: đo theo bounding box và ghi vào biên nhận.
- Khoảng cách từ mặt tường được chọn tới tâm ống đứng của WC (khoảng 300 mm) đo vuông góc trên mặt bằng XY; lưu ID tường và tim ống cùng phép đo. Cao độ Z lấy từ datum, sàn và connector.

### 3.5 Chi tiết mẫu cụm lavabo → phễu → bẫy

Dựng đúng hình chi tiết người dùng đã vẽ, không tự chế.

- Lavabo nhập **ống đứng của phễu** bằng Y đặt trên ống đứng đó (thân Y đứng, ví dụ cổng OD75/OD50); nhánh của Y theo luật gốc, góc 45° hoặc 135° so với thân, ống lavabo đi tới nhánh đó; không nhập vào ống ngang sau phễu. Lavabo nào vào phễu nào theo hình người dùng đánh dấu trên tờ WD.
- Phễu thu sàn: ống đứng DN65 (OD75) từ đầu phễu → Y lavabo → co 90° → bẫy P ghép từ phụ kiện (ngang DN65 → co 90° lên → đứng 100 mm → co 90°) → ống ngang DN65 dốc 1% về ống chính. Tim đáy bẫy thấp hơn tim cửa ra 190 mm.
- Cao độ của cụm theo thứ tự: đầu ống lavabo cao hơn phễu, phễu cao hơn ống chính, đủ dốc 1% về trục đứng. Số cao độ cụ thể đo trên mô hình thật theo một mốc duy nhất cho cả cụm, ghi rõ mốc vào biên nhận.
- Phễu tắm dùng cùng chi tiết: ống đứng DN65 (OD75) → co 90° → bẫy P ba co → ống ra DN65 về ống chính.
- Chép (copy) nguyên cụm mẫu thay vì tự dựng từng co (mục 8). Bản chép ghi Comments theo mẫu `<nhãn lô>|<ID gốc>|<nhãn thiết bị>` để truy vết; giữ đúng vị trí bẫy như mẫu.
- Khi phải rút đoạn đứng của bẫy (bước 3 mục 3.7): với family mẫu, rút được từ 100 xuống khoảng 48 mm (tim đáy bẫy → tim cửa ra còn khoảng 137 mm); đáy bẫy giữ nguyên.

### 3.6 Nối chân thông hơi vào ống thải: khoảng cách tối thiểu

- Ví dụ với VP DN50 và ống thải DN80: co VP có cổng nối với chân VP, nằm thấp hơn tâm co 41 mm; tê trích 90×50 có cổng nhánh cao hơn tâm ống chạy 53 mm; ống chân VP ngắn nhất còn nối được là 81,8 mm (ngắn hơn thì Revit báo lỗi và chân VP bị xoá). Suy ra **theo phương đứng, tâm VP ngang cách tâm ống WP chính ít nhất bằng khoảng cách tối thiểu tính theo chân fitting**: 176 mm với bộ fitting DN50/DN80 này; với tê SP DN100 (chân nhánh 62,7 mm) là 186 mm.
- Tê trích có hai chân trên thân chính lệch nhau (ví dụ 87 và 36 mm): canh trục nhánh vào đúng XY của chân VP, không canh trung điểm hai cổng thân chính. Chọn chiều tê sao cho chân dài nằm về phía ống dài hơn.
- Ống giữa tê VP và Y nhập trục phải dài hơn chân tê + chân nhánh Y + 10 mm (ví dụ DN50: tổng hai chân khoảng 106 mm, cộng 10 mm là khoảng 116 mm). Thiếu thì dời chân VP trước khi dựng, hoặc đổi tuyến: hai lơi đưa nhánh về đúng trục chân VP, đặt tê VP trên đoạn ngang, rồi một lơi 45° vào Y. Không hạ ống chính nếu làm dốc < 1%.

### 3.7 Khi khoảng hở trần xung đột với khoảng cách VP–ống thải

Khi luật cách trần (trần + 80) xung đột với khoảng cách VP–WP (≥ khoảng cách tối thiểu tính theo chân fitting, ví dụ 176 mm với một bộ fitting DN50/DN80; mục 3.6) và độ sâu bẫy mẫu ở dải trần thấp, xử lý theo thứ tự, **dừng ở bước đầu tiên làm xanh mọi cổng**:

1. Nâng cả cụm WP (trục + bẫy, không nâng riêng bẫy) cho đạt luật cách trần.
2. Dời tê VP xuôi dòng tới chỗ tim ống chính ≤ tim VP − khoảng cách tối thiểu tính theo chân fitting (mục 3.6), kéo dài VP ngang 0%.
3. Rút đoạn đứng của bẫy về mức tối thiểu fitting.
4. SP né footprint bẫy trong cửa sổ [trần + 80, đáy bẫy − 25]: đáy SP ≥ trần + 80, khe từ đỉnh SP tới đáy bẫy ≥ 25 mm.
5. Không còn cách nào thì hỏi người dùng, trình đủ năm phần (nó là gì, chọn A, chọn B, rủi ro, đề xuất).

Số đo và bước đã chọn ghi vào biên nhận của vòng lặp.

### 3.8 Thông tắc (CO)

- Vị trí CO lấy từ tờ thiết kế WD; nước ngưng đặt CO trên ống góp.
- Cụm CO đầu tuyến (cụm thông tắc, không phải chỗ đổi hướng dòng chảy): lơi 45° + ống nâng + nắp.
- Y nhập trục sát CO đầu tuyến: chân thượng lưu của Y (ví dụ 90×50 khoảng 106 mm) + lơi 45° của CO (khoảng 85 mm) ⇒ **ống CO ≥ 200 mm**; thiếu thì dời Y xuôi dòng và kéo dài hoặc rút nhánh theo đường 45°.

## 4. Quy trình tám bước

1. Chọn đúng tờ WD, tầng và căn, clip và phép căn riêng. Lưu PDF, SHA, inventory CAD, linetype từng entity và phép đổi toạ độ.
2. OCR nhãn hệ, cỡ, dốc, mã trục, FW/FD và CO. Giữ chữ gốc, bbox, leader và đích của leader. Nhận diện phụ kiện từ block, hình học và chỗ nhập nhánh. Ưu tiên chữ, block và nét CAD/PDF trước OCR ảnh; chữ PDF native và font SHX đọc được bằng bộ đọc pdfium (ví dụ [OpenTakeoff](https://github.com/Kentucky-ai/opentakeoff), giấy phép AGPL-3.0; kho này không kèm và không phụ thuộc vào nó); giữ raw words, SHA PDF, khung toạ độ trang, phép dịch lệch.
3. Phân WP/VP theo linetype từng entity. Với nét `ByLayer`, giữ bằng chứng cặp mép, cỡ, nhãn và topology để quyết định SP hoặc trạng thái chờ. Nét trùng lưu bằng `duplicate_of`. Nhánh ban công thường có linetype nước mưa riêng; đoạn tim thẳng đo trực tiếp từ cặp mép; giữ riêng thân phụ kiện và khoảng cong.
4. Tô cả thân tuyến và ký hiệu phụ kiện. CO phải trỏ tới nắp hoặc cụm thông tắc và đầu tuyến. Y cần ba hướng cổng cùng hướng nhập xuôi dòng. Phân biệt nhánh ứng viên với block đã xác định bằng dữ liệu nguồn.
5. Dựng ống thoát dốc 1% về trục đứng (mục 1b, 3.3); nhãn độ dốc đọc từ bản vẽ thiết kế giữ làm bằng chứng nguồn và ghi lại khi khác 1%. Vật liệu và OD từ Pipe Segment.
6. Giải tuyến offline: định tuyến từ CAD, giải cao độ, chạy cổng kiểm luật (các bộ giải và cổng này không kèm kho này; viết lại theo luật ở mục 3). Ghi rõ nguồn đầu vào đang dùng: đi từ thiết bị hay đi theo bản thiết kế.
7. Dựng đúng phạm vi được giao; đọc lại ID và peer của ống và phụ kiện, chiều dốc, OD, trục, bẫy, khoảng hở. Log từng hệ, nhánh, cỡ, XYZ, thiết bị nguồn và điểm đến.
8. Ghép overlay toàn bộ WD, đối chiếu bản dựng cùng toạ độ và revision. Nghiệm thu riêng: nét thiết kế, phân hệ, phụ kiện, graph kết nối native.

## 5. Chốt layout trước khi ghi

- Mọi nhận diện và định tuyến chốt trên OCR + layout CAD **trước** khi ghi Revit. Plan có: ID nguồn của tuyến, nút, cổng, thiết bị, box; hướng, hệ, size, màu, toạ độ, slope, cleanout, constraints và ngoại lệ; coverage từng thiết bị CAD. Snapshot read-only của model để đối chiếu cấu kiện, trở ngại và cổng hiện hữu. Phía Revit resolve đúng document, view, ID, family, type, Level, workset rồi dựng theo plan và đọc lại. Trường thiếu bằng chứng trả về xử lý offline.
- Cờ `prewrite=ready` chỉ bật khi từng tuyến, thiết bị, bẫy, CO, Y, tê, lơi và trục đã có size, màu, XYZ/datum, slope, port, peer kỳ vọng và evidence. Mỗi nhánh nguồn, kể cả nhánh CO, có kế hoạch và trạng thái bàn giao riêng.
- Trước khi nhận layout: xác định keyplan và crop căn, tầng phục vụ và tầng treo ống, các lớp sàn, mặt dưới sàn hoặc dầm thấp nhất giao từng tuyến, vùng trần và mặt dựng giật cấp. Ghi XYZ/datum và ID mặt khống chế để tính thông thuỷ.
- Bảng đối chiếu nguồn → native: từng đối tượng PDF/OCR/CAD → ID Revit, mỗi hàng là `mapped`, `missing` hoặc `unclear` kèm peer và lý do; coverage báo mẫu số nguồn, số khớp, thiếu và native dư. Origin family Revit tính từ connector thực của family. Một cụm phễu trên CAD có thể gồm hai block (nắp và thân) cách nhau vài mm: gộp đúng cụm, ghi đúng vai trò tâm nắp, tâm bẫy hay đầu xả.

## 6. Xác nhận trục đứng

1. Trên mặt bằng, lưu nguyên văn mã và cỡ trong ô tag, trang, tầng, bbox chữ, tim ký hiệu trục và hệ toạ độ. Theo đường dóng đến ký hiệu. Với cụm nhiều tag chung một đường dóng (ví dụ ba trục SP/VP/WP trong hộp gen), dùng kiểu nét hoặc tuyến cùng hệ để nhận từng tim. Ghi riêng căn cứ cho từng trục.
2. Đối chiếu trên sơ đồ đứng đúng mã và đúng tầng. Ghi vị trí đổi cỡ hoặc chuyển trục khi có chứng cứ. Giữ riêng cỡ trục và cỡ nhánh nhập.
3. Khi kiểm Revit, lưu tên và phiên bản mô hình, Level, ElementId, System Type, cỡ và toạ độ hai đầu. So khoảng cao độ hình học thực phủ với Level dưới và sàn tầng trên trong phạm vi được giao. Trục nhiều đoạn thì lần qua connector vật lý để kiểm liên tục và ghi cặp ID/cổng nơi từng nhánh nhập. Báo riêng điểm còn thiếu bằng chứng về XY, chiều cao hoặc kết nối.

Khi dựng trục, ràng đúng datum nguồn (FFL trên sơ đồ đứng) với Level mô hình; đọc XYZ hai đầu, peer trung gian và mặt sàn tại tim trục. Chiều cao tới mặt dưới sàn đo trong đúng mô hình và cần nguồn kết cấu hoặc mặt cắt. Mối nối giữa nhánh ở model host và trục ở model link ghi rõ "chưa chốt" nếu chưa nối thật.

## 7. Phân biệt lơi 45°, Y và nắp thông tắc trên bản vẽ

- **Lơi 45°**: hai cổng và đổi hướng. Hình 45° trên CAD có thể chỉ là hai mép của cùng một lơi.
- **Y**: ba cổng, thân chính liên tục hai phía, nhánh nhập 45° theo hướng dòng. Y cần ba peer vật lý; một co hai cổng không thay được nút Y.
- **CO**: cleanout, cửa thăm; phân biệt với co và lơi.
- Block tên "Bend" mà hình chiếu Top thẳng theo ống chính: góc nằm ngoài mặt phẳng, phải đọc Angle cùng hai cổng vật lý trong mô hình mới xác nhận được 45°.
- Trước khi đặt family, đọc PortCount, orientation và connectivity của block nguồn; ghi riêng vị trí Y thiếu nhánh.

## 8. Bẫy Revit API đã trả giá

- `NewTeeFitting` báo **"angle too small or too large"** khi muốn Y 45°, kể cả khi đã chèn rule routing hoặc đặt Angle = 45 sau tê 90°. Cách làm đúng: chép Y mẫu đã có trong model (copy, lật quanh mặt phẳng đứng, xoay quanh Z, chỉnh `connection_diameter`).
- `NewElbowFitting` giữa hai cỡ khác nhau sẽ hỏng. Co có hai chân lệch (ví dụ DN65 chân 95/45 mm) đặt trên đoạn đứng ngắn gây lỗi **"opposite direction"**. Cách làm đúng: chép nguyên cụm phễu + bẫy mẫu, không tự dựng từng co.
- Đoạn lệch giữa hai lơi 45° quá ngắn (DN80 cần khoảng ≥ 170 mm) hoặc ống giữa tê thông hơi và Y ngắn hơn tổng hai chân fitting + 10 mm (DN50: khoảng 106 + 10 = 116 mm): không dựng được đúng hình, phải đổi tuyến hoặc dời chân VP trước khi dựng (mục 3.1 và 3.6).
- Chân fitting mẫu để tính trước (ví dụ Y thân ngang DN80): nhánh DN65 chân xuôi 83, chân ngược 115 mm; nhánh DN50 chân 56 và 106 mm. Đo trên family thật của dự án trước khi áp số.
- Chạy thử phải **commit trong `TransactionGroup` rồi rollback cả group** mới thấy lỗi lúc commit.
- Hộp thoại **"Project Not Saved Recently"** chặn `Idling` và `ExternalEvent`; bộ điều phối bên ngoài chỉ thấy Revit bận. Đóng bằng `WM_CLOSE` (tương đương Cancel) rồi báo người dùng tự Save.

## 9. Nghiệm thu

- Đọc lại từ Revit sau commit: số ống và phụ kiện; đầu hở chỉ ở chỗ chờ (miệng thiết bị, mặt trục link); dốc nhỏ nhất so với quy ước; đáy ống thấp nhất so với trần + 80; khe với bẫy; graph liên thông qua connector vật lý. Ghi biên nhận theo revision hiện hành.
- Y phải có ba peer; co hai cổng không thay Y; CO đúng vị trí tờ thiết kế. Mỗi điểm thiết bị trên CAD có một hàng trong bảng đối chiếu, toạ độ nhãn và toạ độ điểm vật lý ở hai cột riêng.
- Ghi riêng kết quả overlay (so với bản vẽ) và kết quả native (so với model). Cổng offline xanh chưa phải đạt; chỉ báo đạt sau khi đọc lại từ Revit sau commit. Phần chấm độc lập giao `revit-gauntlet-loop`.

## 10. Khi người dùng sửa tay tuyến agent đã dựng

Đừng chỉ ghi chú bằng lời; biến chỉnh sửa thành luật có tham số:

1. Chụp hai mốc trước và sau khi người dùng sửa; khoá phần tử là Comments đã gắn khi dựng hoặc khoá hình học (ElementId đổi khi Sync). Hiệu hai mốc là danh sách lỗi theo ID.
2. Đọc journal Revit đúng khoảng giờ sửa. Journal không ghi ElementId của phần tử bị sửa, nên nối bước với phần tử là suy luận qua hiệu hai mốc; gom thành luật ứng viên có tham số, kèm ca không áp dụng.
3. Mỗi vòng thêm đúng một luật. Ràng buộc cứng của luật mới lấy từ skill này, mỗi ràng buộc ghi nguồn (skill › mục). Chỉ hiệu chỉnh khi có số kỳ vọng độc lập, tức bản người đã sửa; không có thì không hiệu chỉnh.
4. Áp plan mới, commit, đọc lại từ Revit rồi mới báo đạt. Vòng xử lý xung đột ở mục 3.7 và vòng này phải là một vòng, không chạy song song cho cùng tuyến.
