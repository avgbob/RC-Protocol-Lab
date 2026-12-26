@echo off
rem Runs program\app.py with the Python that is installed on this computer. Nothing else is installed.
title P-51 test
if not exist "%~dp0program\app.py" goto unpack
set "PY=py -3"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul && goto run
set "PY=python"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul && goto run
echo This test needs Python 3.10 or newer. Install it from python.org, then start P51-Test again.
pause
exit /b 1

:run
echo The P-51 test opens in your browser. Leave this window open until the test has ended.
%PY% "%~dp0program\app.py" && exit /b 0
echo.
echo The test program ended by itself. Please start it again. It goes on where it stopped.
echo The radio may still be sending. Only switching off the radio ends that.
pause
exit /b 1

:unpack
echo Please unpack the zip file first: right-click it, choose Extract All, then start P51-Test in the new folder.
pause
exit /b 1
