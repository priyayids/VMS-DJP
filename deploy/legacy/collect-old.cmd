@echo off
rem Double-click (or right-click, Run as administrator): copies the old VMS database and visitor photos
rem to vms-old-<date> beside this file.
net session >nul 2>&1
if errorlevel 1 (
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
rem The live app: its visitor folder got today's photos (2026-12-31). C:\File VMS stopped in July 2024.
set "APP=E:\djp-vms\djp-vms-2026-12-21\djp-vms"
powershell -NoProfile -ExecutionPolicy Bypass -Command "& '%~dp0collect-old.ps1' -AppDir '%APP%' -Out ('%~dp0vms-old-' + (Get-Date -Format yyyyMMdd-HHmmss)); exit $LASTEXITCODE"
echo.
if errorlevel 1 (echo FAILED: take a photo of the messages above.) else (echo DONE. Bring the vms-old-... folder beside this file back to the office.)
pause
