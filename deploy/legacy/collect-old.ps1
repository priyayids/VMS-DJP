<#
Copies the old VMS database and its visitor photos (face + ID card) to a new folder, for deploy/legacy/migrate.sh.
Run on the OLD server (Windows Server 2012, PowerShell 3+), as Administrator; collect-old.cmd does this on a double-click:

  powershell -ExecutionPolicy Bypass -File collect-old.ps1 -AppDir <live app folder> -Out E:\vms-old

It reads the DB login from <AppDir>\.env, dumps the database and copies <AppDir>\public\images\visitor.
It only reads: nothing on the server changes.
#>
param(
    [Parameter(Mandatory = $true)][string]$AppDir,
    [Parameter(Mandatory = $true)][string]$Out
)
$ErrorActionPreference = 'Stop'
$started = Get-Date

function Elapsed { '{0:mm\:ss}' -f ((Get-Date) - $started) }
function Step($n, $m) { Write-Host ''; Write-Host "[$n/4] $m   ($(Elapsed))" -ForegroundColor Cyan }
function Say($m) { Write-Host "    $m" }
function Die($m) { Write-Progress -Activity ' ' -Completed; Write-Host "ERROR: $m" -ForegroundColor Red; exit 1 }

# A bar at the top of the window, plus a plain line every $every items: a photo of the window shows it is moving.
function Tick($activity, $i, $total, $every) {
    if ($i % 25 -eq 0 -or $i -eq $total) { Write-Progress -Activity $activity -Status "$i of $total" -PercentComplete ([int](100 * $i / [Math]::Max(1, $total))) }
    if ($i % $every -eq 0 -or $i -eq $total) { Say ("{0,6} of {1}   ({2})" -f $i, $total, (Elapsed)) }
}

function Sha256($path) {
    $s = [IO.File]::OpenRead($path)
    try { $h = [Security.Cryptography.SHA256]::Create().ComputeHash($s) } finally { $s.Dispose() }
    -join ($h | ForEach-Object { $_.ToString('x2') })
}

function Read-Env($path) {
    $vars = @{}
    foreach ($line in [IO.File]::ReadAllLines($path)) {
        if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$') {
            $v = $matches[2]
            if ($v.Length -ge 2 -and ($v[0] -eq "'" -or $v[0] -eq '"') -and $v[-1] -eq $v[0]) { $v = $v.Substring(1, $v.Length - 2) }
            $vars[$matches[1]] = $v
        }
    }
    $vars
}

# --- 1. check the app folder ----------------------------------------------------------------------------------------
Step 1 "app: $AppDir"
$envFile = Join-Path $AppDir '.env'
$visitor = Join-Path $AppDir 'public\images\visitor'
if (-not (Test-Path -LiteralPath $envFile)) { Die "no .env in $AppDir" }
if (-not (Test-Path -LiteralPath $visitor)) { Die "no public\images\visitor in $AppDir" }
$cfg = Read-Env $envFile
foreach ($k in 'DB_NAME', 'DB_USERNAME') { if (-not $cfg[$k]) { Die "$k missing in $envFile" } }
$dbHost = if ($cfg['DB_HOSTNAME']) { $cfg['DB_HOSTNAME'] } else { '127.0.0.1' }
$dbPort = if ($cfg['DB_PORT']) { $cfg['DB_PORT'] } else { '3306' }
$files = @(Get-ChildItem -LiteralPath $visitor -Recurse -File -Force)
$newest = $files | Sort-Object LastWriteTime -Descending | Select-Object -First 1
Say "database $($cfg['DB_NAME']) on ${dbHost}:$dbPort as $($cfg['DB_USERNAME'])"
Say ("{0} visitor photos, newest {1:yyyy-MM-dd HH:mm}" -f $files.Count, $(if ($newest) { $newest.LastWriteTime } else { [datetime]::MinValue }))
if (Test-Path -LiteralPath $Out) { Die "$Out exists: choose a new folder" }
New-Item -ItemType Directory -Path $Out | Out-Null
$Out = (Resolve-Path -LiteralPath $Out).Path
$log = New-Object System.Collections.Generic.List[string]
$log.Add("collected: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz') on $env:COMPUTERNAME")
$log.Add("app: $AppDir")
$log.Add("database: $($cfg['DB_NAME']) on ${dbHost}:$dbPort as $($cfg['DB_USERNAME'])")  # never the password
if (@(Get-Process node -ErrorAction SilentlyContinue).Count -gt 0) {
    Write-Host '    NOTE: node.exe is running: visits registered during the copy may be missing.' -ForegroundColor Yellow
    $log.Add('node.exe was running during the copy')
}

# --- 2. database ----------------------------------------------------------------------------------------------------
Step 2 'dumping the database'
$cands = New-Object System.Collections.Generic.List[string]
# the running server's own bin folder first: its client matches the server version
Get-Process mysqld -ErrorAction SilentlyContinue | ForEach-Object { try { $cands.Add((Join-Path (Split-Path $_.Path) 'mysqldump.exe')) } catch {} }
foreach ($g in "$env:ProgramFiles\MySQL\*\bin\mysqldump.exe", "${env:ProgramFiles(x86)}\MySQL\*\bin\mysqldump.exe", 'C:\xampp\mysql\bin\mysqldump.exe') {
    Get-Item $g -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | ForEach-Object { $cands.Add($_.FullName) }
}
$onPath = Get-Command mysqldump.exe -ErrorAction SilentlyContinue
if ($onPath) { $cands.Add($onPath.Path) }
$dumpExe = $cands | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1
if (-not $dumpExe) { Die 'mysqldump.exe not found (looked in the running mysqld folder, Program Files\MySQL, C:\xampp, PATH)' }
$ver = (& $dumpExe --version) -join ' '
Say "mysqldump: $dumpExe"
$log.Add("mysqldump: $dumpExe ($ver)")
$sql = Join-Path $Out 'old.sql'
$dumpArgs = @("--host=$dbHost", "--port=$dbPort", "--user=$($cfg['DB_USERNAME'])", '--single-transaction',
              '--default-character-set=utf8mb4', "--result-file=$sql")
# an 8.x mysqldump asks a 5.7 server for column statistics it does not have, and fails without this
if ($ver -match 'Distrib 8\.|Ver 8\.') { $dumpArgs += '--column-statistics=0' }
$dumpArgs += $cfg['DB_NAME']
$env:MYSQL_PWD = $cfg['DB_PASSWORD']  # not on the command line, where other users can see it
try { & $dumpExe @dumpArgs } finally { Remove-Item Env:\MYSQL_PWD -ErrorAction SilentlyContinue }
if ($LASTEXITCODE -ne 0) { Die "mysqldump failed (code $LASTEXITCODE): is this the live app's .env?" }
$fs = [IO.File]::OpenRead($sql)
try { $n = [Math]::Min(300, $fs.Length); [void]$fs.Seek(-$n, 'End'); $buf = New-Object byte[] $n; [void]$fs.Read($buf, 0, $n) } finally { $fs.Dispose() }
if ([Text.Encoding]::ASCII.GetString($buf) -notmatch 'Dump completed') { Die "$sql has no 'Dump completed' line: the dump was cut off" }
$mb = [Math]::Round((Get-Item -LiteralPath $sql).Length / 1MB, 1)
Say "old.sql: $mb MB"
$log.Add("dump: old.sql, $mb MB")

# --- 3. visitor photos ----------------------------------------------------------------------------------------------
Step 3 'copying the visitor photos (face + ID card)'
$dst = Join-Path $Out 'images\visitor'
$i = 0
foreach ($f in $files) {
    $i++
    $to = Join-Path $dst $f.FullName.Substring($visitor.Length + 1)
    [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($to))
    [IO.File]::Copy($f.FullName, $to, $true)
    Tick 'copying visitor photos' $i $files.Count 250
}
Write-Progress -Activity 'copying visitor photos' -Completed
$log.Add("images\visitor: $($files.Count) files")

# --- 4. manifest and checksums --------------------------------------------------------------------------------------
Step 4 'writing checksums'
[IO.File]::WriteAllText((Join-Path $Out 'manifest.txt'), (($log -join "`r`n") + "`r`n"))
$all = @(Get-ChildItem -LiteralPath $Out -Recurse -File -Force | Sort-Object FullName)
$sums = New-Object System.Collections.Generic.List[string]
$i = 0
foreach ($f in $all) {
    $i++
    $sums.Add("$(Sha256 $f.FullName)  $($f.FullName.Substring($Out.Length + 1).Replace('\', '/'))")
    Tick 'checksums' $i $all.Count 1000
}
Write-Progress -Activity 'checksums' -Completed
# LF lines, for `sha256sum -c` on the office Linux PC
[IO.File]::WriteAllText((Join-Path $Out 'SHA256SUMS'), (($sums -join "`n") + "`n"))

Write-Host ''
$log | ForEach-Object { Say $_ }
Write-Host ''
Write-Host "DONE in $(Elapsed): $Out" -ForegroundColor Green
Say 'It holds personal data: keep it on the USB disk only and delete it after the cutover.'
exit 0
