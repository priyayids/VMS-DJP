<#
.SYNOPSIS
  Moves DJP VMS to a new server IP address. Run on the server, as Administrator, after Windows has the new IP.

.DESCRIPTION
  The server's own address lives in two places: .env (VMS_SITE_ADDRESS, VMS_DEFAULT_SNI) and the web service
  (djp-vms-web.xml, which install copies them into). This asks for the new IP, shows the change, and on "y" writes
  both, keeps the name (vms-djp) in the list, restarts the web service and checks https on the new IP.
  Nothing else on this server holds its IP: database, API and kiosk tokens are unaffected. What is outside the
  server (DNS or kiosk hosts files, the building server's firewall) is printed at the end.

.EXAMPLE
  .\change-ip.ps1                 asks for the IP
  .\change-ip.ps1 -NewIp 10.10.1.30
#>
param(
    [ValidatePattern('^\d{1,3}(\.\d{1,3}){3}$')][string]$NewIp,
    [string]$Name = 'vms-djp',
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
if ($mine -notcontains $NewIp) {
    Write-Host "WARNING: $NewIp is not set on any network card of this server yet. Set it in Windows first," -ForegroundColor Yellow
    Write-Host '         or kiosks will not reach the server at it.' -ForegroundColor Yellow
}

# Names stay, IPv4 entries are replaced by the new IP; the name goes first so kiosks using it keep working.
$entries = @($siteNow.Split(',') | ForEach-Object { $_.Trim() } | Where-Object { $_ -and $_ -notmatch '^\d{1,3}(\.\d{1,3}){3}$' })
if ($entries -notcontains $Name) { $entries = @($Name) + $entries }
$site = (@($entries) + $NewIp) -join ', '
$sni = $NewIp
Write-Host ''
Write-Host "New:     VMS_SITE_ADDRESS=$site"
Write-Host "         VMS_DEFAULT_SNI=$sni"
if ($site -eq $siteNow -and $sni -eq $sniNow) { Say 'Already set: nothing to change.'; exit 0 }
if ((Read-Host 'Apply? (y/N)') -notmatch '^[yY]') { Say 'Nothing changed.'; exit 0 }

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
