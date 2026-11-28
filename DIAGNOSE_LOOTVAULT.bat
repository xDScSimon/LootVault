@echo off
cd /d "%~dp0"
if exist CONFIG_LOOTVAULT.bat call CONFIG_LOOTVAULT.bat
if not exist .venv\Scripts\python.exe (
 echo Erst LOOTVAULT.exe starten, damit die Python-Umgebung eingerichtet wird.
 pause
 exit /b 1
)
.venv\Scripts\python.exe diagnose.py
pause
