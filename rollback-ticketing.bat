@echo off
cd /d %~dp0
powershell -ExecutionPolicy Bypass -File "%~dp0rollback-ticketing.ps1"
pause
