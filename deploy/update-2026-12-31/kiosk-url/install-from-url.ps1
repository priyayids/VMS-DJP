<#
Reads the kiosk link from url.txt (next to this file) and runs deploy\kiosk-windows\install.ps1 with it.
The link is the one the admin shows for a kiosk: https://<server>/?kiosk_token=kiosk_...
#>
param([Parameter(Mandatory)][string]$User, [Parameter(Mandatory)][string]$CaSha256)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$file = Join-Path $here 'url.txt'
if (-not (Test-Path $file)) { throw "url.txt not found in $here" }
$line = Get-Content $file | Where-Object { $_ -match 'kiosk_token=' -and $_ -notmatch '^\s*#' } | Select-Object -First 1
if (-not $line) { throw 'url.txt has no kiosk link. Paste it on its own line, e.g. https://10.247.251.7/?kiosk_token=kiosk_..., save, run again.' }
$m = [regex]::Match($line.Trim(), '^(https://[^/?#\s]+)/?\S*?[?&]kiosk_token=(kiosk_[A-Za-z0-9_-]+)')
if (-not $m.Success) { throw "url.txt: not a kiosk link: $($line.Trim())" }
$server = $m.Groups[1].Value; $token = $m.Groups[2].Value
$hostName = ([uri]$server).Host
if ($hostName -notmatch '^\d{1,3}(\.\d{1,3}){3}$') {
    try { [Net.Dns]::GetHostAddresses($hostName) | Out-Null }
    catch { throw "This PC cannot find '$hostName'. Use the link with the server IP (https://10.247.251.7/?kiosk_token=...)." }
}
Write-Host "Kiosk link: $server  token $($token.Substring(0, 10))..." -ForegroundColor Cyan
& (Join-Path $here 'deploy\kiosk-windows\install.ps1') -Server $server -Token $token -User $User -CaSha256 $CaSha256
