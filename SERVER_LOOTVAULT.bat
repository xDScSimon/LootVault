@echo off
cd /d "%~dp0"
if exist CONFIG_LOOTVAULT.bat call CONFIG_LOOTVAULT.bat
.venv\Scripts\python.exe app.py
