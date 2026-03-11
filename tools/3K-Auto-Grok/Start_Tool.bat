@echo off
setlocal
title 3K AUTO GROK PRO - LAUNCHER

:: 1. CHECK PYTHON
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [LOI] Chua cai Python! Vui long cai Python 3.10 tro len.
    echo Link tai: https://www.python.org/downloads/
    pause
    exit /b
)

:: 2. AUTO CREATE DIRS
if not exist "Input" mkdir "Input"
if not exist "Output" mkdir "Output"
if not exist "Profiles" mkdir "Profiles"

:: 3. AUTO INSTALL REQUIREMENTS (NEW)
echo [INFO] Dang kiem tra thu vien...
python -c "import requests; import selenium; import pandas; import PIL; import setuptools; import moviepy; import cv2" >nul 2>&1
if %errorlevel% neq 0 (
    echo [WARN] Phat hien thieu thu vien. Dang tu dong cai dat...
    echo -----------------------------------------------------
    python -m pip install --upgrade pip
    python -m pip install setuptools
    python -m pip install -r requirements.txt
    echo -----------------------------------------------------
    echo [INFO] Da cai dat xong.
) else (
    echo [OK] Thu vien da day du.
)

:: 3. RUN TOOL (DIRECT SOURCE)
echo.
echo =====================================================
echo    3K AUTO GROK - SCRIPT MODE
echo =====================================================
echo.
echo [INFO] Dang khoi dong tool tu Source Code (Moi nhat)...
echo.

python gui_main.py

if %errorlevel% neq 0 (
    echo.
    echo [LOI] Tool bi dung dot ngot hoac co loi xay ra.
    pause
)
endlocal
