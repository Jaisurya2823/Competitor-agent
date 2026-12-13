@echo off
setlocal enabledelayedexpansion

echo.
echo ============================================================
echo   Competitor Analysis Agent - Windows Setup
echo ============================================================
echo.

REM Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python not found. Install from https://python.org/downloads
    echo         Make sure to check "Add Python to PATH" during install
    pause & exit /b 1
)
echo [OK] Python found
python --version

REM Check pip
pip --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] pip not found
    pause & exit /b 1
)
echo [OK] pip found

REM Check Docker Desktop
docker --version >nul 2>&1
if errorlevel 1 (
    echo [WARNING] Docker not found.
    echo           Install Docker Desktop from https://www.docker.com/products/docker-desktop
    echo           You can still run without Docker using: run_no_docker.bat
) else (
    echo [OK] Docker found
    docker --version
)

REM Create virtual environment
echo.
echo [1/5] Creating virtual environment...
python -m venv venv
if errorlevel 1 (
    echo [ERROR] Failed to create venv
    pause & exit /b 1
)
echo [OK] venv created

REM Activate and install
echo [2/5] Installing dependencies (this takes 2-3 minutes)...
call venv\Scripts\activate.bat
pip install --upgrade pip --quiet
pip install -r requirements-windows.txt --quiet
if errorlevel 1 (
    echo [ERROR] pip install failed — check your internet connection
    pause & exit /b 1
)
echo [OK] Dependencies installed

REM Install Playwright browsers
echo [3/5] Installing Playwright browser (Chromium)...
playwright install chromium
if errorlevel 1 (
    echo [WARNING] Playwright install failed — scraping will be limited
) else (
    echo [OK] Playwright Chromium installed
)

REM Copy .env if not exists
echo [4/5] Setting up environment file...
if not exist .env (
    copy .env.example .env
    echo [OK] .env created from .env.example
    echo.
    echo ============================================================
    echo   IMPORTANT: Edit .env and fill in your API keys
    echo   Required keys:
    echo     ANTHROPIC_API_KEY  - https://console.anthropic.com
    echo     TAVILY_API_KEY     - https://app.tavily.com
    echo     PINECONE_API_KEY   - https://app.pinecone.io
    echo     OPENAI_API_KEY     - https://platform.openai.com/api-keys
    echo   (OpenAI needed for embeddings even when using Claude as LLM)
    echo ============================================================
    echo.
    notepad .env
) else (
    echo [OK] .env already exists
)

echo [5/5] Setup complete!
echo.
echo ============================================================
echo   Next steps:
echo   1. Make sure your .env API keys are filled in
echo   2. Run:  start.bat          (with Docker - recommended)
echo       OR:  run_no_docker.bat  (without Docker)
echo ============================================================
echo.
pause
