@echo off
rem Web-only update 2026-12-31 (Daftarkan Tamu ID photo). Double-click on the VMS server; asks for Administrator rights.
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -Verb RunAs -FilePath '%~f0'" & exit /b)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0apply-web-update.ps1"
echo.
pause
