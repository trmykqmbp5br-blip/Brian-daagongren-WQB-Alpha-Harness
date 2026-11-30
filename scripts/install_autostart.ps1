$bat = Join-Path $PSScriptRoot "..\start_daemon.bat" | Resolve-Path
schtasks /Create /F /TN "WQBHarnessDaemon" /TR "`"$bat`"" /SC ONLOGON /RL LIMITED
