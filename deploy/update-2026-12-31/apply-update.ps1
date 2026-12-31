<#
.SYNOPSIS
  Applies the 2026-12-31 update to the installed Windows native server (C:\Program Files\DJP VMS).

.DESCRIPTION
  From schema 0017 (the visitor_code update) to 0019. Keeps .env (except: Kartu Visitor settings saved only on the
  old admin page are copied into it), data, media, database content, kiosk tokens, Caddyfile and the CA.
  Steps: check the artifact and the server; copy Kartu Visitor settings into .env if needed; full backup
  (vms.ps1 backup); stop web and API; replace backend\, web\ and vms.ps1; add --loop to the API service; start
  (vms.ps1 start migrates to 0019); register the API watchdog task; check Kartu Visitor. On any failure after the
  stop: schema back to 0017, the old files back (.env kept: the old version reads Kartu Visitor from it too),
  services started again.

.EXAMPLE
  Double-click apply-update.cmd (asks for Administrator rights).
#>
[CmdletBinding()]
param([string]$App = (Join-Path $env:ProgramFiles 'DJP VMS'))

$ErrorActionPreference = 'Stop'
$Artifact = Join-Path $PSScriptRoot 'artifact'
$ApiSvc = 'djp-vms-api'; $WebSvc = 'djp-vms-web'; $DbSvc = 'djp-vms-db'
$From = '0017'
$Python = Join-Path $App 'runtime\python\tools\python.exe'
$ApiXml = Join-Path $App 'runtime\services\djp-vms-api.xml'
$Loop = '--loop asyncio:SelectorEventLoop'

function Say([string]$m) { Write-Host "==> $m" -ForegroundColor Cyan }
function Fail([string]$m) { Write-Host "ERROR: $m" -ForegroundColor Red; exit 1 }

function Wait-Api([int]$Seconds = 120) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ($true) {
        try { return (Invoke-RestMethod 'http://127.0.0.1:8000/api/version' -TimeoutSec 3) } catch { }
        if ((Get-Date) -gt $deadline) { throw "The API does not answer within $Seconds s; see logs\djp-vms-api.err.log" }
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

# The backend reads .env from the program folder; PYTHONPATH picks which code (old or new) runs.
function Py([string]$backend) {
    $env:PYTHONPATH = $backend
    $ErrorActionPreference = 'Continue'
    try { & $Python @args; if ($LASTEXITCODE) { throw "python failed ($LASTEXITCODE)" } }
    finally { Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue }
}

$p = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { Fail 'Run apply-update.cmd (it asks for Administrator rights).' }
Set-Location $App -ErrorAction SilentlyContinue
if ((Get-Location).Path -ne $App) { Fail "Program folder not found: $App" }
New-Item -ItemType Directory -Force (Join-Path $App 'logs') | Out-Null
Start-Transcript (Join-Path $App "logs\update-2026-12-31-$(Get-Date -Format yyyyMMdd-HHmmss).log") | Out-Null

# --- 1. Preflight: nothing is changed before all of this passes ------------------------------------------------
Say 'Checking the update files'
$sums = Join-Path $Artifact 'SHA256SUMS'
foreach ($line in Get-Content $sums) {
    if (-not $line.Trim()) { continue }
    if ($line -notmatch '^([0-9a-fA-F]{64})\s+\*?(.+)$') { Fail "Bad SHA256SUMS line: $line" }
    $full = Join-Path $Artifact (($Matches[2].Trim() -replace '^\./', '') -replace '/', '\')
    if (-not (Test-Path $full -PathType Leaf)) { Fail "Missing update file: $full" }
    if ((Get-FileHash $full -Algorithm SHA256).Hash -ne $Matches[1].ToUpper()) { Fail "Damaged update file (checksum): $full" }
}
$manifest = @{}
foreach ($line in Get-Content (Join-Path $Artifact 'manifest.txt')) { if ($line -match '^([^=]+)=(.*)$') { $manifest[$Matches[1]] = $Matches[2] } }
$head = $manifest['alembic_head']
Say "Update 2026-12-31: version $($manifest['version']), commit $($manifest['commit']), schema $From -> $head"

foreach ($f in '.env', 'backend', 'web', 'vms.ps1', $Python, $ApiXml) { if (-not (Test-Path $f)) { Fail "Not found: $f (is this the DJP VMS program folder?)" } }
foreach ($s in $DbSvc, $ApiSvc, $WebSvc) { if (-not (Get-Service $s -ErrorAction SilentlyContinue)) { Fail "Windows service $s not found" } }
try { $before = Invoke-RestMethod 'http://127.0.0.1:8000/api/version' -TimeoutSec 5 }
catch { Fail 'The API does not answer. Start it (.\vms.ps1 start), check it works, then run this again.' }
$legacyDir = Join-Path $Artifact 'legacy'
$legacyMark = Join-Path $App 'legacy-imported-2026-12-31.txt'
$hasLegacy = Test-Path (Join-Path $legacyDir 'legacy.dump')
# Already updated: only the old-data step may still be due (a first run that stopped there). Once it has run, never
# again: a second run would clear what the new server registered since.
$onlyLegacy = $before.schema_revision -eq $head
if ($onlyLegacy -and (-not $hasLegacy -or (Test-Path $legacyMark))) {
    if (Test-Path $legacyMark) { Fail "Already updated (schema $head) and the old data was imported: $(Get-Content $legacyMark -TotalCount 1). Nothing to do." }
    Fail "Already updated (schema $head)."
}
if ($onlyLegacy) {
    Say "Already updated (schema $head): only the old VMS data is still to import"
    Copy-Item (Join-Path $Artifact 'vms.ps1') vms.ps1 -Force   # this update's vms.ps1 (its backup fix), same version
}
elseif ($before.schema_revision -ne $From) { Fail "Schema is '$($before.schema_revision)', this update needs '$From' (the visitor_code update). Nothing was changed." }
Say "Server OK: version $($before.version), schema $($before.schema_revision)"

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$after = $before
$kvText = 'none'
if (-not $onlyLegacy) {
$rollback = Join-Path $App "update-backups\$stamp-2026-12-31"
New-Item -ItemType Directory -Force $rollback | Out-Null
Copy-Item .env (Join-Path $rollback '.env') -Force

# --- 2. Kartu Visitor: the new version reads it from .env only -----------------------------------------------
Say 'Kartu Visitor settings'
# PowerShell 5 turns a native program's stderr into errors that 'Stop' would throw on: read both as text.
$ErrorActionPreference = 'Continue'
$env:PYTHONPATH = Join-Path $App 'backend'
$kvText = (& $Python (Join-Path $PSScriptRoot 'copy_building_settings.py') 2>&1 | Out-String).Trim()
$kvCode = $LASTEXITCODE
Remove-Item Env:PYTHONPATH
$ErrorActionPreference = 'Stop'
if ($kvCode -or $kvText -notmatch '^(env|none|copied)$') {
    Copy-Item (Join-Path $rollback '.env') .env -Force
    Fail "Kartu Visitor settings could not be copied into .env: $kvText. Nothing was changed."
}
switch ($kvText) {
    'env' { Write-Host '  already in .env: unchanged' }
    'none' { Write-Host '  no connection saved (Kartu Visitor off): unchanged' }
    'copied' {
        # Same lock as vms.ps1 building-setup puts on the key folder: Administrators, SYSTEM and this user.
        if (Test-Path building-keys) { & icacls building-keys /inheritance:r /grant:r '*S-1-5-32-544:(OI)(CI)F' '*S-1-5-18:(OI)(CI)F' "*$([Security.Principal.WindowsIdentity]::GetCurrent().User.Value):(OI)(CI)F" | Out-Null }
        Write-Host '  copied from the old admin page into .env (previous .env kept in the rollback folder)' -ForegroundColor Yellow
    }
}

# --- 3. Full backup (database, media, CA) with the current version ---------------------------------------------
Say 'Full backup before the update'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $App 'vms.ps1') backup
if ($LASTEXITCODE) { Copy-Item (Join-Path $rollback '.env') .env -Force; Fail 'The backup failed; nothing else was changed (.env restored).' }

# --- 4. Replace the program files ------------------------------------------------------------------------------
Say 'Stopping web and API (the database stays up)'
Stop-AppServices
$migrated = $false
try {
    foreach ($d in 'backend', 'web') { Copy-Item $d (Join-Path $rollback $d) -Recurse -Force }
    Copy-Item vms.ps1, $ApiXml $rollback -Force
    Write-Host "  rollback copy: $rollback"
    foreach ($d in 'backend', 'web') { Remove-Item $d -Recurse -Force; Copy-Item (Join-Path $Artifact $d) $d -Recurse -Force }
    Copy-Item (Join-Path $Artifact 'vms.ps1') vms.ps1 -Force

    # psycopg's async connection (admin live updates) refuses the loop uvicorn picks on Windows.
    $xml = Get-Content $ApiXml -Raw
    if ($xml -notmatch [regex]::Escape($Loop)) {
        $xml = $xml.Replace('app.main:create_app --factory', "app.main:create_app --factory $Loop")
        if ($xml -notmatch [regex]::Escape($Loop)) { throw "Could not add $Loop to $ApiXml" }
        Set-Content $ApiXml $xml -Encoding UTF8
        Write-Host "  API service: $Loop added"
    }

    Say 'Starting (the schema goes to the new version)'
    $migrated = $true
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $App 'vms.ps1') start
    if ($LASTEXITCODE) { throw 'vms.ps1 start failed' }
    $after = Wait-Api
    if ($after.schema_revision -ne $head) { throw "API runs schema '$($after.schema_revision)', expected '$head'" }
} catch {
    $err = $_.Exception.Message
    Write-Host "Update failed: $err. Putting the previous version back..." -ForegroundColor Yellow
    try {
        Stop-AppServices
        if ($migrated) {
            Start-Service $DbSvc
            Py (Join-Path $App 'backend') -c "from alembic import command; from app.core.schema_guard import alembic_config; command.downgrade(alembic_config(), '$From')"
        }
        foreach ($d in 'backend', 'web') { Remove-Item $d -Recurse -Force -ErrorAction SilentlyContinue; Copy-Item (Join-Path $rollback $d) $d -Recurse -Force }
        Copy-Item (Join-Path $rollback 'vms.ps1') vms.ps1 -Force
        Copy-Item (Join-Path $rollback 'djp-vms-api.xml') $ApiXml -Force
        # .env stays: Kartu Visitor copied into it works for the old version too, and the downgrade empties the page.
        Start-Service $ApiSvc; $v = Wait-Api; Start-Service $WebSvc
        Write-Host "Rolled back: version $($v.version), schema $($v.schema_revision). Nothing of the update is left." -ForegroundColor Yellow
    } catch {
        Write-Host "Rollback failed too: $($_.Exception.Message)" -ForegroundColor Red
        Write-Host "Files: $rollback. Database: the backup made in step 3 (.\vms.ps1 restore <folder>)." -ForegroundColor Red
    }
    Stop-Transcript | Out-Null
    exit 1
}

# --- 5. API watchdog task (restarts the API when /api/version stops answering) --------------------------------
Say 'Registering the API watchdog task'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $App 'vms.ps1') watchdog-task
if ($LASTEXITCODE) { Write-Host 'WARNING: the watchdog task was not registered; run .\vms.ps1 watchdog-task' -ForegroundColor Yellow }
}  # end of the program update (skipped when only the old data was still to import)

# --- 6. Old VMS data: only when the update carries artifact\legacy (build.sh --legacy) ------------------------
if ($hasLegacy) {
    Write-Host ''
    Say 'Old VMS data: backup of the server as it is now (new version, test data)'
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $App 'vms.ps1') backup
    if ($LASTEXITCODE) { Fail 'The backup failed: the old data was NOT imported. The update itself is applied and running.' }

    $envLines = Get-Content .env
    function DotEnv([string]$key, [string]$default) {
        $line = $envLines | Where-Object { $_ -match "^\s*$key\s*=" } | Select-Object -Last 1
        if ($line) { $v = ($line -split '=', 2)[1].Trim().Trim('"'); if ($v) { return $v } }
        return $default
    }
    $pgBin = Join-Path $App 'runtime\pg\pgsql\bin'
    $pgArgs = @('-h', '127.0.0.1', '-p', (DotEnv 'VMS_DB_PORT' '5432'), '-U', 'vms', '-d', 'vms')
    function PgTool([string]$tool) {
        $ErrorActionPreference = 'Continue'   # PowerShell 5 turns native stderr into errors; the exit code decides
        $env:PGPASSWORD = DotEnv 'VMS_DB_MIGRATION_PASSWORD' ''
        try { & (Join-Path $pgBin "$tool.exe") @pgArgs @args; if ($LASTEXITCODE) { throw "$tool failed ($LASTEXITCODE)" } }
        finally { Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue }
    }

    $reportDir = Join-Path $App "logs\legacy-import-$stamp"
    Say 'Old VMS data: stopping web and API (no visits during the import)'
    Stop-AppServices
    $imported = $false
    try {
        PgTool psql -q -v ON_ERROR_STOP=1 -c 'DROP SCHEMA IF EXISTS legacy CASCADE'
        Say 'Old VMS data: loading the old tables'
        PgTool pg_restore --no-owner --exit-on-error (Join-Path $legacyDir 'legacy.dump')
        # One transaction: test data cleared and old data imported together, or nothing changes.
        Say 'Old VMS data: clearing the test data and importing (one transaction, about a minute)'
        Py (Join-Path $App 'backend') -m app.legacy.cli --source-schema legacy --media (Join-Path $legacyDir 'images\visitor') `
            --clear-transactions --report-dir $reportDir
        $imported = $true
    } catch {
        Write-Host "Old VMS data NOT imported: $($_.Exception.Message)" -ForegroundColor Red
        Write-Host '  The import is all or nothing: the server keeps its data as it was. The update itself is applied.' -ForegroundColor Red
    } finally {
        try { PgTool psql -q -c 'DROP SCHEMA IF EXISTS legacy CASCADE' } catch { Write-Host "  (could not drop schema legacy: $_)" -ForegroundColor Yellow }
        Say 'Starting web and API'
        Start-Service $ApiSvc; $after = Wait-Api; Start-Service $WebSvc
    }
    if (-not $imported) { Write-Host '  Fix the cause, then run apply-update.cmd again: it does only this step.' -ForegroundColor Red; Stop-Transcript | Out-Null; exit 1 }
    Set-Content $legacyMark "imported $(Get-Date -Format 'yyyy-MM-dd HH:mm') from $((Get-Content (Join-Path $legacyDir 'collected-manifest.txt') -TotalCount 1 -ErrorAction SilentlyContinue))" -Encoding ASCII
    Get-Content (Join-Path $reportDir 'summary.md') | ForEach-Object { Write-Host "  $_" }
    Write-Host "  Row by row (ids only): $reportDir\rows.csv"
}

# --- 7. Check ------------------------------------------------------------------------------------------------
if ($kvText -ne 'none') { Say 'Checking Kartu Visitor'; powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $App 'vms.ps1') check-building }
Write-Host ''
Write-Host "Update applied: version $($after.version), schema $($after.schema_revision)." -ForegroundColor Green
if (-not $onlyLegacy) { Write-Host "  Rollback copy: $rollback" }
Write-Host '  Next: open the kiosk and the admin once (see DEPLOY-PLAN.txt, step 4).'
Stop-Transcript | Out-Null
