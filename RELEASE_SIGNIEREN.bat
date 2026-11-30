@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (python tools\approve_release.py %*) else (py -3 tools\approve_release.py %*)
if errorlevel 1 echo Freigabe fehlgeschlagen. Es wurde kein Release veroeffentlicht.
pause
