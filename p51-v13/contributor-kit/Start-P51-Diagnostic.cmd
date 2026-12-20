@echo off
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
  py -3 launcher.py
) else (
  where python >nul 2>nul
  if errorlevel 1 (
    echo Python 3 is required. Install it from python.org, then run this launcher again.
  ) else (
    python launcher.py
  )
)
if errorlevel 1 pause
