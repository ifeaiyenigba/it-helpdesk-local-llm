@echo off
cd /d %~dp0
if /I "%~1"=="docker" goto docker
if not exist data mkdir data
echo reset>data\.reset-admin-requested
echo Local admin reset requested.
echo Close the start-ticketing window, run start-ticketing.bat again, then login with username admin and password admin.
goto done
:docker
docker compose exec ticketing python -c "open('/data/.reset-admin-requested','w').write('reset')"
docker compose restart ticketing
echo Docker admin reset to username admin and password admin.
:done
pause
