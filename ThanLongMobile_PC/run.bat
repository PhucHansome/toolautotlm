@echo off
cd /d "%~dp0"

rem Chạy bằng pythonw để KHÔNG hiện cửa sổ CMD (log ghi ra logs\app_pc.log)
where pythonw >nul 2>&1
if %errorlevel%==0 (
    start "" pythonw main.py
    exit /b
)

rem Fallback: máy không có pythonw → chạy python (main.py tự ẩn console)
python main.py
if errorlevel 1 (
    echo.
    echo Loi! Kiem tra da cai Python va cac thu vien chua:
    echo   pip install -r requirements.txt
    pause
)
