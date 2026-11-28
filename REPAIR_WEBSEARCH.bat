@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
 echo Bitte zuerst LOOTVAULT.exe starten.
 pause
 exit /b 1
)
.venv\Scripts\python.exe -m pip install -r requirements-web.txt
if errorlevel 1 (
 echo Installation fehlgeschlagen. Internet und Fehlermeldung pruefen.
) else (
 echo ok>.deps-web-v215
)
pause
