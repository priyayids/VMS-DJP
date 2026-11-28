@echo off
rem Double-click: DJP VMS tools menu (health, live log, backup, reports).
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0vms.ps1" menu
if errorlevel 1 pause
