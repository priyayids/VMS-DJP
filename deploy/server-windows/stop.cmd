@echo off
rem Double-click: stop DJP VMS.
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "& '%~dp0vms.ps1' stop; exit $LASTEXITCODE"
pause
