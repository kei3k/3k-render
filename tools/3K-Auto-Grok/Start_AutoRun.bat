@echo off
title 3K Auto Grok - AutoRun Mode
cd /d "%~dp0"

echo.
echo ======================================================
echo          3K AUTORUN GROK - 1 VIDEO / 1 PROFILE
echo ======================================================
echo.

set /p UPSCALE="Ban co muon su dung tinh nang Native Upscale cua Grok khong? (y/n): "

if /i "%UPSCALE%"=="y" (
    echo [RUN] Dang chay script voi che do UPSCALE...
    python autorun_grok.py --upscale
) else (
    echo [RUN] Dang chay script che do THUONG (Khong upscale)...
    python autorun_grok.py
)

echo.
echo Hoan thanh!
pause
