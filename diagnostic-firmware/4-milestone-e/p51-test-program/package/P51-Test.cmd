@echo off
rem Starts the P-51 test program: the Python in the folder "program" runs program\app.py. Nothing is installed.
title P-51 test
if not exist "%~dp0program\python\pythonw.exe" goto unpack
echo The P-51 test opens in your browser.
echo This window closes by itself when the test has ended.
start "" /wait /d "%~dp0program" "%~dp0program\python\pythonw.exe" -B "%~dp0program\app.py"
if "%errorlevel%"=="0" exit /b 0
echo.
echo The test program ended by itself. Please start it again. It goes on where it stopped.
echo The radio may still be sending. Only switching off the radio ends that.
pause
exit /b 1

:unpack
echo Please unpack the zip file first: right-click it, choose Extract All, then start P51-Test in the new folder.
pause
exit /b 1
