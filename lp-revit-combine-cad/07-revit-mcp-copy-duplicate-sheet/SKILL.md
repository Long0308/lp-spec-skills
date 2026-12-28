---
name: revit-mcp-copy-duplicate-sheet
description: Bê nguyên một bộ detail từ sheet này sang sheet khác bằng mã C# gửi vào Revit qua MCP (lệnh kiểu `send_code_to_revit`) — CÙNG document (nhân bản view), KHÁC document cùng phiên Revit (copy hình model + dựng lại view), hoặc hai phiên Revit khác phiên bản (qua DWG trung gian). Gồm đặt viewport đúng 0.0000 mm, copy detail line/text/chú thích, chống lật gương, dẹp hộp thoại trùng type, và bộ phép đo nghiệm thu. Dùng khi đụng Viewport.Create / View.Duplicate / ViewSection.CreateSection / ElementTransformUtils.CopyElements.
---

<!-- lp-combine-id:start -->
> **Module 07 của bộ `/lp-revit-combine-cad`** (thao tác mang ID `07.NN` khi có lõi lệnh; hiện là skill chạy script qua lệnh gửi mã `send_code_to_revit`). Sổ module, thứ tự dựng và quan hệ giữa các module: skill `lp-revit-combine-cad`, mục "Sổ module".
> - Giao với `08` (`revit-mcp-legend-standardize`) ở legend: chuyển legend giữa hai tệp hoặc hai phiên bản Revit nằm ở §8 của skill này; chuẩn hoá nội dung legend nằm ở 08; kiểm legend ⇄ filter nằm ở `06`.
> - Muốn có lõi gọi bằng lệnh như 01 (REST · MCP · CLI): làm theo tài liệu "công thức chuyển tool thành module" của skill `lp-revit-combine-cad`.
<!-- lp-combine-id:end -->

# Copy Sheet ↔ Sheet qua MCP

> Bản công khai: đã lược dữ liệu dự án. Các công cụ nội bộ được nhắc tới (bộ ghi model, bộ giải tuyến, bộ đọc bản vẽ) không kèm kho này; skill mô tả cách làm và luật, đủ để tự dựng lại bằng công cụ của bạn.

Một pipeline, **rẽ nhánh ở §0** (cùng doc → A · khác doc cùng phiên Revit → B). Hai file ở **hai phiên Revit khác phiên bản** thì §0 không thấy được file kia → **nhánh C, §8** (xuất DWG trung gian). Cả ba nhánh đã chạy thật trên dự án: nhánh A và B đều đạt lệch viewport `0.0000 mm`; một lần nhánh B cho **sheet rỗng dù mọi phép đo hình học đều đạt** (bẫy phase, §5 phép đo 0); nhánh C chuyển hàng chục legend giữa hai phiên bản Revit, không thiếu cái nào.

---

## §0 · PRECHECK — quyết định nhánh

`document` của MCP là **ACTIVE document** và **đổi giữa các lượt gọi** khi user bấm sang tab thuộc file `.rvt` khác. Thanh tab view của Revit trải trên nhiều document mở cùng lúc ⇒ **nhìn tab không đoán được**. Đã có lần suýt sai vì tưởng hai sheet nằm cùng file.

```csharp
sb.AppendLine($"ACTIVE: '{document.Title}' path='{document.PathName}'");
foreach (Document d in document.Application.Documents)
{
    if (d.IsLinked) continue;                       // link: không ghi vào được
    var shs = new FilteredElementCollector(d).OfClass(typeof(ViewSheet)).Cast<ViewSheet>();
    var hit = shs.Where(s => s.SheetNumber=="<SRC>" || s.SheetNumber=="<DST>")
                 .Select(s => $"{s.SheetNumber}(vp={s.GetAllViewports().Count})");
    sb.AppendLine($"  [{(d.Equals(document)?"ACTIVE":"     ")}] sheets={shs.Count()} '{d.Title}' -> {string.Join(", ", hit)}");
}
```

| | Cùng document | Khác document |
|---|---|---|
| `View.Duplicate()` | ✅ **→ nhánh A** | ❌ không tồn tại |
| `CopyElements(Doc→Doc)` model | — | ✅ **→ nhánh B** |
| `CopyElements(Doc→Doc)` `ViewSection`/`View3D` | — | ❌ view model-based không copy được |
| `CopyElements(Doc→Doc)` `ViewDrafting`/`ViewSchedule` | — | ✅ |
| `CopyElements(View→View)` 2D | ✅ | ✅ (xem §3.4 — phải bù offset) |

**Nhánh B đụng model của user** (hình lạ nhập vào model phối hợp sẽ chui vào schedule và bảng khối lượng) ⇒ **luôn hỏi user** trước: copy hình model sang · xuất DWG/ảnh → Drafting View · chỉ copy 2D · để user tự làm tay.

**Chốt idempotent** ở đầu mọi lượt ghi — MCP host mở transaction riêng cho **từng lượt gọi** nên không gộp được 1 undo:
```csharp
if (dst.GetAllViewports().Count > 0) return "ABORT: sheet đích đã có viewport.";
```

---

## §1 · Chụp mốc trước khi ghi (cả 2 nhánh)

Không có mốc thì không nghiệm thu được, và không biết mình có phá sheet nguồn không.

```csharp
// viewId, boxCenter, boxOutline, viewportTypeId, detailNumber, viewName
foreach (var vid in src.GetAllViewports()) {
    var vp = srcDoc.GetElement(vid) as Viewport;
    var v  = srcDoc.GetElement(vp.ViewId) as Autodesk.Revit.DB.View;
    jobs.Add(new { vp.ViewId, C = vp.GetBoxCenter(), O = vp.GetBoxOutline(), T = vp.GetTypeId(),
                   D = vp.get_Parameter(BuiltInParameter.VIEWPORT_DETAIL_NUMBER)?.AsString(), v.Name });
}
```
So khung tên 2 sheet (`SHEET_WIDTH`/`SHEET_HEIGHT`). Sheet detail làm việc thường **không có** title block ⇒ toạ độ tính từ `(0,0)`, copy nguyên vẫn lọt khung A1 nếu nội dung nằm trong `[0,W]×[0,H]`.

---

## §2 · NHÁNH A — cùng document

### 2.1 Nhân bản view
Một view chỉ nằm được trên **1 sheet**, nên bắt buộc nhân bản chứ không "move" được.
```csharp
var newId = v.Duplicate(ViewDuplicateOption.WithDetailing);   // giữ annotation + trạng thái ẩn/hiện
```
Check trước bằng `CanViewBeDuplicated`. `View3D`: `AsDependent`=false nhưng `WithDetailing`=**true**. Đổi tên ngay, tự lo trùng (setter ném exception):
```csharp
string name = baseName; int k=1;
while (existing.Contains(name)) name = baseName + " " + (++k);
try { nv.Name = name; existing.Add(name); } catch { existing.Add(nv.Name); }
```

### 2.2 Dọn ký hiệu mặt cắt sinh thêm ⚠️
Nhân bản 1 `ViewSection` **đẻ ra ký hiệu mặt cắt mới**, hiện lên trong MỌI view nhìn thấy nó — bẩn **cả sheet gốc lẫn sheet mới**. Triệu chứng: khung viewport nở ra so với mốc §1.

Dọn 2 chiều: view **nguồn** ẩn ký hiệu của view **mới**; view **đích** ẩn ký hiệu của view **gốc**.
```csharp
var kill = new FilteredElementCollector(document, v.Id)
    .OfCategory(BuiltInCategory.OST_Viewers).WhereElementIsNotElementType()
    .Where(e => foreignNames.Contains(e.Name) && !e.IsHidden(v) && e.CanBeHidden(v))
    .Select(e => e.Id).ToList();
if (kill.Count > 0) v.HideElements(kill);
```

**Mirror trạng thái ẩn**: view gốc thường đã bị user ẩn tay vài ký hiệu anh em. Bản nhân bản kế thừa trạng thái ẩn của ký hiệu **cũ**, nhưng ký hiệu **mới** sinh sau nên mặc định HIỆN:
```csharp
string orig = e.Name.EndsWith(SUF) ? e.Name.Substring(0, e.Name.Length-SUF.Length) : e.Name;
if (!srcVisible[srcName].Contains(orig)) kill.Add(e.Id);   // gốc ẩn → bản mới cũng ẩn
```

### 2.3 Phần tử 2D vẽ trên sheet
`View.Duplicate` **không** đụng detail line/text vẽ thẳng trên sheet:
```csharp
var toCopy = new FilteredElementCollector(document, src.Id).WhereElementIsNotElementType()
    .Where(e => !(e is Viewport) && e.Category != null
             && e.Category.Id.IntegerValue != (int)BuiltInCategory.OST_TitleBlocks)   // ĐỪNG copy khung tên
    .Select(e => e.Id).ToList();
ElementTransformUtils.CopyElements(src, toCopy, dst, Transform.Identity, new CopyPasteOptions());
```

→ nhảy sang **§4**.

---

## §3 · NHÁNH B — khác document

`ViewSection`/`View3D` chỉ là **ô cửa nhìn vào hình model**. Sang doc khác thì ống/giá đỡ/sàn trong đó **không tồn tại** ⇒ view rỗng. Phải mang hình sang rồi **dựng lại** view.

### 3.1 Copy hình model
Whitelist theo category. **Bỏ**: `Piping Systems`/`Duct Systems` (Revit tự tạo lại), `Center line`, và mọi `e.OwnerViewId != InvalidElementId` (view-specific — để dành §3.4).
```csharp
var WHITE = new HashSet<int> {
    (int)BuiltInCategory.OST_Walls, (int)BuiltInCategory.OST_Floors,
    (int)BuiltInCategory.OST_PipeCurves, (int)BuiltInCategory.OST_PipeFitting,
    (int)BuiltInCategory.OST_DuctCurves, (int)BuiltInCategory.OST_DuctFitting,
    (int)BuiltInCategory.OST_DuctInsulations, (int)BuiltInCategory.OST_FlexDuctCurves,
    (int)BuiltInCategory.OST_MechanicalEquipment,
    (int)BuiltInCategory.OST_StructuralFraming, (int)BuiltInCategory.OST_StructConnections };
```
Chỗ đặt: khu **"detail park"** ngoài công trình, **`MOVE.Z = 0`** để sàn/tường bám đúng cao độ tầng. Guard vùng đích trống bằng `BoundingBoxIntersectsFilter`.
```csharp
var opts = new CopyPasteOptions();
opts.SetDuplicateTypeNamesHandler(new DupHandler());          // §5.1 — BẮT BUỘC
ElementTransformUtils.CopyElements(srcDoc, ids, dstDoc, Transform.CreateTranslation(MOVE), opts);
```

### 3.2 Suy `MOVE` THỰC TẾ từ hình đã copy
Đừng tin con số mình định dùng — đo lại từ bbox cùng whitelist ở 2 đầu:
```csharp
MOVE = new XYZ(dstMin.X - srcMin.X, dstMin.Y - srcMin.Y, dstMin.Z - srcMin.Z);
```

### 3.3 Dựng lại view

**Section — PHẢI ĐẢO BASIS, không thì ẢNH LẬT GƯƠNG** ⚠️⚠️

`ViewSection.CreateSection` **tự xoay 180° quanh `BasisY`** so với transform truyền vào. Truyền y nguyên `CropBox.Transform` của nguồn ⇒ view mới soi gương trái-phải: mốc ở `u = −27%` nhảy sang `u = 127%` (đúng `u' = 100% − u`). **Nhìn mắt thường không ra** — bản vẽ vẫn "trông có lý", chữ vẫn đúng vị trí trong khung, chỉ là **chỉ nhầm sang phía đối diện**. Chỉ lộ khi chiếu toạ độ một phần tử model mốc.

```csharp
var sc = sv.CropBox; var st = sc.Transform;
var nt = Transform.Identity;
nt.BasisX = st.BasisX.Negate();      // ĐẢO
nt.BasisY = st.BasisY;               // giữ
nt.BasisZ = st.BasisZ.Negate();      // ĐẢO
nt.Origin = st.Origin + MOVE;
var box = new BoundingBoxXYZ { Transform = nt,
    Min = new XYZ(-sc.Max.X, sc.Min.Y, -sc.Max.Z),    // X,Z đổi dấu VÀ hoán vị min↔max
    Max = new XYZ(-sc.Min.X, sc.Max.Y, -sc.Min.Z) };
var nv = ViewSection.CreateSection(dst, vftSectionId, box);
```
Nghiệm thu ngay: `nv.CropBox.Transform.BasisX.IsAlmostEqualTo(st.BasisX)` **và** `BasisZ` cũng khớp.

**View 3D — không dính lỗi lật**, đặt orientation trực tiếp:
```csharp
var n3 = View3D.CreateIsometric(dst, vft3dId);
var o = s3.GetOrientation();
n3.SetOrientation(new ViewOrientation3D(o.EyePosition + MOVE, o.UpDirection, o.ForwardDirection));
if (s3.IsSectionBoxActive) { /* dời Transform.Origin của GetSectionBox() rồi SetSectionBox + IsSectionBoxActive=true */ }
n3.SetCategoryHidden(new ElementId(BuiltInCategory.OST_SectionBox), true);   // giấu khung khỏi bản in
```
Cả 2 loại: copy `Scale`, `DetailLevel`, `DisplayStyle`, `CropBoxActive`; `CropBoxVisible = false`.

### 3.4 Chú thích trong view — bù offset do crop bị chuẩn hoá ⚠️

`CreateSection` **rebase crop box về gốc `(0,0)`**: ví dụ tự đặt (đơn vị feet nội bộ): nguồn `(-2,-6)-(-1,-4)` → đích `(0,0)-(1,2)` (góc dưới trái dời về gốc, kích thước `1 × 2` giữ nguyên; độ lệch cần bù là `du = 2`, `dv = 6`). `CopyElements(View→View)` giữ **nguyên toạ độ local (u,v)** ⇒ chữ rơi ra ngoài crop, đo được `0/9`.

```csharp
double du = dc.Min.X - sc.Min.X, dv = dc.Min.Y - sc.Min.Y;
var off = dt.BasisX.Multiply(du) + dt.BasisY.Multiply(dv);      // dt = transform view ĐÍCH
// View3D không bị rebase -> off = XYZ.Zero
ElementTransformUtils.CopyElements(sv, ann, nv, Transform.CreateTranslation(off), opts);
```

`additionalTransform` **bắt buộc nằm trong mặt phẳng view đích**, sai là ném:
```
The transformation is not within the plane of the destination view.  Parameter name: additionalTransform
```
⇒ **không truyền `MOVE` vào đây được** (`MOVE` có thành phần vuông góc view). Revit đã tự lo phần khớp gốc giữa 2 view; thứ còn thiếu **chỉ là** độ lệch rebase. Kiểm `off.DotProduct(dt.BasisZ) ≈ 0` trước khi gọi.

**Gom chú thích theo CỜ `ViewSpecific`, TUYỆT ĐỐI KHÔNG liệt kê class** ⚠️

```csharp
// ✅ ĐÚNG — bắt hết, không sót
.Where(e => e.ViewSpecific && e.OwnerViewId == v.Id && e.Category != null)

// ❌ SAI — sót FilledRegion, Dimension, và mọi class chưa nghĩ tới
.Where(e => e.OwnerViewId == v.Id && (e is TextNote || e is CurveElement || e is FamilyInstance))
```

Đã dính thật: **lớp hatch cách nhiệt ngoài ống gió** là `FilledRegion` — **không** phải `TextNote`, **không** phải `CurveElement`, **không** phải `FamilyInstance`. Danh sách class ở trên bỏ sót nó *và* toàn bộ `Dimension`. Chữ vẫn copy đủ `5/5` nên báo cáo trông sạch, user mở bản vẽ mới thấy thiếu lớp cách nhiệt.

Category `Detail Items` (`OST_DetailComponents`) chứa **`FilledRegion`**, không nhất thiết là `FamilyInstance` — đừng suy class từ tên category.

`Dimension` **copy được** cross-document (23/23 thành công ở 2 lần chạy). Cái nào mất reference thì Revit tự bỏ — một view có 12 dimension sang đích chỉ còn 8. Chạy cả lô trước, lô nào ném thì **fallback từng phần tử** để không mất cả mẻ:
```csharp
try { ok = ElementTransformUtils.CopyElements(sv, ids, nv, tf, opts).Count; }
catch { foreach (var e in todo) { try { ok += ElementTransformUtils.CopyElements(sv, new List<ElementId>{e.Id}, nv, tf, opts).Count; } catch {} } }
```

---

## §4 · Đặt viewport + căn (cả 2 nhánh)

```csharp
if (!Viewport.CanAddViewToSheet(dst, dstSheet.Id, nv.Id)) { /* log, skip */ }
var nvp = Viewport.Create(dst, dstSheet.Id, nv.Id, srcCenter);
nvp.ChangeTypeId(srcViewportTypeId);                                    // giữ 'Title w Line'
nvp.get_Parameter(BuiltInParameter.VIEWPORT_DETAIL_NUMBER)?.Set(detailNumber);   // param của VIEWPORT, phải set tay
```

**Căn theo góc MIN, lặp tới khi hội tụ** — không được đặt tâm rồi thôi:
```csharp
for (int pass = 0; pass < 8; pass++) {
    int n = 0;
    foreach (var p in pairs) {
        var no = p.Vp.GetBoxOutline();
        double dx = p.SrcO.MinimumPoint.X - no.MinimumPoint.X, dy = p.SrcO.MinimumPoint.Y - no.MinimumPoint.Y;
        if (Math.Abs(dx) < 1e-7 && Math.Abs(dy) < 1e-7) continue;
        var c = p.Vp.GetBoxCenter(); p.Vp.SetBoxCenter(new XYZ(c.X+dx, c.Y+dy, c.Z)); n++;
    }
    dst.Regenerate();
    if (n == 0) break;
}
```
Vì sao góc MIN chứ không phải tâm: `SetBoxCenter` đặt **tâm khung**, mà khung lúc mới tạo còn to hơn thật (chưa dọn §2.2, chưa có chú thích) ⇒ đặt tâm khung to bằng tâm khung nhỏ làm bản vẽ lệch **nửa hiệu chiều cao**. Lệch thật đo được: `1.83 mm` và `6.7 mm` — đủ nhỏ để mắt không thấy, đủ lớn để sai bản vẽ. **3 lượt không đủ hội tụ, dùng 8.**

---

## §5 · Nghiệm thu — 4 phép đo, thiếu cái nào là chưa xong

**0. VIEW CÓ THẤY HÌNH KHÔNG — phép đo QUAN TRỌNG NHẤT, làm ĐẦU TIÊN** ⚠️⚠️⚠️

`new FilteredElementCollector(doc, view.Id)` trả về **đúng những gì view NHÌN THẤY**. Đây là phép đo duy nhất chứng minh bản vẽ thật sự có hình.

```csharp
int nvis = new FilteredElementCollector(doc, v.Id).WhereElementIsNotElementType()
    .Count(e => e.Category != null && e.Category.CategoryType == CategoryType.Model
             && e.Category.Id.IntegerValue != (int)BuiltInCategory.OST_Cameras
             && e.Category.Id.IntegerValue != (int)BuiltInCategory.OST_SectionBox
             && e.Category.Id.IntegerValue != (int)BuiltInCategory.OST_RvtLinks);   // link luôn hiện, che mất lỗi
// đích phải xấp xỉ nguồn. == 0 là VIEW RỖNG.
```

**Vì sao bắt buộc**: toàn bộ phép đo hình học (crop, `u%`/`v%`, chữ trong crop) vẫn **PASS 100%** trên một sheet **rỗng trơn**. Chú thích và RVT Link vẫn vẽ bình thường nên nhìn ảnh cũng dễ tưởng "chỉ thiếu tí". Đã dính thật: một sheet đích báo `0.0000 mm` + `4/4 không lật` + `8/9 chữ trong crop` mà view chỉ thấy **2 RVT Link**, không một cọng ống.

**Nguyên nhân số 1: LỆCH PHASE.** Hình model bị lọc theo phase, chú thích và link thì không.

```csharp
v.get_Parameter(BuiltInParameter.VIEW_PHASE);            // phase của VIEW
e.get_Parameter(BuiltInParameter.PHASE_CREATED);         // phase của HÌNH
```
Với `Show Complete`: hình tạo ở phase **sớm hơn** phase view ⇒ hiện (dạng Existing). Hình tạo ở phase **muộn hơn** ⇒ **ẩn sạch**.

`CopyElements` cross-document **không giữ phase theo ý bạn** — 2 lần copy trong cùng một buổi cho ra 2 phase khác nhau (`New Construction` và một phase khác do dự án đặt), tuỳ ngữ cảnh lúc chạy. `ViewSection.CreateSection` cũng tự gán phase riêng cho view. Hai cái đó **không tự khớp nhau**.

Vá — sửa phase của VIEW cho khớp hình (an toàn hơn sửa phase của model, vì không đụng ý nghĩa dữ liệu):
```csharp
var target = dst.Phases.Cast<Phase>().First(p => p.Name == "<phase của hình đã copy>");
v.get_Parameter(BuiltInParameter.VIEW_PHASE).Set(target.Id);
```
Sau đó **đếm lại** — không đếm lại thì chưa xong. Kiểm luôn phase của 2 lần copy khác nhau có lệch nhau không; lệch thì bản vẽ sẽ hành xử khác nhau giữa các sheet.

Loại trừ trước khi kết luận phase: `v.ViewTemplateId`, `v.GetFilters().Count`, `v.GetCategoryHidden(catId)`, workset (`ELEM_PARTITION_PARAM`).

**1. Khung viewport** — max lệch góc MIN phải `0.0000 mm`, và sheet **nguồn** phải giống hệt mốc §1 (chứng minh không phá bản gốc).

**2. Không lật gương** (chỉ nhánh B) — chiếu bbox một phần tử model mốc vào `u%`/`v%` của cả 2 view; nguồn dùng điểm gốc, đích dùng `điểm + MOVE`; phải trùng trong 2%.
```csharp
var a = srcInv.OfPoint(pt);  var b = dstInv.OfPoint(pt + MOVE);
double su = (a.X-sc.Min.X)/(sc.Max.X-sc.Min.X), du = (b.X-dc.Min.X)/(dc.Max.X-dc.Min.X);
// |su-du| > 0.02  =>  LẬT
```

**3. Đối chiếu 2D theo CLASS** — không đếm tổng, không đếm riêng text. Gom `GroupBy(e => e.GetType().Name)` cho phần tử `ViewSpecific` của từng cặp view rồi so từng class:
```csharp
var a = vsp(srcDoc, sv);  var b = vsp(dst, nv);      // Dictionary<className,count>
var diff = a.Keys.Union(b.Keys)
    .Where(k => (a.ContainsKey(k)?a[k]:0) != (b.ContainsKey(k)?b[k]:0)).ToList();
```
Chỉ có phép đo này mới lộ ra `FilledRegion 2→0` — thứ mà "chữ `5/5` ✔" che mất hoàn toàn.

**3b. Đối chiếu HÌNH MODEL theo `Category | TypeName`** — phép đo duy nhất bắt được instance bị `UseDestinationTypes` nuốt (§5.1-1b):
```csharp
string k = e.Category.Name + " | " + (doc.GetElement(e.GetTypeId())?.Name ?? "?");
// loại OST_Cameras, OST_SectionBox, OST_RvtLinks
var miss = a.Keys.Where(k => (b.ContainsKey(k)?b[k]:0) < a[k]).ToList();   // đích ÍT hơn nguồn = thiếu
```
Chỉ so `<` chứ đừng so `!=`: đích **nhiều hơn** nguồn là chuyện bình thường ở nhánh B, vì view mới **không kế thừa trạng thái ẩn phần tử** của view nguồn.

**4. Chữ trong crop** — tỉ lệ `text lọt crop / tổng text` bên đích phải **bằng bên nguồn** (không phải bằng 100% — nguồn cũng có chữ nằm ngoài crop).
```csharp
var p = v.CropBox.Transform.Inverse.OfPoint(tn.Coord);
bool inside = p.X>=cb.Min.X-0.5 && p.X<=cb.Max.X+0.5 && p.Y>=cb.Min.Y-0.5 && p.Y<=cb.Max.Y+0.5;
```

Nhánh A thêm: chữ ký phần tử 2D (toạ độ + style + nội dung), sort rồi so từng chuỗi — **đừng chỉ đếm số lượng**.

---

## §5.1 · Bẫy đã trả giá

**1. Hộp thoại trùng type khoá Revit** ⚠️ — copy cross-document bật dialog modal, MCP timeout; user bấm Cancel thì ném `User cancelled the operation`. Dẹp hẳn bằng handler. **Khuôn mã của `send_code_to_revit` CHO PHÉP khai báo class**: đóng `Execute` bằng `}` rồi khai báo class và **để ngỏ** dấu `{` cuối — 3 dấu `}` của wrapper sẽ đóng class + `CodeExecutor` + namespace:
```csharp
    // ... code chính ...
    return sb.ToString();
}
catch (Exception ex) { return $"Error: {ex.Message}"; }
}

public class DupHandler : IDuplicateTypeNamesHandler
{
    public DuplicateTypeAction OnDuplicateTypeNamesFound(DuplicateTypeNamesHandlerArgs args)
    {
        return DuplicateTypeAction.UseDestinationTypes;      // dùng type sẵn có của doc đích
    }
```
Đã kiểm chứng: `opts.GetDuplicateTypeNamesHandler().GetType().Name == "DupHandler"`, copy 55 phần tử **không hiện hộp thoại nào**.

**1b. `UseDestinationTypes` NUỐT INSTANCE khi nhiều family TRÙNG TYPE NAME** ⚠️⚠️

Handler ở trên dẹp được hộp thoại, nhưng đổi lại: khi **nhiều family KHÁC NHAU cùng có một type name**, Revit gộp chúng về một và **âm thầm bỏ instance**. `CopyElements` vẫn trả `55/55` — không lỗi, không cảnh báo.

Ca thật: lớp cách nhiệt ống gió là **3 family riêng** `Mechanical Equipment 1` / `2` / `3`, cả ba **cùng type name `"Mechanical Equipment 1"`**. Sau copy: doc đích nhận đủ **3 family definition** nhưng chỉ **1 instance**. Bản vẽ thiếu 2 lớp, user phát hiện bằng mắt chứ không phải bằng số.

Vá — copy bù **sau khi family đã có mặt** bên đích thì ánh xạ đúng (Revit tự đặt tên family mới `…4`, `…5` nếu tên cũ đã bị chiếm, geometry vẫn đúng):
```csharp
// chạy lại cho những instance chưa có counterpart
ElementTransformUtils.CopyElements(srcDoc, missingIds, dst, Transform.CreateTranslation(MOVE), opts);
```
Phòng ngừa: sau mỗi lần copy model, **đối chiếu theo `Category | TypeName`** (§5, phép đo 3b) chứ đừng tin con số `N/N`.

**1c. Đối chiếu phải khoá theo `Category | TYPE name` — KHÔNG dùng family name.**
`UseDestinationTypes` map instance sang family **sẵn có của doc đích**, tên family đổi hoàn toàn: nguồn `<family thép hình của doc nguồn> / <type X>` → đích `<family giá đỡ sẵn có của doc đích> / <type X>` — type name giữ nguyên, family name đổi hẳn. Khoá theo family name sẽ báo "thiếu" hàng loạt **giả**, chôn mất lỗi thật giữa đống nhiễu.

**2. TIMEOUT KHÔNG CÓ NGHĨA LÀ CHƯA GHI** ⚠️ — lần copy 196 phần tử timeout nhưng thực tế **đã copy xong đủ**. Sau mỗi timeout phải **đếm lại vùng đích trước khi chạy lại**, nếu không sẽ copy đôi. Đây là lý do mọi bước ghi đều cần chốt idempotent.

**3. `HashSet<ElementId>` lọc ký hiệu mặt cắt → im lặng trả 0.** Ký hiệu (`OST_Viewers`) là element **RIÊNG**, `ElementId` **khác** id của `ViewSection`. Quan sát thấy `viewerId = viewId − 1` — **đừng dựa vào số học đó**. Khớp theo **`element.Name`** (tên viewer trùng khít tên view). Không ném exception, chỉ lặng lẽ không làm gì.

**4. Tự mở `Transaction`/`TransactionGroup` → ném ngay.** MCP host đã giữ transaction — xem mô hình thực thi của MCP server bạn dùng.

**5. `document` đổi giữa các lượt gọi.** In `document.Title` ở đầu mỗi lượt của task nhiều bước.

**6. Copy nhầm khung tên.** Lọc bỏ `OST_TitleBlocks` khỏi `CopyElements`, không thì sheet đích có 2 khung chồng nhau.

**7. Output quá lớn làm hỏng lượt gọi.** Duyệt hết phần tử của một plan view lớn có thể ra 240k ký tự. Luôn `.Take(n)`, gộp `GroupBy` thay vì liệt kê.

---

## §6 · Việc nhánh B KHÔNG tự mang sang

- **View filter** (bộ filter hệ thống của dự án) — thứ tạo màu ống. Không copy thì hình ra màu xám mặc định.
- **Dimension** — bám reference model, cross-document nhiều khả năng đứt neo. Cân nhắc dựng lại bằng công cụ dimension tự động (§7).
- **Phần tử lạ lọt section box** — DWG import / hình sẵn có trong khu park sẽ chui vào view mới làm khung viewport rộng hơn nguồn. Kiểm bằng cách so `max` của outline đích với nguồn.

---

## §7 · Dimension qua MCP

Kiến thức đã kiểm chứng nằm ở skill dimension tự động nội bộ (không kèm kho này). Phần hay vấp khi tạo dimension qua MCP:

- `document.Create.NewDimension(view, dimLine, refArr)` — `< 2` reference là fail.
- **Reference của `Level`/`ReferencePlane` gần như luôn fail** → đi đường `DetailCurve` fallback tại đúng cao độ/vị trí.
- Duct/CableTray: 2 `PlanarFace` near+far (`FaceNormal · dimDirection > 0.9` và `< -0.9`). Pipe: 1 ref tâm từ `LocationCurve.Curve.Reference`.
- `Options.ComputeReferences = true` mới lấy được face reference.
- Reference phải **nhìn thấy được trong view**; dim line phải nằm trong mặt phẳng view.
- Đơn vị nội bộ = **feet**: `mm / 304.8`.

---

## §8 · NHÁNH C — hai PHIÊN Revit khác phiên bản

Đã chạy thật: hàng chục legend từ file thiết kế **Revit 2024** → template **Revit 2022**, chuyển đủ không thiếu cái nào, 0 legend rỗng, kích thước giấy lệch ≤ 2 mm so với nguồn.

### 8.0 Nhận ra nhánh C — §0 KHÔNG bắt được ca này

§0 chỉ liệt kê `document.Application.Documents` của **một** phiên Revit. Hai file ở hai phiên bản Revit khác nhau = **hai tiến trình**: MCP mỗi lúc nối đúng một phiên, phiên kia **vô hình** chứ không phải "không mở".

```csharp
return "Revit " + document.Application.VersionNumber + " | " + document.Title
     + " | file mo: " + string.Join(" ; ", document.Application.Documents.Cast<Document>().Select(d => d.Title));
```
🩸 **Dòng đầu của MỌI lượt gọi phải kiểm `VersionNumber` + `Title` rồi `return` sớm nếu sai.** Ca thật: user bấm "Open Server" ở Revit 2024 nhưng phiên 2022 vẫn giữ cổng ⇒ **3 lượt liền** lệnh chạy vào 2022 mà không lỗi gì. Hai phiên dùng chung một cổng; phiên bật trước thắng. User phải **tắt MCP ở phiên cũ rồi mới bật ở phiên mới** — agent không bấm thay được.

| Hướng | Được không |
|---|---|
| Mở file bản CŨ trong Revit bản MỚI rồi chạy nhánh B | được, nhưng file bị NÂNG CẤP — lưu là không quay về |
| Mở file bản MỚI trong Revit bản CŨ | ❌ không mở được |
| `LoadFamily` file `.rfa` bản mới vào Revit bản cũ | ❌ trả `false`, không báo lý do — `BasicFileInfo.Extract(path).Format` nói thẳng phiên bản |

⇒ Muốn giữ file đích ở bản cũ thì đi **qua file trung gian**, hai chặng, user đổi MCP đúng **một** lần ở giữa.

### 8.1 Soi nguồn trước khi chọn định dạng trung gian

```csharp
els.GroupBy(e => e.GetType().Name + "/" + e.Category.Name)   // cho từng view cần lấy
```
Ca thật: phần lớn legend là **một `ImportInstance`** (DWG nhập, `IsLinked=false`), số ít còn lại là nét Revit thuần hoặc hỗn hợp. **Chữ nằm trong DWG nhập KHÔNG đọc được qua `get_Geometry`** ⇒ kế hoạch "đọc nét + chữ ra JSON rồi dựng lại" sẽ mất sạch chữ. Xuất DWG giữ đủ cả hai.

### 8.2 Chặng 1 (phiên NGUỒN) — xuất, không sửa file nguồn

```csharp
var opt = new DWGExportOptions { FileVersion = ACADVersion.R2013, MergedViews = true };
document.Export(dir, fn, new List<ElementId> { v.Id }, opt);      // chạy được trong transaction của MCP host
// manifest.tsv: tên gốc \t file.dwg \t view.Scale   ← chặng 2 cần Scale
```
- Xuất ra thư mục **ngoài kho mã nguồn** (đừng để bản vẽ dự án theo `git push`).
- Tên file: `Regex.Replace(name, @"[^A-Za-z0-9\.\-]+", "_")`, tự chống trùng.
- **Xuất HẾT trong một lần** kể cả thứ chưa chắc cần — rẻ (hơn một trăm legend, khoảng 16 MB), và khỏi bắt user đổi MCP lần nữa. Chọn lọc ở chặng 2.
- Nghiệm thu: `document.IsModified == false` sau khi xuất.
- 🩸 **Timeout ≠ thất bại** (§5.1-2): hơn một trăm legend vượt timeout nhưng Revit vẫn xuất tiếp tới hết. Đếm file trên đĩa + giờ ghi `manifest.tsv` rồi mới quyết định chạy lại. Vòng lặp phải bỏ qua file đã có.

### 8.3 Chặng 2 (phiên ĐÍCH) — tạo legend + nhập

API **không có hàm tạo Legend** ⇒ nhân bản một legend sẵn có rồi dọn:
```csharp
var nv = document.GetElement(mau.Duplicate(ViewDuplicateOption.Duplicate)) as View;   // mau = legend ít phần tử nhất
document.Delete(/* mọi phần tử còn lại trong nv */);
nv.Name = ten; nv.Scale = scaleTuManifest;                 // đặt Scale TRƯỚC khi nhập
var opt = new DWGImportOptions { ThisViewOnly = true, Placement = ImportPlacement.Origin,
                                 Unit = ImportUnit.Default, ColorMode = ImportColorMode.BlackAndWhite, OrientToView = true };
ElementId imp; bool ok = document.Import(path, opt, nv, out imp);
```
- Chốt idempotent theo **tên view đích** (`HashSet` tên đã có) — chạy lại không nhân đôi.
- Chia đợt: 14 legend/lượt chắc chắn lọt timeout; 30/lượt vẫn lọt.
- Nghiệm thu: mỗi legend đích có **đúng ≥ 1 `ImportInstance`**, và `bbox / Scale` (mm giấy) khớp nguồn.

### 8.4 Đừng "nhập hết rồi xoá sau"

Mỗi DWG nhập vào kéo theo layer / kiểu nét / kiểu chữ của nó; xoá view đi thì những thứ đó **ở lại** trong file. ⇒ Xuất hết ra thư mục, **cho user chọn nhóm**, chỉ nhập phần được chọn. Trình bày theo nhóm kèm số lượng để user loại cả nhóm bằng một câu.

### 8.5 Cái nhánh C KHÔNG giữ

- Legend đích là **DWG nhập** — kể cả legend vốn là nét Revit thuần ở nguồn. Sửa chữ phải sửa DWG rồi nhập lại, hoặc explode (§8.6 chữa riêng phần chữ).
- Kiểu chữ/nét là của DWG, không phải bộ kiểu chữ chuẩn `<TP>_` của template.
- View model-based (plan/section/3D) không đi được đường này — cần hình model, mà hình model không vượt phiên bản ngược.

### 8.6 Chữ thành CHỮ REVIT THẬT — hình vẽ giữ DXF

Người dùng hỏi ngay sau khi nhập: *chữ chưa thành text thật, mấy cái khác thì sao để sau này tinh chỉnh được?* DWG nhập nguyên khối thì không sửa được chữ nào.

**Đo trước khi chọn** — hàng chục legend chi tiết = vài trăm nghìn đối tượng (chủ yếu `Line` và `LwPolyline`, kèm `Arc`, `Spline`, `Hatch`, `MText`), block lồng nhiều cấp, hàng nghìn insert có xoay. Chuyển hết thành `DetailCurve` = vài trăm nghìn phần tử vào template ⇒ **không làm**. Chia hai loại:

| Loại | Dấu hiệu | Cách làm | Kết quả |
|---|---|---|---|
| **Bảng** (ít nét, toàn chữ) | chỉ `Line`/`LwPolyline`/`MText`, < vài trăm đối tượng | nét → `NewDetailCurve`, chữ → `TextNote` | 100% Revit, sửa được hết |
| **Chi tiết kỹ thuật** | có `Arc`/`Spline`/`Hatch`, hàng nghìn đối tượng | **chữ → `TextNote`; hình → DXF đã BỎ chữ** | chữ sửa được, **hình KHÔNG sửa nét được** |

🩸 **GIỚI HẠN PHẢI NÓI VỚI USER: ở loại "chi tiết", hình vẽ vẫn là khối nhập (DXF) — không sửa nét trong Revit được.** Muốn sửa hình: sửa file trong thư mục trung gian rồi nhập lại, hoặc explode (Revit giới hạn ~10.000 phần tử/lần, nhiều file vượt). Chỉ **chữ** là sửa tại chỗ.

**Pipeline** — script `scripts/tach_chu_dwg.ps1` (cạnh file này), chạy bằng PowerShell 5.1 **ngoài** Revit:
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tach_chu_dwg.ps1 -Dir <thư-mục-DWG> -All        # hoặc -Names "A","B"
# ra: <tên>.text.tsv  (T · x · y · cao · neo · xoay · rộng · độ-co · chữ)   và   <tên>.notext.dxf
```
- Đọc DWG bằng thư viện mã nguồn mở **ACadSharp 3.4** (bản net48 nạp được bằng `[Reflection.Assembly]::LoadFrom` trong PowerShell 5.1, không cần build gì). Đặt `ACadSharp.dll` cùng các dll phụ thuộc (`CSMath`, `CSUtilities`, `System.Memory`…) vào thư mục `lib/` cạnh script, hoặc chỉ bằng `-LibDir`.
- Đi cây block bằng ma trận 2D `[a b c d tx ty]`: `local = R·S·(p − BasePoint) + InsertPoint`. Thiếu `BasePoint` hoặc bỏ xoay là chữ rơi lệch.
- Xoá `MText`/`TextEntity` khỏi **mọi** `BlockRecord` rồi `DxfWriter` ghi lại. Revit nhập DXF bằng đúng `DWGImportOptions` (đặt `Unit = Millimeter`).
- Trong Revit: xoá import cũ **và loại import của nó**, nhập DXF, `TextNote.Create(doc, viewId, pos, text, new TextNoteOptions(typeId){ Rotation = …, HorizontalAlignment = Left })`.

**Bẫy đã dính:**
1. **Độ co chữ nằm ở KIỂU CHỮ của DWG** (`MText.Style.Width`, vd 0.75), mã `\W…;` trong dòng chỉ là ghi đè. Bỏ qua ⇒ chữ rộng 100%, số kích thước **chồng lên nhau** — và chỉ thấy khi NHÌN ẢNH, mọi phép đếm vẫn `10/10`. ⇒ kiểu chữ `<TP>_Text_{cỡ}mm_black_w0.7` (`<TP>_` là tiền tố chuẩn của template; tiền lệ có sẵn: `<TP>_Text_5.0mm_blue_bold_w0.8`). Gom 6 mức co về 4 (`1 · 0.9 · 0.8 · 0.7`), **làm tròn XUỐNG** để chữ không bao giờ rộng hơn gốc.
2. Mã MText phải làm sạch: `\U+XXXX` → ký tự, bỏ `\f…;` `\W…;` `\H…;`, `{}`; `\P` (xuống dòng) → ` / `.
3. Cỡ chữ = `Height × tỉ lệ block ÷ view.Scale` (mm giấy) → chọn cỡ chuẩn gần nhất; đừng sinh kiểu theo số lẻ (1,875 mm).
4. PowerShell: `$list.Add("…" -f a, b)` bị hiểu thành nhiều tham số ⇒ bọc ngoặc hoặc dùng `-join`. Đừng xoá file trong script (lệnh `Remove-Item` dễ bị cơ chế an toàn của agent chặn), cứ ghi đè.
5. **Nghiệm thu bằng ẢNH, không bằng đếm**: `document.ExportImage` legend ra PNG rồi xem ảnh, so với ảnh nguồn. Đếm `chữ N/N` + khung bao trùng khít vẫn PASS khi chữ đè nhau.

Số đo: các legend dạng bảng → 100% Revit (vài trăm chữ, hơn một trăm nét) · các legend chi tiết còn lại → DXF + hàng chục nghìn chữ, **0 legend lệch số chữ**, khoảng 40 giây cho cả lô trong MỘT lượt gọi.

## Related skills

Các skill dưới đây là skill nội bộ, **không kèm kho này**; liệt kê để biết kiến thức liên quan nằm ở đâu:

- ghi chú các bẫy của lệnh gửi mã vào Revit (`send_code_to_revit`), kèm mẹo khai báo class (đọc TRƯỚC)
- mô hình thực thi mã, biến sẵn có, format code
- công cụ dimension tự động và dimension 3D — cách làm đã kiểm chứng
- công cụ quản lý sheet hàng loạt
- công cụ soi element khi số liệu không khớp
