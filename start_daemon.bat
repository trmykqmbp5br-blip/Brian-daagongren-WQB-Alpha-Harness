@echo off
chcp 65001 >nul
cd /d "%~dp0"
:loop
".\.venv\Scripts\python.exe" -m wqb_harness.pipelines.harness_cli daemon
if exist "wqb_harness\data\STOP" goto end
timeout /t 30 >nul
goto loop
:end
