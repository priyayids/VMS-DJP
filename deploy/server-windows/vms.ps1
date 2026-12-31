<#
.SYNOPSIS
  DJP VMS server control (Windows Server, native: PostgreSQL, Python API and Caddy as Windows services).

.DESCRIPTION
  install    First install or update, run from the offline bundle (install.cmd): copies the program to
             C:\Program Files\DJP VMS, then runtime, .env with generated secrets, database, services (start at boot,
             restart on failure), admin user, kiosk token, nightly backup task. Safe to run again. Afterwards the
             bundle is not used any more and can be deleted.
  preflight  Check this server before an install: bundle files, disk, memory, ports, time zone. Changes nothing.
             install runs it first.
  support    Collect logs, settings (no passwords) and system details into one zip, to take home after a problem.
  start      Start the services (database, schema update, API, web).
  stop       Stop the services. Data is kept.
  restart    Stop, then start.
  status     Services, API version, backup task, last backups.
  menu       Numbered menu of the commands below (tools.cmd opens it with a double-click).
  health     Status plus disk, database size, last backup age, last health check, errors in 24 h, kiosks.
  logs       Follow a service log: api (default), web, db.
  live       Follow the API log as readable lines (local time, status, path, duration, request ID).
  errors     Follow only API errors (server errors and failed requests with status 5xx).
  save-logs  Save the last hours of all logs to logs\export\ for a ticket: .\vms.ps1 save-logs 24
  building-setup  Set the Kartu Visitor connection in .env (its only place), restart, test.
  check-building  Test that connection, list the values it sees (areas, instansi, visitor codes) and save their
             table layout to reports\.
  watchdog   Restart the API if it stops answering (run every 5 minutes by a scheduled task).
  watchdog-task  Register that scheduled task (install does it; for a server updated without install).
  backup     Back up the database, media files and the local CA now.
             With -IfDue (used by the nightly task): the month's first is a monthly backup, then one daily per day.
  restore    Restore a backup folder: .\vms.ps1 restore C:\VMS-Backups\2026-11-01_0200_monthly
  add-kiosk  Create a kiosk token: .\vms.ps1 add-kiosk "Kiosk Lobi 2"
  report     Monthly maintenance report (PM/CM) as Excel in reports\: .\vms.ps1 report 2026-11 (default: last month)
  security-report  Monthly security report as Excel in reports\: .\vms.ps1 security-report 2026-11
  uninstall  Remove the services, firewall rules and backup task. Data and backups stay.

.EXAMPLE
  .\vms.ps1 install
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet('install', 'start', 'stop', 'restart', 'status', 'health', 'logs', 'live', 'errors', 'save-logs', 'backup', 'restore',
        'add-kiosk', 'report', 'security-report', 'menu', 'building-setup', 'check-building', 'preflight', 'support',
        'watchdog', 'watchdog-task', 'uninstall', 'help')]
    [string]$Command = 'help',
    [Parameter(Position = 1)][string]$Arg,
    [switch]$IfDue,
    [string]$From   # set by the bundle's copy when it hands the install over to the installed copy
)

$ErrorActionPreference = 'Stop'
# This script exists twice: in the offline bundle (only `install` and `preflight` work there) and in $App, where install
# puts it. Services, settings, logs and every other command use $App only.
$App = Join-Path $env:ProgramFiles 'DJP VMS'
$Bundle = Test-Path (Join-Path $PSScriptRoot 'offline')   # deploy/offline/build-bundle.sh puts the Windows downloads here
$Offline = Join-Path $(if ($From) { $From } else { $PSScriptRoot }) 'offline'
Set-Location $(if ($Bundle -and (Test-Path "$App\.env")) { $App } else { $PSScriptRoot })   # .env is read from here
$Runtime = Join-Path $App 'runtime'   # install unpacks the downloads here
$Python = Join-Path $Runtime 'python\tools\python.exe'
$PgBin = Join-Path $Runtime 'pg\pgsql\bin'
$Services = Join-Path $Runtime 'services'
$DbSvc = 'djp-vms-db'; $ApiSvc = 'djp-vms-api'; $WebSvc = 'djp-vms-web'
$TaskBackup = 'DJP VMS - Nightly backup'
$TaskWatchdog = 'DJP VMS - API watchdog'
$FirewallRule = 'DJP VMS web (80, 443)'
$FirewallOut = 'DJP VMS to the building server'
$LogDir = Join-Path $App 'logs'

function Say([string]$m) { Write-Host "==> $m" -ForegroundColor Cyan; Log $m }
function Warn([string]$m) { Write-Host "WARNING: $m" -ForegroundColor Yellow; Log "WARNING: $m" }
function Fail([string]$m) {
    Write-Host "ERROR: $m" -ForegroundColor Red; Log "ERROR: $m"
    if ($script:InMenu) { throw $m }  # the menu shows the error and stays open
    exit 1
}
function Log([string]$m) {
    New-Item -ItemType Directory -Force $LogDir -ErrorAction SilentlyContinue | Out-Null   # preflight may run without admin rights
    # A locked log (antivirus, someone reading it) must not stop an install: try for a second, then go on without the line.
    $line = "$(Get-Date -Format s) [$Command] $m"
    foreach ($try in 1..5) {
        try { Add-Content -Encoding UTF8 (Join-Path $LogDir 'vms.log') $line -ErrorAction Stop; return } catch { Start-Sleep -Milliseconds 200 }
    }
}

# A native program with an exit-code check (PowerShell does not stop on native command failures). 'Continue':
# Windows PowerShell 5.1 turns stderr output into terminating errors when stderr is redirected (the backup task logs
# to task.log). The exit code is what decides. No param block: PowerShell would match an argument like -E (initdb)
# to a parameter name it abbreviates.
function Run {
    $exe = $args[0]; $rest = @($args | Select-Object -Skip 1)   # @(): one argument stays a list, not its letters
    $ErrorActionPreference = 'Continue'
    # Empty stdin: a program must not take the keystrokes (or piped answers) meant for install's own questions.
    $null | & $exe @rest
    if ($LASTEXITCODE -ne 0) { throw "$(Split-Path $exe -Leaf) $($rest -join ' ') failed (exit $LASTEXITCODE)" }
}

# The backend (compiled, no source) reads .env from this folder (the working directory).
function VmsAdmin {
    $env:PYTHONPATH = Join-Path $App 'backend'
    Run $Python -m app.cli @args
}

function EnvValue([string]$key, [string]$default = '') {
    if (Test-Path .env) {
        $line = Get-Content .env | Where-Object { $_ -match "^\s*$key\s*=" } | Select-Object -Last 1
        if ($line) { $v = ($line -split '=', 2)[1].Trim().Trim('"'); if ($v) { return $v } }
    }
    return $default
}

function Set-EnvValue([string]$key, [string]$value) {
    $lines = @(Get-Content .env)
    $found = $false
    $lines = $lines | ForEach-Object { if ($_ -match "^\s*$key\s*=") { $found = $true; "$key=$value" } else { $_ } }
    if (-not $found) { $lines += "$key=$value" }
    Set-Content -Path .env -Value $lines -Encoding ASCII
}

function DataDir { return EnvValue 'DATA_DIR' 'C:\VMS-Data' }
function BackupRoot { return EnvValue 'VMS_BACKUP_DIR' 'C:\VMS-Backups' }

# psql/pg_dump as the schema owner, over localhost.
function Pg {
    $tool = $args[0]; $rest = @($args | Select-Object -Skip 1)   # no param block, see Run
    $env:PGPASSWORD = EnvValue 'VMS_DB_MIGRATION_PASSWORD'
    try { Run (Join-Path $PgBin "$tool.exe") -h 127.0.0.1 -p (EnvValue 'VMS_DB_PORT' '5432') -U vms @rest }
    finally { Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue }
}
# SQL through a file: PowerShell 5 mangles quotes in native command arguments, and stdin piped into a function does
# not reach the program it runs.
function Sql([string]$sql, [string]$db = 'vms') {
    $f = [IO.Path]::GetTempFileName()
    try { Set-Content $f $sql -Encoding UTF8; return Pg psql -d $db -At -v ON_ERROR_STOP=1 -f $f }
    finally { Remove-Item $f -Force -ErrorAction SilentlyContinue }
}

function Assert-Admin {
    $p = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    if (-not $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        Fail 'Run this as Administrator (right-click install.cmd > Run as administrator).'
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

# Secrets, data and backups hold personal data: only Administrators, SYSTEM and the named accounts may read them.
# The current user is always included: under UAC an unelevated window (start.cmd) does not count as Administrators.
function Lock-Path([string]$path, [string[]]$users = @()) {
    $inherit = $(if (Test-Path $path -PathType Container) { '(OI)(CI)' } else { '' })
    # By SID: over SSH or in a task, USERDOMAIN can name a workgroup that icacls cannot resolve.
    $me = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    $grants = @("*S-1-5-32-544:${inherit}F", "*S-1-5-18:${inherit}F", "*${me}:${inherit}F")
    $grants += $users | Where-Object { $_ } | ForEach-Object { "${_}:${inherit}F" }
    & icacls $path /inheritance:r /grant:r @grants | Out-Null
    if ($LASTEXITCODE -ne 0) { Warn "could not restrict access to $path" }
}

# The program folder: administrators change it, the installing account reads it (initdb drops the administrator rights
# and runs as that account). Windows' default would let every local user read it.
function Lock-App {
    $me = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    & icacls $App /inheritance:r /grant:r '*S-1-5-32-544:(OI)(CI)F' '*S-1-5-18:(OI)(CI)F' "*${me}:(OI)(CI)RX" | Out-Null
    if ($LASTEXITCODE -ne 0) { Fail "Could not restrict access to $App" }
}

# The address on the adapter with the default gateway: a server with several adapters lists others first.
function Default-IP {
    $cfg = Get-NetIPConfiguration -ErrorAction SilentlyContinue | Where-Object { $_.IPv4DefaultGateway -and $_.IPv4Address } |
        Select-Object -First 1
    if ($cfg) { return @($cfg.IPv4Address)[0].IPAddress } else { return 'localhost' }
}

function New-EnvFile {
    $ip = Default-IP
    Write-Host ''
    Write-Host 'Server address: every name or IP that kiosks and desk PCs type to reach this server, comma separated.'
    Write-Host 'The HTTPS certificate covers exactly these names. Example: vms.djp.local, 10.10.1.20'
    $site = Read-Host "Server address [vms-djp, $ip]"   # kiosks reach "vms-djp" through their hosts file (kiosk set-hostname.ps1)
    if (-not $site) { $site = "vms-djp, $ip" }
    # A fixed disk only: on a VM, D: is often the DVD drive or a small setup disk.
    $d = Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='D:'"
    $drive = $(if ($d -and $d.DriveType -eq 3) { 'D:' } else { 'C:' })
    $data = Read-Host "Data folder (database, ID images, photos) [$drive\VMS-Data]"
    if (-not $data) { $data = "$drive\VMS-Data" }
    $backup = Read-Host "Backup folder [$drive\VMS-Backups]"
    if (-not $backup) { $backup = "$drive\VMS-Backups" }
    $names = @($site.Split(',') | ForEach-Object { $_.Trim() } | Where-Object { $_ })
    $ips = @($names | Where-Object { $_ -match '^\d+(\.\d+){3}$' })
    $values = @{
        VMS_SITE_ADDRESS = $site
        VMS_DEFAULT_SNI = $(if ($ips.Count) { $ips[0] } else { $names[0] })
        DATA_DIR = $data
        VMS_MEDIA_DIR = Join-Path $data 'media'
        VMS_JWT_SECRET = New-Secret
        VMS_SETTINGS_KEY = New-Secret
        VMS_DB_PASSWORD = New-Secret
        VMS_DB_MIGRATION_PASSWORD = New-Secret
        VMS_BACKUP_DIR = $backup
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

# The install of a previous release, found through the API service: its .env holds the database passwords.
function Old-Install {
    $svc = Get-CimInstance Win32_Service -Filter "Name='$ApiSvc'" -ErrorAction SilentlyContinue
    if (-not $svc) { return $null }
    $exe = $svc.PathName.Trim('"')   # <old folder>\runtime\services\djp-vms-api.exe
    $dir = Split-Path (Split-Path (Split-Path $exe))
    if ($dir -eq $PSScriptRoot) { return $null }
    return $dir
}

# --- Before an install ---------------------------------------------------------------------------------------------
# The site has no internet and no remote access: what would stop the install is found here, before anything changes.
function Preflight {
    $script:Bad = 0
    function Ok([string]$m) { Write-Host "OK    $m" }
    function Note([string]$m) { Write-Host "WARN  $m" -ForegroundColor Yellow; Log "preflight WARN $m" }
    function Bad([string]$m) { Write-Host "FAIL  $m" -ForegroundColor Red; Log "preflight FAIL $m"; $script:Bad++ }

    $os = Get-CimInstance Win32_OperatingSystem
    if ([Environment]::Is64BitOperatingSystem -and [int]$os.BuildNumber -ge 17763) { Ok "$($os.Caption), build $($os.BuildNumber)" }
    else { Bad "$($os.Caption), build $($os.BuildNumber): needs 64-bit Windows Server 2019 or newer" }
    $ram = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1)
    if ($ram -ge 7) { Ok "$ram GB memory" } elseif ($ram -ge 3.5) { Note "$ram GB memory: works, 8 GB is recommended" } else { Bad "$ram GB memory: needs at least 4 GB" }
    foreach ($d in @($App.Substring(0, 2), (DataDir).Substring(0, 2), (BackupRoot).Substring(0, 2)) | Select-Object -Unique) {
        $free = (Get-PSDrive $d.Substring(0, 1) -ErrorAction SilentlyContinue).Free / 1GB
        if ($free -ge 20) { Ok ("{0} {1:N0} GB free" -f $d, $free) } elseif ($free -ge 5) { Note ("{0} only {1:N0} GB free: photos and backups grow" -f $d, $free) }
        else { Bad ("{0} {1:N1} GB free: needs at least 5 GB" -f $d, $free) }
    }
    if ((Get-TimeZone).BaseUtcOffset.TotalHours -eq 7) { Ok "Time zone UTC+7, clock $(Get-Date -Format 'yyyy-MM-dd HH:mm') (compare with your watch)" }
    else { Note "Time zone is $((Get-TimeZone).DisplayName): set Jakarta with  Set-TimeZone 'SE Asia Standard Time'" }

    if (Get-NetFirewallProfile -PolicyStore ActiveStore -ErrorAction SilentlyContinue | Where-Object { $_.Enabled -eq 'True' -and $_.AllowLocalFirewallRules -eq 'False' }) {
        Note 'Group Policy ignores firewall rules made on this server: ask the site to allow TCP 80 and 443 in, and the building server out'
    } else { Ok 'Firewall rules made by the install will apply' }

    # Our own services hold these ports on an update.
    $ours = @(Get-CimInstance Win32_Service -Filter "Name like 'djp-vms-%'" | Where-Object State -eq 'Running')
    foreach ($port in 80, 443, 8000, [int](EnvValue 'VMS_DB_PORT' '5432')) {
        $c = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $c) { Ok "Port $port is free" }
        elseif ($ours) { Ok "Port $port is in use (DJP VMS is running)" }
        elseif ($c.OwningProcess -eq 4) { Bad "Port $port is used by Windows itself, usually IIS: Stop-Service W3SVC; Set-Service W3SVC -StartupType Disabled (ask the site first)" }
        else { Bad "Port $port is used by $((Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue).ProcessName) (process $($c.OwningProcess)): stop it, or ask the site" }
    }

    # A file damaged or left out while copying from USB.
    if (-not $Bundle) { return }
    $root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
    $sums = Join-Path $root 'SHA256SUMS'
    if (-not (Test-Path $sums)) { Bad 'SHA256SUMS is missing: this is not the complete offline bundle'; return }
    Write-Host '      Checking the bundle files...'
    $n = 0; $broken = @()
    foreach ($line in Get-Content $sums -Encoding UTF8) {
        $hash, $name = $line -split '\s+\*?', 2
        if ($name -notmatch '^\./(VERSION$|deploy/server-windows/)') { continue }   # what the server uses
        $n++; $f = Join-Path $root $name.Substring(2)
        if (-not (Test-Path -LiteralPath $f) -or (Get-FileHash -LiteralPath $f -Algorithm SHA256).Hash -ne $hash) { $broken += $name }
    }
    if ($broken) { Bad "$($broken.Count) of $n bundle files are missing or damaged, copy the bundle again: $($broken[0..4] -join ', ')" }
    elseif ($n -eq 0) { Bad 'SHA256SUMS lists no server files' } else { Ok "$n bundle files complete" }
}

# One zip to bring back to the office. Passwords, keys and tokens are masked; IP addresses and user names are not.
function Support {
    $work = Join-Path $LogDir "support_$(Get-Date -Format 'yyyy-MM-dd_HHmmss')"
    New-Item -ItemType Directory -Force $work | Out-Null
    Lock-Path $work
    $steps = [ordered]@{
        'system.txt'   = { Get-CimInstance Win32_OperatingSystem | Format-List Caption, BuildNumber, LastBootUpTime, TotalVisibleMemorySize, FreePhysicalMemory
            Get-TimeZone; Get-Date; Get-Volume; Get-NetIPConfiguration; Get-HotFix | Select-Object -Last 10; Get-ExecutionPolicy -List
            Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct -ErrorAction SilentlyContinue | Format-List displayName }
        'health.txt'   = { Show-Health }
        'services.txt' = { Get-CimInstance Win32_Service -Filter "Name like 'djp-vms-%'" | Format-List Name, State, StartMode, StartName, ExitCode, PathName
            Get-NetTCPConnection -State Listen | Sort-Object LocalPort | Format-Table LocalAddress, LocalPort, OwningProcess, @{ n = 'Process'; e = { (Get-Process -Id $_.OwningProcess).ProcessName } } }
        'events.txt'   = { Get-WinEvent -FilterHashtable @{ LogName = 'System', 'Application'; Level = 1, 2, 3; StartTime = (Get-Date).AddDays(-2) } -MaxEvents 300 | Format-List TimeCreated, ProviderName, Id, Message }
        'building.txt' = { VmsAdmin check-building }
        'env.txt'      = { Get-Content .env }
        'logs.txt'     = { Save-Logs '72'; Get-ChildItem (Join-Path $LogDir 'export') -File | Sort-Object LastWriteTime | Select-Object -Last 1 | Get-Content }
    }
    $ErrorActionPreference = 'Continue'   # one part that fails must not cost the others
    foreach ($k in $steps.Keys) {
        Write-Host "      $k"
        $text = try { & $steps[$k] *>&1 | Out-String -Width 300 } catch { "could not collect: $_" }
        $text = $text -replace '(?im)^(\s*\w*(PASSWORD|SECRET|_KEY|TOKEN)\w*\s*=).+$', '$1***' -replace '(://[^:/@\s]+:)[^@\s]+@', '$1***@' `
            -replace '(kiosk_|vmsapi_)[A-Za-z0-9_-]{20,}', '$1***'
        Set-Content (Join-Path $work $k) $text -Encoding UTF8
    }
    $ErrorActionPreference = 'Stop'
    Compress-Archive "$work\*" "$work.zip" -Force
    Remove-Item $work -Recurse -Force
    Say "Support file: $work.zip"
}

# --- Runtime: unpacked from the offline bundle -------------------------------------------------------------------
function Need([string]$pattern) {
    $f = Get-ChildItem $Offline -Filter $pattern -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $f) { Fail "offline\$pattern is missing: install from the offline bundle (deploy/OFFLINE.md)" }
    return $f.FullName
}

# tar.exe (built into Windows) reads zip and nupkg files and is much faster than Expand-Archive.
function Unpack([string]$archive, [string]$dir, [string[]]$extra = @()) {
    $mark = Join-Path $dir '.unpacked-from'
    if ((Test-Path $mark) -and ((Get-Content $mark) -eq (Split-Path $archive -Leaf))) { return }
    if (Test-Path $dir) { Remove-Item $dir -Recurse -Force }
    New-Item -ItemType Directory -Force $dir | Out-Null
    Say "Unpacking $(Split-Path $archive -Leaf)"
    Run tar.exe -xf $archive -C $dir @extra
    Set-Content $mark (Split-Path $archive -Leaf)
}

function Install-Runtime {
    $vc = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64' -ErrorAction SilentlyContinue
    if (-not ($vc -and $vc.Installed)) {
        Say 'Installing the Visual C++ runtime (PostgreSQL and the OCR need it)'
        $p = Start-Process (Need 'vc_redist.x64.exe') -ArgumentList '/install', '/quiet', '/norestart' -Wait -PassThru
        if ($p.ExitCode -notin 0, 1638, 3010) { Fail "Visual C++ runtime setup failed (exit $($p.ExitCode))" }
    }
    # The zip also holds pgAdmin, StackBuilder and debug symbols: the server needs none of them.
    Unpack (Need 'postgresql-*-windows-x64-binaries.zip') (Join-Path $Runtime 'pg') `
        @('--exclude', 'pgsql/pgAdmin 4', '--exclude', 'pgsql/StackBuilder', '--exclude', 'pgsql/symbols', '--exclude', 'pgsql/doc')
    & icacls (Join-Path $Runtime 'pg') /grant '*S-1-5-20:(OI)(CI)RX' | Out-Null   # NetworkService runs PostgreSQL
    if ($LASTEXITCODE -ne 0) { Fail 'Could not give the database service access to its program folder' }
    Unpack (Need 'python-*.nupkg') (Join-Path $Runtime 'python')
    Unpack (Need 'caddy_*_windows_amd64.zip') (Join-Path $Runtime 'caddy')

    Say 'Installing the API packages'
    $ErrorActionPreference = 'Continue'
    & $Python -m pip --version 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { Run $Python -m ensurepip --default-pip }
    $ErrorActionPreference = 'Stop'
    Run $Python -m pip install --quiet --no-index --no-warn-script-location --disable-pip-version-check `
        --find-links (Join-Path $Offline 'wheels') -r (Need 'requirements-windows.txt')
    # The OCR loads onnxruntime and OpenCV: a missing Visual C++ runtime shows up here, not at the first scan.
    Run $Python -c 'import rapidocr_onnxruntime, psycopg, paramiko'
}

# --- Database -----------------------------------------------------------------------------------------------------
function Init-Database {
    $pgdata = Join-Path (DataDir) 'pgdata'
    if (Test-Path (Join-Path $pgdata 'PG_VERSION')) { return }
    New-Item -ItemType Directory -Force (DataDir) | Out-Null
    Lock-Path (DataDir) @('*S-1-5-20')   # NetworkService runs PostgreSQL
    Say "Creating the database in $pgdata"
    $pw = Join-Path (DataDir) 'initdb.pw'
    Set-Content $pw (EnvValue 'VMS_DB_MIGRATION_PASSWORD') -Encoding ASCII -NoNewline
    # C collation, as the Linux image had (musl): names sort the same after a move.
    try { Run (Join-Path $PgBin 'initdb.exe') -D $pgdata -U vms "--pwfile=$pw" -E UTF8 --locale=C -A scram-sha-256 }
    finally { Remove-Item $pw -Force -ErrorAction SilentlyContinue }
    # localhost only (initdb's default); logs kept 7 days in pgdata\log.
    Add-Content (Join-Path $pgdata 'postgresql.conf') @"

# DJP VMS
listen_addresses = 'localhost'
port = $(EnvValue 'VMS_DB_PORT' '5432')
logging_collector = on
log_filename = 'postgresql-%a.log'
log_truncate_on_rotation = on
log_timezone = 'Asia/Jakarta'
timezone = 'Asia/Jakarta'
"@
    $script:NewDatabase = $true
}

function Register-Database {
    if (Get-Service $DbSvc -ErrorAction SilentlyContinue) {
        $path = (Get-CimInstance Win32_Service -Filter "Name='$DbSvc'").PathName
        if ($path -like "*$PgBin*") { return }
        Run sc.exe delete $DbSvc   # registered by an older install folder
        Start-Sleep -Seconds 2
    }
    # The command line `pg_ctl register` would write; register itself fails here with error 1783 (seen on Windows 11).
    $bin = "`"$(Join-Path $PgBin 'pg_ctl.exe')`" runservice -N `"$DbSvc`" -D `"$(Join-Path (DataDir) 'pgdata')`" -w"
    New-Service -Name $DbSvc -BinaryPathName $bin -DisplayName 'DJP VMS database (PostgreSQL)' -StartupType Automatic | Out-Null
    # NetworkService, not LocalSystem: the database needs no more rights.
    $r = Get-CimInstance Win32_Service -Filter "Name='$DbSvc'" |
        Invoke-CimMethod -MethodName Change -Arguments @{ StartName = 'NT AUTHORITY\NetworkService'; StartPassword = '' }
    if ($r.ReturnValue -ne 0) { Fail "Could not set the database service account (Win32_Service.Change $($r.ReturnValue))" }
    Run sc.exe failure $DbSvc reset= 3600 actions= restart/10000/restart/10000/restart/60000
}

function Wait-Database([int]$Seconds = 60) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ($true) {
        & (Join-Path $PgBin 'pg_isready.exe') -h 127.0.0.1 -p (EnvValue 'VMS_DB_PORT' '5432') -q
        if ($LASTEXITCODE -eq 0) { return }
        if ((Get-Date) -gt $deadline) { Fail "The database does not answer after $Seconds s: see $(DataDir)\pgdata\log" }
        Start-Sleep -Seconds 1
    }
}

function Create-AppRole {
    # initdb makes only the postgres database (the Docker image also made vms)
    $exists = Sql "select count(*) from pg_database where datname = 'vms'" 'postgres'
    if ("$exists".Trim() -eq '0') { Pg createdb vms }
    # The API connects as vms_app: no UPDATE/DELETE on the audit log (granted by the migrations).
    $pw = EnvValue 'VMS_DB_PASSWORD'
    Sql "DO `$`$BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'vms_app') THEN CREATE ROLE vms_app LOGIN; END IF; END`$`$; ALTER ROLE vms_app PASSWORD '$pw';" | Out-Null
}

# --- Services -----------------------------------------------------------------------------------------------------
# WinSW (offline\WinSW-x64.exe) runs a program as a Windows service: one renamed copy per service, with an XML file
# of the same name beside it. Started at boot, restarted when it stops, its output rolled at 10 MB x 10 files.
function Register-WinSW([string]$id, [string]$name, [string]$exe, [string]$arguments, [hashtable]$envs, [string]$depend) {
    New-Item -ItemType Directory -Force $Services | Out-Null
    $wrapper = Join-Path $Services "$id.exe"
    if (Get-Service $id -ErrorAction SilentlyContinue) {
        Stop-Service $id -Force -ErrorAction SilentlyContinue
        $old = (Get-CimInstance Win32_Service -Filter "Name='$id'").PathName.Trim('"')
        & $old uninstall | Out-Null
        if ($LASTEXITCODE) { Run sc.exe delete $id }
        Start-Sleep -Seconds 2
    }
    Copy-Item (Need 'WinSW-x64.exe') $wrapper -Force
    $esc = { param($s) [Security.SecurityElement]::Escape($s) }
    $envXml = ($envs.GetEnumerator() | Sort-Object Name | ForEach-Object { "  <env name=`"$($_.Name)`" value=`"$(& $esc $_.Value)`"/>" }) -join "`r`n"
    $dependXml = $(if ($depend) { "  <depend>$depend</depend>" } else { '' })
    Set-Content -Encoding UTF8 (Join-Path $Services "$id.xml") @"
<service>
  <id>$id</id>
  <name>$name</name>
  <description>$name. Control: $(& $esc $App)\tools.cmd</description>
  <executable>$(& $esc $exe)</executable>
  <arguments>$(& $esc $arguments)</arguments>
  <workingdirectory>$(& $esc $PSScriptRoot)</workingdirectory>
$envXml
$dependXml
  <startmode>Automatic</startmode>
  <onfailure action="restart" delay="10 sec"/>
  <resetfailure>1 hour</resetfailure>
  <stoptimeout>20 sec</stoptimeout>
  <logpath>$(& $esc $LogDir)</logpath>
  <log mode="roll-by-size"><sizeThreshold>10240</sizeThreshold><keepFiles>10</keepFiles></log>
</service>
"@
    Run $wrapper install
}

function Register-Services {
    $backend = Join-Path $App 'backend'
    $data = DataDir
    # Behind Caddy on the same server: the API listens on localhost only and trusts Caddy's X-Forwarded-* headers.
    # One process: a second uvicorn worker on Windows failed to share the socket at boot (WinError 10022). Scans run in
    # its thread pool, which is enough for a few kiosks. SelectorEventLoop: psycopg's async connection (admin live
    # updates, app/events.py) refuses the ProactorEventLoop uvicorn picks on Windows.
    Register-WinSW $ApiSvc 'DJP VMS API' $Python `
        '-m uvicorn app.main:create_app --factory --loop asyncio:SelectorEventLoop --host 127.0.0.1 --port 8000 --proxy-headers --forwarded-allow-ips 127.0.0.1' `
        @{ PYTHONPATH = $backend; PYTHONUNBUFFERED = '1' } $DbSvc
    # Forward slashes: Caddyfile values; Windows accepts them in paths.
    $fwd = { param($p) $p.Replace('\', '/') }
    Register-WinSW $WebSvc 'DJP VMS web (Caddy)' (Join-Path $Runtime 'caddy\caddy.exe') `
        "run --config `"$(Join-Path $PSScriptRoot 'Caddyfile')`" --adapter caddyfile" `
        @{
            VMS_SITE_ADDRESS = EnvValue 'VMS_SITE_ADDRESS' 'localhost'
            VMS_DEFAULT_SNI = EnvValue 'VMS_DEFAULT_SNI' 'localhost'
            VMS_API_UPSTREAM = '127.0.0.1:8000'
            VMS_WEB_ROOT = & $fwd (Join-Path $App 'web')
            XDG_DATA_HOME = & $fwd $data   # Caddy keeps its local CA in <data>\caddy: back it up
            VMS_CA_DIR = & $fwd (Join-Path $data 'caddy\pki\authorities\local')
        } $ApiSvc
    if (-not (Get-NetFirewallRule -DisplayName $FirewallRule -ErrorAction SilentlyContinue)) {
        New-NetFirewallRule -DisplayName $FirewallRule -Direction Inbound -Protocol TCP -LocalPort 80, 443 -Action Allow | Out-Null
    }
    Say 'Services registered: start at boot, restart on failure'
}

function Wait-Api([int]$Seconds = 120) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ($true) {
        try { return (Invoke-RestMethod 'http://127.0.0.1:8000/api/version' -TimeoutSec 3) } catch { }
        if ((Get-Date) -gt $deadline) { Fail "The API does not answer after $Seconds s: see $LogDir\$ApiSvc.err.log" }
        Start-Sleep -Seconds 2
    }
}

function Start-Stack {
    Start-Service $DbSvc
    Wait-Database
    # Brings the schema to this version's head; the API refuses to start on an older schema.
    Say 'Updating the database schema'
    VmsAdmin migrate
    Start-Service $ApiSvc
    $v = Wait-Api
    # Caddy issues a new 12-hour certificate from its CA at start. One made while the clock was wrong would be kept, and refused
    # by every browser, until that clock time is reached.
    if ((Get-Service $WebSvc).Status -ne 'Running') { Remove-Item (Join-Path (DataDir) 'caddy\certificates\local') -Recurse -Force -ErrorAction SilentlyContinue }
    Start-Service $WebSvc
    Say "DJP VMS is running (version $($v.version))"
}

function Stop-Stack {
    foreach ($s in $WebSvc, $ApiSvc, $DbSvc) { if (Get-Service $s -ErrorAction SilentlyContinue) { Stop-Service $s -Force } }
    Say 'DJP VMS stopped (data kept)'
}

function Get-CaRoot {
    $crt = Join-Path (DataDir) 'caddy\pki\authorities\local\root.crt'
    for ($i = 0; $i -lt 30 -and -not (Test-Path $crt); $i++) { Start-Sleep -Seconds 2 }
    if (-not (Test-Path $crt)) { return $null }
    $cert = New-Object Security.Cryptography.X509Certificates.X509Certificate2($crt)
    $hash = [Security.Cryptography.SHA256]::Create().ComputeHash($cert.RawData)
    return [pscustomobject]@{ Path = $crt; Sha256 = [BitConverter]::ToString($hash).Replace('-', '') }
}

function New-KioskToken([string]$name) {
    $out = VmsAdmin create-kiosk --name $name
    $token = ([regex]::Match("$out", 'kiosk_[A-Za-z0-9_-]+')).Value
    Write-Host ''
    Write-Host "Kiosk token for '$name' (shown once; the kiosk installer asks for it):" -ForegroundColor Green
    Write-Host "  $token" -ForegroundColor White
    Log "kiosk token created for '$name'"
}

# Runs nightly; `backup -IfDue` decides between monthly and daily, so a server that was off on the 1st catches up.
# SYSTEM reads .env and writes the backup folder.
function Register-BackupTask {
    $script = Join-Path $PSScriptRoot 'vms.ps1'
    $taskLog = Join-Path $LogDir 'task.log'
    $action = New-ScheduledTaskAction -Execute 'cmd.exe' -WorkingDirectory $PSScriptRoot `
        -Argument "/c powershell.exe -NoProfile -ExecutionPolicy Bypass -Command `"& '$script' backup -IfDue; exit `$LASTEXITCODE`" >> `"$taskLog`" 2>&1"
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -ExecutionTimeLimit (New-TimeSpan -Hours 3) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 10)
    $principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
    Register-ScheduledTask -TaskName $TaskBackup -Action $action -Trigger (New-ScheduledTaskTrigger -Daily -At '02:00') `
        -Settings $settings -Principal $principal -Description 'Nightly DJP VMS backup (database, media, CA).' -Force | Out-Null
    Unregister-ScheduledTask -TaskName 'DJP VMS - Monthly backup' -Confirm:$false -ErrorAction SilentlyContinue   # its name until 0.4.0
    $root = BackupRoot
    New-Item -ItemType Directory -Force $root | Out-Null
    Lock-Path $root
    # Logs hold IP addresses and request paths (save-logs): administrators and SYSTEM only.
    New-Item -ItemType Directory -Force $LogDir | Out-Null
    Lock-Path $LogDir
    Say "Backup task registered: '$TaskBackup' (every night at 02:00)"
}

# WinSW restarts the API only when it exits, not when it hangs (e.g. a stalled request holding every thread).
# Every 5 minutes: two failed /api/version probes 30 s apart restart the API service.
function Register-WatchdogTask {
    $script = Join-Path $PSScriptRoot 'vms.ps1'
    $taskLog = Join-Path $LogDir 'task.log'
    $action = New-ScheduledTaskAction -Execute 'cmd.exe' -WorkingDirectory $PSScriptRoot `
        -Argument "/c powershell.exe -NoProfile -ExecutionPolicy Bypass -Command `"& '$script' watchdog`" >> `"$taskLog`" 2>&1"
    $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5)
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -ExecutionTimeLimit (New-TimeSpan -Minutes 4) -MultipleInstances IgnoreNew
    $principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
    Register-ScheduledTask -TaskName $TaskWatchdog -Action $action -Trigger $trigger -Settings $settings `
        -Principal $principal -Description 'Restarts the DJP VMS API when it stops answering.' -Force | Out-Null
    Say "Watchdog task registered: '$TaskWatchdog' (every 5 minutes)"
}

function Watchdog {
    if ((Get-Service $ApiSvc -ErrorAction SilentlyContinue).Status -ne 'Running') { return }   # stopped on purpose, or WinSW's job
    foreach ($try in 1..2) {
        try { Invoke-RestMethod 'http://127.0.0.1:8000/api/version' -TimeoutSec 10 | Out-Null; return } catch { }
        if ($try -eq 1) { Start-Sleep -Seconds 30 }
    }
    Log 'watchdog: API did not answer /api/version twice, restarting it'
    Restart-Service $ApiSvc -Force   # -Force: the web service depends on the API and restarts with it
}

# Runs in the bundle: checks the server, puts the program in $App, then the installed copy does the rest.
function Install-FromBundle {
    Assert-Admin
    if (-not $Bundle) { Fail 'Run install.cmd from the offline bundle (USB disk or copy): the installed program does not hold the installers.' }
    Say 'Checking this server'
    Preflight
    if ($script:Bad) { Fail "$($script:Bad) problem(s) above. Nothing was changed: fix them, then run install again." }
    foreach ($f in 'web\index.html', 'backend\app\main.pyc') { if (-not (Test-Path (Join-Path $Offline $f))) { Fail "offline\$f is missing from the bundle." } }
    Stop-Stack   # an update replaces files the running services hold open
    Say "Copying the program to $App"
    Lock-App
    foreach ($d in 'backend', 'web') {
        if (Test-Path "$App\$d") { Remove-Item "$App\$d" -Recurse -Force }   # no file of an older version stays behind
        Copy-Item (Join-Path $Offline $d) "$App\$d" -Recurse
    }
    foreach ($f in 'vms.ps1', 'start.cmd', 'stop.cmd', 'tools.cmd', 'Caddyfile', '.env.example', '..\..\VERSION') { Copy-Item (Join-Path $PSScriptRoot $f) $App -Force }
    Get-ChildItem $App -Recurse -File | Where-Object IsReadOnly | ForEach-Object { $_.IsReadOnly = $false }   # copied from a DVD or ISO
    & "$App\vms.ps1" install -From $PSScriptRoot
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}

function Install {
    Assert-Admin
    if (Test-Path .env) {
        Say '.env exists, keeping it'
    } elseif ($old = Old-Install) {
        if (-not (Test-Path "$old\.env")) { Fail "The previous install in $old has no .env: put it back (its passwords match the database), then run install again." }
        Copy-Item "$old\.env" .env; Lock-Path .env; Say "Copied .env from the previous install ($old)"
        if (Test-Path "$old\building-keys\building_sftp_key") {
            New-Item -ItemType Directory -Force building-keys | Out-Null; Lock-Path building-keys
            Copy-Item "$old\building-keys\building_sftp_key" building-keys -Force
            Set-EnvValue 'VMS_BUILDING_SFTP_KEY_PATH' (Join-Path $App 'building-keys\building_sftp_key')
        }
    } else {
        New-EnvFile
        # New secrets would not match an existing database: its passwords are set when it is created.
        if (Test-Path (Join-Path (DataDir) 'pgdata\PG_VERSION')) {
            Remove-Item .env
            Fail "A database exists in $(DataDir)\pgdata but .env is missing. Put the old .env back (its passwords match the database), then run install again."
        }
    }
    if (-not (EnvValue 'VMS_SETTINGS_KEY')) { Set-EnvValue 'VMS_SETTINGS_KEY' (New-Secret); Say 'Added VMS_SETTINGS_KEY to .env' }

    Install-Runtime
    Init-Database
    Register-Database
    Start-Service $DbSvc
    Wait-Database
    Create-AppRole
    New-Item -ItemType Directory -Force (EnvValue 'VMS_MEDIA_DIR' (Join-Path (DataDir) 'media')) | Out-Null
    Register-Services
    if ((EnvValue 'VMS_BUILDING_DB_URL') -match '@([^:/@]+):(\d+)/') { Set-BuildingFirewall $Matches[1] $Matches[2] }
    Start-Stack
    VmsAdmin seed

    $admin = Read-Host 'Admin username [admin]'
    if (-not $admin) { $admin = 'admin' }
    if ($admin -notmatch '^[A-Za-z0-9._-]{3,100}$') { Fail 'Username: 3-100 letters, digits, dot, dash or underscore.' }
    if ("$(Sql "select count(*) from app_user where username = '$admin'")".Trim() -ne '0') {
        Say "User '$admin' exists, skipping"
    } else {
        $env:VMS_NEW_PASSWORD = Read-Password "Password for '$admin'"
        try { VmsAdmin create-user --username $admin --name Administrator --role SUPER_ADMIN }
        finally { Remove-Item Env:VMS_NEW_PASSWORD }
    }

    $kiosk = Read-Host 'Create a kiosk token now? Kiosk name, or Enter to skip [skip]'
    if ($kiosk) { New-KioskToken $kiosk }

    Register-BackupTask
    Register-WatchdogTask

    $ca = Get-CaRoot
    $site = (EnvValue 'VMS_SITE_ADDRESS').Split(',')[0].Trim()
    Write-Host ''
    Write-Host 'Installed.' -ForegroundColor Green
    Write-Host "  Admin:        https://$site/admin"
    Write-Host "  Kiosk:        https://$site/  (each kiosk PC: deploy/kiosk-linux/install.sh or deploy/kiosk-windows/install.cmd)"
    Write-Host "  CA root:      https://$site/vms-root.crt"
    if ($ca) { Write-Host "  CA SHA-256:   $($ca.Sha256)  (the kiosk installer prints the same value)" }
    Write-Host "  Data:         $(DataDir)"
    Write-Host "  Backups:      $(BackupRoot) (every night: last $(EnvValue 'BACKUP_KEEP_DAILY' '14') daily, $(EnvValue 'BACKUP_KEEP' '12') monthly)"
    Write-Host "  Program:      $App (start.cmd, stop.cmd, tools.cmd; or .\vms.ps1 help in that folder)"
    Write-Host '  The install folder (bundle) is not used any more: delete it from this server, keep the USB disk for updates.'
    Write-Host "  Copy $App\.env to a safe place off this server: without it a new install cannot open the database." -ForegroundColor Yellow
    Log 'install finished'
}

function Show-Status {
    Get-Service $DbSvc, $ApiSvc, $WebSvc -ErrorAction SilentlyContinue |
        ForEach-Object { Write-Host ("{0,-12} {1,-8} {2}" -f $_.Name, $_.Status, $_.DisplayName) -ForegroundColor $(if ($_.Status -eq 'Running') { 'Gray' } else { 'Red' }) }
    Write-Host ''
    try { $v = Invoke-RestMethod 'http://127.0.0.1:8000/api/version' -TimeoutSec 3; Write-Host "API: version $($v.version), schema $($v.schema_revision)" -ForegroundColor Green }
    catch { Write-Host 'API: not answering' -ForegroundColor Red }
    Write-Host ''
    Get-ScheduledTask -TaskName 'DJP VMS*' -ErrorAction SilentlyContinue | ForEach-Object {
        $i = $_ | Get-ScheduledTaskInfo
        Write-Host ("Task '{0}': {1}, last run {2} (result {3}), next {4}" -f $_.TaskName, $_.State, $i.LastRunTime, $i.LastTaskResult, $i.NextRunTime)
    }
    $root = BackupRoot
    Write-Host ''
    Write-Host "Last backups in ${root}:"
    Get-ChildItem $root -Directory -ErrorAction SilentlyContinue | Sort-Object Name -Descending | Select-Object -First 5 |
        ForEach-Object { Write-Host "  $($_.Name)" }
}

function Backup([string]$kind = 'manual') {
    $root = BackupRoot
    $keep = @{ monthly = [int](EnvValue 'BACKUP_KEEP' '12'); daily = [int](EnvValue 'BACKUP_KEEP_DAILY' '14') }
    if ($IfDue) {
        $have = @(Get-ChildItem $root -Directory -ErrorAction SilentlyContinue | ForEach-Object Name)
        $today = Get-Date -Format 'yyyy-MM-dd'
        if ($have -match "^${today}_\d{4}_(monthly|daily)$") { Log "the backup of $today exists"; return }
        $kind = $(if ($have -match "^$($today.Substring(0, 7))-\d\d_\d{4}_monthly$") { 'daily' } else { 'monthly' })
    }
    Start-Service $DbSvc   # the only service a backup needs; api and web may stay stopped
    Wait-Database
    if (-not (Test-Path $root)) { New-Item -ItemType Directory -Force $root | Out-Null; Lock-Path $root }
    $dir = Join-Path $root ("{0}_{1}" -f (Get-Date -Format 'yyyy-MM-dd_HHmm'), $kind)
    # Never an existing folder: a second backup in the same minute took the first one's folder, and its clean-up on
    # failure deleted that backup (seen in the 2026-12-31 rehearsal). Seconds make the name unique.
    if (Test-Path $dir) { $dir = Join-Path $root ("{0}_{1}" -f (Get-Date -Format 'yyyy-MM-dd_HHmmss'), $kind) }
    if (Test-Path $dir) { Fail "Backup folder $dir exists already: try again in a second" }
    New-Item -ItemType Directory $dir | Out-Null
    Say "Backing up to $dir"
    $data = DataDir
    try {
        Pg pg_dump -d vms -Fc -f "$dir\db.dump"
        Run (Join-Path $PgBin 'pg_restore.exe') --list "$dir\db.dump" | Out-Null   # proves the dump is readable
        # Photos only in monthly, manual and pre-restore backups: a full copy every night filled the disk in 2-3 years.
        if ($kind -ne 'daily') { Run tar.exe -czf "$dir\media.tgz" -C (EnvValue 'VMS_MEDIA_DIR' "$data\media") . }
        if (Test-Path "$data\caddy\pki") { Run tar.exe -czf "$dir\caddy-ca.tgz" -C "$data\caddy" pki }
        Get-ChildItem $dir -File | Get-FileHash -Algorithm SHA256 |
            ForEach-Object { "$($_.Hash)  $(Split-Path $_.Path -Leaf)" } | Set-Content -Encoding ASCII (Join-Path $dir 'SHA256SUMS')
    } catch {
        # A partial backup is useless and may hold personal data: remove it; the next nightly run retries.
        Remove-Item $dir -Recurse -Force -ErrorAction SilentlyContinue
        Fail "Backup failed: $_"
    }
    $size = '{0:N1} MB' -f ((Get-ChildItem $dir -File | Measure-Object Length -Sum).Sum / 1MB)
    Say "Backup done ($size)"
    if ($keep.ContainsKey($kind)) {
        # Only the nightly backups rotate; manual and pre-restore backups stay until someone deletes them.
        Get-ChildItem $root -Directory -Filter "*_$kind" | Sort-Object Name -Descending | Select-Object -Skip $keep[$kind] |
            ForEach-Object { Say "Removing old backup $($_.Name)"; Remove-Item $_.FullName -Recurse -Force }
    }
}

# Reports hold usernames, IP addresses and visitor counts: the folder gets the same access limits as backups.
function Report([string]$kind, [string]$month) {
    if (-not $month) { $month = (Get-Date).AddMonths(-1).ToString('yyyy-MM') }
    if ($month -notmatch '^\d{4}-(0[1-9]|1[0-2])$') { Fail "Month must look like 2026-11, not '$month'" }
    $dir = Join-Path $App 'reports'
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Force $dir | Out-Null; Lock-Path $dir }
    $name = $(if ($kind -eq 'maintenance') { "laporan-pemeliharaan-$month.xlsx" } else { "laporan-keamanan-$month.xlsx" })
    VmsAdmin "$kind-report" --month $month --out (Join-Path $dir $name)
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

# WinSW writes each service's stdout and stderr to logs\<service>.out.log / .err.log.
function Service-Logs([string]$svc) { return @("$LogDir\$svc.out.log", "$LogDir\$svc.err.log") | Where-Object { Test-Path $_ } }

function Watch-ApiLog([switch]$ErrorsOnly) {
    Write-Host "Following the API log$(if ($ErrorsOnly) { ' (errors only)' }). Close the window or press Ctrl+C to stop." -ForegroundColor Cyan
    Get-Content (Service-Logs $ApiSvc) -Tail 200 -Wait | ForEach-Object {
        if (-not $ErrorsOnly -or $_ -match '"level": "(ERROR|CRITICAL)"' -or $_ -match '"status": 5\d\d') { Show-LogLine $_ }
    }
}

function Watch-Log([string]$name) {
    $svc = @{ api = $ApiSvc; web = $WebSvc; db = $DbSvc }[$(if ($name) { $name } else { 'api' })]
    if (-not $svc) { Fail "Log name: api, web or db, not '$name'" }
    if ($svc -eq $DbSvc) {
        $f = Get-ChildItem (Join-Path (DataDir) 'pgdata\log') -File | Sort-Object LastWriteTime -Descending | Select-Object -First 1
        Get-Content $f.FullName -Tail 200 -Wait
    } else { Get-Content (Service-Logs $svc) -Tail 200 -Wait }
}

# Logs hold IP addresses and request paths: kept under logs\, which only administrators read.
function Save-Logs([string]$hours) {
    if (-not $hours) { $hours = '24' }
    if ($hours -notmatch '^\d{1,4}$') { Fail "Hours must be a number, not '$hours'" }
    $since = (Get-Date).AddHours(-[int]$hours)
    $dir = Join-Path $LogDir 'export'
    New-Item -ItemType Directory -Force $dir | Out-Null
    $file = Join-Path $dir ("vms-logs_{0}_last-{1}h.txt" -f (Get-Date -Format 'yyyy-MM-dd_HHmm'), $hours)
    $files = @(Get-ChildItem $LogDir -File -Filter '*.log*') + @(Get-ChildItem (Join-Path (DataDir) 'pgdata\log') -File -ErrorAction SilentlyContinue)
    # shortcut: whole files changed in the window, not only their lines from it; enough for a ticket
    $files | Where-Object { $_.LastWriteTime -ge $since } | Sort-Object FullName | ForEach-Object {
        Add-Content -Encoding UTF8 $file "===== $($_.FullName)"
        Get-Content $_.FullName | Add-Content -Encoding UTF8 $file
    }
    if (-not (Test-Path $file)) { Say "No log changed in the last $hours h"; return }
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
    $root = BackupRoot
    $last = Get-ChildItem $root -Directory -ErrorAction SilentlyContinue | Sort-Object CreationTime -Descending | Select-Object -First 1
    Write-Host ''
    if ($last) {
        $days = [int]((Get-Date) - $last.CreationTime).TotalDays
        $color = $(if ($days -gt 2) { 'Red' } else { 'Gray' })  # nightly: over 2 days means one was missed
        Write-Host "Newest backup: $($last.Name) ($days days old)" -ForegroundColor $color
    } else {
        Write-Host "No backup in $root yet" -ForegroundColor Red
    }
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
    try { Sql $sql | ForEach-Object { Write-Host $_ } } catch { Write-Host 'Database: not answering' -ForegroundColor Red }
}

# Live logs open in their own window: Ctrl+C there would otherwise close the menu too. -Command, not -File: see
# install.cmd.
function Open-Window([string]$cmd) {
    Start-Process powershell.exe -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-NoExit', '-Command', "`"& '$PSCommandPath' $cmd`"")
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
        '13' = 'Support file: logs and settings in one zip, to take home after a problem'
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
                '8' { $d = Join-Path $App 'reports'; New-Item -ItemType Directory -Force $d | Out-Null; Invoke-Item $d }
                '9' { Invoke-Item (BackupRoot) }
                '10' { Stop-Stack; Start-Stack }
                '11' { Test-Building }
                '12' { Set-Building }
                '13' { Support }
                default { Write-Host "No option '$choice'" -ForegroundColor Yellow }
            }
        } catch {
            Write-Host "ERROR: $_" -ForegroundColor Red
        }
        Read-Host 'Press Enter to return to the menu' | Out-Null
    }
}

function Test-Building {
    try { VmsAdmin check-building; Say 'Kartu Visitor connection OK' }
    catch { Warn 'Kartu Visitor connection has a problem (see FAIL above)'; return }
    # Their table layout (column names, no rows): the building DB is reachable only from here, so take this file home.
    $dir = Join-Path $App 'reports'
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Force $dir | Out-Null; Lock-Path $dir }
    $file = Join-Path $dir "building-layout-$(Get-Date -Format yyyy-MM-dd).tsv"
    try { VmsAdmin building-layout | Set-Content -Path $file -Encoding UTF8; Say "Table layout saved: $file" }
    catch { Warn 'Could not read the table layout' }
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
    Write-Host 'Images: http = their web server serves the paths; file = a shared folder; inline = the database'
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
        'file' { Ask-EnvValues @(, @('VMS_BUILDING_MEDIA_DIR', 'Folder that holds their dir_uploads folder, e.g. \\10.0.0.20\vms or D:\BuildingMedia')) }
        'sftp' {
            Ask-EnvValues @(
                @('VMS_BUILDING_SFTP_HOST', 'SFTP host (empty = the database host)'),
                @('VMS_BUILDING_SFTP_PORT', 'SFTP port'),
                @('VMS_BUILDING_SFTP_USER', 'SFTP user (read-only account)'),
                @('VMS_BUILDING_SFTP_DIR', 'Folder on their server that holds their dir_uploads folder, e.g. /var/www/html'))
            $pw = Read-Host 'SFTP password, or the key passphrase (Enter keeps the current one)' -AsSecureString
            $plain = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($pw))
            if ($plain -match "'") { Warn "A password with ' cannot be stored in .env: not changed" }
            elseif ($plain) { Set-EnvValue 'VMS_BUILDING_SFTP_PASSWORD' "'$plain'" }  # quoted: kept exactly as typed
            $cur = EnvValue 'VMS_BUILDING_SFTP_KEY_PATH'
            $key = Read-Host "Private key file (OpenSSH format; empty = password login) [$cur]  (type - to clear)"
            if ($key -eq '-') { Set-EnvValue 'VMS_BUILDING_SFTP_KEY_PATH' '' }
            elseif ($key) {
                if (-not (Test-Path $key -PathType Leaf)) { Fail "No such file: $key" }
                New-Item -ItemType Directory -Force building-keys | Out-Null
                Lock-Path building-keys
                Copy-Item $key building-keys\building_sftp_key -Force
                Set-EnvValue 'VMS_BUILDING_SFTP_KEY_PATH' (Join-Path $PSScriptRoot 'building-keys\building_sftp_key')
            }
            Ask-EnvValues @(, @('VMS_BUILDING_SFTP_HOST_KEY', 'Server key to pin, SHA256:... (check-building shows it; empty = not pinned)'))
        }
    }
}

# Windows allows outgoing traffic by default; a hardened server may not. Only the building server's ports are opened.
function Set-BuildingFirewall([string]$dbHost, [string]$port) {
    Remove-NetFirewallRule -DisplayName $FirewallOut -ErrorAction SilentlyContinue
    if (-not $dbHost) { return }
    $mode = EnvValue 'VMS_BUILDING_MEDIA_MODE' 'http'
    $ports = @($port) + @(switch ($mode) { 'http' { '80', '443' } 'file' { '445' } 'sftp' { EnvValue 'VMS_BUILDING_SFTP_PORT' '22' } })
    $hosts = @($dbHost, (EnvValue 'VMS_BUILDING_SFTP_HOST') | Where-Object { $_ })
    # A rule takes addresses, not names; http and file may point at another machine.
    $to = $(if ($mode -in 'http', 'file' -or ($hosts -notmatch '^\d+(\.\d+){3}$')) { 'Any' } else { $hosts | Select-Object -Unique })
    New-NetFirewallRule -DisplayName $FirewallOut -Direction Outbound -Protocol TCP -RemotePort ($ports | Select-Object -Unique) -RemoteAddress $to -Action Allow | Out-Null
}

# The vendor gives host, database, a SELECT-only account and the image URL; check-building then lists the area and
# instansi codes seen today, so the filters can be set from real values (docs/building-db.md).
function Set-Building {
    if (-not (Test-Path .env)) { Fail 'No .env yet: run install first.' }
    Write-Host 'Kartu Visitor: connection to the building-floor VMS database (read only). Enter keeps the current value.'
    Write-Host 'Type - as the host to turn Kartu Visitor off.'
    $url = EnvValue 'VMS_BUILDING_DB_URL'
    $m = [regex]::Match($url, '^mysql\+pymysql://([^:@]*):?([^@]*)@([^:/]+):?(\d*)/([^?]+)')
    $cur = @{ user = $(if ($m.Success) { $m.Groups[1].Value } else { 'vms_ro' }); host = $(if ($m.Success) { $m.Groups[3].Value } else { '10.254.10.30' }); port = $(if ($m.Groups[4].Value) { $m.Groups[4].Value } else { '3306' }); db = $(if ($m.Groups[5].Value) { $m.Groups[5].Value } else { 'vms_kpdjpnew' }) }
    $dbHost = Read-Host "Database host or IP [$($cur.host)]"; if (-not $dbHost) { $dbHost = $cur.host } elseif ($dbHost.Trim() -eq '-') { $dbHost = '' }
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
            @('VMS_BUILDING_BADGE_PREFIX', 'Prefix shown before the typed digits on the kiosk (display only), e.g. VST-'))
        Set-BuildingImages
    }
    Set-BuildingFirewall $dbHost $port
    Log 'building settings changed'  # .env keeps its access limits: Set-Content rewrites the file in place
    Say 'Restarting the API with the new settings'
    Restart-Service $ApiSvc -Force   # -Force: the web service depends on the API and restarts with it
    Wait-Api | Out-Null
    Start-Service $WebSvc
    if ($dbHost) { Test-Building }
}

function Restore([string]$dir) {
    if (-not $dir) {
        $root = BackupRoot
        Write-Host "Usage: .\vms.ps1 restore <backup folder>. Backups in ${root}:"
        Get-ChildItem $root -Directory -ErrorAction SilentlyContinue | Sort-Object Name -Descending | ForEach-Object { Write-Host "  $($_.FullName)" }
        exit 1
    }
    $dir = (Resolve-Path $dir).Path
    if (-not (Test-Path (Join-Path $dir 'db.dump'))) { Fail "db.dump missing in $dir" }
    $withMedia = Test-Path (Join-Path $dir 'media.tgz')   # daily backups hold the database only
    $sums = Join-Path $dir 'SHA256SUMS'
    if (Test-Path $sums) {
        foreach ($line in Get-Content $sums) {
            $hash, $name = $line -split '\s+', 2
            if ((Get-FileHash (Join-Path $dir $name) -Algorithm SHA256).Hash -ne $hash) { Fail "$name is damaged (checksum mismatch)" }
        }
    }
    if ($withMedia) { Write-Host "This REPLACES the current database and media files with $dir." -ForegroundColor Yellow }
    else {
        Write-Host "This REPLACES the current database with $dir. It holds no photos: the current media files stay." -ForegroundColor Yellow
        Write-Host 'If the media folder itself was lost, restore the latest monthly backup first, then this one.' -ForegroundColor Yellow
    }
    if ((Read-Host 'Type RESTORE to continue') -cne 'RESTORE') { Fail 'Cancelled' }
    Backup 'pre-restore'   # also starts the database
    foreach ($s in $WebSvc, $ApiSvc) { Stop-Service $s -Force }
    $media = EnvValue 'VMS_MEDIA_DIR' (Join-Path (DataDir) 'media')
    try {
        Say 'Restoring database'
        Pg pg_restore -d vms --clean --if-exists --single-transaction "$dir\db.dump"
        if ($withMedia) {
            Say 'Restoring media files'
            Get-ChildItem $media -Force | Remove-Item -Recurse -Force
            Run tar.exe -xzf "$dir\media.tgz" -C $media
        }
    } catch {
        Warn "Restore failed: $_. The database step is all-or-nothing; the pre-restore backup holds the previous state."
        throw
    } finally {
        # The schema update runs again, so a backup from an older version is brought to the current schema.
        Start-Stack
    }
    Say 'Restore done. The local CA was not touched (caddy-ca.tgz holds it if the server itself is rebuilt).'
}

function Uninstall {
    Assert-Admin
    Unregister-ScheduledTask -TaskName $TaskBackup -Confirm:$false -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $TaskWatchdog -Confirm:$false -ErrorAction SilentlyContinue
    Stop-Stack
    foreach ($s in $WebSvc, $ApiSvc) {
        if (Get-Service $s -ErrorAction SilentlyContinue) { & (Join-Path $Services "$s.exe") uninstall | Out-Null }
    }
    if (Get-Service $DbSvc -ErrorAction SilentlyContinue) { Run sc.exe delete $DbSvc | Out-Null }
    Remove-NetFirewallRule -DisplayName $FirewallRule, $FirewallOut -ErrorAction SilentlyContinue
    Say 'Services, firewall rules and backup task removed'
    Write-Host "Data ($(DataDir)), .env and backups are kept. Deleting the data folder deletes every visit (irreversible)."
    Write-Host "The program folder $App also stays: it holds .env, logs and reports."
}

# In the bundle, every other command belongs to the installed copy. Before the install, `support` still runs here.
if ($Bundle -and $Command -notin 'install', 'preflight', 'help' -and (Test-Path "$App\vms.ps1")) {
    & "$App\vms.ps1" $Command $Arg -IfDue:$IfDue
    exit $LASTEXITCODE
}

try {
    if ($Command -eq 'install' -and $From) { Install; exit 0 }   # handed over by the bundle's copy, which records the screen
    switch ($Command) {
        'install' {
            # Everything on screen goes to the log too: an error by PostgreSQL, pip or Python is not in vms.log.
            New-Item -ItemType Directory -Force $LogDir | Out-Null
            Lock-Path $LogDir   # the screen shows the kiosk token
            Start-Transcript (Join-Path $LogDir 'install-screen.log') -Append | Out-Null
            $done = $false
            try { Install-FromBundle; $done = $true }
            finally {
                if (-not $done) { Write-Host 'To take the details home: .\vms.ps1 support' -ForegroundColor Yellow }
                Stop-Transcript | Out-Null
            }
        }
        'preflight' { Preflight; if ($script:Bad) { exit 1 } }
        'support' { Assert-Admin; Support }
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
        'logs' { Watch-Log $Arg }
        'backup' { Backup }
        'watchdog' { Watchdog }
        'watchdog-task' { Assert-Admin; Register-WatchdogTask }
        'restore' { Restore $Arg }
        'uninstall' { Uninstall }
        'report' { Report 'maintenance' $Arg }
        'security-report' { Report 'security' $Arg }
        'add-kiosk' { if (-not $Arg) { $Arg = Read-Host 'Kiosk name' }; New-KioskToken $Arg }
        default { Get-Help $PSCommandPath -Detailed }
    }
} catch {
    Fail "$_"
}
