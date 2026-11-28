@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" update_install.py %*
) else (
  py -3 update_install.py %*
)
pause
