@echo off
chcp 65001 >nul
cd /d "%~dp0"
REM WQB Alpha Harness - outer-loop daemon loop.
REM Usage: start_daemon.bat [daemon args]
REM   no args        -> uv run wqb daemon --dry-run   (safe default, no submission)
REM   --live ...     -> uv run wqb daemon --live ...   (explicit opt-in; never auto-submits Alpha)
REM Signals at REPO ROOT: .state\STOP -> exit loop; .state\PAUSE -> skip one round.
if not exist ".state" mkdir ".state"
:loop
if exist ".state\STOP" goto end
if exist ".state\PAUSE" goto skip
if "%~1"=="" (
  uv run wqb daemon --dry-run
) else (
  uv run wqb daemon %*
)
:skip
if exist ".state\STOP" goto end
timeout /t 30 >nul
goto loop
:end
echo WQB daemon stopped (.state\STOP present).
