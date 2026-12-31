<#
.SYNOPSIS
  Reset the username and password of an active SUPER_ADMIN on this DJP VMS server (staging recovery).

.DESCRIPTION
  Run from a copy of this folder on the server as Administrator. Uses the installed DJP VMS runtime and backend
  in C:\Program Files\DJP VMS. Only the selected account's username and password are changed; .env, services,
  roles and other accounts are untouched. Existing sessions for the account are signed out. The new password is
  typed masked, is never written to disk or logged, and is not passed on the command line.

.EXAMPLE
  Right-click reset-admin.cmd -> Run as administrator

.EXAMPLE
  .\reset-admin.ps1
#>
[CmdletBinding()]
param(
    [string]$App = (Join-Path $env:ProgramFiles 'DJP VMS')
)

$ErrorActionPreference = 'Stop'
$Python = Join-Path $App 'runtime\python\tools\python.exe'
$Backend = Join-Path $App 'backend'
$Helper = Join-Path $PSScriptRoot 'reset_admin.py'

function Assert-Admin {
    $p = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    if (-not $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'Run this as Administrator (right-click reset-admin.cmd > Run as administrator).'
    }
}

function Read-Plain([Security.SecureString]$Secret) {
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($Secret)
    try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
}

$oldPyPath = $env:PYTHONPATH
$oldEncoding = $env:PYTHONIOENCODING
$oldPassword = $env:VMS_RESET_PASSWORD
$startLocation = Get-Location

try {
    Assert-Admin

    foreach ($path in @($App, (Join-Path $App '.env'), $Python, $Backend, $Helper)) {
        if (-not (Test-Path $path)) {
            throw "Not found: $path (is DJP VMS installed on this server?)"
        }
    }

    Set-Location $App
    $env:PYTHONPATH = $Backend
    $env:PYTHONIOENCODING = 'utf-8'
    Remove-Item Env:VMS_RESET_PASSWORD -ErrorAction SilentlyContinue

    $ErrorActionPreference = 'Continue'
    $listOut = & $Python $Helper list
    $listCode = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    if ($listCode -ne 0) { throw 'Could not read the staff accounts (is the database service running?)' }

    $accounts = @(($listOut -join "`n") | ConvertFrom-Json)
    if ($accounts.Count -eq 0) {
        throw 'No active SUPER_ADMIN account was found. Nothing was changed.'
    }

    Write-Host ''
    Write-Host 'Active SUPER_ADMIN accounts on this server:'
    for ($i = 0; $i -lt $accounts.Count; $i++) {
        $a = $accounts[$i]
        Write-Host ("  [{0}] id={1}  username={2}  name={3}  last login={4}" -f ($i + 1), $a.id, $a.username, $a.name, $a.last_login)
    }

    $target = $null
    if ($accounts.Count -eq 1) {
        $target = $accounts[0]
        Write-Host "Selected the only account: $($target.username)"
    } else {
        while ($null -eq $target) {
            $answer = Read-Host "Select account [1-$($accounts.Count)]"
            $number = 0
            if ([int]::TryParse($answer, [ref]$number) -and $number -ge 1 -and $number -le $accounts.Count) {
                $target = $accounts[$number - 1]
            } else {
                Write-Host "Enter a number from 1 to $($accounts.Count)." -ForegroundColor Yellow
            }
        }
    }

    while ($true) {
        $newUsername = Read-Host "New username [$($target.username)] (Enter keeps the current one)"
        if (-not $newUsername) { $newUsername = $target.username }
        if ($newUsername -match '^[A-Za-z0-9._-]{3,100}$') { break }
        Write-Host 'Username: 3-100 letters, digits, dot, dash or underscore.' -ForegroundColor Yellow
    }

    while ($true) {
        $secret = Read-Host 'New password (min 10 characters)' -AsSecureString
        $secretAgain = Read-Host 'Repeat password' -AsSecureString
        $plain = Read-Plain $secret
        $plainAgain = Read-Plain $secretAgain
        if ($plain -cne $plainAgain) {
            Write-Host 'Passwords differ, try again.' -ForegroundColor Yellow
            continue
        }
        if ($plain.Length -lt 10 -or $plain.Length -gt 200) {
            Write-Host 'Password must be 10-200 characters.' -ForegroundColor Yellow
            continue
        }
        break
    }

    Write-Host ''
    Write-Host "Account id=$($target.id), current username '$($target.username)'"
    Write-Host "New username: $newUsername"
    Write-Host 'This signs out every open session of this account.'
    $confirm = Read-Host "Type RESET to continue"
    if ($confirm -cne 'RESET') {
        Write-Host 'Cancelled. No changes made.'
    } else {
        $code = 1
        try {
            $env:VMS_RESET_PASSWORD = $plain
            $ErrorActionPreference = 'Continue'
            & $Python $Helper apply "--user-id=$($target.id)" "--username=$newUsername"
            $code = $LASTEXITCODE
            $ErrorActionPreference = 'Stop'
        } finally {
            Remove-Item Env:VMS_RESET_PASSWORD -ErrorAction SilentlyContinue
            $plain = $null
            $plainAgain = $null
        }
        if ($code -ne 0) { throw 'Reset failed; the account was not changed.' }
        Write-Host ''
        Write-Host "Done. Log in at https://<server>/admin as '$newUsername' with the new password." -ForegroundColor Green
    }
} catch {
    Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
} finally {
    Remove-Item Env:VMS_RESET_PASSWORD -ErrorAction SilentlyContinue
    if ($null -eq $oldPassword) { Remove-Item Env:VMS_RESET_PASSWORD -ErrorAction SilentlyContinue }
    else { $env:VMS_RESET_PASSWORD = $oldPassword }
    if ($null -eq $oldPyPath) { Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue }
    else { $env:PYTHONPATH = $oldPyPath }
    if ($null -eq $oldEncoding) { Remove-Item Env:PYTHONIOENCODING -ErrorAction SilentlyContinue }
    else { $env:PYTHONIOENCODING = $oldEncoding }
    Set-Location $startLocation
}
