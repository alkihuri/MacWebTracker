@echo off
REM Stops both running tasks (process termination) without deleting the
REM scheduled task definitions. Safe to run at any time; does not disable
REM networking or revert any router/DHCP settings.
setlocal

schtasks /End /TN "MacWebTracker-DNS"
schtasks /End /TN "MacWebTracker-Dashboard"

echo Stopped MacWebTracker-DNS and MacWebTracker-Dashboard (if running).
