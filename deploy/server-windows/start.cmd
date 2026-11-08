@echo off
rem Double-click: start DJP VMS.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0vms.ps1" start
pause
