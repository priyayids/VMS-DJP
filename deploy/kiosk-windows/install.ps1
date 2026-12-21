<#
.SYNOPSIS
  DJP VMS kiosk installer for Windows 10/11 (offline). Safe to run again (update, or change server/token).

.DESCRIPTION
  Installs, from the offline bundle next to this file (offline\, made by deploy/offline/build-bundle.sh):
  - Python 3.12 under C:\VMS\python and the scanner agent under C:\VMS\agent, started at the kiosk user's logon;
  - the Plustek D600 Plus driver (asks you to click through its installer and calibration);
  - trust in the server's certificate authority (fingerprint checked);
  - Edge/Chrome policies (camera and scanner without prompts) and the kiosk launcher with autostart.

.EXAMPLE
  .\install.ps1
  .\install.ps1 -Server https://10.10.1.20 -Token kiosk_xxx -User kiosk -CaSha256 <from the server installer>
#>
[CmdletBinding()]
param([string]$Server, [string]$Token, [string]$User, [string]$CaSha256,
    [ValidateSet('', 'replay', 'auto', 'wia', 'button')][string]$ScannerMode = '')

$ErrorActionPreference = 'Stop'
$Here = $PSScriptRoot
$Offline = Join-Path $Here 'offline'
$AgentSrc = Resolve-Path (Join-Path $Here '..\..\agent')
$Root = 'C:\VMS'
$ConfDir = Join-Path $env:ProgramData 'DJP-VMS'
$Conf = Join-Path $ConfDir 'kiosk.json'
$TaskAgent = 'DJP VMS - Scanner agent'

function Say([string]$m) { Write-Host "==> $m" -ForegroundColor Cyan }
function Warn([string]$m) { Write-Host "WARNING: $m" -ForegroundColor Yellow }
function Fail([string]$m) { Write-Host "ERROR: $m" -ForegroundColor Red; exit 1 }

$p = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { Fail 'Run as Administrator (right-click install.cmd > Run as administrator).' }
if (-not (Test-Path $Offline)) { Fail "No offline\ folder next to this script: copy the offline bundle (deploy/offline/build-bundle.sh)." }

# Re-runs keep the previous answers.
if (Test-Path $Conf) {
    $old = Get-Content $Conf -Raw | ConvertFrom-Json
    if (-not $Server) { $Server = $old.server }; if (-not $Token) { $Token = $old.token }; if (-not $User) { $User = $old.user }
    if (-not $ScannerMode) { $ScannerMode = $old.scanner_mode }
}
if (-not $User) { $User = Read-Host "Windows user that logs in automatically on this kiosk [$env:USERNAME]"; if (-not $User) { $User = $env:USERNAME } }
$account = Get-LocalUser -Name $User -ErrorAction SilentlyContinue
if (-not $account) { Fail "Local user '$User' does not exist." }

# --- Python and the scanner agent ---------------------------------------------------------------------------
Say 'Installing Python and the scanner agent'
$python = Join-Path $Root 'python\python.exe'
if (-not (Test-Path $python)) {
    $setup = Get-ChildItem $Offline -Filter 'python-3.12*-amd64.exe' | Select-Object -First 1
    if (-not $setup) { Fail 'offline\python-3.12.*-amd64.exe is missing from the bundle.' }
    $pyArgs = '/quiet', 'InstallAllUsers=1', "TargetDir=$Root\python", 'PrependPath=0', 'Include_launcher=0', 'Include_test=0',
        'Include_doc=0', 'Include_tcltk=0', 'Shortcuts=0', 'AssociateFiles=0'
    $proc = Start-Process $setup.FullName -ArgumentList $pyArgs -Wait -PassThru
    # 3010 = installed, restart needed later
    if (($proc.ExitCode -notin @(0, 3010)) -or -not (Test-Path $python)) { Fail "Python setup failed (exit $($proc.ExitCode)); a Python 3.12 already installed elsewhere can block TargetDir: uninstall it first." }
}
$agent = Join-Path $Root 'agent'
# An update must not leave the old agent running: Start-ScheduledTask below does nothing while it still runs.
Stop-ScheduledTask -TaskName $TaskAgent -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' or Name='python.exe'" |
    Where-Object { $_.CommandLine -like '*start_agent.pyw*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
& robocopy $AgentSrc $agent /MIR /XD .venv __pycache__ .pytest_cache .ruff_cache tests driver_linux /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { Fail "Copying the agent failed (robocopy $LASTEXITCODE)." }
$venv = Join-Path $agent '.venv'
if (-not (Test-Path "$venv\Scripts\python.exe")) { & $python -m venv $venv; if ($LASTEXITCODE) { Fail 'Creating the agent venv failed.' } }
& "$venv\Scripts\python.exe" -m pip install --quiet --no-index --find-links (Join-Path $Offline 'wheels') -r (Join-Path $Offline 'requirements-windows.txt')
if ($LASTEXITCODE) { Fail 'Installing the agent packages from offline\wheels failed.' }

# --- Scanner driver -----------------------------------------------------------------------------------------
function Test-Wia {
    try {
        foreach ($d in (New-Object -ComObject WIA.DeviceManager).DeviceInfos) {
            # By USB vendor id too: the driver names the D600 "Sheetfed Scanner(7C8)" (seen 2026-12-21)
            if ($d.Properties.Item('Name').Value -match 'D600|Plustek|MobileOffice|A6 Duplex') { return $true }
            try { if ($d.Properties.Item('PnP ID String').Value -match 'vid_07b3') { return $true } } catch { }
        }
    } catch { }
    return $false
}
if (Test-Wia) {
    Say 'Plustek scanner found in WIA: driver installed'
} elseif (Test-Path "${env:ProgramFiles(x86)}\Plustek\Plustek MobileOffice A6 Duplex Series\DocuAction.exe") {
    # Not started again: run a second time, the vendor's setup offers to uninstall the driver.
    Warn 'The Plustek driver is installed, but Windows does not see the scanner: plug it in, hold its button 3 s (light green), and restart Windows once.'
} else {
    $zip = Get-ChildItem $Offline -Filter 'MobileOfficeD600Plus*.zip' -Recurse | Select-Object -First 1
    if (-not $zip) { Warn 'offline\plustek\MobileOfficeD600Plus_*.zip is missing: install the driver by hand.' }
    else {
        $dir = Join-Path $env:TEMP 'plustek-driver'
        Expand-Archive $zip.FullName $dir -Force
        $exe = Get-ChildItem $dir -Filter '*.exe' -Recurse | Select-Object -First 1
        Write-Host ''
        Write-Host 'The Plustek driver installer opens now (deploy\kiosk-windows\README.md, step 2):' -ForegroundColor Yellow
        Write-Host '  1. Scanner plugged in and ON (hold the button 3 s, light green) before you continue.'
        Write-Host '  2. English > Next > keep all four features (Driver, DocAction, DocTWAIN, WIA) > Install.'
        Write-Host '  3. Calibration: insert the striped calibration sheet face up, Start, Finish.'
        Write-Host '  4. Last page: choose "No, I will restart my computer later" ("Yes" is preselected), then Finish.'
        Read-Host 'Press Enter to open the installer'
        # Not -Wait: it also waits for the tray program the driver leaves running, so it would never return.
        (Start-Process $exe.FullName -PassThru).WaitForExit()
        if (-not (Test-Wia)) { Warn 'The scanner is not listed in WIA yet: turn it on and restart Windows once.' }
    }
}

# UsbDk (Red Hat): lets the agent's replay driver (default mode) open the D600 while the Plustek driver stays
# installed; it takes the scanner only during a scan, then hands it back. Card in, scanned, returned out the front.
$usbdk = Join-Path $env:ProgramFiles 'UsbDk Runtime Library\UsbDkHelper.dll'
$msi = Get-ChildItem $Offline -Filter 'UsbDk_*_x64.msi' | Select-Object -First 1
if ((Get-Service UsbDk -ErrorAction SilentlyContinue) -and (Test-Path $usbdk)) { Say 'UsbDk already installed' }
elseif (-not $msi) { Warn 'offline\UsbDk_*_x64.msi is missing: only the WIA/button modes will work.' }
else {
    Say 'Installing UsbDk (USB access for the scanner agent, up to 3 minutes)'
    # /fa repairs a half-finished earlier install. Its helper can hang restarting the USB stack (seen in a VM):
    # the driver is in by then, and a restart finishes it.
    $op = if (Get-Service UsbDk -ErrorAction SilentlyContinue) { '/fa' } else { '/i' }
    $p = Start-Process msiexec.exe -ArgumentList $op, "`"$($msi.FullName)`"", '/qn', '/norestart' -PassThru
    if (-not $p.WaitForExit(180000)) {
        Get-Process UsbDkInstHelper, msiexec -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
        Warn 'UsbDk setup did not finish: restart Windows, then run this installer again.'
    } elseif ($p.ExitCode -notin 0, 3010) { Warn "UsbDk setup failed (exit $($p.ExitCode)): only the WIA/button modes will work." }
}
# libusb looks for the helper on the system path; this copy is the setup tested on 2026-12-21
if (Test-Path $usbdk) { Copy-Item $usbdk "$env:SystemRoot\System32\" -Force -ErrorAction SilentlyContinue }

# --- Server -------------------------------------------------------------------------------------------------
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
if (-not $Server) { $Server = Read-Host 'Server address (e.g. https://vms.djp.local or https://10.10.1.20)' }
if ($Server -notmatch '^https?://') { $Server = "https://$Server" }
$Server = $Server.TrimEnd('/')
$origin = ([uri]$Server).GetLeftPart([UriPartial]::Authority)

Say "Trusting the server's certificate authority"
# Fetched unverified (it is what makes verification possible); the fingerprint check below is what protects it.
# curl.exe (part of Windows): PowerShell 5.1 cannot run a { $true } certificate callback on .NET's network threads.
$tmp = Join-Path $env:TEMP 'djp-vms-root.crt'
Remove-Item $tmp -ErrorAction SilentlyContinue
& "$env:SystemRoot\System32\curl.exe" -sfk --max-time 5 "$Server/vms-root.crt" -o $tmp
if ($LASTEXITCODE -notin 0, 22) { Fail "No server answers at $Server (curl $LASTEXITCODE). Check the address, the network cable and port 443." }   # 22: answers, no such file
$pem = if (Test-Path $tmp) { Get-Content $tmp -Raw }
if ($pem -and "$pem" -match 'BEGIN CERTIFICATE') {
    $cert = New-Object Security.Cryptography.X509Certificates.X509Certificate2 $tmp
    $sha = [Security.Cryptography.SHA256]::Create()
    $fp = ($sha.ComputeHash($cert.RawData) | ForEach-Object { $_.ToString('X2') }) -join ''
    Write-Host "  CA SHA-256: $fp"
    if ($CaSha256) {
        if ($fp -ne ($CaSha256 -replace '[: ]', '').ToUpper()) { Fail "CA fingerprint does not match -CaSha256: not trusting $Server" }
    } elseif ((Read-Host "  Same as 'CA SHA-256' printed by the server installer? [y/N]") -notmatch '^[Yy]') {
        Fail "Fingerprint not confirmed: not trusting $Server"
    }
    Import-Certificate -FilePath $tmp -CertStoreLocation Cert:\LocalMachine\Root | Out-Null
    Remove-Item $tmp
} else {
    Warn 'The server does not publish /vms-root.crt (real certificate?): using the Windows trust store'
}
# From here on every call is verified: the token never goes over an unverified connection.
try { Invoke-WebRequest "$Server/api/version" -UseBasicParsing -TimeoutSec 5 | Out-Null }
catch { Fail "No verified answer from $Server ($($_.Exception.Message)). Is the name/IP in VMS_SITE_ADDRESS on the server?" }

while ($true) {
    if (-not $Token) { $Token = Read-Host 'Kiosk token (from the server: .\vms.ps1 add-kiosk "<name>")' }
    try {
        Invoke-WebRequest "$Server/api/v1/kiosk/options" -Headers @{ 'X-Kiosk-Token' = $Token } -UseBasicParsing -TimeoutSec 5 | Out-Null
        break
    } catch { Warn "The server rejects this token ($($_.Exception.Message))"; $Token = '' }
}

# --- Settings (the token is a secret: only the kiosk user and administrators read it) -------------------------
New-Item -ItemType Directory -Force $ConfDir | Out-Null
if (-not $ScannerMode) { $ScannerMode = 'replay' }
@{ server = $Server; token = $Token; user = $User; origin = $origin; scanner_mode = $ScannerMode } | ConvertTo-Json | Set-Content $Conf -Encoding ASCII
& icacls $Conf /inheritance:r /grant:r '*S-1-5-32-544:F' '*S-1-5-18:F' "${User}:R" | Out-Null

# --- ScanDoc (button fallback output): scans are personal data, only the kiosk user and administrators read it ----
$scandoc = 'C:\Users\Public\Documents\ScanDoc'
New-Item -ItemType Directory -Force $scandoc | Out-Null
& icacls $scandoc /inheritance:r /grant:r '*S-1-5-32-544:(OI)(CI)F' '*S-1-5-18:(OI)(CI)F' "${User}:(OI)(CI)M" | Out-Null

# --- Agent autostart: at the kiosk user's logon (WIA and the scanner button live in the user's session) ---------
Copy-Item (Join-Path $Here 'start_agent.pyw') $agent -Force
$action = New-ScheduledTaskAction -Execute "$venv\Scripts\pythonw.exe" -Argument "`"$agent\start_agent.pyw`"" -WorkingDirectory $agent
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $User
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1)
$principal = New-ScheduledTaskPrincipal -UserId $User -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $TaskAgent -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null

# --- Browser policies ---------------------------------------------------------------------------------------
Say 'Setting browser policies (Edge and Chrome)'
foreach ($key in 'HKLM:\SOFTWARE\Policies\Microsoft\Edge', 'HKLM:\SOFTWARE\Policies\Google\Chrome') {
    New-Item -Path $key -Force | Out-Null
    foreach ($list in 'VideoCaptureAllowedUrls', 'LocalNetworkAccessAllowedForUrls', 'InsecurePrivateNetworkRequestsAllowedForUrls') {
        New-Item -Path "$key\$list" -Force | Out-Null
        Set-ItemProperty -Path "$key\$list" -Name '1' -Value $origin
    }
    Set-ItemProperty -Path $key -Name 'TranslateEnabled' -Value 0 -Type DWord
    Set-ItemProperty -Path $key -Name 'PasswordManagerEnabled' -Value 0 -Type DWord
}

# --- Launcher -----------------------------------------------------------------------------------------------
Say 'Installing the kiosk launcher'
$kiosk = Join-Path $Root 'kiosk'
New-Item -ItemType Directory -Force $kiosk | Out-Null
Copy-Item (Join-Path $Here 'open-kiosk.ps1') $kiosk -Force
# The shared Startup folder and Public desktop: a user's own folders may not exist before their first logon, and
# creating C:\Users\<user> early makes Windows give the real profile another folder name.
$shell = New-Object -ComObject WScript.Shell
foreach ($dir in "$env:ProgramData\Microsoft\Windows\Start Menu\Programs\StartUp", "$env:PUBLIC\Desktop") {
    New-Item -ItemType Directory -Force $dir | Out-Null
    $lnk = $shell.CreateShortcut("$dir\DJP VMS Kiosk.lnk")
    $lnk.TargetPath = 'powershell.exe'
    $lnk.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$kiosk\open-kiosk.ps1`""
    $lnk.IconLocation = 'shell32.dll,14'
    $lnk.Save()
}

Start-ScheduledTask -TaskName $TaskAgent -ErrorAction SilentlyContinue
Start-Sleep -Seconds 4
try {
    $s = Invoke-RestMethod 'http://127.0.0.1:8765/status' -TimeoutSec 3
    Say "Scanner agent: $($s.state), mode $($s.mode), version $($s.version)"
} catch { Warn "The scanner agent does not answer yet: it starts at $User's next logon (log: $ConfDir\agent.log)" }

Write-Host ''
Write-Host 'Kiosk installed.' -ForegroundColor Green
Write-Host "  Server:  $Server"
Write-Host "  Agent:   task '$TaskAgent' at $User's logon, log $ConfDir\agent.log"
Write-Host "  Kiosk:   'DJP VMS Kiosk' on the Public desktop, also opened at logon"
Write-Host '  Next:    Windows auto-logon for this user (netplwiz), then restart. Button fallback: README step 4 (DocAction).'
