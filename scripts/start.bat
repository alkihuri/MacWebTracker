@echo off
REM Manually runs the scheduled tasks immediately, without waiting for a
REM reboot. Requires install.bat to have been run first.
setlocal

schtasks /Run /TN "MacWebTracker-DNS"
schtasks /Run /TN "MacWebTracker-Dashboard"

echo Requested start of MacWebTracker-DNS and MacWebTracker-Dashboard.
echo Check logs\system.log and the Task Scheduler history if either fails.
