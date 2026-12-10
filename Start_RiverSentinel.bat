@echo off
cd /d "%~dp0"
set "PY=%~dp0..\.riversentinel\Scripts\python.exe"
if not exist "%PY%" set "PY=C:\1M1B-MOHIT\.riversentinel\Scripts\python.exe"
if not exist "%PY%" (
  echo Existing Python environment not found.
  echo Extract the files into C:\1M1B-MOHIT\Step-14_RiverSentinel_V10.
  echo You can still open index.html to view the saved project.
  pause
  exit /b 1
)
"%PY%" server.py --enable-scan
pause
