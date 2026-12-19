@echo off
rem HOPDIAG-NG: list serial (COM) ports and their USB identifiers WITHOUT opening any port.
rem Reads Windows' device list only; sends nothing to any device. Output goes to Documents\HOPDIAG-NG Collections.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\windows\list_serial_ports.ps1"
echo.
pause
