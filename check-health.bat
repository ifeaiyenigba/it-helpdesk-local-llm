@echo off
cd /d %~dp0
echo Ticketing health:
powershell -NoProfile -Command "try { Invoke-RestMethod http://localhost:8080/health | ConvertTo-Json -Depth 5 } catch { Write-Host $_.Exception.Message }"
echo.
if exist docker-compose.yml (
  echo Docker containers:
  docker compose ps
  echo.
)
echo Windows Ollama models:
ollama list
pause
