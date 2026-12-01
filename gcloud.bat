@echo off
rem Google Cloud CLI launcher - SDK at D:\google drive\google-cloud-sdk
rem Uses external Python venv at C:\gcloud-venv (system Python is unavailable)
setlocal
set "CLOUDSDK_PYTHON=C:\gcloud-venv\Scripts\python.exe"
set "CLOUDSDK_PYTHON_SITEPACKAGES=1"
set "CLOUDSDK_CORE_DISABLE_PROMPTS=1"
bash "D:\google drive\google-cloud-sdk\bin\gcloud" %*
endlocal
