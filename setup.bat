@echo off
title 3K Render - Setup
echo ============================================
echo   3K Render Orchestrator - One-Click Setup
echo ============================================
echo.

cd /d "%~dp0"

echo [1/2] Installing Python dependencies...
pip install -r requirements.txt
echo.

echo [2/2] Installing Camofox dependencies...
cd tools\camofox-browser
if exist package.json (
    npm install
    echo Camofox: npm install done.
) else (
    echo Camofox: Skipped (no package.json)
)
cd /d "%~dp0"

echo.
echo ============================================
echo   Setup complete!
echo   Run "start.bat" to launch Render Orchestrator.
echo ============================================
pause
