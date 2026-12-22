@echo off
setlocal EnableExtensions
cd /d %~dp0
set HOST=0.0.0.0
set PORT=8080
set DATA_DIR=%~dp0data
set BACKUP_TIME=02:00
if not defined OLLAMA_MODEL set OLLAMA_MODEL=qwen2.5:0.5b
set OLLAMA_URL=http://127.0.0.1:11434

echo IT Ticketing System
echo Checking Smart Fill LLM...

if /I "%SKIP_LLM%"=="1" (
  echo SKIP_LLM=1, starting without Ollama check. Smart Fill will use offline rules.
  goto start_app
)

where ollama >nul 2>nul
if errorlevel 1 (
  echo Ollama is not installed or not on PATH.
  echo Install Ollama for Windows, then run this start script again.
  echo Ticketing will still start with offline Smart Fill rules.
  goto start_app
)

ollama list >nul 2>nul
if errorlevel 1 (
  echo Starting Ollama in the background...
  start "Ollama" /min ollama serve
  timeout /t 5 /nobreak >nul
)

ollama list 2>nul | findstr /I /C:"%OLLAMA_MODEL%" >nul
if errorlevel 1 (
  echo Downloading Smart Fill model %OLLAMA_MODEL% once...
  ollama pull %OLLAMA_MODEL%
  if errorlevel 1 (
    echo Model download failed. Ticketing will start with offline Smart Fill rules.
  ) else (
    echo Smart Fill model ready: %OLLAMA_MODEL%
  )
) else (
  echo Smart Fill model ready: %OLLAMA_MODEL%
)

:start_app
echo Open http://localhost:8080 on this PC
echo Staff use http://THIS-PC-IP:8080 on the office network
echo Keep this window open while the system is in use.
where python >nul 2>nul
if %errorlevel%==0 (
  python app.py
) else (
  py -3 app.py
)
pause
