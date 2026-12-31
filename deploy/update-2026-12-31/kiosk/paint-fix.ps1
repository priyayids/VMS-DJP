<#
.SYNOPSIS
  Finds and stops whatever opens Paint when a card goes into the D600. Run on the kiosk PC as Administrator.

.DESCRIPTION
  diagnose (default)  Lists the scanner's Windows events, the programs registered for them, the WIA service,
                      Plustek/DocAction autostarts and AutoPlay, then watches for Paint while you scan a card and
                      logs which program started it. Changes nothing. Log: paint-<PC>-<time>.txt next to this script.
  fix                 Backs up, then: every scanner event of the imaging devices set to "Take no action", Paint
                      removed from the programs registered for scanner events, AutoPlay off. In replay mode only,
                      DocAction/Plustek autostarts are moved away. Scan again: if Paint still opens, run
                      fix -DisableWia (replay mode only: stops and disables the WIA service; the agent does not use
                      it in that mode).
  undo                Puts back the state before the first fix (its backup in C:\VMS\paint-fix-backup).

.EXAMPLE
  .\paint-fix.ps1                 diagnose, watches 120 s
  .\paint-fix.ps1 fix
  .\paint-fix.ps1 fix -DisableWia
  .\paint-fix.ps1 undo
#>
param(
    [ValidateSet('diagnose', 'fix', 'undo')][string]$Mode = 'diagnose',
    [switch]$DisableWia,
    [int]$WatchSeconds = 120
)
$ErrorActionPreference = 'Stop'
$ImagingClass = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\{6BDD1FC6-810F-11D0-BEC7-08002BE2092F}'
$StiApps = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\StillImage\Registered Applications'
$AutoPlayPolicy = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\Explorer'
$RunKeys = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Run', 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Run'
$StartupDir = Join-Path $env:ProgramData 'Microsoft\Windows\Start Menu\Programs\StartUp'
$BackupRoot = 'C:\VMS\paint-fix-backup'
$Conf = Join-Path $env:ProgramData 'DJP-VMS\kiosk.json'
$Log = Join-Path $PSScriptRoot "paint-$env:COMPUTERNAME-$(Get-Date -Format yyyyMMdd-HHmmss).txt"

function Out([string]$m, [string]$color = '') {
    if ($color) { Write-Host $m -ForegroundColor $color } else { Write-Host $m }
    try { Add-Content -Path $Log -Value $m -Encoding ASCII } catch { }
}

if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole('Administrators')) {
    throw 'Run paint-fix.cmd (it asks for Administrator rights).'
}
$scanMode = 'replay'   # the agent's default when kiosk.json has none
if (Test-Path $Conf) { $m = (Get-Content $Conf -Raw | ConvertFrom-Json).scanner_mode; if ($m) { $scanMode = $m } }

function Get-ImagingDevices {
    if (-not (Test-Path $ImagingClass)) { return @() }
    Get-ChildItem $ImagingClass -ErrorAction SilentlyContinue | Where-Object { $_.PSChildName -match '^\d{4}$' } | ForEach-Object {
        $p = Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue
        [pscustomobject]@{ Key = $_.PSPath; Name = "$($p.FriendlyName)$(if (-not $p.FriendlyName) { $p.DriverDesc })" }
    }
}

function Get-DeviceEvents($dev) {
    $ev = Join-Path $dev.Key 'Events'
    if (-not (Test-Path $ev)) { return @() }
    Get-ChildItem $ev -ErrorAction SilentlyContinue | ForEach-Object {
        $p = Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue
        [pscustomobject]@{ Key = $_.PSPath; Event = $_.PSChildName; Desc = $p.'(default)'; Launch = $p.LaunchApplications }
    }
}

function Get-PlustekAutostarts {
    foreach ($k in $RunKeys) {
        if (-not (Test-Path $k)) { continue }
        $p = Get-ItemProperty $k
        foreach ($n in $p.PSObject.Properties | Where-Object { $_.Name -notlike 'PS*' }) {
            if ("$($n.Name) $($n.Value)" -match 'plustek|docaction|scanbutton|button manager') {
                [pscustomobject]@{ Where = $k; Name = $n.Name; Value = "$($n.Value)" }
            }
        }
    }
    if (Test-Path $StartupDir) {
        Get-ChildItem $StartupDir -File | Where-Object { $_.Name -match 'plustek|docaction|scan' } |
            ForEach-Object { [pscustomobject]@{ Where = $StartupDir; Name = $_.Name; Value = $_.FullName } }
    }
}

function Show-State {
    Out "Kiosk scanner mode: $scanMode (kiosk.json)"
    $wia = Get-Service stisvc -ErrorAction SilentlyContinue
    Out "WIA service (stisvc): $(if ($wia) { "$($wia.Status), start $($wia.StartType)" } else { 'not installed' })"
    Out 'Imaging devices and their scanner events (Launch empty = Take no action):'
    $devs = @(Get-ImagingDevices)
    if (-not $devs) { Out '  none listed' }
    foreach ($d in $devs) {
        Out "  [$($d.Name)]"
        foreach ($e in Get-DeviceEvents $d) { Out "    $($e.Event)  $($e.Desc)  Launch='$($e.Launch)'" }
    }
    Out 'Programs registered for scanner events:'
    if (Test-Path $StiApps) {
        (Get-ItemProperty $StiApps).PSObject.Properties | Where-Object { $_.Name -notlike 'PS*' } | ForEach-Object { Out "  $($_.Name) = $($_.Value)" }
    } else { Out '  none' }
    Out 'Plustek / DocAction autostarts:'
    $auto = @(Get-PlustekAutostarts)
    if ($auto) { $auto | ForEach-Object { Out "  $($_.Name) = $($_.Value)  ($($_.Where))" } } else { Out '  none' }
    Out "Running: $(@(Get-Process | Where-Object { $_.Name -match 'plustek|docaction|mspaint' } | ForEach-Object Name) -join ', ')"
    $ap = (Get-ItemProperty $AutoPlayPolicy -ErrorAction SilentlyContinue).NoDriveTypeAutoRun
    Out "AutoPlay policy NoDriveTypeAutoRun: $(if ($null -ne $ap) { '0x{0:X}' -f $ap } else { 'not set' })"
}

if ($Mode -eq 'diagnose') {
    Out "Paint diagnose on $env:COMPUTERNAME, $(Get-Date)" Cyan
    Show-State
    Out ''
    Out "Now put a card in the scanner (kiosk on the scan step, or just insert it). Watching $WatchSeconds s for Paint..." Cyan
    $seen = @{}
    Get-Process mspaint -ErrorAction SilentlyContinue | ForEach-Object { $seen[$_.Id] = $true }
    $end = (Get-Date).AddSeconds($WatchSeconds)
    while ((Get-Date) -lt $end) {
        foreach ($p in @(Get-CimInstance Win32_Process -Filter "Name='mspaint.exe'")) {
            if ($seen[[int]$p.ProcessId]) { continue }
            $seen[[int]$p.ProcessId] = $true
            $parent = Get-CimInstance Win32_Process -Filter "ProcessId=$($p.ParentProcessId)" -ErrorAction SilentlyContinue
            Out "PAINT STARTED $(Get-Date -Format HH:mm:ss): $($p.CommandLine)" Yellow
            if ($parent) {
                Out "  started by: $($parent.Name) (pid $($parent.ProcessId)) $($parent.CommandLine)" Yellow
                $svc = @(Get-CimInstance Win32_Service -Filter "ProcessId=$($parent.ProcessId)" -ErrorAction SilentlyContinue | ForEach-Object Name)
                if ($svc) { Out "  services in that process: $($svc -join ', ')" Yellow }
                $cause = $(if ($svc -contains 'stisvc') { 'a scanner event through WIA: run fix (then fix -DisableWia if it still opens)' }
                    elseif ($parent.Name -match 'plustek|docaction') { 'the Plustek button utility: run fix (moves its autostart in replay mode)' }
                    elseif ($parent.Name -eq 'explorer.exe') { 'Explorer / AutoPlay: run fix (turns AutoPlay off)' }
                    else { 'unknown: send this log' })
                Out "  => cause: $cause" Green
            } else { Out "  started by: pid $($p.ParentProcessId), already gone" Yellow }
        }
        Start-Sleep -Milliseconds 300
    }
    Out "Done. Log: $Log" Cyan
    exit 0
}

if ($Mode -eq 'fix') {
    $bk = Join-Path $BackupRoot (Get-Date -Format yyyyMMdd-HHmmss)
    New-Item -ItemType Directory -Force $bk | Out-Null
    Out "Paint fix on $env:COMPUTERNAME, $(Get-Date). Backup: $bk" Cyan
    foreach ($k in @{ imaging = $ImagingClass; stiapps = $StiApps; policy = $AutoPlayPolicy; run = $RunKeys[0]; run32 = $RunKeys[1] }.GetEnumerator()) {
        if (-not (Test-Path $k.Value)) { continue }
        cmd.exe /c "reg export `"$($k.Value -replace '^HKLM:\\', 'HKLM\')`" `"$(Join-Path $bk "$($k.Key).reg")`" /y >nul 2>&1"
        if ($LASTEXITCODE) { throw "Backup of $($k.Value) failed (reg $LASTEXITCODE): nothing was changed." }
    }
    $wia = Get-Service stisvc -ErrorAction SilentlyContinue
    if ($wia) { "$($wia.StartType)" | Set-Content (Join-Path $bk 'stisvc-start.txt') }

    foreach ($d in Get-ImagingDevices) {
        foreach ($e in Get-DeviceEvents $d) {
            if ($e.Launch) { Set-ItemProperty $e.Key -Name LaunchApplications -Value ''; Out "  [$($d.Name)] $($e.Event): no action (was '$($e.Launch)')" }
        }
    }
    if (Test-Path $StiApps) {
        (Get-ItemProperty $StiApps).PSObject.Properties | Where-Object { $_.Name -notlike 'PS*' -and "$($_.Name) $($_.Value)" -match 'paint' } |
            ForEach-Object { Remove-ItemProperty $StiApps -Name $_.Name; Out "  removed from scanner event programs: $($_.Name)" }
    }
    New-Item -Path $AutoPlayPolicy -Force | Out-Null
    Set-ItemProperty $AutoPlayPolicy -Name NoDriveTypeAutoRun -Value 0xFF -Type DWord
    Out '  AutoPlay off (all drive types)'

    if ($scanMode -eq 'replay') {
        $moved = Join-Path $bk 'startup'
        foreach ($a in Get-PlustekAutostarts) {
            if ($a.Where -eq $StartupDir) { New-Item -ItemType Directory -Force $moved | Out-Null; Move-Item $a.Value $moved; Out "  startup shortcut moved: $($a.Name)" }
            else { Remove-ItemProperty $a.Where -Name $a.Name; Out "  autostart removed: $($a.Name) (in run.reg / run32.reg)" }
        }
        Get-Process | Where-Object { $_.Name -match 'docaction|plustek' } | ForEach-Object { Stop-Process -Id $_.Id -Force; Out "  stopped $($_.Name)" }
        if ($DisableWia -and $wia) {
            Stop-Service stisvc -Force; Set-Service stisvc -StartupType Disabled
            Out '  WIA service stopped and disabled'
        }
    } else {
        Out "  scanner mode '$scanMode' uses DocAction and WIA: autostarts and the WIA service left as they are" Yellow
        if ($DisableWia) { Out '  -DisableWia ignored in this mode' Yellow }
    }
    Out 'Done. Scan a card: if Paint still opens, run diagnose again and keep the log.' Green
    exit 0
}

# undo: the oldest backup is the state before the first fix (fix, then fix -DisableWia, makes two)
$bk = Get-ChildItem $BackupRoot -Directory -ErrorAction SilentlyContinue | Sort-Object Name | Select-Object -First 1
if (-not $bk) { throw "No backup in ${BackupRoot}: nothing to undo." }
Out "Paint fix undo from $($bk.FullName)" Cyan
# reg.exe reports even success on stderr, which PowerShell 5 turns into an error: run it through cmd, check the code.
foreach ($f in Get-ChildItem $bk.FullName -Filter *.reg) {
    cmd.exe /c "reg import `"$($f.FullName)`" >nul 2>&1"
    if ($LASTEXITCODE) { Out "  FAILED to restore $($f.Name) (reg $LASTEXITCODE)" Red } else { Out "  restored $($f.Name)" }
}
# reg import adds back but does not delete what fix added: the AutoPlay value goes unless the backup had it
if (-not (Select-String -Path (Join-Path $bk.FullName 'policy.reg') -Pattern 'NoDriveTypeAutoRun' -Quiet -ErrorAction SilentlyContinue)) {
    Remove-ItemProperty $AutoPlayPolicy -Name NoDriveTypeAutoRun -ErrorAction SilentlyContinue
}
$start = Join-Path $bk.FullName 'stisvc-start.txt'
if (Test-Path $start) { Set-Service stisvc -StartupType (Get-Content $start).Trim(); Start-Service stisvc -ErrorAction SilentlyContinue; Out '  WIA service start type restored' }
$moved = Join-Path $bk.FullName 'startup'
if (Test-Path $moved) { Get-ChildItem $moved | Move-Item -Destination $StartupDir; Out '  startup shortcuts moved back' }
Rename-Item $BackupRoot "$(Split-Path $BackupRoot -Leaf)-undone-$(Get-Date -Format yyyyMMdd-HHmmss)"   # the next fix starts a fresh set
Out 'Undone. Sign the kiosk user out and in to start the Plustek utility again.' Green
