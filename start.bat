@echo off
setlocal enabledelayedexpansion
echo.
echo ============================================================
echo   Competitor Analysis Agent - Starting (Docker)
echo ============================================================

if not exist .env (
    echo [ERROR] .env not found. Run setup.bat first.
    pause & exit /b 1
)

docker info >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Docker Desktop is not running. Start it then retry.
    pause & exit /b 1
)
echo [OK] Docker running

echo.
echo Stopping any old containers...
cd infra
docker compose down 2>nul
echo.
echo Building and starting all services (first build takes 5-10 min)...
docker compose up --build -d
if errorlevel 1 (
    echo.
    echo [ERROR] Build failed. Trying clean rebuild...
    docker compose build --no-cache
    docker compose up -d
    if errorlevel 1 (
        echo [FATAL] Could not start services. Check errors above.
        cd ..
        pause & exit /b 1
    )
)
cd ..

echo.
echo Waiting 20 seconds for services to be ready...
timeout /t 20 /nobreak >nul

echo.
echo Checking API health...
curl -s http://localhost:8000/health
echo.
echo.
echo ============================================================
echo   All services running:
echo   Web UI     : http://localhost:8000
echo   API Docs   : http://localhost:8000/docs
echo   Health     : http://localhost:8000/health
echo   Task Queue : http://localhost:5555  (Flower)
echo   Metrics    : http://localhost:3000  (Grafana - admin/admin)
echo ============================================================
echo.
start http://localhost:8000
echo Press any key to tail logs (Ctrl+C to stop tailing - services keep running)
pause >nul
cd infra && docker compose logs -f api worker
