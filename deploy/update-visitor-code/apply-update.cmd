@echo off
rem Applies the visitor_code update to DJP VMS on this server. Asks for Administrator rights.
rem -Command, not -File: same launcher shape as deploy\server-windows\install.cmd.
rem [char]38 is PowerShell's call operator: written as itself, cmd ends the command there.
powershell.exe -NoProfile -Command "Start-Process powershell.exe -Verb RunAs -ArgumentList ('-NoProfile -ExecutionPolicy Bypass -NoExit -Command {0} ''%~dp0apply-update.ps1''' -f [char]38)"
if errorlevel 1 pause
