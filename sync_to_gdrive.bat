@echo off
rem Mirror code + docs from wqb_harness to a Google Drive sync folder.
rem Excludes: .git, venv, caches, DBs, data/, kb/ (raw notes + digest), logs, reports.
setlocal
set "SRC=D:\Brian 打工人\wqb_harness"
set "DST=G:\我的云端硬盘\wqb_harness_sync"
robocopy "%SRC%" "%DST%" /MIR ^
  /XD .git .venv venv __pycache__ .pytest_cache data kb logs reports workspace ^
  /XF *.db *.db-wal *.db-shm *.sqlite *.pyc *.lock *.log
echo.
echo === Sync finished. Exit code: %ERRORLEVEL% ===
echo (robocopy 0-7 = success, 8+ = error)
endlocal
