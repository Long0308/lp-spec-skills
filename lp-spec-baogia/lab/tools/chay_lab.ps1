param([int]$Port = 18961, [switch]$TuKhoiDong, [switch]$GoTuKhoiDong, [switch]$Dung)
# Bat may chu lab 3D (chi nghe 127.0.0.1). Dang chay roi thi khong bat them.
# Cong mac dinh 18961; truoc 23/12/2026 la 18951, trung voi may chu viewer cua viec khac.
#   chay_lab.ps1                 bat ngam, in dia chi
#   chay_lab.ps1 -TuKhoiDong     dat loi tat trong thu muc Startup cua nguoi dung: dang nhap Windows la lab tu chay
#   chay_lab.ps1 -GoTuKhoiDong   go loi tat do
#   chay_lab.ps1 -Dung           dung may chu lab (chi dung dung tien trinh serve.mjs cua lab nay)
# Ma thoat: 0 xong | 2 thieu tep hoac khong bat duoc.
$ErrorActionPreference = "Stop"
$lab = Split-Path -Parent $PSScriptRoot
$serve = Join-Path (Split-Path -Parent (Split-Path -Parent $lab)) "lp-glb-viewer\scripts\serve.mjs"
$app = Join-Path $lab "viewer\app"
$model = Join-Path $lab "models\da1-m"
$url = "http://127.0.0.1:$Port/app/lab/lab.html"
$link = Join-Path ([Environment]::GetFolderPath("Startup")) "LP lab bao gia DA1.lnk"

function Get-LabProcess {
    $c = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $c) { return $null }
    Get-CimInstance Win32_Process -Filter "ProcessId=$($c.OwningProcess)"
}

if ($GoTuKhoiDong) {
    if (Test-Path -LiteralPath $link) { Remove-Item -LiteralPath $link -Confirm:$false; "da go loi tat: $link" } else { "khong co loi tat" }
    exit 0
}
$p = Get-LabProcess
if ($Dung) {
    if (-not $p) { "lab khong chay"; exit 0 }
    if ($p.CommandLine -notlike "*serve.mjs*" -or $p.CommandLine -notlike "*lp-spec-baogia*") { "cong $Port do tien trinh khac giu, khong dung"; exit 2 }
    Stop-Process -Id $p.ProcessId -Confirm:$false; "da dung lab, pid $($p.ProcessId)"; exit 0
}
foreach ($f in $serve, $app, $model) { if (-not (Test-Path -LiteralPath $f)) { "THIEU: $f (loi viewer va du lieu mo hinh chi co tren BIM02, xem lab\README.md)"; exit 2 } }
if ($TuKhoiDong) {
    $s = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
    $s.TargetPath = Join-Path $env:SystemRoot "System32\wscript.exe"
    $s.Arguments = '"' + (Join-Path $PSScriptRoot "chay_lab_ngam.vbs") + '"'
    $s.WorkingDirectory = $PSScriptRoot
    $s.Description = "Bat may chu lab 3D bao gia DA1 (127.0.0.1:$Port)"
    $s.Save()
    "da dat loi tat: $link"
}
if ($p -and ($p.CommandLine -notlike "*serve.mjs*" -or $p.CommandLine -notlike "*lp-spec-baogia*")) { "cong $Port do tien trinh khac giu (pid $($p.ProcessId)), lab chua chay; dung -Port <so khac>"; exit 2 }
if ($p) { "lab dang chay, pid $($p.ProcessId): $url"; exit 0 }
$node = (Get-Command node -ErrorAction Stop).Source
$a = '"{0}" --app "{1}" --model "da1-m={2}" --port {3}' -f $serve, $app, $model, $Port
$n = Start-Process -FilePath $node -ArgumentList $a -WindowStyle Hidden -PassThru
for ($i = 0; $i -lt 40; $i++) {
    Start-Sleep -Milliseconds 250
    try { if ((Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 -Uri $url).StatusCode -eq 200) { "da bat lab, pid $($n.Id): $url"; exit 0 } } catch {}
}
"KHONG BAT DUOC lab sau 10 giay"; exit 2
