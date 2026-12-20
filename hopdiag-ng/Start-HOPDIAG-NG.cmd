@echo off
rem HOPDIAG-NG Collections: local, offline, receive-only. Opens the application page in your browser.
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  python app\hdng_app.py %*
) else (
  py -3 app\hdng_app.py %*
)
if errorlevel 1 pause
