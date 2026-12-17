@echo off
setlocal
cd /d "%~dp0"
if exist "CampusEvents.exe" (
  start "" "CampusEvents.exe"
  exit /b
)
if not exist ".venv\Scripts\python.exe" (
  py -3 -m venv .venv || python -m venv .venv || goto fail
)
.venv\Scripts\python.exe -c "from PyQt6.QtWidgets import QApplication" 2>nul || .venv\Scripts\python.exe -m pip install -r requirements.txt || goto fail
.venv\Scripts\python.exe main.py || goto fail
exit /b
:fail
echo Check Python and PyQt6 installation.
pause
exit /b 1

