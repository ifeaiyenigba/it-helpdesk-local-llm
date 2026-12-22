@echo off
cd /d %~dp0
if "%~1"=="" (
  echo Drag the update zip onto this file, or run:
  echo update-ticketing.bat C:\Path\IT-Ticketing-System-Local.zip
  pause
  exit /b 1
)
powershell -ExecutionPolicy Bypass -File "%~dp0update-ticketing.ps1" -UpdateZip "%~1"
pause
