@echo off
echo ============================================
echo   Google Cloud CLI - ADC Login
echo ============================================
echo.
set "CLOUDSDK_PYTHON=C:\gcloud-venv\Scripts\python.exe"
set "CLOUDSDK_PYTHON_SITEPACKAGES=1"
set "CLOUDSDK_CORE_DISABLE_PROMPTS=1"
cd /d "D:\google drive\google-cloud-sdk"
bash bin/gcloud auth application-default login --scopes=https://www.googleapis.com/auth/cloud-platform,https://www.googleapis.com/auth/notebook
echo.
echo ============================================
echo  Login finished. You can close this window.
echo ============================================
pause
