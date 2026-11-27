@echo off
echo ==============================
echo   Vortex AI Backend Launcher
echo ==============================

:: Check if Python is installed
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo ERROR: Python not found. Please install Python 3.9+
    pause
    exit /b 1
)

:: Install dependencies
echo [1/3] Installing dependencies...
pip install -r requirements.txt --quiet

:: Check .env file
if not exist .env (
    echo WARNING: .env file not found. Copying from template...
    copy .env.example .env
)

:: Run the server
echo [2/3] Starting Vortex AI Backend...
echo [3/3] Open your browser at: http://localhost:8000
echo       API Docs available at: http://localhost:8000/docs
echo.
python main.py

pause
