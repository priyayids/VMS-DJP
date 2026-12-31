@echo off
rem Updates the scanner agent on this kiosk. Asks for Administrator rights.
rem -Command, not -File: same launcher shape as deploy\server-windows\install.cmd.
rem [char]38 is PowerShell's call operator: written as itself, cmd ends the command there.
powershell.exe -NoProfile -Command "Start-Process powershell.exe -Verb RunAs -ArgumentList ('-NoProfile -ExecutionPolicy Bypass -NoExit -Command {0} ''%~dp0kiosk-update.ps1''' -f [char]38)"
if errorlevel 1 pause
