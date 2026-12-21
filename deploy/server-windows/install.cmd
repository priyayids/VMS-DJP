@echo off
rem Installs or updates DJP VMS. Asks for Administrator rights: the services need them.
rem -Command, not -File: under -File, creating the Windows services fails with error 1783 (seen on Windows 11).
rem [char]38 is PowerShell's call operator: written as itself, cmd ends the command there.
powershell.exe -NoProfile -Command "Start-Process powershell.exe -Verb RunAs -ArgumentList ('-NoProfile -ExecutionPolicy Bypass -NoExit -Command {0} ''%~dp0vms.ps1'' install' -f [char]38)"
if errorlevel 1 pause
