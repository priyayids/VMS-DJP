@echo off
rem Installs or updates DJP VMS. Asks for Administrator rights.
powershell.exe -NoProfile -Command "Start-Process powershell.exe -Verb RunAs -ArgumentList '-NoProfile -ExecutionPolicy Bypass -NoExit -File \"%~dp0vms.ps1\" install'"
