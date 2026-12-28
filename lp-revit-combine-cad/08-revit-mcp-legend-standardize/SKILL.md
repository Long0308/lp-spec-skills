---
name: revit-mcp-legend-standardize
description: Chuẩn hoá bảng chú giải (legend) MEP trong Revit về năm cột COLOR | COLOR | ABB | SYSTEM TYPE | HỆ THỐNG bằng mã C# gửi vào Revit — đổi kiểu chữ, viết HOA, tách cột màu (ký hiệu viền rỗng + ô đặc), lấy màu từ bảng màu chuẩn của đơn vị, tạo line subcategory theo mã viết tắt, đối soát màu ba chiều bảng màu ⇄ legend ⇄ view template, tạo biến thể căn hộ, dọn hệ trùng. Kèm năm bẫy Revit API đã trả giá. Dùng khi đụng legend view, TextNote.ChangeTypeId, FilledRegion.Create, NewSubcategory, GetFilterOverrides.
---

<!-- lp-combine-id:start -->
> **Module 08 của bộ `/lp-revit-combine-cad`** (thao tác mang ID `08.NN` khi có lõi lệnh; hiện là skill chạy script C# gửi vào Revit). Sổ module, thứ tự dựng và quan hệ giữa các module: skill `lp-revit-combine-cad`, mục "Sổ module".
> - Đây là phần GHI legend. Phần KIỂM (legend ⇄ filter, màu ⇄ registry, hatch lớp bọc) là `06` (`revit-agent-spec-template`).
> - Hai nguồn màu trong skill này có thể lệch nhau: §1 (bảng màu chuẩn của đơn vị, dạng Excel) và §7 (view template) là lượt làm đầu; §12–§13 lấy màu từ System Type thật, vật liệu theo hệ và registry. Với template đã có vật liệu theo hệ thì dùng §12–§13.
> - Chuyển legend giữa hai phiên bản Revit: `07` (`revit-mcp-copy-duplicate-sheet` §8). Muốn có lõi gọi bằng lệnh như 01 (REST · MCP · CLI): xem công thức chuyển tool thành module trong skill `lp-revit-combine-cad`.
<!-- lp-combine-id:end -->

# Chuẩn hoá LEGEND MEP qua lệnh gửi mã

> Bản công khai: đã lược dữ liệu dự án. Các công cụ nội bộ được nhắc tới (bộ ghi model, bộ giải tuyến, bộ đọc bản vẽ) không kèm kho này; skill mô tả cách làm và luật, đủ để tự dựng lại bằng công cụ của bạn.

Mọi đoạn mã trong skill là **thân lệnh C#** chạy trong Revit qua một cổng gửi mã (kiểu `send_code_to_revit`): biến `document` có sẵn, transaction do host mở sẵn, kết quả trả bằng `return`. Skill rút từ một lượt chuẩn hoá thật trên legend của bốn bộ môn (PCCC, điện, ống gió, ống nước) và biến thể căn hộ của chúng; số liệu dự án đã lược.

## Bảng hatch lớp bọc trong trang hướng dẫn

Trang hướng dẫn của template thường có một nhóm chi tiết (detail group) tóm tắt legend ống gió, kèm bảng hatch lớp bọc. Đối chiếu từng dòng của bảng hatch với kiểu vùng tô (`FilledRegionType`) tương ứng trong legend gốc; dùng đúng bộ mẫu lớp bọc của template (gồm các lớp chống cháy như EI30, EI120), không tự thêm mẫu. Khi kéo dài bảng, đo lại giao điểm của từng vạch dọc sau khi đã sửa; chỗ nào lệch thì nối bằng đoạn detail line cùng kiểu và kiểm lại trên ảnh xuất (PNG); phép kiểm chuyên biệt nằm ở module `06`.

---

## §0 · CHUẨN — đọc từ legend mẫu, KHÔNG tự chế

| Vai trò | Kiểu chữ | Cỡ | Màu |
|---|---|---|---|
| Tiêu đề | kiểu chữ legend của template, bản đỏ | 4.0 mm | đỏ |
| Header cột | kiểu chữ legend của template, bản đen | 2.5 mm | đen |
| Dòng dữ liệu | kiểu chữ legend của template, bản đen | 2.0 mm | đen |

Tên kiểu chữ đọc từ legend mẫu của template, không đặt tên mới. Toàn bộ chữ **VIẾT HOA**. Cấu trúc **5 cột**:

```
COLOR (ký hiệu viền rỗng, tô bằng LINE STYLE tên = mã ABB)
COLOR (ô chữ nhật đặc, tô bằng FilledRegionType)
ABB · SYSTEM TYPE · HỆ THỐNG
```

Bề rộng tổng của legend mẫu ≈ **6138 mm model @ tỉ lệ 1:35**. Bề rộng cột đo từ legend ống nước mẫu:
`720 | 760 | 540 | 1480 | 2638.4`.

> ⚠️ **KHÔNG bê nguyên bộ số này.** Legend ống gió trong cùng lượt cần cột HỆ THỐNG 2672 mm > 2638.4
> ⇒ tràn. Phải **đo chữ trước, chia cột sau** (§4).

Legend cũ hay để **SYSTEM TYPE trước ABB** (ngược chuẩn). Phải **hoán vị vị trí**, không chỉ đổi tên header.

---

## §1 · Bảng màu chuẩn của đơn vị (Excel)

Bảng màu chuẩn của đơn vị thường là một tệp Excel nhiều sheet (hệ ống, hệ ống gió, máng cáp và ống luồn), mỗi dòng một hệ: mã viết tắt và màu.

**Cột màu có thể LỆCH NHAU giữa các sheet** — bẫy đọc nhầm. Đọc header từng sheet rồi mới chốt cột, đừng giả định cùng một cột. Cấu trúc đã gặp (cột ghi dưới là ví dụ từ một bảng màu, bảng của bạn có thể khác):

| Sheet | Nội dung | Cột ABB | Cột Color |
|---|---|---|---|
| sheet hệ ống | Pipe Systems | B | J |
| sheet ống gió | Duct Systems | B | **L** |
| sheet máng cáp | Cable Tray & Conduit | B | J |

Tệp có thể **không có `sharedStrings.xml`** — chuỗi là `inlineStr`, phải đọc `c/is/t`:

```powershell
Expand-Archive book.zip -DestinationPath x
[xml]$s = Get-Content "x\xl\worksheets\sheetN.xml" -Raw -Encoding UTF8   # N = sheet cần đọc
$colColor = 'L'                                                            # cột màu của sheet đó
foreach($row in $s.worksheet.sheetData.row){
  $o=@{}; foreach($c in $row.c){
    $v=""; if($c.is){$v=($c.is.t|%{if($_ -is [string]){$_}else{$_.'#text'}}) -join ""} elseif($c.v){$v=$c.v}
    $o[($c.r -replace '\d','')]=$v }
  if($o[$colColor] -match '^#'){ "{0} | {1} | {2}" -f $o['A'],$o['B'],$o[$colColor] }
}
```

Cột mã thường chứa **nhiều alias** cho một hệ (ví dụ `TE,TEA,TED,TEAD`) — filter trong view template hay dùng
alias thứ hai, line style dùng token đầu. Phải map qua **cả danh sách alias**.

---

## §2 · BẪY 1 — `TextNote.Width` = 0 cho tới khi `Regenerate()`

Đổi text type ⇒ chữ to/nhỏ đi ⇒ phải set lại `Width`, không thì **xuống dòng**.
Để Revit tự tính: tạo note tạm cùng `text`+`typeId` (overload **không** truyền width ⇒
auto-fit), đọc `Width`, gán lại, xoá.

**Đã làm hỏng cả bảng vì đọc `Width` NGAY sau `Create`:** trả `0`, rồi `Math.Max(mn,…)`
kẹp lên `GetMinimumAllowedWidth()` = **0.30 mm** ⇒ cả bảng bóp còn một cột ký tự.

```csharp
var real=new List<TextNote>(); var tmp=new List<ElementId>(); int k=0;
foreach(var t in tns){ real.Add(t);
  tmp.Add(TextNote.Create(document, vid, new XYZ(0,-500-k*3,0), t.Text, t.GetTypeId()).Id); k++; }
document.Regenerate();                       // <<< BẮT BUỘC
for(int i=0;i<real.Count;i++){
  var p=document.GetElement(tmp[i]) as TextNote;
  if(p!=null && p.Width>0) real[i].Width = p.Width;   // KHÔNG clamp min khi chưa chắc >0
}
foreach(var id in tmp) document.Delete(id);
document.Regenerate();
```

Width trả về là **thước thật của Revit** và trùng khít legend mẫu ⇒ ghi lại width header của
legend mẫu, dùng làm phép nghiệm thu cho các legend còn lại cùng template.

> Đừng nhân tay `W × (cỡMới/cỡCũ)`: sai khi đổi hoa/thường (chữ HOA rộng hơn ~15%).

Viết hoa tiếng Việt: `ToUpper(CultureInfo.InvariantCulture)` — `ố→Ố`, `đ→Đ` đúng.

---

## §3 · BẪY 2 — `get_BoundingBox` của TextNote KHÔNG dò được xuống dòng

Thử tỉ số `bboxH/(cỡ×scale)` → **vô nghĩa**: một mã 2 ký tự (W=4.17) báo `r=3.24`
"wrapped", còn một mã 3 ký tự dài hơn báo `r=1.62` "OK". Bbox text note có padding không đoán được.

**Nghiệm thu đúng:** width lấy từ probe auto-fit ⇒ một dòng theo định nghĩa. Chỉ cần
kiểm **tràn cột** bằng hình học + **xuất PNG ra nhìn** (§8).

---

## §4 · Phân loại note + chia cột

Phân biệt tiêu đề/header/data bằng 2 đường kẻ ngang đầu bảng:

```csharp
if      (t.Coord.Y > yTitleBottom) nid = tyTitle;
else if (t.Coord.Y > yHeaderBottom) nid = tyHead;
else                                nid = tyData;
```

Đếm phải khớp `1 + 4 + N` (một tiêu đề, bốn header, N dòng dữ liệu) cho từng legend trước khi đổi gì. Đây là phép đếm của legend **TRƯỚC** khi chuẩn hoá (còn bốn header); sau chuẩn hoá có năm header và mỗi dòng dữ liệu ba chữ, phép đếm tương ứng nằm ở checklist §8.

Sau khi viết HOA + refit width mới đo bề rộng lớn nhất mỗi cột rồi chốt vạch.
Ngân sách cột = `lề trái + chữ rộng nhất + ~40 mm chừa`.
Lề đã dùng: `COLOR 37.7` · `ABB 49` · `SYSTEM TYPE 80–120` · `HỆ THỐNG 78`.

Ví dụ legend ống gió: đo SYSTEM TYPE 1248, HỆ THỐNG **2672** ⇒ bộ mẫu thiếu 112 mm.
Bóp `ABB 540→460` để bù → `720 | 760 | 460 | 1408 | 2789.8 = 6137.8` ✓

Sửa lưới:
- Kéo dài đường ngang: `ce.SetGeometryCurve(Line.CreateBound(a,b), false)`
- Dời vạch dọc: `ElementTransformUtils.MoveElement(doc, id, new XYZ(dx,0,0))`
- Thêm vạch: `document.Create.NewDetailCurve(view, line)` rồi gán `LineStyle` từ vạch cũ

---

## §5 · Cột 1 — ký hiệu viền rỗng

### 5a. Line subcategory theo mã ABB

Legend tô màu cột 1 bằng **line subcategory tên = mã ABB**. Dự án thường **thiếu** cho
một số bộ môn ⇒ tạo mới, clone weight+pattern từ một style sẵn có cùng họ:

```csharp
string styleMau = "SP";   // một line style sẵn có để chép weight + pattern
var lines = document.Settings.Categories.get_Item(BuiltInCategory.OST_Lines);
Category sp=null; foreach(Category c in lines.SubCategories) if(c.Name==styleMau) sp=c;
int w = sp.GetLineWeight(GraphicsStyleType.Projection) ?? 1;
var lp = sp.GetLinePatternId(GraphicsStyleType.Projection);    // thường là <Solid>

var sub = document.Settings.Categories.NewSubcategory(lines, abb);   // abb = mã hệ còn thiếu
sub.LineColor = new Color(r,g,b);                                     // màu theo bảng màu chuẩn của đơn vị
sub.SetLineWeight(w, GraphicsStyleType.Projection);
if (lp != ElementId.InvalidElementId) sub.SetLinePatternId(lp, GraphicsStyleType.Projection);
```

> ⚠️ Thay đổi **TOÀN DỰ ÁN** trên file dùng chung — hỏi người dùng trước.

### 5b. HAI họ ký hiệu — chọn đúng theo loại hệ

| Loại hệ | Ký hiệu | Nguồn | Số curve |
|---|---|---|---|
| Pipe / Fire | **ống tròn** (đầu bo cung) | một hàng ống trong legend ống nước mẫu | **8** (2 Line + 6 Arc) |
| Duct / CableTray | **ống gió vuông** (đầu vuông + ký hiệu cắt) | một hàng ống gió trong legend ống gió mẫu | **12** (toàn Line) |

Đừng dùng ống tròn cho ống gió — người dùng bắt lỗi ngay.

**Ống tròn** — copy nguyên từ legend mẫu, giữ lề 47.2 mm so với vạch cột:

```csharp
// srcIds: id 8 curve của hàng mẫu, lấy bằng cách lọc theo cột X rồi in theo Y (xem 5c), KHÔNG gõ tay
double dx=(colLeftĐích-refColLeft)/304.8;            // refColLeft: mép trái cột 1 của legend mẫu (mm)
var tr=Transform.CreateTranslation(new XYZ(dx,(rowCY-refCY)/304.8,0));   // refCY: tâm hàng mẫu (mm)
var copied=ElementTransformUtils.CopyElements(vRef,srcIds,vDest,tr,new CopyPasteOptions());
foreach(var cid in copied) (document.GetElement(cid) as CurveElement).LineStyle = styleTheoABB;
```

**Ống gió vuông** — 12 đoạn thẳng, toạ độ chuẩn hoá quanh tâm, `s = 603/1343.8`:

```csharp
double[,] P = {
 {-604.7, 201.55, -604.7,  33.65},{ 604.7, 201.55,  604.7,  33.65},  // thanh đầu TRÊN
 {-604.7, 168.05,  606.9, 168.05},                                    // ray TRÊN
 {-604.7,  33.65, -671.9,   0.05},{-671.9,0.05,-537.5,0.05},{-537.5,0.05,-604.7,-33.55}, // cắt trái
 { 604.7,  33.65,  671.9,   0.05},{ 671.9,0.05, 537.5,0.05},{ 537.5,0.05, 604.7,-33.55}, // cắt phải
 {-604.7, -33.55, -604.7,-201.55},{ 604.7,-33.55, 604.7,-201.55},    // thanh đầu DƯỚI
 {-604.7,-168.00,  604.7,-168.00}};                                   // ray DƯỚI
```

Các số trong `P` là toạ độ **CHƯA nhân** hệ số `s`; mã minh hoạ chỉ khai báo mảng và không tự nhân, nên phải nhân `s` vào từng toạ độ (x, y) trước khi dựng curve (bề rộng toàn ký hiệu từ 1343.8 xuống 603).

`rowCY` lấy **tâm FilledRegion của hàng**, không lấy tâm ô lưới — lệch ~7 mm, lấy theo
FilledRegion thì cột 1 và cột 2 mới thẳng hàng.

Hàng **không phải hệ thống** (cách nhiệt / tiêu âm) ⇒ **để trống cột 1**.

### 5c. BẪY 3 — cửa sổ lọc toạ độ cắt mất hình

Đọc hàng mẫu ống gió bằng filter `Y` theo một cửa sổ đoán từ ô lưới ⇒ trả **9 curve**, vẽ ra
**thiếu ray dưới + 2 thanh đầu dưới**, và tâm tính ra bị lệch. Ký hiệu thật trải rộng hơn ô lưới.

> **Luật:** khi trích hình mẫu, **đừng đoán biên** — lấy toàn bộ curve rồi nhóm theo
> khoảng trống, hoặc lọc theo **cột X** và in ra sắp xếp theo Y để thấy trọn cụm.
> Nghiệm thu bằng **đếm curve** (8 hay 12) trước khi nhân bản ra N hàng.

---

## §6 · Cột 2 — ô đặc

`FilledRegion` **không sửa được biên** ⇒ ghi lại `GetTypeId()` + Y, xoá, tạo lại:

```csharp
var lp=new CurveLoop();
lp.Append(Line.CreateBound(new XYZ(x0,y0,0),new XYZ(x1,y0,0)));
lp.Append(Line.CreateBound(new XYZ(x1,y0,0),new XYZ(x1,y1,0)));
lp.Append(Line.CreateBound(new XYZ(x1,y1,0),new XYZ(x0,y1,0)));
lp.Append(Line.CreateBound(new XYZ(x0,y1,0),new XYZ(x0,y0,0)));
FilledRegion.Create(document, typeId, viewId, new List<CurveLoop>{lp});
```

Giữ **Y cũ**, chỉ đổi X (rộng 603 mm, lề trái 103.2 mm so với vạch cột).

---

## §7 · Đối soát màu 3 CHIỀU — bảng màu ↔ Legend ↔ View Template

Legend mà cột 1 khác màu cột 2 là **lỗi thấy bằng mắt**. Và view template phải khớp legend,
nếu không bản vẽ một màu / legend một màu.

```csharp
// (a) line subcategory
foreach(Category c in document.Settings.Categories.get_Item(BuiltInCategory.OST_Lines).SubCategories)
   { var k=c.LineColor; }
// (b) fill swatch
((FilledRegionType)document.GetElement(fr.GetTypeId())).ForegroundPatternColor
// (c) view template filter
string vtName = "TEN_VIEW_TEMPLATE_PHOI_HOP";          // view template phối hợp của template bạn
var vt=…FirstOrDefault(v=>v.IsTemplate && v.Name==vtName);
foreach(var fid in vt.GetFilters()){
  var ov=vt.GetFilterOverrides(fid);
  ov.SetSurfaceForegroundPatternColor(c); ov.SetCutForegroundPatternColor(c);
  vt.SetFilterOverrides(fid, ov);          // <<< phải Set lại, sửa `ov` KHÔNG tự lưu
}
```

Lần chạy thật bắt được sai lệch ở **cả ba chiều**: line style lệch bảng màu, FilledRegionType
lệch bảng màu, và filter view template lệch bảng màu. So từng chiều với bảng màu chuẩn, sửa về
giá trị bảng màu.

Sửa style/type/filter là **project-wide** ⇒ báo người dùng, đừng lặng lẽ đổi.

### 7b. Alias trùng 2 hệ — hỏi MODEL, đừng hỏi bảng màu

Bảng màu có thể liệt **một mã ở hai hàng** (ví dụ `DP` vừa nằm ở hàng hệ xả PCCC, vừa nằm ở hàng
hệ nước ngưng, hai màu khác nhau). Đó là **lỗi dữ liệu của bảng màu**, không suy ra được từ bảng.

Nguồn phán quyết là **model**: đọc `Abbreviation` của chính system type.

```csharp
foreach(var st in new FilteredElementCollector(document)
        .OfClass(typeof(Autodesk.Revit.DB.Plumbing.PipingSystemType))
        .Cast<Autodesk.Revit.DB.Plumbing.PipingSystemType>())
   sb.AppendLine(st.Name + "  abbr='" + st.Abbreviation + "'");
```

Lượt thật: hệ xả PCCC có abbr là mã khác, hệ nước ngưng có abbr=`DP` ⇒ `DP` là **nước ngưng**,
lấy màu hàng nước ngưng. Khớp luôn với chữ đã ghi trong legend.

> Phát hiện kèm theo: dự án có thể có **cặp hệ trùng chỉ khác một dấu chấm trong tên**
> (trong ca gặp, bản có dấu chấm là bản cũ). Dọn hay không là **quyết định của người dùng** (§10).

Ca không tự quyết được: một filter mang màu **trùng hệt** màu một hệ khác, mà bảng màu không có
dòng cho hệ đó ⇒ hai hệ cùng màu trên bản vẽ. Không tự chọn màu, chờ người dùng chốt.

### 7c. Cổng nghiệm thu ba phần

```
A) LINE STYLES  ok=…  bad=0
B) VT FILTERS   ok=…  bad=0     (mọi view template phối hợp)
C) LEGEND ROWS  ok=…  bad=0     (line == fill == bảng màu, bỏ qua legend không phải MEP)
```

Bẫy khi viết bộ dò: legend không thuộc MEP (ví dụ legend trần, đèn) có line style tên tự do — **không
phải hệ MEP**, phải loại trừ. Và một số legend chứa **curve không bound** (circle) ⇒ `GetEndPoint` ném
`The input curve is not bound`; luôn lọc `c != null && c.IsBound` trước.

---

## §8 · NGHIỆM THU — xuất ảnh ra NHÌN

```csharp
var opt=new ImageExportOptions();
opt.ExportRange=ExportRange.SetOfViews;
opt.SetViewsAndSheets(new List<ElementId>{vid});
opt.FilePath=System.IO.Path.Combine(dir,"chk");
opt.HLRandWFViewsFileType=ImageFileType.PNG;
opt.ImageResolution=ImageResolution.DPI_150;
opt.ZoomType=ZoomFitType.FitToPage;
opt.PixelSize=2200;
document.ExportImage(opt);
```

Revit có thể ghi ra `.jpg` dù xin PNG ⇒ **liệt kê thư mục lấy tên thật**, đừng đoán.

Checklist:
- [ ] Đếm note theo băng khớp `1 + 5 + 3N`: một tiêu đề, năm header, và mỗi dòng dữ liệu đủ ba chữ (ABB · SYSTEM TYPE · HỆ THỐNG; hai cột COLOR không có chữ), N = số dòng dữ liệu. Đây là phép đếm SAU chuẩn hoá; `1 + 4 + N` ở §4 là của legend trước khi đổi
- [ ] Header width khớp legend mẫu (đo bằng probe §2)
- [ ] Không chữ nào vượt vạch cột kế tiếp
- [ ] Tổng bề rộng ≈ bề rộng legend mẫu (≈ 6138 mm @ 1:35)
- [ ] Ký hiệu cột 1 đúng họ (tròn cho pipe, vuông cho duct/tray) và **đủ 8 / 12 curve**
- [ ] Màu cột 1 == cột 2 == view template
- [ ] Ảnh PNG: 5 cột, chữ HOA, 1 dòng

---

## §9 · Biến thể căn hộ `_APT` — nhân bản rồi cắt hàng

```csharp
var nid = sv.Duplicate(ViewDuplicateOption.WithDetailing);   // legend giữ nguyên detail
(document.GetElement(nid) as Autodesk.Revit.DB.View).Name = tenLegendGoc + "_APT";
```

Cắt bảng tại `CUT` (đáy hàng cuối cần giữ):
1. Xoá TextNote `Coord.Y < CUT`, FilledRegion `bbMax.Y < CUT`, curve `maxY < CUT`
2. **Cắt ngắn** vạch dọc bằng `SetGeometryCurve`, đừng xoá
3. Dời đường viền ngoài đáy lên `CUT − offsetViền` (legend viền đôi: offset = khoảng cách hai viền,
   đo được ~20 mm ở legend mẫu; viền đơn: offset 0)

### BẪY 4 — dời hàng vào ô ĐANG CÓ NGƯỜI

Biến thể căn hộ chỉ giữ vài hệ (ví dụ `SA, RA, FA, TE`). Một hệ nằm ở hàng dưới phải kéo lên hàng
trên — nhưng hàng đó **đang là hệ khác** (`EA`). Dời trước, xoá sau ⇒ hai hàng **chồng khít lên nhau**
(text lệch ~4 mm, fill lệch ~4 mm — nhìn ảnh mới thấy).

Xoá hàng cũ **trước** khi dời, hoặc xoá theo **danh tính** chứ không theo toạ độ:

```csharp
// text theo nội dung, fill theo tên type, curve theo TÊN LINE STYLE
if(gs!=null && gs.Name=="EA") document.Delete(ce.Id);   // "EA": mã hệ của hàng cần bỏ
```

`ΔY` lấy theo **mép trên hàng**: `ΔY = topHàngĐích − topHàngNguồn` (giữ nguyên lề chữ).

---

## §10 · Dọn hệ TRÙNG (system type) — đếm trước, xoá sau

Alias mập mờ ở §7b thường là **triệu chứng** của hệ trùng trong model. Cách dọn an toàn:

**Bước 1 — đếm phần tử thật, đừng tin tên.** `PipingSystem.PipingNetwork.Size` không phản ánh
đủ; đếm trực tiếp qua tham số trên từng category:

```csharp
foreach(var bic in new[]{BuiltInCategory.OST_PipeCurves, BuiltInCategory.OST_PipeFitting,
                         BuiltInCategory.OST_PipeAccessory, BuiltInCategory.OST_FlexPipeCurves,
                         BuiltInCategory.OST_PlumbingFixtures, BuiltInCategory.OST_Sprinklers})
  foreach(var e in new FilteredElementCollector(document).OfCategory(bic).WhereElementIsNotElementType()){
    var p = e.get_Parameter(BuiltInParameter.RBS_PIPING_SYSTEM_TYPE_PARAM);
    if(p!=null && p.HasValue) count[p.AsElementId().IntegerValue]++;
  }
```

**Bước 2 — 0 phần tử ⇒ xoá thẳng.** `document.Delete(st.Id)` trả về `1` (chính cái type),
không đụng ống nào. Nếu trả > 1 là đã xoá nhầm phần tử ⇒ dừng, undo.

**Bước 3 — còn phần tử ⇒ chuyển hệ rồi mới xoá.** Chuyển ở **PipingSystem instance**,
không phải ở từng ống:

```csharp
foreach(var sys in …OfClass(typeof(PipingSystem)).Cast<PipingSystem>())
   if(sys.GetTypeId()==dup.Id) sys.ChangeTypeId(keep.Id);
document.Regenerate();          // <<< BẮT BUỘC — ống chỉ đổi theo SAU regenerate
```

> **Bẫy 5:** ngay sau `ChangeTypeId` mà đếm lại thì ống **vẫn báo type cũ** ⇒ tưởng thất bại.
> Phải `Regenerate()` rồi mới đếm: đếm ngay vẫn còn, sau regenerate về 0.
> Đừng vội quay sang `p.Set()` trên từng ống.

**Bước 4 — cổng chốt trước khi xoá**: đếm lại, chỉ xoá khi `left == 0`.

Hệ trùng hay lộ ra ở hai dạng: tên chỉ khác một dấu chấm (§7b), hoặc Revit tự gắn đuôi `" 1"` khi
tên trùng — sau khi gộp, bỏ đuôi `" 1"` để tên về chuẩn. Đích đến: **không còn abbreviation trùng**.

**Hệ quả bắt buộc làm theo:** một abbr biến mất sau khi gộp ⇒ legend phải đổi mã theo
(cả text ABB lẫn line style cột 1), và line style mồ côi thì xoá. Dọn system type mà
quên legend là để lại mã hệ không còn tồn tại trên bản vẽ.

---

## §11 · Thứ tự chạy

1. Đọc các legend mẫu → chốt chuẩn (§0)
2. Đọc bảng màu chuẩn → bảng màu theo ABB + alias (§1)
3. Tạo line subcategory còn thiếu (§5a) — **hỏi người dùng trước**
4. Mỗi legend: đổi text type + viết HOA + refit width (§2)
5. Đo chữ → chốt vạch cột (§4)
6. Lưới → cột 2 (§6) → cột 1 đúng họ ký hiệu (§5b) → dời text, `LEGEND`→`ABB`, thêm header `COLOR` thứ 2
7. Đối soát màu 3 chiều (§7) → xuất ảnh nghiệm thu (§8)
8. Nhân bản biến thể `_APT` nếu cần (§9)
9. Dọn hệ trùng (§10) → **quay lại bước 7** vì abbr đổi thì legend phải đổi theo

---

## §12 · Một nguồn màu — vật liệu theo hệ, filter và legend cùng đọc từ đó

Với template đã có **vật liệu theo hệ** (`<TP>_MAT_{tên hệ}`, `<TP>` là tiền tố chuẩn của template):
**chuẩn màu = màu vật liệu** (= `LineColor` của System Type). Filter view template `<TP>_VT_*` tô
Surface/Cut = màu này, nét chiếu đen; filter ống lồng (sleeve) tô xám. Legend: cột 1 = line style tên = ABB
(màu = vật liệu), cột 2 = FilledRegionType màu = vật liệu. Đo lại sau khi sửa: mọi override và mọi
line style legend phải khớp màu vật liệu.

**Nhóm legend đánh số theo bộ môn M-E-P-F**: `<TP>_Legend_00_C_*` phối hợp/chung · `01_M_*` cơ ·
`02_E_*` điện · `03_P_*` cấp thoát nước · `04_F_*` PCCC.

**Bẫy đã gặp:** filter gộp nhiều abbr (một filter cho `TE/TED/TEA`) ép các hệ đó CÙNG màu — sửa vật
liệu theo filter, đừng tạo 2 màu. Line style legend có thể mang **tên abbr CŨ** trong khi System Type đã
đổi mã — màu vẫn khớp, đổi tên là việc riêng; giữ một bảng alias mã mới → tên line style cũ (xem `LS_ALIAS`
trong script §13). Filter mới thêm vào view template nhóm phải đặt xám trong filter ống lồng.

Bảng tổng hợp giữ cho mỗi template (các dòng dưới là **ví dụ cấu trúc**, không phải số thật —
điền từ model của bạn):

| Loại | ABB | System Type | Màu (= vật liệu) | Filter VT | Line style legend | Legend dùng |
|---|---|---|---|---|---|---|
| Duct | SA | M-Supply Air | `#RRGGBB` | `<TP>_VT_DUCT_SA` | `SA` | `<TP>_Legend_01_M_Duct` |
| Pipe | CW | P-Cold Water | `#RRGGBB` | `<TP>_VT_PIPE_CW` | `CW` | `<TP>_Legend_03_P_Pipe` |
| Pipe | FP | F-Sprinkler | `#RRGGBB` | `<TP>_VT_PIPE_FP` | `FP` | `<TP>_Legend_04_F_Pipe` |

Cột "Line style legend" để `—` khi template chưa có line style cho mã đó ⇒ phải tạo (§5a) trước khi
chạy §13, nếu không cột 1 của hàng đó vẽ nét mặc định.

---

## §13 · Lệnh tạo legend có màu từ System Type thật — `scripts/create_legend_from_registry.cs`

Một lệnh = một legend. Sửa khối **CẤU HÌNH** đầu tệp: `TARGET` (document; rỗng = document đang active),
`SEED` (legend mẫu để nhân bản rỗng — API Revit 2022 không tạo legend mới được), `NEW_NAME`, `TITLE`,
`KIND` (`Pipe`/`Duct`), `PREFIX` (`P-`/`M-`/`F-`) hoặc `CODES` (danh sách mã), `REG` (tệp TSV registry:
cột 1 = tên System Type, cột 7 = mô tả tiếng Việt; rỗng thì dùng tên System Type), `FILL_PREFIX`
(tiền tố FilledRegionType ô màu theo mã), `TT_*` (chuỗi dò tên kiểu chữ), `LS_ALIAS`. Hệ lấy từ **model**
(mã, màu thật).

- 5 cột chuẩn §0: nét theo line style = mã (qua `LS_ALIAS` nếu line style còn tên cũ) · ô `FILL_PREFIX + mã`
  · ABB · SYSTEM TYPE · HỆ THỐNG. Cột 720/760/540/1480/2638 mm model @1:35, chữ VIẾT HOA.
- Kiểu chữ tự dò theo `TT_*`, không có thì dò theo cỡ (`4.0mm` / `2.5mm` / `2.0mm`), không có nữa thì kiểu mặc định.
- Có legend trùng `NEW_NAME` ⇒ **dừng**, không vẽ chồng. Document không active ⇒ tự mở Transaction riêng, lỗi thì rollback.
- Lượt thử thật: đọc lại mọi ô màu đều trùng màu hệ; ảnh xuất ra JPG dù xin PNG (legend được coi là view tô màu).
  Lệnh báo **THIẾU line style** cho một số mã ⇒ cột 1 các hàng đó vẽ nét mặc định; ảnh lộ một hàng nét mang màu cũ
  khác ô màu. Phải đọc dòng `THIẾU` trong kết quả và tạo line style (§5a) rồi chạy lại; hai bẫy này đã thành
  luật trong cổng kiểm màu của module `06`.
- Muốn legend thay thế bản đang dùng: tạo bản mới, so ảnh, rồi người dùng tự xoá bản cũ — lệnh không xoá gì.

## Liên quan

Môi trường chạy mã: biến `document` có sẵn, transaction do host mở sẵn · `07` (`revit-mcp-copy-duplicate-sheet`:
`CopyElements` giữa 2 view, chuyển legend giữa hai tệp) · `06` (`revit-agent-spec-template`: kiểm legend ⇄ filter ⇄ màu) ·
view template + filter và nguồn màu hệ thống: xem tài liệu template của bạn.
