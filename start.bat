@echo off
REM Double-click to start the scheduler. Change the port to match ProPresenter.
cd /d "%~dp0"
python propresenter_scheduler.py --port 50000
pause
