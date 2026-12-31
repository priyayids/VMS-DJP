<#
Web-only update 2026-12-31: Daftarkan Tamu fills in the stored ID card photo of a returning guest.
Replaces C:\Program Files\DJP VMS\web (the admin and kiosk pages) and nothing else: no database, no API, no
service restart. Needs the 2026-12-31 update (schema 0019). Undo: copy update-backups\<stamp>-web back to web.
#>
param([string]$App = (Join-Path $env:ProgramFiles 'DJP VMS'))
$ErrorActionPreference = 'Stop'
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
function Say([string]$m) { Write-Host "==> $m" -ForegroundColor Cyan }
function Fail([string]$m) { Write-Host "ERROR: $m" -ForegroundColor Red; exit 1 }

$p = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { Fail 'Run apply-web-update.cmd (it asks for Administrator rights).' }
if (-not (Test-Path (Join-Path $App 'web\index.html'))) { Fail "No web\index.html in $App (is this the DJP VMS server?)" }

Say 'Checking the update files'
$n = 0
foreach ($line in Get-Content (Join-Path $Here 'SHA256SUMS')) {
    if ($line -notmatch '^([0-9a-fA-F]{64})\s+\*?(.+)$') { Fail "Bad SHA256SUMS line: $line" }
    $f = Join-Path $Here $Matches[2]
    if (-not (Test-Path $f -PathType Leaf)) { Fail "Missing update file: $f" }
    if ((Get-FileHash $f -Algorithm SHA256).Hash -ne $Matches[1].ToUpper()) { Fail "Damaged update file (checksum): $f. Copy the folder again." }
    $n++
}
Say "$n files OK"

try { $v = Invoke-RestMethod 'http://127.0.0.1:8000/api/version' -TimeoutSec 5 }
catch { Fail 'The API does not answer. Start it (.\vms.ps1 start), then run this again.' }
if ($v.schema_revision -ne '0019') { Fail "Schema is '$($v.schema_revision)': run the 2026-12-31 update (apply-update.cmd) first. Nothing changed." }

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$backup = Join-Path $App "update-backups\$stamp-web"
New-Item -ItemType Directory -Force (Split-Path $backup) | Out-Null
Say "Backing up the current pages to $backup"
Copy-Item (Join-Path $App 'web') $backup -Recurse
Say 'Replacing the pages'
try {
    Remove-Item (Join-Path $App 'web') -Recurse -Force
    Copy-Item (Join-Path $Here 'web') (Join-Path $App 'web') -Recurse
} catch {
    Remove-Item (Join-Path $App 'web') -Recurse -Force -ErrorAction SilentlyContinue
    Copy-Item $backup (Join-Path $App 'web') -Recurse
    Fail "Copy failed ($_): the previous pages are back."
}
$code = & curl.exe -sk -o NUL -w '%{http_code}' https://127.0.0.1/admin
Write-Host ''
if ($code -eq '200') { Write-Host "Web update applied. Reload the admin in the browser (Ctrl+F5)." -ForegroundColor Green }
else { Write-Host "WARNING: https://127.0.0.1/admin answered $code. Undo: copy $backup back to $App\web" -ForegroundColor Yellow }
