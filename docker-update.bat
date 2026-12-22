@echo off
cd /d %~dp0
echo Updating container. Data in the data folder and Ollama model volume are preserved.
docker compose down --remove-orphans
docker compose up -d --build --force-recreate
docker compose ps
pause
