@echo off
rem Moves DJP VMS to 10.247.251.7, the old VMS server's address (switch the old server off first). Asks only for
rem Administrator rights: adds the IP to the network card beside the current one, then .env and the web service.
rem Another IP: change-ip.cmd 10.10.1.30 (then it asks before writing).
rem -Command, not -File: same launcher shape as deploy\server-windows\install.cmd.
rem [char]38 is PowerShell's call operator: written as itself, cmd ends the command there.
set "ARGS=-NewIp 10.247.251.7 -Add -Yes"
if not "%~1"=="" set "ARGS=-NewIp %~1"
powershell.exe -NoProfile -Command "Start-Process powershell.exe -Verb RunAs -ArgumentList ('-NoProfile -ExecutionPolicy Bypass -NoExit -Command {0} ''%~dp0change-ip.ps1'' %ARGS%' -f [char]38)"
if errorlevel 1 pause
