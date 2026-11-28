@echo off
REM Removes the scheduled tasks created by install.bat. Does not touch the
REM database, exports, logs, or any Windows network configuration.
setlocal

echo Removing Mac Web Tracker Task Scheduler entries...
schtasks /End /TN "MacWebTracker-DNS" >nul 2>&1
schtasks /End /TN "MacWebTracker-Dashboard" >nul 2>&1
schtasks /Delete /TN "MacWebTracker-DNS" /F
schtasks /Delete /TN "MacWebTracker-Dashboard" /F

echo Uninstalled. Existing data under data\ and logs\ was left untouched.
