@echo off
rem Launcher: starts the GUI without needing to change PowerShell's execution policy.
start "" powershell.exe -NoProfile -ExecutionPolicy Bypass -STA -WindowStyle Hidden -File "%~dp0AndroidSecurityCheck.ps1"
