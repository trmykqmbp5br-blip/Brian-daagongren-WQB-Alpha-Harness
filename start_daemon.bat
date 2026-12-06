@echo off
chcp 65001 >nul
cd /d "%~dp0"
REM WQB Alpha Harness - outer-loop INSPECTION pass (single shot, never a loop).
REM
REM Usage: start_daemon.bat [daemon args]
REM   no args -> wqb daemon --region USA --dry-run (read-only 3+1 slot plan)
REM   any args -> pass-through to the wqb daemon subcommand
REM
REM R5: this used to be an infinite batch loop (label + sleep + goto) that printed
REM the same launched=False /goal block forever, in nobody's console, consuming
REM nothing. An outer loop that cannot consume its own output is not a daemon; it
REM is noise. This script now does ONE deterministic pass and exits, so Windows
REM Task Scheduler (or a human) drives the cadence:
REM
REM   schtasks /create /tn "WQB Outer Loop" /sc daily /st 08:00 ^
REM            /tr "\"%CD%\start_daemon.bat\""
REM
REM Signals at REPO ROOT: .state\STOP -> abort immediately; .state\PAUSE -> skip
REM this pass (exit 0, nothing run).
setlocal
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
if not exist ".state" mkdir ".state"

if exist ".state\STOP" (
  echo WQB outer loop STOPPED ^(.state\STOP present^).
  endlocal
  exit /b 0
)
if exist ".state\PAUSE" (
  echo WQB outer loop PAUSED ^(.state\PAUSE present^); pass skipped.
  endlocal
  exit /b 0
)

REM 1. Weekly community-KB refresh (Monday slot). No-op unless due; 0 network when not.
"%PY%" -X utf8 -m wqb_harness.cli kb sync-weekly
REM 2. Local datafields_cache short-circuit refresh (guarded by a day stamp).
call :maybe_sync_fields
REM 3. Read-only 3+1 slot gap report. Never launches, never submits.
if "%~1"=="" (
  "%PY%" -X utf8 -m wqb_harness.cli daemon --region USA --dry-run
) else (
  "%PY%" -X utf8 -m wqb_harness.cli daemon %*
)
set "_RC=%ERRORLEVEL%"
echo WQB outer loop pass complete exit=%_RC%
endlocal
exit /b %_RC%

:maybe_sync_fields
set "_STAMP=.state\fields_synced.txt"
set "_TODAY=%DATE%_%TIME:~0,2%"
if exist "%_STAMP%" (
  set /p "_LAST="<"%_STAMP%"
  if "%_LAST%"=="%_TODAY%" goto :eof
)
echo %_TODAY%>"%_STAMP%"
"%PY%" -X utf8 -m wqb_harness.cli state sync-fields --targets USA/1/TOP3000,DEU/1/TOP500,DEU/0/TOP500,EUR/1/TOP800 --stale-days 7
"%PY%" -X utf8 -m wqb_harness.cli state sync-os --stale-days 7
goto :eof
