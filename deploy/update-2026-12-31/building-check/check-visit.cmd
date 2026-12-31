@echo off
rem VMS server: Kartu Visitor check for one building visit (default visitorID 1606), fixes the area setting if it
rem differs, writes kartu-visitor-report-*.md next to this file. Another visit: check-visit.cmd 1700
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -Verb RunAs -FilePath '%~f0' -ArgumentList '%~1 '" & exit /b)
if "%~1"=="" (powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0check-visit.ps1") else (powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0check-visit.ps1" -VisitorId %~1)
echo.
pause
