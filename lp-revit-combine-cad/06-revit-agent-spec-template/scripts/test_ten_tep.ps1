# Harness offline cho khoi <TEN_TEP> trong audit_di_naming.cs (luat ten tep Guide_02).
# Tach DUNG khoi giua hai marker, bien dich bang Add-Type, chay bang ca, chay 2 luot,
# roi PHA THU (doi tung regex thanh ^.*$) - moi lan pha phai lam it nhat mot ca DO.
# Chay: powershell -NoProfile -File test_ten_tep.ps1      exit 0 = xanh, 1 = do
$ErrorActionPreference = 'Stop'
$src = [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'audit_di_naming.cs'), [Text.Encoding]::UTF8)
$m = [regex]::Match($src, '(?s)// <TEN_TEP>.*?\r?\n(.*?)// </TEN_TEP>')
if (-not $m.Success) { Write-Host 'KHONG TIM THAY khoi <TEN_TEP>'; exit 1 }
$khoi = $m.Groups[1].Value

# [ten khong duoi, duoi, so loi mong doi: 0 = dung, -1 = phai co loi]
$ca = @(
  @('PRJA-XX-ZZ-L01-M3-MEP-001', '.rvt', 0),
  @('PRJA01-DI-T01-ZZ-M3-MEP-001', '.rvt', 0),          # vi du theo mau Guide_02 (ma khu bia)
  @('PRJA01-DI-T01-B01-M3-STR-002', '.rvt', 0),
  @('DI-TPL-MEP-RVT2022-R00', '.rte', 0),                     # vi du Guide_02
  @('DU AN MAU - XXX - MEP - L1  - 6M CF ', '.rvt', -1),      # 3 ten kieu cu (bia, giu cau truc ten that)
  @('26.11.11_ARC_Du An Mau_261111', '.rvt', -1),
  @('P000_PRJA_STR-CD- R23 2208', '.rvt', -1),
  @('DI_TPL_MEP_R2022_V01', '.rvt', -1),                      # template dat ten kieu cu (gach duoi)
  @('PRJA-XX-ZZ-L01-M3-MEP-01', '.rvt', -1),                  # STT 2 so
  @('PRJA-XXX-ZZ-L01-M3-MEP-001', '.rvt', -1),                # cong ty 3 chu
  @('PRJA-XX-ZZ-L1-M3-MEP-001', '.rvt', -1),                  # tang 1 so
  @('PRJA-XX-ZZ-L01-DR-MEP-001', '.rvt', -1),                 # TYPE ban ve
  @('PRJA-XX-ZZ-L01-M3-MEPF-001', '.rvt', -1),                # bo mon MEPF
  @('PRJA-XX-ZZ-L01-M3-MEP-001_R23', '.rvt', -1),             # hau to phien ban
  @('prja-xx-zz-l01-m3-mep-001', '.rvt', -1),                 # chu thuong
  @('PRJA-XX-ZZ-L01-M3-MEP', '.rvt', -1),                     # 6 truong
  @('PR-XX-ZZ-L01-M3-MEP-001', '.rvt', -1),                   # PROJECT 2 ky tu (them sau khi pha thu LOT)
  @('PRJA-XX-TOWERA-L01-M3-MEP-001', '.rvt', -1),             # VOLUME 6 ky tu (them sau khi pha thu LOT)
  @('DI-TPL-MEP-RVT22-R00', '.rte', -1),                      # nam 2 so
  @('DI-TPL-MEP-RVT2022-R00', '.rvt', 0)                      # TPL nhan theo truong 2
)

$n = 0
function Chay-Bo([string]$khoiCode, [bool]$inChiTiet) {
  $script:n++
  $cls = "TT$($script:n)"
  $code = "using System; using System.Linq; using System.Collections.Generic;`npublic static class $cls { public static List<string> Kiem(string a, string b) {`n$khoiCode`nreturn kiemTenTep(a, b); } }"
  Add-Type -TypeDefinition $code -Language CSharp
  $sai = 0
  foreach ($c in $ca) {
    $loi = ([type]$cls)::Kiem($c[0], $c[1])
    $ok = if ($c[2] -eq 0) { $loi.Count -eq 0 } else { $loi.Count -gt 0 }
    if (-not $ok) { $sai++ }
    if ($inChiTiet) {
      $tt = if ($ok) { 'DAT ' } else { 'SAI ' }
      Write-Host ("{0} [{1}{2}] loi={3} {4}" -f $tt, $c[0], $c[1], $loi.Count, ($loi -join ' | '))
    }
  }
  return $sai
}

$s1 = Chay-Bo $khoi $true
$s2 = Chay-Bo $khoi $false
Write-Host "Luot 1: $s1 ca sai / $($ca.Count) | Luot 2: $s2 ca sai"
$xanh = ($s1 -eq 0 -and $s2 -eq 0)

# Pha thu: moi regex mau trong mang mau[] doi thanh ^.*$ — harness phai bat (it nhat 1 ca sai)
$mauRx = [regex]::Matches($khoi, '@"(\^[^"]*\$)",?\s*(?://|\})')
$lot = 0
foreach ($mm in $mauRx) {
  $re = $mm.Groups[1].Value
  $pha = $khoi.Replace('@"' + $re + '"', '@"^.*$"')
  if ($pha -eq $khoi) { continue }
  $sp = Chay-Bo $pha $false
  $kq = if ($sp -gt 0) { 'BAT' } else { 'LOT' }
  if ($sp -eq 0) { $lot++ }
  Write-Host ("Pha {0,-40} => {1} ({2} ca do)" -f $re, $kq, $sp)
}
Write-Host "Pha thu: $($mauRx.Count) mau, lot $lot"
if ($xanh -and $lot -eq 0 -and $mauRx.Count -ge 7) { Write-Host 'XANH'; exit 0 } else { Write-Host 'DO'; exit 1 }
