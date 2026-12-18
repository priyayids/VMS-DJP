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
  menu       Numbered menu of the commands below (tools.cmd opens it with a double-click).
  health     Status plus disk, database size, last backup age, last health check, errors in 24 h, kiosks.
  logs       Follow the raw logs. Optional service name: api, web, db.
  live       Follow the API log as readable lines (local time, status, path, duration, request ID).
  errors     Follow only API errors (server errors and failed requests with status 5xx).
  save-logs  Save the last hours of all logs to logs\export\ for a ticket: .\vms.ps1 save-logs 24
  building-setup  Set the Kartu Visitor connection in .env (then the admin page is read only), restart, test.
  check-building  Test that connection and list the values it sees (areas, instansi, badge numbers).
  backup     Back up the database, media files and the local CA now.
             With -IfDue (used by the daily task) it only runs when this month has no monthly backup yet.
  restore    Restore a backup folder: .\vms.ps1 restore C:\VMS-Backups\2026-11-01_0200_monthly
  add-kiosk  Create a kiosk token: .\vms.ps1 add-kiosk "Kiosk Lobi 2"
  report     Monthly maintenance report (PM/CM) as Excel in reports\: .\vms.ps1 report 2026-11 (default: last month)
  security-report  Monthly security report as Excel in reports\: .\vms.ps1 security-report 2026-11
  uninstall  Remove the scheduled tasks and stop the stack. Data volumes and backups stay.

.EXAMPLE
  .\vms.ps1 install
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet('install', 'start', 'stop', 'restart', 'status', 'health', 'logs', 'live', 'errors', 'save-logs', 'backup', 'restore',
        'add-kiosk', 'report', 'security-report', 'menu', 'building-setup', 'check-building', 'uninstall', 'help')]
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
function Fail([string]$m) {
    Write-Host "ERROR: $m" -ForegroundColor Red; Log "ERROR: $m"
    if ($script:InMenu) { throw $m }  # the menu shows the error and stays open
    exit 1
}
function Log([string]$m) {
    New-Item -ItemType Directory -Force $LogDir | Out-Null
    Add-Content -Encoding UTF8 (Join-Path $LogDir 'vms.log') "$(Get-Date -Format s) [$Command] $m"
}

# docker compose with an exit-code check (PowerShell does not stop on native command failures).
# 'Continue' here: docker prints progress on stderr, and Windows PowerShell 5.1 turns that into terminating errors
# when stderr is redirected (the scheduled tasks log to task.log). The exit code is what decides.
function Dc {
    $ErrorActionPreference = 'Continue'
    & docker compose @args
    if ($LASTEXITCODE -ne 0) { throw "docker compose $($args -join ' ') failed (exit $LASTEXITCODE)" }
}

# Binary-safe redirection goes through cmd.exe: PowerShell 5 re-encodes native output piped to a file.
function Cmd([string]$line) {
    $ErrorActionPreference = 'Continue'  # see Dc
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
        VMS_SETTINGS_KEY = New-Secret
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
    # Logs hold IP addresses and request paths (save-logs): administrators and the task account only.
    New-Item -ItemType Directory -Force $LogDir | Out-Null
    Lock-Path $LogDir @($user)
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

    # Older .env files predate the key that encrypts the Kartu Visitor page's passwords
    if (-not (EnvValue 'VMS_SETTINGS_KEY')) { Set-EnvValue 'VMS_SETTINGS_KEY' (New-Secret); Say 'Added VMS_SETTINGS_KEY to .env' }

    # The images are tagged with this release: a re-install for a new release must use the new tag.
    $version = (Get-Content (Join-Path $PSScriptRoot '..\..\VERSION') -ErrorAction SilentlyContinue | Select-Object -First 1)
    if ($version) { Set-EnvValue 'VMS_VERSION' $version.Trim() }
    $images = Get-ChildItem (Join-Path $PSScriptRoot 'images') -Filter '*.tar*' -ErrorAction SilentlyContinue
    if ($images) {
        # Offline bundle (deploy/offline/build-bundle.sh): the server has no internet, nothing is built or pulled.
        foreach ($f in $images) { Say "Loading $($f.Name)"; & docker load -i $f.FullName; if ($LASTEXITCODE) { Fail "docker load $($f.Name) failed" } }
        Say 'Starting the stack'
        Dc up -d --wait --no-build --pull never
    } else {
        Say 'Building images (first time takes several minutes; needs internet)'
        Dc build
        Say 'Starting the stack'
        Dc up -d --wait
    }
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
    Write-Host "  Kiosk:        https://$site/  (each kiosk PC: deploy/kiosk-linux/install.sh or deploy/kiosk-windows/install.cmd)"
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

# Reports hold usernames, IP addresses and visitor counts: the folder gets the same access limits as backups.
function Report([string]$kind, [string]$month) {
    if (-not $month) { $month = (Get-Date).AddMonths(-1).ToString('yyyy-MM') }
    if ($month -notmatch '^\d{4}-(0[1-9]|1[0-2])$') { Fail "Month must look like 2026-11, not '$month'" }
    Wait-Docker
    $dir = Join-Path $PSScriptRoot 'reports'
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Force $dir | Out-Null; Lock-Path $dir }
    $name = $(if ($kind -eq 'maintenance') { "laporan-pemeliharaan-$month.xlsx" } else { "laporan-keamanan-$month.xlsx" })
    Dc exec -T api vms-admin "$kind-report" --month $month --out "/tmp/$name"
    try { Dc cp "api:/tmp/$name" (Join-Path $dir $name) } finally { & docker compose exec -T api rm -f "/tmp/$name" }
    Say "Report written: $(Join-Path $dir $name)"
}

# API log lines are JSON (backend/app/core/logs.py). Shown as one line in local time; errors red, 4xx yellow.
function Show-LogLine([string]$line) {
    $i = $line.IndexOf('{')
    $j = $null
    if ($i -ge 0) { try { $j = $line.Substring($i) | ConvertFrom-Json } catch { $j = $null } }
    if (-not $j -or -not $j.time) { Write-Host $line; return }
    $t = ([datetime]$j.time).ToString('yyyy-MM-dd HH:mm:ss')
    if ($j.message -eq 'request') {
        $text = "$t  $($j.status)  $($j.method) $($j.path)  $($j.ms) ms  $($j.ip)  $($j.request_id)"
        $color = $(if ($j.status -ge 500) { 'Red' } elseif ($j.status -ge 400) { 'Yellow' } else { 'Gray' })
    } else {
        $text = "$t  $($j.level)  $($j.logger): $($j.message)"
        if ($j.request_id) { $text += "  [$($j.request_id)]" }
        if ($j.traceback) { $text += "`n$($j.traceback)" }
        $color = $(if ($j.level -in 'ERROR', 'CRITICAL') { 'Red' } elseif ($j.level -eq 'WARNING') { 'Yellow' } else { 'White' })
    }
    Write-Host $text -ForegroundColor $color
}

function Watch-ApiLog([switch]$ErrorsOnly) {
    Wait-Docker 60
    Write-Host "Following the API log$(if ($ErrorsOnly) { ' (errors only)' }). Close the window or press Ctrl+C to stop." -ForegroundColor Cyan
    & docker compose logs -f --no-log-prefix --tail 200 api | ForEach-Object {
        if (-not $ErrorsOnly -or $_ -match '"level": "(ERROR|CRITICAL)"' -or $_ -match '"status": 5\d\d') { Show-LogLine $_ }
    }
}

# Logs hold IP addresses and request paths: kept under logs\, which only administrators read.
function Save-Logs([string]$hours) {
    if (-not $hours) { $hours = '24' }
    if ($hours -notmatch '^\d{1,4}$') { Fail "Hours must be a number, not '$hours'" }
    Wait-Docker 60
    $dir = Join-Path $LogDir 'export'
    New-Item -ItemType Directory -Force $dir | Out-Null
    $file = Join-Path $dir ("vms-logs_{0}_last-{1}h.txt" -f (Get-Date -Format 'yyyy-MM-dd_HHmm'), $hours)
    Cmd "docker compose logs --since ${hours}h --timestamps --no-color > `"$file`""
    Say ("Saved {0:N1} MB of logs to {1}" -f ((Get-Item $file).Length / 1MB), $file)
}

function Show-Health {
    Show-Status
    Write-Host ''
    Write-Host 'Disks:'
    Get-PSDrive -PSProvider FileSystem | Where-Object { $_.Used -gt 0 } | ForEach-Object {
        $total = $_.Used + $_.Free
        $pct = 100 * $_.Free / $total
        $color = $(if ($pct -lt 10) { 'Red' } elseif ($pct -lt 20) { 'Yellow' } else { 'Gray' })
        Write-Host ("  {0}:  {1:N1} GB free of {2:N1} GB ({3:N0}%)" -f $_.Name, ($_.Free / 1GB), ($total / 1GB), $pct) -ForegroundColor $color
    }
    $root = EnvValue 'BACKUP_DIR' 'C:\VMS-Backups'
    $last = Get-ChildItem $root -Directory -ErrorAction SilentlyContinue | Sort-Object CreationTime -Descending | Select-Object -First 1
    Write-Host ''
    if ($last) {
        $days = [int]((Get-Date) - $last.CreationTime).TotalDays
        $color = $(if ($days -gt 35) { 'Red' } else { 'Gray' })  # monthly schedule: over 35 days means one was missed
        Write-Host "Newest backup: $($last.Name) ($days days old)" -ForegroundColor $color
    } else {
        Write-Host "No backup in $root yet" -ForegroundColor Red
    }
    # SQL through stdin: PowerShell 5 mangles quotes in native command arguments.
    $sql = @'
select 'Database size: ' || pg_size_pretty(pg_database_size(current_database()));
select 'Last health check: ' || coalesce(to_char(max(checked_at) at time zone 'Asia/Jakarta', 'YYYY-MM-DD HH24:MI'), 'none yet') from health_check;
select 'Server errors in the last 24 h: ' || count(*) from server_error where occurred_at > now() - interval '24 hours';
select 'Failed logins in the last 24 h: ' || count(*) from audit_event where action = 'LOGIN_FAILED' and occurred_at > now() - interval '24 hours';
select 'Visits registered today: ' || count(*) from visit_request where created_at >= (date_trunc('day', now() at time zone 'Asia/Jakarta') at time zone 'Asia/Jakarta');
select 'Kiosks:';
select '  ' || name || ': ' || case when not active then 'inactive' else coalesce('last connected ' || to_char(last_seen_at at time zone 'Asia/Jakarta', 'YYYY-MM-DD HH24:MI'), 'never connected') end from kiosk_device order by name;
'@
    Write-Host ''
    $out = $sql | & docker compose exec -T db psql -U vms -d vms -At
    if ($LASTEXITCODE -eq 0) { $out | ForEach-Object { Write-Host $_ } } else { Write-Host 'Database: not answering' -ForegroundColor Red }
}

# Live logs open in their own window: Ctrl+C there would otherwise close the menu too.
function Open-Window([string]$cmd) {
    Start-Process powershell.exe -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-NoExit', '-File', "`"$PSCommandPath`"", $cmd)
}

function Show-Menu {
    $script:InMenu = $true
    $items = [ordered]@{
        '1' = 'Health check (status, disk, database, backups, kiosks)'
        '2' = 'Live log (opens a window)'
        '3' = 'Live log, errors only (opens a window)'
        '4' = 'Save logs to a file (for a ticket)'
        '5' = 'Backup now (full: database, ID images, photos, certificates)'
        '6' = 'Maintenance report (PM/CM) for a month'
        '7' = 'Security report for a month'
        '8' = 'Open the reports folder'
        '9' = 'Open the backup folder'
        '10' = 'Restart DJP VMS'
        '11' = 'Kartu Visitor: test the building database connection'
        '12' = 'Kartu Visitor: change the connection settings'
        '0' = 'Exit'
    }
    while ($true) {
        Clear-Host
        Write-Host 'DJP VMS tools' -ForegroundColor Cyan
        $items.GetEnumerator() | ForEach-Object { Write-Host ("  {0,2}  {1}" -f $_.Key, $_.Value) }
        $choice = (Read-Host 'Choose').Trim()
        if ($choice -eq '0') { return }
        try {
            switch ($choice) {
                '1' { Show-Health }
                '2' { Open-Window 'live' }
                '3' { Open-Window 'errors' }
                '4' { Save-Logs (Read-Host 'How many hours back? [24]') }
                '5' { Backup }
                '6' { Report 'maintenance' (Read-Host 'Month, e.g. 2026-11 [last month]') }
                '7' { Report 'security' (Read-Host 'Month, e.g. 2026-11 [last month]') }
                '8' { $d = Join-Path $PSScriptRoot 'reports'; New-Item -ItemType Directory -Force $d | Out-Null; Invoke-Item $d }
                '9' { Invoke-Item (EnvValue 'BACKUP_DIR' 'C:\VMS-Backups') }
                '10' { Stop-Stack; Start-Stack }
                '11' { Test-Building }
                '12' { Set-Building }
                default { Write-Host "No option '$choice'" -ForegroundColor Yellow }
            }
        } catch {
            Write-Host "ERROR: $_" -ForegroundColor Red
        }
        Read-Host 'Press Enter to return to the menu' | Out-Null
    }
}

function Set-EnvValue([string]$key, [string]$value) {
    $lines = @(Get-Content .env)
    $found = $false
    $lines = $lines | ForEach-Object { if ($_ -match "^\s*$key\s*=") { $found = $true; "$key=$value" } else { $_ } }
    if (-not $found) { $lines += "$key=$value" }
    Set-Content -Path .env -Value $lines -Encoding ASCII
}

function Test-Building {
    Wait-Docker 60
    & docker compose exec -T api vms-admin check-building
    if ($LASTEXITCODE -eq 0) { Say 'Kartu Visitor connection OK' } else { Warn 'Kartu Visitor connection has a problem (see FAIL above)'; return }
    # Their table layout (column names, no rows): the building DB is reachable only from here, so take this file home.
    $dir = Join-Path $PSScriptRoot 'reports'
    New-Item -ItemType Directory -Force $dir | Out-Null
    $file = Join-Path $dir "building-layout-$(Get-Date -Format yyyy-MM-dd).tsv"
    $rows = & docker compose exec -T api vms-admin building-layout
    if ($LASTEXITCODE -eq 0) { $rows | Set-Content -Path $file -Encoding UTF8; Say "Table layout saved: $file" }
    else { Warn 'Could not read the table layout' }
}

function Ask-EnvValues([object[]]$keys) {
    foreach ($k in $keys) {
        $v = Read-Host "$($k[1]) [$(EnvValue $k[0])]  (type - to clear)"
        if ($v -eq '-') { Set-EnvValue $k[0] '' } elseif ($v) { Set-EnvValue $k[0] $v.Trim() }
    }
}

# How their stored image paths become files. Only the chosen method's values are asked; run building-setup again
# to fill another one: check-building tries every method that has its values and says which one works.
function Set-BuildingImages {
    New-Item -ItemType Directory -Force building-keys, building-share | Out-Null  # mounted into the API container
    Lock-Path building-keys  # may hold the SFTP private key
    Write-Host 'Images: http = their web server serves /media/...; file = a shared folder; inline = the database'
    Write-Host 'column holds the image itself; sftp = SSH file access to their server.'
    $mode = ''
    while ($mode -notin 'http', 'file', 'inline', 'sftp') {
        $mode = Read-Host "Image method: http, file, inline or sftp [$(EnvValue 'VMS_BUILDING_MEDIA_MODE' 'http')]"
        if (-not $mode) { $mode = EnvValue 'VMS_BUILDING_MEDIA_MODE' 'http' }
        $mode = $mode.Trim().ToLower()
    }
    Set-EnvValue 'VMS_BUILDING_MEDIA_MODE' $mode
    switch ($mode) {
        'http' { Ask-EnvValues @(, @('VMS_BUILDING_MEDIA_URL', 'Image base URL, e.g. http://10.0.0.20')) }
        'file' {
            # shortcut: Docker Desktop may not mount a \\server\share path; copy or sync to a local folder if it fails
            Ask-EnvValues @(, @('BUILDING_SHARE', 'Folder on this server that holds their "media" folder, e.g. D:\BuildingMedia'))
        }
        'sftp' {
            Ask-EnvValues @(
                @('VMS_BUILDING_SFTP_HOST', 'SFTP host (empty = the database host)'),
                @('VMS_BUILDING_SFTP_PORT', 'SFTP port'),
                @('VMS_BUILDING_SFTP_USER', 'SFTP user (read-only account)'),
                @('VMS_BUILDING_SFTP_DIR', 'Folder on their server that holds their "media" folder, e.g. /var/www/app'))
            $pw = Read-Host 'SFTP password, or the key passphrase (Enter keeps the current one)' -AsSecureString
            $plain = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($pw))
            if ($plain -match "'") { Warn "A password with ' cannot be stored in .env: not changed" }
            elseif ($plain) { Set-EnvValue 'VMS_BUILDING_SFTP_PASSWORD' "'$plain'" }  # quoted: compose leaves $ alone
            $cur = EnvValue 'VMS_BUILDING_SFTP_KEY_PATH'
            $key = Read-Host "Private key file (OpenSSH format; empty = password login) [$cur]  (type - to clear)"
            if ($key -eq '-') { Set-EnvValue 'VMS_BUILDING_SFTP_KEY_PATH' '' }
            elseif ($key) {
                if (-not (Test-Path $key -PathType Leaf)) { Fail "No such file: $key" }
                Copy-Item $key building-keys\building_sftp_key -Force
                Set-EnvValue 'VMS_BUILDING_SFTP_KEY_PATH' '/building-keys/building_sftp_key'
            }
            Ask-EnvValues @(, @('VMS_BUILDING_SFTP_HOST_KEY', 'Server key to pin, SHA256:... (check-building shows it; empty = not pinned)'))
        }
    }
}

# The vendor gives host, database, a SELECT-only account and the image URL; check-building then lists the area and
# instansi codes seen today, so the filters can be set from real values (docs/building-db.md).
function Set-Building {
    if (-not (Test-Path .env)) { Fail 'No .env yet: run install first.' }
    Write-Host 'Kartu Visitor: connection to the building-floor VMS database (read only). Enter keeps the current value.'
    Write-Host 'Leave the host empty to turn Kartu Visitor off.'
    $url = EnvValue 'VMS_BUILDING_DB_URL'
    $m = [regex]::Match($url, '^mysql\+pymysql://([^:@]*):?([^@]*)@([^:/]+):?(\d*)/([^?]+)')
    $cur = @{ user = $m.Groups[1].Value; host = $m.Groups[3].Value; port = $(if ($m.Groups[4].Value) { $m.Groups[4].Value } else { '3306' }); db = $(if ($m.Groups[5].Value) { $m.Groups[5].Value } else { 'vms_kpdjpnew' }) }
    $dbHost = Read-Host "Database host or IP [$($cur.host)]"; if (-not $dbHost) { $dbHost = $cur.host }
    if (-not $dbHost) {
        Set-EnvValue 'VMS_BUILDING_DB_URL' ''
        Say 'Kartu Visitor turned off'
    } else {
        $port = Read-Host "Port [$($cur.port)]"; if (-not $port) { $port = $cur.port }
        $db = Read-Host "Database name [$($cur.db)]"; if (-not $db) { $db = $cur.db }
        $user = Read-Host "SELECT-only user [$($cur.user)]"; if (-not $user) { $user = $cur.user }
        $pw = Read-Host 'Password (Enter keeps the current one)' -AsSecureString
        $plain = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($pw))
        if (-not $plain) { $plain = [uri]::UnescapeDataString($m.Groups[2].Value) }
        $enc = [uri]::EscapeDataString($plain)  # @ : / in a password would break the URL
        Set-EnvValue 'VMS_BUILDING_DB_URL' "mysql+pymysql://${user}:${enc}@${dbHost}:${port}/${db}?charset=latin1"
        Ask-EnvValues @(
            @('VMS_BUILDING_AREA_ID', 'Area id of the DJP section (visitor_areaID; empty = no filter)'),
            @('VMS_BUILDING_INSTANSI_ID', 'Instansi id of DJP (visitor_instancID; empty = no filter)'),
            @('VMS_BUILDING_BADGE_PREFIX', 'Badge prefix before the number, e.g. T-'))
        Set-BuildingImages
    }
    Log 'building settings changed'  # .env keeps its access limits: Set-Content rewrites the file in place
    Say 'Restarting the API with the new settings'
    Wait-Docker
    Dc up -d --wait api
    if ($dbHost) { Test-Building }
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
        'health' { Show-Health }
        'live' { Watch-ApiLog }
        'errors' { Watch-ApiLog -ErrorsOnly }
        'save-logs' { Save-Logs $Arg }
        'menu' { Show-Menu }
        'building-setup' { Set-Building }
        'check-building' { Test-Building }
        'logs' { if ($Arg) { & docker compose logs -f --tail 200 $Arg } else { & docker compose logs -f --tail 200 } }
        'backup' { Backup }
        'restore' { Restore $Arg }
        'uninstall' { Uninstall }
        'report' { Report 'maintenance' $Arg }
        'security-report' { Report 'security' $Arg }
        'add-kiosk' { if (-not $Arg) { $Arg = Read-Host 'Kiosk name' }; Wait-Docker; New-KioskToken $Arg }
        default { Get-Help $PSCommandPath -Detailed }
    }
} catch {
    Fail "$_"
}
