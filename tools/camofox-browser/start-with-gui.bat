@echo off
title Camofox Auto-Restart (3K Orchestrator)
:start
echo [%date% %time%] Camofox starting...
set CAMOFOX_API_KEY=3k-orchestrator-cookie-key
set CAMOFOX_HEADLESS=false
set CAMOFOX_HEADLESS=false
cd /d D:\K\camofox-browser

:: Chạy server và chờ nó kết thúc
call npm start

echo.
echo [!] Server bi tat voi ma loi %errorlevel%. 
echo [!] Dang khoi dong lai sau 5 giay...
:: Tránh dùng timeout/pause gây lỗi Input redirection
ping 127.0.0.1 -n 6 > nul
goto start
