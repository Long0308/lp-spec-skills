---
name: revit-gauntlet-loop
description: "Gauntlet Loop cho Revit API C# WPF MVVM — builder/critic tách biệt, bar cụ thể fetchable, blind A/B, verdict nhị phân, 1-gap-lớn-nhất/vòng, loop không giới hạn số vòng đến khi critic chọn bản của mình. Áp cho TOOL MỚI (mắt xích 4 của revit-plan-agent — builder revit-impl-*) lẫn POLISH TOOL CŨ (chỉ định 1 window/1 hành vi + 1 bar rồi loop). Nguồn: Matt Shumer somethingbig.ai/gauntlet-loop + we0.ai article + audit 2026-08-10. Triggers: /revit-gauntlet-loop, gauntlet, loop đến khi thắng bar, polish UI vs reference."
bundle: v6.2
bundle_date: 2026-08-13
---

<!-- lp-combine-id:start -->
> **Module 05 của bộ `/lp-revit-combine-cad`**: vòng nghiệm thu dùng cho mọi module khác (01 Selection, 02 ACMV, 03 thoát nước, 04 PCCC, 06 spec-template…). Sổ module, thứ tự dựng và quan hệ giữa các module: skill `lp-revit-combine-cad`, mục "Sổ module".
> - Đi kèm: `revit-fix-journal-milp-loop` khi người dùng sửa tay tuyến mà 02, 03, 04 đã dựng (chưa cấp số riêng).
<!-- lp-combine-id:end -->

# Revit Gauntlet Loop

> Bản công khai: các skill, agent và script được nhắc tên dưới đây (`revit-planner`, `revit-impl-*`, `revit-gauntlet-critic`, `revit-offline-selftest`, `wpf-render-check`, `kiem_*.py`…) không kèm trong kho này.

> 🔗 **Mắt xích 4/6** trong chuỗi `revit-plan-agent`: SPEC → PLAN → IMPL → **GAUNTLET (đây)** → BUILD/DEPLOY → ARCHIVE.
> Lối vào khác: `/revit-plan-agent` (bản đồ toàn chuỗi) · `revit-planner` (lead decompose) · `revit-impl-*` (builder) · `revit-gauntlet-critic` (critic) · `revit-offline-selftest` (gate offline) · `revit-handover-writer` (bàn giao).

> **Ý tưởng lõi (Shumer):** đừng để một agent build xong tự chấm rồi dừng. Giao goal cho lead → chia thành mảnh nhỏ chấm được độc lập → mỗi mảnh 1 builder + 1 critic ĐỘC LẬP context sạch → critic so ARTIFACT THẬT với BAR CỤ THỂ bằng blind A/B → thua thì nêu ĐÚNG 1 gap lớn nhất, trả về builder → lặp. **Không có số vòng tối đa** — exit là thắng bar, user dừng, hoặc hết budget.


## 🩸🩸🩸 LUẬT HÌNH + GUIDELINE — user chốt 2026-08-16

> *"mọi thứ làm phải **có hình** và **guiline html cập nhật**"*

**Một việc CHƯA XONG nếu thiếu một trong hai thứ này.** Không phải "nên có" — là điều kiện nghiệm thu.

| # | Bắt buộc | Vì sao |
|---|---|---|
| ① | **HÌNH** cho mọi thứ user phải NHÌN mới quyết được: hình học leader · bố cục UI · trước/sau · luồng phụ thuộc | chữ và bảng **không** thay được hình khi đối tượng là HÌNH HỌC |
| ② | **GUIDELINE HTML cập nhật** cùng lượt, không để lượt sau | tài liệu trễ một lượt là tài liệu **nói dối** về trạng thái hiện tại |
| ③ | Chạy `kiem_guideline_dong_bo.py --sua` | 13 bản chép phải **trùng md5 gốc**, gồm bản `Resources/Guideline` trên ProgramData — **chỗ user mở ra đọc** |
| ④ | Chạy `kiem_guideline_khop_code.py` | hằng số trong tài liệu phải **BẰNG** hằng trong code; lệch là một-đường-một-nẻo |

### 🩸 HÌNH PHẢI ĐÚNG, KHÔNG PHẢI ĐẸP

- **Toạ độ SUY TỪ SỐ THẬT** — từ nghiệm đóng hoặc từ phép đo. Vẽ tay cho cân mắt là **vẽ sai**.
- Cách làm đã có nếp: viết script sinh SVG, **in ra bảng số** để đối chiếu, rồi mới chèn vào HTML.
  Ca mẫu: hình 4 góc phần tư của luật TỰ SUY DẤU — script tính
  `E.R = A.R + (L1.U − A.U)·tan θ` rồi in `E.R = ±230.94` cho cả bốn ô trước khi vẽ.
- **SVG/HTML nội tuyến**, không ảnh nhị phân — thứ **đo được, chép lại được, diff được**.
- Ảnh sinh bởi AI **CẤM** dùng cho bất cứ hình nào mang **luật hoặc con số**.
- Nền **TRẮNG**, bảng màu **Blue Web**. 🩸 **CẤM cam / vàng / be.**
- Hình phải có **ca SAI đứng cạnh ca ĐÚNG** khi luật có hai vế — người đọc cần thấy
  *"chọn nhầm thì ra cái gì"*, không chỉ *"chọn đúng thì đẹp thế nào"*.

### 🩸 VÌ SAO THÀNH LUẬT — ca thật 2026-08-16

Luật **TỰ SUY DẤU** của `θ` được ship với **đủ chữ, đủ bảng 4 góc phần tư, cổng 7/7 XANH** —
và user vẫn phải hỏi lại: *"bây giờ logic sẽ như nào, **vẽ ra hình chưa**"*.
Bảng nói `PHẢI×LÊN ⇒ θ<0`; **hình** mới cho thấy chọn nhầm dấu thì điểm gãy **vọt qua khỏi mũi tên
rồi quặt ngược**. Cùng một con số `30`, hai hình khác hẳn — **bảng không kể được chuyện đó**.

## 1. Khi nào dùng

| Tình huống | Cách vào loop |
|---|---|
| Tool MỚI đang qua `revit-impl-*` (xem `revit-plan-agent` §3) | Wave 4-post + Wave 4e tự động dùng `revit-gauntlet-critic` (xem §5) |
| **POLISH TOOL CŨ** (UI xấu, hành vi chưa chuẩn, lag) | `/revit-gauntlet-loop {Tool}/{piece} --bar={reference}` — loop trực tiếp trên code đang có |
| Regression gate trước release | Chạy bộ bar RUNTIME đã lưu (mốc vàng) như một vòng critic-only |

KHÔNG dùng khi: bar không thể fetch/đo (critic sẽ tự bịa phép so sánh và duyệt bừa — lỗi phổ biến nhất).

## 2. BAR — phần quan trọng nhất. 3 điều kiện: NAMED · FETCHABLE · COMPARABLE

Bar registry chuẩn của hệ (chọn/ghi vào PLAN.md §Quality Bar, hoặc khai khi gọi loop):

| Piece type | Bar mặc định của hệ | Cách critic fetch | Measurable |
|---|---|---|---|
| **UI window/pane** | PNG window "Blue Web" đã ship: `/sync-extract` hoặc `/boq` (`revit-wpf-ui` §22.17) — cùng viewport | `wpf-render-check` render cả 2 phía → blind A/B | 0 lỗi thị giác lớp wpf-render-check (chữ cắt/trắng-trên-trắng/tràn) |
| **UI theme live-switch** | Checklist 9 test §22.10.12 `revit-wpf-ui` | render Light + Dark PNG | 9/9 pass |
| **Hành vi Revit API** | Bộ assertion ĐO-KHÔNG-GHI + con số vàng từ ca user đã duyệt (pattern AutoTagSmart: "ĐẾM CẮT = 0/28 cặp", tag mẫu user kéo tay làm chuẩn) | `send_code_to_revit` snippet đo | đúng ngưỡng số |
| **Build/Deploy** | exit 0 · **5 DLL tham chiếu ĐÚNG RevitAPI của năm đó** · 15 path mtime-fresh | critic TỰ chạy msbuild `/nr:false` + đọc assembly-ref + so mtime | nhị phân |
| **Perf/no-lag** | Ngưỡng thời gian (mở window <500ms; batch N phần tử <X s — PerfBench CSV pattern /setting-mepf; 12 quy tắc `lib-perf` §WPF ANTI-LAG) | Stopwatch snippet / CSV | con số |
| **Code rules** | 30 rule `revit-code-reviewer` + 21 ERR `revit-error-guardian` | grep/Read (giữ nguyên Wave 5) | APPROVE/REJECT |
| **★ KÊNH OFFLINE (2026-08-13)** — hành vi + thị giác + hồi quy, **KHÔNG cần mở Revit** | skill `revit-offline-selftest` — `vong-khep-kin.ps1` gộp 5 khâu: `B1` bộ số (`tu-kiem.py`) · `B2` build 5/5 · `B3` ảnh UI · `B4` ảnh kết quả · `B5` sổ corpus (`audit-corpus.py`) | critic **TỰ chạy một lệnh**, đọc exit code + tên khâu đỏ | **nhị phân**: exit `0` PASS · exit `1` FAIL **kèm ĐÍCH DANH khâu** |
| **★ Cửa sổ MỞ ĐƯỢC** (đứng trước mọi bar UI) | mọi khoá `{StaticResource X.*}` dùng trong XAML đều có `x:Key` trong theme | `kiem_resource.py` (`revit-offline-selftest` §2a) | nhị phân — thiếu 1 khoá ⇒ FAIL |
| **★ Chống hồi quy hình** | bộ ảnh chuẩn đã đóng băng ở `deliverables/{Tool}-REFERENCE/` + `MD5SUMS.txt` | `so-anh.py` — md5 trước, khung bao pixel sau | nhị phân + **vùng pixel đổi** |

⚠ **ĐÍNH CHÍNH bar Build/Deploy (2026-08-13)** — hai vế của bar đó đã bị phép đo bác:
**① "5 DLL ra 5 md5 khác nhau" LUÔN XANH** (`MVID` sinh mới mỗi lần biên dịch; byte-diff 3 DLL cùng tool
khác **đúng 35 byte**: PE timestamp · MVID · debug GUID · 1 ký tự đường dẫn PDB — **IL và metadata giống hệt**).
**② "đọc `AssemblyVersion` RevitAPI" cũng yếu** — Autodesk đóng băng ở **`24.3.10.0`** cho cả 2024/2025/2026.
✔ Phép **có nghĩa**: md5 của chính file `References/Revit/{năm}/RevitAPI.dll` (5 file khác nhau thật:
`29.7 · 32.8 · 33.6 · 33.9 · 35.0 MB`), hoặc kiểm ký hiệu chỉ tồn tại dưới `#if` của năm đó.
Và **15/15 đích phải đo bằng md5, KHÔNG đọc log build** — `<Copy ContinueOnError="true">` biến deploy
hỏng thành warning + exit 0. Chi tiết: `revit-offline-selftest` §6.

Quy tắc chọn bar: **chọn bar khó nhất mà agent thực sự với tới được**. Bar quá dễ → loop thoát ngay vòng 1, vô dụng. Bar không cần chạm tới 100% — nhiệm vụ của nó là không cho agent tự tuyên bố xong khi mới "khá tốt so với AI".

## 3. Vòng lặp chuẩn (mỗi piece độc lập, chạy song song giữa các piece)

```
PLAN.md §Quality Bar (bar/piece)
        ↓
BUILDER (revit-impl-* / builder polish trên code cũ — ADDITIVE ONLY)
        ↓ artifact thật
CRITIC  (revit-gauntlet-critic — sub-agent CONTEXT SẠCH, không nhận lịch sử builder)
        ↓ tự fetch bar → soi thật (PNG/msbuild/MCP đo/assembly-ref) → BLIND A/B
   OURS_WINS? ──yes→ INTEGRATE (Wave 4d wire-up + conflict-check gate)
        │no
        ↓
  biggest_gap (ĐÚNG 1 mục, có evidence)
        ↓
RE-DISPATCH builder CHỈ với biggest_gap (+ file scope cũ) → vòng mới
```

Luật vòng lặp:
- **Builder không bao giờ tự chấm** — mọi `build_verify_local: pass` trong output builder chỉ là tham khảo; critic PHẢI tự chạy lại.
- **1 gap/vòng.** Critic trả `other_findings` nhưng builder chỉ bị yêu cầu sửa `biggest_gap`.
- **Không cap số vòng.** Cap duy nhất là TÀI NGUYÊN (§6). 3x-then-escalate chỉ dành cho lỗi HẠ TẦNG (MCP đứt, MSBuild treo) — không áp cho vòng chất lượng.
- Giữa các piece: chạy song song (pipeline), piece nào thắng trước tích hợp trước.

## 4. Ghép TOÀN BỘ tài sản hiện có vào loop (reuse-first — KHÔNG phát minh mới)

| Vai trong Gauntlet | Tài sản hiện có | Ghi chú |
|---|---|---|
| Lead decompose | `revit-planner` (agent — lead) | thêm trục "judgeable": mỗi task PHẢI khai bar |
| Builder | `revit-impl-model/service/viewmodel/cmd/view` | giữ nguyên; bỏ quyền tự chấm |
| Critic tái sử dụng (pre) | `revit-impl-qaqc` Wave 4-pre/post | giữ — nhưng thêm luật 1-gap khi REJECT |
| **Critic thực tế (mới)** | `revit-gauntlet-critic` | góc phần tư trống: context sạch × soi thật |
| Critic rules | `revit-code-reviewer` Wave 5 | giữ nguyên binary APPROVE/REJECT |
| Kênh pixel | skill `wpf-render-check` + `LP/Tools/WpfRenderHarness/` | đã bắt 4 lỗi mà build 0-error bỏ lọt |
| **★ Kênh OFFLINE (mới 2026-08-13)** | skill `revit-offline-selftest` + `LP/AutoTagSmart/design/qaqc/` (mẫu chạy được) | 4 kênh + 1 verdict nhị phân, **critic chạy được KHI KHÔNG CÓ REVIT** — trước đây mọi bar hành vi đều phải chờ MCP |
| Kênh runtime | MCP `send_code_to_revit` + skill `revit-code-execution`, `revit-mcp-pitfalls` | pattern đo-không-ghi AutoTagSmart |
| Kênh E2E desktop | skill `windows-desktop-e2e` (pywinauto UIA) | khi cần click thật ngoài Revit |
| Sửa build (BUILDER role, không phải critic) | `revit-build-resolver` | nó tự sửa → xếp vai builder; verdict cuối thuộc gauntlet-critic |
| Budget/watchdog | `revit-error-guardian` (token caps 50k/80k) | trở thành van budget của loop |
| Progress page | HANDOVER + `docs/gauntlet/{tool}-progress.md` | mỗi vòng append: round, verdict, gap, PNG link — user xem không cần ngắt loop |
| Trích bài học (Step 8 Shumer) | `revit-handover-writer` (agent) + Post-Tool 8-Step + error-db | MỞ RỘNG: mọi loop kết thúc phải ghi lesson (không chỉ khi có .csproj mới) |

## 5. Gắn vào pipeline v6.x (ADDITIVE)

- **PLAN (`revit-planner` agent)**: PLAN.md thêm section `## Quality Bar (Gauntlet)` — mỗi task/piece: bar + fetch_cmd + measurable. Self-review thêm ô: *"Mọi piece UI/hành vi có bar named-fetchable-comparable"*.
- **IMPLEMENT (`revit-impl-*` agents)**:
  - Wave 4-post: qaqc (reuse) **+ `revit-gauntlet-critic`** (reality) chạy song song, cả hai PASS mới qua Wave 5.
  - **Wave 4e (MỚI, sau 4d wire-up)**: render CỬA SỔ ĐÃ LẮP RÁP (không phải XAML rời DataContext giả) → blind A/B lần cuối vs bar UI. Trám lỗ "không ai nhìn window sau khi lắp".
  - Feedback re-dispatch: CHỈ biggest_gap.
- **POLISH TOOL CŨ**: bỏ qua PLAN, khai piece + bar trực tiếp → vòng §3 trên code hiện có. ADDITIVE ONLY — không xoá code đang chạy.

## 6. Stop conditions & budget (đúng thứ tự ưu tiên)

1. Critic chọn bản của mình trong blind A/B (OURS_WINS) → INTEGRATE.
2. User dừng (xem progress page rồi quyết).
3. Budget: error-guardian chạm cap token / user đặt trần chi phí — báo user với trạng thái vòng cuối, KHÔNG tự tuyên bố "đạt".
4. Cải thiện giữa 2 vòng < ngưỡng đáng kể → ESCALATE_USER (người quyết, không phải agent).

## 7. Những thứ GIẾT loop (tự kiểm trước khi chạy)

- **Bar mơ hồ** ("production-ready", "đẹp hơn") → critic tự bịa so sánh và duyệt mọi thứ. Lỗi số 1.
- **Builder tự chấm** — kể cả gián tiếp qua schema tự khai PASS.
- **Critic mềm** — chấm điểm /10 (trôi lên), "gần đạt", nhận summary thay artifact.
- **Thoát theo số vòng** — "3 lần rồi thôi" là phản-Gauntlet; cap chỉ áp cho tài nguyên.
- **Over-specify** — lead chỉ giao goal + bar; để builder tự chọn đường. Mỗi chỉ thị thừa là một quyết định agent không được tự tối ưu.
- **Tiền đề LỜI KỂ đội lốt PHÉP ĐO** (§8) — bar đúng nhưng đặt trên nền cát thì cả loop chạy sai hướng.
- **★ BAR "LUÔN XANH" — phép kiểm trông nghiêm mà chứng minh SỐ KHÔNG** (bổ sung 2026-08-13). Nguy hiểm hơn bar mơ hồ: bar mơ hồ **trông** yếu, bar luôn-xanh **trông** chặt chẽ và có số. Bảy phép đã trả giá — chi tiết + phép thay thế nằm ở skill `revit-offline-selftest` §6:

| Bar giả | Vì sao LUÔN XANH / vô nghĩa | ✔ Bar thay thế |
|---|---|---|
| *"N cấu hình ra N md5 khác nhau"* | `MVID` sinh mới mỗi lần biên dịch — **cùng mã nguồn, 2 lần build ⇒ 2 md5 khác** | md5 của chính `References/Revit/{năm}/RevitAPI.dll` |
| *"`build error=0` ⇒ chạy được"* | `StaticResource` giải **lúc chạy** — hụt 1 khoá là tool **không mở được**, build vẫn xanh | cổng `kiem_resource.py` + phép E2E **đứng trước tất cả: MỞ ĐƯỢC CỬA SỔ** |
| *"hàm chấm báo 0 lỗi"* | chấm **tập phần tử khác** (3/6 tuyến) và **toạ độ khác** (xin ≠ sau khi kẹp) với hàm vẽ ⇒ điểm số của **một bài toán khác** | cổng `⚠ LỆCH THƯỚC`: nổ khi *đếm-sau-khi-vẽ ≠ đại lượng-lý-thuyết*; **preview phải chạy CÙNG công thức với engine** |
| *"mọi cặp LIỀN KỀ trong dung sai"* | **dung sai không bắc cầu**: `0 · −0.4 · −0.8` dung sai `0.5` ⇒ liền kề đều đạt, cặp `(0, −0.8)` đảo thật `0.8` | đếm **THEO CẶP**; boolean định nghĩa **qua** đại lượng đếm được |
| *"chữ đã vẽ ra"* | font thiếu glyph ⇒ WPF vẽ **ô vuông rỗng**, ảnh vẫn ra, md5 vẫn ổn định | cổng `CharacterToGlyphMap.ContainsKey` |
| *"ảnh render đẹp"* | nếu ảnh do **bộ giải viết lại độc lập** vẽ: engine sai mà bộ vẽ đúng ⇒ **ảnh vẫn đẹp** | ảnh đó là **THƯỚC + đặc tả nhìn được**, không phải cửa nghiệm thu; muốn thành cửa thì phải nạp thẳng DLL và gọi đúng hàm tool gọi |
| **★ *"bản CŨ và bản MỚI cho cùng kết quả"*** | 🩸 **LUÔN XANH khi cả hai cùng ăn MỘT ĐẦU VÀO HỎNG.** Ca thật AutoSleeve 2026-08-16: `Solid.GetBoundingBox()` trả hộp ở hệ RIÊNG của solid ⇒ mọi bao hình dồn về quanh gốc toạ độ ⇒ tiền-lọc cho qua **99,9996%** (đúng ra 0,0171%), `Scan.Boolean` **234 s**. Bản cũ và bản mới + lưới không gian sai **giống hệt nhau** ⇒ mọi A/B xanh; **đối chứng `SOT=0` cũng xanh** vì lưới trung thành với đầu vào hỏng | bar phải chạm **ĐẦU VÀO**, không chỉ chạm phép biến đổi: ① ngưỡng trên chính **tỉ lệ lọc** (`bboxPass/cap > 50%` ⇒ nổ, chỉ đích danh hàm) · ② cổng cơ học quét **mọi** lời gọi API bẫy, miễn trừ phải khai TÊN HÀM · ③ dấu hiệu: bao hình **đối xứng quanh gốc** (`min ≈ −max`) |
| **★ *"đã có bộ đếm in ra log"*** | 🩸 Bốn bộ đếm đã in đúng `bboxPass=99,9996%` ra CSV **suốt nhiều phiên — và không ai đọc**. Thêm bộ đếm mà không thêm ngưỡng là **thêm một chỗ để lỗi ẩn nấp một cách có tài liệu** | **con số + NGƯỠNG + LỜI TỐ CÁO**. Kèm một script so mốc chạy được bằng một lệnh, và **chứng minh nó ĐỎ trên chính bộ số trước-vá** |
| *"corpus không báo hồi quy"* | 🩸 **CẤM dùng corpus làm cửa nghiệm thu của chính bản vá sinh ra nó** — vòng lặp kín, không thông tin mới | corpus để **truy vết + khoanh vùng**; cửa vẫn là đọc lại từ Revit API ở **lượt gọi RIÊNG sau một nhịp `Idling`** |
| **★ *"đối tượng dựng được / còn sống"*** | 🩸 **`IsAlive` đo LUỒNG, không đo CỬA SỔ.** Ca thật BOQ 2026-08-19: sổ ghi `S5.0.PopupMo=song` — **đúng**, vì STA thread sống thật; nhưng cửa sổ đã **ném lúc `Arrange` 55 ms sau** và `catch` nuốt trọn ⇒ user không thấy popup nào. Trạm khai đúng thứ nó đo, chỉ là **đo một thứ khác với thứ đang hỏi** | bar phải chạm **CHÍNH THỨ USER NHÌN**: render ra ảnh + đếm điểm ảnh, hoặc đọc đường ghi vết của chính đối tượng đó — không nhận proxy |
| **★ *"cổng dựng đối tượng rồi, xanh"*** | 🩸 **Cổng dựng ĐÚNG MỘT LẦN trong một tiến trình.** Lỗi `static Brush` chưa `Freeze()` **chỉ lộ ở lần THỨ HAI** (Freezable sinh trên luồng STA #1, dùng lại ở luồng STA #2 ⇒ ném). Cổng render popup của BOQ xanh suốt nhiều tháng vì chưa bao giờ dựng popup thứ hai | bar phải dựng **ÍT NHẤT HAI LẦN trong CÙNG tiến trình** — đây chính là *"cổng phải chạm chỗ hai bản TÁCH NHAU"* áp cho vòng đời đối tượng |
| **★ *"cổng biên dịch bản Lib canonical"*** | 🩸 Cổng dựng `Lib/Perf/ProgressPopupHost.cs`, còn tool **ship bản COPY riêng** (`BoqProgressPopupWindow.xaml.cs`) ⇒ **cổng không bao giờ chạm mã thật sự chạy**. Xanh 100% mà bug sống nguyên | cổng phải nạp **đúng file nằm trong `.csproj` của tool**; nếu không dựng được (XAML) thì thay bằng **cổng CƠ HỌC quét mã nguồn** — rẻ, chính xác, phủ mọi bản copy |
| **★ *"bộ đếm tăng ⇒ hồi quy"*** | 🩸 **Chính người vá bẻ hỏng thước.** `fec_trong_vong_lap` đi `213 → 426 → 0`: bản vá giữa để bộ đếm **ĐỨNG TRƯỚC** nhánh cache và gọi **2 lần** ⇒ `426 = 2×213`, nó đổi từ đếm *"FEC chạy"* sang đếm *"vào nhánh"*. Hai số **đo hai thứ khác nhau** | sửa nhánh mà bộ đếm cắm ở nhánh CHA ⇒ **bộ đếm đổi NGHĨA**; mọi so sánh trước/sau vô giá trị tới khi đặt lại thước. Kiểm bằng câu hỏi *"bộ đếm này còn đếm đúng cái tên nó mang không?"* |
| **★ *"bar bảo toàn kết quả xanh ⇒ không hồi quy"*** | 🩸 **Bar chỉ phủ được thứ nó ĐỌC.** Bar K7 của BOQ đọc `dong`+`kl` — **không nhìn thấy giá trị ô CÔNG THỨC** (cột do Excel tính, không do tool ghi). Tắt `Calculation=xlManual` rồi quên tính lại trước khi lưu ⇒ file mang số cũ, **bar vẫn xanh 17/17** | liệt kê **thứ bar KHÔNG đọc** rồi tự hỏi *"đường vá này có chạm vào chúng không?"*. Chạm ⇒ phải thêm phép đọc riêng, không mở rộng bar bằng niềm tin |
| *"log build không báo lỗi ⇒ deploy đủ"* | `<Copy ContinueOnError="true">` biến deploy hỏng thành warning + **exit 0** — *"build xanh, Revit chạy DLL cũ"* | **đo md5 tại từng đích**, KHÔNG đọc log build |

- **★ Critic nhận verdict PASS offline làm "xong"** — kênh offline **không thay E2E**. Danh sách 8 loại lỗi mà **không kênh nào** bắt được (IUpdater đè ở `Idling` **sau commit** · sai hệ trục view · crop/link · lag/văng · family `.rfa` · phần tử không đọc được thuộc tính…) nằm ở `revit-offline-selftest` §0. Critic PASS offline chỉ được kết luận *"không có hồi quy đã biết"*, **không** được kết luận *"đúng"*.


### 🩸🩸 BẪY THƯỚC KHI ĐỌC LOG — REVIT CHUYỂN HƯỚNG `%TEMP%` (2026-08-19)

Log ghi bằng `Path.GetTempPath()` **từ trong Revit** KHÔNG nằm ở `%TEMP%` của shell.
Revit đặt `TEMP` của tiến trình vào `%LOCALAPPDATA%\Temp\{GUID}\`, **GUID mới mỗi phiên**.

Ca thật: đọc thẳng `%TEMP%\LPOpenBIM_ProgressPopup.log` ra file **mtime 08:34** của một tiến
trình khác, không có dòng nào của lượt 12:51 ⇒ lead kết luận *"`Show()` không ném"* — **SAI**.
File thật nằm ở `…\Temp\{GUID}\` và **có nguyên vẹn stack trace**.

```bash
# ❌ SAI — đọc file của tiến trình KHÁC; vắng dòng ⇒ kết luận ngược
cat "$TEMP/TOOL.log"

# ✅ ĐÚNG — quét mọi bản, so GIỜ SỬA với GIỜ SỰ KIỆN
find "$LOCALAPPDATA/Temp" -maxdepth 2 -name "TOOL.log"   | while read f; do echo "$(stat -c '%y' "$f" | cut -c1-19)  $f"; done | sort
```

**Luật:** *"file log không có dòng nào"* **KHÔNG** chứng minh code không chạy — trước hết phải
chứng minh mình đang đọc **đúng file của tiến trình đó**. Cùng họ với `⓿y8c` (BẪY DLL CŨ —
ba nơi, không phải một): **thứ có nhiều bản thì phải khai bản nào**.

## 7b. 🩸🩸 BAR KHÔNG FETCH ĐƯỢC ⇒ ĐỪNG CHẠY LOOP — **ĐI LÀM CHO NÓ FETCH ĐƯỢC**

> **Ca thật AutoTagSmart 2026-08-19 → 20.** User báo tool bị delay. Tôi có bar **NAMED**
> (`10 ms / 11 ms`, số đo ngày hôm trước) nhưng **không có cách lấy số hiện tại** — không trạm
> nào trong `GiaiCumSortTag` có đồng hồ. **Ba lượt liền** tôi đi "tìm nguyên nhân delay" bằng suy
> luận, và **cả ba lần đều đoán sai**.

### Ba điều kiện của bar — thiếu cái nào thì việc cần làm là KHÁC nhau

| Thiếu | Việc ĐÚNG phải làm | Việc SAI hay mắc |
|---|---|---|
| **NAMED** | hỏi user chốt bar, hoặc lấy mốc vàng từ lần đo trước | tự đặt bar tròn trịa (*"dưới 500 ms"*) — bản `539 ms` vẫn suýt lọt |
| **FETCHABLE** | **dựng phép đo trước, chạy loop sau** | chạy loop và để critic tự bịa phép so |
| **COMPARABLE** | chuẩn hoá đơn vị + điều kiện đo (nguội/ấm, cùng model, cùng view) | so lượt NGUỘI với lượt ẤM ⇒ kết luận ngược |

### 🩸 Luật

1. **Bar không FETCH được ⇒ việc của lượt này là DỰNG PHÉP ĐO, không phải chạy loop.**
   Đó vẫn là công việc thật, chỉ khác pha.
2. **Nói ra là mình đang đi NGOÀI loop.** Không chạy loop khi bar chưa fetch được là **đúng luật**;
   *im lặng* đi ngoài loop mới là chỗ sai — user không biết đang được phục vụ bằng suy luận hay
   bằng phép đo.
3. **Dựng đo xong phải BẮT ĐƯỢC SỐ trước khi kết luận.** Chỗ này tôi vấp thêm hai lần liền:
   - đặt bảng đồng hồ ở **cuối hàm** mà hàm có **3 câu `return`** ⇒ log in **0 lần**;
   - vá xong thì dòng đồng hồ mang `⏱` bị **bộ lọc log chế độ LIVE nuốt** (nó chỉ cho lọt
     `⛔ ⚠ 🩸 ❌`) ⇒ vẫn **0 lần**.
   🩸 **Dòng ĐO phải lọt bộ lọc ở MỌI trạng thái, không chỉ khi báo động** — một công cụ đo chỉ
   hiện ra lúc hỏng thì không đo được lúc lành, và ta mất luôn mốc so.

### 🩸🩸 VÀ ĐÂY LÀ KẾT CỤC — vấn đề hiệu năng TỰ BIẾN MẤT khi sửa đúng gốc

Nguyên nhân thật **không phải** thuật toán chậm:

```
20/08 sang   SortGrowSign = 1 (mac dinh CU) ep PHIA LEN
             => cum roi vao vung dong tag: DEM CAT 44 · de tag CO SAN 29
             => vong quet 4 to hop x oTran khong bao gio cham `diem == 0`
             => KHONG THOAT SOM        =>  610 .. 1502 ms   (phanh o tag #4)

20/08 chieu  PHIA suy tu THU TU PICK  =>  DEM CAT 0..2
             => `diem == 0` => break ngay =>  10 .. 27 ms   (18 luot, 0 luot phanh)
```

**Không một dòng tối ưu nào được viết.** Sửa đúng gốc (phía) thì hiệu năng tự về mốc vàng.

⇒ **Trước khi mở loop tối ưu tốc độ, hỏi: "cái chậm này có phải TRIỆU CHỨNG của một lỗi ĐÚNG/SAI
không?"** Nếu có, sửa đúng/sai trước. Loop tối ưu chạy trên một hệ đang **làm sai việc** sẽ tối ưu
đúng cái không nên tồn tại.

### Phép tự kiểm 30 giây trước khi gọi loop

```
[ ] bar có TÊN, và tên đó trỏ tới một CON SỐ ĐÃ ĐO (không phải ngưỡng tự đặt)
[ ] chạy được MỘT lệnh lấy số hiện tại  →  nếu KHÔNG, dừng: đi dựng phép đo
[ ] số hiện tại và bar CÙNG điều kiện (nguội/ấm · cùng model · cùng view · cùng đơn vị)
[ ] đã hỏi: cái chậm này có phải TRIỆU CHỨNG của một lỗi đúng/sai không
```

Ra dòng nào chưa tick ⇒ **chưa được gọi loop**.


## 8. LỜI KỂ ≠ PHÉP ĐO — khai tiền đề (bắt buộc từ 2026-08-12)

Bằng chứng từ chính phiên 2026-08-12 (chẩn lỗi gõ tiếng Việt ra `?`):

| Tiền đề | Loại | Kết cục |
|---|---|---|
| "`ui:FluentWindow` có tội" | giả thuyết | **BỊ PHÉP ĐO BÁC** — `Window` trần hỏng y hệt |
| "`Owner` là đường ANSI" | giả thuyết | **BỊ PHÉP ĐO BÁC** |
| "modal khác modeless" | giả thuyết | **BỊ PHÉP ĐO BÁC** |
| "Rename Family gõ đúng" | **tiền đề nền** dùng để loại bộ gõ | **CHƯA TỪNG ĐƯỢC ĐO** — chỉ là lời kể, nhưng đã được dùng như sự thật suốt nhiều vòng |
| "`run.jsonl` biến mất" | kết luận của lead | **agent bác lại đúng** — tệp có thật, lead đọc nhầm lỗi đường dẫn Python |

3/3 giả thuyết sai bị đo bác — đó là loop hoạt động ĐÚNG. Cái suýt giết loop là **tiền đề thứ 4**:
một lời kể chưa đo, nằm dưới đáy, khiến mọi vòng phía trên loại nhầm nghi phạm.

### Luật

1. **Mọi bar và mọi tiền đề phải gắn nhãn**: `[ĐO]` (có lệnh + số + ngày) · `[KỂ]` (user/agent nói, chưa chạy) · `[SUY]` (suy luận từ hai loại trên).
2. **PLAN.md §Quality Bar phải có cột `premise_status`.** Bar dựng trên tiền đề `[KỂ]` ⇒ vòng đầu tiên của loop là **ĐO CHÍNH TIỀN ĐỀ ĐÓ**, không phải build.
3. **Cấm nâng cấp `[KỂ]` → `[ĐO]` bằng cách lặp lại.** Nhắc 3 lần vẫn là lời kể.
4. **Critic bác builder ⇒ builder PHẢI kiểm lại bằng ĐO**, không được "nhận cho xong" rồi sửa mò. Builder có quyền phản-bác critic — nhưng chỉ bằng số đo mới, không bằng lập luận.
5. **Lead sai thì agent phải nói** — và lead phải đo lại trước khi giữ nguyên kết luận (ca `run.jsonl`).
6. Ghi vào progress page mỗi vòng: `premises_measured` / `premises_assumed` — để người đọc thấy nền móng, không chỉ thấy verdict.

## 8b. 🩸🩸 LEAD PHẢI TỰ CHẠY LẠI CỔNG — verdict builder tự khai chỉ là THAM KHẢO (user chốt 2026-08-13)

> **User chốt:** *"Tự chạy lại trọn bộ cổng — không tin lời builder tự khai. Đây là kỷ luật đã cứu tôi vài lần."*

`§7` đã cấm **builder tự chấm**. Mục này chặn lỗ hổng còn lại: **lead ĐỌC báo cáo builder rồi tin luôn**.
Báo cáo builder có thể **thành thật mà vẫn sai** — nó chạy cổng của chính nó, trên cây nguồn của
chính nó, tại thời điểm của chính nó. Cả ba thứ đó đều trôi.

### Bốn phép lead phải TỰ làm, mỗi lần nhận báo cáo — không uỷ quyền

| # | Phép | Vì sao — ca thật 2026-08-13 |
|---|---|---|
| ① | **Tự chạy lại TOÀN BỘ cổng**, kể cả cổng builder khai `DAT` | Builder khai đủ; lead chạy lại mới thấy một cổng **không in verdict** (`exit=0` nhưng chữ khác mẫu lọc) — không chạy thì không biết |
| ② | **So GIỜ SỬA FILE với GIỜ BUILD** trước khi deploy | Deploy `12:14` **không khớp mã nguồn**: builder sửa thêm `12:16` sau khi code review trả về. Không so giờ ⇒ user test nhầm DLL, mọi kết luận sau đó vô giá trị |
| ③ | **Đối chiếu md5 từng đích với `bin`**, không so ba đích với nhau | Ba đích giống nhau vẫn có thể **cùng cũ**. Phép đúng: `md5(đích) == md5(bin)` cho **từng năm** |
| ④ | **Đọc log E2E của user, không đọc verdict offline** | `8/8 cổng DAT` + `build 5/5` + `deploy 15/15` mà lượt bấm thật vẫn ra **27 cặp cắt**. Cổng offline **không thay được lượt bấm của user** |

### 🩸 Ba loại "xanh giả" mà chỉ lead mới bắt được

**① Cổng MÙ MỘT PHẦN — chạy `DAT` cả ngày trong khi chỉ nhìn thấy nửa dữ liệu.**
`kiem_resource.py` dùng regex `Sx\.[A-Za-z0-9_]+` ⇒ **dừng ở dấu chấm thứ hai** ⇒ khoá `Sx.Icon.MepTren`
**không khớp ở CẢ HAI vế** ⇒ khoá hụt kiểu đó cho ra **XANH**. Sau khi vá: số khoá cổng nhìn thấy
**`47 → 88`** — **41 khoá chưa từng được soi**. Cổng này chính là cổng dựng ra để chặn lỗi
*"cửa sổ không mở được mà build vẫn xanh"*.
⇒ **Hỏi mỗi cổng: nó nhìn thấy BAO NHIÊU trên tổng bao nhiêu?** Cổng không khai mẫu số là cổng chưa tin được.

**② Cờ tuỳ chọn `= null` mặc định làm lỗi IM LẶNG.**
`tagVuaTao` được truyền đúng ở 4/6 call-site, **rơi ở `RequestHandler.cs:1046`** — mà đó lại là
call-site luồng user đi qua. Vào tới hàm giải thì danh sách rỗng ⇒ **cả một nhánh mới chết hoàn toàn**,
không ngoại lệ, không cảnh báo, build xanh, cổng xanh. Log tự tố cáo bằng cách **trỏ tới một dòng
không tồn tại** (`xem B3 ④ … phía trên` — không có dòng nào).
⇒ **Thêm tham số tuỳ chọn vào hàm nhiều call-site ⇒ BẮT BUỘC có cổng đếm số call-site chưa truyền.**

**③ Lời từ chối chặn được cấp NÀY nhưng không chặn cấp KIA.**
Vá `Row.TuChoiXep` + 6 cửa chặn cho **từ chối cấp HÀNG** ⇒ `kiem_chan_tuchoi` `DAT`.
Nhưng **từ chối cấp CỘT** vẫn để đường ghi chạy: log khai `TỪ CHỐI CỘT 12 tag · KHÔNG ghi gì`
mà bản vẽ ra **27 cặp cắt**.
⇒ **Vá một cấp không suy ra vá cấp khác.** Cổng phải phủ **từng cấp riêng**.

### 🩸 Lead cũng sai — đếm ra mà đối mặt

Cùng phiên `2026-08-13`, **6 số liệu lead đưa cho builder bị phép đo bác**:

| lead khai | phép đo |
|---|---|
| "bóng đổ gây lag" | bỏ đi **CHẬM HƠN** (`+0.1…+1.7 ms`) |
| "ô vuông = glyph thiếu font" | đo pixel: **4/4 ký tự CÓ glyph**; thật ra là `SymbolIcon` 14 px + **mỗi nút mang HAI hình** |
| "có lượt ghi ma sau tự kiểm" | **không có** — chính user bấm nút giữa hai lần đo |
| "8 231 ký tự trên màn hình" | **3 641** — regex đếm cả `ToolTip` đã ẩn lẫn `Visibility=Collapsed` |
| "`CoChuChoBangKc` là thủ phạm lag" | **1.2%** tổng chi phí; thủ phạm là **đọc file cấu hình 9 713 B từ ĐĨA, 4 lượt mỗi phím** |
| "`Recount` gây 2 giây" | 2 giây nằm **TRƯỚC** khi một dòng code Recount nào chạy |

Và **chính hợp đồng do lead đặt ra đẻ ra bug nặng nhất ngày**: *"thà để nguyên trạng còn hơn kẹp
mũi tên rồi báo thành công"* — đúng cho tag user vẽ sẵn, **sai cho tag tool vừa tạo 3 giây trước**,
vì "nguyên trạng" của chúng là **XÉO THUẦN** phạm `§00`, và chính tool đẻ ra nó.

⇒ **Số của lead cũng phải mang nhãn `[ĐO]`/`[KỂ]` như mọi tiền đề khác (`§8`).** Giao việc kèm số
`[KỂ]` thì **nói rõ là chưa đo** và dặn builder **tự đo lại, bác được thì bác**. Builder bác lead
bằng số ⇒ **builder đúng**, sửa hướng ngay, đừng bắt nó theo.

### Câu chốt

> **Cổng xanh chứng minh "không có hồi quy ĐÃ BIẾT". Nó không chứng minh "đúng".**
> Chỉ **lượt bấm thật của user** mới nói được điều đó — và khi log của user mâu thuẫn với verdict
> offline, **log của user thắng**.

## 9. Sau loop — bắt buộc trích bài học

Mỗi loop kết thúc (thắng hay dừng): ghi vào HANDOVER + nếu lesson tái sử dụng được → skill/error-db entry (pattern: 4 lỗi thị giác AlignCeiling → skill `wpf-render-check`). Vòng sau phải xuất phát từ bài học vòng trước — đó là nửa giá trị của phương pháp.

---

## 10. ⚡ PLAYBOOK TỐI ƯU TỐC ĐỘ — 8 kỹ thuật, mỗi cái kèm SỐ ĐO THẬT

> 🩸 **BỘ LUẬT CÓ HÌNH — ĐỌC TRƯỚC KHI TỐI ƯU BẤT CỨ THỨ GÌ:**
> `docs/guideline/GUIDELINE-TOI-UU-TOC-DO.html` (bộ hình minh hoạ, không kèm trong bản công khai) — 4 hình SVG toạ độ **suy từ số ĐO**
> (biểu đồ chia trạm · phễu tiền-lọc TRƯỚC/SAU · bảng đổi thước · hình siêu tập 3 lớp)
> + bảng tự kiểm 8 ô. Chữ và bảng **không** thay được hình khi đối tượng là tỉ lệ và hình học.

> Rút từ ca AutoSleeve 2026-08-16/17: **248.300 ms → 9.759 ms (25,4×)**, riêng
> `Scan.Boolean` **234.597 → 722 ms (324,9×)**, mà **`boolHit` giữ nguyên `379 == 379`** và
> `SOT = 0`. Đây là thứ tự đã chạy thật — làm đúng thứ tự thì tìm ra gốc trong một buổi;
> làm sai thứ tự thì tối ưu nhầm chỗ ba phiên liền (đã xảy ra: một lưới không gian + một cổng
> 5,7 triệu cặp được dựng ra mà **không ăn một mili-giây nào**).

### Quy trình 5 bước — KHÔNG được đảo

```
① CHIA TRẠM  →  ② TỈ LỆ TRÚNG  →  ③ GIÁ THẬT CỦA HÀM ENGINE GỌI
                                        ↓
                 ⑤ BAR BẢO TOÀN KẾT QUẢ  ←  ④ RẺ ĐỨNG TRƯỚC ĐẮT
```

### K1 · CHIA TRẠM TRƯỚC, ĐỪNG ĐOÁN

Bấm giờ **từng trạm có TÊN**, ghi ra sổ append-only. Đừng tối ưu khi chưa biết trạm nào ăn.

```
Scan.MepSolids   6.752 ms      Scan.HostSolids  120 ms
Scan.Grid            8 ms      Scan.Boolean 234.597 ms   ← 97,1% NẰM Ở ĐÂY
```
🩸 Trước khi chia trạm, tôi đã tin *"cache hình học chậm"*. Chia xong: lấy hình **rẻ**
(6.752 + 120 ms), toàn bộ thời gian nằm ở phép boolean. **Sai giả thuyết ngay từ tiền đề.**

### K2 · TỈ LỆ TRÚNG (hit rate) — dấu vân tay của TIỀN-LỌC HỎNG

```
boolHit / boolOp = 379 / 10.709.343 = 0,0035%
```
🩸 **Tỉ lệ trúng phi lý KHÔNG có nghĩa "việc vốn đắt" — nó có nghĩa TIỀN-LỌC ĐANG CHẾT.**
Luật: mọi vòng lặp N×M phải in **cả tử lẫn mẫu** ở mỗi tầng lọc
(`capBrute → cap → bboxPass → boolOp → boolHit`). Thiếu mẫu số thì không ai biết tầng nào chết.

### K3 · GIÁ THẬT CỦA ĐÚNG HÀM ENGINE GỌI — phản chiếu vào DLL ĐANG CHẠY

Khi hàm không tách được khỏi `Document`, **không cần build lại**: gọi thẳng bản đang nạp trong Revit.

```csharp
var asm = AppDomain.CurrentDomain.GetAssemblies().First(a => a.GetName().Name == "<Tool>");
var m   = asm.GetTypes().First(x => x.Name == "<Lớp>")
             .GetMethods(BindingFlags.Public | BindingFlags.Static).First(x => x.Name == "<Hàm>");
var sw = Stopwatch.StartNew(); foreach (var e in items) m.Invoke(null, new object[] { e });
```
Cho ra bảng phân rã **không thể đoán được**:
```
IsVerticalMep 94 ms · IsMepFitting 8 ms
GetElementSolidLocal 4.919 ms (0,47 ms/phần tử)
BuildFittingProxySolids 8.087 ms (1,46 ms/phụ kiện)   ← đắt nhất, và tôi đã đoán nhầm sang chỗ khác
```
Chính bảng này **lật ngược** một kết luận tôi vừa rút ra từ phép đo mô phỏng.

### K4 · 🩸 BA CÁCH ĐỔI THƯỚC làm PHÉP ĐO THẬT cho ra KẾT LUẬN NGƯỢC

| đo | kết luận rút ra | thước đã bị đổi ở đâu |
|---|---|---|
| dựng hình toàn bộ 156 ms; lọc trước 284 ms | *"lọc trước CHẬM HƠN — bỏ"* | đo ở `Medium` + **cache đã ấm**; engine chạy `Fine`, mà **`Fine` KHÔNG được cache** (lượt 1 `2.420`, lượt 2 `2.373` ms) |
| `Medium` 263 ms vs `Fine` 2.420 ms | *"hạ Medium cho nhanh"* | `Medium` trả **5.709** solid vs `Fine` **10.426** ⇒ mất hình **4.717** phần tử ⇒ **SÓT kết quả** |
| tỉ lệ lọc `0,176%` trên cổng tự sinh | *"lưới lọc rất tốt"* | cảnh tự sinh là **khối lập phương**; hình thật là hộp **dài và dẹt** ⇒ lưới trả **toàn bộ** |

⇒ **Số để quyết phải là: ĐÚNG hàm · ĐÚNG mức chi tiết · ĐÚNG trạng thái cache mà engine gặp.**
Sai một trong ba là đổi thước — và **đổi thước thì phép đo thật vẫn cho kết luận sai**.

### K5 · PHÉP RẺ ĐỨNG TRƯỚC PHÉP ĐẮT — nhưng phải biết giá cả hai

```
Element.get_BoundingBox(null)  : 66 ms (2.216 host) + 77 ms (10.549 MEP) + 91 ms lọc = 234 ms
get_Geometry(Fine)             : 2.420 ms  ← đắt gấp 10, và KHÔNG cache
⇒ trả 234 ms để khỏi trả ~70% của 6.752 ms.  Đo lại: 6.752 → 2.021 ms
```
Điều kiện dùng: phép rẻ phải là **siêu tập** của phép đắt (xem K6).

### K6 · SIÊU TẬP AN TOÀN — mọi tiền-lọc chỉ được TRẢ THÊM, không bao giờ LOẠI NHẦM

- Hộp bao 8 đỉnh đã xoay ⊇ hình thật · bao hình PHẦN TỬ ⊇ solid · nới biên **300 mm** bù bảo ôn.
- **Mọi nhánh nghi ngờ rơi về phía GIỮ**: bao hình không hợp lệ ⇒ **không loại**, đi tiếp đường cũ.
- Nghiệm thu bằng phép đếm, không bằng lập luận: `MEP có clash thật 367 · qua lọc 3.136 · SÓT = 0`.

### K7 · BAR LÀ **BẢO TOÀN KẾT QUẢ**, KHÔNG PHẢI TỐC ĐỘ

Nhanh mà lệch kết quả **không phải tối ưu**. Bar bắt buộc, đứng trước mọi con số ms:
```
boolHit  379 == 379  (mốc trước bản vá)      SOT = 0  (đối chứng vét cạn không sót cặp)
```
Không có mốc "trước" thì **đóng băng mốc trước KHI CHƯA SỬA** — sổ ngoài đời append-only vẫn
phải chép một bản vào git, vì nó lẫn nhiều lượt và dài thêm mãi.

### K8 · CỔNG PHẢI CÓ **NGƯỠNG + LỜI TỐ CÁO**, VÀ PHẢI ĐÚNG MẪU SỐ

🩸 Bốn bộ đếm đã in `bboxPass = 99,9996%` ra CSV **suốt nhiều phiên — không ai đọc**.
**Thêm bộ đếm mà không thêm ngưỡng = thêm một chỗ để lỗi ẩn nấp một cách có tài liệu.**

🩸 **Và cổng BÁO OAN cũng hỏng ngang cổng KHÔNG BÁO.** Ca thật 2026-08-17: lượt chạy **tốt**
(`234.597 → 722 ms`, `boolHit` khớp tuyệt đối, `SOT=0`) vẫn bị cổng của chính tôi báo `ĐỎ`, vì nó
chia `bboxPass/cap` — mà `cap` là **số đã qua lưới** nên tỉ lệ đó *đúng ra phải CAO*. Mẫu số đúng
là `capBrute` (vét cạn) ⇒ `0,1087%` ⇒ `ĐẠT`.
⇒ **Khi thêm một tầng lọc, phải kiểm lại MẪU SỐ của mọi cổng đang dùng tầng đó.**

### K9 · 🩸🩸 **`resid` BẮT BUỘC** — đặt đồng hồ theo NGHI NGỜ là đặt MÙ

> **Ca thật 2026-08-17 16:10.** Sau khi `Scan` giảm `360,9×`, trạm đắt nhất chuyển sang `Publish`.
> Ai cũng đoán **hình học mặt** là thủ phạm của khâu Dimension — nên dựng hẳn **5 đồng hồ con**
> `Dim.b1…b5` để soi nó.

```
Publish.4b.Dimension   2.912 ms
  Dim.z.Total          1.090 ms   ← chỉ 37,4% nằm trong service CÓ đồng hồ
    a.DetailLines        144
    b.FaceGeometry        44 ms   ← 1,5% !!  năm đồng hồ soi đúng chỗ KHÔNG có vấn đề
    c.NewDimension        65
    resid                837 ms   ← 76,8% của Dim.z, không nhãn nào
  ngoài Dim.z          1.822 ms   ← 62,6% của 4b, không nhãn nào
  ─────────────────────────────
  KHÔNG ĐO ĐƯỢC       2.659 ms = 91,3%
```

**Luật:** mỗi cấp chia trạm **bắt buộc in `resid = tổng − Σ(con)`**.

🩸 **`resid` của cấp CON không cứu được cấp CHA.** Ở ca trên `resid=837` **tự tố cáo** được,
nhưng **1.822 ms nằm ngoài `Dim.z`** thì **không nhãn nào tố** — phải lấy `4b − Dim.z` bằng tay
mới lộ. ⇒ Đồng hồ cha (`Publish.4b`) và đồng hồ con (`Dim.z`) phải **bắc cầu được**: in luôn
`4b − Dim.z` như một trạm có tên.

🩸 **Không có `resid`, bảng số NÓI DỐI mà trông rất đầy đủ.** Đọc bảng trên mà thiếu `resid` sẽ
kết luận *"Dimension tốn 1.090 ms, chủ yếu ở DetailLines 144"* — **sai 2,7 lần**, và sẽ đi tối ưu
đúng cái `b.FaceGeometry` chiếm **1,5%**.

⇒ Cùng họ với `K2` (tỉ lệ trúng) và `K8` (mẫu số): **con số không khai phần còn thiếu là con số
chưa tin được.**

### Bảng tự kiểm trước khi tuyên bố "đã tối ưu"

- [ ] Mỗi cấp chia trạm có in **`resid = tổng − Σ(con)`** không? Cấp cha ↔ cấp con có **bắc cầu** không?
- [ ] Có bảng **chia trạm** với mẫu số không?
- [ ] Tỉ lệ trúng ở mỗi tầng lọc có in ra không?
- [ ] Giá đơn vị đo bằng **phản chiếu vào DLL đang chạy**, hay đo bằng hàm mô phỏng?
- [ ] Mức chi tiết / trạng thái cache lúc đo có **giống hệt** lúc engine chạy không?
- [ ] Tiền-lọc đã chứng minh **SÓT = 0** trên dữ liệu THẬT chưa?
- [ ] Bar bảo toàn kết quả (`hit == hit` mốc trước) có xanh không?
- [ ] Cổng mới có **ngưỡng + lời tố cáo**, và **mẫu số** có còn đúng sau khi thêm tầng lọc không?
- [ ] Cổng đã **ĐỎ thật ít nhất một lần** trên bộ số trước-vá chưa?
