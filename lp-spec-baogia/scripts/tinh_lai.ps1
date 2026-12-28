param([string]$Path, [string]$Dat = "", [string]$Doc = "", [switch]$Luu)
# Mo bang Excel, dat tam mot so o (Dat: "Sheet!O=gt;Sheet!O=gt"), tinh lai toan bo, doc o (Doc: "Sheet!O;..."), dem o loi.
# Gia tri trong -Dat: so (dau cham thap phan); chuoi bat dau bang ' la CHU (vd Sheet!A1='abc); de trong sau dau = la XOA o.
# Ten sheet co dau cach viet thang (Option 01!H218), khong can nhay.
# Ma thoat: 0 khong o loi (va luu duoc neu co -Luu) | 1 co o loi | 2 khong mo, khong dat hoac khong luu duoc.
$ErrorActionPreference = "Stop"
$code = 0
$xl = New-Object -ComObject Excel.Application
$xl.Visible = $false
$xl.DisplayAlerts = $false
try {
    $wb = $xl.Workbooks.Open($Path)
    if ($Dat) {
        foreach ($d in $Dat.Split(";")) {
            $kv = $d.Split("=", 2)
            $sc = $kv[0].Split("!", 2)
            $cell = $wb.Worksheets.Item($sc[0].Trim("'")).Range($sc[1])
            $v = $kv[1]
            if ($v -eq "") { $cell.ClearContents() | Out-Null }
            # Moi gia tri di qua .Formula duoi dang CHUOI: gan .Value2 luc la so luc la chu trong cung mot lan chay lam PowerShell nem loi ep kieu (do 23/12).
            elseif ($v.StartsWith("'")) { $cell.Formula = $v }   # giu dau nhay: Excel hieu la chu, ke ca chu trong giong so
            else { $so = [double]::Parse($v, [System.Globalization.CultureInfo]::InvariantCulture); $cell.Formula = $so.ToString('R', [System.Globalization.CultureInfo]::InvariantCulture) }
        }
    }
    $xl.CalculateFull()
    $loi = 0
    foreach ($ws in $wb.Worksheets) {
        $ur = $ws.UsedRange
        try {
            $e = $ur.SpecialCells(-4123, 16)   # cong thuc tra loi
            $loi += $e.Count
            Write-Output ("LOI " + $ws.Name + " " + $e.Address($false, $false))
        } catch {}
    }
    Write-Output ("SO_O_LOI=" + $loi)
    if ($loi -gt 0) { $code = 1 }
    if ($Doc) {
        foreach ($d in $Doc.Split(";")) {
            $sc = $d.Split("!", 2)
            $rng = $wb.Worksheets.Item($sc[0].Trim("'")).Range($sc[1])
            # O mang gia tri loi (#VALUE!, #REF!...) lam .Value2 nem loi ep kieu: doc chu hien thi va danh dau LOI_O, khong de ca lenh chet.
            try { $v = $rng.Value2 } catch { $v = "LOI_O " + $rng.Text }
            if ($v -is [int] -and $v -lt -2146826000) { $v = "LOI_O " + $rng.Text }   # ma loi cua Excel (#VALUE!, #REF!...) -> in chu hien thi
            Write-Output ($d + " = " + $v)
        }
    }
    if ($Luu) { $wb.Save(); Write-Output "DA_LUU" }
    $wb.Close($false)
} catch {
    Write-Output ("LOI_CHAY dong " + $_.InvocationInfo.ScriptLineNumber + ": " + $_.Exception.Message)
    $code = 2
} finally {
    $xl.Quit()
    [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($xl)
}
exit $code
