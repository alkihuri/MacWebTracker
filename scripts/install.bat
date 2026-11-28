@echo off
REM Registers two Windows Task Scheduler tasks that start the DNS server and
REM the dashboard at system startup, running as the current user. This does
REM NOT change any Windows network settings; it only schedules python.exe.
setlocal
set SCRIPT_DIR=%~dp0..
set PYTHON_EXE=python

echo Installing Mac Web Tracker Task Scheduler entries...

schtasks /Create /TN "MacWebTracker-DNS" /SC ONSTART /RL HIGHEST ^
  /TR "\"%PYTHON_EXE%\" \"%SCRIPT_DIR%\main.py\" serve-dns" /F
if errorlevel 1 goto :error

schtasks /Create /TN "MacWebTracker-Dashboard" /SC ONSTART /RL HIGHEST ^
  /TR "\"%PYTHON_EXE%\" \"%SCRIPT_DIR%\main.py\" serve-dashboard" /F
if errorlevel 1 goto :error

echo.
echo Installed. Tasks will run automatically after the next reboot.
echo Run start.bat to launch them immediately, or reboot now.
echo Remember to run "python main.py set-dashboard-password" at least once
echo before relying on the dashboard task.
goto :eof

:error
echo Failed to create one or more scheduled tasks. Run this script from an
echo elevated (Administrator) Command Prompt and try again.
exit /b 1
