<#
  So hai thư mục bản vẽ cũ | mới (PDF + DWG/DXF), xong thì mở báo cáo.

    scripts\so_sanh.ps1 -Cu "D:\DuAn\Cu" -Moi "D:\DuAn\Moi" [-Ten du-an-a] [-HoSo chung]

  Không ghi -Cu / -Moi thì hiện cửa sổ chọn thư mục. Thêm -ChiKiem thì chỉ đếm tệp hai bên và báo chỗ đáng ngờ, chưa so.
#>
param([string]$Cu, [string]$Moi, [string]$Ten, [string]$HoSo = '', [int]$SoTienTrinh = 5, [switch]$KhongMo, [switch]$ChiKiem)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '_moi_truong.ps1')
if ($notReady) { Stop-WithHelp $notReady }

function Select-Folder([string]$Text) {
    Add-Type -AssemblyName System.Windows.Forms
    $d = New-Object System.Windows.Forms.FolderBrowserDialog
    $d.Description = $Text
    if ($d.ShowDialog() -ne 'OK') { Stop-WithHelp 'chưa chọn thư mục.' }
    $d.SelectedPath
}
if (-not $Cu -and -not $Moi) { 'Cửa sổ chọn thư mục sẽ hiện hai lần: lần một chọn thư mục CŨ, lần hai chọn thư mục MỚI. Xong thì báo cáo tự mở.' }
if (-not $Cu) { $Cu = Select-Folder 'Chọn thư mục bản vẽ CŨ (PDF và CAD)' }
if (-not $Moi) { $Moi = Select-Folder 'Chọn thư mục bản vẽ MỚI (PDF và CAD)' }
foreach ($p in $Cu, $Moi) { if ($p.Contains('"')) { Stop-WithHelp "đường dẫn viết sai: $p`n  Bỏ dấu \ ở cuối, ngay trước dấu nháy." } }
foreach ($p in $Cu, $Moi) { if (-not (Test-Path -LiteralPath $p -PathType Container)) { Stop-WithHelp "không thấy thư mục: $p" } }
# đếm trước khi chạy: chọn nhầm thư mục thì biết ngay, không phải chờ hết lượt
$full = foreach ($p in $Cu, $Moi) { (Resolve-Path -LiteralPath $p).ProviderPath.TrimEnd('\') + '\' }
$count = foreach ($p in $Cu, $Moi) {
    $n = @{ pdf = 0; dwg = 0; dxf = 0 }
    Get-ChildItem -LiteralPath $p -Recurse -File -ErrorAction SilentlyContinue | ForEach-Object { $e = $_.Extension.TrimStart('.').ToLower(); if ($n.ContainsKey($e)) { $n[$e]++ } }
    $n
}
"Cũ : $Cu  ($($count[0].pdf) PDF, $($count[0].dwg) DWG, $($count[0].dxf) DXF)"
"Mới: $Moi  ($($count[1].pdf) PDF, $($count[1].dwg) DWG, $($count[1].dxf) DXF)"
$pdf = foreach ($n in $count) { $n.pdf }
$cad = foreach ($n in $count) { $n.dwg + $n.dxf }
if ($full[0] -eq $full[1]) { Stop-WithHelp 'hai đường dẫn là cùng một thư mục.' }
if ($full[0].StartsWith($full[1], 'OrdinalIgnoreCase') -or $full[1].StartsWith($full[0], 'OrdinalIgnoreCase')) { 'CHÚ Ý: thư mục này nằm trong thư mục kia, bản vẽ của bộ này sẽ bị tính vào bộ kia.' }
if (-not (($pdf[0] -and $pdf[1]) -or ($cad[0] -and $cad[1]))) { Stop-WithHelp 'hai thư mục phải có cùng loại tệp: PDF với PDF, hoặc DWG/DXF với DWG/DXF.' }
if ([bool]$pdf[0] -ne [bool]$pdf[1]) { 'CHÚ Ý: chỉ một bên có PDF, phần PDF không so được.' }
if ([bool]$cad[0] -ne [bool]$cad[1]) { 'CHÚ Ý: chỉ một bên có DWG/DXF, phần CAD không so được.' }
if ($ChiKiem) { exit 0 }
if (-not $Ten) { $Ten = 'so-sanh-' + (Get-Date -Format 'yyyyMMdd-HHmm') }
# dấu \ cuối đường dẫn đứng trước dấu nháy sẽ làm hỏng tham số của chương trình; gốc ổ đĩa phải là E:\. vì E: nghĩa là thư mục đang đứng
$Cu, $Moi = foreach ($p in $Cu, $Moi) { $q = $p.TrimEnd('\'); if ($q -match '^[A-Za-z]:$') { "$q\." } else { $q } }
$cmd = @('-P', '-X', 'utf8', '-m', 'lpspec', '--job', $Ten, 'chay', '--old', $Cu, '--new', $Moi, '--workers', $SoTienTrinh)
if ($HoSo) { $cmd += @('--du-an', $HoSo) }
& $py @cmd
$code = $LASTEXITCODE
$out = (& $py -X utf8 -c "from lpspec.config import OUT_DIR; print(OUT_DIR)").Trim()
$job = Join-Path $out $Ten
"Kết quả: $job"
foreach ($f in 'kiem-soat-kien-truc.html', 'bao-cao.html', 'so-sanh-cad.html') {
    $p = Join-Path $job $f
    if ((Test-Path -LiteralPath $p) -and -not $KhongMo) { Start-Process $p; break }
}
exit $code
