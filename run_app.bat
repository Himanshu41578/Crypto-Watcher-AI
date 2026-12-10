@echo off
cd /d "%~dp0"

echo ==================================================
echo   AI Crypto Coin Watcher ^& Market Analyst
echo ==================================================
echo.

if exist ".venv\Scripts\python.exe" goto check_deps

echo [1/3] Creating virtual environment...
py -m venv .venv
if errorlevel 1 python -m venv .venv
if not exist ".venv\Scripts\python.exe" (
    echo ERROR: Python was not found. Please install Python 3.11+ from python.org.
    pause
    exit /b 1
)

:check_deps
".venv\Scripts\python.exe" -c "import streamlit, plotly, sklearn, dotenv; from google import genai; c = genai.Client(api_key='x'); assert hasattr(c, 'interactions')" >nul 2>&1
if not errorlevel 1 goto run_checks

echo [2/3] Installing/updating required packages - first run may take 1-2 minutes...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install --upgrade -r requirements.txt
if errorlevel 1 (
    echo.
    echo ERROR: Failed to install dependencies.
    pause
    exit /b 1
)

:run_checks
echo [3/3] Running quick module checks...
".venv\Scripts\python.exe" data_fetcher.py
".venv\Scripts\python.exe" ai_detector.py
echo.

echo Launching Streamlit dashboard...
echo Press Ctrl+C in this window to stop the app.
echo.
".venv\Scripts\python.exe" -m streamlit run app.py

echo.
pause
