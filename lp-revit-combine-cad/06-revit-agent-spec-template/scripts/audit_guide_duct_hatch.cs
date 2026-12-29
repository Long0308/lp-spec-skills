// Audit chỉ đọc trên template DI. Đối chiếu đúng view, ô mẫu, filter và lưới thực tế.
// Tên legend, tên trang hướng dẫn, tên nhóm chi tiết, bảng rows (mã lớp bọc · kiểu vùng tô · filter) là cấu hình theo template — đổi theo template của bạn.
var sb=new System.Text.StringBuilder();
sb.AppendLine("AUDIT HATCH GUIDE | "+document.PathName+" | Revit "+document.Application.VersionNumber);
var views=new FilteredElementCollector(document).OfClass(typeof(View)).Cast<View>().ToList();
Func<string,View> find=name=>views.FirstOrDefault(v=>string.Equals(v.Name,name,StringComparison.OrdinalIgnoreCase));
var legend=find("DI_Legend_01_M_Duct_All_Insulation");
var guide1=find("DI_GUIDE_01_TONG_QUAN_TEMPLATE");
var guide3=find("DI_GUIDE_03_BANG_MAU_HE_THONG");
if(legend==null||guide1==null||guide3==null)
    return sb.AppendLine("CHƯA ĐỦ PHẠM VI | legend="+(legend!=null)+" | Guide01="+(guide1!=null)+" | Guide03="+(guide3!=null)).ToString();
var groups=new FilteredElementCollector(document,guide3.Id).OfClass(typeof(Group)).Cast<Group>()
    .Where(g=>g.OwnerViewId==guide3.Id&&g.GroupType.Name=="DI_GuideLegend_01_M_Duct_All_Insulation").ToList();
if(groups.Count!=1)return sb.AppendLine("LỖI | Số nhóm Duct Legend trong Guide03="+groups.Count+" | cần 1").ToString();
var group=groups[0];
var rows=new[]{
    new[]{"DUCT_EXTERNAL_25MM","DI_LEG_DUCT_INS_25","DI_VT_META_DUCT_INSULATION_25MM"},
    new[]{"DUCT_LINING_25MM","DI_LEG_DUCT_LIN_25","DI_VT_META_DUCT_LINING_25MM"},
    new[]{"DUCT_EXTERNAL_50MM","DI_LEG_DUCT_INS_50","DI_VT_META_DUCT_INSULATION_50MM"},
    new[]{"DUCT_LINING_50MM","DI_LEG_DUCT_LIN_50","DI_VT_META_DUCT_LINING_50MM"},
    new[]{"DUCT_FIREPROOF","DI_LEG_DUCT_FIRE","DI_VT_META_DUCT_FIREPROOF"},
    new[]{"DUCT_FIRE_EI30","DI_LEG_DUCT_FIRE_EI30","DI_VT_META_DUCT_FIRE_EI30"},
    new[]{"DUCT_FIRE_EI120_LINING","DI_LEG_DUCT_FIRE_EI120_LIN","DI_VT_META_DUCT_FIRE_EI120_LINING"}
};
Func<View,List<FilledRegion>> inView=v=>new FilteredElementCollector(document,v.Id).OfClass(typeof(FilledRegion)).Cast<FilledRegion>().ToList();
var master=inView(legend);
var strip=inView(guide1);
var members=group.GetMemberIds().Select(document.GetElement).ToList();
var notes=members.OfType<TextNote>().ToList();
var regions=members.OfType<FilledRegion>().ToList();
var filters=new FilteredElementCollector(document).OfClass(typeof(ParameterFilterElement)).Cast<ParameterFilterElement>().ToDictionary(f=>f.Name);
var targetViews=views.Where(v=>v.AreGraphicsOverridesAllowed()).Select(v=>new{view=v,order=v.GetOrderedFilters().ToList()})
    .Where(x=>rows.Any(r=>filters.ContainsKey(r[2])&&x.order.Contains(filters[r[2]].Id))).ToList();
var codes=new List<TextNote>();
int ok=0;
int filterErrors=0;
const double epsilon=0.005/304.8;
Func<View,FilledRegion,bool> clear=(view,region)=>{
    var o=view.GetElementOverrides(region.Id);
    return !region.IsHidden(view)&&o.SurfaceForegroundPatternId==ElementId.InvalidElementId&&
        o.SurfaceBackgroundPatternId==ElementId.InvalidElementId&&o.IsSurfaceForegroundPatternVisible&&o.Transparency==0&&
        !o.SurfaceForegroundPatternColor.IsValid&&!o.SurfaceBackgroundPatternColor.IsValid;
};
foreach(var row in rows)
{
    var source=master.Where(r=>document.GetElement(r.GetTypeId()).Name==row[1]).ToList();
    var labels=notes.Where(n=>n.Text.Trim()==row[0]).ToList();
    if(labels.Count==1)codes.Add(labels[0]);
    if(source.Count!=1){sb.AppendLine("LỖI | "+row[0]+" | legend gốc có "+source.Count+" ô");continue;}
    var type=(FilledRegionType)document.GetElement(source[0].GetTypeId());
    var pattern=document.GetElement(type.ForegroundPatternId) as FillPatternElement;
    var samples=strip.Where(r=>r.GetTypeId()==type.Id&&clear(guide1,r)).ToList();
    bool copied=false;
    if(labels.Count==1)
    {
        var p=labels[0].Coord;
        var hits=regions.Select(r=>new{r,b=r.get_BoundingBox(guide3)}).Where(x=>x.b!=null&&x.b.Max.X<p.X&&x.b.Min.Y<=p.Y&&p.Y<=x.b.Max.Y).ToList();
        copied=hits.Count==1&&hits[0].r.GetTypeId()==type.Id&&clear(guide3,hits[0].r);
    }
    bool match=pattern!=null&&!pattern.GetFillPattern().IsSolidFill&&clear(legend,source[0])&&samples.Count==1&&copied;
    if(match)ok++;
    var count=0;
    var differences=new List<string>();
    if(filters.ContainsKey(row[2]))
    {
        var filter=filters[row[2]];
        count=targetViews.Count(x=>{
            string reason=null;
            if(!x.order.Contains(filter.Id))reason="thiếu filter";
            else
            {
                var o=x.view.GetFilterOverrides(filter.Id);
                if(o.SurfaceForegroundPatternId!=type.ForegroundPatternId)
                    reason="pattern "+(document.GetElement(o.SurfaceForegroundPatternId)?.Name??"trống");
                else if(!x.view.GetIsFilterEnabled(filter.Id))reason="filter tắt";
                else if(!o.IsSurfaceForegroundPatternVisible||!x.view.GetFilterVisibility(filter.Id))reason="hatch ẩn";
            }
            if(reason==null)return true;
            differences.Add((x.view.IsTemplate?"VT ":"")+x.view.Name+" ["+x.view.Id+"]: "+reason);
            return false;
        });
    }
    else differences.Add("Thiếu định nghĩa "+row[2]);
    if(count!=targetViews.Count||count==0)filterErrors++;
    sb.AppendLine((match?"OK":"LỖI")+" | "+row[0]+" | Guide01="+samples.Count+" | Guide03="+copied+
        " | pattern="+(pattern==null?"thiếu":pattern.Name)+" | filter="+count+"/"+targetViews.Count);
    if(differences.Count>0)sb.AppendLine("    Lệch ("+differences.Count+"): "+string.Join(" | ",differences.Take(6)));
}
var fireNames=new[]{"DI_VT_META_DUCT_FIRE_EI30","DI_VT_META_DUCT_FIRE_EI120_LINING","DI_VT_META_DUCT_FIREPROOF"};
var fireIds=fireNames.Where(filters.ContainsKey).Select(n=>filters[n].Id).ToList();
int fireOrder=fireIds.Count==3?targetViews.Count(x=>{
    var a=x.order.IndexOf(fireIds[0]);var b=x.order.IndexOf(fireIds[1]);var c=x.order.IndexOf(fireIds[2]);
    return a>=0&&a<b&&b<c;
}):0;
var lines=members.OfType<DetailCurve>().Select(c=>c.GeometryCurve as Line).Where(l=>l!=null&&l.IsBound)
    .Select(l=>new{p=l.GetEndPoint(0),q=l.GetEndPoint(1),span=l.Length}).ToList();
var extent=lines.Where(l=>Math.Abs(l.p.Y-l.q.Y)<epsilon).Select(l=>l.span).DefaultIfEmpty(0).Max();
var horizontal=lines.Where(l=>extent>epsilon&&Math.Abs(l.span-extent)<epsilon&&Math.Abs(l.p.Y-l.q.Y)<epsilon).Select(l=>l.p.Y).ToList();
int axes=0,continuous=0;
if(codes.Count==rows.Length)
{
    var high=codes.Max(n=>n.Coord.Y);var low=codes.Min(n=>n.Coord.Y);
    var top=horizontal.Where(y=>y>high).DefaultIfEmpty(double.NaN).Min();
    var bottom=horizontal.Where(y=>y<low).DefaultIfEmpty(double.NaN).Max();
    var vertical=lines.Where(l=>Math.Abs(l.p.X-l.q.X)<epsilon).Select(l=>new{
        x=Math.Round(l.p.X*304.8,3),low=Math.Min(l.p.Y,l.q.Y),high=Math.Max(l.p.Y,l.q.Y)}).GroupBy(l=>l.x);
    if(double.IsNaN(top)||double.IsNaN(bottom))sb.AppendLine("LỖI | Thiếu biên ngang bao hàng lớp bọc");
    foreach(var axis in vertical.Where(g=>g.Any(l=>l.high>top+epsilon&&l.low<=top+epsilon)))
    {
        axes++;
        var cursor=top;
        foreach(var l in axis.OrderByDescending(l=>l.high))
            if(l.high>=cursor-epsilon&&l.low<cursor)cursor=l.low;
        if(cursor<=bottom+epsilon)continuous++;
    }
}
bool grid=codes.Count==rows.Length&&axes==5&&continuous==5;
sb.AppendLine("Lưới Guide03 | hàng "+codes.Count+"/"+rows.Length+" | vạch nối "+continuous+"/5 | trục dò được "+axes);
sb.AppendLine("Ưu tiên EI30 > EI120 Lining > FIREPROOF | "+fireOrder+"/"+targetViews.Count+" view");
bool pass=ok==rows.Length&&grid&&filterErrors==0&&fireOrder==targetViews.Count&&targetViews.Count>0;
sb.AppendLine("MẪU VÀ LƯỚI "+(ok==rows.Length&&grid?"ĐẠT":"LỖI")+" | "+ok+"/"+rows.Length+" ô");
return sb.AppendLine("FILTER "+(pass?"ĐẠT":"CẦN KIỂM")+" | "+filterErrors+" nhóm lệch | kiểm thêm ảnh PNG Revit").ToString();

