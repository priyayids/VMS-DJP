@echo off
rem Paint on every scan: double-click = diagnose (changes nothing). From a command prompt: paint-fix.cmd fix
rem (or "fix -DisableWia", "undo"). Asks for Administrator rights.
rem [char]38 is PowerShell's call operator: written as itself, cmd ends the command there.
powershell.exe -NoProfile -Command "Start-Process powershell.exe -Verb RunAs -ArgumentList ('-NoProfile -ExecutionPolicy Bypass -NoExit -Command {0} ''%~dp0paint-fix.ps1'' %*' -f [char]38)"
if errorlevel 1 pause
