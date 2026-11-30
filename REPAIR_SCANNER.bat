@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Bitte LOOTVAULT.exe einmal starten, damit die Python-Umgebung erstellt wird.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m pip install --require-hashes -r requirements.txt
if errorlevel 1 (echo Installation fehlgeschlagen.) else (echo Scanner-Bibliotheken bereit. LOOTVAULT neu starten.)
pause
