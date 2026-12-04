@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo Starting WQB Alpha Harness Local Web Console on http://127.0.0.1:8765 ...
".\.venv\Scripts\python.exe" -X utf8 -m wqb_harness.web.server --host 127.0.0.1 --port 8765
endlocal
