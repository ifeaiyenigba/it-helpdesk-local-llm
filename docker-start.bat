@echo off
cd /d %~dp0
if not exist data mkdir data
docker compose up -d --build
if errorlevel 1 (
  echo Docker failed. Make sure Docker Desktop is installed and running.
  pause
  exit /b 1
)
echo IT Help Desk running at http://localhost:8080
echo Staff on LAN use http://THIS-PC-IP:8080
pause
