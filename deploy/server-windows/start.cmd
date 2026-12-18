@echo off
rem Double-click: start DJP VMS.
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "& '%~dp0vms.ps1' start; exit $LASTEXITCODE"
pause
