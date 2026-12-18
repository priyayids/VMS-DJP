@echo off
rem Double-click: DJP VMS tools menu (health, live log, backup, reports).
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "& '%~dp0vms.ps1' menu; exit $LASTEXITCODE"
if errorlevel 1 pause
