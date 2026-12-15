@echo off
rem Daily runner for Task Scheduler. Add --llm at the end of the python line for Claude analysis.
chcp 65001 >nul
cd /d "%~dp0"
if not exist logs mkdir logs
python -X utf8 run_daily.py >> "logs\run_%date:~0,4%%date:~5,2%%date:~8,2%.log" 2>&1
