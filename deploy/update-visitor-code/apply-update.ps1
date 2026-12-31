<#
.SYNOPSIS
  Applies the visitor_code update to the installed Windows native server (C:\Program Files\DJP VMS).

.DESCRIPTION
  Replaces only backend\ and web\, keeps .env, data, database, kiosk tokens, building settings, logs, reports and
  services untouched. Does not run install, does not migrate the database: aborts unless the live API reports the
  same schema revision as this artifact. A timestamped copy of the old backend\ and web\ is kept for rollback, and
  restored automatically if the API does not come back.

.EXAMPLE
  Right-click apply-update.cmd -> Run as administrator (or run this script from an administrator PowerShell).
#>
[CmdletBinding()]
param(
    [string]$App = (Join-Path $env:ProgramFiles 'DJP VMS')
)

$ErrorActionPreference = 'Stop'
$Artifact = Join-Path $PSScriptRoot 'artifact'
$ApiSvc = 'djp-vms-api'
$WebSvc = 'djp-vms-web'

function Fail([string]$m) {
    Write-Host "ERROR: $m" -ForegroundColor Red
    exit 1
}

function Assert-Admin {
    $p = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    if (-not $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        Fail 'Run this as Administrator (right-click apply-update.cmd > Run as administrator).'
    }
}

function Wait-Api {
    $deadline = (Get-Date).AddSeconds(120)
    while ($true) {
        try { return (Invoke-RestMethod 'http://127.0.0.1:8000/api/version' -TimeoutSec 3) } catch { }
        if ((Get-Date) -gt $deadline) { throw 'The API does not answer within 120 s; see logs\djp-vms-api.err.log' }
        Start-Sleep -Seconds 2
    }
}

function Stop-AppServices {
    foreach ($s in $WebSvc, $ApiSvc) {
        $svc = Get-Service $s -ErrorAction SilentlyContinue
        if ($svc -and $svc.Status -ne 'Stopped') { Stop-Service $s -Force }
    }
    Start-Sleep -Seconds 2
}

function Start-AppServices {
    Start-Service $ApiSvc
    $v = Wait-Api
    Start-Service $WebSvc
    return $v
}

Assert-Admin

# --- Preflight: verify artifacts, settings and schema revision before touching anything. -------------------------
if (-not (Test-Path $Artifact -PathType Container)) { Fail "Artifact folder missing: $Artifact" }
$sums = Join-Path $Artifact 'SHA256SUMS'
$manifestPath = Join-Path $Artifact 'manifest.txt'
foreach ($f in @($sums, $manifestPath, (Join-Path $Artifact 'backend\app\main.pyc'), (Join-Path $Artifact 'web\index.html'))) {
    if (-not (Test-Path $f -PathType Leaf)) { Fail "Missing artifact file: $f (rebuild with build.sh)" }
}

foreach ($line in Get-Content $sums) {
    if (-not $line.Trim()) { continue }
    if ($line -notmatch '^([0-9a-fA-F]{64})\s+\*?(.+)$') { Fail "Bad SHA256SUMS line: $line" }
    $expected = $Matches[1].ToLower()
    $rel = $Matches[2].Trim() -replace '^\./', ''
    $full = Join-Path $Artifact ($rel -replace '/', '\')
    if (-not (Test-Path $full -PathType Leaf)) { Fail "Missing artifact file: $rel" }
    if ((Get-FileHash $full -Algorithm SHA256).Hash.ToLower() -ne $expected) { Fail "Checksum mismatch: $rel" }
}

$manifest = @{}
foreach ($line in Get-Content $manifestPath) {
    if ($line -match '^([^=]+)=(.*)$') { $manifest[$Matches[1].Trim()] = $Matches[2].Trim() }
}
$head = $manifest['alembic_head']
if (-not $head) { Fail 'manifest.txt has no alembic_head' }
Write-Host "Update: visitor_code  version $($manifest['version'])  commit $($manifest['commit'])  schema $head"

foreach ($f in @($App, (Join-Path $App '.env'), (Join-Path $App 'backend'), (Join-Path $App 'web'))) {
    if (-not (Test-Path $f)) { Fail "Not found: $f (is this the DJP VMS program folder?)" }
}
foreach ($s in @($ApiSvc, $WebSvc)) {
    if (-not (Get-Service $s -ErrorAction SilentlyContinue)) { Fail "Windows service $s not found" }
}

try {
    $before = Invoke-RestMethod 'http://127.0.0.1:8000/api/version' -TimeoutSec 5
} catch {
    Fail 'The API is not answering on 127.0.0.1:8000. Start the services (vms.ps1 start) and run this again.'
}
if ($before.schema_revision -ne $head) {
    Fail "Live schema revision is '$($before.schema_revision)' but this update expects '$head'. This update does not migrate; use the full offline install upgrade instead."
}
Write-Host "Preflight OK: current version $($before.version), schema $($before.schema_revision)"

# --- Stop only API and web, back up the old program folders, replace backend\ and web\. ------------------------
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$backup = Join-Path $App "update-backups\$stamp-visitor-code"
Write-Host 'Stopping web and API (database stays running)'
Stop-AppServices
if ((Get-Service $WebSvc).Status -ne 'Stopped' -or (Get-Service $ApiSvc).Status -ne 'Stopped') {
    Start-Service $ApiSvc -ErrorAction SilentlyContinue
    Start-Service $WebSvc -ErrorAction SilentlyContinue
    Fail 'Could not stop web/API; nothing was changed.'
}

try {
    New-Item -ItemType Directory -Force $backup | Out-Null
    Copy-Item (Join-Path $App 'backend') (Join-Path $backup 'backend') -Recurse -Force
    Copy-Item (Join-Path $App 'web') (Join-Path $backup 'web') -Recurse -Force
    Write-Host "Rollback copy: $backup"

    Remove-Item (Join-Path $App 'backend') -Recurse -Force
    Remove-Item (Join-Path $App 'web') -Recurse -Force
    Copy-Item (Join-Path $Artifact 'backend') (Join-Path $App 'backend') -Recurse -Force
    Copy-Item (Join-Path $Artifact 'web') (Join-Path $App 'web') -Recurse -Force

    Write-Host 'Starting API and web'
    $after = Start-AppServices
    if ($after.schema_revision -ne $head) {
        throw "API came up with schema '$($after.schema_revision)', expected '$head'"
    }
    Write-Host 'Update applied.' -ForegroundColor Green
    Write-Host "  API: $($after.version), schema $($after.schema_revision)"
    Write-Host "  Rollback copy: $backup"
    Write-Host '  .env, data, database, kiosk tokens, building settings, logs and reports were not changed.'
} catch {
    $err = $_
    Write-Host "Update failed: $($err.Exception.Message). Restoring the previous backend and web..." -ForegroundColor Yellow
    try {
        Stop-AppServices
        Remove-Item (Join-Path $App 'backend') -Recurse -Force -ErrorAction SilentlyContinue
        Remove-Item (Join-Path $App 'web') -Recurse -Force -ErrorAction SilentlyContinue
        Copy-Item (Join-Path $backup 'backend') (Join-Path $App 'backend') -Recurse -Force
        Copy-Item (Join-Path $backup 'web') (Join-Path $App 'web') -Recurse -Force
        $restored = Start-AppServices
        Write-Host "Rolled back: API $($restored.version), schema $($restored.schema_revision)" -ForegroundColor Yellow
    } catch {
        Write-Host "Rollback also failed: $($_.Exception.Message). Backup is at $backup" -ForegroundColor Red
    }
    exit 1
}
