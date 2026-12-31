<#
Kartu Visitor on the VMS server: checks one building visit (default visitorID 1606), sets the area filter in .env to
that visit's area if it differs, restarts the API, checks again. Report: kartu-visitor-report-<stamp>.md next to
this script (no names or ID numbers in it). Their database is only read.
#>
param([int]$VisitorId = 1606)
$App = Join-Path $env:ProgramFiles 'DJP VMS'
$Report = Join-Path $PSScriptRoot "kartu-visitor-report-$(Get-Date -Format yyyyMMdd-HHmmss).md"
$Py = Join-Path $App 'runtime\python\tools\python.exe'
$Check = Join-Path $PSScriptRoot 'check_visit.py'
Set-Location $App
$env:PYTHONPATH = Join-Path $App 'backend'
"# Kartu Visitor report, visitorID $VisitorId, server $env:COMPUTERNAME" | Set-Content $Report -Encoding UTF8
$v = try { Invoke-RestMethod http://127.0.0.1:8000/api/version -TimeoutSec 5 } catch { $null }
"VMS version: $($v.version), schema $($v.schema_revision)`n" | Add-Content $Report -Encoding UTF8

$before = (Get-FileHash .env).Hash
& $Py $Check $VisitorId --apply --report $Report --title 'Before (and setting)'
if ((Get-FileHash .env).Hash -ne $before) {
    Write-Host '==> Restarting the API so it reads the new setting' -ForegroundColor Cyan
    Restart-Service djp-vms-api -Force
    $ok = $false
    foreach ($i in 1..60) { Start-Sleep 2; try { Invoke-RestMethod http://127.0.0.1:8000/api/version -TimeoutSec 3 | Out-Null; $ok = $true; break } catch {} }
    Start-Service djp-vms-web -ErrorAction SilentlyContinue
    "API restarted: $(if ($ok) { 'answers' } else { 'DOES NOT ANSWER after 2 minutes' })`n" | Add-Content $Report -Encoding UTF8
    & $Py $Check $VisitorId --report $Report --title 'After the restart'
}
Write-Host ''
Write-Host "Report: $Report" -ForegroundColor Green
