<#
Points this kiosk at the server by name: maps "vms-djp" (or -Name) to the server's IP in the hosts file and moves
the kiosk to https://vms-djp. Run as administrator on each kiosk after the server lists the name in
VMS_SITE_ADDRESS (server .env, then .\vms.ps1 restart: Caddy issues the certificate for it from the CA the kiosk
already trusts).
  .\set-hostname.ps1 -ServerIp 10.10.1.20
#>
param([Parameter(Mandatory)][ValidatePattern('^\d{1,3}(\.\d{1,3}){3}$')][string]$ServerIp, [string]$Name = 'vms-djp')

$ErrorActionPreference = 'Stop'
$Conf = Join-Path $env:ProgramData 'DJP-VMS\kiosk.json'
function Say([string]$m) { Write-Host "==> $m" -ForegroundColor Cyan }

if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole('Administrators')) {
    throw 'Run this from an administrator PowerShell.'
}
if (-not (Test-Path $Conf)) { throw "No ${Conf}: install the kiosk first (install.cmd)." }

# hosts: one line for the name, replacing an older one
$hosts = "$env:SystemRoot\System32\drivers\etc\hosts"
$lines = @(Get-Content $hosts -ErrorAction SilentlyContinue | Where-Object { $_ -notmatch "^\s*[\d.]+\s+$([regex]::Escape($Name))(\s|$)" })
Set-Content $hosts -Encoding ASCII -Value ($lines + "$ServerIp $Name")
ipconfig /flushdns | Out-Null
Say "hosts: $Name -> $ServerIp"

$server = "https://$Name"
try { Invoke-WebRequest "$server/api/version" -UseBasicParsing -TimeoutSec 10 | Out-Null }
catch { throw "$server does not answer with a trusted certificate ($_). Is '$Name' in the server's VMS_SITE_ADDRESS?" }

# kiosk.json: the browser opens this address and the scanner agent accepts this origin (both read at start)
$c = Get-Content $Conf -Raw | ConvertFrom-Json
$c.server = $server; $c.origin = $server
$c | ConvertTo-Json | Set-Content $Conf -Encoding ASCII
foreach ($key in 'HKLM:\SOFTWARE\Policies\Microsoft\Edge', 'HKLM:\SOFTWARE\Policies\Google\Chrome') {
    foreach ($list in 'VideoCaptureAllowedUrls', 'LocalNetworkAccessAllowedForUrls', 'InsecurePrivateNetworkRequestsAllowedForUrls') {
        New-Item -Path "$key\$list" -Force | Out-Null
        Set-ItemProperty -Path "$key\$list" -Name '1' -Value $server
    }
}
Say "Kiosk now opens $server. Sign the kiosk user out and in again (or restart) to apply it."
