@echo off
rem Double-click: DJP VMS tools menu (health, live log, backup, reports). Asks for Administrator rights: the services need them.
rem -Command, not -File: under -File, creating the Windows services fails with error 1783 (seen on Windows 11).
rem [char]38 is PowerShell's call operator: written as itself, cmd ends the command there.
powershell.exe -NoProfile -Command "Start-Process powershell.exe -Verb RunAs -ArgumentList ('-NoProfile -ExecutionPolicy Bypass -Command {0} ''%~dp0vms.ps1'' menu' -f [char]38)"
if errorlevel 1 pause
