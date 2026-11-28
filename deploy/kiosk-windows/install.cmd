@echo off
rem Right-click > Run as administrator: install or update this Windows kiosk (offline).
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
pause
