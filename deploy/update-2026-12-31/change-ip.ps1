<#
.SYNOPSIS
  Moves DJP VMS to a new server IP address. Run on the server, as Administrator, after Windows has the new IP.

.DESCRIPTION
  The server's own address lives in two places: .env (VMS_SITE_ADDRESS, VMS_DEFAULT_SNI) and the web service
  (djp-vms-web.xml, which install copies them into). This asks for the new IP, shows the change, and on "y" writes
  both, keeps the name (vms-djp) in the list, restarts the web service and checks https on the new IP.
  Nothing else on this server holds its IP: database, API and kiosk tokens are unaffected. What is outside the
  server (DNS or kiosk hosts files, the building server's firewall) is printed at the end.

  -Add puts the new IP on this server's network card beside the current one (no typing, used by
  change-ip.cmd for 10.247.251.7, the old VMS server's address): it stops if anything answers at that IP (switch the
  old server off first), needs a fixed (not DHCP) address on the card, and keeps the current IP as the source of
  outgoing traffic, so the building server, which knows this server by its current IP, needs no change. Both IPs
  stay in the certificate. -Yes skips the confirmation.

.EXAMPLE
  .\change-ip.ps1                 asks for the IP
  .\change-ip.ps1 -NewIp 10.10.1.30
  .\change-ip.ps1 -NewIp 10.247.251.7 -Add -Yes
#>
param(
    [ValidatePattern('^\d{1,3}(\.\d{1,3}){3}$')][string]$NewIp,
    [string]$Name = 'vms-djp',
    [switch]$Add,
    [switch]$Yes,
    [string]$App = (Join-Path $env:ProgramFiles 'DJP VMS')
)
$ErrorActionPreference = 'Stop'
$WebSvc = 'djp-vms-web'
$WebXml = Join-Path $App 'runtime\services\djp-vms-web.xml'
function Say([string]$m) { Write-Host "==> $m" -ForegroundColor Cyan }
function Fail([string]$m) { Write-Host "ERROR: $m" -ForegroundColor Red; exit 1 }

if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole('Administrators')) {
    Fail 'Run this from an administrator PowerShell.'
}
Set-Location $App
foreach ($f in '.env', $WebXml) { if (-not (Test-Path $f)) { Fail "Not found: $f (is DJP VMS installed here?)" } }

function EnvLine([string]$key) { (Get-Content .env | Where-Object { $_ -match "^\s*$key\s*=" } | Select-Object -Last 1) }
$siteNow = ((EnvLine 'VMS_SITE_ADDRESS') -split '=', 2)[1].Trim().Trim('"')
$sniNow = ((EnvLine 'VMS_DEFAULT_SNI') -split '=', 2)[1].Trim().Trim('"')
$mine = @(Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notmatch '^(127\.|169\.254\.)' } | ForEach-Object IPAddress)

Write-Host "Now:     VMS_SITE_ADDRESS=$siteNow"
Write-Host "         VMS_DEFAULT_SNI=$sniNow"
Write-Host "This server's IPv4 addresses: $($mine -join ', ')"
if (-not $NewIp) { $NewIp = (Read-Host 'New server IP').Trim() }
if ($NewIp -notmatch '^\d{1,3}(\.\d{1,3}){3}$' -or @($NewIp.Split('.') | Where-Object { [int]$_ -gt 255 }).Count) { Fail "Not an IPv4 address: $NewIp" }
if ($Add -and $mine -notcontains $NewIp) {
    # The card that holds the address the server answers on now (VMS_DEFAULT_SNI), else the one with the default route.
    $cur = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress -eq $sniNow } | Select-Object -First 1
    if (-not $cur) {
        $route = Get-NetRoute -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue | Sort-Object RouteMetric | Select-Object -First 1
        if ($route) { $cur = Get-NetIPAddress -AddressFamily IPv4 -InterfaceIndex $route.InterfaceIndex | Where-Object { $_.IPAddress -notmatch '^169\.254\.' } | Select-Object -First 1 }
    }
    if (-not $cur) { Fail 'No network card with an IPv4 address found.' }
    if ((Get-NetIPInterface -InterfaceIndex $cur.InterfaceIndex -AddressFamily IPv4).Dhcp -eq 'Enabled') {
        Fail "The card '$($cur.InterfaceAlias)' gets its address from DHCP: set a fixed address in Windows, or ask for $NewIp to be reserved."
    }
    $mask = [uint32]([math]::Pow(2, 32) - [math]::Pow(2, 32 - $cur.PrefixLength))
    $net = { param($ip) $b = ([Net.IPAddress]$ip).GetAddressBytes(); [Array]::Reverse($b); [BitConverter]::ToUInt32($b, 0) -band $mask }
    if ((& $net $NewIp) -ne (& $net $cur.IPAddress)) { Fail "$NewIp is not in the network of $($cur.IPAddress)/$($cur.PrefixLength): set it in Windows by hand." }
    Say "Checking that nothing answers at $NewIp (the old server must be off or moved)"
    # Ping can be blocked by a firewall: a MAC address learned for the IP after the ping counts as an answer too.
    $pinged = Test-Connection -ComputerName $NewIp -Count 2 -Quiet
    $mac = Get-NetNeighbor -IPAddress $NewIp -ErrorAction SilentlyContinue | Where-Object { $_.State -in 'Reachable', 'Stale', 'Delay', 'Probe' -and $_.LinkLayerAddress -notmatch '^(00-){5}00$' }
    if ($pinged -or $mac) { Fail "Something answers at $NewIp. Switch the old VMS server off (or change its IP) first. Nothing changed." }
    Write-Host "  Adding $NewIp/$($cur.PrefixLength) to '$($cur.InterfaceAlias)' next to $($cur.IPAddress)"
    if (-not $Yes -and (Read-Host 'Add it? (y/N)') -notmatch '^[yY]') { Say 'Nothing changed.'; exit 0 }
    # SkipAsSource: outgoing traffic keeps the current IP, which the building server's hosts file and firewall know.
    New-NetIPAddress -InterfaceIndex $cur.InterfaceIndex -IPAddress $NewIp -PrefixLength $cur.PrefixLength -SkipAsSource $true | Out-Null
    Start-Sleep -Seconds 3   # Windows checks the network for the same address meanwhile
    if ((Get-NetIPAddress -IPAddress $NewIp -ErrorAction SilentlyContinue).AddressState -eq 'Duplicate') {
        Remove-NetIPAddress -IPAddress $NewIp -Confirm:$false
        Fail "Another machine uses $NewIp (Windows found a duplicate): removed it again. Switch the old server off first."
    }
    $mine += $NewIp
    Say "$NewIp is on '$($cur.InterfaceAlias)'"
}
if ($mine -notcontains $NewIp) {
    Write-Host "WARNING: $NewIp is not set on any network card of this server yet. Set it in Windows first," -ForegroundColor Yellow
    Write-Host '         or kiosks will not reach the server at it.' -ForegroundColor Yellow
}

# Names stay, IPv4 entries are replaced by the new IP; the name goes first so kiosks using it keep working.
# -Add: the current IP stays live, so it stays in the list (desk PCs with the old address keep a valid certificate).
$entries = @($siteNow.Split(',') | ForEach-Object { $_.Trim() } | Where-Object { $_ -and ($Add -or $_ -notmatch '^\d{1,3}(\.\d{1,3}){3}$') -and $_ -ne $NewIp })
if ($entries -notcontains $Name) { $entries = @($Name) + $entries }
$site = (@($entries) + $NewIp) -join ', '
$sni = $NewIp
Write-Host ''
Write-Host "New:     VMS_SITE_ADDRESS=$site"
Write-Host "         VMS_DEFAULT_SNI=$sni"
if ($site -eq $siteNow -and $sni -eq $sniNow) { Say 'Already set: nothing to change.'; exit 0 }
if (-not $Yes -and (Read-Host 'Apply? (y/N)') -notmatch '^[yY]') { Say 'Nothing changed.'; exit 0 }

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
Copy-Item .env ".env.before-ip-$stamp" -Force
Copy-Item $WebXml "$WebXml.before-ip-$stamp" -Force
$lines = Get-Content .env | ForEach-Object {
    if ($_ -match '^\s*VMS_SITE_ADDRESS\s*=') { "VMS_SITE_ADDRESS=$site" }
    elseif ($_ -match '^\s*VMS_DEFAULT_SNI\s*=') { "VMS_DEFAULT_SNI=$sni" }
    else { $_ }
}
Set-Content .env $lines -Encoding ASCII
$xml = Get-Content $WebXml -Raw
$esc = [Security.SecurityElement]::Escape
$xml = [regex]::Replace($xml, '(<env name="VMS_SITE_ADDRESS" value=")[^"]*(")', "`${1}$($esc.Invoke($site))`${2}")
$xml = [regex]::Replace($xml, '(<env name="VMS_DEFAULT_SNI" value=")[^"]*(")', "`${1}$($esc.Invoke($sni))`${2}")
if ($xml -notmatch [regex]::Escape("value=`"$sni`"")) { Fail "Could not update $WebXml; .env backup: .env.before-ip-$stamp" }
Set-Content $WebXml $xml -Encoding UTF8
Say "Written (.env and web service). Backups: .env.before-ip-$stamp, $(Split-Path $WebXml -Leaf).before-ip-$stamp"

Say 'Restarting the web service (Caddy issues the certificate for the new IP)'
Restart-Service $WebSvc
Start-Sleep -Seconds 5
$ok = $false
foreach ($i in 1..10) {
    # -k: this PC may not trust the local CA; the kiosks do. Only checks that the new address answers.
    & "$env:SystemRoot\System32\curl.exe" -sfk --max-time 5 "https://$NewIp/api/version" -o NUL
    if ($LASTEXITCODE -eq 0) { $ok = $true; break }
    Start-Sleep -Seconds 3
}
if ($ok) { Say "https://$NewIp answers." } else { Write-Host "WARNING: https://$NewIp does not answer yet; see logs\djp-vms-web.err.log" -ForegroundColor Yellow }

Write-Host ''
Write-Host 'Outside this server, still to do:' -ForegroundColor Yellow
Write-Host "  1. Name: change the DNS record $Name -> $NewIp (best: one place for every PC), or on each kiosk run"
Write-Host "     set-hostname.ps1 -ServerIp $NewIp. A kiosk still set to the old IP needs set-hostname.ps1 once."
Write-Host '  2. Building server (Kartu Visitor), as root there:'
Write-Host "     - /etc/hosts lists this server: change its old IP to $NewIp. Without it MariaDB stalls on reverse DNS"
Write-Host '       and Kartu Visitor times out (error 2013), as on 2026-12-21.'
Write-Host "     - a firewall that allows only our old IP on 3306 and 8022: allow $NewIp."
Write-Host '     Then run .\vms.ps1 check-building here.'
Write-Host "  3. Desk PCs with a bookmark to the old IP: use https://$Name instead."
