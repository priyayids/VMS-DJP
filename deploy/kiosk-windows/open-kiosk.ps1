# Opens the DJP VMS kiosk full screen (Edge, or Chrome if installed). Safe to run any time: a running kiosk window
# is replaced. Started at logon by the shortcut deploy/kiosk-windows/install.ps1 puts in the Startup folder.
$conf = Join-Path $env:ProgramData 'DJP-VMS\kiosk.json'
Add-Type -AssemblyName System.Windows.Forms
function Msg([string]$m) { [System.Windows.Forms.MessageBox]::Show($m, 'DJP VMS Kiosk') | Out-Null }
if (-not (Test-Path $conf)) { Msg 'Not set up: run deploy\kiosk-windows\install.cmd'; exit 1 }
$c = Get-Content $conf -Raw | ConvertFrom-Json

# At boot the network can come up after the desktop: wait up to 2 minutes for the server.
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
for ($i = 0; $i -lt 60; $i++) {
    try { Invoke-WebRequest "$($c.server)/api/version" -UseBasicParsing -TimeoutSec 3 | Out-Null; break } catch { Start-Sleep 2 }
}
try { Invoke-WebRequest 'http://127.0.0.1:8765/status' -UseBasicParsing -TimeoutSec 2 | Out-Null }
catch { Start-ScheduledTask -TaskName 'DJP VMS - Scanner agent' -ErrorAction SilentlyContinue }

$browser = @(
    "${env:ProgramFiles}\Google\Chrome\Application\chrome.exe",
    "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
    "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
    "${env:ProgramFiles}\Microsoft\Edge\Application\msedge.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $browser) { Msg 'No Edge or Chrome found.'; exit 1 }
$profileDir = Join-Path $env:LOCALAPPDATA 'DJP-VMS-Kiosk'
Get-CimInstance Win32_Process -Filter "Name='msedge.exe' or Name='chrome.exe'" |
    Where-Object { $_.CommandLine -like "*$profileDir*" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
# The token is passed every time: the page stores it and removes it from the address bar.
$url = "$($c.server)/?kiosk_token=$($c.token)"
$flags = @("--kiosk", $url, "--user-data-dir=`"$profileDir`"", '--no-first-run', '--no-default-browser-check',
    '--disable-session-crashed-bubble', '--disable-features=Translate', '--overscroll-history-navigation=0')
if ($browser -like '*msedge.exe') { $flags += '--edge-kiosk-type=fullscreen' }
Start-Process $browser -ArgumentList $flags
