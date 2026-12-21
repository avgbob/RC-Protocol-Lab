@echo off
rem Runs Run-Validation.ps1 without changing the PowerShell execution policy. Arguments pass through, e.g.
rem   Run-Validation.cmd -SelfTest
rem   Run-Validation.cmd -Stage USBCTL1 -Port COM4
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Run-Validation.ps1" %*
if errorlevel 1 pause
