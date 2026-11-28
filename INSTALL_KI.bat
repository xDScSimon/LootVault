@echo off
where ollama >nul 2>nul
if errorlevel 1 (
 echo Bitte Ollama fuer Windows installieren: https://ollama.com/download/windows
 start https://ollama.com/download/windows
 pause
 exit /b 1
)
ollama pull qwen2.5vl:3b
pause
