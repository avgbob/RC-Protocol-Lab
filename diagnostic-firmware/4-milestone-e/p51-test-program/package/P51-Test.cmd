@echo off
rem Runs program\app.py with the Python in this folder. Nothing is installed.
title P-51 test
if not exist "%~dp0program\python\python.exe" goto unpack
echo The P-51 test opens in your browser. Leave this window open until the test has ended.
"%~dp0program\python\python.exe" "%~dp0program\app.py" && exit /b 0
echo.
echo The test program ended by itself. Please start it again. It goes on where it stopped.
echo The radio may still be sending. Only switching off the radio ends that.
pause
exit /b 1

:unpack
echo Please unpack the zip file first: right-click it, choose Extract All, then start P51-Test in the new folder.
pause
exit /b 1
