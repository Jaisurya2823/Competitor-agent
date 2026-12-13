@echo off
setlocal
echo.
echo ============================================================
echo   Competitor Analysis Agent - run WITHOUT Docker
echo   SQLite database, background-thread jobs, no Redis needed
echo ============================================================
if not exist venv (
    echo [ERROR] venv not found. Run setup.bat first.
    pause & exit /b 1
)
call venv\Scripts\activate.bat
set DATABASE_URL=sqlite+aiosqlite:///./competitor_agent.db
set DATABASE_URL_SYNC=sqlite:///./competitor_agent.db
set REDIS_URL=redis://localhost:6399/0
echo.
echo   Web UI:   http://localhost:8000
echo   API docs: http://localhost:8000/docs
echo.
start "" http://localhost:8000
uvicorn api.main:app --host 0.0.0.0 --port 8000
