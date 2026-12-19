@echo off
rem HOPDIAG-NG Collections: local, offline, receive-only. Opens the application page in your browser.
cd /d "%~dp0"
where py >nul 2>nul && (py -3 app\hdng_app.py %*) || (python app\hdng_app.py %*)
if errorlevel 1 pause
