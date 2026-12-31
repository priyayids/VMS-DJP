@echo off
rem VMS server: fixes Kartu Visitor error 2013 after the IP change. Double-click; asks for Administrator rights,
rem then only for the building server's root password.
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -Verb RunAs -FilePath '%~f0'" & exit /b)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0fix-building-hosts.ps1"
echo.
pause
