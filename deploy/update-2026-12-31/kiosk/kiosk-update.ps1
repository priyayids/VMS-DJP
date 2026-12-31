<#
.SYNOPSIS
  2026-12-31 kiosk update: replaces the scanner agent's code in C:\VMS\agent and restarts it.

.DESCRIPTION
  The kiosk screens come from the server, so they change with the server update; only the agent runs here. Copies
  agent\ over C:\VMS\agent (nothing deleted, .venv kept: no new packages), restarts the agent task, checks
  http://127.0.0.1:8765/status. Keeps kiosk.json (server, token, scanner mode), browser policies, CA and hosts.
  Moving the kiosk to the name vms-djp is a separate step: set-hostname.ps1 (see DEPLOY-PLAN.txt).
#>
$ErrorActionPreference = 'Stop'
$Agent = 'C:\VMS\agent'
$Task = 'DJP VMS - Scanner agent'
function Say([string]$m) { Write-Host "==> $m" -ForegroundColor Cyan }

if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole('Administrators')) {
    throw 'Run kiosk-update.cmd (it asks for Administrator rights).'
}
if (-not (Test-Path "$Agent\.venv\Scripts\pythonw.exe")) { throw "No agent in ${Agent}: install the kiosk first (install.cmd)." }
if (-not (Get-ScheduledTask -TaskName $Task -ErrorAction SilentlyContinue)) { throw "Task '$Task' not found: install the kiosk first." }

$backup = "C:\VMS\agent-backup-$(Get-Date -Format yyyyMMdd-HHmmss)"
Say 'Stopping the scanner agent'
Stop-ScheduledTask -TaskName $Task -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' or Name='python.exe'" |
    Where-Object { $_.CommandLine -like '*start_agent.pyw*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 2

& robocopy $Agent $backup /E /XD .venv __pycache__ /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { throw "Backing up $Agent failed (robocopy $LASTEXITCODE); nothing was changed." }
& robocopy (Join-Path $PSScriptRoot 'agent') $Agent /E /XD __pycache__ /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { throw "Copying the agent failed (robocopy $LASTEXITCODE). Old code: $backup" }
Say "Agent code updated (old code kept in $backup)"

Start-ScheduledTask -TaskName $Task
Start-Sleep -Seconds 5
try {
    $s = Invoke-RestMethod 'http://127.0.0.1:8765/status' -TimeoutSec 5
    Say "Scanner agent: $($s.state), mode $($s.mode), version $($s.version)"
} catch {
    Write-Host 'The scanner agent does not answer yet. It runs as the kiosk user: sign that user in (or restart),' -ForegroundColor Yellow
    Write-Host 'then open http://127.0.0.1:8765/status. Log: C:\ProgramData\DJP-VMS\agent.log' -ForegroundColor Yellow
}
