@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "PYTHONNOUSERSITE=1"
py -3.12 -c "import sys" >nul 2>&1
if not errorlevel 1 (
  py -3.12 -X utf8 start.py %*
) else (
  python -X utf8 start.py %*
)
if errorlevel 1 (
  echo Startup stopped. Check the message above. Python 3.12 and Node.js 22.12+ are recommended.
  pause
)
popd
endlocal
