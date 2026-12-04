@echo off
chcp 65001 >nul
cd /d "%~dp0"
REM WQB Alpha Harness - outer-loop 3+1 daemon (dry-run slot planner).
REM Sole entry: uv run wqb daemon --dry-run (wqb CLI + 9 Skills control plane).
REM Never submits Alpha. Signals live at the REPO ROOT, never under wqb_harness/data.
REM   .state\STOP  -> exit the loop (circuit breaker)
REM   .state\PAUSE -> skip this round, keep looping (no exit)
if not exist ".state" mkdir ".state"
:loop
if exist ".state\STOP" goto end
if exist ".state\PAUSE" goto skip
uv run wqb daemon --dry-run
:skip
if exist ".state\STOP" goto end
timeout /t 30 >nul
goto loop
:end
echo WQB daemon stopped (.state\STOP present).
