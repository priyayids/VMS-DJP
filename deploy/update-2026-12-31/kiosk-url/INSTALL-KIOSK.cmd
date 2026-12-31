@echo off
rem One-click kiosk install or update. Paste the kiosk link into url.txt first (Notepad, save).
rem Log in as the Windows user the kiosk runs as, double-click this file. It asks nothing except the Plustek
rem driver clicks. Afterwards the desktop icon "DJP VMS Kiosk" opens the kiosk full screen, and it starts at logon.
setlocal
set CASHA=708FC36777085EBEC1FB868D9C22E41F9E7FF217C028AB91BFE6D603241D9875

rem The kiosk user is whoever double-clicked; elevation would otherwise make it the administrator.
set KUSER=%~1
if "%KUSER%"=="" set KUSER=%USERNAME%
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -Verb RunAs -FilePath '%~f0' -ArgumentList '\"%USERNAME%\"'" & exit /b)

echo Kiosk user: %KUSER%
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install-from-url.ps1" -User "%KUSER%" -CaSha256 %CASHA%
if errorlevel 1 (echo. & echo Install stopped: see the ERROR line above. & pause & exit /b 1)
echo.
echo Done. Opening the kiosk now; next time use the desktop icon "DJP VMS Kiosk" (it also starts at logon).
powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "C:\VMS\kiosk\open-kiosk.ps1"
pause
