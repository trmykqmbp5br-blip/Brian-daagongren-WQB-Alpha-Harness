@echo off
chcp 65001 >nul
cd /d "%~dp0"
REM WQB Alpha Harness - outer-loop daemon (new CLI control plane).
REM Usage: start_daemon.bat [daemon args]
REM   no args -> module entry, --region USA --dry-run (safe default)
REM   any args -> pass-through to wqb_harness.cli daemon
REM Signals at REPO ROOT: .state\STOP -> exit loop; .state\PAUSE -> skip one round.
REM P1-7: the loop now idles 300s (was 30s) and the field sync runs at most once
REM per calendar day via a marker file, instead of hitting the live API every round.
if not exist ".state" mkdir ".state"
if not defined WQB_DAEMON_INTERVAL set WQB_DAEMON_INTERVAL=300
:loop
if exist ".state\STOP" goto end
if exist ".state\PAUSE" goto skip
REM Weekly community-KB refresh (Monday 02:00 Asia/Shanghai). No-op unless due.
".\.venv\Scripts\python.exe" -X utf8 -m wqb_harness.cli kb sync-weekly
REM Daily datafields_cache refresh, guarded by a day-stamp marker file.
call :maybe_sync_fields
if "%~1"=="" (
  ".\.venv\Scripts\python.exe" -X utf8 -m wqb_harness.cli daemon --region USA --dry-run
) else (
  ".\.venv\Scripts\python.exe" -X utf8 -m wqb_harness.cli daemon %*
)
:skip
if exist ".state\STOP" goto end
timeout /t %WQB_DAEMON_INTERVAL% /nobreak >nul
goto loop
:end
echo WQB daemon stopped (.state\STOP present).
goto :eof

:maybe_sync_fields
set "_STAMP=.state\fields_synced.txt"
set "_TODAY=%DATE%"
if exist "%_STAMP%" (
  set /p "_LAST="<"%_STAMP%"
  if "%_LAST%"=="%_TODAY%" goto :eof
)
echo %_TODAY%>"%_STAMP%"
".\.venv\Scripts\python.exe" -X utf8 -m wqb_harness.cli state sync-fields --targets USA/1/TOP3000,DEU/1/TOP500,DEU/0/TOP500,EUR/1/TOP800 --stale-days 7
goto :eof
