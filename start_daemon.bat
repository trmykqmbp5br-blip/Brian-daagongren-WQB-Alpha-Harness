@echo off
chcp 65001 >nul
cd /d "%~dp0"
REM WQB Alpha Harness - outer-loop daemon (new CLI control plane).
REM Usage: start_daemon.bat [daemon args]
REM   no args -> module entry, --region USA --dry-run (safe default)
REM   any args -> pass-through to wqb_harness.cli daemon
REM Signals at REPO ROOT: .state\STOP -> exit loop; .state\PAUSE -> skip one round.
if not exist ".state" mkdir ".state"
:loop
if exist ".state\STOP" goto end
if exist ".state\PAUSE" goto skip
REM Weekly community-KB refresh (Monday 02:00 Asia/Shanghai).
REM No-op unless the slot is due, so it is safe on every round.
REM Kept out of the slot planner on purpose: the KB is an independent tool.
".\.venv\Scripts\python.exe" -X utf8 -m wqb_harness.cli kb sync-weekly
REM Weekly datafields_cache refresh (>=1/7 days per target).
REM skip_fresh=True skips any target synced within stale-days, so this is
REM 0-cost when fresh and auto-refreshes platform fields when stale.
".\.venv\Scripts\python.exe" -X utf8 -m wqb_harness.cli state sync-fields --targets USA/1/TOP3000,DEU/1/TOP500,DEU/0/TOP500,EUR/1/TOP800 --stale-days 7
if "%~1"=="" (
  ".\.venv\Scripts\python.exe" -X utf8 -m wqb_harness.cli daemon --region USA --dry-run
) else (
  ".\.venv\Scripts\python.exe" -X utf8 -m wqb_harness.cli daemon %*
)
:skip
if exist ".state\STOP" goto end
timeout /t 30 >nul
goto loop
:end
echo WQB daemon stopped (.state\STOP present).
