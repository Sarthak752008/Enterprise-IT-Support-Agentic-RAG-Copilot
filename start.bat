@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ============================================================
echo   Enterprise IT Support Agentic RAG Copilot - Starting...
echo ============================================================

if not exist "backend\.venv\Scripts\python.exe" (
    echo [ERROR] Python virtual environment not found at backend\.venv
    echo Run setup first:
    echo   cd backend ^&^& python -m venv .venv ^&^& .\.venv\Scripts\pip.exe install -r requirements.txt
    pause
    exit /b 1
)

if not exist "frontend\node_modules" (
    echo [ERROR] Frontend dependencies not found at frontend\node_modules
    echo Run setup first:
    echo   cd frontend ^&^& npm install
    pause
    exit /b 1
)

echo [1/4] Applying database migrations...
pushd backend
".venv\Scripts\alembic.exe" upgrade head
if errorlevel 1 (
    popd
    echo [ERROR] Alembic migration failed.
    pause
    exit /b 1
)
popd

echo [2/4] Starting FastAPI Backend on http://127.0.0.1:8000 ...
start "Enterprise IT Copilot - Backend" /D "%~dp0backend" cmd /k ""%~dp0backend\.venv\Scripts\uvicorn.exe" app.main:app --host 127.0.0.1 --port 8000"

echo [3/4] Starting Next.js Frontend on http://localhost:3000 ...
start "Enterprise IT Copilot - Frontend" /D "%~dp0frontend" cmd /k "npm run dev -- --port 3000"

echo [4/4] Waiting for servers to initialize...
ping -n 6 127.0.0.1 >nul
start "" "http://localhost:3000/login"

echo.
echo Both services launched in separate windows.
echo Run close.bat anytime to stop both servers.
exit /b 0
