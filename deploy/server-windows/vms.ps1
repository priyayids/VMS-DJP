<#
.SYNOPSIS
  DJP VMS server control (Windows Server + Docker with Linux containers).

.DESCRIPTION
  install    First install or update: .env with generated secrets, build, start, admin user, kiosk token,
             scheduled tasks (start at boot, monthly backup). Safe to run again.
  start      Start the stack (waits for Docker).
  stop       Stop the stack. Data is kept.
  restart    Stop, then start.
  status     Containers, API version, scheduled tasks, last backups.
  logs       Follow logs. Optional service name: api, web, db.
  backup     Back up the database, media files and the local CA now.
             With -IfDue (used by the daily task) it only runs when this month has no monthly backup yet.
  restore    Restore a backup folder: .\vms.ps1 restore C:\VMS-Backups\2026-11-01_0200_monthly
  add-kiosk  Create a kiosk token: .\vms.ps1 add-kiosk "Kiosk Lobi 2"
  uninstall  Remove the scheduled tasks and stop the stack. Data volumes and backups stay.

.EXAMPLE
  .\vms.ps1 install
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet('install', 'start', 'stop', 'restart', 'status', 'logs', 'backup', 'restore', 'add-kiosk', 'uninstall', 'help')]
    [string]$Command = 'help',
    [Parameter(Position = 1)][string]$Arg,
    [switch]$IfDue
)

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$env:COMPOSE_PROJECT_NAME = 'djp-vms'
$TaskStart = 'DJP VMS - Start at boot'
$TaskBackup = 'DJP VMS - Monthly backup'
$LogDir = Join-Path $PSScriptRoot 'logs'

function Say([string]$m) { Write-Host "==> $m" -ForegroundColor Cyan; Log $m }
function Warn([string]$m) { Write-Host "WARNING: $m" -ForegroundColor Yellow; Log "WARNING: $m" }
function Fail([string]$m) { Write-Host "ERROR: $m" -ForegroundColor Red; Log "ERROR: $m"; exit 1 }
function Log([string]$m) {
    New-Item -ItemType Directory -Force $LogDir | Out-Null
    Add-Content -Encoding UTF8 (Join-Path $LogDir 'vms.log') "$(Get-Date -Format s) [$Command] $m"
}

# docker compose with an exit-code check (PowerShell does not stop on native command failures).
function Dc {
    & docker compose @args
    if ($LASTEXITCODE -ne 0) { throw "docker compose $($args -join ' ') failed (exit $LASTEXITCODE)" }
}

# Binary-safe redirection goes through cmd.exe: PowerShell 5 re-encodes native output piped to a file.
function Cmd([string]$line) {
    cmd.exe /c $line
    if ($LASTEXITCODE -ne 0) { throw "failed (exit $LASTEXITCODE): $line" }
}

function EnvValue([string]$key, [string]$default = '') {
    if (Test-Path .env) {
        $line = Get-Content .env | Where-Object { $_ -match "^\s*$key\s*=" } | Select-Object -Last 1
        if ($line) { $v = ($line -split '=', 2)[1].Trim().Trim('"'); if ($v) { return $v } }
    }
    return $default
}

function Assert-Admin {
    $p = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    if (-not $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        Fail 'Run this as Administrator (right-click install.cmd > Run as administrator).'
    }
}

function Wait-Docker([int]$Seconds = 300) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    $launched = $false
    while ($true) {
        cmd.exe /c 'docker info >nul 2>&1'
        if ($LASTEXITCODE -eq 0) { return }
        $desktop = Join-Path $env:ProgramFiles 'Docker\Docker\Docker Desktop.exe'
        if (-not $launched -and (Test-Path $desktop)) { Say 'Starting Docker Desktop'; Start-Process $desktop; $launched = $true }
        if ((Get-Date) -gt $deadline) { Fail "Docker is not running after $Seconds s. Start Docker and try again." }
        Start-Sleep -Seconds 5
    }
}

function New-Secret {
    $b = New-Object byte[] 32
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b)
    return -join ($b | ForEach-Object { $_.ToString('x2') })
}

function Read-Password([string]$prompt) {
    while ($true) {
        $a = Read-Host "$prompt (min 10 characters)" -AsSecureString
        $b = Read-Host 'Repeat password' -AsSecureString
        $pa = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($a))
        $pb = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($b))
        if ($pa -ne $pb) { Warn 'Passwords differ, try again.'; continue }
        if ($pa.Length -lt 10) { Warn 'Too short, try again.'; continue }
        return $pa
    }
}

# Secrets and backups hold personal data: only Administrators, SYSTEM and the named accounts may read them. The
# current user is always included: under UAC an unelevated window (start.cmd) does not count as Administrators.
function Lock-Path([string]$path, [string[]]$users = @()) {
    $inherit = $(if (Test-Path $path -PathType Container) { '(OI)(CI)' } else { '' })
    $grants = @("*S-1-5-32-544:${inherit}F", "*S-1-5-18:${inherit}F", "$env:USERDOMAIN\$($env:USERNAME):${inherit}F")
    $grants += $users | Where-Object { $_ } | ForEach-Object { "${_}:${inherit}F" }
    & icacls $path /inheritance:r /grant:r @grants | Out-Null
    if ($LASTEXITCODE -ne 0) { Warn "could not restrict access to $path" }
}

function Default-IP {
    $ip = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $_.IPAddress -notmatch '^(127\.|169\.254\.)' -and $_.InterfaceAlias -notmatch 'vEthernet|WSL|Loopback|docker' } |
        Select-Object -First 1
    if ($ip) { return $ip.IPAddress } else { return 'localhost' }
}

function New-EnvFile {
    $ip = Default-IP
    Write-Host ''
    Write-Host 'Server address: every name or IP that kiosks and desk PCs type to reach this server, comma separated.'
    Write-Host 'The HTTPS certificate covers exactly these names. Example: vms.djp.local, 10.10.1.20'
    $site = Read-Host "Server address [$ip]"
    if (-not $site) { $site = $ip }
    $backup = Read-Host 'Backup folder [C:\VMS-Backups]'
    if (-not $backup) { $backup = 'C:\VMS-Backups' }
    $names = @($site.Split(',') | ForEach-Object { $_.Trim() } | Where-Object { $_ })
    $ips = @($names | Where-Object { $_ -match '^\d+(\.\d+){3}$' })
    $sni = $(if ($ips.Count) { $ips[0] } else { $names[0] })
    $version = (Get-Content (Join-Path $PSScriptRoot '..\..\VERSION') -ErrorAction SilentlyContinue | Select-Object -First 1)
    $values = @{
        VMS_VERSION = $(if ($version) { $version.Trim() } else { '0.3.0' })
        VMS_SITE_ADDRESS = $site
        VMS_DEFAULT_SNI = $sni
        VMS_JWT_SECRET = New-Secret
        POSTGRES_PASSWORD = New-Secret
        VMS_APP_DB_PASSWORD = New-Secret
        BACKUP_DIR = $backup
    }
    $lines = Get-Content .env.example | ForEach-Object {
        $line = $_
        foreach ($k in $values.Keys) { if ($line -match "^$k=") { $line = "$k=$($values[$k])" } }
        $line
    }
    Set-Content -Path .env -Value $lines -Encoding ASCII
    Lock-Path .env
    Say '.env created with new secrets'
}

function Get-CaRoot {
    $out = Join-Path $PSScriptRoot 'vms-root.crt'
    for ($i = 0; $i -lt 30; $i++) {
        cmd.exe /c 'docker compose cp web:/data/caddy/pki/authorities/local/root.crt vms-root.crt >nul 2>&1'
        if ($LASTEXITCODE -eq 0) {
            $cert = New-Object Security.Cryptography.X509Certificates.X509Certificate2($out)
            $hash = [Security.Cryptography.SHA256]::Create().ComputeHash($cert.RawData)
            return [pscustomobject]@{ Path = $out; Sha256 = [BitConverter]::ToString($hash).Replace('-', '') }
        }
        Start-Sleep -Seconds 2
    }
    return $null
}

function Admin-Exists([string]$username) {
    $n = & docker compose exec -T db psql -U vms -d vms -Atc "select count(*) from app_user where username = '$username'"
    return ($LASTEXITCODE -eq 0 -and "$n".Trim() -ne '0')
}

function New-KioskToken([string]$name) {
    $out = & docker compose exec -T api vms-admin create-kiosk --name $name
    if ($LASTEXITCODE -ne 0) { throw 'create-kiosk failed' }
    $token = ([regex]::Match("$out", 'kiosk_[A-Za-z0-9_-]+')).Value
    Write-Host ''
    Write-Host "Kiosk token for '$name' (shown once; the kiosk installer asks for it):" -ForegroundColor Green
    Write-Host "  $token" -ForegroundColor White
    Log "kiosk token created for '$name'"
}

function Register-Tasks {
    $script = Join-Path $PSScriptRoot 'vms.ps1'
    $taskLog = Join-Path $LogDir 'task.log'
    function Action([string]$a) {
        New-ScheduledTaskAction -Execute 'cmd.exe' -WorkingDirectory $PSScriptRoot `
            -Argument "/c powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$script`" $a >> `"$taskLog`" 2>&1"
    }
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -ExecutionTimeLimit (New-TimeSpan -Hours 3) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 10)
    # Task Scheduler cmdlets have no monthly trigger: run daily, and `backup -IfDue` acts once per month. This also
    # catches up when the server was off on the 1st.
    $daily = New-ScheduledTaskTrigger -Daily -At '02:00'
    $me = "$env:USERDOMAIN\$env:USERNAME"
    Write-Host ''
    if (Test-Path (Join-Path $env:ProgramFiles 'Docker\Docker\Docker Desktop.exe')) {
        # Docker Desktop only runs inside a logged-on session, so the tasks run in that session (at logon), not at boot.
        Write-Host "Docker Desktop runs only while $me is logged on: enable Windows auto-logon for this account." -ForegroundColor Yellow
        $principal = New-ScheduledTaskPrincipal -UserId $me -LogonType Interactive -RunLevel Highest
        $start = New-ScheduledTaskTrigger -AtLogOn -User $me
        $start.Delay = 'PT1M'
        Register-ScheduledTask -TaskName $TaskStart -Action (Action 'start') -Trigger $start -Settings $settings `
            -Principal $principal -Description 'Starts the DJP VMS Docker stack after logon (Docker Desktop).' -Force | Out-Null
        Register-ScheduledTask -TaskName $TaskBackup -Action (Action 'backup -IfDue') -Trigger $daily -Settings $settings `
            -Principal $principal -Description 'Monthly DJP VMS backup (database, media, CA).' -Force | Out-Null
        $user = $me
    } else {
        # Docker Engine as a Windows service: the tasks run at boot, also when nobody is logged on.
        $cred = Get-Credential -UserName $me -Message 'Windows account for the DJP VMS tasks (must be allowed to use Docker)'
        if (-not $cred) { Warn 'No account given: scheduled tasks were NOT registered. Run install again to add them.'; return }
        $user = $cred.UserName
        $pw = $cred.GetNetworkCredential().Password
        $boot = New-ScheduledTaskTrigger -AtStartup
        $boot.Delay = 'PT1M'
        Register-ScheduledTask -TaskName $TaskStart -Action (Action 'start') -Trigger $boot -Settings $settings `
            -User $user -Password $pw -RunLevel Highest -Description 'Starts the DJP VMS Docker stack after boot.' -Force | Out-Null
        Register-ScheduledTask -TaskName $TaskBackup -Action (Action 'backup -IfDue') -Trigger $daily -Settings $settings `
            -User $user -Password $pw -RunLevel Highest -Description 'Monthly DJP VMS backup (database, media, CA).' -Force | Out-Null
    }
    # The task account reads .env and writes backups.
    Lock-Path .env @($user)
    $root = EnvValue 'BACKUP_DIR' 'C:\VMS-Backups'
    New-Item -ItemType Directory -Force $root | Out-Null
    Lock-Path $root @($user)
    Say "Scheduled tasks registered for ${user}: '$TaskStart', '$TaskBackup' (daily 02:00, once per month)"
}

function Install {
    Assert-Admin
    Say 'Checking Docker'
    Wait-Docker
    $osType = (& docker info --format '{{.OSType}}').Trim()
    if ($osType -ne 'linux') { Fail "Docker runs $osType containers. Switch Docker to Linux containers (WSL2) first." }

    if (Test-Path .env) {
        Say '.env exists, keeping it'
    } elseif (Test-Path ..\.env) {
        Copy-Item ..\.env .env; Lock-Path .env; Say 'Copied .env from the old deploy\ folder'
    } else {
        # New secrets would not match an existing database: its passwords are set on first start only.
        cmd.exe /c 'docker volume inspect djp-vms_pgdata >nul 2>&1'
        if ($LASTEXITCODE -eq 0) { Fail 'A database volume (djp-vms_pgdata) exists but .env is missing. Put the old .env back (its passwords match the database), then run install again.' }
        New-EnvFile
    }

    Say 'Building images (first time takes several minutes)'
    Dc build
    Say 'Starting the stack'
    Dc up -d --wait
    Dc exec -T api vms-admin seed

    $admin = Read-Host 'Admin username [admin]'
    if (-not $admin) { $admin = 'admin' }
    if ($admin -notmatch '^[A-Za-z0-9._-]{3,100}$') { Fail 'Username: 3-100 letters, digits, dot, dash or underscore.' }
    if (Admin-Exists $admin) {
        Say "User '$admin' exists, skipping"
    } else {
        $env:VMS_NEW_PASSWORD = Read-Password "Password for '$admin'"
        try { Dc exec -T -e VMS_NEW_PASSWORD api vms-admin create-user --username $admin --name Administrator --role SUPER_ADMIN }
        finally { Remove-Item Env:VMS_NEW_PASSWORD }
    }

    $kiosk = Read-Host 'Create a kiosk token now? Kiosk name, or Enter to skip [skip]'
    if ($kiosk) { New-KioskToken $kiosk }

    Register-Tasks

    $ca = Get-CaRoot
    $site = (EnvValue 'VMS_SITE_ADDRESS').Split(',')[0].Trim()
    Write-Host ''
    Write-Host 'Installed.' -ForegroundColor Green
    Write-Host "  Admin:        https://$site/admin"
    Write-Host "  Kiosk:        https://$site/  (set up each kiosk PC with deploy/kiosk-linux/install.sh)"
    Write-Host "  CA root:      https://$site/vms-root.crt"
    if ($ca) { Write-Host "  CA SHA-256:   $($ca.Sha256)  (the kiosk installer prints the same value)" }
    Write-Host "  Backups:      $(EnvValue 'BACKUP_DIR' 'C:\VMS-Backups') (monthly, keeps $(EnvValue 'BACKUP_KEEP' '12'))"
    Write-Host '  Control:      start.cmd / stop.cmd, or .\vms.ps1 status | logs | backup | restore | add-kiosk'
    Log 'install finished'
}

function Start-Stack {
    Wait-Docker
    Dc up -d --wait
    Say 'DJP VMS is running'
}

function Stop-Stack {
    Wait-Docker 60
    Dc stop
    Say 'DJP VMS stopped (data kept)'
}

function Show-Status {
    Dc ps -a
    Write-Host ''
    $v = & docker compose exec -T api python -c "import urllib.request as u; print(u.urlopen('http://127.0.0.1:8000/api/version').read().decode())"
    if ($LASTEXITCODE -eq 0) { Write-Host "API: $v" -ForegroundColor Green } else { Write-Host 'API: not answering' -ForegroundColor Red }
    Write-Host ''
    Get-ScheduledTask -TaskName 'DJP VMS*' -ErrorAction SilentlyContinue | ForEach-Object {
        $i = $_ | Get-ScheduledTaskInfo
        Write-Host ("Task '{0}': {1}, last run {2} (result {3}), next {4}" -f $_.TaskName, $_.State, $i.LastRunTime, $i.LastTaskResult, $i.NextRunTime)
    }
    $root = EnvValue 'BACKUP_DIR' 'C:\VMS-Backups'
    Write-Host ''
    Write-Host "Last backups in ${root}:"
    Get-ChildItem $root -Directory -ErrorAction SilentlyContinue | Sort-Object Name -Descending | Select-Object -First 5 |
        ForEach-Object { Write-Host "  $($_.Name)" }
}

function Backup([string]$kind = 'manual') {
    $root = EnvValue 'BACKUP_DIR' 'C:\VMS-Backups'
    $keep = [int](EnvValue 'BACKUP_KEEP' '12')
    if ($IfDue) {
        $kind = 'monthly'
        $month = Get-Date -Format 'yyyy-MM'
        if (Get-ChildItem $root -Directory -Filter "$month-*_monthly" -ErrorAction SilentlyContinue) { Log "monthly backup for $month exists"; return }
    }
    Wait-Docker
    Dc up -d --wait db   # the only service a backup needs running; api and web may stay stopped
    if (-not (Test-Path $root)) { New-Item -ItemType Directory -Force $root | Out-Null; Lock-Path $root }
    $dir = Join-Path $root ("{0}_{1}" -f (Get-Date -Format 'yyyy-MM-dd_HHmm'), $kind)
    New-Item -ItemType Directory -Force $dir | Out-Null
    Say "Backing up to $dir"
    try {
        Cmd "docker compose exec -T db pg_dump -U vms -Fc vms > `"$dir\db.dump`""
        Cmd "docker compose exec -T db pg_restore --list < `"$dir\db.dump`" > nul"   # proves the dump is readable
        Cmd "docker compose run --rm --no-deps -T api tar czf - -C /data/media . > `"$dir\media.tgz`""
        Cmd "docker compose run --rm --no-deps -T web tar czf - -C /data/caddy pki > `"$dir\caddy-ca.tgz`""
        Get-ChildItem $dir -File | Get-FileHash -Algorithm SHA256 |
            ForEach-Object { "$($_.Hash)  $(Split-Path $_.Path -Leaf)" } | Set-Content -Encoding ASCII (Join-Path $dir 'SHA256SUMS')
    } catch {
        # A partial backup is useless and may hold personal data: remove it; the next nightly run retries.
        Remove-Item $dir -Recurse -Force -ErrorAction SilentlyContinue
        Fail "Backup failed: $_"
    }
    $size = '{0:N1} MB' -f ((Get-ChildItem $dir -File | Measure-Object Length -Sum).Sum / 1MB)
    Say "Backup done ($size)"
    if ($kind -eq 'monthly') {
        # Only monthly backups rotate; manual and pre-restore backups stay until someone deletes them.
        Get-ChildItem $root -Directory -Filter '*_monthly' | Sort-Object Name -Descending | Select-Object -Skip $keep |
            ForEach-Object { Say "Removing old backup $($_.Name)"; Remove-Item $_.FullName -Recurse -Force }
    }
}

function Restore([string]$dir) {
    if (-not $dir) {
        $root = EnvValue 'BACKUP_DIR' 'C:\VMS-Backups'
        Write-Host "Usage: .\vms.ps1 restore <backup folder>. Backups in ${root}:"
        Get-ChildItem $root -Directory -ErrorAction SilentlyContinue | Sort-Object Name -Descending | ForEach-Object { Write-Host "  $($_.FullName)" }
        exit 1
    }
    $dir = (Resolve-Path $dir).Path
    foreach ($f in 'db.dump', 'media.tgz') { if (-not (Test-Path (Join-Path $dir $f))) { Fail "$f missing in $dir" } }
    $sums = Join-Path $dir 'SHA256SUMS'
    if (Test-Path $sums) {
        foreach ($line in Get-Content $sums) {
            $hash, $name = $line -split '\s+', 2
            if ((Get-FileHash (Join-Path $dir $name) -Algorithm SHA256).Hash -ne $hash) { Fail "$name is damaged (checksum mismatch)" }
        }
    }
    Write-Host "This REPLACES the current database and media files with $dir." -ForegroundColor Yellow
    if ((Read-Host 'Type RESTORE to continue') -cne 'RESTORE') { Fail 'Cancelled' }
    Wait-Docker
    Backup 'pre-restore'   # also starts db
    Dc stop web api
    try {
        Say 'Restoring database'
        Cmd "docker compose exec -T db pg_restore -U vms -d vms --clean --if-exists --single-transaction < `"$dir\db.dump`""
        Say 'Restoring media files'
        Cmd "docker compose run --rm --no-deps -T api sh -c `"find /data/media -mindepth 1 -delete && tar xzf - -C /data/media`" < `"$dir\media.tgz`""
    } catch {
        Warn "Restore failed: $_. The database step is all-or-nothing; the pre-restore backup holds the previous state."
        throw
    } finally {
        # migrate runs again, so a backup from an older version is brought to the current schema.
        Dc up -d --wait
    }
    Say 'Restore done. The local CA was not touched (caddy-ca.tgz holds it if the server itself is rebuilt).'
}

function Uninstall {
    Assert-Admin
    foreach ($t in $TaskStart, $TaskBackup) { Unregister-ScheduledTask -TaskName $t -Confirm:$false -ErrorAction SilentlyContinue }
    Say 'Scheduled tasks removed'
    Stop-Stack
    Write-Host 'Data volumes and backups are kept. To delete all data too: docker compose down -v (irreversible).'
}

try {
    switch ($Command) {
        'install' { Install }
        'start' { Start-Stack }
        'stop' { Stop-Stack }
        'restart' { Stop-Stack; Start-Stack }
        'status' { Show-Status }
        'logs' { if ($Arg) { & docker compose logs -f --tail 200 $Arg } else { & docker compose logs -f --tail 200 } }
        'backup' { Backup }
        'restore' { Restore $Arg }
        'uninstall' { Uninstall }
        'add-kiosk' { if (-not $Arg) { $Arg = Read-Host 'Kiosk name' }; Wait-Docker; New-KioskToken $Arg }
        default { Get-Help $PSCommandPath -Detailed }
    }
} catch {
    Fail "$_"
}
