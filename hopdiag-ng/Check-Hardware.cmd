@echo off
rem HOPDIAG-NG hardware check: lists serial devices, their USB IDs and drivers, WITHOUT opening any port.
rem Saves a report into Documents\HOPDIAG-NG Collections\hardware-checks. The same check is in the application.
cd /d "%~dp0"
where py >nul 2>nul && (py -3 host\irx4\hwdiag.py %*) || (python host\irx4\hwdiag.py %*)
echo.
pause
