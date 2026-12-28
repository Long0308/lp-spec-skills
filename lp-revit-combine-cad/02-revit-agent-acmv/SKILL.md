---
name: revit-agent-acmv
description: Dựng và kiểm điều hòa, thông gió (ACMV) trong Revit bằng agent theo bản vẽ PDF/DWG — FCU, hộp và miệng gió, ống gió cấp/hồi/tươi/hút toilet/hút bếp, ống nước lạnh CHWS/CHWR và cụm van, ống nước ngưng. Gồm luật khe hở với trần và sàn, khoảng tim cặp ống nước lạnh, dốc nước ngưng, thứ tự dựng các hệ, trình tự từ bản vẽ đến tuyến, cổng kiểm sau commit và các bẫy Revit API đã trả giá.
---

<!-- lp-combine-id:start -->
> **Module 02 của bộ `lp-revit-combine-cad`.** Sổ module, thứ tự dựng và quan hệ giữa các module nằm ở skill `lp-revit-combine-cad`, mục "Sổ module".
> - Trước khi dựng: kiểm template và màu hệ (module kiểm template), giữ bộ tờ và khung căn (module nhân bản tờ), và dùng module `01` để chỉ giữ hệ cần nhìn và crop đúng tầng bằng lệnh (`system_visibility`, `keep_only`, `crop_by_level`) thay cho bấm tay.
> - Thứ tự dựng một căn hộ: `03` thoát nước (VP → WP → SP) → `02` ACMV (FCU + CDP → TE → KE → SA/RA → FA → CHW) → `04` chữa cháy; `05` (`revit-gauntlet-loop`) chấm kết quả.
> - Ba module `02`, `03` (`revit-agent-drainage`) và `04` (`revit-agent-fp`) dùng chung một khung làm việc: đọc bản vẽ, chốt tuyến ngoài Revit, ghi model theo lô lệnh, đọc lại sau mỗi commit; cùng cách xử lý khi người dùng sửa tay. Đổi luật chung thì sửa đủ ba skill.
> - Muốn có lõi gọi bằng lệnh như `01` (REST · MCP · CLI): xem công thức chuyển tool thành module trong skill `lp-revit-combine-cad`.
<!-- lp-combine-id:end -->

# Revit Agent ACMV

> Bản công khai: đã lược dữ liệu dự án. Các công cụ nội bộ được nhắc tới (bộ ghi model, bộ giải tuyến, bộ đọc bản vẽ) không kèm kho này; skill mô tả cách làm và luật, đủ để tự dựng lại bằng công cụ của bạn.

**ACMV** là Air Conditioning and Mechanical Ventilation (điều hòa không khí và thông gió). Skill này phụ trách: FCU; hộp gió (box) và miệng gió; ống gió cấp SA, hồi RA, tươi FA, hút toilet TE, hút bếp KE; ống nước lạnh cấp/hồi CHWS/CHWR cùng cụm van; ống nước ngưng CDP. Mã và tên System Type đối chiếu theo template của dự án ở mỗi lần dựng và mỗi lần xuất. Skill còn có nhánh bóc khối lượng (BOQ); nhánh đó không kèm trong bản công khai.

Quy ước chữ trong skill: "trần" là mặt trên của trần giả; "sàn" là đáy sàn hoặc đáy dầm thấp nhất của tầng trên tại vị trí xét; mọi khe hở đều đo ở mặt ngoài bảo ôn.

## 1. Khoang dựng, thứ tự và nguyên tắc nhường

- ACMV của một căn nằm trong khoang giữa mặt trên trần của tầng đó và đáy sàn hoặc dầm của tầng trên. Thoát nước của tầng trên đi chung khoang này, nên phải đọc tuyến thoát nước trước khi chọn cao độ cho ACMV.
- Thứ tự dựng trong căn: thoát nước (VP → WP → SP) → **FCU + CDP → TE → KE → SA/RA (box, miệng, bảo ôn) → FA → CHW (kèm cụm van)** → chữa cháy. CDP đi ngay sau FCU vì nó quyết định cao độ máy; CHW đi sau gió vì cao độ của nó linh hoạt hơn.
- **Hệ chưa dựng phải nhường hệ đã dựng và nhường bản vẽ.** Không xoay hay dời FCU để né một hệ chưa dựng. Vướng hệ chưa dựng (hộp hút bếp, ống hút, hộp thoát nước) thì dời hệ đó, không dời ống nước lạnh đã bám bản vẽ.
- Khi người dùng đã đặt tay một cụm (quạt hút kèm van và côn, cụm van mẫu, một đoạn ống), giữ nguyên cụm đó và nối tiếp từ các cổng hở; không xoá để dựng lại.

## 2. Luật dựng

### 2.1 Khe hở chung

- Đáy mọi tuyến và thiết bị ≥ **trần + 80**; đỉnh ≤ **sàn/dầm − 50**; cả hai đều tính kể bảo ôn. Đỉnh tuyến KHÔNG được vượt mốc "sàn/dầm − 50"; nằm ngay dưới mốc, dù chỉ cách vài mm, vẫn đạt. Số đo lấy từ hình học thật.
- Khe 3D giữa hai hệ ≥ **25** mm ngoài bảo ôn, cảnh báo khi dưới 50. Giữa cặp ống nước lạnh và ống nước ngưng sát máy ≥ **100** mm ngoài bảo ôn, áp dụng ngay từ cổng máy, gồm cả đoạn ống và fitting gần FCU. Nếu bố trí cổng của family FCU làm khe này không thể đạt, đổi family hoặc bố trí cổng rồi đưa người dùng duyệt trước khi dựng.
- Ống gió song song: ≥ 100 mm mép ngoài tới mép ngoài.
- Đo BoundingBox thật của plenum và hộp gió trong Revit trước khi giải tuyến; bộ giải ngoài Revit chỉ có hộp bao gần đúng.

### 2.2 FCU

- **Luôn đặt đúng chiều và vị trí của bản vẽ** (CAD hoặc OCR). Không xoay FCU để né bất kỳ hệ nào.
- Cao độ máy chọn **từ đáy cổng nước ngưng**: cổng phải đủ cao để CDP dốc 1% tới điểm nhận vẫn còn ≥ trần + 80, đồng thời đỉnh máy ≤ sàn − 50. Có thể hạ máy trong khoang trần để CDP đủ dốc chui dưới trục thoát nước.
- Đổi hướng máy đã dựng: xoay quanh gốc rồi dời, không xoá và đặt lại (giữ trạng thái mirrored, cổng đọc lại khớp 0 mm).
- Family FCU có nhiều cổng (gió cấp, gió hồi, nước cấp, nước hồi, nước ngưng). Xác định vai trò cổng bằng family và bản vẽ, không chỉ tin System Classification của connector: đã gặp cổng nước ngưng mang classification SupplyHydronic.
- Đọc lại toàn bộ cổng của FCU sau **mỗi** commit (xem bẫy "plenum kéo trôi mạng").

### 2.3 CDP, nước ngưng

- Tự chảy, không bơm. **Dốc 1% liên tục** từ cổng máy tới điểm nhận (trục hoặc ống góp).
- **Chỉ dùng lơi 45°** cho mọi đổi hướng trên mặt bằng; nhánh nhập vào ống góp bằng **Y 45° xuôi dòng**. Cấm: co 90°, đoạn đứng, đoạn xiên đổi cao độ riêng, đoạn lên rồi xuống trên đường thoát.
- Cửa thăm (CO) chỉ lấy từ ống góp chính, không đặt trên nhánh. Nhánh bảo trì CO chỉ kiểm riêng khi có đúng ID và vai trò theo thiết kế.
- Tuyến bám tường hoặc bám nét bản vẽ. Đường ngắn nhất dọc nét nguồn vẫn phải kiểm bằng cổng fitting thật, độ dốc và khe hở.
- Cỡ ống: nhãn DN25 trên bản vẽ dựng bằng ống uPVC **OD 27**; kiểm cỡ khai báo và OD trong bảng kích thước của Pipe Segment, giữ nguyên nhãn DN gốc trong bằng chứng nguồn. Nhãn DN trên tờ nước lạnh có thể thuộc hệ khác: lần theo đường dóng trước khi gán cho hệ.
- Tối ưu số lần đổi hướng: gộp các đoạn đồng tuyến, thử đường ít lơi hơn, kiểm va chạm gồm bảo ôn. Mỗi chỗ vòng giữ lại phải có ID vật cản hoặc ràng buộc cổng đo được. Ghi số lần đổi hướng và chiều dài trước/sau cho từng nhánh.
- Khi thiếu khe cho CDP, các cách đã dùng được: hạ FCU; tăng dốc tuyến thoát nước của tầng trên ở đoạn giao (nếu luật thoát nước cho phép); giảm chiều dày bảo ôn CDP theo spec. Loại phương án nắn ống gió nếu khe giữa hai co không đủ hai chân co.
- Dò graph tới connector của trục sau khi nối.

### 2.4 CHW, nước lạnh cấp và hồi

- **Bám đúng XY tim tuyến CAD.** Không dời ống chính khỏi polyline để né. Xung đột giải **bằng cao độ theo từng đoạn** (cặp vẫn cùng Z trong đoạn): vượt trên ống nước ngưng, vượt trên nóc plenum. Chỉ khi không còn Z hợp lệ mới lệch XY, kèm số đo và hỏi người dùng.
- Cặp ống chính: **một cao độ Z chung** cho toàn tuyến chính, từ đầu cấp mở đầu tiên tới run của tê chính cuối, gồm cả đoạn trước và sau co, tê. **Tim–tim 200 mm.**
- Cụm van tại máy: **tim–tim 250 mm** cho cặp ống và bốn làn cổng. Cụm van đặt đúng phía máy theo bản vẽ; làn CHWS/CHWR xác định từ hai cổng run và cổng branch của tê, không mặc định. Hướng van có thể khác nhau giữa các máy; ghi hướng đã chọn, lý do và tê đích.
- Ống chính đi ngang bằng hoặc thấp hơn máy. Nhánh lấy **lên** từ tê, đi cao hơn ống chính; nhánh chỉ đi ngang hoặc đi lên vào máy; cần hạ thì hạ ở ống chính. Ngoài cụm đấu cuối sát máy, dãy Z của nhánh chỉ tăng hoặc chỉ giảm.
- **Được đi dưới thiết bị** (FCU, box, hộp gió, plenum) nếu đáy ống kể cả bảo ôn còn cách trần ≥ khe tối thiểu.
- Co đứng đổi Z đặt ở chỗ có khe dọc ≥ 2 × (bán kính + bảo ôn + khe).
- **Dời hoặc lùi van để nối thẳng trước khi thêm co.** So cả phía ống chính lẫn phía máy trên đủ bốn đường, bằng số co, tổng chiều dài ống thẳng và khe ngoài bảo ôn; ghi vector dịch. Jog nhỏ (cỡ 50 mm) thường không làm được vì ống giữa hai co quá ngắn; dời van thay vì jog.
- Chân co ăn vào chiều dài ống: co ren thép DN20 mỗi chân ≈ 36 mm nên ống giữa hai co ≥ 80 mm, giữa co và thiết bị hoặc van ≥ 45 mm. Đo lại takeout thật sau khi đặt fitting.

### 2.5 SA/RA, gió cấp và hồi

- Chuỗi: FCU → (flex ngắn) → box → ống gió → plenum/miệng theo bản vẽ. Bảo ôn ngoài ống cấp 25 mm hoặc theo spec; lấy loại và chiều dày từ phần tử mẫu đã dựng cùng hệ.
- Box FCU có nhiều connector (cửa bên, cửa sau, cổ): chỉ nối cửa dùng, cửa khác để hở.
- Flex đẩy box chạm hệ khác thì bỏ flex, ghép box thẳng vào cổng FCU.
- **Miệng gió và plenum phải khớp khung miệng trên bản vẽ**, đo theo **mặt miệng** (mặt phẳng hướng xuống thấp nhất), không theo hộp bao của family. Lệch tâm > 10 mm theo trục dài hoặc thân nằm sai phía so với cổ ⇒ chưa xong. Plenum không có mặt hướng xuống (hộp gió hồi) thì kiểm bằng hộp bao theo trục dài kèm ảnh, và ghi rõ phép kiểm đã dùng.
- Sửa lệch ngang khi cổ đã cố định ở đầu ống: kéo dài hoặc rút ống cuối đúng bằng độ lệch, căn lại plenum, kiểm mặt miệng, commit, rồi mới nối ở lô sau.
- Cổ plenum theo cỡ ống: cổ cao hơn làm nóc plenum cao lên đúng bằng (cổ căn giữa tim ống); kiểm nóc với ống chạy phía trên trước khi đổi cỡ cổ. Đổi cỡ cả nhánh có thể làm ống ngắn đảo chiều.

### 2.6 TE / KE / FA

- TE: từ cụm quạt đã có, nối tiếp từ hai cổng hở; thêm van một chiều, van ngăn lửa, van chỉnh lưu lượng theo bản vẽ và quy định cháy.
- Miệng hút toilet mặt ngang: tap shoe tròn lấy từ **đáy** ống chữ nhật → ống tròn đứng → đặt miệng mặt ngang → căn tâm → nối. Cổng: mặt miệng có z trong khoảng từ trần − 30 đến trần. Lệch thì tháo nối, dời Z, rồi kéo đầu ống tròn theo cổng miệng.
- Không chép một miệng mẫu mà instance đã bị xoay thành mặt đứng; chép ra sẽ thành miệng đứng cao hàng trăm mm.
- Ống gió tròn trong khoang hẹp cần co ngắn: tạo DuctType riêng dùng co 0,75 D thay cho co mặc định.
- Miệng khe (linear diffuser có plenum, cổ tròn giữa nóc) không lọt khe trần thì dời tối thiểu và ghi lý do (ví dụ ống nước lạnh phải vào van từ phía đó: đoạn thẳng ≥ 45 cộng một chân co).
- FA dừng hở ở đầu chờ thiết kế khi đầu chờ của riser trong link sai vị trí; ghi dx/dy/dz tới đầu chờ vào báo cáo cho người dùng sửa, không tự kéo.

## 3. Từ bản vẽ đến tuyến

1. **Chốt nguồn.** Xác định tệp, revision, trang, khu vực, view Revit, Level và template đích. Đọc lớp text/SHX/vector của PDF trước, OCR chỉ cho vùng còn thiếu. Lưu trang, bbox, nội dung gốc và giá trị đã đối chiếu. Theo đường dóng (leader) tới đoạn ống hay thiết bị. Dùng DWG và lưới trục để chốt XY, hướng và tỷ lệ. Cao độ và kích thước chưa rõ ghi là giả định hoặc điểm cần xác nhận. Nhãn kiểu SAD/RAD/FAD/TED/KED trên bản vẽ giữ cùng tên System Type chuẩn trong log.
2. **Đọc template.** Lấy đúng System Type, Duct/Pipe Type, routing preferences, family và bảo ôn từ template đang mở. Đọc thử connector trên các family trước khi chọn. Mỗi tuyến cần nguồn, đầu đến, kích thước và phụ kiện; ghi nhánh tách theo đúng điểm đấu thực.
3. **Đọc trần và kết cấu.** Từ RCP đúng tầng, nhận toàn bộ cao độ trần (CH), giữ bbox và leader, gán CH từng vùng làm mặt dưới trần, cộng chiều dày trần để có mặt trên, đọc chi tiết giật cấp. Mặt dưới sàn phía trên lấy từ geometry Floor native hoặc link đúng tầng (áp transform), đo tại XY của vùng xét; kiểm thêm geometry Beam tại cùng XY trước khi kết luận giới hạn trên. Chỉ có Level mà không có geometry thì giữ trạng thái thiếu.
4. **Chốt layout ngoài Revit (contract-first).** Mọi nhận diện và định tuyến phải chốt trên bản vẽ trước khi ghi. Plan có: ID nguồn của tuyến/nút/cổng/thiết bị/box, hướng, hệ, size, màu, toạ độ, dốc, cleanout, ràng buộc và ngoại lệ, coverage từng thiết bị CAD. Dùng snapshot chỉ đọc của model để đối chiếu cấu kiện, vật cản và cổng hiện hữu. Bộ kiểm offline xanh mới được ghi; trường thiếu bằng chứng trả về xử lý offline.
5. **Ghi theo lô, đọc lại từng lô.** Ghi model theo lô lệnh, mỗi lô một commit; đọc lại sau mỗi commit; mỗi phần tử mang Comments là khoá dạng `<HỆ>-<cụm>|<vai>` để tra lại không phụ thuộc ElementId. Chụp view 3D và ảnh từng đoạn. Một writer Revit duy nhất; các nhánh đọc PDF và đọc trần chạy song song chỉ cấp dữ liệu.
6. **Bảng đối chiếu nguồn → native.** Trước khi dựng và khi nghiệm thu, lập bảng từng đối tượng nguồn (PDF/OCR/CAD) → ID Revit: mỗi hàng mapped, missing hoặc unclear, kèm peer và lý do; coverage báo mẫu số nguồn, số khớp, số thiếu hoặc chưa rõ và native dư. Y cần ba peer vật lý đúng hướng; co hai cổng không thay nút Y; CO là cửa thăm, không phải co; một hình 45° trên bản vẽ có thể là hai mép của cùng một lơi.
7. **Quy hướng trên trang sang model.** Đọc `RightDirection` và `UpDirection` của view mặt bằng để đổi "trái/phải/trên/dưới" trên trang thành vector model trước khi chọn phía van, phía cổ.

## 4. Kiểm sau commit

- System Type và family đúng template; kích thước thực, bảo ôn và cao độ, gồm cả fitting. Đọc lại hướng và kích thước connector sau khi tạo fitting hoặc xoay family.
- **Graph qua connector vật lý**: FCU → từng miệng/plenum; FCU → từng header CHWS/CHWR; FA → đầu cấp thiết kế; từng cửa xả CDP → trục; TE và KE → thiết bị cuối. Ghi ID đầu hở, số tuyến thông trên tổng số dự kiến và nguyên nhân. Phân biệt cổng tuỳ chọn của family với connector bắt buộc; family nhiều mạch thì xác nhận từng cặp cổng theo vai trò nội bộ và System Type phía ống.
- **Giao khối** MEP trong vùng view, kể cả bảo ôn; với kiến trúc và kết cấu khi có nguồn. Báo cặp chưa tính được và vùng ngoài phạm vi.
- **CDP**: từng nhánh từ cổng máy tới trục dốc 1% liên tục, chỉ lơi 45°, Y đúng chiều; phép kiểm loại co 90°, đoạn đứng, đoạn xiên đổi cao độ riêng, đoạn lên rồi xuống. Dò tới connector trục.
- **CHW**: đọc Z cổng máy trước khi chốt Z chung; gom toàn bộ ID ống chính để kiểm min/max Z (hai cặp cùng ΔZ = 0 ở hai cốt khác nhau vẫn trượt); phân vai main/van rồi đo tim–tim 200/250 kể cả đoạn trước và sau fitting; cặp chưa phân vai để trạng thái chờ, không tính đạt; nhánh Z đơn điệu; khe ≥ 100 với CDP từ cổng máy.
- **Combine Top**: nhìn từ trên theo chiều bản vẽ, so vùng chồng hình chiếu của mọi hệ, kiểm riêng khe 3D. Ghi ID, hình chiếu, số đo và peer sau mỗi lần dời tuyến.
- **Miệng gió**: mặt miệng khớp khung bản vẽ (≤ 10 mm theo trục dài), z mặt miệng trong khoảng từ trần − 30 đến trần.
- Khi đã có ranh CH: lập danh sách ElementId có đáy thấp hơn trần + 80 hoặc đỉnh cao hơn sàn − 50 bằng geometry native.
- Ảnh đối chiếu cùng chiều bản vẽ chỉ chứng minh hình chiếu; kết nối, cao độ và giao khối phải đo trong Revit và ghi biên nhận riêng.
- Bàn giao: tệp/view, phạm vi đã kiểm, ID cấu kiện chính, ảnh, số đo và điểm còn mở. Hệ nào graph, cụm van, dốc hoặc khe chưa đủ bằng chứng thì ghi "chưa hoàn tất toàn tuyến".

## 5. Bẫy Revit đã trả giá

### 5.1 Fitting và chiều dài ống

- **Chân co ăn hết ống**: Revit báo "opposite direction" trên một ống *khác* trong chuỗi, không phải ống bị ăn. Chân co phụ thuộc họ co và tiết diện: co chữ nhật bán kính 1,0 W với ống 400×250 có chân ≈ 400 mm. Dùng họ co bán kính 0,5 W (chân ≈ 300) hoặc tăng chiều dài ống. Chuyển cỡ dài 200 đồng tâm ăn 12,5 / 187,5 về hai phía.
- **Takeoff cổ dài** (≈ 112 mm): ống nhánh cắm vào phải ≥ 160 mm, ngắn hơn thì lúc commit báo "can no longer keep connectivity" hoặc "opposite direction". Dry run có lỗi khác sẽ không chạy failure processing nên không hiện lỗi này; sửa hết lỗi trước rồi dry run lại.
- **Chuyển cỡ lệch tâm mặc định** (OffsetHeight/OffsetWidth) làm ống ngắn kề nó đảo chiều; đặt Offset = 0 thì `NewTransitionFitting` không chèn được. Dùng family đồng tâm hoặc chép một chuyển cỡ mẫu đã đúng.
- Plan có "elbow" giữa hai ống thẳng hàng là lỗi plan: gộp ống. Tê lấy lên dựng **sau** khi đã có ống nhánh. Thứ tự một lô: ống → chép cụm van → bảo ôn → co → tê → nắp → nối.
- Sau mỗi fitting: kiểm chiều dài thành phẩm, ID chi tiết trung gian và hướng hai cổng tại mối nối; trượt một phép kiểm thì dừng trước commit.

### 5.2 Plenum và miệng gió

- **Plenum đổi kích thước hoặc elevation khi regen lúc commit** kéo cả mạng đã nối (ống gió → flex → FCU → ống nước lạnh → van → CDP) trôi theo, đã gặp +50 Z. Pin FCU trong transaction không đủ. Cách đúng: đặt plenum và chỉnh hết kích thước, **tháo nối**, commit; lô sau mới nối ống với plenum. Đọc lại cổng FCU sau mỗi commit; lệch thì kéo cả mạng về.
- Ghép chỉ **cổ** plenum vào đầu ống thì thân nằm theo tham số family, lệch bản vẽ hàng trăm mm nếu chỉ kiểm cổng nối. Phải đo hộp sau mỗi lần đặt. Tham số vị trí cổ dọc thân có độ nhạy đổi dấu khi lật gương: thử một bước nhỏ (dry run) để đo độ nhạy, rồi tính Δ một lần. Muốn thân sang phía kia của cổ thì **lật gương qua mặt đứng đi qua cổ**, không xoay 180° (xoay làm đảo hướng cổ).
- **Hộp bao của plenum gồm cả phần vác góc phía sau cổ**, so với khung miệng trên bản vẽ cho sai lệch giả vài trăm mm. Đo mặt miệng (mặt phẳng hướng xuống thấp nhất).
- Tham số cỡ cổ là **instance parameter bị khoá trong project** vì family là fitting: không đổi được từ project. Cách đã chạy: mở Family Document, chép thành family mới, đổi tham số sang type, tạo type theo cỡ cần, lưu ra tệp, nạp vào project, **xoá plenum cũ rồi đặt plenum mới**. Family gốc và các plenum đang dùng không bị ảnh hưởng.
- Dời miệng theo Z: tháo nối, dời, rồi **kéo đầu ống theo cổng miệng**; không tự tính lại đường cong theo toạ độ tay.

### 5.3 Family, transaction, ID

- **Không đổi family của fitting đang nối**: Revit báo "Changing the family for a MEP fitting". Gồm cả việc đổi họ co sang family khác với co mặc định của DuctType. Muốn khác family: xoá rồi đặt mới, hoặc tạo DuctType riêng có co mong muốn.
- **`LoadFamily` phải gọi trong transaction.** Gọi ngoài transaction (trong Idling) trả false hoặc "Family loading failed". Sửa family (clone, đổi instance → type) chạy ngoài transaction trong Family Document; nạp vào project thì trong transaction.
- Helper tự mở Transaction: gọi qua Idling/ExternalEvent sau Transaction của tool, hoặc dùng API tương thích với Transaction hiện tại. Sau timeout, đọc lại trạng thái trước khi gọi lại.
- **ElementId có thể đổi sau khi Synchronize with Central.** Vì vậy mọi plan và lô lệnh tham chiếu phần tử bằng nhãn Comments (khoá cụm) thay cho ID ghi trong plan cũ.
- Khi nối, Revit có thể **tự sinh nối hoặc chuyển cỡ không mang Comments**. Xoá tuyến cũ theo Comments xong phải đọc AllRefs của cổng thiết bị và xoá riêng phần tử tự sinh, nếu không tuyến mới không nối được.
- Lô lệnh có bước đọc lại tham chiếu phần tử tạo ở bước sau sẽ lỗi và chặn commit: đặt mọi dòng đọc lại ở cuối lô.

## 6. Khi người dùng sửa tay tuyến do agent dựng

Đừng chỉ ghi chú bằng lời; biến bản sửa thành luật đo được:

1. Chụp hai mốc, trước và sau khi người dùng sửa. Khoá phần tử bằng Comments hoặc khoá hình học (ElementId có thể đổi khi Sync). Hiệu hai mốc là danh sách lỗi theo ID.
2. Đọc journal Revit đúng khoảng giờ sửa để biết người dùng đã làm bước nào. Journal **không ghi ElementId** của phần tử bị sửa, nên nối bước với phần tử là suy luận qua hiệu hai mốc; từ đó gom thành luật ứng viên có tham số, kèm ca không áp dụng.
3. Hiệu chỉnh lặp, mỗi vòng thêm đúng một luật ứng viên. Ràng buộc cứng lấy từ chính skill này, mỗi dòng ghi nguồn (mục). Không có số kỳ vọng độc lập (bản người đã sửa hoặc số thiết kế) thì không hiệu chỉnh.
4. Cổng của bộ giải xanh chỉ là xanh của mô hình. Áp plan, commit, rồi làm đúng mục 4: đọc lại ID, hình học, dốc, khe từ Revit sau commit mới báo đạt.

## 7. Báo cáo

- Bảng hệ: mã, System Type, mô tả, nguồn–đích, cấu tạo bọc và trạng thái nghiệm thu; số đếm gắn theo tệp/view/revision của snapshot, xuất lại sau khi sửa.
- Ảnh phối hợp: gán view template phối hợp của dự án vào view xuất tương thích; đọc lại `ViewTemplateId`, display style và filter trước `ExportImage`; lưu ảnh kèm biên nhận tệp/view/template. View dùng override tạm có `ViewTemplateId = -1` thì ghi rõ, không gọi là ảnh phối hợp chuẩn.
- Mặt bằng nước lạnh ghi `CHWS DN…` và `CHWR DN…` cho từng đoạn đổi cỡ và nhánh vào máy, đối chiếu DN thiết kế với đường kính và ID đoạn Revit. Mặt bằng gió: tag ống mang hệ và tiết diện, tag miệng mang mã, kích thước mặt và lưu lượng. Kích mặt, kích cổ và tiết diện ống là ba trường độc lập.
