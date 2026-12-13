@echo off
echo Stopping all services...
cd infra
docker compose down
cd ..
echo Done.
pause
