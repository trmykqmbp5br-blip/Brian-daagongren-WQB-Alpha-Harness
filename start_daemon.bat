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
