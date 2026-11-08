@echo off
rem Double-click: stop DJP VMS.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0vms.ps1" stop
pause
