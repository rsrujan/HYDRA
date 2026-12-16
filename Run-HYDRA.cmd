@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    py -3.12 -m venv .venv
    if errorlevel 1 goto failed
)
set "PY=.venv\Scripts\python.exe"
"%PY%" -m pip install -r requirements.txt
if errorlevel 1 goto failed
choice /M "Add or renew two simulated reports for 24 hours"
if errorlevel 2 goto launch
"%PY%" -m backend.engine.hazard_manager
if errorlevel 1 goto failed
:launch
echo When startup is complete, open http://127.0.0.1:8001
"%PY%" -m uvicorn backend.api.main:app --host 127.0.0.1 --port 8001
if not errorlevel 1 exit /b 0
:failed
echo Check Python 3.12, package installation, and whether port 8001 is already in use.
pause
exit /b 1
