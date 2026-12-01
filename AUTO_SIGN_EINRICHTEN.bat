@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (python auto_sign_release.py --install) else (py -3 auto_sign_release.py --install)
if errorlevel 1 echo Einrichtung fehlgeschlagen. Die Meldung oben zeigt den Grund.
pause
