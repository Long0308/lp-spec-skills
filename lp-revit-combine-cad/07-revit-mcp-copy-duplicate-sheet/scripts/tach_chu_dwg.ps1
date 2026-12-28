# Tach chu khoi DWG legend: ghi <ten>.text.tsv (chu + toa do the gioi) va <ten>.notext.dxf (hinh khong chu).
# Doc DWG bang thu vien ma nguon mo ACadSharp (ban net48). Dat ACadSharp.dll + cac dll phu thuoc vao thu muc lib\ canh script, hoac chi bang -LibDir.
# Chay: powershell -NoProfile -ExecutionPolicy Bypass -File tach_chu_dwg.ps1 -Dir <thu-muc-dwg> -Names "A","B"   hoac  -All
#       -All lay moi file .dwg trong -Dir; bo qua ten khop regex -Exclude (neu co).
param([string[]]$Names, [switch]$All, [string]$Dir = "LegendDWG", [string]$LibDir = "", [string]$Exclude = "")
$ErrorActionPreference = "Stop"
if (-not $LibDir) { $LibDir = Join-Path $PSScriptRoot "lib" }
if (-not (Test-Path (Join-Path $LibDir "ACadSharp.dll"))) { throw "Khong thay ACadSharp.dll trong '$LibDir'. Dat dll vao do hoac chi bang -LibDir." }
$dep = "CSMath.dll","CSUtilities.dll","System.Memory.dll","System.Buffers.dll","System.Runtime.CompilerServices.Unsafe.dll","System.Numerics.Vectors.dll","System.Text.Encoding.CodePages.dll"
foreach ($d in $dep) { $p = Join-Path $LibDir $d; if (Test-Path $p) { try { [void][Reflection.Assembly]::LoadFrom($p) } catch {} } }
[void][Reflection.Assembly]::LoadFrom((Join-Path $LibDir "ACadSharp.dll"))
$ci = [cultureinfo]::InvariantCulture
function N([double]$d) { return $d.ToString("0.####", $ci) }
function Convert-MText([string]$s) {
  $s = [regex]::Replace($s, '\\U\+([0-9A-Fa-f]{4})', { param($m) [string][char][Convert]::ToInt32($m.Groups[1].Value, 16) })
  $s = [regex]::Replace($s, '\\[fFHWQTACLOKlok][^;\\]*;', '')
  $s = ($s -replace '\\P', ' / ') -replace '[{}]', ''
  $s = $s -replace "`t", ' '
  return $s.Trim()
}
$src = $Dir   # thu muc trung gian chua cac file .dwg da xuat (nen de NGOAI kho ma nguon)
if ($All) {
  $Names = Get-ChildItem $src -Filter *.dwg | Where-Object { (-not $Exclude) -or ($_.BaseName -notmatch $Exclude) } | ForEach-Object { $_.BaseName }
}
$tongChu = 0; $ok = 0; $loi = 0
foreach ($n in $Names) {
  try {
    $doc = [ACadSharp.IO.DwgReader]::Read("$src\$n.dwg")
    $rows = New-Object 'System.Collections.Generic.List[string]'
    $stack = New-Object System.Collections.Stack
    foreach ($e in @($doc.Entities)) { $stack.Push(@($e, @(1.0, 0.0, 0.0, 1.0, 0.0, 0.0))) }
    while ($stack.Count -gt 0) {
      $it = $stack.Pop(); $e = $it[0]; $m = $it[1]; $t = $e.GetType().Name
      if ($t -eq "Insert") {
        $c = [Math]::Cos($e.Rotation); $s = [Math]::Sin($e.Rotation); $sx = $e.XScale; $sy = $e.YScale
        $bp = $e.Block.BlockEntity.BasePoint
        $a = $c * $sx; $b = -$s * $sy; $cc = $s * $sx; $d = $c * $sy
        $tx = $e.InsertPoint.X - ($a * $bp.X + $b * $bp.Y); $ty = $e.InsertPoint.Y - ($cc * $bp.X + $d * $bp.Y)
        $nm = @(($m[0]*$a + $m[1]*$cc), ($m[0]*$b + $m[1]*$d), ($m[2]*$a + $m[3]*$cc), ($m[2]*$b + $m[3]*$d), ($m[0]*$tx + $m[1]*$ty + $m[4]), ($m[2]*$tx + $m[3]*$ty + $m[5]))
        foreach ($k in @($e.Block.Entities)) { $stack.Push(@($k, $nm)) }
      }
      elseif ($t -eq "MText" -or $t -eq "TextEntity") {
        $px = $e.InsertPoint.X; $py = $e.InsertPoint.Y
        $x = $m[0]*$px + $m[1]*$py + $m[4]; $y = $m[2]*$px + $m[3]*$py + $m[5]
        $sc = [Math]::Sqrt($m[0]*$m[0] + $m[2]*$m[2])
        # Do co chu: ma \W trong dong (neu co) thang do co cua kieu chu DWG.
        if ($t -eq "MText") {
          $own = [Math]::Atan2($e.AlignmentPoint.Y, $e.AlignmentPoint.X); $ap = "$($e.AttachmentPoint)"; $w = $e.RectangleWidth
          $mw = [regex]::Match($e.Value, '\\W([0-9\.]+);')
          if ($mw.Success) { $wf = [double]::Parse($mw.Groups[1].Value, $ci) } else { $wf = [double]$e.Style.Width }
        }
        else { $own = $e.Rotation; $ap = "BottomLeft"; $w = 0.0; $wf = [double]$e.WidthFactor }
        if ($wf -le 0.05) { $wf = 1.0 }
        $rot = [Math]::Atan2($m[2], $m[0]) + $own
        $txt = Convert-MText $e.Value
        # cot: T x y cao neo xoay rong do-co chu
        if ($txt.Length -gt 0) { $rows.Add(("T", (N $x), (N $y), (N ($e.Height * $sc)), $ap, (N $rot), (N ($w * $sc)), (N $wf), $txt) -join "`t") }
      }
    }
    [IO.File]::WriteAllLines("$src\$n.text.tsv", $rows, (New-Object Text.UTF8Encoding $false))
    $xoa = 0
    foreach ($b in @($doc.BlockRecords)) {
      foreach ($e in @($b.Entities | Where-Object { $_.GetType().Name -eq "MText" -or $_.GetType().Name -eq "TextEntity" })) { [void]$b.Entities.Remove($e); $xoa++ }
    }
    $out = "$src\$n.notext.dxf"
    $w = New-Object ACadSharp.IO.DxfWriter($out, $doc, $false); $w.Write(); $w.Dispose()
    $tongChu += $rows.Count; $ok++
    "{0} | chu {1} | xoa khoi block {2} | dxf {3:N0} byte" -f $n, $rows.Count, $xoa, (Get-Item $out).Length
  } catch { $loi++; "{0} | LOI {1}" -f $n, $_.Exception.Message }
}
"TONG: file ok=$ok loi=$loi | chu=$tongChu"
