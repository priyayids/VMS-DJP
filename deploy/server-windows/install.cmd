@echo off
rem Installs or updates DJP VMS. Asks for Administrator rights.
rem -Command, not -File: under -File, creating the Windows services fails with error 1783 (seen on Windows 11).
powershell.exe -NoProfile -Command "Start-Process powershell.exe -Verb RunAs -ArgumentList '-NoProfile -ExecutionPolicy Bypass -NoExit -Command \"& ''%~dp0vms.ps1'' install\"'"
