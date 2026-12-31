@echo off
rem Desk PC: open the VMS by name (https://vms-djp). Double-click; asks for Administrator rights.
rem Default server 10.247.251.7; another: add-vms-name.cmd 10.247.251.30
net session >nul 2>&1
if errorlevel 1 (
  if "%~1"=="" (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs") else (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -ArgumentList '%~1' -Verb RunAs")
  exit /b
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0add-vms-name.ps1" %1
echo.
pause
