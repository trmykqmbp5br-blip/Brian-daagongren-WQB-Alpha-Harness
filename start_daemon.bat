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
