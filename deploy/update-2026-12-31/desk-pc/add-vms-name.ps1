<#
Desk PC: lets the browser open the VMS by name (https://vms-djp) without the "not secure" warning.
1. Maps vms-djp and vms.djp.local to the server in the hosts file, replacing older lines for those names
   (until the site DNS has the record).
2. Trusts the VMS server's own certificate authority (Edge and Chrome use the Windows store), after checking its
   fingerprint, so a look-alike certificate is refused.
Run by add-vms-name.cmd (asks for Administrator rights). Another IP: add-vms-name.cmd 10.247.251.30
#>
param([ValidatePattern('^\d{1,3}(\.\d{1,3}){3}$')][string]$ServerIp = '10.247.251.7',
      [string]$CaSha256 = '708FC36777085EBEC1FB868D9C22E41F9E7FF217C028AB91BFE6D603241D9875')

$ErrorActionPreference = 'Stop'
$Names = 'vms-djp', 'vms.djp.local'
$hosts = "$env:SystemRoot\System32\drivers\etc\hosts"

$lines = @(Get-Content $hosts -ErrorAction SilentlyContinue)
$keep = @($lines | Where-Object {
    $f = ($_ -replace '#.*', '').Trim() -split '\s+'
    -not ($f.Count -ge 2 -and ($f[1..($f.Count - 1)] | Where-Object { $Names -contains $_ }))
})
if (-not (Test-Path "$hosts.before-vms")) { Copy-Item $hosts "$hosts.before-vms" -ErrorAction SilentlyContinue }
# Defender or the DNS client can hold the file for a moment right after a change: try a few times.
for ($i = 1; ; $i++) {
    try { Set-Content $hosts -Encoding ASCII -Value ($keep + "$ServerIp $($Names -join ' ')"); break }
    catch { if ($i -ge 5) { throw "Cannot write ${hosts}: $($_.Exception.Message)" }; Start-Sleep 1 }
}
ipconfig /flushdns | Out-Null
Write-Host "hosts: $($Names -join ', ') -> $ServerIp" -ForegroundColor Cyan

$r = Test-Connection vms-djp -Count 1 -ErrorAction SilentlyContinue
if ($r) { Write-Host "vms-djp answers at $ServerIp. Open https://vms-djp" -ForegroundColor Green }
else { Write-Host "vms-djp ($ServerIp) does not answer ping: check the network cable / that the server is on." -ForegroundColor Yellow }

# --- the server's certificate authority ----------------------------------------------------------------------
$sha = [Security.Cryptography.SHA256]::Create()
$have = Get-ChildItem Cert:\LocalMachine\Root | Where-Object { [BitConverter]::ToString($sha.ComputeHash($_.RawData)).Replace('-', '') -eq $CaSha256.ToUpper() }
if ($have) { Write-Host 'Certificate authority: already trusted' -ForegroundColor Cyan; exit 0 }
$tmp = Join-Path $env:TEMP 'vms-root.crt'
Remove-Item $tmp -Force -ErrorAction SilentlyContinue
# -k: not trusted yet, the fingerprint below decides (as the kiosk installer does)
& "$env:SystemRoot\System32\curl.exe" -sfk --max-time 10 "https://$ServerIp/vms-root.crt" -o $tmp
if ($LASTEXITCODE -or -not (Test-Path $tmp)) { Write-Host "Could not download https://$ServerIp/vms-root.crt (curl exit $LASTEXITCODE): certificate not installed." -ForegroundColor Yellow; exit 1 }
try { $cert = New-Object Security.Cryptography.X509Certificates.X509Certificate2($tmp) }
catch { Write-Host "https://$ServerIp/vms-root.crt is not a certificate: NOT installed." -ForegroundColor Red; exit 1 }
$got = [BitConverter]::ToString($sha.ComputeHash($cert.RawData)).Replace('-', '')
if ($got -ne $CaSha256.ToUpper()) {
    Remove-Item $tmp -Force
    Write-Host "ERROR: the server's certificate authority has fingerprint $got, expected $CaSha256. NOT installed." -ForegroundColor Red
    exit 1
}
Import-Certificate -FilePath $tmp -CertStoreLocation Cert:\LocalMachine\Root | Out-Null
Remove-Item $tmp -Force
Write-Host 'Certificate authority installed: close and reopen the browser, https://vms-djp shows no warning.' -ForegroundColor Green
