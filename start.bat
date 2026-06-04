@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".env" (
    echo [ERROR] .env file not found!
    echo Please copy .env.example to .env and fill in Feishu app config.
    pause
    exit /b 1
)

if exist "venv\Scripts\activate.bat" (
    call venv\Scripts\activate.bat
)

python server.py

pause
