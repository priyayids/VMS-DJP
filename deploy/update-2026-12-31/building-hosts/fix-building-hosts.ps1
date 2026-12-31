<#
Fixes Kartu Visitor error 2013 "Lost connection ... (timed out)" after the IP change: the building server's
MariaDB looks up our IP by reverse DNS and stalls. Run on the VMS server (fix-building-hosts.cmd).
Over SSH, as root on the building server: backs up /etc/hosts once, adds our IPs (10.247.251.7 and .199) if
missing, clears MariaDB's host cache, then checks the Kartu Visitor connection here. Asks only the root password.
Undo on the building server: cp /etc/hosts.bak-vms-ip /etc/hosts
#>
param([string]$Building = '10.254.10.30', [string]$User = 'root')
$App = Join-Path $env:ProgramFiles 'DJP VMS'
function Say([string]$m) { Write-Host "==> $m" -ForegroundColor Cyan }
function Fail([string]$m) { Write-Host "ERROR: $m" -ForegroundColor Red; exit 1 }

$ssh = Get-Command ssh.exe -ErrorAction SilentlyContinue
if (-not $ssh) { Fail 'ssh.exe not found on this server. Do it at the building server console (see README.txt).' }

$src = (Find-NetRoute -RemoteIPAddress $Building -ErrorAction SilentlyContinue | Where-Object IPAddress | Select-Object -First 1).IPAddress
Say "This server reaches $Building from $src"

$port = $null
foreach ($p in 22, 8022) {
    $c = New-Object Net.Sockets.TcpClient
    try { if ($c.ConnectAsync($Building, $p).Wait(3000) -and $c.Connected) { $port = $p; break } } catch {} finally { $c.Close() }
}
if (-not $port) { Fail "No SSH on $Building (ports 22 and 8022 closed). Do it at the building server console (see README.txt)." }

$remote = "cp -n /etc/hosts /etc/hosts.bak-vms-ip; " +
    "grep -q '^10.247.251.7[[:space:]]' /etc/hosts || echo '10.247.251.7 djp-vms-server-new' >> /etc/hosts; " +
    "grep -q '^10.247.251.199[[:space:]]' /etc/hosts || echo '10.247.251.199 djp-vms-server' >> /etc/hosts; " +
    "echo '--- /etc/hosts, our lines:'; grep -n '10.247.251' /etc/hosts; " +
    "(mysqladmin flush-hosts 2>/dev/null || mariadb-admin flush-hosts 2>/dev/null) && echo 'MariaDB host cache cleared' || echo 'flush-hosts not possible without the MariaDB root password: the cache clears itself later'"
Say "Connecting to $User@${Building}:$port (type the building server's $User password when asked)"
& $ssh.Source -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10 -p $port "$User@$Building" $remote
if ($LASTEXITCODE) { Fail "SSH failed (exit $LASTEXITCODE): wrong password, or $User may not log in over SSH." }

Say 'Checking the Kartu Visitor connection from here'
Set-Location $App
& (Join-Path $App 'vms.ps1') check-building
