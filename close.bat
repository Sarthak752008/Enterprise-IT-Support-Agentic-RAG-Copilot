@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ============================================================
echo   Enterprise IT Support Agentic RAG Copilot - Stopping...
echo ============================================================

call :kill_port 8000 "FastAPI Backend"
call :kill_port 3000 "Next.js Frontend"

taskkill /FI "WINDOWTITLE eq Enterprise IT Copilot - Backend*" /T /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq Enterprise IT Copilot - Frontend*" /T /F >nul 2>&1

echo.
echo All services stopped.
ping -n 2 127.0.0.1 >nul
exit /b 0

:kill_port
set "PORT=%~1"
set "LABEL=%~2"
set "FOUND=0"
for /f "tokens=5" %%a in ('netstat -ano ^| findstr /R /C:":%PORT% .*LISTENING"') do (
    if not "%%a"=="0" (
        set "FOUND=1"
        echo Stopping %LABEL% ^(Port %PORT%, PID %%a^)...
        taskkill /PID %%a /T /F >nul 2>&1
    )
)
if "!FOUND!"=="0" (
    echo %LABEL% ^(Port %PORT%^) is not running.
)
exit /b 0
