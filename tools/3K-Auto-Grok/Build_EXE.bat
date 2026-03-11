@echo off
title AUTO GROK BUILDER
color 0A

echo =====================================================
echo    CLEANING UP...
echo =====================================================
rmdir /s /q build
rmdir /s /q dist
rmdir /s /q __pycache__
del /q *.spec

echo.
echo =====================================================
echo    UPDATING BUILD TOOLS...
echo =====================================================
pip install --upgrade pip
pip install --upgrade pyinstaller
pip install --upgrade pillow pandas selenium undetected-chromedriver

echo.
echo =====================================================
echo    STARTING BUILD PROCESS...
echo =====================================================
echo Day co the mat 1-2 phut. Vui long doi...
echo.

pyinstaller --noconfirm --onedir --windowed --name "AutoGrokTool" --icon=NONE --clean --add-data "gemini_gen.py;." --add-data "browser_setup.py;." --hidden-import=pandas --hidden-import=PIL --hidden-import=undetected_chromedriver gui_main.py

if %errorlevel% neq 0 (
    color 4F
    echo.
    echo [LOI] QUA TRINH BUILD THAT BAI!
    echo Vui long chup anh man hinh loi va gui cho coder.
    pause
    exit /b
)

echo.
echo =====================================================
echo    BUILD THANH CONG!
echo =====================================================
echo File EXE nam trong thu muc: dist\AutoGrokTool\AutoGrokTool.exe
echo.
pause
