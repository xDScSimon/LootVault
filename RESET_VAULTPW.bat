@echo off
cd /d "%~dp0"
if exist CONFIG_LOOTVAULT.bat call CONFIG_LOOTVAULT.bat
if exist .venv\Scripts\python.exe (
 .venv\Scripts\python.exe reset_password.py
) else (
 where py >nul 2>nul
 if errorlevel 1 (python reset_password.py) else (py reset_password.py)
)
pause
