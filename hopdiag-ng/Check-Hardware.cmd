@echo off
rem HOPDIAG-NG hardware check: lists serial devices, their USB IDs and drivers, WITHOUT opening any port.
rem Saves a report into Documents\HOPDIAG-NG Collections\hardware-checks. The same check is in the application.
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  python host\irx4\hwdiag.py %*
) else (
  py -3 host\irx4\hwdiag.py %*
)
echo.
pause
