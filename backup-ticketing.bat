@echo off
cd /d %~dp0
if exist D:\ (
  set BACKUP_TARGET=D:\ITTicketingBackups
) else (
  set BACKUP_TARGET=%~dp0backups
)
where python >nul 2>nul
if %errorlevel%==0 (
  python backup.py "%BACKUP_TARGET%"
) else (
  py -3 backup.py "%BACKUP_TARGET%"
)
pause
